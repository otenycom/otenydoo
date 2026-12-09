import { Component, markup } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

const SEVERITY_BADGE_CLASSES = {
    error: "text-bg-danger",
    warning: "text-bg-warning",
    info: "text-bg-info",
};

const ODOO_MODEL_LINK_RE = /^\/odoo\/m-([a-z0-9_.]+)\/(\d+)$/;

export class CheckResultPopover extends Component {
    static template = "riverflow.CheckResultPopover";
    static props = {
        resId: Number,
        title: String,
        severity: { type: [String, Boolean], optional: true },
        detailHtml: { type: [String, Boolean], optional: true },
        actionLabel: { type: [String, Boolean], optional: true },
        onResolve: Function,
        close: Function,
    };

    setup() {
        this.action = useService("action");
    }

    get detailMarkup() {
        return this.props.detailHtml ? markup(this.props.detailHtml) : "";
    }

    get severityBadgeClass() {
        return SEVERITY_BADGE_CLASSES[this.props.severity] || "text-bg-secondary";
    }

    async onBodyClick(ev) {
        const link = ev.target.closest('a[href^="/odoo/m-"]');
        if (!link) {
            return;
        }
        if (ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) {
            return;
        }
        const match = (link.getAttribute("href") || "").match(ODOO_MODEL_LINK_RE);
        if (!match) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const [, res_model, rawId] = match;
        const res_id = Number.parseInt(rawId, 10);
        this.props.close();
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model,
            res_id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async onClickResolve(ev) {
        ev.stopPropagation();
        this.props.close();
        await this.props.onResolve();
    }
}
