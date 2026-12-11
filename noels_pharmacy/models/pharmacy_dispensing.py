import uuid

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare


class PharmacyDispensing(models.Model):
    _name = "pharmacy.dispensing"
    _description = "Pharmacy Dispensing"
    _inherit = ["mail.thread", "mail.activity.mixin", "pharmacy.audit.mixin"]
    _order = "dispensed_at desc, id desc"

    _pharmacy_audit_fields = (
        "name",
        "prescription_id",
        "backorder_id",
        "pharmacist_id",
        "dispensed_at",
        "source_type",
        "source_reference",
        "checkout_barcode",
        "checkout_order_uuid",
        "prepared_at",
        "label_size",
        "label_patient_address",
        "label_print_count",
        "remaining_fill_policy",
        "state",
        "reversal_reason",
    )

    name = fields.Char(required=True, readonly=True, copy=False, default=lambda self: _("New"), index=True)
    prescription_id = fields.Many2one(
        "pharmacy.prescription",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    backorder_id = fields.Many2one(
        "pharmacy.dispensing",
        string="Previous Fill",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index=True,
        tracking=True,
        help="Previous partial-fill document that created this remaining balance.",
    )
    backorder_ids = fields.One2many(
        "pharmacy.dispensing",
        "backorder_id",
        string="Partial Fill Documents",
    )
    backorder_count = fields.Integer(compute="_compute_backorder_summary")
    outstanding_quantity = fields.Float(
        compute="_compute_backorder_summary",
        string="Remaining Quantity",
        digits="Product Unit of Measure",
    )
    patient_id = fields.Many2one(related="prescription_id.patient_id", store=True, index=True)
    patient_phone = fields.Char(related="prescription_id.patient_phone", string="Patient Phone")
    patient_email = fields.Char(related="prescription_id.patient_email", string="Patient Email")
    follow_up_status = fields.Selection(
        related="prescription_id.follow_up_status",
        string="Follow-up Status",
    )
    follow_up_date = fields.Date(
        related="prescription_id.follow_up_date",
        string="Follow-up Due",
    )
    follow_up_count = fields.Integer(related="prescription_id.follow_up_count")
    prescriber_id = fields.Many2one(related="prescription_id.prescriber_id", store=True, index=True)
    pharmacist_id = fields.Many2one(
        "pharmacy.staff.profile",
        required=True,
        ondelete="restrict",
        tracking=True,
    )
    pharmacist_initials = fields.Char(related="pharmacist_id.initials", store=True)
    prepared_at = fields.Datetime(readonly=True, copy=False, tracking=True)
    dispensed_at = fields.Datetime(readonly=True, copy=False, tracking=True)
    source_type = fields.Selection(
        [
            ("manual", "Pharmacy Backend"),
            ("sale", "Sales"),
            ("pos", "Point of Sale"),
            ("website", "Website"),
        ],
        required=True,
        default="manual",
        tracking=True,
    )
    source_reference = fields.Char(index=True, tracking=True)
    checkout_barcode = fields.Char(
        string="POS Checkout Barcode",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
        help="Secure fill-level barcode scanned at POS to load this prepared prescription.",
    )
    checkout_order_uuid = fields.Char(
        string="POS Checkout Order UUID",
        readonly=True,
        copy=False,
        index=True,
    )
    label_size = fields.Selection(
        [
            ("3x2", "3 × 2 inch (76.2 × 50.8 mm)"),
            ("4x2", "4 × 2 inch (101.6 × 50.8 mm)"),
        ],
        string="Medication Label Size",
        required=True,
        default="3x2",
        tracking=True,
        help="Default paper size used when medication labels are printed for this fill.",
    )
    label_patient_address = fields.Char(
        string="Patient Address for Label",
        tracking=True,
        help="Snapshot of the patient address printed on this fill's medication labels.",
    )
    label_print_count = fields.Integer(readonly=True, copy=False, default=0)
    last_label_printed_at = fields.Datetime(readonly=True, copy=False)
    last_label_printed_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    line_ids = fields.One2many("pharmacy.dispensing.line", "dispensing_id", copy=True)
    remaining_fill_policy = fields.Selection(
        [
            ("create", "Create Remaining Fill"),
            ("close", "Close Remaining Balance"),
        ],
        string="Short-Fill Decision",
        required=True,
        default="create",
        copy=False,
        tracking=True,
        help="Controls what happens to a short quantity when this fill is paid or confirmed.",
    )
    balance_closure_ids = fields.One2many(
        "pharmacy.dispensing.balance.closure",
        "dispensing_id",
        string="Closed Unfilled Balances",
        copy=False,
    )
    state = fields.Selection(
        [
            ("draft", "Draft / Preparing"),
            ("ready", "Ready for POS"),
            ("confirmed", "Paid / Dispensed"),
            ("reversed", "Reversed"),
        ],
        required=True,
        default="draft",
        copy=False,
        index=True,
        tracking=True,
    )
    reversal_reason = fields.Text(copy=False, tracking=True)
    reversed_at = fields.Datetime(readonly=True, copy=False)
    reversed_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    company_id = fields.Many2one(related="prescription_id.company_id", store=True, index=True)

    _checkout_barcode_unique = models.Constraint(
        "unique(checkout_barcode)",
        "A pharmacy checkout barcode must be unique.",
    )
    _checkout_order_uuid_unique = models.Constraint(
        "unique(checkout_order_uuid)",
        "A POS cart can only contain one prepared prescription.",
    )

    @api.depends("backorder_ids", "line_ids.quantity")
    def _compute_backorder_summary(self):
        for dispensing in self:
            dispensing.backorder_count = len(dispensing.backorder_ids)
            dispensing.outstanding_quantity = sum(dispensing.line_ids.mapped("quantity"))

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get("name", _("New")) == _("New"):
                values["name"] = self.env["ir.sequence"].next_by_code("noels.pharmacy.dispensing") or _("New")
            if values.get("prescription_id"):
                prescription = self.env["pharmacy.prescription"].browse(values["prescription_id"])
                values.setdefault(
                    "label_patient_address",
                    prescription.patient_id.partner_id.contact_address,
                )
                if not values.get("pharmacist_id"):
                    staff = prescription._current_staff_profile()
                    if staff:
                        values["pharmacist_id"] = staff.id
        return super().create(vals_list)

    @api.onchange("prescription_id")
    def _onchange_prescription_id(self):
        if not self.prescription_id:
            return
        staff = self.prescription_id._current_staff_profile()
        if staff:
            self.pharmacist_id = staff
        self.label_patient_address = (
            self.prescription_id.patient_id.partner_id.contact_address
        )
        existing = {line.prescription_line_id.id for line in self.line_ids}
        commands = []
        lines_to_prepare = self.prescription_id.line_ids.filtered(
            lambda item: item.remaining_qty > 0
            and item.dispense_qty > 0
            and (
                not self.prescription_id.partial_fill_open
                or item.partial_fill_qty > 0
            )
        )
        for line in lines_to_prepare:
            if line.id in existing:
                continue
            product = line.substituted_product_id or line.product_id
            label_name = product._pharmacy_label_name()
            expiry_record = self.env[
                "pharmacy.expiry.record"
            ].find_earliest_available(
                product,
                self.prescription_id.company_id,
            )
            commands.append(
                (
                    0,
                    0,
                    {
                        "prescription_line_id": line.id,
                        "product_id": product.id,
                        "medication_label_name": label_name,
                        "quantity": line.dispense_qty,
                        "product_uom_id": product.uom_id.id,
                        "dispensing_instructions": line.dispensing_instructions,
                        "expiry_record_id": expiry_record.id,
                        "expiry_date": expiry_record.expiry_date,
                    },
                )
            )
        self.line_ids = commands

    @api.model
    def _new_checkout_barcode(self):
        """Generate a scanner-friendly value without exposing patient information."""
        # Fifteen Code 128 characters remain crisp on the selected 3 x 2 inch
        # direct-thermal labels while retaining 48 random bits.
        return "NPX%s" % uuid.uuid4().hex[:12].upper()

    def _validate_prepared_lines(self):
        for dispensing in self:
            if dispensing.prescription_id.state not in ("approved", "partially_dispensed"):
                raise UserError(_("The prescription must be pharmacist-approved before preparation."))
            if dispensing.pharmacist_id.role not in ("pharmacist", "manager"):
                raise UserError(_("The responsible staff profile must be a pharmacist or pharmacy manager."))
            if not dispensing.line_ids:
                raise UserError(_("Add at least one medicine to the prepared fill."))
            for line in dispensing.line_ids:
                if line.quantity <= 0:
                    raise UserError(_("Every prepared quantity must be greater than zero."))
                if not line.dispensing_instructions or line.directions_pending:
                    raise UserError(
                        _("Confirm the dispensing directions for %s before preparation.")
                        % line.product_id.display_name
                    )
                if float_compare(
                    line.quantity,
                    line.prescription_line_id.remaining_qty,
                    precision_rounding=line.product_uom_id.rounding,
                ) > 0:
                    raise UserError(
                        _("The prepared quantity for %s exceeds the remaining prescription quantity.")
                        % line.product_id.display_name
                    )
                batch = line.expiry_record_id
                if batch and (
                    batch.product_id != line.product_id
                    or batch.company_id != dispensing.company_id
                    or batch.expiry_date != line.expiry_date
                ):
                    raise UserError(_("Match the medicine, batch and expiry before confirming this fill."))
                if line.product_id.product_tmpl_id.pharmacy_expiry_tracking:
                    if not line.expiry_date:
                        raise UserError(
                            _("Enter the expiry date for %s before generating its label.")
                            % line.product_id.display_name
                        )
                    if line.expiry_date < fields.Date.context_today(line):
                        raise UserError(
                            _("The expiry date entered for %s has already passed.")
                            % line.product_id.display_name
                        )
                if not line.medication_label_name:
                    raise UserError(
                        _("Enter the medication name and strength for %s.")
                        % line.product_id.display_name
                    )

    def action_ready_for_pos(self):
        """Lock the prepared fill, assign its barcode, and print medication labels."""
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Only a draft preparation can be marked ready for POS."))
        self._validate_prepared_lines()
        self.prescription_id._assign_permanent_number()
        for line in self.line_ids:
            line.with_context(
                skip_pharmacy_audit=True,
                allow_pharmacy_balance_snapshot=True,
            ).write(
                {
                    "remaining_after": max(
                        line.prescription_line_id.remaining_qty - line.quantity,
                        0.0,
                    )
                }
            )
        self.write(
            {
                "state": "ready",
                "source_type": "pos",
                "prepared_at": fields.Datetime.now(),
                "checkout_barcode": self._new_checkout_barcode(),
                "checkout_order_uuid": False,
            }
        )
        return self._label_report_action()

    def action_return_to_preparation(self):
        for dispensing in self:
            if dispensing.state != "ready" or dispensing.pos_order_id:
                raise UserError(_("Only an unpaid POS preparation can return to Draft."))
            dispensing.write(
                {
                    "state": "draft",
                    "prepared_at": False,
                    "checkout_barcode": False,
                    "checkout_order_uuid": False,
                }
            )
            dispensing.line_ids.with_context(
                skip_pharmacy_audit=True,
                allow_pharmacy_balance_snapshot=True,
            ).write({"remaining_after": 0.0})
        return True

    def action_print_labels(self):
        return self._label_report_action()

    def action_print_labels_3x2(self):
        return self._label_report_action("3x2")

    def action_print_labels_4x2(self):
        return self._label_report_action("4x2")

    def _label_report_xmlid(self, label_size=None):
        self.ensure_one()
        size = label_size or self.label_size
        if size == "4x2":
            return "noels_pharmacy.action_report_pharmacy_label_4x2"
        return "noels_pharmacy.action_report_pharmacy_label"

    def _label_report_action(self, label_size=None):
        self.ensure_one()
        if self.state not in ("ready", "confirmed"):
            raise UserError(_("Prepare or confirm this fill before printing its labels."))
        size = label_size or self.label_size
        self._log_label_print(size)
        # Medication labels are self-contained and must never open Odoo's
        # general document-layout configurator before printing.
        return self.env.ref(self._label_report_xmlid(size)).report_action(
            self.line_ids,
            config=False,
        )

    def _log_label_print(self, label_size=None):
        printed_at = fields.Datetime.now()
        for dispensing in self:
            size = label_size or dispensing.label_size
            size_label = dict(dispensing._fields["label_size"].selection).get(size, size)
            dispensing.with_context(skip_pharmacy_audit=True).write(
                {
                    "label_print_count": dispensing.label_print_count + 1,
                    "last_label_printed_at": printed_at,
                    "last_label_printed_by_id": self.env.user.id,
                }
            )
            dispensing.message_post(
                body=_("Medication labels (%s) printed by %s.")
                % (size_label, self.env.user.display_name),
                subtype_xmlid="mail.mt_note",
            )

    @api.model
    def _check_pos_checkout_access(self):
        if not self.env.user.has_group("point_of_sale.group_pos_user"):
            raise AccessError(_("Only an authorised Point of Sale user can scan prescription barcodes."))

    @api.model
    def pos_load_prepared_checkout(self, barcode, order_uuid):
        """Return a ready fill to POS and associate it with the current unsaved cart."""
        self._check_pos_checkout_access()
        barcode = (barcode or "").strip().upper()
        order_uuid = (order_uuid or "").strip()
        if not barcode or not order_uuid:
            return {"ok": False, "message": _("The prescription barcode or POS cart identifier is missing.")}
        dispensing = self.sudo().search(
            [
                ("checkout_barcode", "=", barcode),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
        )
        if not dispensing:
            return {"ok": False, "message": _("This is not a valid Noel's Pharmacy checkout barcode.")}
        if dispensing.state == "confirmed":
            return {"ok": False, "message": _("This prescription fill has already been paid and dispensed.")}
        if dispensing.state != "ready":
            return {"ok": False, "message": _("This prescription fill is not ready for POS checkout.")}
        prescription = dispensing.prescription_id
        if prescription.state not in ("approved", "partially_dispensed"):
            return {"ok": False, "message": _("This prescription is no longer approved for checkout.")}
        if prescription.valid_until and prescription.valid_until < fields.Date.context_today(self):
            return {"ok": False, "message": _("This prescription has expired and must be reviewed by the pharmacist.")}
        unavailable = dispensing.line_ids.filtered(
            lambda line: not line.product_id.product_tmpl_id.available_in_pos
        )
        if unavailable:
            return {
                "ok": False,
                "message": _("These prepared medicines are not enabled for POS: %s")
                % ", ".join(unavailable.mapped("product_id.display_name")),
            }
        other = self.sudo().search(
            [
                ("checkout_order_uuid", "=", order_uuid),
                ("id", "!=", dispensing.id),
                ("state", "=", "ready"),
            ],
            limit=1,
        )
        if other:
            return {"ok": False, "message": _("This POS cart already contains another prepared prescription.")}
        # The most recent scan owns the unpaid preparation. This permits recovery
        # when a POS cart was abandoned without creating a duplicate dispensing.
        dispensing.write({"checkout_order_uuid": order_uuid})
        return {
            "ok": True,
            "exists": True,
            "dispensing_id": dispensing.id,
            "prescription_id": prescription.id,
            "reference": prescription.name,
            "fill_reference": dispensing.name,
            "barcode": dispensing.checkout_barcode,
            "patient_name": prescription.patient_id.name,
            "purchaser_partner_id": prescription.purchaser_partner_id.id,
            "lines": [
                {
                    "product_id": line.product_id.id,
                    "name": line.product_id.display_name,
                    "quantity": line.quantity,
                    "instructions": line.dispensing_instructions,
                }
                for line in dispensing.line_ids
            ],
        }

    @api.model
    def pos_validate_checkout(self, order_uuid, lines):
        self._check_pos_checkout_access()
        dispensing = self.sudo().search(
            [
                ("checkout_order_uuid", "=", (order_uuid or "").strip()),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
        )
        if not dispensing:
            return {"ok": True, "prepared": False}
        if dispensing.state != "ready":
            return {"ok": False, "message": _("The prepared prescription is no longer available for payment.")}
        requested = {}
        for item in lines or []:
            product_id = int(item.get("product_id") or 0)
            quantity = max(float(item.get("quantity") or 0.0), 0.0)
            requested[product_id] = requested.get(product_id, 0.0) + quantity
        prepared = {}
        for line in dispensing.line_ids:
            prepared[line.product_id.id] = prepared.get(line.product_id.id, 0.0) + line.quantity
        for product_id, prepared_qty in prepared.items():
            product = self.env["product.product"].sudo().browse(product_id)
            cart_qty = requested.get(product_id, 0.0)
            if float_compare(
                cart_qty,
                prepared_qty,
                precision_rounding=product.uom_id.rounding,
            ) > 0:
                return {
                    "ok": False,
                    "message": _("The POS quantity for %s cannot exceed the prepared quantity of %s.")
                    % (product.display_name, prepared_qty),
                }
        prepared_product_ids = set(prepared)
        for product_id, cart_qty in requested.items():
            if product_id in prepared_product_ids or cart_qty <= 0:
                continue
            product = self.env["product.product"].sudo().browse(product_id).exists()
            if product and (
                product.product_tmpl_id.pharmacy_rx_required
                or product.product_tmpl_id.pharmacy_approval_required
            ):
                return {
                    "ok": False,
                    "message": _("%s is not covered by the loaded prescription.")
                    % product.display_name,
                }
        supplied_qty = sum(min(requested.get(product_id, 0.0), quantity) for product_id, quantity in prepared.items())
        if not supplied_qty:
            return {
                "ok": False,
                "message": _("Keep at least one prepared medicine in the cart, or start a normal POS order without loading this prescription."),
            }
        return {"ok": True, "prepared": True, "dispensing_id": dispensing.id}

    def _apply_pos_final_quantities(self, final_quantities):
        """Replace prepared quantities with the quantities present in the paid POS cart."""
        self.ensure_one()
        if self.state != "ready":
            raise ValidationError(_("Only a POS-ready prescription can receive final checkout quantities."))
        remaining_by_product = {
            int(product_id): max(float(quantity or 0.0), 0.0)
            for product_id, quantity in (final_quantities or {}).items()
        }
        prepared_by_product = {}
        for line in self.line_ids:
            prepared_by_product[line.product_id.id] = (
                prepared_by_product.get(line.product_id.id, 0.0) + line.quantity
            )
        for product_id, final_quantity in remaining_by_product.items():
            prepared_quantity = prepared_by_product.get(product_id)
            if prepared_quantity is None:
                product = self.env["product.product"].browse(product_id).exists()
                if product and (
                    product.product_tmpl_id.pharmacy_rx_required
                    or product.product_tmpl_id.pharmacy_approval_required
                ):
                    raise ValidationError(
                        _("%s is not covered by the loaded prescription.")
                        % product.display_name
                    )
                continue
            product = self.env["product.product"].browse(product_id)
            if float_compare(
                final_quantity,
                prepared_quantity,
                precision_rounding=product.uom_id.rounding,
            ) > 0:
                raise ValidationError(
                    _("The final quantity for %s exceeds the prepared prescription quantity.")
                    % product.display_name
                )

        adjustments = []
        supplied_total = 0.0
        for line in self.line_ids.sorted("id"):
            available = remaining_by_product.get(line.product_id.id, 0.0)
            final_quantity = min(available, line.quantity)
            remaining_by_product[line.product_id.id] = max(available - final_quantity, 0.0)
            supplied_total += final_quantity
            if float_compare(
                final_quantity,
                line.quantity,
                precision_rounding=line.product_uom_id.rounding,
            ) != 0:
                adjustments.append(
                    "%s: %s → %s"
                    % (line.product_id.display_name, line.quantity, final_quantity)
                )
                line.with_context(allow_pos_quantity_reconciliation=True).write(
                    {"quantity": final_quantity}
                )
        if not supplied_total:
            raise ValidationError(_("At least one prepared medicine must be supplied in the paid POS order."))
        if adjustments:
            self.message_post(
                body=_("POS final quantities applied before dispensing confirmation: %s")
                % "; ".join(adjustments),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def _get_partial_fill_values(self):
        """Capture the current-fill shortfall before confirmation changes balances."""
        self.ensure_one()
        confirmed_before = self.prescription_id.dispensing_ids.filtered(
            lambda dispensing: dispensing.state == "confirmed"
        )
        if self.backorder_id or confirmed_before:
            prescription_lines = self.line_ids.mapped("prescription_line_id")
        else:
            prescription_lines = self.prescription_id.line_ids
        values = []
        for prescription_line in prescription_lines:
            supplied_lines = self.line_ids.filtered(
                lambda line: line.prescription_line_id == prescription_line
            )
            supplied_quantity = sum(supplied_lines.mapped("quantity"))
            remaining = max(
                prescription_line.current_available_qty - supplied_quantity,
                0.0,
            )
            product = (
                supplied_lines[:1].product_id
                or prescription_line.substituted_product_id
                or prescription_line.product_id
            )
            if float_compare(
                remaining,
                0.0,
                precision_rounding=product.uom_id.rounding,
            ) <= 0:
                continue
            instructions = (
                supplied_lines[:1].dispensing_instructions
                or prescription_line.dispensing_instructions
                or product.product_tmpl_id.pharmacy_default_directions
            )
            label_name = (
                supplied_lines[:1].medication_label_name
                or product._pharmacy_label_name()
            )
            values.append(
                {
                    "prescription_line_id": prescription_line.id,
                    "product_id": product.id,
                    "medication_label_name": label_name,
                    "quantity": remaining,
                    "product_uom_id": product.uom_id.id,
                    "dispensing_instructions": instructions
                    or _("Directions to be confirmed"),
                    "directions_pending": not bool(instructions),
                }
            )
        return values

    def _create_partial_fill_document(self, line_values):
        self.ensure_one()
        if not line_values:
            return self.env["pharmacy.dispensing"]
        Expiry = self.env["pharmacy.expiry.record"]
        commands = []
        for values in line_values:
            product = self.env["product.product"].browse(values["product_id"])
            values = dict(values)
            expiry_record = Expiry.find_earliest_available(
                product,
                self.company_id,
            )
            values["expiry_record_id"] = expiry_record.id
            values["expiry_date"] = expiry_record.expiry_date
            commands.append(fields.Command.create(values))
        backorder_values = {
            "prescription_id": self.prescription_id.id,
            "backorder_id": self.id,
            "pharmacist_id": self.pharmacist_id.id,
            "source_type": self.source_type,
            "source_reference": _("Balance of %s") % self.name,
            "label_size": self.label_size,
            "label_patient_address": self.label_patient_address,
            "remaining_fill_policy": "create",
            "line_ids": commands,
        }
        if "sale_order_id" in self._fields and self.sale_order_id:
            backorder_values["sale_order_id"] = self.sale_order_id.id
        backorder = self.create(backorder_values)
        self.message_post(
            body=_("Partial fill %s was created for the remaining quantity.")
            % backorder.name,
            subtype_xmlid="mail.mt_note",
        )
        self.prescription_id.message_post(
            body=_("Partial fill %s was created from %s for the remaining quantity.")
            % (backorder.name, self.name),
            subtype_xmlid="mail.mt_note",
        )
        return backorder

    def _create_unfilled_balance_closures(self, line_values):
        """Close only the short quantity selected for this fill, with an audit trail."""
        self.ensure_one()
        Closure = self.env["pharmacy.dispensing.balance.closure"]
        for values in line_values:
            Closure.create(
                {
                    "dispensing_id": self.id,
                    "prescription_line_id": values["prescription_line_id"],
                    "quantity": values["quantity"],
                }
            )
        if line_values:
            summary = ", ".join(
                "%s: %s"
                % (
                    self.env["pharmacy.prescription.line"]
                    .browse(values["prescription_line_id"])
                    .product_id.display_name,
                    values["quantity"],
                )
                for values in line_values
            )
            self.message_post(
                body=_("The unfilled balance was closed after pharmacist confirmation: %s")
                % summary,
                subtype_xmlid="mail.mt_note",
            )
            self.prescription_id.message_post(
                body=_("Unfilled prescription balance closed from %s: %s")
                % (self.name, summary),
                subtype_xmlid="mail.mt_note",
            )

    def action_confirm(self):
        for dispensing in self:
            if dispensing.state == "confirmed":
                continue
            if dispensing.state not in ("draft", "ready"):
                raise UserError(_("Only a draft or POS-ready dispensing can be confirmed."))
            if self.env.context.get("pos_final_quantity_reconciliation"):
                partial_fill_values = dispensing._get_partial_fill_values()
                zero_lines = dispensing.line_ids.filtered(
                    lambda line: float_compare(
                        line.quantity,
                        0.0,
                        precision_rounding=line.product_uom_id.rounding,
                    ) <= 0
                )
                zero_lines.with_context(allow_pos_quantity_reconciliation=True).unlink()
                dispensing._validate_prepared_lines()
            else:
                dispensing._validate_prepared_lines()
                partial_fill_values = dispensing._get_partial_fill_values()
            dispensing.prescription_id._assign_permanent_number()
            dispensing.write({"state": "confirmed", "dispensed_at": fields.Datetime.now()})
            dispensing.line_ids._snapshot_remaining_balance()
            dispensing._create_register_entries(reversal=False)
            if dispensing.remaining_fill_policy == "close":
                dispensing._create_unfilled_balance_closures(partial_fill_values)
            dispensing.prescription_id._update_dispensing_state()
            if dispensing.remaining_fill_policy == "create":
                dispensing._create_partial_fill_document(partial_fill_values)
            reset_lines = dispensing.line_ids.mapped("prescription_line_id") | self.env[
                "pharmacy.prescription.line"
            ].browse(
                [values["prescription_line_id"] for values in partial_fill_values]
            )
            reset_lines.with_context(
                allow_pharmacy_dispensing_details=True,
                skip_pharmacy_audit=True,
            ).write({"dispense_qty": 0.0})
        return True

    def _create_register_entries(self, reversal=False):
        Entry = self.env["pharmacy.register.entry"].sudo().with_context(
            allow_pharmacy_register_create=True,
            skip_pharmacy_audit=True,
        )
        for dispensing in self:
            for line in dispensing.line_ids:
                for register_type in line.product_id.product_tmpl_id.pharmacy_register_type_ids:
                    values = {
                        "register_type_id": register_type.id,
                        "entry_datetime": fields.Datetime.now(),
                        "movement_type": "reversal" if reversal else "dispense",
                        "patient_id": dispensing.patient_id.id,
                        "prescriber_id": dispensing.prescriber_id.id,
                        "prescription_id": dispensing.prescription_id.id,
                        "dispensing_id": dispensing.id,
                        "dispensing_line_id": line.id,
                        "product_id": line.product_id.id,
                        "lot_id": line.lot_id.id,
                        "quantity_in": line.quantity if reversal else 0.0,
                        "quantity_out": 0.0 if reversal else line.quantity,
                        "product_uom_id": line.product_uom_id.id,
                        "pharmacist_id": dispensing.pharmacist_id.id,
                        "source_reference": dispensing.source_reference or dispensing.name,
                        "company_id": dispensing.company_id.id,
                    }
                    Entry.create(values)

    def action_reverse(self):
        for dispensing in self:
            if dispensing.state != "confirmed":
                raise UserError(_("Only confirmed dispensing records can be reversed."))
            if not dispensing.reversal_reason:
                raise UserError(_("Enter a reversal reason before reversing the dispensing record."))
            descendants = dispensing.backorder_ids
            pending = descendants
            while pending:
                children = pending.mapped("backorder_ids") - descendants
                descendants |= children
                pending = children
            open_backorders = descendants.filtered(
                lambda backorder: backorder.state in ("draft", "ready")
            )
            if open_backorders:
                raise UserError(
                    _("Resolve the open partial fill documents before reversing this dispensing: %s")
                    % ", ".join(open_backorders.mapped("name"))
                )
            if not (
                self.env.su
                or self.env.user.has_group("noels_pharmacy.group_pharmacy_manager")
            ):
                raise UserError(_("Only a pharmacy manager can reverse a confirmed dispensing record."))
            dispensing.write(
                {
                    "state": "reversed",
                    "reversed_at": fields.Datetime.now(),
                    "reversed_by_id": self.env.user.id,
                }
            )
            dispensing._create_register_entries(reversal=True)
            dispensing.prescription_id._update_dispensing_state()
        return True

    def action_view_backorder_parent(self):
        self.ensure_one()
        if not self.backorder_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Previous Fill"),
            "res_model": "pharmacy.dispensing",
            "view_mode": "form",
            "res_id": self.backorder_id.id,
            "target": "current",
        }

    def action_view_backorders(self):
        self.ensure_one()
        action = self.env.ref("noels_pharmacy.action_pharmacy_partial_fills").read()[0]
        action["domain"] = [("backorder_id", "=", self.id)]
        action["context"] = {}
        return action

    def action_open_partial_fill_document(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Partial Fill"),
            "res_model": "pharmacy.dispensing",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }

    def action_mark_follow_up_contacted(self):
        return self.mapped("prescription_id").action_mark_follow_up_contacted()

    def action_send_partial_fill_notification(self):
        return self.mapped("prescription_id").action_send_partial_fill_notification()

    def unlink(self):
        if any(record.state != "draft" for record in self):
            raise UserError(_("Confirmed dispensing records cannot be deleted. Use a documented reversal."))
        return super().unlink()


class PharmacyDispensingBalanceClosure(models.Model):
    _name = "pharmacy.dispensing.balance.closure"
    _description = "Closed Pharmacy Prescription Balance"
    _inherit = ["pharmacy.audit.mixin"]
    _order = "id"

    _pharmacy_audit_fields = (
        "dispensing_id",
        "prescription_line_id",
        "quantity",
    )

    dispensing_id = fields.Many2one(
        "pharmacy.dispensing",
        required=True,
        ondelete="restrict",
        index=True,
    )
    prescription_line_id = fields.Many2one(
        "pharmacy.prescription.line",
        required=True,
        ondelete="restrict",
        index=True,
    )
    quantity = fields.Float(
        required=True,
        digits="Product Unit of Measure",
    )
    company_id = fields.Many2one(
        related="dispensing_id.company_id",
        store=True,
        index=True,
    )

    _quantity_positive = models.Constraint(
        "check(quantity > 0)",
        "Closed unfilled quantity must be greater than zero.",
    )

    def write(self, values):
        raise UserError(_("Closed unfilled balance records are immutable."))

    def unlink(self):
        raise UserError(_("Closed unfilled balance records cannot be deleted."))


class PharmacyDispensingLine(models.Model):
    _name = "pharmacy.dispensing.line"
    _description = "Dispensing Line"
    _inherit = ["pharmacy.audit.mixin"]
    _order = "id"

    _pharmacy_audit_fields = (
        "dispensing_id",
        "prescription_line_id",
        "product_id",
        "medication_label_name",
        "quantity",
        "product_uom_id",
        "lot_id",
        "expiry_record_id",
        "expiry_date",
        "remaining_after",
        "dispensing_instructions",
        "directions_pending",
        "discard_after",
    )

    dispensing_id = fields.Many2one("pharmacy.dispensing", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="dispensing_id.company_id", store=True, index=True)
    prescription_id = fields.Many2one(
        related="dispensing_id.prescription_id",
        store=True,
        index=True,
    )
    patient_id = fields.Many2one(related="dispensing_id.patient_id", store=True, index=True)
    prescriber_id = fields.Many2one(related="dispensing_id.prescriber_id", store=True, index=True)
    pharmacist_id = fields.Many2one(related="dispensing_id.pharmacist_id", store=True, index=True)
    pharmacist_initials = fields.Char(related="dispensing_id.pharmacist_initials", store=True)
    dispensed_at = fields.Datetime(related="dispensing_id.dispensed_at", store=True, index=True)
    source_type = fields.Selection(related="dispensing_id.source_type", store=True, index=True)
    source_reference = fields.Char(related="dispensing_id.source_reference", store=True, index=True)
    dispensing_state = fields.Selection(
        related="dispensing_id.state",
        string="Status",
        store=True,
        index=True,
    )
    reversal_reason = fields.Text(related="dispensing_id.reversal_reason")
    prescription_line_id = fields.Many2one(
        "pharmacy.prescription.line",
        required=True,
        ondelete="restrict",
        index=True,
    )
    product_id = fields.Many2one("product.product", required=True, ondelete="restrict", index=True)
    medication_label_name = fields.Char(
        string="Medication Name & Strength",
        help="Medication wording printed on the patient label.",
    )
    quantity = fields.Float(required=True, digits="Product Unit of Measure")
    product_uom_id = fields.Many2one("uom.uom", required=True)
    lot_id = fields.Many2one(
        "stock.lot",
        string="Lot / Batch",
        ondelete="restrict",
        domain="[('product_id', '=', product_id)]",
    )
    expiry_record_id = fields.Many2one(
        "pharmacy.expiry.record",
        string="Pharmacy Expiry",
        ondelete="restrict",
        domain="[('product_id', '=', product_id), ('company_id', '=', company_id), ('active', '=', True)]",
    )
    expiry_date = fields.Date(
        string="Expiry Date",
        index=True,
        help="Simple expiry date captured for this dispensed medicine.",
    )
    days_to_expiry = fields.Integer(
        compute="_compute_days_to_expiry",
        string="Days to Expiry",
    )
    prescribed_qty = fields.Float(
        related="prescription_line_id.prescribed_qty",
        string="Qty Prescribed per Fill",
    )
    remaining_after = fields.Float(readonly=True, copy=False, digits="Product Unit of Measure")
    dispensing_instructions = fields.Text(required=True)
    directions_pending = fields.Boolean(
        string="Directions Need Confirmation",
        default=False,
        help="Blocks preparation until a pharmacist confirms the directions.",
    )
    discard_after = fields.Date(
        string="Discard / Use By",
        help="Optional patient-facing discard or use-by date printed on the medication label.",
    )

    @api.depends("expiry_date")
    def _compute_days_to_expiry(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.days_to_expiry = (
                (line.expiry_date - today).days if line.expiry_date else 0
            )

    @api.onchange("product_id", "expiry_record_id")
    def _onchange_product_expiry(self):
        self._assign_default_expiry_records()

    def _assign_default_expiry_records(self):
        Expiry = self.env["pharmacy.expiry.record"]
        for line in self:
            if not line.product_id:
                continue
            if not line.medication_label_name:
                line.medication_label_name = (
                    line.product_id._pharmacy_label_name()
                )
            if line.expiry_record_id:
                line.expiry_date = line.expiry_record_id.expiry_date
            elif not line.expiry_date:
                expiry_record = Expiry.find_earliest_available(
                    line.product_id,
                    line.company_id or self.env.company,
                )
                line.expiry_record_id = expiry_record
                line.expiry_date = expiry_record.expiry_date

    @api.model_create_multi
    def create(self, vals_list):
        Product = self.env["product.product"]
        Expiry = self.env["pharmacy.expiry.record"]
        for values in vals_list:
            product = Product.browse(values.get("product_id")).exists()
            if not product:
                continue
            if not values.get("medication_label_name"):
                values["medication_label_name"] = product._pharmacy_label_name()
            expiry_record = Expiry.browse(values.get("expiry_record_id")).exists()
            if expiry_record and not values.get("expiry_date"):
                values["expiry_date"] = expiry_record.expiry_date
            elif not values.get("expiry_date"):
                dispensing = self.env["pharmacy.dispensing"].browse(
                    values.get("dispensing_id")
                )
                expiry_record = Expiry.find_earliest_available(
                    product,
                    dispensing.company_id or self.env.company,
                )
                if expiry_record:
                    values.setdefault("expiry_record_id", expiry_record.id)
                    values["expiry_date"] = expiry_record.expiry_date
        return super().create(vals_list)

    @api.constrains("prescription_line_id", "product_id")
    def _check_product_matches(self):
        for line in self:
            allowed = line.prescription_line_id.substituted_product_id or line.prescription_line_id.product_id
            if line.product_id != allowed:
                raise ValidationError(_("The supplied medicine must match the prescribed or approved substitute medicine."))

    def _snapshot_remaining_balance(self):
        for line in self:
            line.with_context(
                skip_pharmacy_audit=True,
                allow_pharmacy_balance_snapshot=True,
            ).write(
                {"remaining_after": line.prescription_line_id.remaining_qty}
            )

    def write(self, values):
        if values.get("dispensing_instructions"):
            values = dict(values, directions_pending=False)
        pos_quantity_reconciliation = (
            self.env.context.get("allow_pos_quantity_reconciliation")
            and set(values) <= {"quantity"}
            and all(line.dispensing_id.state == "ready" for line in self)
        )
        if (
            not self.env.context.get("allow_pharmacy_balance_snapshot")
            and not pos_quantity_reconciliation
            and any(line.dispensing_id.state != "draft" for line in self)
        ):
            raise UserError(_("Confirmed dispensing lines are immutable."))
        return super().write(values)

    def unlink(self):
        pos_quantity_reconciliation = (
            self.env.context.get("allow_pos_quantity_reconciliation")
            and all(line.dispensing_id.state == "ready" for line in self)
        )
        if not pos_quantity_reconciliation and any(
            line.dispensing_id.state != "draft" for line in self
        ):
            raise UserError(_("Confirmed dispensing lines cannot be deleted."))
        return super().unlink()

