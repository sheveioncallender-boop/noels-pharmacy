from collections import defaultdict
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class PharmacyExpiry(models.Model):
    _inherit = "pharmacy.expiry.record"

    noel_retail_lines = fields.One2many("pos.order.line", "noel_batch_id", readonly=True)
    noel_retail_qty = fields.Float("Retail sold", compute="_noel_totals", compute_sudo=True,
                                   digits="Product Unit of Measure")
    noel_balance = fields.Float("Batch estimate", compute="_noel_totals", compute_sudo=True,
                                digits="Product Unit of Measure",
                                help="Received less confirmed dispensing and linked retail sales. Check physical stock for earlier sales, returns and adjustments.")

    @api.depends("available_quantity", "noel_retail_lines.qty", "noel_retail_lines.order_id.state",
                 "noel_retail_lines.noel_counted")
    def _noel_totals(self):
        for batch in self:
            lines = batch.noel_retail_lines.filtered(
                lambda l: l.noel_counted and l.qty > 0 and l.order_id.state in ("paid", "done", "invoiced")
            )
            batch.noel_retail_qty = sum(lines.mapped("qty"))
            batch.noel_balance = batch.available_quantity - batch.noel_retail_qty

    def _noel_label(self):
        self.ensure_one()
        code = (self["x_noel_batch"] if "x_noel_batch" in self._fields else False) or ""
        return " · ".join(filter(None, [code.strip(), str(self.expiry_date), self.name]))

    def _noel_validate(self, product, company, qty, label):
        self.ensure_one()
        today = fields.Date.context_today(self.with_context(tz="America/Port_of_Spain"))
        if (not self.active or self.product_id != product or self.company_id != company
                or product.tracking != "none" or self.expiry_date < today
                or self._noel_label() != label or self.product_uom_id != product.uom_id):
            raise UserError(_("The batch changed or is no longer available. Check the pack and select again."))
        if not math.isfinite(qty) or qty <= 0 or product.uom_id.compare(qty, self.noel_balance) > 0:
            raise UserError(_("Check the quantity for %s. Split the sale by batch if necessary.") % self.name)

    def write(self, vals):
        if {"product_id", "product_uom_id", "company_id"} & vals.keys():
            for record in self:
                if any(k in vals and vals[k] != record[k].id for k in ("product_id", "product_uom_id", "company_id")) and record.sudo().noel_retail_lines:
                    raise UserError(_("A linked batch cannot be moved to another product, company or unit."))
        return super().write(vals)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    noel_batch_lookup = fields.Boolean(compute="_noel_batch_lookup")

    @api.depends_context("company")
    @api.depends("pharmacy_expiry_record_ids.active", "tracking")
    def _noel_batch_lookup(self):
        groups = self.env["pharmacy.expiry.record"].sudo()._read_group(
            [("product_tmpl_id", "in", self.ids), ("company_id", "=", self.env.company.id),
             ("active", "=", True)], ["product_tmpl_id"], ["__count"])
        enabled = {t.id for t, count in groups if count}
        for template in self:
            template.noel_batch_lookup = template.tracking == "none" and template.id in enabled

    @api.model
    def _load_pos_data_fields(self, config_id):
        return super()._load_pos_data_fields(config_id) + ["noel_batch_lookup"]


