# Changelog

## 19.0.5.3.2

- Replaced the narrow rotated checkout barcode with a full-width horizontal Code 128 barcode designed for ordinary handheld scanners.
- Generates the barcode as vector SVG so wkhtmltopdf and thermal-printer scaling cannot soften or change the module-width ratios.
- Restored a standards-safe twelve-module white quiet zone on both sides of the barcode.
- Prints the exact `NPX...` checkout value beneath the bars for manual POS entry when a scanner is unavailable.
- Rebalanced the 3 x 2 and 4 x 2 label sections so the larger barcode fits without overlap, clipping or an extra page.

## 19.0.5.3.1

- Fixed the POS style compilation failure caused by Sass evaluating a mixed-unit CSS `min()` expression.
- Replaced the expression with Odoo-compatible fixed and maximum width properties while preserving the responsive barcode-entry window.

## 19.0.5.3.0

- Added **Actions → Load Prescription** in POS with a focused scan/manual-entry field for staff testing without a physical scanner.
- Kept physical `NPX...` scanning automatic from the main Product screen while preventing the code from being treated as an ordinary product search.
- Automatically loads the patient and every prepared medicine into the native POS cart with the pharmacist-prepared quantities.
- Allows staff to reduce or remove individual prepared medicine quantities before payment while blocking quantities above the approved prepared balance.
- Makes the final paid POS quantities authoritative for the dispensing log, patient history and regulated-drug registers.
- Creates the linked Remaining Fill after payment for the exact unpaid medicine balance, including a fully removed line, without producing zero-quantity dispensing entries.
- Leaves ordinary non-prescription products and native Odoo prices, taxes, discounts, stock and payment behavior unchanged.

## 19.0.5.2.0

- Simplified the prescription header to the native-style stages **Draft → Waiting → Ready → Done**.
- Added a separate payment badge showing Not Ready, Awaiting POS Payment, Paid, or Paid — Remaining Fill Open.
- Replaced the three Continue buttons with one **Edit Dispensing** action that reopens the unpaid dispensing-and-label window and safely invalidates the old barcode before changes.
- Added an Odoo-style short-fill decision after Generate and Print: **Create Remaining Fill** or **Close Remaining Balance**.
- Delayed creation of the linked Remaining Fill until POS payment confirms the current supply, preventing abandoned unpaid labels from creating false outstanding balances.
- Added immutable, auditable closed-balance records when staff choose not to carry the unfilled quantity forward.
- Moved partial-fill phone/WhatsApp and email actions into the follow-up tab to keep the prescription header compact.

## 19.0.5.1.2

- Polished the 3 × 2 and 4 × 2 medication labels with fixed-height sections and safer thermal-printer spacing.
- Removed the country from printed pharmacy and patient addresses without changing the underlying Odoo contacts.
- Removed blank comma fragments from label addresses and embedded the approved Noel's logo directly in the PDF.
- Removed the human-readable checkout code that overlapped the vertical barcode; the scannable bars remain.
- Prevented the extra blank label page and formatted whole quantities without a trailing decimal.
- Normalized medicine name and strength so equivalent product wording such as `500gm` and `500mg` is printed only once.

## 19.0.5.1.1

- Bypassed Odoo's general **Configure your document layout** wizard for medication labels; label printing now opens the PDF directly.
- Corrected custom paper orientation so 3 × 2 and 4 × 2 labels render horizontally at their true dimensions.
- Rebuilt the thermal label into a fixed, unclipped pharmacy layout with clear patient, directions, medicine, quantity, refill, discard, prescriber and pharmacist sections.
- Embedded the Code 128 POS checkout barcode directly in the report so it cannot be replaced by broken-image text during PDF generation.
- Disabled automatic PDF shrinking and reduced the paper margins for reliable actual-size thermal printing.

## 19.0.5.1.0

