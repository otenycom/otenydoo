import { describe, expect, test } from "@odoo/hoot";
import { press, queryAllTexts, queryOne, queryRect } from "@odoo/hoot-dom";
import { animationFrame, runAllTimers } from "@odoo/hoot-mock";
import {
    contains,
    defineModels,
    fields,
    getService,
    models,
    mountView,
    mountWebClient,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { browser } from "@web/core/browser/browser";
import { SIZES, utils as uiUtils } from "@web/core/ui/ui_service";
import { SIDEBAR_WIDTH_STORAGE_KEY } from "@oteny_article/article_form/article_sidebar";

// The article form (oteny_article): the left column shows the tree of
// contents with the branch of the open article opened, a click loads another
// article in place (after a save of the open one), and the search box shows
// the title matches, then the body matches, each with its place in the tree.
// The column stands beside the page at every desktop width, and an article
// opened from the tree starts at its top.

describe.current.tags("desktop");

class OtenyArticle extends models.Model {
    _name = "oteny.article";
    _order = "sequence, id";

    name = fields.Char();
    icon = fields.Char();
    body = fields.Html();
    sequence = fields.Integer();
    parent_id = fields.Many2one({ relation: "oteny.article" });

    _records = [
        { id: 1, name: "Manual", icon: "📘", sequence: 1, body: "<p>Start here</p>" },
        { id: 2, name: "Planning", sequence: 1, parent_id: 1, body: "<p>The crew planning</p>" },
        { id: 3, name: "Slots", sequence: 1, parent_id: 2, body: "<p>A slot is a place on a ship</p>" },
        { id: 4, name: "Skills", sequence: 2, body: "<p>Skills for agents</p>" },
        { id: 5, name: "Billing", sequence: 1, parent_id: 4, body: "<p>Invoices and planning costs</p>" },
        {
            id: 6,
            name: "Rijnvaartverklaring — HR Guide (Cuneus)",
            sequence: 2,
            parent_id: 4,
            body: "<p>Check trade names on kvk.nl</p>",
        },
        {
            id: 7,
            name: "Anchor Guide",
            sequence: 3,
            parent_id: 4,
            body: [
                '<ul>',
                '<li><a href="#supported-countries">Supported countries</a></li>',
                '<li><a href="#a%C3%BCg-section">AÜG</a></li>',
                '<li><a href="#legacy-heading">Legacy</a></li>',
                '<li><a href="/odoo/action-oteny_article.action_oteny_article/8#deep-target">Cross article</a></li>',
                '<li><a href="https://example.com">External</a></li>',
                '</ul>',
                '<div style="height: 2000px">Spacer</div>',
                '<h2 id="supported-countries">Supported countries</h2>',
                '<div style="height: 1200px">More</div>',
                '<h2 id="aüg-section">AÜG section</h2>',
                '<div style="height: 1200px">Even more</div>',
                '<h2 data-heading-link-id="legacy-heading">Legacy heading</h2>',
                '<div style="height: 1200px">Bottom</div>',
            ].join(""),
        },
        {
            id: 8,
            name: "Target Guide",
            sequence: 4,
            parent_id: 4,
            body: [
                '<p>Top of target</p>',
                '<div style="height: 2000px">Spacer</div>',
                '<h2 id="deep-target">Deep target</h2>',
                '<div style="height: 1200px">Bottom</div>',
            ].join(""),
        },
    ];
    _views = { form: arch, "form,2": tallArch, "form,3": bodyArch };
}

defineModels([OtenyArticle]);

const arch = `
    <form js_class="oteny_article_form">
        <sheet>
            <field name="name" />
        </sheet>
    </form>`;

// An article longer than the screen, so that its page scrolls.
const tallArch = `
    <form js_class="oteny_article_form">
        <sheet>
            <field name="name" />
            <div style="height: 3000px" />
        </sheet>
    </form>`;

// A locked article with a read-only HTML body (rendered by HtmlViewer).
const bodyArch = `
    <form js_class="oteny_article_form" class="o_oteny_article">
        <sheet>
            <field name="name" readonly="1" />
            <field name="body" class="o_oteny_article_body" readonly="1" />
        </sheet>
    </form>`;

test("the tree opens the branch of the open article", async () => {
    await mountView({ type: "form", resModel: "oteny.article", resId: 2, arch });

    expect(queryAllTexts(".o_oteny_article_row .o_oteny_article_row_name")).toEqual(["Manual", "Planning", "Slots", "Skills"]);
    expect(".o_oteny_article_row[data-article-id='1'] .o_oteny_article_row_icon").toHaveText("📘");
    expect(".o_oteny_article_row.active").toHaveText("Planning");
    // The tree replaces the record pager.
    expect(".o_pager").toHaveCount(0);
});

test("a click in the tree loads the article in place and saves the open one first", async () => {
    onRpc("web_save", ({ args }) => expect.step(`save ${args[0]} ${args[1].name}`));
    await mountView({ type: "form", resModel: "oteny.article", resId: 2, arch });

    await contains(".o_field_widget[name=name] input").edit("Crew Planning");
    await contains(".o_oteny_article_row[data-article-id='4']").click();
    await animationFrame();

    expect.verifySteps(["save 2 Crew Planning"]);
    expect(".o_field_widget[name=name] input").toHaveValue("Skills");
    expect(".o_oteny_article_row.active").toHaveText("Skills");
    // The tree reloaded after the save: the new title shows.
    expect(".o_oteny_article_row[data-article-id='2']").toHaveText("Crew Planning");
});

test("the search shows title matches first, then body matches, with their place", async () => {
    await mountView({ type: "form", resModel: "oteny.article", resId: 1, arch });

    await contains(".o_oteny_article_search input").edit("planning", { confirm: false });
    await runAllTimers();
    await animationFrame();

    expect(queryAllTexts(".o_oteny_article_result .o_oteny_article_row_title")).toEqual(["Planning", "Billing"]);
    expect(queryAllTexts(".o_oteny_article_result_path")).toEqual(["Manual", "Skills"]);

    await press("Enter");
    await animationFrame();
    expect(".o_field_widget[name=name] input").toHaveValue("Planning");
    expect(".o_oteny_article_result").toHaveCount(0);
    expect(".o_oteny_article_row.active").toHaveText("Planning");
});

test("the search matches loose partial keywords in any order across title and body", async () => {
    await mountView({ type: "form", resModel: "oteny.article", resId: 1, arch });

    // Loose partial keywords out of order match the title immediately.
    await contains(".o_oteny_article_search input").edit("Guide HR Rijn", { confirm: false });
    await animationFrame();
    expect(queryAllTexts(".o_oteny_article_result .o_oteny_article_row_title")).toEqual([
        "Rijnvaartverklaring — HR Guide (Cuneus)",
    ]);

    // Keywords split across title ('rijn') and body ('kvk') match after server search.
    await contains(".o_oteny_article_search input").edit("rijn kvk", { confirm: false });
    await runAllTimers();
    await animationFrame();
    expect(queryAllTexts(".o_oteny_article_result .o_oteny_article_row_title")).toEqual([
        "Rijnvaartverklaring — HR Guide (Cuneus)",
    ]);

    // Keywords split across title ('billing') and body ('costs') match Billing only.
    await contains(".o_oteny_article_search input").edit("billing costs", { confirm: false });
    await runAllTimers();
    await animationFrame();
    expect(queryAllTexts(".o_oteny_article_result .o_oteny_article_row_title")).toEqual(["Billing"]);
});

test("the left column stands beside the page below the XXL size", async () => {
    // Below 1534px the form has no `.o_xxl_form_view`, whose own row rule hid
    // that Odoo's action rule stacked the column above the page.
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 2,
        views: [[false, "form"]],
    });
    await animationFrame();

    expect(".o_form_view").not.toHaveClass("o_xxl_form_view");
    const column = queryRect(".o_oteny_article_sidebar");
    const page = queryRect(".o_form_view_container");
    expect(page.top).toBe(column.top);
    expect(page.left).toBe(column.right);
});

