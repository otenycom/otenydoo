import { describe, expect, test } from "@odoo/hoot";
import { click, edit } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { defineModels, fields, models, mountView } from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";

describe.current.tags("desktop");
defineMailModels();

class DemoTag extends models.Model {
    name = fields.Char({ string: "Name" });
    _records = [{ id: 1, name: "Urgent" }];
}

class RequiredFieldDemo extends models.Model {
    name = fields.Char({ string: "Name" });
    note = fields.Char({ string: "Note" });
    body = fields.Html({ string: "Body" });
    tag_ids = fields.Many2many({ string: "Tags", relation: "demo.tag" });
    count = fields.Integer({ string: "Count" });
    due_date = fields.Date({ string: "Due Date" });
    readonly_req = fields.Char({ string: "Readonly Required" });

    _records = [
        {
            id: 1,
            name: false,
            note: false,
            body: "<p><br></p>",
            tag_ids: [],
            count: 0,
            due_date: false,
            readonly_req: false,
        },
        {
            id: 2,
            name: "Filled",
            note: "Populated",
            body: "<p>Hello</p>",
            tag_ids: [1],
            count: 0,
            due_date: "2026-12-11",
            readonly_req: false,
        },
    ];
}

defineModels([DemoTag, RequiredFieldDemo]);

test("o_editable_empty and o_required_empty mark only blank editable fields", async () => {
    await mountView({
        type: "form",
        resModel: "required.field.demo",
        arch: `
            <form>
                <sheet>
                    <group>
                        <field name="name" required="1"/>
                        <field name="note"/>
                        <field name="body"/>
                        <field name="tag_ids" widget="many2many_tags"/>
                        <field name="count" required="1"/>
                        <field name="due_date" required="1"/>
                        <field name="readonly_req" required="1" readonly="1"/>
                    </group>
                </sheet>
            </form>
        `,
    });

    // Blank required editable fields carry both classes.
    expect('.o_field_widget[name="name"]').toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="name"]').toHaveClass("o_required_empty");
    expect('.o_field_widget[name="due_date"]').toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="due_date"]').toHaveClass("o_required_empty");

    // Blank optional fields (including html and many2many_tags) carry only o_editable_empty.
    expect('.o_field_widget[name="note"]').toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="note"]').not.toHaveClass("o_required_empty");
    expect('.o_field_widget[name="body"]').toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="tag_ids"]').toHaveClass("o_editable_empty");

    // Populated integer 0 and readonly required field carry neither.
    expect('.o_field_widget[name="count"]').not.toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="count"]').not.toHaveClass("o_required_empty");
    expect('.o_field_widget[name="readonly_req"]').not.toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="readonly_req"]').not.toHaveClass("o_required_empty");

    // Filling a blank required field clears both; clearing restores both.
    await click('.o_field_widget[name="name"] input');
    await edit("Alvin", { confirm: "blur" });
    await animationFrame();
    expect('.o_field_widget[name="name"]').not.toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="name"]').not.toHaveClass("o_required_empty");

    await click('.o_field_widget[name="name"] input');
    await edit("", { confirm: "blur" });
    await animationFrame();
    expect('.o_field_widget[name="name"]').toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="name"]').toHaveClass("o_required_empty");

    // Filling a blank optional field clears o_editable_empty.
    await click('.o_field_widget[name="note"] input');
    await edit("Some note", { confirm: "blur" });
    await animationFrame();
    expect('.o_field_widget[name="note"]').not.toHaveClass("o_editable_empty");
});

test("populated html and many2many_tags do not get o_editable_empty", async () => {
    await mountView({
        type: "form",
        resModel: "required.field.demo",
        resId: 2,
        arch: `
            <form>
                <sheet>
                    <group>
                        <field name="name" required="1"/>
                        <field name="body"/>
                        <field name="tag_ids" widget="many2many_tags"/>
                    </group>
                </sheet>
            </form>
        `,
    });

    expect('.o_field_widget[name="name"]').not.toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="body"]').not.toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="tag_ids"]').not.toHaveClass("o_editable_empty");
});

test("o_editable_empty and o_required_empty yield to o_field_invalid on existing invalid records", async () => {
    await mountView({
        type: "form",
        resModel: "required.field.demo",
        resId: 1,
        arch: `
            <form>
                <sheet>
                    <group>
                        <field name="name" required="1"/>
                        <field name="body"/>
                        <field name="tag_ids" widget="many2many_tags"/>
                    </group>
                </sheet>
            </form>
        `,
    });

    expect('.o_field_widget[name="name"]').toHaveClass("o_field_invalid");
    expect('.o_field_widget[name="name"]').not.toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="name"]').not.toHaveClass("o_required_empty");
    expect('.o_field_widget[name="body"]').toHaveClass("o_editable_empty");
    expect('.o_field_widget[name="tag_ids"]').toHaveClass("o_editable_empty");
});
