import { status } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    Many2ManyTagsField,
    many2ManyTagsField,
} from "@web/views/fields/many2many_tags/many2many_tags_field";
import { CheckResultPopover } from "./check_result_popover";

export class CheckResultTagsField extends Many2ManyTagsField {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this._openTagResId = null;
        this.checkResultPopover = usePopover(CheckResultPopover, {
            position: "bottom-start",
            onClose: () => {
                this._openTagResId = null;
            },
        });
    }

    getTagProps(record) {
        const props = super.getTagProps(record);
        if (record.data.detail_html || record.data.action_label) {
            return {
                ...props,
                canEdit: true,
                onClick: (ev) => this.onTagClick(ev, record),
            };
        }
        return props;
    }

    onTagClick(ev, record) {
        ev.stopPropagation();
        ev.preventDefault();
        if (this.checkResultPopover.isOpen && this._openTagResId === record.resId) {
            this.checkResultPopover.close();
            return;
        }
        this._openTagResId = record.resId;
        this.checkResultPopover.open(ev.currentTarget, {
            resId: record.resId,
            title: record.data.display_name || "",
            severity: record.data.severity || false,
            detailHtml: record.data.detail_html || "",
            actionLabel: record.data.action_label || "",
            onResolve: () => this.onResolve(record.resId),
        });
    }

    async onResolve(checkResultId) {
        const act = await this.orm.call("riverflow.check.result", "action_resolve", [[checkResultId]]);
        if (act) {
            if (act.type === "ir.actions.act_window" && !act.views && act.view_mode) {
                act.views = act.view_mode.split(",").map((mode) => [false, mode.trim()]);
            }
            await this.action.doAction(act, {
                onClose: async (infos) => {
                    if (!infos?.noReload && status(this) !== "destroyed") {
                        await this.props.record.model.root?.load?.();
                    }
                },
            });
        }
    }
}

export const checkResultTagsField = {
    ...many2ManyTagsField,
    component: CheckResultTagsField,
    displayName: _t("Check Result Tags"),
    relatedFields: ({ options }) => {
        const related = [...many2ManyTagsField.relatedFields({ options })];
        const existingNames = new Set(related.map((field) => field.name));
        for (const extra of [
            { name: "color", type: "integer" },
            {
                name: "severity",
                type: "selection",
                selection: [
                    ["info", _t("Info")],
                    ["warning", _t("Warning")],
                    ["error", _t("Error")],
                ],
            },
            { name: "detail_html", type: "html" },
            { name: "action_label", type: "char" },
        ]) {
            if (!existingNames.has(extra.name)) {
                related.push(extra);
            }
        }
        return related;
    },
};

registry.category("fields").add("riverflow_check_result_tags", checkResultTagsField);
