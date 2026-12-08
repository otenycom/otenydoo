import { HtmlViewer } from "@html_editor/components/html_viewer/html_viewer";
import { patch } from "@web/core/utils/patch";

/**
 * Keep same-page fragment links (#section) in the current tab.
 *
 * HtmlViewer's getLinksToRetarget selects every <a> whose href does not start
 * with the current origin or "/", which catches "#anchor" links and sets
 * target="_blank". Clicking a table-of-contents link then opens a new tab
 * instead of scrolling to the heading.
 */
patch(HtmlViewer.prototype, {
    retargetLink(link) {
        if (link.getAttribute("href")?.startsWith("#")) {
            return;
        }
        return super.retargetLink(link);
    },
});
