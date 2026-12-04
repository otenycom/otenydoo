import { expect, test } from "@odoo/hoot";
import { click } from "@odoo/hoot-dom";
import { animationFrame, runAllTimers } from "@odoo/hoot-mock";
import {
    clickSave,
    contains,
    defineModels,
    fields,
    models,
    mountView,
    onRpc,
} from "@web/../tests/web_test_helpers";

import {
    getFontAwesomeIcons,
    resolveShortcutIcon,
} from "@oteny_shortcut/fields/fa_icon/fa_icons";

// The icon chooser (fields/fa_icon): a Char field that holds a Material Symbols
// icon name gets a searchable grid of Odoo 20's Material Symbols icons, while
// legacy Font Awesome values stored in existing ir.filters records map cleanly
// to their Material Symbols equivalents.

class Filter extends models.Model {
    _name = "filter";
    icon = fields.Char();
    _records = [
        { id: 1, icon: "schedule" },
        // A typo or unknown class saved before the chooser existed stays
        // visible and clearable.
        { id: 2, icon: "fa-typed-wrong" },
        // A legacy Font Awesome value stored in an existing ir.filters record.
        { id: 3, icon: "fa fa-clock-o" },
    ];
}

defineModels([Filter]);

const FORM = `<form><field name="icon" widget="fa_icon"/></form>`;

test("the icon list exposes Material Symbols icons and maps legacy FA values", async () => {
    const icons = getFontAwesomeIcons();
    expect(icons.some((icon) => icon.value === "schedule")).toBe(true);
    expect(icons.some((icon) => icon.value === "check")).toBe(true);
    // Searching by legacy FA alias finds the Material Symbols icon.
    const schedule = icons.find((icon) => icon.value === "schedule");
    expect(schedule.label).toInclude("clock");

    expect(resolveShortcutIcon("schedule")).toBe("schedule");
    expect(resolveShortcutIcon("fa-check")).toBe("check");
    expect(resolveShortcutIcon("fa fa-clock-o")).toBe("schedule");
    expect(resolveShortcutIcon("fa-typed-wrong")).toBe("fa-typed-wrong");
    expect(resolveShortcutIcon(false)).toBe("");
});

test("the chooser shows the icon of the record, searches, and writes the icon picked", async () => {
    onRpc("filter", "web_save", ({ args }) => expect.step(args[1].icon));

    await mountView({ type: "form", resModel: "filter", resId: 1, arch: FORM });
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler").toHaveText("schedule");
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler i.oi[data-icon='schedule']").toHaveCount(1);

    await click(".o_select_menu_toggler");
    await animationFrame();
    // Searching by a legacy FA alias ("gears") matches "settings_applications".
    await contains(".o_fa_icon_field_menu .o_select_menu_input").edit("gears", {
        confirm: false,
    });
    await runAllTimers();
    await animationFrame();
    expect(".o_fa_icon_field_menu i.oi[data-icon='settings_applications']").toHaveCount(1);

    await click(".o_fa_icon_field_menu i.oi[data-icon='settings_applications']");
    await animationFrame();
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler").toHaveText("settings_applications");

    await clickSave();
    expect.verifySteps(["settings_applications"]);
});

test("a legacy Font Awesome value renders as its Material Symbols icon", async () => {
    await mountView({ type: "form", resModel: "filter", resId: 3, arch: FORM });
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler").toHaveText("schedule");
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler i.oi[data-icon='schedule']").toHaveCount(1);
});

test("a readonly field shows the icon and its name, and no chooser", async () => {
    await mountView({
        type: "form",
        resModel: "filter",
        resId: 1,
        arch: `<form><field name="icon" widget="fa_icon" readonly="1"/></form>`,
    });
    expect(".o_field_widget[name='icon'] i.oi[data-icon='schedule']").toHaveCount(1);
    expect(".o_field_widget[name='icon']").toHaveText("schedule");
    expect(".o_select_menu").toHaveCount(0);
});

test("an unknown icon stays visible and can be cleared", async () => {
    onRpc("filter", "web_save", ({ args }) => expect.step(args[1].icon));

    await mountView({ type: "form", resModel: "filter", resId: 2, arch: FORM });
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler").toHaveText("fa-typed-wrong");
    expect(".o_field_widget[name='icon'] .o_fa_icon_field i.oi").toHaveCount(0);

    await click(".o_select_menu_toggler");
    await animationFrame();
    expect(".o_fa_icon_field_menu .o_select_menu_item:contains('fa-typed-wrong')").toHaveCount(1);

    await click(".o_select_menu_toggler_clear");
    await animationFrame();
    expect(".o_field_widget[name='icon'] .o_select_menu_toggler").toHaveText("Choose an icon");

    await clickSave();
    expect.verifySteps([false]);
});
