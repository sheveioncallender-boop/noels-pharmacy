import base64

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

    def test_pos_final_quantity_creates_exact_remaining_fill(self):
        prescription = self._create_prescription()
        prescription.refills_allowed = 0
        prescription.action_submit()
        prescription.action_approve()
        action = prescription.action_prepare_for_pos()
        dispensing = self.env["pharmacy.dispensing"].browse(action["res_id"])
        dispensing.action_ready_for_pos()
        self.env["pharmacy.dispensing"].pos_load_prepared_checkout(
            dispensing.checkout_barcode,
            "POS-CART-PARTIAL",
        )

        result = self.env["pharmacy.dispensing"].pos_validate_checkout(
            "POS-CART-PARTIAL",
            [{"product_id": self.product.id, "quantity": 10}],
        )
        self.assertTrue(result["ok"])
        dispensing._apply_pos_final_quantities({self.product.id: 10})
        dispensing.with_context(pos_final_quantity_reconciliation=True).action_confirm()

        self.assertEqual(dispensing.line_ids.quantity, 10)
        self.assertEqual(prescription.line_ids.qty_dispensed, 10)
        self.assertEqual(prescription.line_ids.remaining_qty, 11)
        balance = dispensing.backorder_ids
        self.assertEqual(len(balance), 1)
        self.assertEqual(balance.line_ids.quantity, 11)

    def test_pos_cannot_exceed_prepared_quantity(self):
        prescription = self._create_prescription()
        prescription.action_submit()
        prescription.action_approve()
        action = prescription.action_prepare_for_pos()
        dispensing = self.env["pharmacy.dispensing"].browse(action["res_id"])
        dispensing.action_ready_for_pos()
        self.env["pharmacy.dispensing"].pos_load_prepared_checkout(
            dispensing.checkout_barcode,
            "POS-CART-OVER",
        )

        result = self.env["pharmacy.dispensing"].pos_validate_checkout(
            "POS-CART-OVER",
            [{"product_id": self.product.id, "quantity": 22}],
        )
        self.assertFalse(result["ok"])

    def test_pack_selection_preserves_identity_for_equal_dates(self):
        first = self.expiry_record
        second = self.env["pharmacy.expiry.record"].create({
            "product_id": self.product.id,
            "expiry_date": first.expiry_date,
            "received_quantity": 80,
        })
        prescription = self._create_prescription()
        action = prescription.action_edit_dispensing_details()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        line = wizard.line_ids
        self.assertFalse(line.expiry_record_id)
        with self.assertRaises(ValidationError):
            line._check_selected_batch()
        line.expiry_record_id = second
        line._onchange_expiry_record_id()
        self.assertEqual(line.expiry_date, second.expiry_date)
        line._check_selected_batch()
        line.expiry_date += relativedelta(days=1)
        with self.assertRaises(ValidationError):
            line._check_selected_batch()
        line._onchange_expiry_record_id()
        wizard.with_context(pharmacy_remaining_fill_policy="create").action_prepare_and_print()
        self.assertEqual(prescription.dispensing_ids.line_ids.expiry_record_id, second)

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
        self.expiry_record.active = False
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
        self.assertTrue(barcode_uri.startswith("data:image/svg+xml;base64,"))
        barcode_svg = base64.b64decode(barcode_uri.split(",", 1)[1]).decode()
        self.assertIn('shape-rendering="crispEdges"', barcode_svg)
        self.assertIn('viewBox="0 0 ', barcode_svg)
        self.assertIn('<rect x="12" y="0"', barcode_svg)
        self.assertNotIn("rotate", barcode_svg)
        logo_uri = report_values["pharmacy_logo_data_uri"]()
        self.assertTrue(logo_uri.startswith("data:image/png;base64,"))
        self.assertEqual(report_values["format_label_quantity"](10.0), "10")

        dispensing.action_return_to_preparation()
        self.assertEqual(dispensing.state, "draft")
        self.assertFalse(dispensing.checkout_barcode)

    def test_label_helpers_remove_country_and_duplicate_strength(self):
        country = self.env["res.country"].search([], limit=1)
        self.partner.write(
            {
                "street": "123 Main Road",
                "city": "Port of Spain",
                "country_id": country.id,
            }
        )
        self.product_template.write(
            {
                "name": "Amoxicillin 500gm",
                "pharmacy_strength": "500mg",
            }
        )
        self.assertEqual(self.product._pharmacy_label_name(), "Amoxicillin 500mg")

        report_model = self.env[
            "report.noels_pharmacy.report_pharmacy_medication_label"
        ]
        snapshot = "%s, 123 Main Road, , Port of Spain, , %s" % (
            self.partner.name,
            country.name,
        )
        self.assertEqual(
            report_model._local_address(self.partner, snapshot),
            "123 Main Road, Port of Spain",
        )
        self.assertNotIn(country.name, report_model._local_address(self.partner))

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

    def test_short_fill_prompts_and_creates_remaining_fill_after_payment(self):
        prescription = self._create_prescription()
        prescription.refills_allowed = 0
        prescription.line_ids.dispense_qty = 7
        action = prescription.action_approve_prepare_print()
        prepare_wizard = self.env[action["res_model"]].browse(action["res_id"])

        decision_action = prepare_wizard.action_prepare_and_print()
        self.assertEqual(
            decision_action["res_model"],
            "pharmacy.remaining.fill.decision.wizard",
        )
        decision = self.env[decision_action["res_model"]].browse(
            decision_action["res_id"]
        )
        print_action = decision.action_create_remaining_fill()
        dispensing = prescription.dispensing_ids.sorted("id", reverse=True)[:1]

        self.assertEqual(print_action["type"], "ir.actions.report")
        self.assertEqual(dispensing.state, "ready")
        self.assertEqual(dispensing.remaining_fill_policy, "create")
        self.assertEqual(prescription.workflow_state, "ready")
        self.assertEqual(prescription.payment_status, "awaiting_payment")
        self.assertFalse(dispensing.backorder_ids)

        dispensing.action_confirm()
        self.assertEqual(len(dispensing.backorder_ids), 1)
        self.assertEqual(dispensing.backorder_ids.backorder_id, dispensing)
        self.assertEqual(dispensing.backorder_ids.line_ids.quantity, 14)
        self.assertEqual(prescription.workflow_state, "waiting")
        self.assertEqual(prescription.payment_status, "paid_balance_open")

    def test_short_fill_can_close_balance_and_edit_unpaid_preparation(self):
        prescription = self._create_prescription()
        prescription.refills_allowed = 0
        prescription.line_ids.dispense_qty = 7
        action = prescription.action_approve_prepare_print()
        prepare_wizard = self.env[action["res_model"]].browse(action["res_id"])
        decision_action = prepare_wizard.action_prepare_and_print()
        decision = self.env[decision_action["res_model"]].browse(
            decision_action["res_id"]
        )
        decision.action_close_remaining_balance()
        dispensing = prescription.dispensing_ids.sorted("id", reverse=True)[:1]

        original_barcode = dispensing.checkout_barcode
        edit_action = prescription.action_edit_dispensing_details()
        edit_wizard = self.env[edit_action["res_model"]].browse(edit_action["res_id"])
        self.assertTrue(original_barcode)
        self.assertEqual(dispensing.state, "draft")
        self.assertFalse(dispensing.checkout_barcode)
        self.assertEqual(edit_wizard.line_ids.quantity, 7)

        edit_decision_action = edit_wizard.action_prepare_and_print()
        edit_decision = self.env[edit_decision_action["res_model"]].browse(
            edit_decision_action["res_id"]
        )
        edit_decision.action_close_remaining_balance()
        self.assertEqual(dispensing.remaining_fill_policy, "close")
        dispensing.action_confirm()

        self.assertFalse(dispensing.backorder_ids)
        self.assertEqual(prescription.line_ids.closed_unfilled_qty, 14)
        self.assertEqual(prescription.line_ids.remaining_qty, 0)
        self.assertEqual(prescription.state, "dispensed")
        self.assertEqual(prescription.workflow_state, "done")
        self.assertEqual(prescription.payment_status, "paid")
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

