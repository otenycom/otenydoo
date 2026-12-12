---
sync_to_knowledge: false
---
# Odoo 19 Portal — Developing Portal Controllers

Reference for building Odoo 19 `CustomerPortal` features: `/my` dashboard cards, list and detail routes, searchbars, pagers, `/my/counters` jsonrpc counts, error handling, and an end-to-end addon recipe.

> Odoo 19 Community developer reference (anchored to `~/odoo/odoo19/addons` `file:line`).
> Companion portal references: [Architecture](portal-architecture.md) · [Access Tokens](portal-access-tokens.md) · [Security & Users](portal-security-and-users.md) · [Views & Forms](portal-views-and-forms.md) · [Branding & Interactions](portal-branding-and-interactions.md).

This is a build guide for adding a customer-facing portal feature: a "My Account" dashboard card, a paginated list page with searchbar/filters/sorting, and a detail page with access-token protection. All patterns below are taken from Odoo 19 community source (`addons/portal`, `addons/sale`, `addons/project`, `addons/account`).

The base class for everything is `CustomerPortal` in `addons/portal/controllers/portal.py:142` (it subclasses `odoo.http.Controller`). Your addon subclasses it and re-decorates the routes you add. Key class constant: `_items_per_page = 80` (`portal.py:144`) — the default page size.

> **Version-19 idioms baked into these examples:** the lazy-counter route uses `type='jsonrpc'` (the old `type='json'` is a deprecated alias as of 19.0 — `@route` emits a `DeprecationWarning` and rewrites it to `'jsonrpc'`, see `odoo/http.py:813`); domains are built with `odoo.fields.Domain` (e.g. `Domain.AND`, `Domain.TRUE`, `Domain.FALSE`, and the `&` operator) in `project`/`account`; access checks use `Model.has_access('read')` and `record.check_access('read')` (not the older `check_access_rights`/`check_access_rule`). List-style tables in templates use `<table class="o_list_table">` (see `portal.portal_table`), not `<tree>`.

---

### 1. Add a card to the "My Account" dashboard (`/my`)

The dashboard route `['/my', '/my/home']` renders `portal.portal_my_home` (`portal.py:184`). Each addon contributes (a) a **count** via `_prepare_home_portal_values(counters)` and (b) a **card** via an xpath into the home template.

#### 1a. The count — override `_prepare_home_portal_values`

The base method returns `{}` (`portal.py:166`/`:173`). You add your `<model>_count` key **only when it is requested** (the `counters` arg is the list of badges actually on the page), and guard it with `has_access('read')`. From `addons/project/controllers/portal.py:20`:

```python
def _prepare_home_portal_values(self, counters):
    values = super()._prepare_home_portal_values(counters)
    if 'project_count' in counters:
        values['project_count'] = request.env['project.project'].search_count([]) \
            if request.env['project.project'].has_access('read') else 0
    if 'task_count' in counters:
        values['task_count'] = request.env['project.task'].search_count([('project_id', '!=', False)]) \
            if request.env['project.task'].has_access('read') else 0
    return values
```

Note the `limit=1` micro-optimization used by sale when only "is there at least one?" matters, not the exact number (`sale/controllers/portal.py:26`): `SaleOrder.search_count(self._prepare_orders_domain(partner), limit=1)`.

#### 1b. The card — xpath into `portal.portal_my_home`

`portal.portal_my_home` (`addons/portal/views/portal_templates.xml:204`) declares empty category containers that light up only when an addon flips a flag (`portal_templates.xml:210-214`):

```xml
<div t-if="portal_alert_category_enable"  class="o_portal_category row g-2 mt-3" id="portal_alert_category"/>
<div t-if="portal_client_category_enable" class="o_portal_category row g-2 mt-3" id="portal_client_category"/>
<div t-if="portal_service_category_enable" class="o_portal_category row g-2 mt-3" id="portal_service_category"/>
<div t-if="portal_vendor_category_enable" class="o_portal_category row g-2 mt-3" id="portal_vendor_category"/>
<div class="o_portal_category row g-2 mt-3" id="portal_common_category"> ... </div>   <!-- always on -->
```

