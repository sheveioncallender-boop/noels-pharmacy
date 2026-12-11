from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


ROUTE_SELECTION = [
    ("oral", "Oral"),
    ("topical", "Topical"),
    ("inhaled", "Inhaled"),
    ("ophthalmic", "Ophthalmic"),
    ("otic", "Otic"),
    ("nasal", "Nasal"),
    ("rectal", "Rectal"),
    ("vaginal", "Vaginal"),
    ("injection", "Injection"),
    ("other", "Other"),
]


class PharmacyDispensingPrepareWizard(models.TransientModel):
    _name = "pharmacy.dispensing.prepare.wizard"
    _description = "Prepare Prescription Dispensing and Labels"

    prescription_id = fields.Many2one(
        "pharmacy.prescription",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    patient_id = fields.Many2one(
        related="prescription_id.patient_id",
        string="Patient",
        readonly=True,
    )
    prescriber_id = fields.Many2one(
        related="prescription_id.prescriber_id",
        string="Prescriber",
        readonly=True,
    )
    pharmacist_id = fields.Many2one(
        "pharmacy.staff.profile",
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        related="prescription_id.company_id",
        readonly=True,
    )
    patient_address = fields.Char(
        string="Patient Address",
        help="Printed on the medication label. It is prefilled from the patient's Odoo contact and can be completed here when missing.",
    )
    fill_date = fields.Date(
        string="Fill Date",
        default=fields.Date.context_today,
        readonly=True,
    )
    label_size = fields.Selection(
        [
            ("3x2", "3 × 2 inch"),
            ("4x2", "4 × 2 inch"),
        ],
        required=True,
        default="3x2",
        string="Label Size",
    )
    line_ids = fields.One2many(
        "pharmacy.dispensing.prepare.wizard.line",
        "wizard_id",
        string="Dispensing Details",
    )

    @api.model
    def open_for_prescription(self, prescription, dispensing=None):
        prescription.ensure_one()
        dispensing = dispensing.exists() if dispensing else self.env["pharmacy.dispensing"]
        if dispensing:
            dispensing.ensure_one()
        staff = (
            dispensing.pharmacist_id
            if dispensing
            else prescription._current_staff_profile()
        )
        if not staff or staff.role not in ("pharmacist", "manager"):
            raise UserError(_("An active pharmacist or pharmacy manager profile is required."))
        Expiry = self.env["pharmacy.expiry.record"]
        commands = []
        if dispensing:
            source_lines = dispensing.line_ids
        else:
            source_lines = prescription.line_ids.filtered(
                lambda line: line.current_available_qty > 0
                and line.dispense_qty > 0
                and (not prescription.partial_fill_open or line.partial_fill_qty > 0)
            )
        if not source_lines:
            raise UserError(_("Enter Qty Dispensed for at least one medicine in Step 1."))
        for source_line in source_lines:
            if dispensing:
                line = source_line.prescription_line_id
                product = source_line.product_id
                quantity = source_line.quantity
                expiry_record = source_line.expiry_record_id
                expiry_date = source_line.expiry_date
                label_name = source_line.medication_label_name or product._pharmacy_label_name()
                directions = source_line.dispensing_instructions
                caution = line.caution_instructions
                discard_after = source_line.discard_after
            else:
                line = source_line
                product = line.substituted_product_id or line.product_id
                quantity = line.dispense_qty
                expiry_record = Expiry._single_dispensing_batch(
                    product,
                    prescription.company_id,
                )
                expiry_date = expiry_record.expiry_date
                label_name = product._pharmacy_label_name()
                directions = (
                    line.dispensing_instructions
                    or product.product_tmpl_id.pharmacy_default_directions
                )
                caution = (
                    line.caution_instructions
                    or product.product_tmpl_id.pharmacy_default_caution
                )
                discard_after = False
            template = product.product_tmpl_id
            commands.append(
                fields.Command.create(
                    {
                        "prescription_line_id": line.id,
                        "product_id": product.id,
                        "medication_label_name": label_name,
                        "quantity": quantity,
                        "dose": line.dose,
                        "route": line.route or template.pharmacy_default_route,
                        "frequency": line.frequency,
                        "duration": line.duration,
                        "dispensing_instructions": directions,
                        "caution_instructions": caution,
                        "substitution_reason": line.substitution_reason,
                        "expiry_record_id": expiry_record.id,
                        "expiry_date": expiry_date,
                        "discard_after": discard_after,
                    }
                )
            )
        wizard = self.create(
            {
                "prescription_id": prescription.id,
                "pharmacist_id": staff.id,
                "patient_address": (
                    dispensing.label_patient_address
                    or prescription.patient_id.partner_id.contact_address
                    if dispensing
                    else prescription.patient_id.partner_id.contact_address
                ),
                "label_size": (
                    dispensing.label_size
                    if dispensing
                    else "3x2"
                ),
                "line_ids": commands,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Dispensing & Label Details"),
            "res_model": self._name,
            "view_mode": "form",
            "view_id": self.env.ref(
                "noels_pharmacy.view_pharmacy_dispensing_prepare_wizard_form"
            ).id,
            "res_id": wizard.id,
            "target": "new",
        }

    def _short_fill_summary(self):
        self.ensure_one()
        prepared = {
            line.prescription_line_id.id: line.quantity
            for line in self.line_ids
            if line.quantity > 0
        }
        candidates = self.prescription_id.line_ids.filtered(
            lambda line: line.current_available_qty > 0
            and (
                not self.prescription_id.partial_fill_open
                or line.partial_fill_qty > 0
            )
        )
        short_lines = []
        for line in candidates:
            short_quantity = max(
                line.current_available_qty - prepared.get(line.id, 0.0),
                0.0,
            )
            if float_compare(
                short_quantity,
                0.0,
                precision_rounding=line.product_id.uom_id.rounding,
            ) > 0:
                short_lines.append((line, short_quantity))
        return short_lines

    def _open_remaining_fill_decision(self, short_lines):
        self.ensure_one()
        summary = "\n".join(
            _("%s — remaining quantity: %s")
            % (line.product_id.display_name, quantity)
            for line, quantity in short_lines
        )
        decision = self.env["pharmacy.remaining.fill.decision.wizard"].create(
            {
                "prepare_wizard_id": self.id,
                "short_fill_summary": summary,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Fill"),
            "res_model": decision._name,
            "view_mode": "form",
            "view_id": self.env.ref(
                "noels_pharmacy.view_pharmacy_remaining_fill_decision_wizard_form"
            ).id,
            "res_id": decision.id,
            "target": "new",
        }

    def action_prepare_and_print(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Add at least one medicine to this dispensing."))
        prepared_lines = []
        positive_lines = self.line_ids.filtered(lambda line: line.quantity > 0)
        if not positive_lines:
            raise UserError(_("Enter a dispensed quantity for at least one medicine."))
        remaining_fill_policy = self.env.context.get("pharmacy_remaining_fill_policy")
        short_lines = self._short_fill_summary()
        if short_lines and remaining_fill_policy not in ("create", "close"):
            return self._open_remaining_fill_decision(short_lines)
        for line in self.line_ids:
            if not line.dispensing_instructions:
                raise UserError(
                    _("Enter dispensing directions for %s.")
                    % line.prescribed_product_id.display_name
                )
            if float_compare(
                line.quantity,
                line.remaining_qty,
                precision_rounding=line.product_id.uom_id.rounding,
            ) > 0:
                raise ValidationError(
                    _("The dispensed quantity for %s exceeds the remaining quantity.")
                    % line.prescribed_product_id.display_name
                )
            if line.quantity > 0:
                line._check_selected_batch()
            substituted = line.product_id != line.prescribed_product_id
            if substituted and not line.substitution_reason:
                raise ValidationError(
                    _("Enter a substitution reason for %s.")
                    % line.prescribed_product_id.display_name
                )
            line.prescription_line_id.with_context(
                allow_pharmacy_dispensing_details=True
            ).write(
                {
                    "substituted_product_id": line.product_id.id
                    if substituted
                    else False,
                    "substitution_reason": line.substitution_reason
                    if substituted
                    else False,
                    "dose": line.dose,
                    "route": line.route,
                    "frequency": line.frequency,
                    "duration": line.duration,
                    "dispensing_instructions": line.dispensing_instructions,
                    "directions_pending": False,
                    "caution_instructions": line.caution_instructions,
                }
            )
            if line.quantity <= 0:
                continue
            prepared_lines.append(
                {
                    "prescription_line_id": line.prescription_line_id.id,
                    "product_id": line.product_id.id,
                    "quantity": line.quantity,
                    "product_uom_id": line.product_id.uom_id.id,
                    "medication_label_name": line.medication_label_name,
                    "expiry_record_id": line.expiry_record_id.id,
                    "expiry_date": line.expiry_date,
                    "discard_after": line.discard_after,
                    "dispensing_instructions": line.dispensing_instructions,
                }
            )
        prescription = self.prescription_id
        if prescription.state == "draft":
            prescription.action_submit()
        if prescription.state == "awaiting_review":
            prescription.action_approve()
        if prescription.state not in ("approved", "partially_dispensed"):
            raise UserError(_("This prescription cannot be prepared in its current status."))
        dispensing = prescription._get_or_create_prepared_dispensing(
            prepared_lines=prepared_lines,
            label_size=self.label_size,
            label_patient_address=self.patient_address,
            remaining_fill_policy=remaining_fill_policy or "create",
        )
        if dispensing.state == "ready":
            return dispensing.action_print_labels()
        return dispensing.action_ready_for_pos()


class PharmacyRemainingFillDecisionWizard(models.TransientModel):
    _name = "pharmacy.remaining.fill.decision.wizard"
    _description = "Choose How to Handle the Remaining Prescription Quantity"

    prepare_wizard_id = fields.Many2one(
        "pharmacy.dispensing.prepare.wizard",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    prescription_id = fields.Many2one(
        related="prepare_wizard_id.prescription_id",
        readonly=True,
    )
    short_fill_summary = fields.Text(
        string="Unfilled Quantity",
        readonly=True,
    )

    def action_create_remaining_fill(self):
        self.ensure_one()
        return self.prepare_wizard_id.with_context(
            pharmacy_remaining_fill_policy="create"
        ).action_prepare_and_print()

    def action_close_remaining_balance(self):
        self.ensure_one()
        return self.prepare_wizard_id.with_context(
            pharmacy_remaining_fill_policy="close"
        ).action_prepare_and_print()


class PharmacyDispensingPrepareWizardLine(models.TransientModel):
    _name = "pharmacy.dispensing.prepare.wizard.line"
    _description = "Prescription Dispensing Detail"
    _order = "id"

    wizard_id = fields.Many2one(
        "pharmacy.dispensing.prepare.wizard",
        required=True,
        ondelete="cascade",
    )
    prescription_line_id = fields.Many2one(
        "pharmacy.prescription.line",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    prescribed_product_id = fields.Many2one(
        related="prescription_line_id.product_id",
        string="Prescribed Medicine",
        readonly=True,
    )
    product_id = fields.Many2one(
        "product.product",
        string="Medicine to Dispense",
        required=True,
        domain="[('product_tmpl_id.is_pharmacy_item', '=', True)]",
    )
    medication_label_name = fields.Char(
        string="Medication Name & Strength",
        required=True,
        help="Prefilled from the selected medicine and printed exactly as entered.",
    )
    prescribed_qty = fields.Float(
        related="prescription_line_id.prescribed_qty",
        string="Prescribed Qty",
        readonly=True,
    )
    qty_dispensed_to_date = fields.Float(
        related="prescription_line_id.qty_dispensed",
        string="Previously Dispensed",
        readonly=True,
    )
    remaining_qty = fields.Float(
        related="prescription_line_id.current_available_qty",
        string="Available Qty",
        readonly=True,
    )
    quantity = fields.Float(
        string="Qty Dispensed",
        required=True,
        digits="Product Unit of Measure",
    )
    remaining_after = fields.Float(
        compute="_compute_remaining_after",
        string="Remaining Qty",
    )
    dose = fields.Char()
    route = fields.Selection(ROUTE_SELECTION)
    frequency = fields.Char()
    duration = fields.Char()
    dispensing_instructions = fields.Text(string="Full Directions")
    caution_instructions = fields.Text(string="Caution Instructions")
    substitution_reason = fields.Char()
    available_expiry_ids = fields.Many2many(
        "pharmacy.expiry.record", compute="_compute_available_expiries",
    )
    expiry_record_id = fields.Many2one(
        "pharmacy.expiry.record",
        string="Source Expiry Record",
        domain="[('product_id', '=', product_id), ('active', '=', True)]",
    )
    expiry_date = fields.Date(
        string="Expiry Date",
        help="Enter the medicine expiry date. The system calculates the remaining days automatically.",
    )
    days_to_expiry = fields.Integer(
        compute="_compute_days_to_expiry",
        string="Days to Expiry",
    )
    discard_after = fields.Date()

    @api.depends("product_id", "wizard_id.company_id")
    def _compute_available_expiries(self):
        expiry_model = self.env["pharmacy.expiry.record"]
        for line in self:
            line.available_expiry_ids = expiry_model._available_for_dispensing(
                line.product_id, line.wizard_id.company_id
            ) if line.product_id else expiry_model.browse()

    @api.onchange("expiry_record_id")
    def _onchange_expiry_record_id(self):
        self.expiry_date = self.expiry_record_id.expiry_date

    def _check_selected_batch(self):
        self.ensure_one()
        choices = self.env["pharmacy.expiry.record"]._available_for_dispensing(
            self.product_id, self.wizard_id.company_id
        )
        batch = self.expiry_record_id
        if choices and not batch:
            raise ValidationError(_("Select the batch printed on the pack."))
        if batch and (batch not in choices or batch.expiry_date != self.expiry_date):
            raise ValidationError(_("Match the pack and select its current batch and expiry again."))

    @api.depends("quantity", "remaining_qty")
    def _compute_remaining_after(self):
        for line in self:
            line.remaining_after = max(line.remaining_qty - line.quantity, 0.0)

    @api.depends("expiry_date")
    def _compute_days_to_expiry(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.days_to_expiry = (
                (line.expiry_date - today).days if line.expiry_date else 0
            )

    @api.onchange("product_id")
    def _onchange_product_id(self):
        if not self.product_id:
            return
        template = self.product_id.product_tmpl_id
        self.medication_label_name = self.product_id._pharmacy_label_name()
        self.route = self.route or template.pharmacy_default_route
        self.dispensing_instructions = (
            self.dispensing_instructions or template.pharmacy_default_directions
        )
        self.caution_instructions = (
            self.caution_instructions or template.pharmacy_default_caution
        )
        expiry_record = self.env[
            "pharmacy.expiry.record"
        ]._single_dispensing_batch(
            self.product_id,
            self.wizard_id.company_id,
        )
        self.expiry_record_id = expiry_record
        self.expiry_date = expiry_record.expiry_date

    @api.constrains("quantity")
    def _check_quantity(self):
        if any(line.quantity < 0 for line in self):
            raise ValidationError(_("Qty Dispensed cannot be negative."))

