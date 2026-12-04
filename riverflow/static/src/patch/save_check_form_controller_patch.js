import { onPatched, status, toRaw } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Record } from "@web/model/relational_model/record";
import { FormController } from "@web/views/form/form_controller";
import { useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

const CLIENT_INVALID_KIND = "_client_invalid_fields";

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
 * Extract field labels from a form view's arch fieldNodes so client-side
 * required-field errors use the exact label shown on the form (including
 * XML string="..." overrides) before falling back to the model field label.
 */
function extractFieldLabels(archInfo) {
    const labels = {};
    for (const node of Object.values(archInfo?.fieldNodes || {})) {
        if (node.name && node.string) {
            if (!labels[node.name] || (node.invisible !== "1" && node.invisible !== "True")) {
                labels[node.name] = node.string;
            }
        }
    }
    return labels;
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
        toRaw(this.model)._riverflowFieldLabels = extractFieldLabels(this.archInfo);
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
        useBus(this.env.bus, "RIVERFLOW:SAVE_CHECK_SCROLL", (ev) => {
            const { record } = ev.detail || {};
            if (record && toRaw(this.model.root) === toRaw(record) && status(this) === "mounted") {
                this.riverflowScrollToSaveCheck = true;
                this.render();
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

/**
 * Route client-side missing-required-field validation into the save check box
 * instead of Odoo's corner toast on any form that carries save_check_findings.
 *
 * Mutates only ``this.data`` (never ``this._changes``) so the client finding
 * never writes back to the server, while ``_setEvalContext()`` updates the
 * visibility of the findings box and the warning confirmation checkbox.
 */
patch(Record.prototype, {
    _riverflowHasSaveCheckBox() {
        return (
            "save_check_findings" in this.activeFields &&
            this.fields.save_check_findings?.type === "json"
        );
    },

    _riverflowHasClientInvalidFinding() {
        return (
            Array.isArray(this.data.save_check_findings) &&
            this.data.save_check_findings.some((f) => f.kind === CLIENT_INVALID_KIND)
        );
    },

    _riverflowFieldLabel(fieldName) {
        const labels = toRaw(this.model)._riverflowFieldLabels;
        return labels?.[fieldName] || this.fields[fieldName]?.string || fieldName;
    },

    _riverflowBuildInvalidFindings() {
        const missingLabels = [];
        const invalidLabels = [];
        for (const fieldName of this._invalidFields) {
            const label = this._riverflowFieldLabel(fieldName);
            if (this._unsetRequiredFields.has(fieldName)) {
                missingLabels.push(label);
            } else {
                invalidLabels.push(label);
            }
        }
        const findings = [];
        if (missingLabels.length === 1) {
            findings.push({
                level: "error",
                kind: CLIENT_INVALID_KIND,
                message: _t("Missing required field: %s.", missingLabels[0]),
            });
        } else if (missingLabels.length > 1) {
            findings.push({
                level: "error",
                kind: CLIENT_INVALID_KIND,
                message: _t("Missing required fields: %s.", missingLabels.join(", ")),
            });
        }
        if (invalidLabels.length === 1) {
            findings.push({
                level: "error",
                kind: CLIENT_INVALID_KIND,
                message: _t("Invalid field: %s.", invalidLabels[0]),
            });
        } else if (invalidLabels.length > 1) {
            findings.push({
                level: "error",
                kind: CLIENT_INVALID_KIND,
                message: _t("Invalid fields: %s.", invalidLabels.join(", ")),
            });
        }
        if (!findings.length) {
            findings.push({
                level: "error",
                kind: CLIENT_INVALID_KIND,
                message: _t("Missing required fields."),
            });
        }
        return findings;
    },

    _riverflowServerSaveCheckFindings() {
        const current = this.data.save_check_findings;
        return Array.isArray(current)
            ? current.filter((f) => f.kind !== CLIENT_INVALID_KIND)
            : [];
    },

    _riverflowApplySaveCheckFindings(findings) {
        this.data.save_check_findings = findings.length ? findings : false;
        if ("save_check_state" in this.activeFields) {
            if (!findings.length) {
                this.data.save_check_state = false;
            } else if (findings.some((f) => f.level === "error")) {
                this.data.save_check_state = "error";
            } else {
                this.data.save_check_state = "warning";
            }
        }
        this._setEvalContext();
    },

    _riverflowSyncInvalidFieldsFinding({ scroll = false } = {}) {
        const serverFindings = this._riverflowServerSaveCheckFindings();
        const clientFindings = this._invalidFields.size
            ? this._riverflowBuildInvalidFindings()
            : [];
        this._riverflowApplySaveCheckFindings([...clientFindings, ...serverFindings]);
        if (scroll && clientFindings.length) {
            this.model.env.bus.trigger("RIVERFLOW:SAVE_CHECK_SCROLL", { record: this });
        }
    },

    _displayInvalidFieldNotification() {
        if (!this._riverflowHasSaveCheckBox()) {
            return super._displayInvalidFieldNotification(...arguments);
        }
        this._riverflowSyncInvalidFieldsFinding({ scroll: true });
        return () => this._riverflowApplySaveCheckFindings(this._riverflowServerSaveCheckFindings());
    },

    _checkValidity(params = {}) {
        const isValid = super._checkValidity(...arguments);
        if (
            params.removeInvalidOnly &&
            this._riverflowHasSaveCheckBox() &&
            this._riverflowHasClientInvalidFinding()
        ) {
            this._riverflowSyncInvalidFieldsFinding({ scroll: false });
        }
        return isValid;
    },

    _resetFieldValidity() {
        super._resetFieldValidity(...arguments);
        if (this._riverflowHasSaveCheckBox() && this._riverflowHasClientInvalidFinding()) {
            this._riverflowSyncInvalidFieldsFinding({ scroll: false });
        }
    },
});
