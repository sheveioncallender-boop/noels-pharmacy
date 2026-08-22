import base64

from odoo import api, models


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
    def _get_report_values(self, docids, data=None):
        return {
            "doc_ids": docids,
            "doc_model": "pharmacy.dispensing.line",
            "docs": self.env["pharmacy.dispensing.line"].browse(docids),
            "checkout_barcode_data_uri": self._checkout_barcode_data_uri,
        }
