---
name: oteny-article
description: "Generic Odoo 19 Community module oteny_article replacing Enterprise Knowledge for prompts, rules, manuals, and synced skills. Covers the Articles screen, tree/search, locked articles, and migration from Knowledge. Use when debugging or extending oteny_article."
sync_to_knowledge: false
---
# Articles (oteny_article)

The module holds the articles that the Enterprise Knowledge app held: the
parsing prompts, the rules of an AI assistant, a user manual, and the skills
that `oteny_knowledge_sync` publishes from git. It runs on Odoo Community.

## When to Use This Skill

- **Key users**: find an article, read it, edit an article that is not locked.
- **AI agents**: link an article, explain why an article is read-only.
- **Developers**: change the article screen, move a database from Knowledge.

## The Articles Screen

The Articles menu opens the top-level article with the lowest sequence. The
order of the top-level articles is their sequence; set it in the list (All
articles) with the drag handle. A business puts its manual first, so that the
menu opens on it.

The screen has two parts:

- **The left column**: a search box and the tree of contents. On desktop it
  starts at `20rem` (`320px`) wide and can be dragged wider or narrower (between
  `220px` and `min(640px, 50% of container width)`) via the right-edge resize
  handle; the chosen width is saved in `localStorage`
  (`oteny_article.sidebar_width`), and double-clicking the handle resets it to
  the default. Long article titles wrap cleanly onto multiple lines with the
  chevron and emoji aligned to the first line, both in the tree and in search
  results. The tree opens the branch of the open article; a chevron opens or
  closes any other branch. A click opens the article in the same screen, at its
  top. When the open article has unsaved changes, the screen saves them first;
  when the save fails, the article stays open. The search box splits the query
  on whitespace into case-insensitive partial keywords and matches in any order:
  first the articles whose title holds every keyword (immediately), then the
  articles where every keyword appears in the title or body (on the server),
  each with its place in the tree. Enter opens the first match; Escape clears
  the search. "All articles" at the foot of the column opens the list, whose
  search bar uses the same loose multi-keyword match.
- **The page**: the parent article, the emoji and the title, one line of
  facts (read-only or the date of the last change), the body, and the list of
  child articles when the article has any. The page has no record pager and
  no wide or narrow toggle: the tree replaces the pager, and the page has its
  own reading width and no chatter.

Every link `/odoo/action-oteny_article.action_oteny_article/<id>` opens the
same screen with the tree. A link of the former Knowledge app,
`/knowledge/article/<id>`, redirects to it (same id). In a dialog, for
example an article opened from a many2one, the form shows no left column.
From 768 px wide the left column stands beside the page. On a phone it is a
drawer: the button with the panel icon, beside the cog menu, slides it in over
the page; a tap on an article or beside the drawer closes it. The drawer keeps
its open branches and its search text.

**Locked articles.** Code or module data owns them, for example the synced
skills. The page shows them read-only with the line "Read-only: code or
module data owns this article". An administrator sees the Locked switch.

## The Move From Knowledge

When `oteny_article` is installed on a database that still has
`knowledge_article`, the install hook (`hooks.py`) copies each **workspace and
shared** article with the same id, moves the xmlids of the modules that ship
articles and the attachments of the copied articles, and computes the parent
paths. It does not copy:

- a **private** article: the page of one user that nobody else sees, for
  example the "Welcome <user>" page that Knowledge makes for every new user;
- a gallery template of Knowledge (`is_template`).

The uninstall of Knowledge deletes what stays behind. A private page that a
user moved into the workspace is a workspace article and is copied.

## Technical Reference

### Key Files

- `models/oteny_article.py`: the model; `action_open_articles()` returns the
  form action of the first top-level article (the list when there is none).
- `views/oteny_article_views.xml`: list, form (`js_class="oteny_article_form"`),
  search, the window action `action_oteny_article`, the server action
  `action_oteny_article_home` of the menu.
- `static/src/html_viewer_patch.js`: patches `HtmlViewer.prototype.retargetLink`
  so fragment links (`href="#..."`) stay in the same tab. Odoo's
  `getLinksToRetarget` only excludes the current origin and leading `/`, so it
  otherwise gives `#anchor` links `target="_blank"`.
