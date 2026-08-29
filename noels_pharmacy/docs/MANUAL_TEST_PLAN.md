# Manual acceptance test plan

Run these tests on an Odoo 19 Community staging database cloned from production.

## Setup

- Sign in as the Odoo Administrator and verify **Edit Dispensing** opens without manually creating a pharmacy staff profile; confirm an active Pharmacy Manager profile is created automatically for audit initials.
- Configure one cashier, pharmacist, manager and auditor.
- Configure an OTC item, an antibiotic, a controlled drug and a narcotic.
- Add active ingredients, one known allergy and one blocking interaction rule.
- Set pharmacy expiry warning days and low-stock thresholds on the sample medicines. Leave native lot tracking off for the simple pharmacy-expiry test.
- Install and calibrate the Arkscan 2054A with 3 × 2 inch direct-thermal stock; have 4 × 2 inch stock available for the alternate-size test.

## POS

1. Sell only OTC products normally; payment must remain native.
2. Sell a non-pharmacy product and verify no pharmacy prescription, label or partial-fill document is created; native Odoo behavior must remain unchanged.
3. Add a prescription-required item manually; payment must stop and direct the cashier to prepare it in the Pharmacy app and scan its barcode.
4. In the Pharmacy app, capture an existing patient and a walk-in/new patient.
5. Test physical, WhatsApp, email PDF and printed source options.
6. Upload JPG, PNG, WebP and PDF; reject unsupported or over-10-MB files.
7. Add medicines, Prescribed Qty and Qty Dispensed; verify Remaining Qty and the Odoo-style Unit Price, Taxes, Amount, Untaxed Amount and Total recalculate from Qty Dispensed only.
8. Select **Edit Dispensing** as the logged-in pharmacist. Verify patient address, prescriber, medicine name/strength, Qty Dispensed and directions are prefilled; complete only missing label details and verify clinical checks, approval, preparation and label generation complete together.
9. Verify Expiry Date is a plain editable date, Days to Expiry recalculates automatically, no expiry-record selector is shown, and Discard Date prints on the label.
10. Verify **Generate Barcode & Print Labels** opens the medication-label PDF directly, without Odoo's **Configure your document layout** window. Confirm one horizontal 3 × 2 label per prepared medication, no extra blank page, no clipping or overlapping text, an embedded Noel's logo and a full-width horizontal Code 128 barcode with clean white space on both ends.
11. Confirm pharmacy and patient label addresses have no country or blank comma fragments, the medicine strength is shown once, and a whole quantity prints as `10` rather than `10.0`.
12. Enter a Qty Dispensed below the current available quantity. Verify Generate and Print opens the Remaining Fill decision with **Create Remaining Fill**, **Close Remaining Balance**, and Cancel.
13. Choose **Create Remaining Fill** and verify no balance document exists before payment. Scan and pay the prepared barcode in POS; verify the linked draft Remaining Fill is then created for the exact balance and the prescription shows **Waiting** plus **Paid — Remaining Fill Open**.
14. Repeat with **Close Remaining Balance** and verify POS payment closes only the short quantity, creates no follow-up document, and records the decision in the dispensing chatter and audit log.
15. From an unpaid Ready prescription, select **Edit Dispensing**. Verify the barcode is invalidated, the same quantities and label details reopen for editing, and generating again produces a new barcode.
16. Scan any printed `NPX...` checkout barcode from the main Product screen and verify the purchaser and complete prepared fill load automatically. Scan it with the label held normally; the scanner should not need to be rotated. Without a scanner, open **Actions → Load Prescription**, type the value printed beneath the bars and press Enter; verify the result is identical.
17. Reduce one loaded medicine quantity and remove another loaded medicine line. Verify quantities above the prepared balance are blocked, while ordinary non-prescription products can still be added normally.
18. Verify POS applies the configured pricelist, tax and discounts independently of the prescription's read-only estimate.
19. Scan the same barcode again and verify products are not duplicated.
20. Take native payment and verify only the final paid medicine quantities reach the dispensing log, patient history and regulated registers; verify the exact short balance becomes a linked Remaining Fill when that option was selected.
21. Scan the paid barcode again and verify it is blocked as already dispensed.
22. Prepare a refill and verify it receives a new barcode while retaining the original RX number.
23. Return an unpaid fill to preparation and verify its old printed barcode becomes invalid.
24. Prepare another fill with 4 × 2 selected and verify the PDF/media size and barcode scan.
25. Reprint the same ready fill using both explicit size buttons; confirm its RX number and checkout barcode remain unchanged and every print is logged.
26. Partially fulfil a Remaining Fill and verify the next balance document is created and linked to the previous one, matching Odoo's backorder chain.
27. Record a phone/WhatsApp follow-up, send the patient email, open the Remaining Fill document, prepare its barcode/labels and verify the contact history remains in the chatter/audit trail.
28. Open the medicine product and verify its Prescriptions, Dispensed Items and Partial Fills smart buttons open correctly filtered records.
29. Open the native Inventory transfer created by the POS checkout, verify its patient/RX/dispensing links, and find it using Contact, Pharmacy Patient and Prescription search. Verify an unchecked product transfer has no pharmacy links.

## Inventory monitoring

1. Add an expected expiry to a purchase order medicine line.
2. Receive the medicine, enter Actual Expiry and validate the receipt.
3. Verify one Expiry Monitoring record links the product, vendor, purchase, receipt, quantity and expiry date.
4. Attempt to receive an expiry-tracked medicine without Actual Expiry and verify validation is blocked.
5. Attempt to prepare an expired medicine and verify it is blocked.
6. Set On Hand or Forecasted at/below the product threshold and verify Low Stock Monitoring shows the correct status.
7. Verify both monitoring CSV files are included in the inspection export.

## Sales

1. Confirm a normal OTC sale with no extra gate.
2. Attempt to confirm a regulated sale without RX; it must stop.
3. Create the prescription from the quotation, review alerts, approve and confirm.
4. Complete native delivery/invoicing and create the linked dispensing record.
5. Verify Odoo Mates postings match an equivalent non-pharmacy sale.

## Website

1. Verify the regulated-product and cart notices.
2. Sign in, upload a prescription and verify the sale-order link.
3. Approve the prescription and complete native checkout/payment.
4. Verify the customer can see only their own prescription history.

## Clinical and regulatory

1. Confirm an allergy conflict creates a blocking alert.
2. Confirm a configured interaction creates the expected severity.
3. Confirm repeated ingredient/class creates duplicate-therapy warning.
4. Record and verify a pharmacist override reason.
5. Partially dispense, confirm remaining balance, then dispense a refill.
6. Confirm register entries land in every register assigned to the medicine.
7. Reverse a dispensing as manager and verify compensating entries.
8. Attempt to reverse an earlier fill while any linked child or later partial-fill document is still open and verify it is blocked.
9. Attempt edits/deletes of confirmed registers, audit events and dispensing lines.
10. Export the inspection PDF and CSV ZIP and reconcile totals to source records.

## Upgrade and recovery

1. Upgrade the single `noels_pharmacy` module on staging.
2. Reopen POS after asset upgrade.
3. Re-run one OTC transaction and one backend-prepared/barcode-scanned prescription transaction.
4. Restore the staging backup once to prove database/filestore recovery.
