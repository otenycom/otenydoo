import { Component, onMounted, onWillStart, onWillUnmount, onWillUpdateProps, useExternalListener, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";

export const SIDEBAR_WIDTH_STORAGE_KEY = "oteny_article.sidebar_width";
const MIN_SIDEBAR_WIDTH = 220;
const MAX_SIDEBAR_WIDTH = 640;
const MAX_SIDEBAR_RATIO = 0.5;

export function searchTerms(query) {
    return query.trim().toLowerCase().split(/\s+/).filter(Boolean);
}

/**
 * The articles as a tree, in the order of the server (sequence, id). An
 * article whose parent is not in the list (archived) shows at the top level.
 */
export function buildArticleTree(articles) {
    const byId = new Map(articles.map((article) => [article.id, { ...article, children: [] }]));
    const roots = [];
    for (const node of byId.values()) {
        const parent = node.parent_id && byId.get(node.parent_id[0]);
        (parent ? parent.children : roots).push(node);
    }
    return { roots, byId };
}

/**
 * The left column of the article form: a search box and the tree of contents.
 *
 * A click on an article asks the form to open it in place. The tree opens the
 * branch of the open article; the other branches open with their chevron.
 * The search matches the title at once and the body on the server; while it
 * has text, the column shows the matches as a flat list with their place in
 * the tree.
 */
export class ArticleSidebar extends Component {
    static template = "oteny_article.ArticleSidebar";
    static props = {
        activeId: { type: [Number, { value: false }] },
        version: Number,
        openArticle: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.sidebarRef = useRef("sidebar");
        this.state = useState({
            roots: [],
            expanded: {},
            search: "",
            bodyMatchIds: [],
            width: this.readSavedWidth(),
            resizing: false,
        });
        this.byId = new Map();
        this._cleanupResize = null;
        this.searchBodies = useDebounced(this.searchBodies, 250);
        onWillStart(() => this.loadTree(this.props));
        onMounted(() => {
            if (this.state.width) {
                this.state.width = this.clampWidth(this.state.width);
            }
        });
        onWillUnmount(() => this.cleanupResize());
        useExternalListener(window, "resize", () => {
            if (this.state.width) {
                this.state.width = this.clampWidth(this.state.width);
            }
        });
        onWillUpdateProps((nextProps) => {
            if (nextProps.version !== this.props.version || (nextProps.activeId && !this.byId.has(nextProps.activeId))) {
                return this.loadTree(nextProps);
            }
            if (nextProps.activeId !== this.props.activeId) {
                this.expandTo(nextProps.activeId);
            }
        });
    }

    get sidebarStyle() {
        return this.state.width ? `--OtenyArticleSidebar-width: ${this.state.width}px` : "";
    }

    readSavedWidth() {
        try {
            const raw = browser.localStorage.getItem(SIDEBAR_WIDTH_STORAGE_KEY);
            const parsed = Number(raw);
            return Number.isFinite(parsed) && parsed > 0 ? Math.round(parsed) : null;
        } catch {
            return null;
        }
    }

    saveWidth(width) {
        try {
            browser.localStorage.setItem(SIDEBAR_WIDTH_STORAGE_KEY, String(width));
        } catch {
            // Ignore storage errors (private browsing or quota limits).
        }
    }

    clampWidth(width) {
        const containerWidth = this.sidebarRef.el?.parentElement?.clientWidth || window.innerWidth || MAX_SIDEBAR_WIDTH * 2;
        const maxWidth = Math.max(
            MIN_SIDEBAR_WIDTH,
            Math.min(MAX_SIDEBAR_WIDTH, Math.floor(containerWidth * MAX_SIDEBAR_RATIO))
        );
        return Math.min(maxWidth, Math.max(MIN_SIDEBAR_WIDTH, Math.round(width)));
    }

    cleanupResize() {
        if (this._cleanupResize) {
            const cleanup = this._cleanupResize;
            this._cleanupResize = null;
            cleanup();
        }
    }

    onResizeStart(ev) {
        if (ev.button !== 0) {
            return;
        }
        const sidebarEl = this.sidebarRef.el;
        if (!sidebarEl) {
            return;
        }
        ev.preventDefault();
        this.cleanupResize();
        const startX = ev.clientX;
        const startWidth = sidebarEl.getBoundingClientRect().width;
        const isRtl = getComputedStyle(sidebarEl).direction === "rtl";
        this.state.resizing = true;
        document.body.classList.add("o_oteny_article_resizing");

        const onPointerMove = (moveEv) => {
            const delta = (moveEv.clientX - startX) * (isRtl ? -1 : 1);
            this.state.width = this.clampWidth(startWidth + delta);
        };
        const stopResize = () => {
            this.cleanupResize();
            if (this.state.width) {
                this.saveWidth(this.state.width);
            }
        };
        this._cleanupResize = () => {
            window.removeEventListener("pointermove", onPointerMove);
            window.removeEventListener("pointerup", stopResize);
            window.removeEventListener("pointercancel", stopResize);
            document.body.classList.remove("o_oteny_article_resizing");
            this.state.resizing = false;
        };
        window.addEventListener("pointermove", onPointerMove);
        window.addEventListener("pointerup", stopResize);
        window.addEventListener("pointercancel", stopResize);
    }

    onResizeReset() {
        this.cleanupResize();
        this.state.width = null;
        try {
            browser.localStorage.removeItem(SIDEBAR_WIDTH_STORAGE_KEY);
        } catch {
            // Ignore storage errors (private browsing or quota limits).
        }
    }

    async loadTree({ activeId }) {
        const articles = await this.orm.searchRead("oteny.article", [], ["name", "icon", "parent_id"]);
        const { roots, byId } = buildArticleTree(articles);
        this.byId = byId;
        this.state.roots = roots;
        this.expandTo(activeId);
    }

    /** Open every ancestor of the article, and the article itself. */
    expandTo(articleId) {
        let node = this.byId.get(articleId);
        while (node) {
            this.state.expanded[node.id] = true;
            node = node.parent_id && this.byId.get(node.parent_id[0]);
        }
    }

    toggle(node) {
        this.state.expanded[node.id] = !this.state.expanded[node.id];
    }

    open(node) {
        if (node.children.length) {
            this.state.expanded[node.id] = true;
        }
        this.props.openArticle(node.id);
    }

    /** The titles of the parents of an article, top first. */
    pathOf(node) {
        const names = [];
        let parent = node.parent_id && this.byId.get(node.parent_id[0]);
        while (parent) {
            names.unshift(parent.name);
            parent = parent.parent_id && this.byId.get(parent.parent_id[0]);
        }
        return names.join(" › ");
    }

    /** The title matches first, then the body matches, each in tree order. */
    get searchResults() {
        const terms = searchTerms(this.state.search);
        if (!terms.length) {
            return [];
        }
        const nodes = [...this.byId.values()];
        const titleMatches = nodes.filter((node) => {
            const title = node.name.toLowerCase();
            return terms.every((term) => title.includes(term));
        });
        const titleMatchIds = new Set(titleMatches.map((node) => node.id));
        const bodyMatchIds = new Set(this.state.bodyMatchIds);
        const bodyMatches = nodes.filter((node) => bodyMatchIds.has(node.id) && !titleMatchIds.has(node.id));
        return [...titleMatches, ...bodyMatches];
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
        this.state.bodyMatchIds = [];
        if (this.state.search.trim()) {
            this.searchBodies();
        }
    }

    async searchBodies() {
        const search = this.state.search.trim();
        const terms = searchTerms(search);
        if (!terms.length) {
            return;
        }
        const domain = terms.flatMap((term) => ["|", ["name", "ilike", term], ["body", "ilike", term]]);
        const ids = await this.orm.search("oteny.article", domain, { limit: 50 });
        if (this.state.search.trim() === search) {
            this.state.bodyMatchIds = ids;
        }
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            const [first] = this.searchResults;
            if (first) {
                this.openFromSearch(first);
            }
        } else if (ev.key === "Escape") {
            this.clearSearch();
        }
    }

    openFromSearch(node) {
        this.clearSearch();
        this.expandTo(node.id);
        this.props.openArticle(node.id);
    }

    clearSearch() {
        this.state.search = "";
        this.state.bodyMatchIds = [];
    }

    openList() {
        return this.action.doAction("oteny_article.action_oteny_article");
    }
}
