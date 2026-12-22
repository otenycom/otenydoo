/** @odoo-module **/

import { SearchBar } from "@web/search/search_bar/search_bar";
import { patch } from "@web/core/utils/patch";

/**
 * Enable the SearchBar `▸` autocomplete dropdown on `many2many` search fields
 * targeting `riverflow.state`, matching Odoo's built-in `many2one` behavior
 * (which evaluates `<field domain="..."/>` via `name_search`).
 */
patch(SearchBar.prototype, {
    getItems(searchItem, trimmedQuery) {
        const items = super.getItems(searchItem, trimmedQuery);
        if (searchItem.type !== "field" || items.length !== 1 || items[0].isParent) {
            return items;
        }
        const field = this.fields[searchItem.fieldName];
        if (field?.type === "many2many" && field.relation === "riverflow.state") {
            const item = items[0];
            item.isParent = true;
            item.isExpanded = this.state.expanded.includes(item.searchItemId);
            if (item.isExpanded && this.subItems[searchItem.id]) {
                items.push(...this.subItems[searchItem.id]);
            }
        }
        return items;
    },
});
