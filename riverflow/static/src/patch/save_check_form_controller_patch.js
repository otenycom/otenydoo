import { onPatched, status } from "@odoo/owl";
import { FormController } from "@web/views/form/form_controller";
import { useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

function findScrollContainer(el) {
    let parent = el.parentElement;
    while (parent && parent !== document.body && parent !== document.documentElement) {
        const overflowY = getComputedStyle(parent).overflowY;
        if (
            (overflowY === "auto" || overflowY === "scroll") &&
            parent.scrollHeight > parent.clientHeight
        ) {
            return parent;
        }
        parent = parent.parentElement;
    }
    return null;
}

/**
 * Reload the form a save check held (riverflow.save.check.mixin) and scroll
 * the findings box into view.
 *
 * The held OK committed the findings on the server, but the form still shows
 * the record as it was before the click. Only the form of the held record
 * reloads: the dialog's form, not the form behind it.
 *
 * On tall transition wizards (e.g. Request by Email), the save check group
 * sits at the bottom of the sheet outside the visible area. Scrolling after
 * the reload renders ensures the user immediately sees why the dialog stayed
 * open, both on the first hold and on a repeated click.
 */
patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.riverflowScrollToSaveCheck = false;
        onPatched(() => this.riverflowScrollSaveCheckIntoView());
        useBus(this.env.bus, "RIVERFLOW:SAVE_CHECK_HOLD", async (ev) => {
            const { res_model, res_id } = ev.detail || {};
            const root = this.model.root;
            if (root && root.resModel === res_model && root.resId === res_id) {
                await root.load();
                if (status(this) === "mounted") {
                    this.riverflowScrollToSaveCheck = true;
                    // Render once more so onPatched also runs on a repeated
                    // hold whose findings did not change since the last click.
                    this.render();
                }
            }
        });
    },

    riverflowScrollSaveCheckIntoView() {
        if (!this.riverflowScrollToSaveCheck) {
            return;
        }
        this.riverflowScrollToSaveCheck = false;
        const rootEl = this.rootRef?.el;
        const findingsEl = rootEl?.querySelector(".o_riverflow_save_check");
        if (!findingsEl) {
            return;
        }
        const confirmedEl = rootEl.querySelector('[name="save_check_confirmed"]');
        const confirmRow = confirmedEl?.closest(".o_wrap_field_boolean") || confirmedEl;
        const bottomEl = confirmRow || findingsEl;
        const boxHeight =
            bottomEl.getBoundingClientRect().bottom - findingsEl.getBoundingClientRect().top;
        const container = findScrollContainer(findingsEl);
        const availableHeight = container ? container.clientHeight : window.innerHeight;
        if (availableHeight > 0 && boxHeight > availableHeight) {
            findingsEl.scrollIntoView({ behavior: "smooth", block: "start", inline: "nearest" });
        } else {
            bottomEl.scrollIntoView({ behavior: "smooth", block: "end", inline: "nearest" });
        }
    },
});
