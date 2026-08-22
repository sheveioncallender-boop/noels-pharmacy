from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestNoelsPharmacyCore(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "John Mohammed"})
        cls.patient = cls.env["pharmacy.patient"].create(
            {
                "partner_id": cls.partner.id,
                "allergy_status": "none",
            }
        )
        cls.doctor_partner = cls.env["res.partner"].create({"name": "Dr. Singh"})
        cls.prescriber = cls.env["pharmacy.prescriber"].create(
            {
                "partner_id": cls.doctor_partner.id,
                "license_number": "MED-2841",
            }
        )
        cls.staff = cls.env["pharmacy.staff.profile"].create(
            {
                "user_id": cls.env.user.id,
                "initials": "SC",
                "license_number": "PHARM-001",
                "role": "pharmacist",
            }
        )
        cls.ingredient = cls.env["pharmacy.active.ingredient"].create(
            {"name": "Amoxicillin"}
        )
        cls.product_template = cls.env["product.template"].create(
            {
                "name": "Amoxicillin 500 mg",
                "list_price": 42.50,
                "is_pharmacy_item": True,
                "pharmacy_generic_name": "Amoxicillin",
                "pharmacy_strength": "500 mg",
                "pharmacy_rx_required": True,
                "pharmacy_approval_required": True,
                "available_in_pos": True,
                "pharmacy_active_ingredient_ids": [(6, 0, cls.ingredient.ids)],
                "pharmacy_register_type_ids": [
                    (6, 0, [cls.env.ref("noels_pharmacy.register_type_antibiotic").id])
                ],
            }
        )
        cls.product = cls.product_template.product_variant_id
        cls.expiry_record = cls.env["pharmacy.expiry.record"].create(
            {
                "product_id": cls.product.id,
                "expiry_date": fields.Date.context_today(cls.env.user) + relativedelta(years=1),
                "received_quantity": 200,
                "product_uom_id": cls.product.uom_id.id,
            }
        )

    def _create_prescription(self):
        return self.env["pharmacy.prescription"].create(
            {
                "patient_id": self.patient.id,
                "purchaser_partner_id": self.partner.id,
                "prescriber_id": self.prescriber.id,
                "refills_allowed": 1,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "prescribed_qty": 21,
                            "dispensing_instructions": "Take one capsule three times daily for 7 days",
                        },
                    )
                ],
            }
        )

    def test_prescription_dispensing_and_register(self):
        prescription = self._create_prescription()
        self.assertTrue(prescription.name.startswith("TMP-"))
        prescription.action_submit()
        self.assertEqual(prescription.state, "awaiting_review")
        prescription.action_approve()
        self.assertEqual(prescription.state, "approved")

        dispensing = self.env["pharmacy.dispensing"].create(
            {
                "prescription_id": prescription.id,
                "pharmacist_id": self.staff.id,
                "source_reference": "POS/1002",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "prescription_line_id": prescription.line_ids.id,
                            "product_id": self.product.id,
                            "quantity": 21,
                            "product_uom_id": self.product.uom_id.id,
                            "dispensing_instructions": prescription.line_ids.dispensing_instructions,
                            "expiry_record_id": self.expiry_record.id,
                        },
                    )
                ],
            }
        )
        dispensing.action_confirm()

        self.assertEqual(dispensing.state, "confirmed")
        self.assertTrue(prescription.name.startswith("RX"))
        self.assertEqual(prescription.state, "partially_dispensed")
        self.assertEqual(prescription.line_ids.remaining_qty, 21)
        entry = self.env["pharmacy.register.entry"].search(
            [("dispensing_id", "=", dispensing.id)]
        )
        self.assertEqual(len(entry), 1)
        self.assertEqual(entry.quantity_out, 21)

    def test_allergy_alert_blocks_approval(self):
        self.patient.write({"allergy_status": "known"})
        self.env["pharmacy.patient.allergy"].create(
            {
                "patient_id": self.patient.id,
                "ingredient_id": self.ingredient.id,
                "allergen_name": self.ingredient.name,
                "severity": "severe",
            }
        )
        prescription = self._create_prescription()
        prescription.action_submit()
        blocking = prescription.clinical_alert_ids.filtered(
            lambda alert: alert.alert_type == "allergy" and alert.severity == "blocking"
        )
        self.assertTrue(blocking)
        with self.assertRaises(UserError):
            prescription.action_approve()

    def test_confirmed_dispensing_cannot_be_deleted(self):
        prescription = self._create_prescription()
        prescription.action_submit()
        prescription.action_approve()
        dispensing = self.env["pharmacy.dispensing"].create(
            {
                "prescription_id": prescription.id,
                "pharmacist_id": self.staff.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "prescription_line_id": prescription.line_ids.id,
                            "product_id": self.product.id,
                            "quantity": 21,
                            "product_uom_id": self.product.uom_id.id,
                            "dispensing_instructions": prescription.line_ids.dispensing_instructions,
                            "expiry_record_id": self.expiry_record.id,
                        },
                    )
                ],
            }
        )
        dispensing.action_confirm()
        with self.assertRaises(UserError):
            dispensing.unlink()

    def test_backend_preparation_creates_fill_barcode(self):
        prescription = self._create_prescription()
        prescription.action_submit()
        prescription.action_approve()

        action = prescription.action_prepare_for_pos()
        dispensing = self.env["pharmacy.dispensing"].browse(action["res_id"])
        self.assertEqual(dispensing.state, "draft")
        self.assertEqual(dispensing.label_size, "3x2")
        dispensing.action_ready_for_pos()

        self.assertEqual(dispensing.state, "ready")
        self.assertTrue(prescription.name.startswith("RX"))

    def test_two_step_wizard_collects_directions_and_prints(self):
        self.partner.write(
            {
                "street": "123 Main Road",
                "city": "Port of Spain",
            }
        )
        prescription = self.env["pharmacy.prescription"].create(
            {
                "patient_id": self.patient.id,
                "purchaser_partner_id": self.partner.id,
                "prescriber_id": self.prescriber.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "prescribed_qty": 14,
                        },
                    )
                ],
            }
        )
        action = prescription.action_approve_prepare_print()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertIn("123 Main Road", wizard.patient_address)
        self.assertIn("Amoxicillin", wizard.line_ids.medication_label_name)
        simple_expiry = fields.Date.context_today(self.env.user) + relativedelta(days=30)
        discard_after = fields.Date.context_today(self.env.user) + relativedelta(days=14)
        wizard.line_ids.expiry_record_id = False
        wizard.line_ids.expiry_date = simple_expiry
        wizard.line_ids.discard_after = discard_after
        self.assertEqual(wizard.line_ids.days_to_expiry, 30)
        wizard.line_ids.dispensing_instructions = "Take one capsule twice daily for 7 days"
        self.env.company.external_report_layout_id = False
        print_action = wizard.action_prepare_and_print()
        dispensing = prescription.dispensing_ids.sorted("id", reverse=True)[:1]
        self.assertEqual(print_action["type"], "ir.actions.report")
        self.assertEqual(
            print_action["report_name"],
            "noels_pharmacy.report_pharmacy_medication_label",
        )
        self.assertEqual(dispensing.state, "ready")
        self.assertEqual(dispensing.line_ids.quantity, 14)
        self.assertEqual(
            prescription.line_ids.dispensing_instructions,
            "Take one capsule twice daily for 7 days",
        )
        self.assertTrue(dispensing.checkout_barcode.startswith("NPX"))
        self.assertEqual(len(dispensing.checkout_barcode), 15)
        self.assertEqual(dispensing.label_print_count, 1)
        self.assertEqual(dispensing.line_ids.quantity, 14)
        self.assertIn("123 Main Road", dispensing.label_patient_address)
        self.assertEqual(dispensing.line_ids.expiry_date, simple_expiry)
        self.assertEqual(dispensing.line_ids.days_to_expiry, 30)
        self.assertEqual(dispensing.line_ids.discard_after, discard_after)
        self.assertFalse(dispensing.line_ids.expiry_record_id)
        report_values = self.env[
            "report.noels_pharmacy.report_pharmacy_medication_label"
        ]._get_report_values(dispensing.line_ids.ids)
        barcode_uri = report_values["checkout_barcode_data_uri"](
            dispensing.checkout_barcode
        )
        self.assertTrue(barcode_uri.startswith("data:image/png;base64,"))

        dispensing.action_return_to_preparation()
        self.assertEqual(dispensing.state, "draft")
        self.assertFalse(dispensing.checkout_barcode)

    def test_prescription_line_captures_native_selling_price(self):
        prescription = self._create_prescription()
        self.assertEqual(prescription.line_ids.price_unit, 42.50)
        self.assertEqual(prescription.line_ids.price_subtotal, 892.50)
        prescription.line_ids.dispense_qty = 10
        self.assertEqual(prescription.line_ids.current_remaining_qty, 11)
        self.assertEqual(prescription.line_ids.price_subtotal, 425.00)
        self.assertEqual(prescription.amount_untaxed, 425.00)

    def test_partial_fill_enters_follow_up_queue(self):
        prescription = self._create_prescription()
        prescription.write({"refills_allowed": 0})
        prescription.action_submit()
        prescription.action_approve()
        dispensing = prescription._get_or_create_prepared_dispensing()
        dispensing.line_ids.quantity = 7
        dispensing.action_confirm()

        self.assertEqual(prescription.state, "partially_dispensed")
        self.assertTrue(prescription.partial_fill_open)
        self.assertEqual(prescription.partial_fill_remaining_qty, 14)
        self.assertEqual(prescription.follow_up_status, "pending")
        self.assertTrue(prescription.follow_up_date)
        backorder = dispensing.backorder_ids
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.backorder_id, dispensing)
        self.assertEqual(backorder.prescription_id, prescription)
        self.assertEqual(backorder.state, "draft")
        self.assertEqual(backorder.line_ids.quantity, 14)

        backorder.line_ids.quantity = 5
        backorder.action_confirm()
        next_backorder = backorder.backorder_ids
        self.assertEqual(len(next_backorder), 1)
        self.assertEqual(next_backorder.backorder_id, backorder)
        self.assertEqual(next_backorder.line_ids.quantity, 9)
        self.assertEqual(self.product_template.pharmacy_partial_fill_count, 1)

    def test_patient_contact_fields_use_linked_contact(self):
        self.patient.write(
            {
                "phone": "868-555-0100",
                "emergency_contact_name": "Jane Mohammed",
                "emergency_contact_phone": "868-555-0101",
            }
        )
        self.assertEqual(self.partner.phone, "868-555-0100")
        self.assertEqual(self.patient.emergency_contact_name, "Jane Mohammed")

    def test_system_administrator_is_never_blocked_by_staff_profile(self):
        self.assertTrue(self.env.user.has_group("base.group_system"))
        self.staff.write({"role": "cashier", "active": True})
        prescription = self._create_prescription()
        staff = prescription._current_staff_profile()
        self.assertEqual(staff, self.staff)
        self.assertEqual(staff.role, "manager")
        self.assertTrue(staff.active)

    def test_ordinary_product_stays_outside_pharmacy_flow(self):
        ordinary = self.env["product.product"].create(
            {"name": "Ordinary Retail Item"}
        )
        with self.assertRaises(ValidationError):
            self.env["pharmacy.prescription"].create(
                {
                    "patient_id": self.patient.id,
                    "purchaser_partner_id": self.partner.id,
                    "line_ids": [
                        fields.Command.create(
                            {
                                "product_id": ordinary.id,
                                "prescribed_qty": 1,
                            }
                        )
                    ],
                }
            )

    def test_native_medicine_transfer_links_patient_and_rx(self):
        prescription = self._create_prescription()
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)],
            limit=1,
        )
        picking_type = warehouse.out_type_id
        picking = self.env["stock.picking"].create(
            {
                "partner_id": self.partner.id,
                "picking_type_id": picking_type.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": picking_type.default_location_dest_id.id,
            }
        )
        self.env["stock.move"].create(
            {
                "name": self.product.display_name,
                "picking_id": picking.id,
                "product_id": self.product.id,
                "product_uom_qty": 1,
                "product_uom": self.product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
            }
        )
        picking._pharmacy_link_records(prescription)
        self.assertEqual(picking.pharmacy_prescription_id, prescription)
        self.assertEqual(picking.pharmacy_patient_id, self.patient)
