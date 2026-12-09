import math

from odoo import _, fields, models
from odoo.exceptions import UserError, ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _noel_scope(self):
        self.ensure_one()
        self.check_access("read")
        if not self.active or self.type != "consu" or self.tracking != "none":
            raise UserError(_("Use this editor for active goods tracked by quantity."))
        if self.company_id and self.company_id != self.env.company:
            raise UserError(_("Switch to the product's company first."))
        model = self.env["pharmacy.expiry.record"]
        model.check_access("read")
        if "x_noel_batch" not in model._fields:
            raise UserError(_("The pharmacy batch monitor must be installed first."))
        return model, [("company_id", "=", self.env.company.id), ("product_tmpl_id", "=", self.id),
                       ("active", "=", True)]

    def noel_card_rows(self):
        model, domain = self._noel_scope()
        batches = model.search(domain, order="expiry_date, id")
        variants = self.product_variant_ids.filtered("active")
        return {
            "name": self.display_name,
            "unit": self.uom_id.display_name,
            "variants": [{"id": p.id, "name": p.display_name} for p in variants],
            "create": model.has_access("create") and bool(variants),
            "rows": [{
                "id": b.id, "code": b.x_noel_batch or "", "date": str(b.expiry_date),
                "reference": b.name, "status": b.expiry_status, "days": b.days_to_expiry,
                "variant": b.product_id.id, "product": b.product_id.display_name,
                "quantity": b.received_quantity, "left": b.noel_balance,
                "unit": b.product_uom_id.display_name,
                "locked": bool(b.stock_move_id or b.dispensed_quantity or b.noel_retail_qty),
                "editable": b.has_access("write"),
                "revision": b.write_date.isoformat(),
            } for b in batches],
        }

    def noel_card_save(self, values):
        model, domain = self._noel_scope()
        number = (values.get("code") or "").strip()
        if not number or len(number) > 80:
            raise ValidationError(_("Enter the batch number from the pack (up to 80 characters)."))
        product = self.product_variant_ids.filtered(lambda p: p.active and p.id == values.get("variant"))
        if len(product) != 1:
            raise ValidationError(_("Choose the exact variant for this product."))
        product.check_access("read")
        try:
            expiry = fields.Date.to_date(values.get("date"))
            qty = float(values.get("quantity"))
        except (ValueError, TypeError, OverflowError):
            raise ValidationError(_("Enter a valid date and quantity."))
        if not expiry or not math.isfinite(qty) or qty < 0:
            raise ValidationError(_("Check the expiry date and quantity."))
        # Serialise edits for the product without writing any product or stock fields.
        self.env.cr.execute("SELECT id FROM product_product WHERE id = %s FOR UPDATE", [product.id])
        item = model.browse()
        if values.get("id"):
            item = model.search(domain + [("id", "=", int(values["id"])), ("product_id", "=", product.id)], limit=1)
            if not item or item.write_date.isoformat() != values.get("revision"):
                raise UserError(_("This record changed. Reopen the batch list and try again."))
            item.check_access("write")
        else:
            model.check_access("create")
        if not item and (qty <= 0 or product.uom_id.compare(qty, 0) <= 0):
            raise ValidationError(_("Enter a positive quantity for the new batch."))
        if not item or item.expiry_date != expiry or item.x_noel_batch != number:
            others = model.search(domain + [("product_id", "=", product.id), ("id", "!=", item.id or 0)])
            for other in others:
                same = (other.x_noel_batch or "").strip().casefold() == number.casefold()
                if same and (not item or expiry != other.expiry_date or not item.stock_move_id):
                    raise ValidationError(_("This batch number is already recorded. Check %s.") % other.name)
                if not item and not other.x_noel_batch and other.expiry_date == expiry:
                    raise ValidationError(_("Check %s first. Enter its printed batch number before adding another batch with the same date.") % other.name)
        if item:
            changes = {"x_noel_batch": number}
            if item.expiry_date != expiry or item.received_quantity != qty:
                if item.stock_move_id or item.dispensed_quantity or item.noel_retail_qty:
                    raise UserError(_("Receipt and sale history protect this date and quantity. Only the batch number can be updated."))
                changes.update(expiry_date=expiry, received_quantity=qty)
            item.write(changes)
        else:
            model.create({"product_id": product.id, "product_uom_id": product.uom_id.id,
                          "company_id": self.env.company.id, "x_noel_batch": number,
                          "expiry_date": expiry, "received_quantity": qty})
        return self.noel_card_rows()
