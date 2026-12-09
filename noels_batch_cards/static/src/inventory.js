import { Component, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { BatchEditor } from "./editor";

class InventoryBatchButton extends Component {
    static props = { ...standardWidgetProps };
    static template = xml`
        <button type="button" class="btn btn-outline-primary my-2" t-on-click.stop="open">
            <i class="fa fa-calendar me-2" aria-hidden="true"/>Batches &amp; Expiry
        </button>`;
    setup() {
        this.dialog = useService("dialog");
    }
    open() {
        const record = this.props.record;
        if (!record.resId) return;
        let saved = false;
        this.dialog.add(BatchEditor, { templateId: record.resId, changed: () => { saved = true; } }, {
            onClose: async () => {
                if (saved && !(await record.isDirty())) await record.load();
            },
        });
    }
}
registry.category("view_widgets").add("noels_batch_launcher", { component: InventoryBatchButton });