- Simplified Step 2 so label information is prefilled from the Odoo company, patient contact, prescription and medicine product.
- Added an editable patient-address snapshot and editable **Medication Name & Strength** wording for missing label information.
- Replaced the visible expiry-record selector with one plain **Expiry Date** field and an automatic **Days to Expiry** calculation.
- Kept receipt expiry records internal for purchase traceability while removing them from the dispensing-label workflow.
- Updated medication labels to use the reviewed patient address and medication wording, and to print the requested Discard Date without adding a separate expiry line.

## 19.0.5.0.2

- Fixed **Generate Barcode & Print Labels** failing because the temporary dispensing line referenced a field that exists only on the prescription line.
- Quantity validation now uses the wizard line's actual read-only **Available Qty** value before generating labels.

## 19.0.5.0.1

- Removed the pharmacy-profile setup barrier for Odoo system administrators.
- An administrator is now transparently assigned an active Pharmacy Manager profile when a pharmacist identity is required, preserving initials and the clinical audit trail without interrupting the workflow.

## 19.0.5.0.0

- Added Odoo-style linked partial-fill documents: every short supply creates one draft balance document, and another linked document is created if that balance is also short supplied.
- Added Previous Fill and Partial Fills smart buttons, original POS/Sales order traceability, and dedicated open-partial-fill operations.
- Added medicine smart buttons for Prescriptions, Dispensed Items and open Partial Fills.
- Added patient, RX and dispensing links to native Inventory transfers that contain checked pharmacy medicines, including Transfer search fields; ordinary transfers remain unchanged.
- Enforced the Pharmacy Medicine boundary on prescription and partial-fill lines so unchecked products retain native Odoo behavior.
- Reduced the prescription medicine grid to Prescribed Medicine, Prescribed Qty, Qty Dispensed and Remaining Qty, followed by Odoo-style Unit Price, Taxes and Amount columns.
- Qty Dispensed is entered once in Step 1; Remaining Qty, line Amount, Untaxed Amount, Taxes and Total recalculate from only the quantity being supplied.
- Removed Supply Now, Authorized Quantity and prescription-line Product UOM fields; the medicine's native Odoo unit is used internally.
- Added a focused second-step Dispensing & Label Details window for directions, dosage, route, frequency, duration, substitution, expiry, discard date, cautions and label size; the Step 1 quantity is carried through read-only.
- The second step now approves, creates the POS-ready dispensing record, generates the checkout barcode and prints medication labels in one action.
- Grouped the Pharmacy header into Operations, Logs & Registers, Monitoring and Configuration without removing existing functions.
- Prevented reversal of an earlier dispensing while any later document in its linked partial-fill chain remains open.
- Updated the `NPX...` scanner interception to Odoo 19's current POS product-barcode hook and native order-line payload.

## 19.0.4.0.2

- Added a recovery-safe legacy `pharmacy.patient.mobile` compatibility alias that reads and writes Odoo's native `res.partner.phone` value.
- Added the matching hidden prescription compatibility alias so databases interrupted during the previous upgrade can initialize before their views are refreshed.
- The patient and prescription interfaces continue to display only Odoo's native Phone field.

## 19.0.4.0.1

- Removed the invalid `res.partner.mobile` dependency that prevented Odoo 19 Community from initializing its model registry.
- Consolidated patient contact details and partial-fill follow-up on Odoo's native `res.partner.phone` field.

## 19.0.4.0.0

- Rebuilt the patient form around a clearly labelled patient name, native contact details, address, DOB, age, gender, blood group, primary doctor, allergies and emergency contact.
- Added patient smart buttons for prescriptions, item-level dispensing history, partial fills and printable history.
- Reduced the core workflow to one pharmacist action: **Approve, Prepare & Print**; labels are then scanned into native POS for payment.
- Added a per-line **Supply Now** quantity so genuine short fills are captured without adding an extra wizard.
- Added a dedicated Partial Fills queue, due dates, phone/WhatsApp contact logging, patient email notifications and one-click balance preparation.
- Kept normal future refills separate from genuine partial-fill follow-up.
- Added simple receipt-level pharmacy expiry records, expected expiry on purchase lines and actual expiry validation on receipts without requiring native lots.
- Added Expiry Monitoring and product smart buttons with earliest-expiry selection for dispensing and label printing.
- Added product-specific low-stock thresholds and Low Stock Monitoring using native Odoo On Hand and Forecasted quantities.
- Added a searchable, exportable, read-only item-level Dispensing Log.
- Added pharmacy expiry details to labels, regulatory registers and inspection CSV exports.

