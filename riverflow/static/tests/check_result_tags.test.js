import { describe, expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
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

describe.current.tags("desktop");

class RiverflowCheckResult extends models.Model {
    _name = "riverflow.check.result";

    name = fields.Char({ string: "Name" });
    color = fields.Integer({ string: "Color" });
    severity = fields.Selection({
        selection: [
            ["info", "Info"],
            ["warning", "Warning"],
            ["error", "Error"],
        ],
    });
    detail_html = fields.Html({ string: "Details" });
    action_label = fields.Char({ string: "Action" });

    _records = [
        {
            id: 1,
            name: "Operator is a sub-contact",
            color: 3,
            severity: "warning",
            detail_html:
                '<p>Operator <a href="/odoo/m-res.partner/42">Zantvoord Shipping B.V.</a> sits under parent company.</p>',
            action_label: "Fix Ship Operator",
        },
        {
            id: 2,
            name: "Plain warning",
            color: 3,
            severity: "warning",
            detail_html: false,
            action_label: false,
        },
    ];
}

class CheckSubject extends models.Model {
    _name = "check.subject";

    name = fields.Char({ string: "Name" });
    check_result_ids = fields.Many2many({
        string: "Issues",
        relation: "riverflow.check.result",
    });

    _records = [
        {
            id: 10,
            name: "Sita",
            check_result_ids: [1, 2],
        },
    ];

    _views = {
        form: `
            <form>
                <sheet>
                    <group>
                        <field name="name"/>
                        <field name="check_result_ids" widget="riverflow_check_result_tags"
                            options="{'color_field': 'color'}" readonly="1"/>
                    </group>
                </sheet>
            </form>
        `,
        list: `
            <list>
                <field name="name"/>
                <field name="check_result_ids" widget="riverflow_check_result_tags"
                    options="{'color_field': 'color'}" readonly="1"/>
            </list>
        `,
    };
}

defineMailModels();
defineModels([RiverflowCheckResult, CheckSubject]);

test("clicking an issue pill opens popover and SPA link navigates to target form", async () => {
    const actions = [];
    mockService("action", {
        async doAction(action) {
            actions.push(action);
        },
    });

    await mountView({
        type: "form",
        resModel: "check.subject",
        resId: 10,
    });

    await contains(".o_tag", { text: "Operator is a sub-contact" }).click();
    await animationFrame();

    expect(".o_riverflow_check_result_popover").toHaveCount(1);
    expect(".o_riverflow_check_result_popover_body a").toHaveText("Zantvoord Shipping B.V.");
    expect(".o_riverflow_check_result_resolve_btn").toHaveText("Fix Ship Operator");

    await contains(".o_riverflow_check_result_popover_body a").click();
    await animationFrame();

    expect(".o_riverflow_check_result_popover").toHaveCount(0);
    expect(actions).toEqual([
        {
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: 42,
            views: [[false, "form"]],
            target: "current",
        },
    ]);
});

test("clicking an issue pill inside a list view opens popover without opening the row", async () => {
    let rowOpened = false;
    mockService("action", {
        async switchView() {
            rowOpened = true;
        },
        async doAction() {
            rowOpened = true;
        },
    });

    await mountView({
        type: "list",
        resModel: "check.subject",
    });

    await contains(".o_data_row .o_tag", { text: "Operator is a sub-contact" }).click();
    await animationFrame();

    expect(".o_riverflow_check_result_popover").toHaveCount(1);
    expect(rowOpened).toBe(false);
});

test("clicking action button calls action_resolve and reloads root unless noReload is set", async () => {
    const resolveCalls = [];
    let readCount = 0;
    let closeInfos = undefined;

    onRpc("riverflow.check.result", "action_resolve", ({ args }) => {
        resolveCalls.push(args);
        return {
            type: "ir.actions.act_window",
            res_model: "res.partner",
            target: "new",
        };
    });
    onRpc("check.subject", "web_read", () => {
        readCount += 1;
    });

    mockService("action", {
        async doAction(_action, options) {
            if (options?.onClose) {
                await options.onClose(closeInfos);
            }
        },
    });

    await mountView({
        type: "form",
        resModel: "check.subject",
        resId: 10,
    });
    const initialReads = readCount;

    // Close without noReload -> reloads root record.
    closeInfos = {};
    await contains(".o_tag", { text: "Operator is a sub-contact" }).click();
    await animationFrame();
    await contains(".o_riverflow_check_result_resolve_btn").click();
    await animationFrame();

    expect(resolveCalls).toEqual([[[1]]]);
    expect(readCount).toBe(initialReads + 1);

    // Close with noReload: true -> skips reload.
    closeInfos = { noReload: true };
    await contains(".o_tag", { text: "Operator is a sub-contact" }).click();
    await animationFrame();
    await contains(".o_riverflow_check_result_resolve_btn").click();
    await animationFrame();

    expect(resolveCalls).toEqual([[[1]], [[1]]]);
    expect(readCount).toBe(initialReads + 1);
});

test("empty list view with sample=1 renders sample rows without crashing", async () => {
    CheckSubject._records = [];

    await mountView({
        type: "list",
        resModel: "check.subject",
        arch: `
            <list sample="1">
                <field name="name"/>
                <field name="check_result_ids" widget="riverflow_check_result_tags"
                    options="{'color_field': 'color'}" readonly="1"/>
            </list>
        `,
    });

    expect(".o_list_view").toHaveCount(1);
    expect(".o_view_sample_data").toHaveCount(1);
    expect(".o_data_row").toHaveCount(10);
});

test("check result with unset severity parses without crashing", async () => {
    RiverflowCheckResult._records.push({
        id: 3,
        name: "Unset severity warning",
        color: 0,
        severity: false,
        detail_html: false,
        action_label: false,
    });
    CheckSubject._records = [
        {
            id: 11,
            name: "No Severity",
            check_result_ids: [3],
        },
    ];

    await mountView({
        type: "list",
        resModel: "check.subject",
    });

    expect(".o_data_row .o_tag").toHaveText("Unset severity warning");
});
