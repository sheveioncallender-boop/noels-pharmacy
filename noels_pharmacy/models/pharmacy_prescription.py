from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_is_zero


class PharmacyPrescription(models.Model):
    _name = "pharmacy.prescription"
    _description = "Pharmacy Prescription"
    _inherit = ["mail.thread", "mail.activity.mixin", "pharmacy.audit.mixin"]
    _order = "prescription_date desc, id desc"

    _pharmacy_audit_fields = (
        "name",
        "patient_id",
        "purchaser_partner_id",
        "prescriber_id",
        "prescription_date",
        "valid_until",
        "external_reference",
        "source_type",
        "diagnosis_notes",
        "refills_allowed",
        "state",
        "approved_by_id",
        "approved_at",
        "cancellation_reason",
        "follow_up_status",
        "follow_up_date",
        "follow_up_count",
        "last_follow_up_at",
        "last_follow_up_by_id",
        "follow_up_notes",
    )

    name = fields.Char(
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        index=True,
        tracking=True,
    )
    temporary_reference = fields.Char(readonly=True, copy=False, index=True)
    patient_id = fields.Many2one(
        "pharmacy.patient",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    patient_phone = fields.Char(related="patient_id.phone", string="Patient Phone")
    patient_mobile = fields.Char(
        related="patient_id.phone",
        string="Legacy Patient Phone Compatibility",
        help="Compatibility alias for records and views created by earlier Noel's Pharmacy releases.",
    )
    patient_email = fields.Char(related="patient_id.email", string="Patient Email")
    patient_allergy_status = fields.Selection(
        related="patient_id.allergy_status",
        string="Allergy Status",
    )
    patient_allergy_summary = fields.Char(compute="_compute_patient_allergy_summary")
    purchaser_partner_id = fields.Many2one(
        "res.partner",
        string="Purchaser / Representative",
        required=True,
        ondelete="restrict",
        tracking=True,
    )
    prescriber_id = fields.Many2one(
        "pharmacy.prescriber",
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    prescription_date = fields.Date(
        required=True,
        default=fields.Date.context_today,
        index=True,
        tracking=True,
    )
    valid_until = fields.Date(tracking=True)
    external_reference = fields.Char(string="Prescriber's Reference", tracking=True)
    source_type = fields.Selection(
        [
            ("physical", "Physical Prescription"),
            ("whatsapp", "WhatsApp Image"),
            ("email", "Email PDF"),
            ("printed", "Printed Script"),
            ("website", "Website Upload"),
            ("other", "Other"),
        ],
        required=True,
        default="physical",
        tracking=True,
    )
    diagnosis_notes = fields.Text(string="Diagnosis / Notes", tracking=True)
    refills_allowed = fields.Integer(default=0, tracking=True)
    line_ids = fields.One2many(
        "pharmacy.prescription.line",
        "prescription_id",
        string="Medicines",
        copy=True,
    )
    attachment_ids = fields.Many2many(
        "ir.attachment",
        "pharmacy_prescription_attachment_rel",
        "prescription_id",
        "attachment_id",
        string="Prescription Documents",
        copy=False,
        groups="noels_pharmacy.group_pharmacy_user",
    )
    clinical_alert_ids = fields.One2many("pharmacy.clinical.alert", "prescription_id")
    dispensing_ids = fields.One2many("pharmacy.dispensing", "prescription_id")
    dispensing_count = fields.Integer(compute="_compute_dispensing_count")
    partial_fill_document_count = fields.Integer(compute="_compute_dispensing_count")
    has_ready_dispensing = fields.Boolean(compute="_compute_has_ready_dispensing")
    has_printable_dispensing = fields.Boolean(compute="_compute_has_ready_dispensing")
    alert_count = fields.Integer(compute="_compute_alert_count")
    remaining_total_qty = fields.Float(
        compute="_compute_follow_up_summary",
        string="Total Quantity Remaining",
        digits="Product Unit of Measure",
    )
    partial_fill_open = fields.Boolean(compute="_compute_follow_up_summary", store=True, index=True)
    partial_fill_remaining_qty = fields.Float(
        compute="_compute_follow_up_summary",
        store=True,
        string="Partial Fill Balance",
        digits="Product Unit of Measure",
    )
    outstanding_medicines = fields.Char(compute="_compute_follow_up_summary")
    last_dispensed_at = fields.Datetime(compute="_compute_follow_up_summary")
    follow_up_status = fields.Selection(
        [
            ("not_required", "Not Required"),
            ("pending", "Follow-up Pending"),
            ("contacted", "Patient Contacted"),
            ("completed", "Completed"),
        ],
        required=True,
        default="not_required",
        copy=False,
        index=True,
        tracking=True,
    )
    follow_up_date = fields.Date(string="Follow-up Due", copy=False, tracking=True)
    follow_up_count = fields.Integer(readonly=True, copy=False, default=0)
    last_follow_up_at = fields.Datetime(readonly=True, copy=False)
    last_follow_up_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    follow_up_notes = fields.Text(copy=False, tracking=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("awaiting_review", "Awaiting Review"),
            ("approved", "Approved"),
            ("partially_dispensed", "Partially Dispensed / Refill Available"),
            ("dispensed", "Dispensed"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="draft",
        copy=False,
        index=True,
        tracking=True,
    )
    workflow_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("waiting", "Waiting"),
            ("ready", "Ready"),
            ("done", "Done"),
        ],
        string="Status",
        compute="_compute_workflow_and_payment_status",
    )
    payment_status = fields.Selection(
        [
            ("not_ready", "Not Ready for Payment"),
            ("awaiting_payment", "Awaiting POS Payment"),
            ("paid_balance_open", "Paid — Remaining Fill Open"),
            ("paid", "Paid"),
            ("not_pos", "Not Paid Through POS"),
            ("cancelled", "Cancelled"),
        ],
        string="Payment Status",
        compute="_compute_workflow_and_payment_status",
    )
    approved_by_id = fields.Many2one("pharmacy.staff.profile", readonly=True, copy=False, tracking=True)
    approved_at = fields.Datetime(readonly=True, copy=False, tracking=True)
    cancellation_reason = fields.Text(copy=False, tracking=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        readonly=True,
    )
    amount_untaxed = fields.Monetary(
        compute="_compute_amounts",
        currency_field="currency_id",
        string="Untaxed Amount",
    )
    amount_tax = fields.Monetary(
        compute="_compute_amounts",
        currency_field="currency_id",
        string="Taxes",
    )
    amount_total = fields.Monetary(
        compute="_compute_amounts",
        currency_field="currency_id",
        string="Total",
    )
    active = fields.Boolean(default=True)

    _refills_nonnegative = models.Constraint(
        "check(refills_allowed >= 0)",
        "Refills allowed cannot be negative.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            temporary = self.env["ir.sequence"].next_by_code("noels.pharmacy.prescription.temp")
            values.setdefault("temporary_reference", temporary)
            if values.get("name", _("New")) == _("New"):
                values["name"] = temporary
            if values.get("patient_id") and not values.get("purchaser_partner_id"):
                patient = self.env["pharmacy.patient"].browse(values["patient_id"])
                values["purchaser_partner_id"] = patient.partner_id.id
        return super().create(vals_list)

    @api.onchange("patient_id")
    def _onchange_patient_id(self):
        if self.patient_id:
            self.purchaser_partner_id = self.patient_id.partner_id
            if not self.prescriber_id and self.patient_id.primary_doctor_id:
                self.prescriber_id = self.patient_id.primary_doctor_id

    @api.depends(
        "patient_id.allergy_status",
        "patient_id.allergy_ids.active",
        "patient_id.allergy_ids.allergen_name",
        "patient_id.allergy_ids.severity",
    )
    def _compute_patient_allergy_summary(self):
        for prescription in self:
            allergies = prescription.patient_id.allergy_ids.filtered("active")
            if prescription.patient_id.allergy_status == "none":
                prescription.patient_allergy_summary = _("No Known Drug Allergies")
            elif allergies:
                prescription.patient_allergy_summary = ", ".join(
                    "%s (%s)" % (
                        allergy.allergen_name,
                        dict(allergy._fields["severity"].selection).get(allergy.severity),
                    )
                    for allergy in allergies
                )
            else:
                prescription.patient_allergy_summary = _("Allergy status not confirmed")

    @api.depends("dispensing_ids", "dispensing_ids.state", "dispensing_ids.backorder_id")
    def _compute_dispensing_count(self):
        counts = self.env["pharmacy.dispensing"]._read_group(
            [("prescription_id", "in", self.ids)],
            ["prescription_id"],
            ["__count"],
        )
        mapped = {prescription.id: count for prescription, count in counts}
        for prescription in self:
            prescription.dispensing_count = mapped.get(prescription.id, 0)
            prescription.partial_fill_document_count = len(
                prescription.dispensing_ids.filtered(
                    lambda dispensing: dispensing.backorder_id
                    and dispensing.state in ("draft", "ready")
                )
            )

    @api.depends("dispensing_ids.state")
    def _compute_has_ready_dispensing(self):
        for prescription in self:
            prescription.has_ready_dispensing = any(
                dispensing.state == "ready"
                for dispensing in prescription.dispensing_ids
            )
            prescription.has_printable_dispensing = any(
                dispensing.state in ("ready", "confirmed")
                for dispensing in prescription.dispensing_ids
            )

    @api.depends(
        "state",
        "partial_fill_open",
        "dispensing_ids.state",
        "dispensing_ids.source_type",
    )
    def _compute_workflow_and_payment_status(self):
        for prescription in self:
            ready = prescription.dispensing_ids.filtered(
                lambda dispensing: dispensing.state == "ready"
            )
            confirmed = prescription.dispensing_ids.filtered(
                lambda dispensing: dispensing.state == "confirmed"
            )
            paid_pos = confirmed.filtered(
                lambda dispensing: dispensing.source_type == "pos"
            )

            if prescription.state == "cancelled":
                prescription.workflow_state = False
                prescription.payment_status = "cancelled"
                continue
            if prescription.state == "dispensed":
                prescription.workflow_state = "done"
            elif ready:
                prescription.workflow_state = "ready"
            elif prescription.state == "draft":
                prescription.workflow_state = "draft"
            else:
                prescription.workflow_state = "waiting"

            if paid_pos:
                prescription.payment_status = (
                    "paid_balance_open"
                    if prescription.partial_fill_open
                    else "paid"
                )
            elif ready:
                prescription.payment_status = "awaiting_payment"
            elif confirmed:
                prescription.payment_status = "not_pos"
            else:
                prescription.payment_status = "not_ready"

    @api.depends("line_ids.price_subtotal", "line_ids.price_total")
    def _compute_amounts(self):
        for prescription in self:
            prescription.amount_untaxed = sum(prescription.line_ids.mapped("price_subtotal"))
            prescription.amount_total = sum(prescription.line_ids.mapped("price_total"))
            prescription.amount_tax = prescription.amount_total - prescription.amount_untaxed

    @api.depends("clinical_alert_ids", "clinical_alert_ids.status")
    def _compute_alert_count(self):
        for prescription in self:
            prescription.alert_count = len(
                prescription.clinical_alert_ids.filtered(lambda alert: alert.status != "superseded")
            )

    @api.depends(
        "line_ids.remaining_qty",
        "line_ids.partial_fill_qty",
        "line_ids.product_id",
        "dispensing_ids.state",
        "dispensing_ids.dispensed_at",
    )
    def _compute_follow_up_summary(self):
        for prescription in self:
            remaining_lines = prescription.line_ids.filtered(lambda line: line.remaining_qty > 0)
            prescription.remaining_total_qty = sum(remaining_lines.mapped("remaining_qty"))
            partial_lines = prescription.line_ids.filtered(lambda line: line.partial_fill_qty > 0)
            prescription.partial_fill_open = bool(partial_lines)
            prescription.partial_fill_remaining_qty = sum(partial_lines.mapped("partial_fill_qty"))
            prescription.outstanding_medicines = ", ".join(
                "%s: %s" % (line.product_id.display_name, line.partial_fill_qty)
                for line in partial_lines
            )
            confirmed_dates = prescription.dispensing_ids.filtered(
                lambda dispensing: dispensing.state == "confirmed" and dispensing.dispensed_at
            ).mapped("dispensed_at")
            prescription.last_dispensed_at = max(confirmed_dates, default=False)

    @api.constrains("prescription_date", "valid_until")
    def _check_valid_until(self):
        for prescription in self:
            if prescription.valid_until and prescription.valid_until < prescription.prescription_date:
                raise ValidationError(_("The prescription valid-until date cannot precede its issue date."))

    def write(self, values):
        protected = {
            "patient_id",
            "purchaser_partner_id",
            "prescriber_id",
            "prescription_date",
            "valid_until",
            "external_reference",
            "source_type",
            "refills_allowed",
        }
        if protected.intersection(values) and any(record.state != "draft" for record in self):
            raise UserError(_("Return the prescription to Draft before changing its clinical details."))
        return super().write(values)

    def _validate_for_review(self):
        for prescription in self:
            if not prescription.line_ids:
                raise UserError(_("Add at least one medicine before submitting the prescription."))
            regulated = prescription.line_ids.filtered(
                lambda line: line.product_id.product_tmpl_id.pharmacy_rx_required
            )
            if regulated and not prescription.prescriber_id:
                raise UserError(_("A prescriber is required for prescription medicines."))

    def _validate_dispensing_details(self):
        for prescription in self:
            missing_directions = prescription.line_ids.filtered(
                lambda line: not line.dispensing_instructions or line.directions_pending
            )
            if missing_directions:
                raise UserError(_("Confirm the dispensing instructions for every medicine before approval."))

    def action_submit(self):
        for prescription in self:
            if prescription.state != "draft":
                continue
            prescription._validate_for_review()
            prescription.action_run_clinical_checks()
            prescription.write({"state": "awaiting_review"})
        return True

    def _current_staff_profile(self):
        self.ensure_one()
        Staff = self.env["pharmacy.staff.profile"]
        staff = Staff.search(
            [
                ("user_id", "=", self.env.user.id),
                ("company_id", "=", self.company_id.id),
                ("active", "=", True),
            ],
            limit=1,
        )
        is_system_administrator = self.env.user.has_group("base.group_system")
        if staff and (
            not is_system_administrator
            or staff.role in ("pharmacist", "manager")
        ):
            return staff
        if not is_system_administrator:
            return staff

        # Odoo administrators must never be blocked by pharmacy-role setup.
        # Keep the clinical audit complete by transparently restoring or
        # creating a manager profile for the current administrator.
        if not staff:
            staff = Staff.sudo().with_context(active_test=False).search(
                [
                    ("user_id", "=", self.env.user.id),
                    ("company_id", "=", self.company_id.id),
                ],
                limit=1,
            )
        if staff:
            staff.write({"active": True, "role": "manager"})
            return staff

        words = [word for word in (self.env.user.name or "Administrator").split() if word]
        base_initials = "".join(word[0] for word in words).upper()[:6] or "ADMIN"
        initials = base_initials
        suffix = 1
        while Staff.sudo().with_context(active_test=False).search_count(
            [
                ("initials", "=", initials),
                ("company_id", "=", self.company_id.id),
            ]
        ):
            suffix += 1
            initials = "%s%s" % (base_initials[: 10 - len(str(suffix))], suffix)
        return Staff.sudo().create(
            {
                "user_id": self.env.user.id,
                "initials": initials,
                "role": "manager",
                "company_id": self.company_id.id,
                "active": True,
            }
        )

    def action_approve(self):
        for prescription in self:
            if prescription.state != "awaiting_review":
                raise UserError(_("Only prescriptions awaiting review can be approved."))
            staff = prescription._current_staff_profile()
            if not staff or staff.role not in ("pharmacist", "manager"):
                raise UserError(_("An active pharmacist or pharmacy manager profile is required."))
            prescription._validate_dispensing_details()
            blocking = prescription.clinical_alert_ids.filtered(
                lambda alert: alert.severity == "blocking"
                and alert.status in ("open", "acknowledged")
            )
            if blocking:
                raise UserError(_("Resolve or formally override all blocking clinical alerts before approval."))
            prescription.write(
                {
                    "state": "approved",
                    "approved_by_id": staff.id,
                    "approved_at": fields.Datetime.now(),
                }
            )
        return True

    def action_reset_to_draft(self):
        for prescription in self:
            if prescription.state not in ("awaiting_review", "approved"):
                raise UserError(_("Only un-dispensed prescriptions can return to Draft."))
            if prescription.dispensing_ids.filtered(lambda record: record.state == "confirmed"):
                raise UserError(_("A prescription with confirmed dispensing cannot return to Draft."))
            if prescription.dispensing_ids.filtered(lambda record: record.state == "ready"):
                raise UserError(_("Return the prepared fill to Draft before changing this prescription."))
            prescription.write(
                {
                    "state": "draft",
                    "approved_by_id": False,
                    "approved_at": False,
                }
            )
        return True

    def action_cancel(self):
        for prescription in self:
            if not prescription.cancellation_reason:
                raise UserError(_("Enter a cancellation reason before cancelling the prescription."))
            if prescription.dispensing_ids.filtered(lambda record: record.state == "confirmed"):
                raise UserError(_("Reverse confirmed dispensing records before cancelling the prescription."))
            if prescription.dispensing_ids.filtered(lambda record: record.state == "ready"):
                raise UserError(_("Return the POS-ready fill to preparation before cancelling the prescription."))
            if prescription.dispensing_ids.filtered(lambda record: record.state == "draft"):
                raise UserError(_("Delete or complete draft dispensing preparations before cancelling the prescription."))
            prescription.write({"state": "cancelled"})
        return True

    def _assign_permanent_number(self):
        for prescription in self:
            if prescription.name == prescription.temporary_reference:
                permanent = self.env["ir.sequence"].next_by_code("noels.pharmacy.prescription")
                if not permanent:
                    raise UserError(_("The prescription sequence is not configured."))
                prescription.write({"name": permanent})

    def _update_dispensing_state(self):
        for prescription in self:
            if prescription.state == "cancelled":
                continue
            remaining = prescription.line_ids.filtered(
                lambda line: not float_is_zero(
                    line.remaining_qty,
                    precision_rounding=line.product_id.uom_id.rounding,
                )
            )
            confirmed = prescription.dispensing_ids.filtered(lambda record: record.state == "confirmed")
            if not confirmed:
                target = "approved" if prescription.approved_by_id else "awaiting_review"
            elif remaining:
                target = "partially_dispensed"
            else:
                target = "dispensed"
            values = {"state": target}
            if target == "partially_dispensed":
                if prescription.partial_fill_open:
                    values["follow_up_status"] = "pending"
                    values["follow_up_date"] = fields.Date.add(
                        fields.Date.context_today(prescription),
                        days=2,
                    )
                else:
                    values.update(
                        {
                            "follow_up_status": "not_required",
                            "follow_up_date": False,
                        }
                    )
            elif target == "dispensed":
                values.update(
                    {
                        "follow_up_status": "completed",
                        "follow_up_date": False,
                    }
                )
            prescription.with_context(skip_pharmacy_state_guard=True).write(values)

    def _record_follow_up(self, channel):
        now = fields.Datetime.now()
        for prescription in self:
            if prescription.state != "partially_dispensed":
                raise UserError(_("Follow-up is only available for partially filled prescriptions."))
            if not prescription.partial_fill_open:
                raise UserError(_("This prescription has refill balance, but no partially supplied fill to follow up."))
            prescription.write(
                {
                    "follow_up_status": "contacted",
                    "follow_up_count": prescription.follow_up_count + 1,
                    "last_follow_up_at": now,
                    "last_follow_up_by_id": self.env.user.id,
                }
            )
            prescription.message_post(
                body=_("Partial-fill follow-up recorded by %s using %s. Outstanding: %s")
                % (
                    self.env.user.display_name,
                    channel,
                    prescription.outstanding_medicines,
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_mark_follow_up_contacted(self):
        return self._record_follow_up(_("Phone / WhatsApp"))

    def action_send_partial_fill_notification(self):
        template = self.env.ref("noels_pharmacy.mail_template_partial_fill_notification")
        for prescription in self:
            if not prescription.patient_email:
                raise UserError(_("Add an email address to the patient before sending a notification."))
            template.send_mail(prescription.id, force_send=True)
        return self._record_follow_up(_("Email"))

    def action_view_dispensing(self):
        self.ensure_one()
        action = self.env.ref("noels_pharmacy.action_pharmacy_dispensing").read()[0]
        action["domain"] = [("prescription_id", "=", self.id)]
        action["context"] = {"default_prescription_id": self.id}
        return action

    def action_view_partial_fill_documents(self):
        self.ensure_one()
        action = self.env.ref("noels_pharmacy.action_pharmacy_partial_fills").read()[0]
        action["domain"] = [
            ("prescription_id", "=", self.id),
            ("backorder_id", "!=", False),
            ("state", "in", ("draft", "ready")),
        ]
        return action

    def action_view_alerts(self):
        self.ensure_one()
        action = self.env.ref("noels_pharmacy.action_pharmacy_clinical_alert").read()[0]
        action["domain"] = [("prescription_id", "=", self.id)]
        return action

    def action_print_labels(self):
        self.ensure_one()
        prepared = self.dispensing_ids.filtered(
            lambda dispensing: dispensing.state in ("ready", "confirmed")
        ).sorted("id", reverse=True)[:1]
        if not prepared:
            raise UserError(_("Prepare this prescription for POS before printing medication labels."))
        return prepared.action_print_labels()

    def _get_or_create_prepared_dispensing(
        self,
        prepared_lines=None,
        label_size=None,
        label_patient_address=None,
        remaining_fill_policy=None,
    ):
        self.ensure_one()
        existing_ready = self.dispensing_ids.filtered(
            lambda dispensing: dispensing.state == "ready"
        ).sorted("id", reverse=True)[:1]
        if existing_ready:
            return existing_ready
        existing_draft = self.dispensing_ids.filtered(
            lambda dispensing: dispensing.state == "draft"
        ).sorted("id", reverse=True)[:1]
        staff = self._current_staff_profile()
        if not staff or staff.role not in ("pharmacist", "manager"):
            raise UserError(_("An active pharmacist or pharmacy manager profile is required."))
        if prepared_lines is None:
            prepared_lines = []
            Expiry = self.env["pharmacy.expiry.record"]
            lines_to_prepare = self.line_ids.filtered(
                lambda item: item.current_available_qty > 0
                and item.dispense_qty > 0
                and (not self.partial_fill_open or item.partial_fill_qty > 0)
            )
            for line in lines_to_prepare:
                product = line.substituted_product_id or line.product_id
                label_name = product._pharmacy_label_name()
                expiry_record = Expiry.find_earliest_available(
                    product, self.company_id
                )
                prepared_lines.append(
                    {
                        "prescription_line_id": line.id,
                        "product_id": product.id,
                        "medication_label_name": label_name,
                        "quantity": line.dispense_qty,
                        "product_uom_id": product.uom_id.id,
                        "dispensing_instructions": line.dispensing_instructions,
                        "expiry_record_id": expiry_record.id,
                        "expiry_date": expiry_record.expiry_date,
                    }
                )
        commands = [fields.Command.create(values) for values in prepared_lines]
        if not commands:
            raise UserError(_("This prescription has no remaining quantity to prepare."))
        values = {
            "prescription_id": self.id,
            "pharmacist_id": staff.id,
            "source_type": "pos",
            "label_patient_address": (
                label_patient_address
                or self.patient_id.partner_id.contact_address
            ),
            "line_ids": commands,
        }
        if label_size:
            values["label_size"] = label_size
        if remaining_fill_policy:
            values["remaining_fill_policy"] = remaining_fill_policy
        if existing_draft:
            existing_draft.line_ids.unlink()
            existing_draft.write(values)
            return existing_draft
        return self.env["pharmacy.dispensing"].create(values)

    def action_approve_prepare_print(self):
        """Backward-compatible entry point for the simplified Edit action."""
        return self.action_edit_dispensing_details()

    def action_edit_dispensing_details(self):
        """Open the current unpaid fill for editing without adding workflow steps."""
        self.ensure_one()
        if self.state not in ("draft", "awaiting_review", "approved", "partially_dispensed"):
            raise UserError(_("Only an open prescription can be edited."))
        open_partial_fill = self.dispensing_ids.filtered(
            lambda dispensing: dispensing.backorder_id
            and dispensing.state in ("draft", "ready")
        ).sorted("id")[:1]
        if open_partial_fill:
            if open_partial_fill.state == "ready":
                open_partial_fill.action_return_to_preparation()
            return self.env["pharmacy.dispensing.prepare.wizard"].open_for_prescription(
                self,
                dispensing=open_partial_fill,
            )
        current = self.dispensing_ids.filtered(
            lambda dispensing: not dispensing.backorder_id
            and dispensing.state in ("draft", "ready")
        ).sorted("id", reverse=True)[:1]
        if current and current.state == "ready":
            current.action_return_to_preparation()
        return self.env["pharmacy.dispensing.prepare.wizard"].open_for_prescription(
            self,
            dispensing=current,
        )

    def action_prepare_balance_and_print(self):
        return self.action_approve_prepare_print()

    def action_open_partial_fill(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Prepare Partial Fill"),
            "res_model": "pharmacy.prescription",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }

    def action_prepare_for_pos(self):
        self.ensure_one()
        if self.state not in ("approved", "partially_dispensed"):
            raise UserError(_("Approve the prescription before preparing it for POS."))
        dispensing = self._get_or_create_prepared_dispensing()
        return {
            "type": "ir.actions.act_window",
            "name": _("Prepare Prescription for POS"),
            "res_model": "pharmacy.dispensing",
            "view_mode": "form",
            "res_id": dispensing.id,
        }

    def unlink(self):
        if any(record.state != "draft" for record in self):
            raise UserError(_("Only draft prescriptions can be deleted. Cancel confirmed records instead."))
        return super().unlink()


class PharmacyPrescriptionLine(models.Model):
    _name = "pharmacy.prescription.line"
    _description = "Prescription Medicine"
    _inherit = ["pharmacy.audit.mixin"]
    _order = "sequence, id"

    _pharmacy_audit_fields = (
        "prescription_id",
        "product_id",
        "prescribed_qty",
        "dispense_qty",
        "price_unit",
        "tax_ids",
        "dose",
        "route",
        "frequency",
        "duration",
        "dispensing_instructions",
        "directions_pending",
        "caution_instructions",
        "substituted_product_id",
        "substitution_reason",
    )

    sequence = fields.Integer(default=10)
    prescription_id = fields.Many2one(
        "pharmacy.prescription",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="prescription_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(
        related="prescription_id.company_id.currency_id",
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        "product.product",
        string="Prescribed Medicine",
        required=True,
        ondelete="restrict",
        domain="[('product_tmpl_id.is_pharmacy_item', '=', True)]",
    )
    substituted_product_id = fields.Many2one(
        "product.product",
        string="Medicine Supplied Instead",
        ondelete="restrict",
        domain="[('product_tmpl_id.is_pharmacy_item', '=', True)]",
    )
    substitution_reason = fields.Char()
    prescribed_qty = fields.Float(required=True, default=1.0, digits="Product Unit of Measure")
    dispense_qty = fields.Float(
        string="Qty Dispensed",
        default=1.0,
        digits="Product Unit of Measure",
        help="Quantity being prepared for the current supply. Confirmed history remains in the dispensing log.",
    )
    price_unit = fields.Monetary(
        string="Unit Price",
        currency_field="currency_id",
        help="Estimated selling price captured from the medicine. POS applies the final pricelist and taxes.",
    )
    tax_ids = fields.Many2many(
        "account.tax",
        "pharmacy_prescription_line_tax_rel",
        "prescription_line_id",
        "tax_id",
        string="Taxes",
        check_company=True,
        domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', company_id)]",
        help="Customer taxes copied from the medicine. POS calculates the final taxes at checkout.",
    )
    price_subtotal = fields.Monetary(
        compute="_compute_price_subtotal",
        string="Subtotal",
        currency_field="currency_id",
        store=True,
    )
    price_total = fields.Monetary(
        compute="_compute_price_subtotal",
        string="Total",
        currency_field="currency_id",
        store=True,
    )
    refills_allowed = fields.Integer(related="prescription_id.refills_allowed", store=True)
    qty_dispensed = fields.Float(compute="_compute_quantities", store=True, digits="Product Unit of Measure")
    closed_unfilled_qty = fields.Float(
        compute="_compute_quantities",
        store=True,
        string="Closed Unfilled Quantity",
        digits="Product Unit of Measure",
        help="Quantity intentionally closed instead of being carried to a Remaining Fill.",
    )
    remaining_qty = fields.Float(compute="_compute_quantities", store=True, digits="Product Unit of Measure")
    current_available_qty = fields.Float(
        compute="_compute_current_fill",
        string="Available for Current Fill",
        digits="Product Unit of Measure",
    )
    current_remaining_qty = fields.Float(
        compute="_compute_current_fill",
        string="Remaining Qty",
        digits="Product Unit of Measure",
    )
    partial_fill_qty = fields.Float(
        compute="_compute_quantities",
        store=True,
        string="Open Partial Balance",
        digits="Product Unit of Measure",
    )
    dispensing_line_ids = fields.One2many("pharmacy.dispensing.line", "prescription_line_id")
    balance_closure_ids = fields.One2many(
        "pharmacy.dispensing.balance.closure",
        "prescription_line_id",
        string="Closed Unfilled Balances",
    )
    dose = fields.Char()
    route = fields.Selection(
        [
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
    )
    frequency = fields.Char()
    duration = fields.Char()
    dispensing_instructions = fields.Text()
    directions_pending = fields.Boolean(
        string="Directions Need Confirmation",
        default=False,
        help="The directions were prefilled and must be checked against the prescription before review.",
    )
    caution_instructions = fields.Text()

    @api.depends("dispense_qty", "price_unit", "tax_ids")
    def _compute_price_subtotal(self):
        for line in self:
            taxes = line.tax_ids.compute_all(
                line.price_unit,
                currency=line.currency_id,
                quantity=line.dispense_qty,
                product=line.product_id,
                partner=line.prescription_id.purchaser_partner_id,
            )
            line.price_subtotal = taxes["total_excluded"]
            line.price_total = taxes["total_included"]

    @api.depends("prescribed_qty", "dispense_qty", "remaining_qty", "partial_fill_qty")
    def _compute_current_fill(self):
        for line in self:
            available = min(
                line.prescribed_qty,
                line.partial_fill_qty or line.remaining_qty,
            )
            line.current_available_qty = max(available, 0.0)
            line.current_remaining_qty = max(available - line.dispense_qty, 0.0)

    @api.depends(
        "prescribed_qty",
        "refills_allowed",
        "dispensing_line_ids.quantity",
        "dispensing_line_ids.dispensing_id.state",
        "balance_closure_ids.quantity",
        "balance_closure_ids.dispensing_id.state",
        "prescription_id.dispensing_ids.state",
    )
    def _compute_quantities(self):
        for line in self:
            line.qty_dispensed = sum(
                line.dispensing_line_ids.filtered(
                    lambda dispensing_line: dispensing_line.dispensing_id.state == "confirmed"
                ).mapped("quantity")
            )
            line.closed_unfilled_qty = sum(
                line.balance_closure_ids.filtered(
                    lambda closure: closure.dispensing_id.state == "confirmed"
                ).mapped("quantity")
            )
            total_prescribed = line.prescribed_qty * (1 + max(line.refills_allowed, 0))
            accounted_qty = line.qty_dispensed + line.closed_unfilled_qty
            line.remaining_qty = max(total_prescribed - accounted_qty, 0.0)
            confirmed_fill_exists = bool(
                line.prescription_id.dispensing_ids.filtered(
                    lambda dispensing: dispensing.state == "confirmed"
                )
            )
            if line.prescribed_qty and accounted_qty:
                completed_fills = int(accounted_qty / line.prescribed_qty)
                current_fill_supplied = accounted_qty - (completed_fills * line.prescribed_qty)
                if float_is_zero(
                    current_fill_supplied,
                    precision_rounding=line.product_id.uom_id.rounding,
                ):
                    line.partial_fill_qty = 0.0
                else:
                    line.partial_fill_qty = min(
                        line.prescribed_qty - current_fill_supplied,
                        line.remaining_qty,
                    )
            elif confirmed_fill_exists and line.remaining_qty:
                line.partial_fill_qty = min(line.prescribed_qty, line.remaining_qty)
            else:
                line.partial_fill_qty = 0.0

    @api.onchange("product_id")
    def _onchange_product_id(self):
        if not self.product_id:
            return
        template = self.product_id.product_tmpl_id
        self.price_unit = self.product_id.lst_price
        taxes = self.product_id.taxes_id.filtered_domain(
            self.env["account.tax"]._check_company_domain(
                self.company_id or self.env.company
            )
        )
        fiscal_position = self.prescription_id.purchaser_partner_id.property_account_position_id
        self.tax_ids = fiscal_position.map_tax(taxes) if fiscal_position else taxes
        self.route = template.pharmacy_default_route
        self.dispensing_instructions = template.pharmacy_default_directions
        self.directions_pending = True
        self.caution_instructions = template.pharmacy_default_caution

    @api.onchange("prescribed_qty")
    def _onchange_prescribed_qty(self):
        if self.prescribed_qty > 0:
            self.dispense_qty = self.prescribed_qty

    @api.onchange("dispensing_instructions")
    def _onchange_dispensing_instructions(self):
        if self.dispensing_instructions:
            self.directions_pending = False

    @api.constrains("prescribed_qty", "dispense_qty")
    def _check_prescribed_qty(self):
        if any(line.prescribed_qty <= 0 for line in self):
            raise ValidationError(_("Prescribed quantity must be greater than zero."))
        if any(line.dispense_qty < 0 for line in self):
            raise ValidationError(_("Qty Dispensed cannot be negative."))
        for line in self:
            if line.dispense_qty > line.current_available_qty:
                raise ValidationError(
                    _("Qty Dispensed for %s cannot exceed %s for the current fill.")
                    % (line.product_id.display_name, line.current_available_qty)
                )

    @api.constrains("substituted_product_id", "substitution_reason")
    def _check_substitution_reason(self):
        for line in self:
            if line.substituted_product_id and not line.substitution_reason:
                raise ValidationError(_("Record the reason for every medicine substitution."))

    @api.constrains("product_id", "substituted_product_id")
    def _check_pharmacy_medicines(self):
        for line in self:
            products = line.product_id | line.substituted_product_id
            if any(not product.product_tmpl_id.is_pharmacy_item for product in products):
                raise ValidationError(
                    _("Prescription and partial-fill processing is only available for products marked Pharmacy Medicine.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        Product = self.env["product.product"]
        for values in vals_list:
            product = Product.browse(values.get("product_id")).exists()
            if product and "price_unit" not in values:
                values["price_unit"] = product.lst_price
            if product and "tax_ids" not in values:
                prescription = self.env["pharmacy.prescription"].browse(
                    values.get("prescription_id")
                )
                taxes = product.taxes_id.filtered_domain(
                    self.env["account.tax"]._check_company_domain(
                        prescription.company_id or self.env.company
                    )
                )
                fiscal_position = prescription.purchaser_partner_id.property_account_position_id
                if fiscal_position:
                    taxes = fiscal_position.map_tax(taxes)
                values["tax_ids"] = [fields.Command.set(taxes.ids)]
            if "dispense_qty" not in values and values.get("prescribed_qty"):
                values["dispense_qty"] = values["prescribed_qty"]
        prescriptions = self.env["pharmacy.prescription"].browse(
            [values.get("prescription_id") for values in vals_list if values.get("prescription_id")]
        )
        if any(record.state != "draft" for record in prescriptions):
            raise UserError(_("Medicines can only be added while the prescription is in Draft."))
        return super().create(vals_list)

    def write(self, values):
        current_fill_only = set(values) <= {"dispense_qty"}
        editable_fill_states = {"draft", "awaiting_review", "approved", "partially_dispensed"}
        if current_fill_only and not self.env.context.get("allow_pharmacy_dispensing_details"):
            if any(line.prescription_id.state not in editable_fill_states for line in self):
                raise UserError(_("Qty Dispensed cannot be changed in this prescription status."))
            if any(
                line.prescription_id.dispensing_ids.filtered(
                    lambda dispensing: dispensing.state == "ready"
                )
                for line in self
            ):
                raise UserError(_("Return the unpaid POS preparation to Draft before changing Qty Dispensed."))
        elif (
            not self.env.context.get("allow_pharmacy_dispensing_details")
            and any(line.prescription_id.state != "draft" for line in self)
        ):
            raise UserError(_("Return the prescription to Draft before changing medicine lines."))
        return super().write(values)

    def unlink(self):
        if any(line.prescription_id.state != "draft" for line in self):
            raise UserError(_("Medicine lines on reviewed prescriptions cannot be deleted."))
        return super().unlink()
