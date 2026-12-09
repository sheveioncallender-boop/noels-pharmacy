import { Component, useState, onWillStart } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class BatchEditor extends Component {
    static template = "noels_batch_cards.Editor";
    static components = { Dialog };
    static props = {
        close: Function, templateId: Number,
        readOnly: { type: Boolean, optional: true },
        found: { type: Function, optional: true },
        changed: { type: Function, optional: true },
    };
    setup() {
        this.orm = useService("orm");
        this.state = useState({ data: null, draft: null, busy: false, error: "", notice: "" });
        onWillStart(async () => {
            try {
                this.state.data = await this.orm.call("product.template", "noel_card_rows", [[this.props.templateId]]);
                if (this.state.data.rows.length) this.props.found?.();
            } catch (error) {
                this.state.error = error.data?.message || _t("Unable to open batches. Check your connection and inventory permissions.");
            }
        });
    }
    get title() {
        return _t("Batches & Expiry");
    }
    dateLabel(value) {
        return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" })
            .format(new Date(value + "T12:00:00"));
    }
    edit(row) {
        if (this.props.readOnly || this.state.busy) return;
        const data = this.state.data;
        this.state.error = this.state.notice = "";
        this.state.draft = row ? { ...row } : {
            code: "", date: "", quantity: "", unit: data.unit,
            variant: data.variants.length === 1 ? data.variants[0].id : "",
        };
    }
    cancel() {
        this.state.error = "";
        this.state.draft = null;
    }
    async save() {
        if (this.state.busy || this.props.readOnly) return;
        const d = this.state.draft;
        this.state.error = "";
        if (!d.variant || !d.code.trim() || !d.date || d.quantity === "" ||
            !Number.isFinite(Number(d.quantity)) || Number(d.quantity) < 0 || (!d.id && !Number(d.quantity))) {
            this.state.error = _t("Check the product, batch number, expiry and quantity.");
            return;
        }
        this.state.busy = true;
        try {
            const data = await this.orm.call("product.template", "noel_card_save", [[this.props.templateId], {
                id: d.id || false, revision: d.revision || "", variant: Number(d.variant),
                code: d.code.trim(), date: d.date, quantity: Number(d.quantity),
            }]);
            this.state.data = data;
            this.state.draft = null;
            this.state.notice = _t("Batch saved. Inventory is unchanged.");
            this.props.changed?.();
        } catch (error) {
            this.state.error = error.data?.message || _t("Save could not be confirmed. Reopen the list before retrying.");
        } finally {
            this.state.busy = false;
        }
    }
}
