import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useBus, useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { computeAppsAndMenuItems } from "@web/webclient/menus/menu_helpers";
import { ChristmasScene } from "./christmas/christmas_scene";
import { christmasSeason } from "./christmas/christmas_season";

export function parseUserHomeLayout(raw, fallbackFavorites = []) {
    if (!raw || typeof raw !== "string") {
        return { favorites: [...fallbackFavorites], others: [] };
    }
    try {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object" && Array.isArray(parsed.favorites)) {
            return {
                favorites: parsed.favorites.filter((id) => typeof id === "string"),
                others: Array.isArray(parsed.others)
                    ? parsed.others.filter((id) => typeof id === "string")
                    : [],
            };
        }
        return { favorites: [...fallbackFavorites], others: [] };
    } catch {
        return { favorites: [...fallbackFavorites], others: [] };
    }
}

/**
 * Filter hidden apps and return { favorites, others }:
 * - favorites: apps whose xmlid is in ``favoriteXmlids``, in that exact order
 * - others: remaining visible apps in ``otherXmlids`` order, then alphabetically
 */
export function splitFavoriteApps(
    apps,
    { hidden_apps = [] } = {},
    favoriteXmlids = [],
    otherXmlids = []
) {
    const visible = apps.filter((app) => !hidden_apps.includes(app.xmlid));
    const byXmlid = new Map(visible.map((app) => [app.xmlid, app]));
    const placed = new Set();
    const favorites = [];
    for (const xmlid of favoriteXmlids) {
        const app = byXmlid.get(xmlid);
        if (app && !placed.has(xmlid)) {
            favorites.push(app);
            placed.add(xmlid);
        }
    }
    const others = [];
    for (const xmlid of otherXmlids) {
        const app = byXmlid.get(xmlid);
        if (app && !placed.has(xmlid)) {
            others.push(app);
            placed.add(xmlid);
        }
    }
    const remaining = visible
        .filter((app) => !placed.has(app.xmlid))
        .sort((a, b) => a.label.localeCompare(b.label));
    others.push(...remaining);
    return { favorites, others };
}

/**
 * The apps in the order of the home screen (favorites first, then alphabetical).
 * Kept exported for compatibility with existing callers/tests.
 */
export function orderApps(apps, config = {}, favoriteXmlids = null) {
    const favs = favoriteXmlids ?? config.first_apps ?? [];
    const { favorites, others } = splitFavoriteApps(apps, config, favs);
    return [...favorites, ...others];
}

/**
 * The start screen: a personal Favorites block on top and All Apps alphabetically
 * below. Users can star/unstar or drag apps into, out of, and within Favorites;
 * the list is saved per user in res.users.settings.home_apps_order.
 */
export class HomeScreen extends Component {
    static template = "oteny_home.HomeScreen";
    static components = { ChristmasScene };
    static props = { ...standardActionServiceProps };
    static path = "home";
    static displayName = _t("Home");