class PosConfig(models.Model):
    _inherit = "pos.config"

    def _noel_product(self, product_id):
        self.ensure_one()
        self.check_access("read")
        if not self.env.user.has_group("point_of_sale.group_pos_user") or self.company_id not in self.env.companies:
            raise AccessError(_("POS access required."))
        product = self.env["product.product"].browse(int(product_id)).exists()
        if not product or not product.available_in_pos or (product.company_id and product.company_id != self.company_id):
            raise UserError(_("Product unavailable."))
        product.check_access("read")
        return product

    def noel_choices(self, product_id):
        product = self._noel_product(product_id)
        if product.tracking != "none":
            return False
        batches = self.env["pharmacy.expiry.record"].sudo().search([
            ("product_id", "=", product.id), ("company_id", "=", self.company_id.id),
            ("active", "=", True)], order="expiry_date, id")
        if not batches:
            return False
        today = fields.Date.context_today(self.with_context(tz="America/Port_of_Spain"))
        return [{"id": b.id, "label": b._noel_label(), "balance": b.noel_balance}
                for b in batches if b.expiry_date >= today and b.noel_balance > 0
                and b.product_uom_id == product.uom_id]

    def noel_validate_cart(self, rows):
        totals = defaultdict(float)
        for row in rows:
            product = self._noel_product(row["product"])
            batch = self.env["pharmacy.expiry.record"].sudo().browse(int(row["key"])).exists()
            if not batch:
                raise UserError(_("Batch no longer exists."))
            totals[batch.id] += float(row["qty"])
            batch._noel_validate(product, self.company_id, totals[batch.id], row["label"])
        return True


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    noel_batch_key = fields.Integer(copy=False)
    noel_batch_label = fields.Char("Batch and expiry", copy=False)
    noel_batch_id = fields.Many2one("pharmacy.expiry.record", ondelete="restrict", copy=False,
                                    index=True, readonly=True, check_company=True)
    noel_counted = fields.Boolean(copy=False, readonly=True)

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ["noel_batch_key", "noel_batch_label"]

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{k: v for k, v in vals.items() if k not in ("noel_batch_id", "noel_counted")}
                               for vals in vals_list])

    def write(self, vals):
        if {"noel_batch_id", "noel_counted"} & vals.keys():
            raise AccessError(_("Batch links are set by checkout."))
        if {"product_id", "order_id", "qty", "noel_batch_key", "noel_batch_label"} & vals.keys():
            for line in self.filtered("noel_batch_id"):
                if any(k in vals and vals[k] != (line[k].id if k in ("product_id", "order_id") else line[k])
                       for k in ("product_id", "order_id", "qty", "noel_batch_key", "noel_batch_label")):
                    raise UserError(_("Use a receipt refund to correct a completed batch sale."))
        return super().write(vals)

    def _noel_link(self, batch, counted):
        self.ensure_one()
        super(PosOrderLine, self).write({"noel_batch_id": batch.id, "noel_counted": counted})


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _process_saved_order(self, draft):
        result = super()._process_saved_order(draft)
        if draft or self.state not in ("paid", "invoiced", "done"):
            return result
        # Native dispensing owns prescription allocations. Do not count the same units again.
        dispensed = set(self.sudo().pharmacy_dispensing_ids.line_ids.product_id.ids)
        pending = self.lines.filtered(lambda l: l.qty > 0 and l.noel_batch_key and not l.noel_batch_id
                                     and l.product_id.id not in dispensed)
        if pending:
            Expiry = self.env["pharmacy.expiry.record"].sudo()
            ids = sorted(set(pending.mapped("noel_batch_key")))
            records = Expiry.browse(ids).exists()
            if len(records) != len(ids):
                raise UserError(_("A selected batch was removed."))
            # Serialize competing checkouts on the selected rows. The version bump
            # makes a stale repeatable-read transaction retry under Odoo.
            self.env.cr.execute("UPDATE pharmacy_expiry_record SET write_date=write_date WHERE id IN %s",
                                [tuple(ids)])
            records.invalidate_recordset()
            totals = defaultdict(float)
            for line in pending:
                batch = Expiry.browse(line.noel_batch_key)
                totals[batch.id] += line.qty
                batch._noel_validate(line.product_id, self.company_id, totals[batch.id], line.noel_batch_label)
            for line in pending:
                line._noel_link(Expiry.browse(line.noel_batch_key), True)
        for line in self.lines.filtered(lambda l: l.qty < 0 and not l.noel_batch_id):
            original = line.refunded_orderline_id
            if original.noel_batch_id and original.product_id == line.product_id and original.order_id.company_id == self.company_id:
                # Keep the original link without returning a pack to saleable stock automatically.
                line._noel_link(original.noel_batch_id, False)
        return result