You inherit the template, enable the category, and call `portal.portal_docs_entry` to render the card. From `addons/project/views/project_portal_project_project_templates.xml:41` (note the template `id` is `portal_my_home`, not `portal_my_home_project`):

```xml
<template id="portal_my_home" name="Projects / Tasks"
          customize_show="True" inherit_id="portal.portal_my_home" priority="40">
    <xpath expr="//div[hasclass('o_portal_docs')]" position="before">
        <t t-set="portal_service_category_enable" t-value="True"/>
    </xpath>
    <div id="portal_service_category" position="inside">
        <t t-call="portal.portal_docs_entry">
            <t t-set="icon" t-value="'/web/static/img/folder.svg'"/>
            <t t-set="title">Projects</t>
            <t t-set="url" t-value="'/my/projects'"/>
            <t t-set="text">Follow the evolution of your projects</t>
            <t t-set="placeholder_count" t-value="'project_count'"/>
        </t>
    </div>
</template>
```

The `placeholder_count` string must equal the key you set in `_prepare_home_portal_values`. The `portal_docs_entry` template (`portal_templates.xml:237`) renders the card hidden (`d-none`, `portal_templates.xml:239`) and stamps `data-placeholder_count="project_count"` onto a span (`portal_templates.xml:247`); the count is filled in lazily by JS (see §4).

