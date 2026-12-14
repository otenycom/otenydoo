import { describe, expect, test } from "@odoo/hoot";
import { animationFrame, mockDate } from "@odoo/hoot-mock";
import {
    contains,
    defineActions,
    defineMenus,
    defineModels,
    fields,
    models,
    mountWebClient,
    onRpc,
    patchWithCleanup,
    webModels,
} from "@web/../tests/web_test_helpers";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { christmasSeason, firstSundayOfAdvent } from "@oteny_home/christmas/christmas_season";

// The Christmas scene of the home screen (oteny_home): it follows the Advent
// calendar from the first Sunday of Advent to Epiphany, it shows only when the
// system parameter oteny_home.christmas_scene is on, and each user can turn it
// off for their own account with its switch (res.users.settings).

describe.current.tags("desktop");

class Partner extends models.Model {
    _name = "partner";
    name = fields.Char();
    _records = [{ id: 1, name: "First record" }];
    _views = { list: `<list><field name="name"/></list>` };
}

const { ResCompany, ResPartner, ResUsers } = webModels;

defineModels([Partner, ResCompany, ResPartner, ResUsers]);
defineActions([{ id: 1, name: "Partners", res_model: "partner", views: [[false, "list"]] }]);
defineMenus([{ id: 1, name: "Partners", actionID: 1, xmlid: "test.partners" }]);

function turnOnTheScene(on = true) {
    patchWithCleanup(session, { oteny_home: { first_apps: [], hidden_apps: [], christmas_scene: on } });
}

function setUserSetting(show) {
    // Only the settings of the test user change; the rest comes from the mocked session.
    patchWithCleanup(user, {
        get settings() {
            return { id: 1, show_christmas_scene: show };
        },
    });
}

// From all seven parts: the mocked Date of the tests adds the time of its clock
// to a date built from fewer parts.
const day = (year, month, date) => christmasSeason(new Date(year, month - 1, date, 12, 0, 0, 0));

test("the season runs from the first Sunday of Advent to Epiphany", () => {
    expect(firstSundayOfAdvent(2026).toDateString()).toBe(new Date(2026, 10, 29, 0, 0, 0, 0).toDateString());
    expect(firstSundayOfAdvent(2027).toDateString()).toBe(new Date(2027, 10, 28, 0, 0, 0, 0).toDateString());
    // Christmas Eve on a Sunday is also the fourth Sunday of Advent.
    expect(firstSundayOfAdvent(2028).toDateString()).toBe(new Date(2028, 11, 3, 0, 0, 0, 0).toDateString());

    expect(day(2026, 11, 28)).toBe(null);
    expect(day(2027, 1, 7)).toBe(null);
    expect(day(2026, 7, 1)).toBe(null);
    expect(day(2027, 11, 27)).toBe(null);
    expect(day(2027, 11, 28).days).toBe(0);
});

test("one more candle burns each Sunday of Advent, the Christ candle from Christmas Eve", () => {
    expect(day(2026, 11, 29).candles).toEqual([0, -7, -14, -21]);
    expect(day(2026, 12, 6).candles).toEqual([7, 0, -7, -14]);
    // Gaudete Sunday lights the rose candle, Joy.
    expect(day(2026, 12, 13).candles[2]).toBe(0);
    expect(day(2026, 12, 20).candles[3]).toBe(0);
    expect(day(2026, 12, 23).christCandle).toBe(-1);
    expect(day(2026, 12, 24).christCandle).toBe(0);
    expect(day(2027, 1, 6).christCandle).toBe(13);
});

test("Mary and Joseph travel through December, the Magi from Christmas Day to Epiphany", () => {
    const firstSunday = day(2026, 11, 29);
    expect([firstSunday.door, firstSunday.journey, firstSunday.advent]).toEqual([null, 0, 0]);
    const sixth = day(2026, 12, 6);
    expect([sixth.door, sixth.journey]).toEqual([6, 0.25]);

    const eve = day(2026, 12, 24);
    expect([eve.eve, eve.christmas, eve.journey, eve.advent, eve.magi]).toEqual([true, false, 1, 1, null]);
    const christmas = day(2026, 12, 25);
    expect([christmas.christmas, christmas.door, christmas.magi]).toEqual([true, null, 1 / 13]);
    const epiphany = day(2027, 1, 6);
    expect([epiphany.epiphany, epiphany.magi]).toEqual([true, 1]);
    expect(day(2027, 1, 5).epiphany).toBe(false);
});

