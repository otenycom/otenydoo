import { onMounted, onPatched, onWillUnmount, useExternalListener, useState, useSubEnv } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { closestScrollableY, scrollTo } from "@web/core/utils/scrolling";
import { usePager } from "@web/search/pager_hook";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { ArticleSidebar } from "./article_sidebar";

const ARTICLE_PATH_RE =
    /^\/(?:odoo\/action-oteny_article\.action_oteny_article|knowledge\/article)\/(\d+)\/?$/;
const ACTION_RECORD_PATH_RE = /^(\/odoo\/action-[^/]+)\/(\d+)\/?$/;

function decodeAnchor(raw) {
    try {
        return decodeURIComponent(raw);
    } catch {
        return raw;
    }
}

function findAnchorElement(container, rawAnchor) {
    if (!container || !rawAnchor) {
        return null;
    }
    const decoded = decodeAnchor(rawAnchor);
    const candidates = decoded === rawAnchor ? [rawAnchor] : [decoded, rawAnchor];
    for (const id of candidates) {
        const escaped = CSS.escape(id);
        const el =
            container.querySelector(`#${escaped}`) ||
            container.querySelector(`[data-heading-link-id="${escaped}"]`) ||
            container.querySelector(`a[name="${escaped}"]`);
        if (el) {
            return el;
        }
    }
    return null;
}

function parseArticleLink(link) {
    const rawHref = link.getAttribute("href");
    if (!rawHref) {
        return null;
    }
    if (rawHref.startsWith("#")) {
        const anchor = rawHref.slice(1);
        return anchor ? { resId: null, anchor } : null;
    }
    let url;
    try {
        url = new URL(link.href, browser.location.origin);
    } catch {
        return null;
    }
    if (url.origin !== browser.location.origin) {
        return null;
    }
    const anchor = url.hash ? url.hash.slice(1) : null;
    const match = url.pathname.match(ARTICLE_PATH_RE);
    if (match) {
        return { resId: Number(match[1]), anchor };
    }
    const currentAction = browser.location.pathname.match(ACTION_RECORD_PATH_RE);
    if (currentAction) {
        const targetAction = url.pathname.match(ACTION_RECORD_PATH_RE);
        if (targetAction && targetAction[1] === currentAction[1]) {
            return { resId: Number(targetAction[2]), anchor };
        }
    }
    if (anchor && url.pathname === browser.location.pathname && url.search === browser.location.search) {
        return { resId: null, anchor };
    }
    return null;
}

/**
 * The article form with the tree of contents on the left. An article that the
 * tree opens loads in place, as the pager of a form does: the form saves its
 * changes first, the URL follows the open article, and the page shows the top
 * of the article (or the target anchor when a link carries one). In a dialog
 * (an article opened from a many2one) the form has no left column. On a phone
 * the left column is a drawer: a button in the control panel opens it, and it
 * closes when an article opens or on a tap beside it.
 */
export class ArticleFormController extends FormController {
    static template = "oteny_article.ArticleFormView";
    static components = { ...FormController.components, ArticleSidebar };

