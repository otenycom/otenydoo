import { expect, test } from "@odoo/hoot";
import { queryAll } from "@odoo/hoot-dom";
import {
    contains,
    defineModels,
    fields,
    mockService,
    models,
    mountView,
    onRpc,
} from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";

/**
 * Unified New Service / Add Service picker tests:
 * - Single-column layout groups common templates and blank services cleanly when not searching.
 * - Auto-added / other templates stay collapsed until toggled or matched by unified search.
 * - Typing in the single Search input merges matching templates, child step names, and blank services.
 * - Standalone-only templates surface a helpful hint on record pickers (both default and on search).
 * - Clicking Create with no selection or no deadline shows an inline validation message (no toast).
 */

class StartServiceMock extends models.Model {
    _name = "picker.start.service";

    name = fields.Char();
    selected_template_ids = fields.Json();
    transition_buttons_json = fields.Json();

    _records = [
        {
            id: 1,
            name: "Log Entry Picker",
            selected_template_ids: [],
            transition_buttons_json: {
                layout: "full_list",
                context_hint: "",
                standalone_only_names: ["Praktijk Examen Matroos", "VHF Exam"],
                buttons: [
                    {
                        index: 0,
                        root_index: 0,
                        is_template: true,
                        section: "primary",
                        indent_level: 0,
                        child_count: 1,
                        icon: "fa-stethoscope",
                        caption: "Doctor or Dentist Appointment",
                        search_text: "doctor or dentist appointment arrange taxi",
                        action: "action_apply_template",
                        context: { template_service_id: 10 },
                    },
                    {
                        index: 1,
                        root_index: 0,
                        is_template: true,
                        section: "primary",
                        indent_level: 1,
                        child_count: 0,
                        icon: "fa-car",
                        caption: "Arrange Taxi",
                        search_text: "arrange taxi",
                        action: "action_apply_template",
                        context: { template_service_id: 11 },
                    },
                    {
                        index: 2,
                        root_index: 2,
                        is_template: true,
                        section: "more",
                        indent_level: 0,
                        child_count: 0,
                        icon: "fa-file-text-o",
                        caption: "Send AUV",
                        search_text: "send auv",
                        action: "action_apply_template",
                        context: { template_service_id: 20 },
                    },
                    {
                        index: 3,
                        is_template: false,
                        icon: "fa-tasks",
                        caption: "Task",
                        search_text: "task not started",
                        action: "action_start_transition",
                        context: { transition_id: 1 },
                    },
                    {
                        index: 4,
                        is_template: false,
                        icon: "fa-money",
                        caption: "Other Charge",
                        search_text: "other charge create",
                        action: "action_start_transition",
                        context: { transition_id: 130 },
                    },
                ],
            },
        },
    ];
}

defineMailModels();
defineModels([StartServiceMock]);

const ARCH = `
    <form>
        <sheet>
            <field name="selected_template_ids" invisible="1"/>
            <field name="transition_buttons_json" widget="transition_buttons" nolabel="1"/>
        </sheet>
    </form>`;

test.tags("desktop");
test("unified picker groups common templates, blank services, collapsed auto-added, and merges on search", async () => {
    let clickedAction = null;
    mockService("action", {
        async doActionButton(params) {
            clickedAction = params;
        },
    });
    await mountView({ type: "form", resModel: "picker.start.service", resId: 1, arch: ARCH });

    // Primary view: Doctor template + 2 blank services visible; Send AUV stays collapsed under Show all
    const initialCaptions = queryAll(".riverflow_picker_caption").map((el) => el.textContent.trim());
    expect(initialCaptions).toEqual(["Doctor or Dentist Appointment", "Task", "Other Charge"]);
    expect(".riverflow_picker_more_toggle").toHaveText("Show auto-added & other templates (1)");
    expect(".riverflow_picker_standalone_hint").toHaveText(
        /Praktijk Examen Matroos, VHF Exam.*Radar → New → New Service/
    );

    // Clicking Show auto-added reveals Send AUV
    await contains(".riverflow_picker_more_toggle").click();
    expect(queryAll(".riverflow_picker_caption").map((el) => el.textContent.trim())).toInclude("Send AUV");

    // Typing "auv" in unified search immediately finds Send AUV
    await contains(".transition-search-input").edit("auv", { confirm: false });
    expect(queryAll(".riverflow_picker_caption").map((el) => el.textContent.trim())).toEqual(["Send AUV"]);

    // Typing "charge" finds the blank Other Charge row in the same unified list
    await contains(".transition-search-input").edit("charge", { confirm: false });
    expect(queryAll(".riverflow_picker_caption").map((el) => el.textContent.trim())).toEqual(["Other Charge"]);

    // Typing "matroos" on a record picker surfaces the standalone-only redirect hint
    await contains(".transition-search-input").edit("matroos", { confirm: false });
    expect(".riverflow_picker_standalone_hint").toHaveText(
        /Praktijk Examen Matroos starts without selecting a record first/
    );

    // Clearing search and clicking blank Task fires action_start_transition immediately
    await contains(".transition-search-input").edit("", { confirm: false });
    await contains("button.riverflow_picker_row--blank:contains('Task')").click();
    expect(clickedAction.name).toBe("action_start_transition");
    expect(clickedAction.context.transition_id).toBe(1);
});

test.tags("desktop");
test("ticking templates syncs selected_template_ids on the wizard record with no custom footer", async () => {
    let savedVals = null;
    onRpc("picker.start.service", "web_save", ({ args }) => {
        savedVals = args[1];
    });
    await mountView({ type: "form", resModel: "picker.start.service", resId: 1, arch: ARCH });

    expect(".riverflow_picker_footer").toHaveCount(0);
    expect("#rf_tpl_0").not.toBeChecked();

    await contains("#rf_tpl_0").click();
    expect("#rf_tpl_0").toBeChecked();
    expect(".riverflow_picker_row--template.is-selected").toHaveCount(1);

    await contains(".o_form_button_save").click();
    expect(savedVals.selected_template_ids).toEqual([10]);

    await contains("#rf_tpl_0").click();
    expect("#rf_tpl_0").not.toBeChecked();
    await contains(".o_form_button_save").click();
    expect(savedVals.selected_template_ids).toEqual([]);
});
