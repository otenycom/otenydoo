/** @odoo-module **/

import { ChatHub } from "@mail/core/common/chat_hub_model";
import { patch } from "@web/core/utils/patch";

/**
 * Guard ChatHub._load against null or non-object localStorage values.
 *
 * In Odoo 20, ChatHub subscribes to cross-tab `storage` events and calls
 * `this.load(ev.newValue)`. When another tab removes `mail.ChatHub` (including
 * an open Odoo 19 tab during upgrade), `ev.newValue` is `null`; JS default
 * arguments do not replace `null`, so `JSON.parse(null)` returns `null` and
 * destructuring `{ opened, folded }` throws a TypeError.
 *
 * Odoo 20's own `ChatHub.save()` always writes JSON and never calls
 * `removeItem`, so a `null` / `"null"` value must be ignored rather than
 * treated as `"{}"` (which would close all live chat windows in this tab).
 */
patch(ChatHub.prototype, {
    async _load(str) {
        if (str === null || str === "null") {
            return;
        }
        let parsed = null;
        if (str) {
            try {
                parsed = JSON.parse(str);
            } catch {
                parsed = null;
            }
        }
        return super._load(parsed && typeof parsed === "object" ? str : "{}");
    },
});
