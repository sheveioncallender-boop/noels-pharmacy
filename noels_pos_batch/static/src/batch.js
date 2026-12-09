import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { SelectionPopup } from "@point_of_sale/app/components/popups/selection_popup/selection_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";

function warn(pos, error) {
    pos.dialog.add(AlertDialog, {
        title: _t("Check the batch"),
        body: error.data?.message || error.message || _t("Reconnect to verify this pack."),
    });
}

patch(PosStore.prototype, {
    async addLineToOrder(vals, order, opts = {}, configure = true) {
        const tmpl = typeof vals.product_tmpl_id === "number"
            ? this.models["product.template"].get(vals.product_tmpl_id) : vals.product_tmpl_id;
        // Prepared prescription import uses configure=false and has its own dispensing allocation.
        if ((!configure && !opts.code) || !tmpl?.noel_batch_lookup || vals.qty < 0 || order.preset_id?.is_return) {
            return super.addLineToOrder(...arguments);
        }
        const line = await super.addLineToOrder(vals, order, { ...opts, merge: false }, configure);
        if (!line || line.qty <= 0) {
            return line;
        }
        line.uiState.noelSelecting = true;
        try {
            const rows = await this.data.call("pos.config", "noel_choices", [[this.config.id], line.product_id.id]);
            if (rows === false) {
                return line;
            }
            const choices = rows.map((row) => {
                const used = order.getOrderlines().filter((l) => l !== line && l.qty > 0 && l.noel_batch_key === row.id)
                    .reduce((total, l) => total + l.qty, 0);
                return { ...row, free: row.balance - used };
            }).filter((row) => row.free > 0.000001);
            if (!choices.length) {
                throw new Error(_t("No current batch is available. Check the expiry records and units for this product."));
            }
            const choice = choices.length === 1 ? choices[0] : await makeAwaitable(this.dialog, SelectionPopup, {
                title: _t("Match the batch and expiry on the pack"),
                list: choices.map((row) => ({ id: row.id, item: row,
                    label: row.label + "  ·  " + _t("%s left", Number(row.free.toFixed(4))) })),
            });
            if (!choice) {
                order.removeOrderline(line);
                return;
            }
            if (line.qty > choice.free + 0.000001) {
                throw new Error(_t("Not enough in this batch. Add separate lines for different batches."));
            }
            line.update({ noel_batch_key: choice.id, noel_batch_label: choice.label });
            return line;
        } catch (error) {
            order.removeOrderline(line);
            warn(this, error);
        } finally {
            if (line.uiState) {
                line.uiState.noelSelecting = false;
            }
        }
    },
});

patch(PosOrderline.prototype, {
    canBeMergedWith(other) {
        return !this.uiState.noelSelecting && !other.uiState.noelSelecting &&
            (this.noel_batch_key || 0) === (other.noel_batch_key || 0) && super.canBeMergedWith(other);
    },
});

patch(OrderPaymentValidation.prototype, {
    async isOrderValid(force) {
        const lines = this.order.getOrderlines();
        if (lines.some((l) => l.uiState.noelSelecting)) {
            return false;
        }
        const rows = lines.filter((l) => l.qty > 0 && l.noel_batch_key).map((l) => ({
            product: l.product_id.id, key: l.noel_batch_key, label: l.noel_batch_label, qty: l.qty,
        }));
        if (rows.length) {
            try {
                await this.pos.data.call("pos.config", "noel_validate_cart", [[this.pos.config.id], rows]);
            } catch (error) {
                warn(this.pos, error);
                return false;
            }
        }
        return super.isOrderValid(...arguments);
    },
});
