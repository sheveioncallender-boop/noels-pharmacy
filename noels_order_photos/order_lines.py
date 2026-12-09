from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    noels_order_photo = fields.Binary(
        string="Image", related="product_id.image_256",
        readonly=True, store=False, compute_sudo=False,
    )


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    noels_order_photo = fields.Binary(
        string="Image", related="product_id.image_256",
        readonly=True, store=False, compute_sudo=False,
    )
