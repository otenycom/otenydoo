---
sync_to_knowledge: false
---
# Odoo 19 Portal — Architecture & Request Lifecycle

Reference for the Odoo 19 Community `portal` addon architecture, `/my/*` HTTP routing, `CustomerPortal` hooks, page rendering, `_document_check_access()`, PDF report streaming, and controller `sudo()` discipline.

> Odoo 19 Community developer reference (anchored to `~/odoo/odoo19/addons` `file:line`).
> Companion portal references: [Access Tokens](portal-access-tokens.md) · [Security & Users](portal-security-and-users.md) · [Views & Forms](portal-views-and-forms.md) · [Controllers](portal-controllers.md) · [Branding & Interactions](portal-branding-and-interactions.md).

This section explains how the `portal` addon actually works under the hood: what it is, how `/my/*` requests are routed and authenticated, how the `CustomerPortal` controller assembles list/detail pages, how templates wrap the content, how record access is authorized via tokens, how PDF reports are streamed, and the `sudo()` discipline every portal controller follows.

All file paths are relative to `~/odoo/odoo19` (Community). Every claim below was verified against the on-disk Odoo 19 source.

---

### 1. What the `portal` addon IS and is NOT

The `portal` addon is the **base frontend customer self-service framework**. Its whole reason for existing is to render a customer-facing frontend (the `/my/*` pages) **without** depending on the website editor/CMS. The manifest spells this out explicitly:

```python
# addons/portal/__manifest__.py:17
'depends': ['web', 'html_editor', 'http_routing', 'mail', 'auth_signup'],
```

```text
# addons/portal/__manifest__.py:14-16 (description)
This module contains most code coming from odoo v10 website_portal. Purpose
of this module is to allow the display of a customer portal without having
a dependency towards website editing and customization capabilities.
```

So note: **`portal` depends on `http_routing` (the frontend routing layer) but NOT on `website`.** It pulls in `mail` (for chatter on portal records), `auth_signup` (so customers can register), and `html_editor`. There is no `website` dependency — that is the entire design intent.

#### Three distinct Odoo frontends

| Frontend | Routing base | Auth model | Asset bundle | Editor? |
|---|---|---|---|---|
| **Backend webclient** (`/odoo`, `/web`) | base `ir.http` | `auth="user"`, internal users | `web.assets_backend` | OWL SPA, no CMS |
| **Portal** (`/my/*`) | `http_routing` (`website=True` routes) | `auth="user"` or `auth="public"` + access tokens | `web.assets_frontend` | server-rendered QWeb, **no** website editor |
| **Website** (`/`, CMS pages) | `http_routing` + `website` addon | public/portal/user | `web.assets_frontend` + website builder | full drag-and-drop CMS |

Portal and Website share the *frontend* HTTP layer (`http_routing`, the `website=True` flag, `web.assets_frontend`, `web.frontend_layout`). The difference is that Website adds the page builder, `website.page` records, multi-website, themes, etc. Portal works on a plain `web` + `http_routing` install. When `website` is installed it *enhances* portal pages — the `oe_structure` divs in `portal.portal_my_home` (`addons/portal/views/portal_templates.xml:208,233`) and the `website.assets_inside_builder_iframe` asset entry in the portal manifest (`addons/portal/__manifest__.py:112`) are the integration seams — but portal does not require it.

---

### 2. Frontend HTTP routing: how `/my/*` is dispatched

#### The `website=True` flag on `@route`

Every portal route declares `website=True`. That single flag is what flips a request from "backend" to "frontend" handling. In the `_match` override of `http_routing`, the matched rule's routing dict is inspected and the request is tagged:

```python
# addons/http_routing/models/ir_http.py:373-378
rule, args = super()._match(path)
routing = rule.endpoint.routing
request.is_frontend = routing.get('website', False)
request.is_frontend_multilang = request.is_frontend and routing.get('multilang', routing['type'] == 'http')
if not request.is_frontend:
    return rule, args
```

`request.is_frontend` drives three things downstream:

1. **Language handling** — `_match` (the 9-case method whose docstring at `addons/http_routing/models/ir_http.py:323-365` enumerates each case) injects/strips the lang prefix in the URL (`/fr/my/invoices` ↔ `/my/invoices`), sets `request.lang`, and emits 301 redirects so the URL canonicalizes. Portal URLs are therefore multilang by default (`is_frontend_multilang` is `True` for `type='http'` website routes).