- `static/src/article_form/article_form_view.js`: `ArticleFormController`.
  `openArticle(resId, anchor)` saves a dirty record, then calls
  `model.load({ resId, resIds: [resId] })`, so the URL follows. `onBodyClick`
  intercepts plain left clicks on links inside the article body (outside
  `[contenteditable]`): same-page `#anchor` links scroll the matching `id`,
  `data-heading-link-id`, or `a[name]` element into view inside the sheet's
  scrollable container and update the URL hash via `history.replaceState`;
  cross-article links (`/odoo/action-oteny_article.action_oteny_article/<id>`,
  `/knowledge/article/<id>`, or same-action URLs, with or without `#anchor`)
  open the target article in place via `openArticle`. `onMounted` and
  `hashchange` scroll to the URL hash outside dialogs. It replaces the
  pager with `usePager(() => null)` and sets `env.formWide` to `undefined`
  for its children, which hides the wide or narrow toggle of
  [oteny-shortcut](../oteny-shortcut/references/form-wide-toggle.md). A save
  bumps `sidebar.version`, and the column reloads the tree. `sidebar.open`
  shows the drawer on a phone; `toggleSidebar()` opens or closes it, and
  `openArticle()` closes it first. When the form has drawn an article that
  `openArticle()` loaded, `onPatched` scrolls to the requested anchor or to the
  top (`closestScrollableY` from the sheet). It does not run when the form
  mounts without a hash, because Odoo restores a saved scroll position on a
  breadcrumb back.
- `static/src/article_form/article_sidebar.js`: `ArticleSidebar`,
  `buildArticleTree()`, `searchTerms()`, and `SIDEBAR_WIDTH_STORAGE_KEY`. The
  tree is one `search_read` of all articles; title matching checks every
  whitespace-separated keyword on `name` immediately, and the debounced server
  search checks every keyword on `name` or `body` (limit 50). The right-edge
  handle (`.o_oteny_article_resize_handle`) updates `--OtenyArticleSidebar-width`
  on pointer drag, clamps on mount and window resize, saves to `localStorage`,
  and resets on double-click. The list search bar uses `search_keywords`
  (`_search_keywords()` on `oteny.article`) with the same multi-keyword rule.
- `static/src/article_form/article_form.scss`: colours from Odoo and Bootstrap
  variables only, so the dark bundle needs no `.dark.scss`. The row needs four
  classes, `.o_web_client > .o_action_manager > .o_form_view.o_oteny_article_form`,
  because Odoo's column rule for every action outranks three. Sidebar rows and
  search results wrap long titles (`align-items: flex-start`, `text-wrap: pretty`,
  capped nesting indent); the empty `.o_control_panel_navigation:empty` is hidden
  so breadcrumbs use the full bar width, and `.o_oteny_article_title` removes
  Odoo's `75%` `.oe_title` width cap. Below 768 px the column is absolute and
  moved out with `translateX(-100%)`, above `.o_oteny_article_backdrop`, and the
  resize handle is hidden.
- `hooks.py`: the take-over from Knowledge.

### Testing

- Python: `--test-tags=oteny_article` (the tree, the rights, no chatter, the
  menu, the Knowledge redirect).
- Hoot: the suite `@oteny_article`: `article_form.test.js` (desktop: the tree,
  a click with a save, the search, the pager, the column beside the page below
  the XXL size, an article opened from the tree starts at its top, wrapped
  sidebar titles, and drag-resize/persist/double-click-reset of the sidebar) and
  `article_form_mobile.test.js` (mobile: the drawer opens and closes, New stays
  visible, an article opened from the tree starts at its top). The mobile file runs only at a phone viewport:
  radar's `TestHootSuitesMobile`, or `--test-tags
  "/web:MobileWebSuite.test_unit_mobile[@oteny_article/article_form_mobile]"`.
  A business repository that runs hoot suites from the command line must list
  `@oteny_article`.
- The install hook has no unit test: it runs once per database, so it is
  proven on a copy of a production backup that still has Knowledge.

## Roadmap

**Status key:** `[x]` done · `[~]` in progress · `[ ]` not started

### Completed

- [x] The left column on a phone: a drawer, as in Odoo Knowledge (built
  24-Oct-2026).

### Future Ideas

- [ ] Create a child article from the tree (today: the child list on the page,
  or New and the parent field).
