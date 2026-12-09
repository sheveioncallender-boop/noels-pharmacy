from collections import defaultdict
from odoo import api, fields, models


def describe(rows, today):
    """The input is already sorted by expiry then record ID."""
    if not rows:
        return "No expiry recorded", "No expiry recorded", "missing"
    inventory, register = [], []
    level = "normal"
    for row in rows:
        if row.noel_balance <= 0:
            continue
        days = (row.expiry_date - today).days
        if days < 0:
            level = "expired"
            label = "Expired"
        elif days == 0:
            label = "Due today"
            if level == "normal":
                level = "soon"
        else:
            label = "Exp"
            if days <= row.warning_days and level == "normal":
                level = "soon"
        date = f"{label} {row.expiry_date:%d %b %Y}"
        if date not in register:
            register.append(date)
        amount = f"{row.noel_balance:,.4f}".rstrip("0").rstrip(".")
        inventory.append(f"{date} · {amount} {row.product_uom_id.display_name}")
    if not inventory:
        return "No remaining batch", "No remaining batch", "missing"
    return "\n".join(inventory), "\n".join(register), level


class ProductTemplate(models.Model):
    _inherit = "product.template"

    noel_expiry_card = fields.Text(compute="_compute_noel_expiry_card")
    noel_expiry_pos = fields.Text(compute="_compute_noel_expiry_card")
    noel_expiry_level = fields.Char(compute="_compute_noel_expiry_card")

    @api.depends_context("company")
    @api.depends("type", "tracking", "pharmacy_expiry_record_ids.active",
                 "pharmacy_expiry_record_ids.expiry_date", "pharmacy_expiry_record_ids.noel_balance",
                 "pharmacy_expiry_record_ids.warning_days")
    def _compute_noel_expiry_card(self):
        today = fields.Date.context_today(self.with_context(tz="America/Port_of_Spain"))
        by_template = defaultdict(list)
        inventory = self.env.user.has_group("stock.group_stock_user")
        permitted = inventory or self.env.user.has_group("point_of_sale.group_pos_user")
        if permitted:
            # Only expose a current-company summary, never dispensing or patient data.
            rows = self.env["pharmacy.expiry.record"].sudo().search([
                ("product_tmpl_id", "in", self.ids), ("company_id", "=", self.env.company.id),
                ("active", "=", True),
            ], order="expiry_date, id")
            for batch in rows:
                by_template[batch.product_tmpl_id.id].append(batch)
        for product in self:
            full, short, level = False, False, False
            if permitted and product.type == "consu" and product.tracking == "none":
                full, short, level = describe(by_template[product.id], today)
            product.noel_expiry_card = full if inventory else False
            product.noel_expiry_pos = short
            product.noel_expiry_level = level