    setup() {
        super.setup();
        // A save can change a title or the parent: the tree then reloads.
        // `open` shows the drawer on a phone.
        this.sidebar = useState({ version: 0, open: false });
        // The tree replaces the record pager ("1 / 1" with arrows).
        usePager(() => null);
        // The page has its own reading width and no chatter, so the wide or
        // narrow toggle that a module may put on every form sheet (for
        // example oteny_shortcut, which keys it on env.formWide) has no use.
        useSubEnv({ formWide: undefined });
        // The form keeps the scroll position when it loads another record, as
        // its pager does, so the page scrolls up (or to the requested anchor)
        // once it shows the article that openArticle loaded. Only then: on a
        // breadcrumb back, Odoo restores the scroll position that it saved.
        this.pendingScroll = null;
        this.hashTimer = null;
        onMounted(() => {
            if (!this.env.inDialog) {
                const anchor = browser.location.hash?.slice(1);
                if (anchor) {
                    this.scrollToAnchor(anchor);
                }
            }
        });
        onPatched(() => {
            if (this.pendingScroll && this.pendingScroll.resId === this.model.root.resId) {
                const { anchor } = this.pendingScroll;
                this.pendingScroll = null;
                if (!anchor || !this.scrollToAnchor(anchor)) {
                    const page = closestScrollableY(this.rootRef.el.querySelector(".o_form_sheet"));
                    if (page) {
                        page.scrollTop = 0;
                    }
                }
            }
        });
        onWillUnmount(() => {
            if (this.hashTimer) {
                browser.clearTimeout(this.hashTimer);
                this.hashTimer = null;
            }
        });
        useExternalListener(browser, "hashchange", () => {
            if (!this.env.inDialog) {
                const anchor = browser.location.hash?.slice(1);
                if (anchor) {
                    this.scrollToAnchor(anchor);
                }
            }
        });
    }

    get className() {
        return {
            ...super.className,
            o_oteny_article_form: !this.env.inDialog,
            o_oteny_article_drawer_open: this.sidebar.open,
        };
    }

    async onRecordSaved(record, changes) {
        await super.onRecordSaved(...arguments);
        this.sidebar.version++;
    }

    toggleSidebar(open = !this.sidebar.open) {
        this.sidebar.open = open;
    }

    getBodyContainer() {
        return (
            this.rootRef.el?.querySelector(".o_oteny_article_body") ||
            this.rootRef.el?.querySelector(".o_form_sheet")
        );
    }

    scrollToAnchor(anchor) {
        const target = findAnchorElement(this.getBodyContainer(), anchor);
        if (!target) {
            return false;
        }
        scrollTo(target, { isAnchor: true, offset: -16 });
        return true;
    }

    setUrlHash(anchor) {
        if (this.env.inDialog || !anchor) {
            return;
        }
        const url = `${browser.location.pathname}${browser.location.search}#${anchor}`;
        browser.history.replaceState(browser.history.state, "", url);
    }

    onBodyClick(ev) {
        if (
            ev.defaultPrevented ||
            ev.button !== 0 ||
            ev.ctrlKey ||
            ev.metaKey ||
            ev.shiftKey ||
            ev.altKey ||
            ev.target.closest("[contenteditable]")
        ) {
            return;
        }
        const link = ev.target.closest("a[href]");
        const body = this.getBodyContainer();
        if (!link || !body?.contains(link)) {
            return;
        }
        const parsed = parseArticleLink(link);
        if (!parsed) {
            return;
        }
        ev.preventDefault();
        if (parsed.resId === null) {
            this.scrollToAnchor(parsed.anchor);
            this.setUrlHash(parsed.anchor);
        } else {
            this.openArticle(parsed.resId, parsed.anchor);
        }
    }

    async openArticle(resId, anchor = null) {
        this.toggleSidebar(false);
        if (this.hashTimer) {
            browser.clearTimeout(this.hashTimer);
            this.hashTimer = null;
        }
        const root = this.model.root;
        if (resId === root.resId) {
            if (anchor) {
                this.scrollToAnchor(anchor);
                this.setUrlHash(anchor);
            }
            return;
        }
        if ((await root.isDirty()) && !(await root.save())) {
            return;
        }
        this.pendingScroll = { resId, anchor };
        await this.model.load({ resId, resIds: [resId] });
        if (anchor && !this.env.inDialog) {
            // FormController's updateActionState schedules router.pushState on
            // a 0ms timer, which strips the hash; restore it right after.
            this.hashTimer = browser.setTimeout(() => {
                this.hashTimer = null;
                if (this.model.root.resId === resId) {
                    this.setUrlHash(anchor);
                }
            }, 0);
        }
    }
}

export const articleFormView = {
    ...formView,
    Controller: ArticleFormController,
};

registry.category("views").add("oteny_article_form", articleFormView);
