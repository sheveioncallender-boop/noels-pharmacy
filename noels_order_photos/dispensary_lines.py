from odoo import fields, models


class PharmacyPrescriptionLine(models.Model):
    _inherit = "pharmacy.prescription.line"

    noels_order_photo = fields.Binary(
        string="Image", related="product_id.image_256",
        readonly=True, store=False, compute_sudo=False,
    )


class PharmacyDispensingLine(models.Model):
    _inherit = "pharmacy.dispensing.line"

    noels_order_photo = fields.Binary(
        string="Image", related="product_id.image_256",
        readonly=True, store=False, compute_sudo=False,
    )


class PharmacyDispensingPrepareWizardLine(models.TransientModel):
    _inherit = "pharmacy.dispensing.prepare.wizard.line"

    noels_order_photo = fields.Binary(
        string="Image", related="product_id.image_256",
        readonly=True, store=False, compute_sudo=False,
    )
