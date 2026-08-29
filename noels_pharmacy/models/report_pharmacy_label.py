import base64
import re

from odoo import api, models
from odoo.tools import file_open


class ReportPharmacyMedicationLabel(models.AbstractModel):
    _name = "report.noels_pharmacy.report_pharmacy_medication_label"
    _description = "Noel's Pharmacy Medication Label"

    @api.model
    def _checkout_barcode_data_uri(self, value):
        """Render the POS checkout barcode inline so PDF printing needs no HTTP image call."""
        if not value:
            return False
        png = self.env["ir.actions.report"].barcode(
            "Code128",
            value,
            width=600,
            height=120,
            humanreadable=0,
            quiet=0,
        )
        return "data:image/png;base64,%s" % base64.b64encode(png).decode()

    @api.model
    def _pharmacy_logo_data_uri(self):
        """Embed the approved Noel's logo so wkhtmltopdf cannot lose it."""
        with file_open(
            "noels_pharmacy/static/description/logo.png",
            "rb",
        ) as logo_file:
            encoded = base64.b64encode(logo_file.read()).decode()
        return "data:image/png;base64,%s" % encoded

    @api.model
    def _local_address(self, partner, address=None):
        """Format a compact label address without contact name or country."""
        if address:
            raw_parts = re.split(r"[,\n]+", address)
        else:
            raw_parts = [
                partner.street,
                partner.street2,
                partner.city,
                partner.state_id.name,
                partner.zip,
            ]
        excluded = {
            value.strip().casefold()
            for value in (
                partner.name,
                partner.display_name,
                partner.country_id.name,
            )
            if value and value.strip()
        }
        parts = []
        for value in raw_parts:
            value = (value or "").strip(" ,")
            if value and value.casefold() not in excluded:
                parts.append(value)
        return ", ".join(parts)

    @api.model
    def _format_label_quantity(self, value):
        return ("%.3f" % (value or 0.0)).rstrip("0").rstrip(".") or "0"

    @api.model
    def _get_report_values(self, docids, data=None):
        return {
            "doc_ids": docids,
            "doc_model": "pharmacy.dispensing.line",
            "docs": self.env["pharmacy.dispensing.line"].browse(docids),
            "checkout_barcode_data_uri": self._checkout_barcode_data_uri,
            "pharmacy_logo_data_uri": self._pharmacy_logo_data_uri,
            "local_address": self._local_address,
            "format_label_quantity": self._format_label_quantity,
        }
