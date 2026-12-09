import { useEffect, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";

// A single non-blocking read for visible cards also works on existing tills
// with cached products. This extension never touches the order or its lines.
patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);
        const orm = useService("orm");
        this.noelDates = useState({ rows: {} });
        useEffect((key) => {
            if (!key) return;
            let disposed = false;
            let busy = false;
            const ids = key.split(",").map(Number);
            const refresh = async () => {
                if (disposed || busy || document.hidden) return;
                busy = true;
                try {
                    const rows = await orm.read("product.template", ids, ["noel_expiry_pos", "noel_expiry_level"]);
                    if (!disposed) this.noelDates.rows = Object.fromEntries(rows.map((r) => [r.id, r]));
                } catch {
                    if (!disposed) this.noelDates.rows = Object.fromEntries(ids.map((id) => [
                        id, {noel_expiry_pos: "Expiry unavailable", noel_expiry_level: "missing"},
                    ]));
                } finally {
                    busy = false;
                }
            };
            const start = setTimeout(refresh, 120);
            const timer = setInterval(refresh, 60000);
            document.addEventListener("visibilitychange", refresh);
            return () => {
                disposed = true;
                clearInterval(timer);
                clearTimeout(start);
                document.removeEventListener("visibilitychange", refresh);
            };
        }, () => [Array.from(new Set(this.pos.productToDisplayByCateg.flatMap(([, products]) =>
            products.filter((p) => p.type === "consu" && p.tracking === "none").map((p) => p.id)
        ))).join(",")]);
    },
});
