/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";

function pharmacyOrderLines(order) {
    return order.lines
        .filter((line) => line.qty > 0 && line.product_id.product_tmpl_id.is_pharmacy_item)
        .map((line) => {
            const template = line.product_id.product_tmpl_id;
            return { product_id: line.product_id.id, name: line.product_id.display_name, quantity: line.qty, directions: template.pharmacy_default_directions || "" };
        });
}

patch(ControlButtons.prototype, {
    get pharmacyPrescriptionLabel() {
        const reference = this.currentOrder?.uiState?.pharmacyPrescription?.reference;
        return reference ? _t("Prescription %s", reference) : _t("Prescription Ready");
    },
});

function barcodeValue(code) {
    return String(code?.base_code || code?.code || code || "").trim().toUpperCase();
}

class PharmacyBarcodeDialog extends Component {
    static template = "noels_pharmacy.PharmacyBarcodeDialog";
    static components = { Dialog };
    static props = {
        close: Function,
        confirm: Function,
    };

    setup() {
        this.barcodeInput = useRef("barcodeInput");
        this.state = useState({ loading: false });
        onMounted(() => this.barcodeInput.el?.focus());
    }

    get dialogTitle() {
        return _t("Load Prescription");
    }

    get barcodePlaceholder() {
        return _t("Scan or enter the NPX barcode");
    }

    async submit() {
        if (this.state.loading) {
            return;
        }
        const barcode = barcodeValue(this.barcodeInput.el?.value);
        if (!barcode.startsWith("NPX")) {
            this.env.services.notification.add(
                _t("Enter the NPX barcode printed on the medication label."),
                { type: "warning" }
            );
            this.barcodeInput.el?.focus();
            this.barcodeInput.el?.select();
            return;
        }
        this.state.loading = true;
        try {
            if (await this.props.confirm(barcode)) {
                this.props.close();
            }
        } finally {
            this.state.loading = false;
        }
    }

    onKeydown(event) {
        event.stopPropagation();
        if (event.key === "Enter") {
            event.preventDefault();
            this.submit();
        }
    }
}

async function loadPreparedPrescription(component, rawBarcode) {
    const barcode = barcodeValue(rawBarcode);
    const order = component.currentOrder || component.pos.getOrder();
    if (!order) {
        return false;
    }
    order.uiState = order.uiState || {};
    const currentPrescription = order.uiState.pharmacyPrescription;
    if (currentPrescription?.barcode === barcode) {
        component.env.services.notification.add(_t("This prescription is already loaded."), {
            type: "warning",
        });
        return true;
    }
    if (currentPrescription?.exists) {
        component.dialog.add(AlertDialog, {
            title: _t("Prescription Already Loaded"),
            body: _t("Complete the current prescription order before loading another one."),
        });
        return false;
    }

    const result = await component.env.services.orm.call(
        "pharmacy.dispensing",
        "pos_load_prepared_checkout",
        [barcode, order.uuid]
    );
    if (!result.ok) {
        component.sound?.play("scan-error");
        component.dialog.add(AlertDialog, {
            title: _t("Prescription Cannot Be Loaded"),
            body: result.message,
        });
        return false;
    }

    const products = [];
    const missing = [];
    for (const item of result.lines) {
        const product = component.pos.models["product.product"].get(item.product_id);
        if (!product) {
            missing.push(item.name);
        } else {
            products.push({ item, product });
        }
    }
    if (missing.length) {
        component.sound?.play("scan-error");
        component.dialog.add(AlertDialog, {
            title: _t("Medicine Not Available in this POS"),
            body: _t("Enable these medicines in the POS and reload the session: %s", missing.join(", ")),
        });
        return false;
    }

    for (const { item, product } of products) {
        await component.pos.addLineToCurrentOrder(
            {
                product_id: product,
                product_tmpl_id: product.product_tmpl_id,
                qty: item.quantity,
                customer_note: item.instructions || "",
            },
            {},
            false
        );
    }

    let partner = component.pos.models["res.partner"]?.get(result.purchaser_partner_id);
    if (!partner && result.purchaser_partner_id) {
        const partners = await component.pos.data.searchRead(
            "res.partner",
            [["id", "=", result.purchaser_partner_id]]
        );
        partner = partners[0];
    }
    if (partner && order.getPartner() !== partner) {
        component.pos.setPartnerToCurrentOrder(partner);
    }
    order.uiState.pharmacyPrescription = result;
    component.sound?.play("beep");
    component.env.services.notification.add(
        _t("%s loaded for %s. Final paid quantities will be dispensed.", result.reference, result.patient_name),
        { type: "success" }
    );
    return true;
}

patch(ProductScreen.prototype, {
    async _barcodeProductAction(code) {
        const barcode = barcodeValue(code);
        if (!barcode.startsWith("NPX")) {
            return super._barcodeProductAction(...arguments);
        }
        await loadPreparedPrescription(this, barcode);
    },
});

patch(ControlButtons.prototype, {
    async onClickLoadPharmacyPrescription() {
        const order = this.currentOrder || this.pos.getOrder();
        if (order?.uiState?.pharmacyPrescription?.exists) {
            this.dialog.add(AlertDialog, {
                title: _t("Prescription Already Loaded"),
                body: _t("Complete the current prescription order before loading another one."),
            });
            return;
        }
        this.dialog.add(PharmacyBarcodeDialog, {
            confirm: (barcode) => loadPreparedPrescription(this, barcode),
        });
    },
});

patch(PaymentScreen.prototype, {
    async validateOrder(isForceValidate = false) {
        const result = await this.env.services.orm.call("pharmacy.prescription", "pos_validate_for_payment", [this.currentOrder.uuid, pharmacyOrderLines(this.currentOrder)]);
        if (!result.ok) {
            this.dialog.add(AlertDialog, { title: _t("Prescription Required"), body: result.message });
            return;
        }
        return super.validateOrder(isForceValidate);
    },
});
