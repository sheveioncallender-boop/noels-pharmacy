import { patch } from "@web/core/utils/patch";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { BatchEditor } from "./editor";

patch(ProductScreen.prototype, {
    noelsEditBatches(product) {
        this.dialog.add(BatchEditor, {
            templateId: product.id,
            readOnly: this.pos.getCashier()?._role !== "manager",
            found: () => { product.noel_batch_lookup = true; },
            changed: () => { product.noel_batch_lookup = true; },
        });
    },
});
