import base64
import re

from odoo import api, models
from odoo.tools import file_open

from reportlab.graphics.barcode.code128 import Code128


class ReportPharmacyMedicationLabel(models.AbstractModel):
    _name = "report.noels_pharmacy.report_pharmacy_medication_label"
    _description = "Noel's Pharmacy Medication Label"

    @api.model
    def _checkout_barcode_data_uri(self, value):
        """Render a scanner-safe vector Code 128 barcode inline.

        A label barcode must retain the exact module widths and at least ten
        empty modules on both sides.  Rasterising a wide barcode and then
        rotating/downscaling it in wkhtmltopdf changes the bar ratios and can
        make the printed code impossible to decode.  The SVG below keeps every
        module vector-sharp and supplies a twelve-module quiet zone.
        """
        if not value:
            return False

        barcode = Code128(
            value,
            humanReadable=False,
            quiet=False,
        )
        barcode.validate()
        if not barcode.valid:
            return False
        barcode.encode()
        pattern = barcode.decompose()

        quiet_modules = 12
        bar_height = 40
        current_x = quiet_modules
        bars = []
        for element in pattern:
            module_width = ord(element.lower()) - ord("a") + 1
            if element.isupper():
                bars.append(
                    '<rect x="%s" y="0" width="%s" height="%s"/>'
                    % (current_x, module_width, bar_height)
                )
            current_x += module_width
        total_width = current_x + quiet_modules

        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'viewBox="0 0 %(width)s %(height)s" '
            'preserveAspectRatio="none" shape-rendering="crispEdges">'
            '<rect width="%(width)s" height="%(height)s" fill="#fff"/>'
            '<g fill="#000">%(bars)s</g>'
            '</svg>'
        ) % {
            "width": total_width,
            "height": bar_height,
            "bars": "".join(bars),
        }
        return "data:image/svg+xml;base64,%s" % base64.b64encode(svg.encode()).decode()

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
