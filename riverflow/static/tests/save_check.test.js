import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import {
    contains,
    defineModels,
    fields,
    models,
    MockServer,
    mountView,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";

/**
 * The save check (riverflow.save.check.mixin), the one browser test.
 *
 * The Python tests prove the server: the gate, the findings, the
 * confirmation and the bot path. What a server test cannot see is the
 * browser's half: a held OK answers the client action
 * riverflow_save_check_hold; the dialog must stay open, the form must reload
 * the record, and the findings box and the confirmation must show.
 */

class TransitionWizard extends models.Model {
    _name = "transition.wizard";

    name = fields.Char({ string: "Name" });
    appointment_date = fields.Char({ string: "Date" });
    save_check_state = fields.Selection({
        selection: [
            ["warning", "Warnings"],
            ["error", "Errors"],
        ],
    });
    save_check_findings = fields.Json();
    save_check_confirmed = fields.Boolean({ string: "I confirm — save with these warnings" });

    _records = [
        { id: 1, name: "Mark done" },
        { id: 2, name: "", appointment_date: "" },
        {
            id: 3,
            name: "Request",
            appointment_date: "",
            save_check_state: "warning",
            save_check_findings: [
                { level: "warning", message: "The dates differ from the application." },
            ],
        },
    ];

    _views = {
        form: `
            <form>
                <header>
                    <!-- The OK button. A form outside a dialog does not render a footer. -->
                    <button string="OK" type="object" name="action_save" class="btn-primary"/>
                </header>
                <sheet>
                    <group>
                        <field name="save_check_state" invisible="1"/>
                        <field name="save_check_findings" widget="save_check" nolabel="1" colspan="2"
                               invisible="not save_check_findings"/>
                        <field name="save_check_confirmed" invisible="save_check_state != 'warning'"/>
                        <field name="name"/>
                    </group>
                </sheet>
            </form>
        `,
        "form,required": `
            <form>
                <header>
                    <button string="OK" type="object" name="action_save" class="btn-primary"/>
                </header>
                <sheet>
                    <group>
                        <field name="name" required="1"/>
                        <field name="appointment_date" string="Appointment Date" required="1"/>
                        <field name="save_check_state" invisible="1"/>
                        <field name="save_check_findings" widget="save_check" nolabel="1" colspan="2"
                               invisible="not save_check_findings"/>
                        <field name="save_check_confirmed" invisible="save_check_state != 'warning'"/>
                    </group>
                </sheet>
            </form>
        `,
    };
}

class PlainForm extends models.Model {
    _name = "plain.form";

    name = fields.Char({ string: "Name" });

    _records = [{ id: 1, name: "" }];

    _views = {
        form: `
            <form>
                <header>
                    <button string="Save" type="object" name="action_save" class="btn-primary"/>
                </header>
                <sheet>
                    <group>
                        <field name="name" required="1"/>
                    </group>
                </sheet>
            </form>
        `,
    };
}

// The test bundle carries mail's patches of the form view, which read the
// mail models (res.users, res.partner, ...).
defineMailModels();
defineModels([TransitionWizard, PlainForm]);

test("a held OK keeps the form open and shows the warnings with the confirmation", async () => {
    const findings = [
        {
            level: "warning",
            message: "The dates differ from the application.",
            subject: "A1 261009.pdf",
        },
    ];
    onRpc("action_save", () => {
        // The server stores the findings and answers the hold.
        MockServer.env["transition.wizard"].write([1], {
            save_check_state: "warning",
            save_check_findings: findings,
            save_check_confirmed: false,
        });
        return {
            type: "ir.actions.client",
            tag: "riverflow_save_check_hold",
            params: {
                res_model: "transition.wizard",
                res_id: 1,
                state: "warning",
                findings,
            },
        };
    });

    onRpc("transition.wizard", "web_read", () => {
        expect.step("web_read");
    });
    await mountView({ type: "form", resModel: "transition.wizard", resId: 1 });
    expect.verifySteps(["web_read"]);
    expect(".o_form_view").toHaveCount(1);
    expect(".o_riverflow_save_check").toHaveCount(0);
    expect(".o_field_widget[name=save_check_confirmed]").toHaveCount(0);

    await contains("button[name=action_save]").click();
    await animationFrame();

    // The hold reloaded the record, and the form is still there: nothing
    // closed it and nothing replaced it.
    expect.verifySteps(["web_read"]);
    expect(".o_form_view").toHaveCount(1);
    expect(".alert-warning .o_riverflow_save_check_warning").toHaveText(
        "A1 261009.pdf: The dates differ from the application."
    );
    expect(".alert-danger").toHaveCount(0);
    expect(".o_field_widget[name=save_check_confirmed] input").toHaveCount(1);
});

test("two or more findings of one level show as a numbered list", async () => {
    const findings = [
        { level: "warning", message: "Abao still has 18.0 vacation hours on 09-Oct-26." },
        { level: "warning", message: "Abao: Waits for the final reconciliation salary of November 2026." },
        { level: "error", message: "The contract end date is missing." },
    ];
    onRpc("action_save", () => {
        MockServer.env["transition.wizard"].write([1], {
            save_check_state: "error",
            save_check_findings: findings,
            save_check_confirmed: false,
        });
        return {
            type: "ir.actions.client",
            tag: "riverflow_save_check_hold",
            params: { res_model: "transition.wizard", res_id: 1, state: "error", findings },
        };
    });
    await mountView({ type: "form", resModel: "transition.wizard", resId: 1 });
    await contains("button[name=action_save]").click();
    await animationFrame();
    // Two warnings: a numbered list. One error: a plain line, no list.
    expect(".alert-warning ol li.o_riverflow_save_check_warning").toHaveCount(2);
    expect(".alert-warning ol li:nth-child(2)").toHaveText(
        "Abao: Waits for the final reconciliation salary of November 2026."
    );
    expect(".alert-danger ol").toHaveCount(0);
    expect(".alert-danger div.o_riverflow_save_check_error").toHaveText("The contract end date is missing.");
});

test("a held OK scrolls the save check box into view, also on repeated holds", async () => {
    const findings = [
        {
            level: "warning",
            message: "Employee has no BSN.",
            subject: "SVB Authorisation (PoA)",
        },
    ];
    onRpc("action_save", () => {
        MockServer.env["transition.wizard"].write([1], {
            save_check_state: "warning",
            save_check_findings: findings,
            save_check_confirmed: false,
        });
        return {
            type: "ir.actions.client",
            tag: "riverflow_save_check_hold",
            params: { res_model: "transition.wizard", res_id: 1, state: "warning", findings },
        };
    });

    const scrollCalls = [];
    patchWithCleanup(Element.prototype, {
        scrollIntoView(options) {
            scrollCalls.push({
                hasConfirm: Boolean(this.querySelector('[name="save_check_confirmed"]')),
                isFindings: this.classList.contains("o_riverflow_save_check"),
                block: options?.block,
            });
        },
    });

    await mountView({ type: "form", resModel: "transition.wizard", resId: 1 });
    expect(scrollCalls).toHaveLength(0);

    // First hold: scrolls to the confirmation row at the bottom of the box so
    // both the warning and the checkbox sit above the footer buttons.
    await contains("button[name=action_save]").click();
    await animationFrame();
    expect(scrollCalls).toEqual([{ hasConfirm: true, isFindings: false, block: "end" }]);

    // Second hold with identical findings (user scrolled up and clicked again):
    // must still scroll back to the save check box.
    await contains("button[name=action_save]").click();
    await animationFrame();
    expect(scrollCalls).toEqual([
        { hasConfirm: true, isFindings: false, block: "end" },
        { hasConfirm: true, isFindings: false, block: "end" },
    ]);
});

test("a tall findings list scrolls to the top of the findings instead of past finding 1", async () => {
    const findings = Array.from({ length: 12 }, (_, i) => ({
        level: "warning",
        message: `Warning line ${i + 1} with enough detail to wrap in a narrow dialog.`,
        subject: `Document ${i + 1}`,
    }));
    onRpc("action_save", () => {
        MockServer.env["transition.wizard"].write([1], {
            save_check_state: "warning",
            save_check_findings: findings,
            save_check_confirmed: false,
        });
        return {
            type: "ir.actions.client",
            tag: "riverflow_save_check_hold",
            params: { res_model: "transition.wizard", res_id: 1, state: "warning", findings },
        };
    });

    const scrollCalls = [];
    patchWithCleanup(Element.prototype, {
        scrollIntoView(options) {
            scrollCalls.push({
                isFindings: this.classList.contains("o_riverflow_save_check"),
                block: options?.block,
            });
        },
    });

    await mountView({ type: "form", resModel: "transition.wizard", resId: 1 });
    // Constrain the form container height so the 12 findings overflow it.
    const content = document.querySelector(".o_content");
    content.style.maxHeight = "120px";
    content.style.height = "120px";
    content.style.flex = "none";
    content.style.overflowY = "auto";

    await contains("button[name=action_save]").click();
    await animationFrame();

    expect(content.clientHeight).toBeLessThan(125);
    expect(content.scrollHeight).toBeGreaterThan(content.clientHeight);
    expect(scrollCalls).toEqual([{ isFindings: true, block: "start" }]);
});

test("missing required fields show in the save check box instead of a toast and clear on fill", async () => {
    const savedPayloads = [];
    onRpc("transition.wizard", "web_save", ({ args }) => {
        savedPayloads.push(args[1]);
    });
    onRpc("transition.wizard", "action_save", () => {
        expect.step("action_save");
        return false;
    });

    const scrollCalls = [];
    patchWithCleanup(Element.prototype, {
        scrollIntoView(options) {
            scrollCalls.push({
                isFindings: this.classList.contains("o_riverflow_save_check"),
                block: options?.block,
            });
        },
    });

    await mountView({
        type: "form",
        resModel: "transition.wizard",
        resId: 2,
        viewId: "required",
    });

    // Click OK with both required fields empty -> red save check error using XML label, no toast.
    await contains("button[name=action_save]").click();
    await animationFrame();

    expect(".o_notification").toHaveCount(0);
    expect(".alert-danger .o_riverflow_save_check_error").toHaveText(
        "Missing required fields: Name, Appointment Date."
    );
    expect(scrollCalls).toEqual([{ isFindings: true, block: "end" }]);
    expect.verifySteps([]);

    // Fill the first field -> box updates to name only the remaining field.
    await contains('.o_field_widget[name="name"] input').edit("Request");
    await animationFrame();
    expect(".alert-danger .o_riverflow_save_check_error").toHaveText(
        "Missing required field: Appointment Date."
    );

    // Fill the second field -> client error disappears and OK saves without sending save_check_findings.
    await contains('.o_field_widget[name="appointment_date"] input').edit("2026-12-10");
    await animationFrame();
    expect(".o_riverflow_save_check").toHaveCount(0);

    await contains("button[name=action_save]").click();
    await animationFrame();
    expect.verifySteps(["action_save"]);
    expect(savedPayloads).toHaveLength(1);
    expect("save_check_findings" in savedPayloads[0]).toBe(false);
    expect("save_check_state" in savedPayloads[0]).toBe(false);
});

test("missing required field preserves existing server warnings and hides confirmation until filled", async () => {
    await mountView({
        type: "form",
        resModel: "transition.wizard",
        resId: 3,
        viewId: "required",
    });

    expect(".alert-warning .o_riverflow_save_check_warning").toHaveText(
        "The dates differ from the application."
    );
    expect(".o_field_widget[name=save_check_confirmed] input").toHaveCount(1);

    // Click OK with Appointment Date empty -> error shows above warning, confirmation hides, no toast.
    await contains("button[name=action_save]").click();
    await animationFrame();

    expect(".o_notification").toHaveCount(0);
    expect(".alert-danger .o_riverflow_save_check_error").toHaveText(
        "Missing required field: Appointment Date."
    );
    expect(".alert-warning .o_riverflow_save_check_warning").toHaveText(
        "The dates differ from the application."
    );
    expect(".o_field_widget[name=save_check_confirmed]").toHaveCount(0);

    // Fill Appointment Date -> red error clears, server warning and confirmation return.
    await contains('.o_field_widget[name="appointment_date"] input').edit("2026-12-10");
    await animationFrame();

    expect(".alert-danger").toHaveCount(0);
    expect(".alert-warning .o_riverflow_save_check_warning").toHaveText(
        "The dates differ from the application."
    );
    expect(".o_field_widget[name=save_check_confirmed] input").toHaveCount(1);
});

test("forms without a save check box keep Odoo's standard missing required fields toast", async () => {
    await mountView({ type: "form", resModel: "plain.form", resId: 1 });

    await contains("button[name=action_save]").click();
    await animationFrame();

    expect(".o_notification").toHaveCount(1);
    expect(".o_notification").toHaveText(/Missing required fields/);
});