2. **`_frontend_pre_dispatch`** sets the context lang and the `frontend_lang` cookie (called from `_pre_dispatch` at `addons/http_routing/models/ir_http.py:486-487`):

```python
# addons/http_routing/models/ir_http.py:514-518
@classmethod
def _frontend_pre_dispatch(cls):
    request.update_context(lang=request.lang.code)
    if request.cookies.get('frontend_lang') != request.lang.code:
        request.future_response.set_cookie('frontend_lang', request.lang.code)
```

3. **Error rendering** — frontend errors are rendered as nice HTML 404/4xx/500 pages via the `http_routing.<code>` / `http_routing.4xx` templates. The dispatch happens in `_get_error_html` / `_handle_error`:

```python
# addons/http_routing/models/ir_http.py:560-567
@classmethod
def _get_error_html(cls, env, code, values):
    try:
        return code, env['ir.ui.view']._render_template('http_routing.%s' % code, values)
    except MissingError:
        if str(code)[0] == '4':
            return code, env['ir.ui.view']._render_template('http_routing.4xx', values)
        raise
```

`_handle_error` (`addons/http_routing/models/ir_http.py:569-581`) only takes over when `request.is_frontend` is truthy, so backend requests still get the JSON/standard error path.

The `portal/models/ir_http.py` override itself is tiny — it only registers `portal` as a translatable frontend module and injects tour info into the frontend session:

```python
# addons/portal/models/ir_http.py:10-22
@classmethod
def _get_translation_frontend_modules_name(cls):
    mods = super()._get_translation_frontend_modules_name()
    return mods + ['portal']

@api.model
def get_frontend_session_info(self):
    result = super().get_frontend_session_info()
    if request.session.uid:
        result["tour_enabled"] = self.env.user.tour_enabled
        if self.env.user.tour_enabled:
            result["current_tour"] = self.env["web_tour.tour"].get_current_tour()
    return result
```

#### `auth='public'` vs `auth='user'` and what `request.env.user` is

The `auth` flag on `@route` is resolved by `_authenticate` → `_authenticate_explicit` → `_auth_method_<auth>` in base `ir.http`:

```python
# odoo/addons/base/models/ir_http.py:254-268
@classmethod
def _auth_method_user(cls):
    if request.env.uid in [None] + cls._get_public_users():
        raise http.SessionExpiredException("Session expired")

@classmethod
def _auth_method_none(cls):
    request.env = api.Environment(request.env.cr, None, request.env.context)
    request.env.transaction.default_env = request.env

@classmethod
def _auth_method_public(cls):
    if request.env.uid is None:
        public_user = request.env.ref('base.public_user')
        request.update_env(user=public_user.id)
```

| `auth=` | If not logged in | `request.env.user` | Typical use |
|---|---|---|---|
| `'user'` | raises `SessionExpiredException` → redirect to `/web/login` | the **logged-in portal user** (a real `res.users`) | list pages (`/my/invoices`), `/my/home`, `/my/account` |
| `'public'` | allowed; falls back to `base.public_user` | the **public user** when anonymous, or the real user when logged in | record **detail** pages opened from email links (`/my/invoices/<id>?access_token=…`) |

This is the key asymmetry: **list pages are `auth="user"`** (you must be logged in to browse your own documents), but **detail pages are `auth="public"`** so an anonymous recipient of a shared link with a valid `access_token` can view a single record without an account. See `addons/account/controllers/portal.py:84` (`auth="user"` for the invoice list) vs `:153` (`auth="public"` for the invoice detail).

---

### 3. The `CustomerPortal` controller

Defined at `addons/portal/controllers/portal.py:142`. It is a plain `http.Controller` (imported as `Controller`, not a model). Business addons (`account`, `sale`, `project`, `purchase`, `hr_timesheet`…) **subclass `CustomerPortal`** and override its hook methods to inject their own counts, dashboard cards, list pages, and detail pages.

```python
# addons/portal/controllers/portal.py:142-144
class CustomerPortal(Controller):

    _items_per_page = 80
```

#### Two layout-value hooks