For an **alert-style** card that shows even at count 0 (e.g. sale's "Quotations to review"), set `bg_color` and `show_count=True` inside the `portal_alert_category` container (`sale/views/sale_portal_templates.xml:26-32`):

```xml
<div id="portal_alert_category" position="inside">
    <t t-call="portal.portal_docs_entry">
        <t t-set="bg_color" t-value="'alert alert-primary align-items-center'"/>
        <t t-set="placeholder_count" t-value="'quotation_count'"/>
        ...
        <t t-set="show_count" t-value="True"/>
    </t>
</div>
```

---

### 2. The standard list-page route

Convention: route is `['/my/<things>', '/my/<things>/page/<int:page>']`, `type='http'`, `auth="user"`, `website=True`. The method:

1. Reads query params: `page`, `date_begin`/`date_end`, `sortby`, `filterby`, `groupby`, `search`, `search_in`.
2. Builds a domain from the partner + filter.
3. Builds `searchbar_sortings` / `searchbar_filters` / `searchbar_groupby` / `searchbar_inputs` dicts.
4. Computes the pager with `pager()` (imported as `portal_pager`).
5. `search()`es the page slice, stores `*.ids[:100]` in `request.session` (for prev/next on the detail page).
6. `request.render(...)`.

Here is the **account invoices** list route, a clean canonical example with date filter + sort + filter (`addons/account/controllers/portal.py:84`). Account uses a deferred lambda so the recordset is fetched only after the pager offset is known:

```python
@http.route(['/my/invoices', '/my/invoices/page/<int:page>'], type='http', auth="user", website=True)
def portal_my_invoices(self, page=1, date_begin=None, date_end=None, sortby=None, filterby=None, **kw):
    values = self._prepare_my_invoices_values(page, date_begin, date_end, sortby, filterby)
    # pager
    pager = portal_pager(**values['pager'])
    # content according to pager and archive selected
    invoices = values['invoices'](pager['offset'])    # lambda deferred until offset known
    request.session['my_invoices_history'] = [i['invoice'].id for i in invoices][:100]
    values.update({'invoices': invoices, 'pager': pager})
    return request.render("account.portal_my_invoices", values)
```

…and the values builder it delegates to (`account/controllers/portal.py:101`), which shows the full searchbar + pager dict assembly:

```python
def _prepare_my_invoices_values(self, page, date_begin, date_end, sortby, filterby, domain=None, url="/my/invoices"):
    values = self._prepare_portal_layout_values()
    AccountInvoice = request.env['account.move']
    domain = Domain(domain or Domain.TRUE) & self._get_invoices_domain()

    searchbar_sortings = self._get_account_searchbar_sortings()
    if not sortby:
        sortby = 'date'
    order = searchbar_sortings[sortby]['order']

    searchbar_filters = self._get_account_searchbar_filters()
    if not filterby:
        filterby = 'all'
    domain += searchbar_filters[filterby]['domain']

    if date_begin and date_end:
        domain += [('create_date', '>', date_begin), ('create_date', '<=', date_end)]

    values.update({
        'date': date_begin,
        # lambda: get the invoice recordset once the pager offset is known
        'invoices': lambda pager_offset: ([
            invoice._get_invoice_portal_extra_values()
            for invoice in AccountInvoice.search(domain, order=order,
                            limit=self._items_per_page, offset=pager_offset)
        ] if AccountInvoice.has_access('read') else AccountInvoice),
        'page_name': 'invoice',
        'pager': {
            "url": url,
            "url_args": {'date_begin': date_begin, 'date_end': date_end, 'sortby': sortby, 'filterby': filterby},
            "total": AccountInvoice.search_count(domain) if AccountInvoice.has_access('read') else 0,
            "page": page,
            "step": self._items_per_page,
        },
        'default_url': url,
        'searchbar_sortings': searchbar_sortings,
        'sortby': sortby,
        'searchbar_filters': OrderedDict(sorted(searchbar_filters.items())),
        'filterby': filterby,
        'overdue_invoice_count': self._get_overdue_invoice_count(),
    })
    return values
```

> Account works with a list of dicts (`invoice._get_invoice_portal_extra_values()`), which is why the session history is built as `[i['invoice'].id for i in invoices]`. Sale, by contrast, works with a plain recordset and stores `values['orders'].ids[:100]` directly (`sale/controllers/portal.py:115`).

#### The four searchbar dicts

| Values key | Shape (real source) | Used by template to… |
|---|---|---|
| `searchbar_sortings` | `{'date': {'label': _('Date'), 'order': 'invoice_date desc'}, ...}` (`account/controllers/portal.py:68`) | render "Sort By" dropdown; `order` is passed to `search()` |
| `searchbar_filters` | `{'all': {'label': _('All'), 'domain': []}, 'overdue_invoices': {'label': ..., 'domain': [...]}, ...}` (`account/controllers/portal.py:76`) | render "Filter By" dropdown; `domain` ANDed into search |
| `searchbar_groupby` | `{'none': {'label': _('None'), 'sequence': 10}, 'stage_id': {'label': _('Stage'), 'sequence': 20}, ...}` (`project/controllers/portal.py:316`) | render "Group By" dropdown; key is the field to group on |
| `searchbar_inputs` | `{'name': {'input': 'name', 'label': _('Search ... Tasks ...'), 'sequence': 10}, ...}` (`project/controllers/portal.py:330`) | render the free-text search box with a field selector (`search_in`) |

The search-domain dispatcher that turns `search_in` + `search` into a domain lives in `project/controllers/portal.py:350` (`_task_get_search_domain`); note it returns `Domain.FALSE` for no-match cases.

The template `portal.portal_searchbar` (`portal_templates.xml:311`) consumes all four. Each dropdown link is built with `keep_query('*', ...)` (preserves other query params). Importantly, **only the sortings dropdown** hangs the query off `request.httprequest.path` (`portal_templates.xml:335`), while **both filterby and groupby** hang it off `default_url` to reset back to the first page (`portal_templates.xml:351`, `:367`). The free-text search is a `<form>` whose `<input name="search">` submits the query; the active field is selected via anchor links built from `input_value['input']` rather than a separate posted param (`portal_templates.xml:377-393`).

The **groupby** flow (project, `portal.py:414`) maps `groupby='none'` to no grouping (`group_field = None`), special-cases `priority` to `'priority desc'`, otherwise sorts by `group_field, sortby` and uses `odoo.tools.groupby` (imported as `groupbyelem`, `portal.py:13`) to bucket the recordset into a list of recordsets that the template iterates (`portal.py:429-439`).

#### The pager

`pager(url, total, page=1, step=30, scope=5, url_args=None)` (`portal.py:22`) returns a dict with `offset`, `page_count`, and the page-link structure (`page`, `page_first`, `page_previous`, `page_next`, `page_last`, `pages`). Pattern: build the dict of args first, then `portal_pager(**values['pager'])`, then `search(..., offset=pager['offset'])`. `url_args` are the query params re-appended to every page link. (Note the base default `step=30`; portal callers override it with `self._items_per_page`, i.e. 80.)

#### `_prepare_portal_layout_values`

Always seed your values dict from `self._prepare_portal_layout_values()` (`portal.py:146`) — it adds `sales_user` (the contact's salesperson, resolved via `partner_id.user_id` / `commercial_partner_id.user_id`) and `page_name: 'home'`, needed by the shared layout/sidebar.

---

### 3. The standard detail-page route

Convention: `/my/<things>/<int:thing_id>`, **`auth="public"`** (so an unauthenticated user with a valid `access_token` link can view it), `website=True`. The skeleton (sale, `addons/sale/controllers/portal.py:125`; invoice, `account/controllers/portal.py:153`):

```python
@http.route(['/my/orders/<int:order_id>'], type='http', auth="public", website=True)
def portal_order_page(self, order_id, report_type=None, access_token=None, message=False,
                      download=False, payment_amount=None, amount_selection=None, **kw):
    try:
        order_sudo = self._document_check_access('sale.order', order_id, access_token=access_token)
    except (AccessError, MissingError):
        return request.redirect('/my')

    if report_type in ('html', 'pdf', 'text'):
        return self._show_report(model=order_sudo, report_type=report_type,
                                 report_ref='sale.action_report_saleorder', download=download)

    values = { 'sale_order': order_sudo, 'report_type': 'html', ... }
    values = self._sale_order_get_page_view_values(order_sudo, access_token, values, 'my_orders_history', **kw)
    return request.render('sale.sale_order_portal_template', values)
```

`_sale_order_get_page_view_values` is a thin wrapper that calls `self._get_page_view_values(order_sudo, access_token, values, history_session_key, False, **kwargs)` (`sale/controllers/portal.py:122`).

#### `_document_check_access` — the security gate

`portal.py:961`. This is the single most important helper. It returns the record **sudoed** (so the template can read related fields the portal user can't), but only after verifying the visitor is allowed:

```python
def _document_check_access(self, model_name, document_id, access_token=None):
    document = request.env[model_name].browse([document_id])
    document_sudo = document.with_user(SUPERUSER_ID).exists()
    if not document_sudo:
        raise MissingError(_("This document does not exist."))
    try:
        document.check_access('read')           # normal ACL/record-rule check, as the real user
    except AccessError:
        if not access_token or not document_sudo.access_token \
                or not consteq(document_sudo.access_token, access_token):
            raise                                # no/invalid token -> re-raise AccessError
    return document_sudo
```

Two-tier auth: if the logged-in user passes ACL, return the record; otherwise fall back to a **constant-time** token comparison (`consteq`, imported from `odoo.tools`, `portal.py:13`) against the record's `access_token` field. `MissingError` is raised first for non-existent records. The record must mix in `portal.mixin` to have `access_token` (`addons/portal/models/portal_mixin.py:16`); `_portal_ensure_token()` (`portal_mixin.py:29`) lazily generates a token via a forced `write`, and `get_portal_url(...)` (`portal_mixin.py:116`) builds `access_url?access_token=...` for emails/buttons.

> Some callers pass the token positionally, e.g. account: `self._document_check_access('account.move', invoice_id, access_token)` (`account/controllers/portal.py:156`).

#### `_get_page_view_values` — chatter + prev/next pager

`portal.py:982`. Call it last to enrich your values dict with chatter token, `object`, and the prev/next record navigation. Its full signature is `_get_page_view_values(self, document, access_token, values, session_history, no_breadcrumbs, **kwargs)`. It reads the `session_history` key (the `*.ids[:100]` you stored in the list route) and runs `get_records_pager` (`portal.py:96`) to compute prev/next URLs:

```python
def _get_page_view_values(self, document, access_token, values, session_history, no_breadcrumbs, **kwargs):
    values['object'] = document
    if access_token:
        values['no_breadcrumbs'] = no_breadcrumbs
        values['access_token'] = access_token
        values['token'] = access_token        # for portal chatter
    # (also forwards error/warning/success/pid/hash kwargs used by payment flows)
    ...
    history = request.session.get(session_history, [])
    values.update(get_records_pager(history, document))
    return values
```

Addons wrap it in a thin `_<model>_get_page_view_values` helper (e.g. `_invoice_get_page_view_values`, `account/controllers/portal.py:42`).

#### Serving the PDF/HTML report

`_show_report(model, report_type, report_ref, download=False)` (`portal.py:1019`) renders an `ir.actions.report` via `_render_qweb_<report_type>(...)` and returns a `request.make_response` whose headers come from `_get_http_headers` (`portal.py:1035`): `Content-Type` is `application/pdf` for PDFs else `text/html`, and PDFs get a `Content-Disposition` of `attachment` when `download` is truthy, else `inline`. Guard the detail route so `?report_type=pdf&download=true` hits it (sale `:147`, invoice `:172`). `report_type` must be one of `('html', 'pdf', 'text')` or `_show_report` raises `UserError` (`portal.py:1020`).

---

### 4. Lazy badge counts — the `/my/counters` jsonrpc route

The dashboard cards render hidden with only a `data-placeholder_count` attribute; the counts are fetched asynchronously so `/my` stays fast. The route (`portal.py:175`):

```python
@route(['/my/counters'], type='jsonrpc', auth="user", website=True, readonly=True)
def counters(self, counters, **kw):
    cache = request.session.get('portal_counters', {}).copy()
    res = self._prepare_home_portal_values(counters)
    cache.update({k: bool(v) for k, v in res.items() if k.endswith('_count')})
    if cache != request.session.get('portal_counters'):
        request.session['portal_counters'] = cache
    return res
```

It reuses the **same** `_prepare_home_portal_values` you already overrode in §1 — that is why the method is count-only and badge-gated. Note `type='jsonrpc'` (v19) and `readonly=True` (runs on the read replica). The session caches which counters are non-zero so the card can render eagerly on next load — `portal_docs_entry`'s `force_show` reads `request.session.get('portal_counters', {})` (`portal_templates.xml:238`).

The client side is a public Interaction, `addons/portal/static/src/interactions/portal_home_counters.js:5` (`static selector = ".o_portal_my_home"`). On `willStart` it collects every `[data-placeholder_count]`, batches them (max 3 RPCs, ~5 counters each), calls `rpc("/my/counters", {counters: [...]})`, writes the number into the element, and un-hides the card if the count is non-zero (`:33-44`):

```js
const documentsCountersData = await rpc("/my/counters", {
    counters: needed.slice(i * counterByRpc, (i + 1) * counterByRpc),
});
Object.keys(documentsCountersData).forEach((counterName) => {
    const documentsCounterEl = this.el.querySelector(`[data-placeholder_count='${counterName}']`);
    documentsCounterEl.textContent = documentsCountersData[counterName];
    if (documentsCountersData[counterName] !== 0 ||
        countersAlwaysDisplayed.includes(counterName)) {
        documentsCounterEl.closest(".o_portal_index_card").classList.remove("d-none");
    }
});
```

(`getCountersAlwaysDisplayed()` returns `[]` by default, `:17`; override it to keep a badge visible at count 0.) The interaction is registered in the `public.interactions` registry (`:54`).

---

### 5. Wiring a new addon's controllers + views

**`controllers/__init__.py`** — import your controller module:

```python
from . import portal
```

**`__init__.py`** (addon root) — make sure `controllers` is imported:

```python
from . import controllers
from . import models
```

**`__manifest__.py`** — depend on `portal` and register the template XML (`addons/sale/__manifest__.py:54`, `addons/project/__manifest__.py:15`/`:46`):

```python
{
    'depends': ['portal'],
    'data': [
        'views/<addon>_portal_templates.xml',   # home card + list/detail templates
    ],
    'assets': {
        # only if you ship a custom counters Interaction or portal SCSS
        'web.assets_frontend': [ '<addon>/static/src/scss/<addon>_portal.scss' ],
    },
}
```

#### `@route` decorator options that matter for portal

From `odoo/http.py:755`:

| Option | Portal usage |
|---|---|
| `type` | `'http'` for pages, `'jsonrpc'` for `/my/counters` and AJAX (`'json'` is a deprecated v19 alias → rewritten to `'jsonrpc'`, `http.py:813`) |
| `auth` | `'user'` for list pages and the dashboard; `'public'` for detail pages so `access_token` links work for non-logged visitors |
| `website` | `True` — enables website rendering context (lang, multi-website, frontend layout) |
| `readonly` | `True` for pure read endpoints (e.g. `/my/counters`) → uses the read replica. Sale's two list routes are intentionally **not** readonly because `_portal_ensure_token` writes tokens on every displayed order (`sale/controllers/portal.py:104-105`) |
| `methods` | restrict verbs, e.g. `methods=['GET']` (project sharing, `project/controllers/portal.py:163`) or `methods=['GET', 'POST']` (account journal unsubscribe, `account/controllers/portal.py:187`) |
| `csrf` | enabled by default for `http`; CSRF is not enforced for `jsonrpc`. Set `csrf=False` only for stateless POST endpoints |

**Crucial inheritance rule:** when you override a base `CustomerPortal` route in a subclass you **must re-apply `@http.route(...)`** (args may be omitted) or the route unbinds.

#### `_prepare_portal_layout_values` vs `_prepare_home_portal_values`

`_prepare_portal_layout_values` (`portal.py:146`) provides layout-level values (`sales_user`, `page_name`). `_prepare_home_portal_values` (`portal.py:166`) provides only the badge counts. The dashboard route `home` combines both (`portal.py:186-188`); a list route seeds only from `_prepare_portal_layout_values`.

---

### 6. Error handling cheatsheet

| Situation | What to do | Source |
|---|---|---|
| Visitor lacks access / bad token on a detail page | Catch `(AccessError, MissingError)` from `_document_check_access`, `return request.redirect('/my')` | `sale/controllers/portal.py:139`, `account/controllers/portal.py:157` |
| Detail page inside a `try` covering multiple ops, fundamentally invalid URL | Same catch, but `return request.not_found()` | `project/controllers/portal.py:222` |
| Helper that must raise a user-visible message instead of a raw AccessError | Re-wrap as `UserError(_( ... ))` | `portal.py:949` |
| Business precondition failed (e.g. amount too low) | `raise MissingError(_( ... ))` to abort cleanly | `sale/controllers/portal.py:145` |
| Extracting a nested error message from a dict (payment flows) | `get_error(e, path='...')` returns the leaf string or `None` | `portal.py:1045` |

Imports come from `odoo.exceptions` (`portal.py:11`): `from odoo.exceptions import AccessDenied, AccessError, MissingError, UserError, ValidationError`.

---

### 7. End-to-end recipe: add a portal list + detail for model `x.thing`

Assume `x.thing` mixes in `portal.mixin` (gives `access_token`, `access_url`, `get_portal_url()`) and has `partner_id`, `name`, `date`, `state`, `amount`.

**`controllers/portal.py`**

```python
from odoo import http, _
from odoo.exceptions import AccessError, MissingError
from odoo.fields import Domain
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager

class ThingPortal(CustomerPortal):

    # --- 1. dashboard count (reused by /my/counters) ---
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        Thing = request.env['x.thing']
        if 'thing_count' in counters:
            values['thing_count'] = Thing.search_count(self._thing_domain()) \
                if Thing.has_access('read') else 0
        return values

    def _thing_domain(self):
        partner = request.env.user.partner_id
        return [('partner_id', 'child_of', [partner.commercial_partner_id.id])]

    def _thing_searchbar_sortings(self):
        return {
            'date': {'label': _('Newest'), 'order': 'date desc'},
            'name': {'label': _('Reference'), 'order': 'name'},
        }

    def _thing_searchbar_filters(self):
        return {
            'all':  {'label': _('All'),  'domain': []},
            'open': {'label': _('Open'), 'domain': [('state', '=', 'open')]},
        }

    # --- 2. list page ---
    @http.route(['/my/things', '/my/things/page/<int:page>'], type='http',
                auth="user", website=True)
    def portal_my_things(self, page=1, date_begin=None, date_end=None,
                         sortby=None, filterby=None, **kw):
        Thing = request.env['x.thing']
        values = self._prepare_portal_layout_values()
        domain = Domain(self._thing_domain())

        sortings = self._thing_searchbar_sortings()
        sortby = sortby or 'date'
        order = sortings[sortby]['order']

        filters = self._thing_searchbar_filters()
        filterby = filterby or 'all'
        domain &= Domain(filters[filterby]['domain'])

        if date_begin and date_end:
            domain &= Domain('create_date', '>', date_begin) & Domain('create_date', '<=', date_end)

        pager = portal_pager(
            url="/my/things",
            url_args={'date_begin': date_begin, 'date_end': date_end,
                      'sortby': sortby, 'filterby': filterby},
            total=Thing.search_count(domain) if Thing.has_access('read') else 0,
            page=page, step=self._items_per_page,
        )
        things = Thing.search(domain, order=order,
                              limit=self._items_per_page, offset=pager['offset'])
        request.session['my_things_history'] = things.ids[:100]   # for prev/next on detail

        values.update({
            'things': things, 'page_name': 'thing', 'default_url': '/my/things',
            'pager': pager, 'date': date_begin,
            'searchbar_sortings': sortings, 'sortby': sortby,
            'searchbar_filters': filters, 'filterby': filterby,
        })
        return request.render("x_addon.portal_my_things", values)

    # --- 3. detail page ---
    @http.route(['/my/things/<int:thing_id>'], type='http', auth="public", website=True)
    def portal_my_thing(self, thing_id, access_token=None, report_type=None, download=False, **kw):
        try:
            thing_sudo = self._document_check_access('x.thing', thing_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        if report_type in ('html', 'pdf', 'text'):
            return self._show_report(model=thing_sudo, report_type=report_type,
                                     report_ref='x_addon.action_report_thing', download=download)

        values = {'thing': thing_sudo, 'page_name': 'thing'}
        values = self._get_page_view_values(
            thing_sudo, access_token, values, 'my_things_history', False, **kw)
        return request.render("x_addon.portal_my_thing", values)
```

**`views/x_thing_portal_templates.xml`** (home card + list; detail template omitted for brevity)

```xml
<odoo>
    <!-- dashboard card -->
    <template id="portal_my_home_thing" name="Things"
              customize_show="True" inherit_id="portal.portal_my_home" priority="50">
        <xpath expr="//div[hasclass('o_portal_docs')]" position="before">
            <t t-set="portal_client_category_enable" t-value="True"/>
        </xpath>
        <div id="portal_client_category" position="inside">
            <t t-call="portal.portal_docs_entry">
                <t t-set="title">Things</t>
                <t t-set="url" t-value="'/my/things'"/>
                <t t-set="text">Browse your things</t>
                <t t-set="placeholder_count" t-value="'thing_count'"/>
            </t>
        </div>
    </template>

    <!-- list page -->
    <template id="portal_my_things" name="My Things">
        <t t-call="portal.portal_layout">
            <t t-set="breadcrumbs_searchbar" t-value="True"/>
            <t t-call="portal.portal_searchbar">
                <t t-set="title">Things</t>
            </t>
            <div t-if="not things" class="alert alert-warning">No things yet.</div>
            <t t-if="things" t-call="portal.portal_table">
                <thead>
                    <tr class="active">
                        <th>Reference</th>
                        <th class="text-end">Date</th>
                        <th class="text-end">Amount</th>
                    </tr>
                </thead>
                <t t-foreach="things" t-as="thing">
                    <tr>
                        <td><a t-att-href="thing.get_portal_url()"><t t-out="thing.name"/></a></td>
                        <td class="text-end"><span t-field="thing.date"/></td>
                        <td class="text-end"><span t-field="thing.amount"/></td>
                    </tr>
                </t>
            </t>
        </t>
    </template>
</odoo>
```

The list-table wrapper (`portal.portal_table`, `portal_templates.xml:264`) renders the `o_list_table` table and the pager for you (it calls `portal.pager` when `pager` is in scope, `:270-271`), and the row link uses `thing.get_portal_url()` (from `portal.mixin`) to carry the access token. The searchbar dropdowns are driven entirely by the `searchbar_*` dicts you passed — no template work needed beyond the `t-call="portal.portal_searchbar"`.

**Wiring:** add `from . import portal` to `controllers/__init__.py`; add `'portal'` to `depends` and `'views/x_thing_portal_templates.xml'` to `data` in `__manifest__.py`.

---

### Key files

| File | Purpose |
|---|---|
| `addons/portal/controllers/portal.py:142` | `CustomerPortal` base class — subclass this |
| `addons/portal/controllers/portal.py:22` | `pager()` helper (offset/page-list computation) |
| `addons/portal/controllers/portal.py:96` | `get_records_pager()` — prev/next URL builder |
| `addons/portal/controllers/portal.py:146` | `_prepare_portal_layout_values` — `sales_user` / `page_name` |
| `addons/portal/controllers/portal.py:166` | `_prepare_home_portal_values` — dashboard counts hook |
| `addons/portal/controllers/portal.py:175` | `/my/counters` jsonrpc lazy-badge route |
| `addons/portal/controllers/portal.py:184` | `/my` + `/my/home` dashboard route |
| `addons/portal/controllers/portal.py:961` | `_document_check_access` — ACL + access_token gate |
| `addons/portal/controllers/portal.py:982` | `_get_page_view_values` — chatter token + prev/next pager |
| `addons/portal/controllers/portal.py:1019` | `_show_report` / `_get_http_headers` — serve portal PDF/HTML report |
| `addons/portal/controllers/portal.py:1045` | `get_error` — nested error-dict resolver |
| `addons/portal/models/portal_mixin.py:9` | `portal.mixin` — `access_url`(:13)/`access_token`(:16)/`_portal_ensure_token`(:29)/`get_portal_url`(:116) |
| `addons/portal/views/portal_templates.xml:204` | `portal_my_home` dashboard + category containers (210-214) |
| `addons/portal/views/portal_templates.xml:237` | `portal_docs_entry` card template (`force_show`:238, count span:247) |
| `addons/portal/views/portal_templates.xml:264` | `portal_table` list-table + pager wrapper |
| `addons/portal/views/portal_templates.xml:311` | `portal_searchbar` (sort/filter/groupby/search inputs) |
| `addons/portal/static/src/interactions/portal_home_counters.js:5` | client Interaction that calls `/my/counters` |
| `addons/sale/controllers/portal.py:106` | sale list routes (`/my/quotes`, `/my/orders`) + detail (`:125`) |
| `addons/account/controllers/portal.py:84` | invoice list (`:84`) + values builder (`:101`) + detail (`:153`) with date/sort/filter |
| `addons/project/controllers/portal.py:316` | searchbar groupby (`:316`)/inputs (`:330`)/search dispatcher (`:350`) + groupby flow (`:414`) |
| `addons/sale/views/sale_portal_templates.xml:21` | card xpath (incl. alert card `bg_color`/`show_count`, `:26`) + list templates example |
| `addons/project/views/project_portal_project_project_templates.xml:41` | project dashboard card (`inherit_id` of `portal.portal_my_home`) |
| `odoo/http.py:755` | `@route` decorator (incl. `json`→`jsonrpc` deprecation at `:813`) |