test("an article opened from the tree starts at its top", async () => {
    // Below the XXL size the page scrolls in `.o_content`.
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 2,
        views: [[2, "form"]],
    });
    await animationFrame();
    queryOne(".o_content").scrollTop = 1000;
    expect(queryOne(".o_content").scrollTop).toBe(1000);

    await contains(".o_oteny_article_row[data-article-id='4']").click();
    await animationFrame();

    expect(".o_field_widget[name=name] input").toHaveValue("Skills");
    expect(queryOne(".o_content").scrollTop).toBe(0);
});

test("a fragment link in a read-only article stays in the same tab and scrolls to the heading", async () => {
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 7,
        views: [[3, "form"]],
    });
    await animationFrame();

    // Fragment links keep no target="_blank", while external links still open a new tab.
    expect('.o_oteny_article_body a[href="#supported-countries"]').not.toHaveAttribute("target");
    expect('.o_oteny_article_body a[href="https://example.com"]').toHaveAttribute("target", "_blank");

    const scroller = queryOne(".o_content");
    expect(scroller.scrollTop).toBe(0);

    await contains('.o_oteny_article_body a[href="#supported-countries"]').click();
    await animationFrame();

    expect(scroller.scrollTop).toBeGreaterThan(1500);
    const scrollerRect = queryRect(".o_content");
    const headingRect = queryRect("#supported-countries");
    expect(headingRect.top).toBeWithin(scrollerRect.top, scrollerRect.top + 80);
    expect(browser.location.hash).toBe("#supported-countries");

    // Percent-encoded non-ASCII anchors and legacy data-heading-link-id anchors also scroll.
    await contains('.o_oteny_article_body a[href="#a%C3%BCg-section"]').click();
    await animationFrame();
    expect(queryRect("#aüg-section").top).toBeLessThan(scrollerRect.top + 80);

    await contains('.o_oteny_article_body a[href="#legacy-heading"]').click();
    await animationFrame();
    expect(queryRect('[data-heading-link-id="legacy-heading"]').top).toBeLessThan(scrollerRect.top + 80);
});

