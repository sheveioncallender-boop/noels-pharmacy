/** @odoo-module **/

import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { formatPercentage } from "@web/views/fields/formatters";
import { parseMonetary } from "@web/views/fields/parsers";

export function markupRatio(price, cost) {
    if (!Number.isFinite(price) || !Number.isFinite(cost) || cost <= 0) {
        return null;
    }
    const ratio = (price - cost) / cost;
    return Number.isFinite(ratio) ? ratio : null;
}

export class ProductMarkup extends Component {
    static template = "noels_product_markup.Indicator";
    static props = standardWidgetProps;

    setup() {
        this.root = useRef("indicator");
        this.preview = useState({ field: null, value: null });
        // Odoo commits the price on change. Preview the active input before
        // that happens, without triggering writes, onchanges or save actions.
        useEffect((el, record, id) => {
            this.preview.field = null;
            const scope = el?.closest(".o_inner_group") || el?.closest(".o_form_sheet");
            if (!scope) return;
            const input = ({ target }) => {
                const name = target.closest(".o_field_widget")?.getAttribute("name");
                if (name !== this.priceField && name !== "standard_price") return;
                this.preview.field = name;
                try {
                    this.preview.value = target.value.trim() ? parseMonetary(target.value, { allowOperation: true }) : null;
                } catch {
                    this.preview.value = null;
                }
            };
            const clear = () => { this.preview.field = null; };
            scope.addEventListener("input", input);
            scope.addEventListener("focusout", clear);
            return () => {
                scope.removeEventListener("input", input);
                scope.removeEventListener("focusout", clear);
            };
        }, () => [this.root.el, this.props.record, this.props.record.resId]);
    }

    get priceField() {
        return this.props.record.resModel === "product.product" ? "lst_price" : "list_price";
    }

    get indicator() {
        const data = this.props.record.data;
        const value = (key) => this.preview.field === key ? this.preview.value : data[key];
        const ratio = markupRatio(value(this.priceField), value("standard_price"));
        if (ratio === null) return { label: "N/A", style: "text-muted bg-light" };
        return {
            label: formatPercentage(ratio, { digits: [16, 2] }),
            style: ratio < 0 ? "text-danger bg-danger-subtle" :
                ratio > 0 ? "text-success bg-success-subtle" : "text-body bg-light",
        };
    }
}

registry.category("view_widgets").add("noels_product_markup", { component: ProductMarkup });
