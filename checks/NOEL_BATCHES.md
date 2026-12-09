# Noel’s Pharmacy | Batch monitoring

Open **Inventory → Products → Batches & Expiry** or **Noel’s Pharmacy → Monitoring → Batches & Expiry**. The list uses the same pharmacy expiry records as the original monitor. Filter by date, search by batch, product or barcode, or group by expiry month. Use the standard export for reporting. Each product’s warning days control its badge. The date filters use fixed windows.

## Identify a batch

1. Look up the item and check its receipt, expiry and pack. Fill in the printed batch number on the existing record. A blank number means the pack has not been verified.
2. For stock without a record, choose New, select the pharmacy product, enter the printed batch number, expiry date and quantity in the product unit, then save. Do not duplicate a receipt. Receipt-controlled fields stay locked. This does not receive stock.
3. Review expired entries and the next 30 days first. If one historical receipt combines different batches, reconcile it before enabling selection. The original pharmacy model supports one expiry record per receipt move.

## Deployment

The source of the already imported monitor is in `importable_addons/noels_batch_monitor`. Keep it outside the standard addon path so an imported Odoo module is not installed twice. The server addon `noels_pos_batch` goes through the pharmacy Git repository. It depends on `noels_pharmacy` and can also use existing expiry references when printed codes are blank.

Pull the Git update, refresh Apps, clear the Apps filter and activate **Noel's POS Batch Selection**. Reload POS after pending orders sync. Reload again after entering the first expiry record for a new product. No historical orders are assigned retroactively.

## At the till

For normal sales the cashier matches the pack to the printed code, date and expiry reference when multiple eligible rows exist. A single eligible row is selected automatically. Verify its label in the cart. If it differs, remove the line and review the records. A missing printed number, an expired row or two packs with the same date can make physical identification difficult. Never guess a batch from a date alone.

The selection applies to normal product clicks and scans for quantity-tracked products with active pharmacy expiry records. Empty, expired and incompatible unit rows are excluded. No eligible row stops the item from being added. Batch checks require connectivity. Standard lot products and prepared prescriptions retain their own workflows. Quantities from separate batches need separate lines.

**Batch estimate** starts with receipts less confirmed dispensing and subtracts linked paid retail units from activation onward. It is not a physical count. Older retail sales, unrelated transfers, adjustments and returns need review. Returns keep the original link and do not automatically become saleable. Product on-hand remains controlled by Odoo.

## Checks

Run `python checks/test_batches.py` with python-dateutil and `node checks/pos_batch.mjs` from the repository root. These use actual filter domains and simulated records and POS services. For full database testing use a copy with two verified batches, check scan, cancellation, split quantities, checkout, refund, and concurrent tills. Verify native stock moves once and that prepared prescriptions are not counted twice.
