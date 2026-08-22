from odoo import api, fields, models


class PharmacyDispensing(models.Model):
    _inherit = "pharmacy.dispensing"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        copy=False,
        ondelete="restrict",
        index=True,
    )
    stock_picking_id = fields.Many2one(
        "stock.picking",
        string="Delivered Transfer",
        copy=False,
        ondelete="restrict",
        index=True,
    )
    origin_sale_order_id = fields.Many2one(
        "sale.order",
        compute="_compute_origin_sale_order_id",
        string="Original Sales Order",
    )

    @api.depends("sale_order_id", "backorder_id", "backorder_id.sale_order_id")
    def _compute_origin_sale_order_id(self):
        for dispensing in self:
            origin = dispensing
            while origin.backorder_id:
                origin = origin.backorder_id
            dispensing.origin_sale_order_id = origin.sale_order_id or dispensing.sale_order_id