    setup() {
        this.menuService = useService("menu");
        this.christmasSeason = session.oteny_home?.christmas_scene ? christmasSeason(new Date()) : null;
        const defaultFavs = session.oteny_home?.first_apps || [];
        const saved = parseUserHomeLayout(user.settings.home_apps_order, defaultFavs);
        this.state = useState({
            search: "",
            christmasScene: user.settings.show_christmas_scene !== false,
            favorites: saved.favorites,
            others: saved.others,
            draggingXmlid: null,
            dropZone: null,
            dropTargetXmlid: null,
            dropSide: null,
        });
        this.searchRef = useRef("search");
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => this.render());
        onMounted(() => {
            if (!this.env.isSmall) {
                this.searchRef.el.focus();
            }
        });
    }

    _allSections() {
        const { apps: allApps } = computeAppsAndMenuItems(this.menuService.getMenuAsTree("root"));
        return splitFavoriteApps(
            allApps,
            session.oteny_home,
            this.state.favorites,
            this.state.others
        );
    }

    get sections() {
        const { favorites, others } = this._allSections();
        const search = this.state.search.trim().toLowerCase();
        if (!search) {
            return { favorites, others };
        }
        const match = (app) => app.label.toLowerCase().includes(search);
        return {
            favorites: favorites.filter(match),
            others: others.filter(match),
        };
    }

    get apps() {
        const { favorites, others } = this.sections;
        return [...favorites, ...others];
    }

    _saveLayout(favorites, others) {
        this.state.favorites = favorites;
        this.state.others = others;
        const payload = others.length ? { favorites, others } : { favorites };
        return user.setUserSettings("home_apps_order", JSON.stringify(payload));
    }

    toggleFavorite(app) {
        const allSections = this._allSections();
        const favorites = allSections.favorites.map((a) => a.xmlid);
        const others = allSections.others.map((a) => a.xmlid);
        const favIdx = favorites.indexOf(app.xmlid);
        if (favIdx !== -1) {
            favorites.splice(favIdx, 1);
            if (!others.includes(app.xmlid)) {
                others.unshift(app.xmlid);
            }
        } else {
            const otherIdx = others.indexOf(app.xmlid);
            if (otherIdx !== -1) {
                others.splice(otherIdx, 1);
            }
            favorites.push(app.xmlid);
        }
        return this._saveLayout(favorites, this.state.others.length ? others : []);
    }

    onDragStart(ev, app) {
        if (this.state.search.trim()) {
            ev.preventDefault();
            return;
        }
        this.state.draggingXmlid = app.xmlid;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", app.xmlid);
    }

    onDragOverZone(ev, zone) {
        if (!this.state.draggingXmlid) {
            return;
        }
        ev.preventDefault();
        ev.dataTransfer.dropEffect = "move";
        if (this.state.dropZone !== zone || this.state.dropTargetXmlid !== null) {
            this.state.dropZone = zone;
            this.state.dropTargetXmlid = null;
            this.state.dropSide = null;
        }
    }

    onDragLeaveZone(ev, zone) {
        if (this.state.dropZone === zone && !ev.currentTarget.contains(ev.relatedTarget)) {
            this.state.dropZone = null;
            this.state.dropTargetXmlid = null;
            this.state.dropSide = null;
        }
    }

    onDragOverTile(ev, app, zone) {
        if (!this.state.draggingXmlid) {
            return;
        }
        if (this.state.draggingXmlid === app.xmlid) {
            ev.stopPropagation();
            if (this.state.dropZone !== null || this.state.dropTargetXmlid !== null) {
                this.state.dropZone = null;
                this.state.dropTargetXmlid = null;
                this.state.dropSide = null;
            }
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        ev.dataTransfer.dropEffect = "move";
        const rect = ev.currentTarget.getBoundingClientRect();
        const side = ev.clientX >= rect.left + rect.width / 2 ? "after" : "before";
        if (
            this.state.dropZone !== zone ||
            this.state.dropTargetXmlid !== app.xmlid ||
            this.state.dropSide !== side
        ) {
            this.state.dropZone = zone;
            this.state.dropTargetXmlid = app.xmlid;
            this.state.dropSide = side;
        }
    }

    onDrop(ev, zone, targetXmlid = null) {
        ev.preventDefault();
        ev.stopPropagation();
        const sourceXmlid = this.state.draggingXmlid || ev.dataTransfer?.getData("text/plain");
        const side = this.state.dropSide || "before";
        this.onDragEnd();
        if (!sourceXmlid || sourceXmlid === targetXmlid) {
            return;
        }
        const allSections = this._allSections();
        const prevFavorites = allSections.favorites.map((a) => a.xmlid);
        const prevOthers = allSections.others.map((a) => a.xmlid);
        if (!prevFavorites.includes(sourceXmlid) && !prevOthers.includes(sourceXmlid)) {
            return;
        }
        const favorites = [...prevFavorites];
        const others = [...prevOthers];
        const favIdx = favorites.indexOf(sourceXmlid);
        if (favIdx !== -1) {
            favorites.splice(favIdx, 1);
        }
        const otherIdx = others.indexOf(sourceXmlid);
        if (otherIdx !== -1) {
            others.splice(otherIdx, 1);
        }
        const targetList = zone === "favorites" ? favorites : others;
        const targetIdx = targetXmlid ? targetList.indexOf(targetXmlid) : -1;
        if (targetIdx !== -1) {
            targetList.splice(side === "after" ? targetIdx + 1 : targetIdx, 0, sourceXmlid);
        } else {
            targetList.push(sourceXmlid);
        }
        const sameList = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
        if (sameList(favorites, prevFavorites) && sameList(others, prevOthers)) {
            return;
        }
        const saveOthers = zone === "others" || this.state.others.length > 0 ? others : [];
        this._saveLayout(favorites, saveOthers);
    }

    onDragEnd() {
        this.state.draggingXmlid = null;
        this.state.dropZone = null;
        this.state.dropTargetXmlid = null;
        this.state.dropSide = null;
    }

    openApp(app) {
        return this.menuService.selectMenu(app);
    }

    toggleChristmasScene() {
        this.state.christmasScene = !this.state.christmasScene;
        return user.setUserSettings("show_christmas_scene", this.state.christmasScene);
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            const [firstApp] = this.apps;
            if (firstApp) {
                this.openApp(firstApp);
            }
        }
    }
}

registry.category("actions").add("oteny_home.home_screen", HomeScreen);