test("the home screen shows the Christmas scene in the season when the parameter is on", async () => {
    mockDate("2026-12-24T12:00:00");
    turnOnTheScene();
    setUserSetting(true);
    await mountWebClient();
    await animationFrame();

    expect(".o_oteny_home_page_christmas").toHaveCount(1);
    expect(".o_oteny_home_christmas:not(.o_oteny_home_christmas_off)").toHaveCount(1);
    expect(".o_oteny_home_christmas_layer").toHaveCount(5);
    expect(".o_oteny_home_christmas_scene").toHaveAttribute("aria-hidden", "true");
    // On Christmas Eve the four Advent candles and the Christ candle burn.
    expect(".o_oteny_home_christmas_candles .o_xs_flame").toHaveCount(5);
    expect(".o_oteny_home_christmas_switch").toHaveAttribute("aria-checked", "true");
    expect(".o_oteny_home_app").toHaveCount(1);
});

test("outside the season, or with the parameter off, there is no scene and no switch", async () => {
    mockDate("2026-11-28T12:00:00");
    turnOnTheScene();
    await mountWebClient();
    await animationFrame();
    expect(".o_oteny_home").toHaveCount(1);
    expect(".o_oteny_home_christmas").toHaveCount(0);
    expect(".o_oteny_home_page_christmas").toHaveCount(0);
});

test("with the parameter off there is no scene in the season either", async () => {
    mockDate("2026-12-24T12:00:00");
    turnOnTheScene(false);
    await mountWebClient();
    await animationFrame();
    expect(".o_oteny_home").toHaveCount(1);
    expect(".o_oteny_home_christmas").toHaveCount(0);
});

test("the switch turns the scene off for the user's account and on again", async () => {
    mockDate("2026-12-06T12:00:00");
    turnOnTheScene();
    setUserSetting(true);
    onRpc("set_res_users_settings", ({ kwargs }) => {
        expect.step(kwargs.new_settings);
        return kwargs.new_settings;
    });
    await mountWebClient();
    await animationFrame();

    const searchTopOn = document.querySelector(".o_oteny_home_search").getBoundingClientRect().top;
    const appsTopOn = document.querySelector(".o_oteny_home_apps").getBoundingClientRect().top;

    await contains(".o_oteny_home_christmas_switch").click();
    expect(".o_oteny_home_christmas_off").toHaveCount(1);
    expect(".o_oteny_home_page_christmas").toHaveCount(0);
    expect(".o_oteny_home_christmas_switch").toHaveAttribute("aria-checked", "false");
    expect(document.querySelector(".o_oteny_home_search").getBoundingClientRect().top).toBe(searchTopOn);
    expect(document.querySelector(".o_oteny_home_apps").getBoundingClientRect().top).toBe(appsTopOn);
    expect.verifySteps([{ show_christmas_scene: false }]);

    await contains(".o_oteny_home_christmas_switch").click();
    expect(".o_oteny_home_christmas_off").toHaveCount(0);
    expect(".o_oteny_home_page_christmas").toHaveCount(1);
    expect(document.querySelector(".o_oteny_home_search").getBoundingClientRect().top).toBe(searchTopOn);
    expect(document.querySelector(".o_oteny_home_apps").getBoundingClientRect().top).toBe(appsTopOn);
    expect.verifySteps([{ show_christmas_scene: true }]);
});

test("a user who turned the scene off sees only the switch", async () => {
    mockDate("2026-12-06T12:00:00");
    turnOnTheScene();
    setUserSetting(false);
    await mountWebClient();
    await animationFrame();

    expect(".o_oteny_home_christmas_off").toHaveCount(1);
    expect(".o_oteny_home_page_christmas").toHaveCount(0);
    expect(".o_oteny_home_christmas_switch").toHaveAttribute("aria-checked", "false");
});
