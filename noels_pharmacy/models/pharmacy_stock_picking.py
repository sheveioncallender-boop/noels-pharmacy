from odoo import fields, models, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    pharmacy_prescription_id = fields.Many2one(
        "pharmacy.prescription",
        string="Prescription",
        copy=False,
        ondelete="restrict",
        index=True,
        groups="noels_pharmacy.group_pharmacy_user",
    )
    pharmacy_patient_id = fields.Many2one(
        related="pharmacy_prescription_id.patient_id",
        string="Pharmacy Patient",
        store=True,
        index=True,
        groups="noels_pharmacy.group_pharmacy_user",
    )
    pharmacy_dispensing_id = fields.Many2one(
        "pharmacy.dispensing",
        string="Dispensing",
        copy=False,
        ondelete="restrict",
        index=True,
        groups="noels_pharmacy.group_pharmacy_user",
    )

    def _pharmacy_link_records(self, prescription, dispensing=False):
        """Link only native transfers that actually contain pharmacy medicines."""
        prescription = prescription.exists()
        dispensing = dispensing.exists() if dispensing else dispensing
        if not prescription:
            return
        for picking in self:
            pharmacy_moves = picking.move_ids.filtered(
                lambda move: move.product_id.product_tmpl_id.is_pharmacy_item
            )
            if not pharmacy_moves:
                continue
            values = {"pharmacy_prescription_id": prescription.id}
            if dispensing:
                values["pharmacy_dispensing_id"] = dispensing.id
            picking.write(values)

    def action_view_pharmacy_prescription(self):
        self.ensure_one()
        if not self.pharmacy_prescription_id:
            raise UserError(_("No pharmacy prescription is linked to this transfer."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Prescription"),
            "res_model": "pharmacy.prescription",
            "view_mode": "form",
            "res_id": self.pharmacy_prescription_id.id,
            "target": "current",
        }

    def action_view_pharmacy_dispensing(self):
        self.ensure_one()
        if not self.pharmacy_dispensing_id:
            raise UserError(_("No pharmacy dispensing is linked to this transfer."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Dispensing"),
            "res_model": "pharmacy.dispensing",
            "view_mode": "form",
            "res_id": self.pharmacy_dispensing_id.id,
            "target": "current",
        }