## 19.0.3.0.2

- Rounded custom paper dimensions to whole millimetres as required by Odoo 19's integer `report.paperformat` fields.
- The physical targets remain 3 × 2 inches and 4 × 2 inches using printer-safe 76 × 51 mm and 102 × 51 mm report pages.

## 19.0.3.0.1

- Calibrated medication labels for the Arkscan 2054A direct-thermal printer.
- Added a label-size selector per prepared fill with 3 × 2 inch as the default and 4 × 2 inch as an alternate.
- Added explicit 3 × 2 and 4 × 2 reprint actions without changing the prescription or checkout barcode.
- Reflowed the label into a compact monochrome layout for reliable direct-thermal output.
- Shortened checkout barcode tokens while retaining 48 random bits, improving scan clarity on the smaller stock.
- Added printer, media-calibration and actual-size setup checks to the deployment documentation.

## 19.0.3.0.0

- Replaced cashier-side prescription capture with a backend-first pharmacist workflow.
- Added `Draft / Preparing → Ready for POS → Paid / Dispensed` fill states.
- Added a unique secure `NPX...` checkout barcode per prepared fill/refill.
- Added one-scan POS loading of all prepared medicines, quantities and instructions.
- Added duplicate-scan, expired, already-paid, wrong-quantity and unavailable-POS-product controls.
- Kept payment, stock deduction and receipts in Odoo's native POS flow.
- Rebuilt Noel's medication label with patient, RX, fill date, medicine, instructions, quantity, refills, discard date, prescriber, pharmacist and Code 128 barcode.
- Added auditable label print/reprint counters and invalidation when a fill returns to preparation.

## 19.0.2.0.4

- Granted Odoo system administrators the Pharmacy Manager role automatically through group implication.
- Ensured administrators can see the Noel's Pharmacy app and access all pharmacy menus and configuration after upgrade.

## 19.0.2.0.3

- Updated report action permissions from `groups_id` to Odoo 19's `group_ids` field.
- Applied the fix to the inspection pack and patient prescription history reports.

## 19.0.2.0.2

- Updated all Pharmacy search-view groups for Odoo 19's attribute-free `<group>` syntax.
- Validated the patient, prescription, dispensing, regulatory-register and audit search views together.
- Updated the website product notice to inherit Odoo 19's dedicated `website_sale.cta_wrapper` template.

## 19.0.2.0.1

- Updated pharmacy security groups for Odoo 19's `res.groups.privilege` model.
- Kept operational roles hierarchical while leaving the auditor role independently assignable.
- Updated legacy SQL constraint declarations to Odoo 19 `models.Constraint` declarations.

## 19.0.2.0.0

- Consolidated Core, Sales, POS, Website and Reporting into one installable `noels_pharmacy` module folder.
- Updated all security, report, view, controller and POS asset references for the single-module layout.
- Simplified GitHub and Cloudpepper deployment to one folder and one app installation.

## 19.0.1.0.0

- Added branded pharmacy app and role-based security.
- Added patient, allergy, prescriber and pharmacy staff profiles.
- Added medicine metadata to native Odoo products.
- Added prescriptions, sequential permanent RX numbers, refills and partial balances.
- Added configurable allergy, interaction and duplicate-therapy alerts.
- Added pharmacist approval, documented overrides, dispensing and reversals.
- Added immutable Antibiotic, Controlled Drug and Narcotics registers.
- Added append-only clinical audit events.
- Added branded medication labels.
- Added native Sales order integration.
- Added the original POS prescription capture and payment gate (superseded in 19.0.3.0.0 by backend preparation and barcode checkout).
- Added eCommerce prescription notices/uploads and secured portal history.
- Added Ministry/Board inspection PDF, separate CSV inspection pack and patient history PDF.
