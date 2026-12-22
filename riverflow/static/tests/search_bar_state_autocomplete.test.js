import { describe, expect, test } from "@odoo/hoot";
import { keyDown, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import {
    contains,
    defineModels,
    editSearch,
    fields,
    models,
    mountWithSearch,
    onRpc,
} from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { SearchBar } from "@web/search/search_bar/search_bar";

describe.current.tags("desktop");
defineMailModels();

class RiverflowState extends models.Model {
    _name = "riverflow.state";

    name = fields.Char({ string: "State Name" });
    is_end_state = fields.Boolean({ string: "End State" });

    _records = [
        { id: 1, name: "AT Applied | Work Permit", is_end_state: false },
        { id: 2, name: "AT Approved | Work Permit", is_end_state: true },
        { id: 3, name: "Awaiting Card | Work Permit Handover", is_end_state: false },
    ];
}

class DemoTag extends models.Model {
    _name = "demo.tag";

    name = fields.Char({ string: "Name" });

    _records = [{ id: 1, name: "AT Tag" }];
}

class StateFilterOwner extends models.Model {
    _name = "state.filter.owner";

    name = fields.Char({ string: "Name" });
    state_ids = fields.Many2many({
        string: "Service State",
        relation: "riverflow.state",
    });
    tag_ids = fields.Many2many({
        string: "Tags",
        relation: "demo.tag",
    });

    _records = [{ id: 1, name: "Owner 1", state_ids: [1], tag_ids: [1] }];
}

defineModels([RiverflowState, DemoTag, StateFilterOwner]);

test("many2many targeting riverflow.state expands with domain autocomplete, other many2many stays flat", async () => {
    const nameSearchCalls = [];
    onRpc("riverflow.state", "name_search", ({ kwargs }) => {
        nameSearchCalls.push({ name: kwargs.name, domain: kwargs.domain });
    });

    const searchBar = await mountWithSearch(SearchBar, {
        resModel: "state.filter.owner",
        searchMenuTypes: [],
        searchViewId: false,
        searchViewArch: `
            <search>
                <field name="state_ids" domain="[('is_end_state', '=', False)]"/>
                <field name="tag_ids"/>
            </search>
        `,
    });

    await editSearch("AT");

    // Only the riverflow.state many2many field gets the expand caret, never demo.tag.
    expect(".o_searchview_autocomplete .o_expand").toHaveCount(1);

    // Expanding calls name_search with the search field's domain, hiding is_end_state=true.
    await contains(".o_searchview_autocomplete .o_expand").click();
    expect(nameSearchCalls).toEqual([
        { name: "AT", domain: [["is_end_state", "=", false]] },
    ]);
    expect(queryAllTexts(".o_searchview_autocomplete .o-dropdown-item")).toEqual([
        "Search Service State for: AT",
        "AT Applied | Work Permit",
        "Search Tags for: AT",
        "Custom Filter...",
    ]);

    // Selecting the autocompleted child item adds an exact id filter.
    await contains(".o_searchview_autocomplete .o-dropdown-item.o_indent").click();
    expect(searchBar.env.searchModel.domain).toEqual([["state_ids", "=", 1]]);
});

test("many2many targeting riverflow.state supports direct ilike selection and keyboard expand/collapse", async () => {
    const searchBar = await mountWithSearch(SearchBar, {
        resModel: "state.filter.owner",
        searchMenuTypes: [],
        searchViewId: false,
        searchViewArch: `
            <search>
                <field name="state_ids" domain="[('is_end_state', '=', False)]"/>
            </search>
        `,
    });

    // Keyboard ArrowRight expands, ArrowLeft collapses.
    await editSearch("Awaiting");
    await keyDown("ArrowRight");
    await animationFrame();
    expect(".o_searchview_autocomplete .o-dropdown-item.o_indent").toHaveCount(1);
    expect(".o_searchview_autocomplete .o-dropdown-item.o_indent").toHaveText(
        "Awaiting Card | Work Permit Handover"
    );

    await keyDown("ArrowLeft");
    await animationFrame();
    expect(".o_searchview_autocomplete .o-dropdown-item.o_indent").toHaveCount(0);

    // Clicking the parent row directly keeps standard ilike text search.
    await contains(".o_searchview_autocomplete .o-dropdown-item:first-child").click();
    expect(searchBar.env.searchModel.domain).toEqual([["state_ids", "ilike", "Awaiting"]]);
});