```python
# addons/portal/controllers/portal.py:146-173
def _prepare_portal_layout_values(self):
    """Values for /my/* templates rendering.  Does not include the record counts."""
    # get customer sales rep
    sales_user_sudo = request.env['res.users']
    partner_sudo = request.env.user.partner_id
    if partner_sudo.user_id and not partner_sudo.user_id._is_public():
        sales_user_sudo = partner_sudo.user_id
    else:
        fallback_sales_user = partner_sudo.commercial_partner_id.user_id
        if fallback_sales_user and not fallback_sales_user._is_public():
            sales_user_sudo = fallback_sales_user
    return {'sales_user': sales_user_sudo, 'page_name': 'home'}

def _prepare_home_portal_values(self, counters):
    """Values for /my & /my/home routes; includes the record count for the badges."""
    return {}
```

- `_prepare_portal_layout_values()` returns the common values every `/my/*` template needs (the customer's sales rep, a default `page_name`). Subclasses call it via `super()` at the top of each route.
- `_prepare_home_portal_values(counters)` is the **dashboard-badge count hook**. `counters` is the list of badge names the page wants counted. Each business module overrides it and only computes the counts it was asked for. Example from account:

```python
# addons/account/controllers/portal.py:19-31
def _prepare_home_portal_values(self, counters):
    values = super()._prepare_home_portal_values(counters)
    if 'overdue_invoice_count' in counters:
        values['overdue_invoice_count'] = self._get_overdue_invoice_count()
    if 'invoice_count' in counters:
        invoice_count = request.env['account.move'].search_count(self._get_invoices_domain('out'), limit=1) \
            if request.env['account.move'].has_access('read') else 0
        values['invoice_count'] = invoice_count
    if 'bill_count' in counters:
        ...
    return values
```

#### The `/my` and `/my/home` routes

```python
# addons/portal/controllers/portal.py:184-188
@route(['/my', '/my/home'], type='http', auth="user", website=True, list_as_website_content=_lt("User Dashboard"))
def home(self, **kw):
    values = self._prepare_portal_layout_values()
    values.update(self._prepare_home_portal_values([]))
    return request.render("portal.portal_my_home", values)
```

Note `/my/home` is rendered with an **empty** counters list (`[]`). The actual counts are loaded lazily by JavaScript after page load (next subsection). `list_as_website_content` is a v19 route flag (consumed by the website module — see `addons/website/models/website_technical_page.py:33` and `addons/website/controllers/main.py:344`) that lets the website "select content" UI list this route as selectable page content.

#### `/my/counters` — the lazy-count jsonrpc route

```python
# addons/portal/controllers/portal.py:175-182
@route(['/my/counters'], type='jsonrpc', auth="user", website=True, readonly=True)
def counters(self, counters, **kw):
    cache = request.session.get('portal_counters', {}).copy()
    res = self._prepare_home_portal_values(counters)
    cache.update({k: bool(v) for k, v in res.items() if k.endswith('_count')})
    if cache != request.session.get('portal_counters'):
        request.session['portal_counters'] = cache
    return res
```

**v19 idiom flag:** this route is `type='jsonrpc'` (in Odoo ≤16 it was `type='json'`; portal uses `jsonrpc` everywhere now). The home page renders the dashboard cards hidden, then a public interaction component RPCs `/my/counters` in batches (max 3 RPCs, ~5 counters each) to fill in the numbers and reveal non-zero cards:

```javascript
// addons/portal/static/src/interactions/portal_home_counters.js:21-51
async updateCounters() {
    const needed = Object.values(this.el.querySelectorAll("[data-placeholder_count]"))
        .map((documentsCounterEl) => documentsCounterEl.dataset["placeholder_count"]);
    const numberRpc = Math.min(Math.ceil(needed.length / 5), 3); // max 3 rpc, up to 5 counters by rpc
    const counterByRpc = Math.ceil(needed.length / numberRpc);
    const countersAlwaysDisplayed = this.getCountersAlwaysDisplayed();
    const proms = [...Array(Math.min(numberRpc, needed.length)).keys()].map(async (i) => {
        const documentsCountersData = await rpc("/my/counters", {
            counters: needed.slice(i * counterByRpc, (i + 1) * counterByRpc),
        });
        Object.keys(documentsCountersData).forEach((counterName) => {
            const documentsCounterEl = this.el.querySelector(`[data-placeholder_count='${counterName}']`);
            documentsCounterEl.textContent = documentsCountersData[counterName];
            if (documentsCountersData[counterName] !== 0 || countersAlwaysDisplayed.includes(counterName)) {
                documentsCounterEl.closest(".o_portal_index_card").classList.remove("d-none");
            }
        });
        return documentsCountersData;
    });
    return Promise.all(proms).then(() => this.el.querySelector(".o_portal_doc_spinner").remove());
}
```

The interaction's `static selector = ".o_portal_my_home"` and it runs in `willStart()` (`portal_home_counters.js:6,8`). The boolean snapshot in `request.session['portal_counters']` lets the *next* server-rendered page show a card immediately (without waiting for the RPC) if it was non-zero last time — see the `force_show` logic in `portal.portal_docs_entry` (`addons/portal/views/portal_templates.xml:238`):

```xml
<!-- addons/portal/views/portal_templates.xml:238 -->
<t t-set="force_show" t-value="placeholder_count and request.session.get('portal_counters', {}).get(placeholder_count) and not show_count"/>
```

#### `readonly=True` routes

Several portal routes pass `readonly=True` (e.g. `/my/counters` at line 175, `/my/addresses` at line 219). This is a v19 performance flag telling the HTTP layer the request only reads — it can be served on a **read-only cursor / DB replica**, avoiding write locks. The framework opens a read-only cursor for these routes (`odoo/http.py:2276`, `2294-2298`). Use it on any GET/list route that performs no writes. Routes that may write (token creation, form submits) must **not** set it.

#### The pager helpers

Three module-level helpers (not methods) power list pagination and detail prev/next:

**`pager(url, total, page=1, step=30, scope=5, url_args=None)`** — `addons/portal/controllers/portal.py:22-93`. Computes the page list (with ellipses for SEO), offset, and per-page URLs, returning a dict consumed by the `portal.pager` template. (Note the default `step=30`; `CustomerPortal._items_per_page` is `80`, and business controllers pass their own `step` explicitly.) Business controllers import it aliased:

```python
# addons/account/controllers/portal.py:14
from odoo.addons.portal.controllers.portal import pager as portal_pager
```

**`get_records_pager(ids, current)`** — `addons/portal/controllers/portal.py:96-121`. Builds the prev/next record URLs for a detail page from a list of `ids` (the "session history" of the last browsed list) and the `current` record. It prefers `access_url` (appending `?access_token=…` via `_portal_ensure_token()`) over `website_url`:

```python
# addons/portal/controllers/portal.py:96-104
def get_records_pager(ids, current):
    if current.id in ids and (hasattr(current, 'website_url') or hasattr(current, 'access_url')):
        attr_name = 'access_url' if hasattr(current, 'access_url') else 'website_url'
        idx = ids.index(current.id)
        prev_record = idx != 0 and current.browse(ids[idx - 1])
        next_record = idx < len(ids) - 1 and current.browse(ids[idx + 1])
        if prev_record and prev_record[attr_name] and attr_name == "access_url":
            prev_url = '%s?access_token=%s' % (prev_record[attr_name], prev_record._portal_ensure_token())
        ...
```

**`_build_url_w_params(url_string, query_params, remove_duplicates=True)`** — `addons/portal/controllers/portal.py:124-139`. Merges/overrides query params on an existing URL (e.g. add a `&error=` or `&sortby=` without duplicating existing keys).

---

### 4. The page-rendering pipeline & template wrapping

A portal controller always ends with `return request.render('module.template', values)` (or `request.make_response(...)` for binary/report streams). The template chain for a normal portal page is:

```
web.layout
  └─ web.frontend_layout                  (adds <head>, assets_frontend, header/footer scaffold)
       └─ portal.frontend_layout          (inherits web.frontend_layout: portal navbar + sign-in/user dropdown, RTL dir)
            └─ portal.portal_layout        (breadcrumbs + record pager + #wrap content area)
                 └─ <your page template, e.g. account.portal_my_invoices>
```

- `portal.frontend_layout` (xmlid `portal.frontend_layout`, template id `frontend_layout`) *inherits* `web.frontend_layout` and **replaces** the bare header logo (`//div[@id='wrapwrap']/header/img`) with a navbar carrying `portal.placeholder_user_sign_in` + `portal.user_dropdown`; it also adds RTL `dir`/`o_rtl` handling and the `o_portal` class (`addons/portal/views/portal_templates.xml:3-64`). The footer language selector is added by a *separate* inheriting template, `portal.footer_language_selector` (`portal_templates.xml:67-73`).
- `portal.portal_layout` (`addons/portal/views/portal_templates.xml:144-186`) is the wrapper your page `t-call`s. It sets `is_portal=True`, renders breadcrumbs and the record pager, then drops your content into `#wrap`:

```xml
<!-- addons/portal/views/portal_templates.xml:144-154 -->
<template id="portal_layout" name="Portal Layout">
    <t t-call="portal.frontend_layout">
        <t t-set="is_portal" t-value="True"/>
        <div t-if="not no_breadcrumbs and not my_details and not breadcrumbs_searchbar" class="o_portal container mt-3">
            <div class="d-flex justify-content-between align-items-center flex-wrap">
                <t t-call="portal.portal_breadcrumbs"/>
                <t t-if="prev_record or next_record" t-call='portal.record_pager'/>
            </div>
        </div>
        <div id="wrap" class='o_portal_wrap'>
            ...
```

#### Breadcrumbs

`portal.portal_breadcrumbs` (`addons/portal/views/portal_templates.xml:124-133`) is driven by the `page_name` value you set in your controller. It shows a home icon linking to `/my/home` plus a trail keyed off `page_name`:

```xml
<!-- addons/portal/views/portal_templates.xml:124-132 -->
<ol t-if="page_name != 'home'" class="o_portal_submenu breadcrumb mb-0 flex-grow-1 px-0">
    <li class="breadcrumb-item ms-1"><a href="/my/home" aria-label="Home" title="Home"><i class="fa fa-home"/></a></li>
    <li t-if="page_name == 'my_addresses'" class="breadcrumb-item">Addresses</li>
    ...
</ol>
```

The base portal template only knows the `my_addresses` / `address_form` / `my_details` crumbs; business modules **extend** this template (via `xpath`) to add their own. Setting `page_name` in the values dict is therefore the breadcrumb contract — e.g. account sets `'page_name': 'invoice'` (`addons/account/controllers/portal.py:47, 136`).

#### List-page support templates

- **`portal.portal_searchbar`** (`addons/portal/views/portal_templates.xml:311`) — the Sort By / Filter By / Group By search navbar, driven by `searchbar_sortings`, `searchbar_filters`, `searchbar_groupby`, `sortby`, `filterby`, `default_url`. Uses `keep_query('*', sortby=...)` (line 335) / `keep_query('*', filterby=...)` (line 351) so changing one criterion preserves the others.
- **`portal.portal_table`** (`addons/portal/views/portal_templates.xml:264-273`) — a styled `<table>` wrapper that auto-appends `portal.pager` if a `pager` value is present (lines 270-271).
- **`portal.pager`** (`addons/portal/views/portal_templates.xml:621`) — renders the dict from `pager()`.

The canonical list-route shape (from account) shows how these compose: build values → build `pager` → fetch the page slice → **save the id list to session history** → render.

```python
# addons/account/controllers/portal.py:84-99
@http.route(['/my/invoices', '/my/invoices/page/<int:page>'], type='http', auth="user", website=True)
def portal_my_invoices(self, page=1, date_begin=None, date_end=None, sortby=None, filterby=None, **kw):
    values = self._prepare_my_invoices_values(page, date_begin, date_end, sortby, filterby)
    # pager
    pager = portal_pager(**values['pager'])
    # content according to pager and archive selected
    invoices = values['invoices'](pager['offset'])
    request.session['my_invoices_history'] = [i['invoice'].id for i in invoices][:100]
    values.update({'invoices': invoices, 'pager': pager})
    return request.render("account.portal_my_invoices", values)
```

Note the v19 pattern where `values['invoices']` is a **lambda** that takes the pager offset (`addons/account/controllers/portal.py:126`) — the search is only executed once the offset is known, and is short-circuited with `has_access('read')` checks. The `[:100]` slice cap on the session history bounds the prev/next pager.

---

### 5. `_document_check_access()` — authorizing a single record

Every detail route funnels record access through one method. It is the **security choke point** for portal record pages:

```python
# addons/portal/controllers/portal.py:961-980
def _document_check_access(self, model_name, document_id, access_token=None):
    """Check if current user is allowed to access the specified record.
    :return: expected record, SUDOED, with SUPERUSER context
    :raise MissingError: record not found in database, might have been deleted
    :raise AccessError: current user isn't allowed to read requested document (and no valid token was given)
    """
    document = request.env[model_name].browse([document_id])
    document_sudo = document.with_user(SUPERUSER_ID).exists()
    if not document_sudo:
        raise MissingError(_("This document does not exist."))
    try:
        document.check_access('read')
    except AccessError:
        if not access_token or not document_sudo.access_token or not consteq(document_sudo.access_token, access_token):
            raise
    return document_sudo
```

The logic, step by step:

1. Browse the record **as superuser** (`with_user(SUPERUSER_ID)`) and `.exists()` — if gone, raise `MissingError` (handled as a redirect by callers).
2. Try `document.check_access('read')` **as the real user** (not sudo). If the logged-in user genuinely has ORM read rights, we're done.
3. If that `AccessError` fires (anonymous/public user, or a user without rights), fall back to the **access token**: the supplied `access_token` must exist and match `document_sudo.access_token` using `consteq` (a **constant-time comparison** — `from odoo.tools import ..., consteq, ...` at `addons/portal/controllers/portal.py:13` — to prevent timing attacks).
4. Either way the method returns the **sudoed** record. The access decision is made *here*; everything after operates in sudo (see §7).

The standard caller pattern wraps it and redirects on failure:

```python
# addons/account/controllers/portal.py:154-158
def portal_my_invoice_detail(self, invoice_id, access_token=None, report_type=None, download=False, **kw):
    try:
        invoice_sudo = self._document_check_access('account.move', invoice_id, access_token)
    except (AccessError, MissingError):
        return request.redirect('/my')
```

Tokens are minted lazily by `portal.mixin._portal_ensure_token()` and embedded in URLs by `get_portal_url()` / `_get_share_url()`:

```python
# addons/portal/models/portal_mixin.py:29-34
def _portal_ensure_token(self):
    """ Get the current record access token """
    if not self.access_token:
        # we use a `write` to force the cache clearing otherwise `return self.access_token` will return False
        self.sudo().write({'access_token': str(uuid.uuid4())})
    return self.access_token
```

```python
# addons/portal/models/portal_mixin.py:127-134
url = self.access_url + '%s?access_token=%s%s%s%s%s' % (
    suffix if suffix else '',
    self._portal_ensure_token(),
    '&report_type=%s' % report_type if report_type else '',
    '&download=true' if download else '', ...)
```

So `portal.mixin` provides the `access_url` field (`compute='_compute_access_url'`, defined line 13-15, computed at line 25) and the `access_token` field (line 16) that `_document_check_access` and `get_records_pager` rely on. Any model whose records appear on the portal inherits `portal.mixin`.

#### `_get_page_view_values()` — chatter + prev/next for the detail page

```python
# addons/portal/controllers/portal.py:982-1017
def _get_page_view_values(self, document, access_token, values, session_history, no_breadcrumbs, **kwargs):
    values['object'] = document
    if access_token:
        # force breadcrumbs even with access_token to `invite` users to register if they click on it
        values['no_breadcrumbs'] = no_breadcrumbs
        values['access_token'] = access_token
        values['token'] = access_token  # for portal chatter
    if kwargs.get('error'):   values['error'] = kwargs['error']
    if kwargs.get('warning'): values['warning'] = kwargs['warning']
    if kwargs.get('success'): values['success'] = kwargs['success']
    # Email token for posting messages in portal view with identified author
    if kwargs.get('pid'):     values['pid'] = kwargs['pid']
    if kwargs.get('hash'):    values['hash'] = kwargs['hash']
    history = request.session.get(session_history, [])
    values.update(get_records_pager(history, document))
    return values
```

The `session_history` argument is the **key name** of the session list saved by the corresponding list route. account passes `'my_invoices_history'` (via `_invoice_get_page_view_values` at `addons/account/controllers/portal.py:50`), which matches the `request.session['my_invoices_history'] = [...]` written in `portal_my_invoices` (line 93). That is the full mechanism behind the **prev/next arrows** on a detail page: the list route records the ordered ids in the session, the detail route reads them back and `get_records_pager` computes the neighbouring record URLs. The `pid`/`hash` pair lets an emailed link identify the chatter author without a login (the `hash` is a signed `pid`, produced by `_sign_token`, used in `portal_mixin._get_share_url` line 63).

The prev/next links render via `portal.record_pager` (`addons/portal/views/portal_templates.xml:612-620`), shown by `portal.portal_layout` only when `prev_record or next_record` is set.

---

### 6. `_show_report()` / `_get_http_headers()` — streaming PDFs

Portal detail routes accept `report_type` and `download` query params (set by `get_portal_url(report_type='pdf', download=True)`) and stream the QWeb report directly:

```python
# addons/portal/controllers/portal.py:1019-1043
def _show_report(self, model, report_type, report_ref, download=False):
    if report_type not in ('html', 'pdf', 'text'):
        raise UserError(_("Invalid report type: %s", report_type))
    ReportAction = request.env['ir.actions.report'].sudo()
    if hasattr(model, 'company_id'):
        if len(model.company_id) > 1:
            raise UserError(_('Multi company reports are not supported.'))
        ReportAction = ReportAction.with_company(model.company_id)
    method_name = '_render_qweb_%s' % (report_type)
    report = getattr(ReportAction, method_name)(report_ref, list(model.ids), data={'report_type': report_type})[0]
    headers = self._get_http_headers(model, report_type, report, download)
    return request.make_response(report, headers=list(headers.items()))

def _get_http_headers(self, model, report_type, report, download):
    headers = {
        'Content-Type': 'application/pdf' if report_type == 'pdf' else 'text/html',
        'Content-Length': len(report),
    }
    if report_type == 'pdf':
        filename = "%s.pdf" % (re.sub(r'\W+', '_', model._get_report_base_filename()))
        headers['Content-Disposition'] = content_disposition(filename, disposition_type='attachment' if download else 'inline')
    return headers
```

Key points:

- The report action is taken **`.sudo()`** — the access decision already happened in `_document_check_access`, so we render the official report with full rights, scoped to the record's company via `with_company`.
- `_render_qweb_<report_type>` is called dynamically (`_render_qweb_pdf` / `_render_qweb_html` / `_render_qweb_text`), and `[0]` selects the rendered bytes from the `(content, content_type)` tuple.
- `Content-Disposition` toggles `attachment` (download) vs `inline` (view in browser) based on the `download` flag. The filename is sanitized with `re.sub(r'\W+', '_', ...)`.

The caller selects the report template per record and may special-case official attachments (account downloads the stored legal PDF or zips multiple), then delegates to `_show_report`:

```python
# addons/account/controllers/portal.py:172-182
elif report_type in ('html', 'pdf', 'text'):
    has_generated_invoice = bool(invoice_sudo.invoice_pdf_report_id)
    request.update_context(proforma_invoice=not has_generated_invoice)
    ...
    pdf_report_name = invoice_sudo.partner_id.invoice_template_pdf_report_id.report_name or 'account.account_invoices'
    return self._show_report(model=invoice_sudo, report_type=report_type, report_ref=pdf_report_name, download=download)
```

(For a posted invoice with `report_type == 'pdf' and download`, account first tries the official stored legal document(s) via `_get_invoice_legal_documents_all` and may return a zip, before falling through to `_show_report` — `addons/account/controllers/portal.py:160-170`.)

---

### 7. `sudo()` discipline — the canonical pattern

The portal security model is: **check access as the real user (or via token), then operate in sudo.** Public/portal users do not have ORM record rules granting them broad read access, so almost all portal record work is done sudo *after* the gate. The convention is even encoded in variable names — sudoed records are suffixed `_sudo`.

Canonical detail-route flow:

```python
# 1. AUTHORIZE — real user rights OR a valid access_token. Returns the record SUDOED.
invoice_sudo = self._document_check_access('account.move', invoice_id, access_token)   # portal.py:961

# 2. OPERATE in sudo — read fields, render report, build chatter values, etc.
values = self._invoice_get_page_view_values(invoice_sudo, access_token, **kw)          # account/portal.py:42
return request.render("account.portal_invoice_page", values)
```

For list routes the same discipline appears via `has_access('read')` short-circuits (only query if the *real* user can read the model) and `request.env.user.partner_id` (note the comment at `addons/portal/controllers/portal.py:222`: "env.user is always sudoed"). Reports and token writes are explicitly `.sudo()` (`ir.actions.report` at line 1023; `access_token` write in `_portal_ensure_token` at `portal_mixin.py:33`).

**Why this matters / rules to follow when building a portal feature:**

1. Never trust the URL id alone — always route record access through `_document_check_access` (or an equivalent `check_access('read')` + `consteq(access_token)` gate).
2. Use `consteq` for token comparison, never `==` (timing-attack safety).
3. Operate on the returned `_sudo` recordset *only after* the gate; don't sudo *before* authorizing.
4. Filter list queries by the current partner (`request.env.user.partner_id` / its `commercial_partner_id` / `child_of`) so a logged-in portal user only sees their own documents — sudo bypasses record rules, so the domain is your access boundary on list pages.
5. Use `auth="user"` for list/dashboard pages and `auth="public"` for token-shareable detail pages.

---

### Key files

| File | Purpose | Anchors |
|---|---|---|
| `addons/portal/__manifest__.py` | Portal addon definition — deps (web, html_editor, http_routing, mail, auth_signup), assets; states portal works without website; `website.assets_inside_builder_iframe` seam | description 14-16, `depends` 17, assets seam 112 |
| `addons/portal/controllers/portal.py` | `CustomerPortal` controller + pager helpers; access gate; report streaming | `pager` 22-93, `get_records_pager` 96-121, `_build_url_w_params` 124-139, class 142-144, layout hooks 146-173, `/my/counters` 175-182, `/my/home` 184-188, `/my/addresses` 219-222, `_document_check_access` 961-980, `_get_page_view_values` 982-1017, `_show_report`/`_get_http_headers` 1019-1043 |
| `addons/portal/models/ir_http.py` | Portal frontend `ir.http` override (translations, tour session info) | 10-22 |
| `addons/http_routing/models/ir_http.py` | Frontend routing: `website=True` → `is_frontend`, multilang `_match`, `_pre_dispatch`/`_frontend_pre_dispatch`, frontend error rendering | `_match` docstring 323-365 / body 372-378, `_pre_dispatch` 482-512, `_frontend_pre_dispatch` 514-518, `_get_error_html` 560-567, `_handle_error` 569-581 |
| `odoo/addons/base/models/ir_http.py` | `_auth_method_user` / `_auth_method_none` / `_auth_method_public` / `_authenticate` | `_get_public_users` 208-209, auth methods 254-268, `_authenticate` 270-273 |
| `addons/portal/models/portal_mixin.py` | `portal.mixin`: `access_url`, `access_token`, `_portal_ensure_token`, `_get_share_url`, `get_portal_url` | fields 13-16, `_compute_access_url` 25-27, `_portal_ensure_token` 29-34, `_get_share_url` 36-67, `get_portal_url` 116-135 |
| `addons/portal/views/portal_templates.xml` | Layout chain: `frontend_layout`, `portal_layout`, breadcrumbs, searchbar, table, pager, record_pager, home dashboard, docs entry | `frontend_layout` 3-64, `portal_breadcrumbs` 124-133, `portal_layout` 144-186, `portal_my_home` 204-235, `portal_docs_entry` 237-256 (`force_show` 238), `portal_table` 264-273, `portal_searchbar` 311+, `record_pager` 612-620, `pager` 621+ |
| `addons/portal/static/src/interactions/portal_home_counters.js` | JS public Interaction that lazy-loads dashboard counts via batched `/my/counters` RPCs | selector/willStart 6-10, `updateCounters` 21-51 |
| `addons/account/controllers/portal.py` | Canonical business subclass — counts hook, list route w/ pager + session_history, public detail route w/ token + report | imports 13-14, counts 19-31, page-view values 42-50, list 84-99, lambda values ~126, detail 153-185 |
| `odoo/http.py` | `readonly=True` route flag → read-only cursor selection | merge logic 974-984, cursor selection 2276 / 2294-2298 |