test("a cross-article link with an anchor opens in place and scrolls to the target heading", async () => {
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 7,
        views: [[3, "form"]],
    });
    await animationFrame();

    await contains('.o_oteny_article_body a[href*="/8#deep-target"]').click();
    await animationFrame();
    await runAllTimers();

    expect(".o_oteny_article_row.active").toHaveText("Target Guide");
    const scroller = queryOne(".o_content");
    expect(scroller.scrollTop).toBeGreaterThan(1500);
    const scrollerRect = queryRect(".o_content");
    expect(queryRect("#deep-target").top).toBeLessThan(scrollerRect.top + 80);
    expect(browser.location.hash).toBe("#deep-target");
});

test("opening an article URL with a hash scrolls the target heading into view", async () => {
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    browser.location.hash = "#supported-countries";
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 7,
        views: [[3, "form"]],
    });
    await animationFrame();

    const scroller = queryOne(".o_content");
    expect(scroller.scrollTop).toBeGreaterThan(1500);
    const scrollerRect = queryRect(".o_content");
    expect(queryRect("#supported-countries").top).toBeLessThan(scrollerRect.top + 80);
});

test("long sidebar titles wrap instead of truncating to a single line", async () => {
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 6,
        views: [[false, "form"]],
    });
    await animationFrame();

    const titleEl = queryOne(".o_oteny_article_row[data-article-id='6'] .o_oteny_article_row_name");
    const style = getComputedStyle(titleEl);
    expect(style.whiteSpace).not.toBe("nowrap");
    expect(style.textOverflow).not.toBe("ellipsis");
    expect(titleEl).not.toHaveClass("text-truncate");
});

test("the sidebar can be resized by dragging, persists width, and resets on double-click", async () => {
    browser.localStorage.removeItem(SIDEBAR_WIDTH_STORAGE_KEY);
    patchWithCleanup(uiUtils, { getSize: () => SIZES.XL });
    await mountWebClient();
    await getService("action").doAction({
        type: "ir.actions.act_window",
        res_model: "oteny.article",
        res_id: 2,
        views: [[false, "form"]],
    });
    await animationFrame();

    const sidebar = queryOne(".o_oteny_article_sidebar");
    const handle = queryOne(".o_oteny_article_resize_handle");
    const initialWidth = queryRect(".o_oteny_article_sidebar").width;
    const handleRect = queryRect(".o_oteny_article_resize_handle");
    const startX = handleRect.left + handleRect.width / 2;

    handle.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, button: 0, clientX: startX }));
    await animationFrame();
    expect(sidebar).toHaveClass("o_resizing");

    window.dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: startX + 120 }));
    await animationFrame();
    window.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, clientX: startX + 120 }));
    await animationFrame();

    const widened = queryRect(".o_oteny_article_sidebar").width;
    expect(widened).toBeGreaterThan(initialWidth + 80);
    expect(sidebar).not.toHaveClass("o_resizing");
    expect(Number(browser.localStorage.getItem(SIDEBAR_WIDTH_STORAGE_KEY))).toBe(Math.round(widened));

    // Double-click resets to the CSS default and clears localStorage.
    handle.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    await animationFrame();
    expect(browser.localStorage.getItem(SIDEBAR_WIDTH_STORAGE_KEY)).toBe(null);
    expect(Math.round(queryRect(".o_oteny_article_sidebar").width)).toBe(Math.round(initialWidth));
});
