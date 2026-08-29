# Noel's Pharmacy Dispensing for Odoo 19 Community

This is one complete Odoo addon folder. Install the single app named **Noel's Pharmacy Dispensing** to enable the full pharmacy workflow.

## Included in this one module

- Patient profiles with name/contact/address, DOB, gender, blood group, emergency contact, allergies and full history
- Doctors/prescribers, diagnosis, notes and uploaded prescription images/PDFs
- Sequential auditable prescription numbers
- Refills, partial dispensing and remaining balances
- Odoo-style linked partial-fill documents with a dedicated follow-up queue, patient contact logging and email notification
- Pharmacist approval, initials and dispensing logs
- Backend pharmacist preparation, selectable 3 × 2 / 4 × 2 branded medication labels and scan-to-load POS checkout
- Simple receipt-level expiry records, purchase/receipt expiry capture and expiry monitoring without requiring native lots
- Product-specific low-stock monitoring based on native Odoo On Hand and Forecasted quantities
- Allergy, duplicate therapy and configurable drug interaction alerts
- Separate antibiotic, controlled-drug and narcotic registers
- Append-only audit history and reversible dispensing entries
- Native Sales, Point of Sale and Website/eCommerce integration
- Ministry/Pharmacy Board inspection reports, PDF histories and CSV audit exports

## GitHub and Cloudpepper

1. Create an empty GitHub repository.
2. Drag the `noels_pharmacy` folder into the repository root and commit it.
3. Connect the repository/branch to Cloudpepper.
4. Ensure the repository root is included in Odoo's custom addons path.
5. Update the Apps List, search for `Noel's Pharmacy Dispensing`, and install it.

The manifest installs the required native Odoo apps automatically. Odoo's existing Sales, POS, Website, Inventory, accounting and payment flows are extended, not replaced.

Pharmacy prescription, label and linked partial-fill controls apply only to products explicitly marked **Pharmacy Medicine**. Every other product continues through Odoo's standard workflows unchanged.

Install and complete the checklist in `docs/MANUAL_TEST_PLAN.md` on a staging database before using it in production.

## Dispensing workflow

1. Capture the patient, prescription document, doctor and medicines in the Pharmacy app. Enter Prescribed Qty and Qty Dispensed. Remaining Qty and the Odoo-style Unit Price, Taxes, Amount, Untaxed Amount and Total update immediately for only the quantity being supplied.
2. Select **Edit Dispensing**. The focused second window automatically brings forward the patient, address, prescriber, medicine, name/strength, quantity, directions and refills. Complete only missing label information, enter the simple Expiry Date if required, review the calculated Days to Expiry and Discard Date, then generate the POS barcode and print the labels. The Step 1 quantity is carried through read-only.
3. If the entered quantity is short, choose **Create Remaining Fill** or **Close Remaining Balance**. The choice is saved with the preparation; a linked Remaining Fill is created only after POS payment confirms the current supply.
4. Scan the printed `NPX...` Code 128 barcode anywhere on the main POS Product screen. Odoo selects the purchaser and automatically adds the entire prepared fill to the cart. Without a scanner, use **Actions → Load Prescription**, enter the same code and press Enter.
5. Reduce or remove a loaded medicine quantity if the actual supply changes. POS blocks quantities above the pharmacist-prepared balance. Complete Odoo's normal POS payment; only the final paid quantities are confirmed in the dispensing log, patient history and registers. Any short balance follows the selected Create Remaining Fill or Close Remaining Balance decision.

The prescription estimate is informational. Native POS remains authoritative for the customer's pricelist, taxes, discounts and final amount due.

When **Create Remaining Fill** is selected, POS payment creates a linked draft **Remaining Fill** document for the exact balance. Staff can see the previous fill and RX, record phone/WhatsApp contact, email the patient, open the balance document and prepare its barcode/labels. If the balance is also short supplied, the same decision is offered again. **Close Remaining Balance** records the closed quantity and user without placing it in the follow-up queue. Ordinary future refills are tracked but are not placed in the short-fill follow-up queue.

The prescription status bar stays intentionally simple: **Draft**, **Waiting**, **Ready**, and **Done**. Payment is shown separately as an Odoo-style badge so staff can distinguish a prepared unpaid fill from a paid fill with an outstanding remaining balance.

Medicine product forms include smart buttons for Prescriptions, Dispensed Items and open Partial Fills, while each partial-fill document links back to its RX, previous fill and original POS/Sales order where applicable.

Native Inventory transfers containing checked pharmacy medicines also show the linked patient, prescription and dispensing. The standard Contact search remains available, with additional Pharmacy Patient and Prescription search fields. Open prescriptions remain in Pharmacy Operations until stock is actually checked out or delivered; they are not represented as inventory transfers prematurely.

The sequential RX number identifies the clinical prescription. Each prepared fill/refill receives a different secure checkout barcode, preventing an old or paid fill from being cashed twice.

The default label is 3 × 2 inches (76.2 × 50.8 mm), matching the supplied direct-thermal rolls. A 4 × 2 inch option is also included. Either size can be reprinted from the dispensing record without changing the RX number, prepared fill or POS checkout barcode. Medication labels use their own fixed pharmacy layout and open directly for printing; they do not use or request Odoo's general document layout. Printed addresses intentionally omit the country, while the complete address remains unchanged on the native Odoo contact.

## Clinical rule data

The alert engine is included, but interaction rules must be populated from a licensed, pharmacist-approved clinical drug knowledge source. No guessed or unlicensed interaction database is bundled.
