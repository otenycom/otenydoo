---
sync_to_knowledge: false
---
# Odoo 19 Portal — Pages, Forms & Chatter vs. Backend Views

Reference comparing Odoo 19 portal QWeb pages against backend form views, covering layout templates, read-only record pages, editable HTML forms with CSRF protection, `t-field`/`t-esc`/`t-out`, and portal chatter.

> Odoo 19 Community developer reference (anchored to `~/odoo/odoo19/addons` `file:line`).
> Companion portal references: [Architecture](portal-architecture.md) · [Access Tokens](portal-access-tokens.md) · [Security & Users](portal-security-and-users.md) · [Controllers](portal-controllers.md) · [Branding & Interactions](portal-branding-and-interactions.md).

> **Direct answer to "is there something similar to the form views of normal Odoo?"** — **No.** A portal "record page" is **not** a declarative `<form>`/`<list>` view interpreted by the OWL webclient. It is a **handwritten QWeb HTML template, rendered server-side by a controller**. There is no automatic ORM binding, no `<field name="...">` engine, no form renderer. You manually emit every value with `t-field` / `t-out` / `t-esc`, and to make anything *editable* you hand-write an HTML `<form method="post">` with manual `<input>`s + a CSRF token + a POST controller that validates and `write()`s. The closest visual analogue to a backend form is the invoice/sale-order portal page, but it is assembled by hand from reusable QWeb layout templates, not generated from an arch.

### Backend view vs. Portal page — side-by-side

| Aspect | Backend form/list view | Portal page |
|---|---|---|
| What you author | XML `arch`: `<form>` / `<list>` with `<field name="x"/>` | A QWeb `<template>` of literal HTML |
| Who renders it | OWL webclient in the browser, client-side, from the arch | The server: `request.render("module.template", values)` returns HTML |
| Field display | `<field name="amount_total"/>` — auto label, auto widget, auto type | You write `<span t-field="invoice.amount_total"/>` for every value |
| Field editing | Automatic two-way ORM binding; dirty-tracking; auto-save | None. You write `<input name="street" t-att-value="partner_sudo.street"/>` and a controller that reads `**form_data` and calls `write()` |
| Validation | Python constraints + onchange surfaced automatically in the UI | You validate in the POST controller (`_validate_address_values`) and return an error dict with `invalid_fields` / `messages` |
| List/table | `<list>` arch → grid widget, sorting, pager built in | `t-call="portal.portal_table"` wrapping a hand-written `<thead>`/`<tbody>` + `t-foreach` |
| Search/filter | Search view arch, facets | `t-call="portal.portal_searchbar"`; sort/filter are URL query params (`keep_query`) handled in the controller |
| Route type | RPC (`type="jsonrpc"`) to ORM | `type='http'` controllers returning rendered HTML; AJAX bits use `type='jsonrpc'` |
| Security | record rules + ACL via session user | `sudo()` + `_document_check_access` with an `access_token` (`consteq`) |

Backend, declarative:
```xml
<form>
  <field name="partner_id"/>
  <field name="amount_total"/>
</form>
```
Portal, imperative QWeb (you emit each field by hand):
```xml
<div t-field="sale_order.partner_invoice_id"
     t-options="{'widget': 'contact', 'fields': ['name', 'address', 'phone', 'email']}"/>
<span t-field="invoice.amount_total"/>
```

### The portal template/layout stack

Everything inherits the website frontend shell and narrows it down. All templates live in `addons/portal/views/portal_templates.xml` unless noted.

```
web.frontend_layout                    (web module: <html><head><body> shell)
└─ portal.frontend_layout              (:3  inherit; adds RTL dir, o_portal class on #wrapwrap, navbar,
                                              user dropdown, sign-in placeholder, og/twitter meta)
   └─ portal.portal_layout             (:144 the wrapper EVERY portal page t-calls; sets is_portal=True,
                                              renders breadcrumbs + record_pager, then t-out="0" (your body))
      ├─ portal.portal_my_home         (:204 the /my dashboard grid of "docs entry" cards)
      └─ portal.portal_sidebar         (:708 thin wrapper used by record pages that want a sidebar;
                                              account/sale inherit this with primary="True")
```

Reusable building blocks you `t-call` or xpath-inherit:

| Template (id) | Defined at | Purpose / what it expects |
|---|---|---|
| `portal.frontend_layout` | `portal_templates.xml:3` | Inherits `web.frontend_layout`; sets `t-att-dir` (RTL) and adds `o_portal` class on `#wrapwrap` (`:9`), injects navbar, `portal.user_dropdown` (`:25`), sign-in placeholder. Reads `is_portal`, `o_portal_fullwidth_alert` (`:36`), `preview_object` (`:43`) for og/twitter meta. |
| `portal.portal_layout` | `:144` | **The base wrapper.** `t-set="is_portal" True`, renders `portal.portal_breadcrumbs` + `portal.record_pager` (`:148`–`:151`), then `<t t-out="0"/>` (your page body goes in the t-call body, `:181`). Params: `no_breadcrumbs`, `my_details`, `breadcrumbs_searchbar`, `prev_record`/`next_record`. |
| `portal.portal_breadcrumbs` | `:124` | `<ol class="... breadcrumb ...">`; keyed off `page_name`. **Inherit-target** for adding crumbs (account/sale xpath into it). |
| `portal.record_pager` | `:612` | Prev/next record arrows. Expects `prev_record`, `next_record` URLs (set by `get_records_pager`, `portal.py:96`). |
| `portal.pager` | `:621` | Page-number pagination. Expects a `pager` dict from the `pager()` helper (`portal.py:22`). |
| `portal.portal_searchbar` | `:311` | Navbar with **Sort By / Filter By / Group By** dropdowns + optional search input. Params documented inline at `:290`: `searchbar_sortings`, `sortby`, `searchbar_filters`, `filterby`, `searchbar_groupby`, `groupby`, `searchbar_inputs`, `default_url`, `breadcrumbs_searchbar`, `title`, `classes`. Body via `t-out="0"` (`:375`). |
| `portal.portal_table` | `:264` | Responsive `<table class="o_list_table ... table-striped o_portal_my_doc_table mb-0">` (`:266`). You put `<thead>/<tbody>` in the t-call body (`t-out="0"`, `:267`). Optional `pager`, `classes`. **This is the list-view analogue.** |
| `portal.portal_record_sidebar` | `:275` | Left record sidebar column. Slots: `title` (html), `entries` (html), `classes`. Used by invoice/order pages for amount + download + contact. |
| `portal.portal_sidebar` | `:708` | Body shell with a `.container.o_portal_sidebar` div + sibling `oe_structure`. Record pages inherit this `primary="True"` and xpath their content inside `//div[hasclass('o_portal_sidebar')]`. |
| `portal.message_thread` | `:663` | **The portal chatter** container. See below. |
| `portal.portal_my_home` | `:204` | `/my` dashboard. Cards added by inheriting and `t-call="portal.portal_docs_entry"`. |
| `portal.portal_docs_entry` | `:237` | One dashboard card. Params: `icon`, `title`, `text`, `url`, `count`/`placeholder_count`, `config_card`, `bg_color`. |
| `portal.portal_back_in_edit_mode` | `:135` | The "Back to edit mode" admin banner. Expects `backend_url` (and optional `custom_html`). Wrapped in `o_portal_fullwidth_alert`. |
| `portal.portal_my_contact` | `:418` | Salesperson contact block. Params `_contactAvatar`, `_contactName`, `_contactLink` (and `_spacingClass`). |
| `portal.signature_form` | `:695` | OWL signature widget. Builds a `signature_form_props` dict (`callUrl`, `defaultName`, `mode`, `sendLabel`, `signatureRatio`, `signatureType`, `fontColor`) and renders `<owl-component name="portal.signature_form" t-att-props="json.dumps(...)"/>`. Set the template-level vars `call_url` (+ optional `default_name`, `mode`, `signature_type`, …). |
| `portal.record_pager` / `portal.pager` | `:612`/`:621` | record-level vs page-level navigation. |

> **Version note (v19):** there is **no** `portal.portal_record_layout` and **no** `portal.portal_document_layout` template in Odoo 19 portal — those names don't exist in the source. The actual record-page primitives are `portal.portal_sidebar` + `portal.portal_record_sidebar` + `portal.portal_table`. The dashboard is `portal.portal_my_home`. (grepping the source confirms only `o_portal_my_doc_table` (CSS) and `portal_table`.)

### Displaying a record "like a form" — the invoice & sale-order pages

This is the **closest analogue to a backend form**. The pattern: a `primary="True"` template that **inherits `portal.portal_sidebar`**, then `t-call`s the layout `position="inside"` and xpaths the content in.

**Invoice** (`addons/account/views/account_portal_templates.xml:150`) — note it actually shows the record via an embedded report **iframe**, not field-by-field:
```xml
<template id="portal_invoice_page" name="Invoice/Bill"
          inherit_id="portal.portal_sidebar" primary="True">
  <t t-call="portal.portal_layout" position="inside">
    <t t-set="o_portal_fullwidth_alert"
       groups="sales_team.group_sale_salesman,account.group_account_invoice,account.group_account_readonly">
      <t t-call="portal.portal_back_in_edit_mode">
        <t t-set="backend_url"
           t-value="'/odoo/action-account.action_move_out_invoice/%s' % invoice.id"/>
      </t>
    </t>
  </t>
  <xpath expr="//div[hasclass('o_portal_sidebar')]" position="inside">
    <t t-call="portal.portal_record_sidebar">           <!-- amount, download, salesperson -->
      <t t-set="title"><h2><span t-field="invoice.amount_total"/></h2></t>
      <!-- ... <a t-att-href="invoice.get_portal_url(report_type='pdf', download=True)">Download</a> ... -->
    </t>
    <!-- the "form body" is a report iframe, not hand-emitted fields -->
    <iframe id="invoice_html" t-att-src="invoice.get_portal_url(report_type='html')"/>
    <t t-call="portal.message_thread"/>                 <!-- chatter (:247) -->
  </xpath>
</template>
```
(The download link lives at `:206`, the iframe at `:242`, the chatter `t-call` at `:247`.)

**Sale order** (`addons/sale/views/sale_portal_templates.xml:576`, `sale_order_portal_content`) renders the record **field-by-field** — the truest hand-built "form": an info table, address blocks via the `contact` widget, and a lines table:
```xml
<table class="table table-borderless table-sm">           <!-- "Sale Information" block (:604) -->
  <tr><th class="ps-0 pb-0">Date:</th>
      <td><span t-field="sale_order.date_order" t-options='{"widget": "date"}'/></td></tr>
  <tr t-if="sale_order.client_order_ref"><th class="ps-0 pb-0">Your Reference:</th>
      <td><span t-field="sale_order.client_order_ref"/></td></tr>
</table>
<!-- address block: contact widget renders name/address/phone/email (:648) -->
<div t-field="sale_order.partner_invoice_id"
     t-options="{'widget': 'contact', 'fields': ['name', 'address', 'phone', 'email']}"/>
<!-- lines table (the o2m "list" inside the form) (:721) -->
<table id="sales_order_table" class="table table-sm">
  <thead><tr><th>Products</th><th class="text-end">Quantity</th>...</tr></thead>
  <tbody>
    <t t-foreach="lines_to_report" t-as="line">       <!-- lines_to_report set at :715 -->
      <tr>...<span t-field="line.name"/>...<span t-field="line.product_uom_qty"/>...</tr>
    </t>
  </tbody>
</table>
```
The list/index pages (`portal.portal_my_orders` `sale...:86`, `portal.portal_my_invoices` `account...:40`) are the **list-view analogue**: `portal.portal_searchbar` + `portal.portal_table` + a manual `t-foreach`.

### Making a portal page editable — the canonical `/my/address` form

There is **no automatic field binding**. You write an HTML `<form method="post">` with manual inputs, a hidden `csrf_token`, and a POST controller that parses `**form_data`, validates, and `write()`s.

**Template** — `addons/portal/views/address_templates.xml:436` (`portal.address_management`) wraps `portal.address_form_fields` (`:159`):
```xml
<form action="/my/address/submit" method="post" name="address_form"
      class="address_autoformat"
      t-att-data-submit-url="'/my/address/submit'">
  <div name="address_details" class="row">
    <t t-call="portal.address_form_fields"/>     <!-- the inputs -->
  </div>
  <t t-call="portal.address_footer"/>            <!-- Discard / Save buttons -->
</form>
```
Inside `portal.address_form_fields` every field is a hand-written input pre-filled with `t-att-value`, plus the **mandatory hidden CSRF token** (`:369`–`:373`):
```xml
<input name="street" id="o_street" type="text" class="form-control"
       t-att-value="partner_sudo.street"/>                                   <!-- :259 -->
<select id="o_country_id" name="country_id" class="form-select">            <!-- :323 -->
  <option value="">Country...</option>
  <option t-foreach="countries" t-as="c" t-att-value="c.id"
          t-att-selected="c.id == (country.id if country else partner_sudo.country_id.id)"
          t-out="c.name"/>
</select>
<input type="hidden" name="csrf_token" t-att-value="request.csrf_token()"/>  <!-- :369 -->
<input type="hidden" name="required_fields" t-att-value="'name,email'"/>      <!-- :383 -->
```

**Controllers** — `addons/portal/controllers/portal.py` (route decorators are split across multiple lines; method bodies start where noted):
```python
# GET: render the form  (decorator @route at :349, method def at :358)
@route('/my/address', type='http', methods=['GET'], auth='user',
       website=True, sitemap=False, readonly=True)
def portal_address(self, partner_id=None, address_type='billing',
                   use_delivery_as_billing=False, **query_params):
    partner_id = partner_id and int(partner_id)
    partner_sudo = request.env['res.partner'].with_context(show_address=1).sudo().browse(partner_id)
    if partner_sudo and not partner_sudo._can_be_edited_by_current_customer():
        raise Forbidden()
    address_form_values = {
        **self._prepare_address_form_values(partner_sudo, address_type=address_type, ...),
        'page_name': 'address_form',
    }
    return request.render('portal.address_management', address_form_values)

# POST: validate + write, return JSON  (decorator @route at :465, method def at :473)
@route('/my/address/submit', type='http', methods=['POST'], auth='user',
       website=True, sitemap=False)
def portal_address_submit(self, partner_id=None, **form_data):
    partner_sudo = request.env['res.partner'].with_context(show_address=1).sudo().browse(
        partner_id and int(partner_id))
    if partner_sudo and not partner_sudo._can_be_edited_by_current_customer():
        raise Forbidden()
    _partner_sudo, feedback_dict = self._create_or_update_address(partner_sudo, **form_data)
    return json.dumps(feedback_dict)    # success URL, or {'invalid_fields': [...], 'messages': [...]}
```
The write path is entirely manual: `_parse_form_data` (`:582`) converts raw strings to ORM values — crucially filtered against an allow-list returned by `res.partner._get_frontend_writable_fields()` (defined in `addons/portal/models/res_partner.py:11`, returns a **set**; called at `portal.py:594`) so the public can't write arbitrary fields — then `_validate_address_values` (`:613`), then `_create_or_update_address` (`:495`) does the `create()`/`write()`. This is the work the backend form renderer would otherwise do for free.

> Pattern recap for a new editable portal feature: (1) QWeb template with `<form method="post">` + manual inputs + `<input type="hidden" name="csrf_token" t-att-value="request.csrf_token()"/>`; (2) `type='http'` GET controller that `request.render(...)`; (3) `type='http'` POST controller that allow-lists fields (`_get_frontend_writable_fields`), validates, `sudo().write()`/`create()`, returns a redirect or error dict (JSON-encoded via `json.dumps`); (4) re-render with errors on failure. AJAX-y endpoints (archive, counters, country info) use `type='jsonrpc'` (e.g. `/my/counters` `:175`, `/my/address/archive` `:858`).

### `t-field` vs `t-esc` vs `t-out` in portal context

| Directive | Behaviour | Use in portal |
|---|---|---|
| `t-field="record.field"` | Renders **through the field's widget**, formatted (dates, monetary, contact, html), locale-aware, and ties into website inline-editing. **Requires a real record + field**. | Displaying stored record values "like a form" (`<span t-field="invoice.amount_total"/>`, address `contact` widget). |
| `t-out="expr"` | Outputs the expression; **HTML is rendered, not escaped** when the value is markup-safe (the modern replacement for `t-raw`). Plain strings are still escaped. | Computed/derived values, pre-built HTML slots (`t-out="0"`, `t-out="entries"`, `t-out="title"`). |
| `t-esc="expr"` | Outputs the expression **always HTML-escaped** (legacy; `t-out` is preferred in v19 but `t-esc` is still widely used in the portal templates, e.g. the searchbar labels at `:331`/`:337`). | Plain text from arbitrary expressions. |

Widget rendering is **server-side** via `t-options`, e.g. `t-options="{'widget': 'monetary', 'display_currency': currency}"` (`account...:170`), `t-options='{"widget": "date"}'` (`sale...:609`), or the contact widget `t-options="{'widget': 'contact', 'fields': ['name', 'address', 'phone', 'email']}"` (`sale...:648`). The `o_portal*` CSS classes (`o_portal`, `o_portal_wrap`, `o_portal_content`, `o_portal_sidebar`, `o_portal_my_doc_table`, `o_portal_chatter`) come from `addons/portal/static/src/scss/portal.scss` (e.g. `.o_portal_my_doc_table` at `:292`, `.o_portal_chatter` at `:393`) plus Bootstrap.

### Portal chatter (message thread) on a record page

The `portal.message_thread` template (`portal_templates.xml:663`) renders **only an empty container** — the actual thread/composer is mounted by a JS interaction keyed off `data-*` attributes:
```xml
<template id="message_thread">
  <div id="discussion" data-anchor="true"
       class="d-print-none o_portal_chatter o_not_editable p-0"
       t-att-data-token="token"
       t-att-data-res_model="object._name"
       t-att-data-pid="pid"
       t-att-data-hash="hash"
       t-att-data-res_id="object.id"
       t-att-data-pager_step="message_per_page or 10"
       t-att-data-allow_composer="'0' if disable_composer else '1'"
       t-att-data-two_columns="'true' if two_columns else 'false'"/>
</template>
```
To enable it you `t-call="portal.message_thread"` and set `object` (the `mail.thread` record) — done canonically via `_get_page_view_values` (`portal.py:982`), which sets `values['object'] = document` (`:993`), and, when an `access_token` is present, `values['token'] = access_token` (`:999`) plus optional `pid`/`hash` (`:1009`–`:1012`; the hash is a signed token from `mail.thread._sign_token`, defined in `addons/portal/models/mail_thread.py:65`) so **non-logged-in** token holders can post as a specific partner. The composer interaction lives in `addons/portal/static/src/interactions/portal_composer.js` (class `PortalComposer extends Interaction`, `static selector = ".o_portal_chatter_composer"` at `:12`, registered into `public.interactions` at `:219`). Usage examples: `account...:247`, `sale...:405`.

### Key files

| File:line | Purpose |
|---|---|
| `addons/portal/views/portal_templates.xml:3` | `portal.frontend_layout` — inherits `web.frontend_layout`, adds `o_portal` on `#wrapwrap`, builds the portal shell |
| `addons/portal/views/portal_templates.xml:144` | `portal.portal_layout` — base wrapper every portal page t-calls |
| `addons/portal/views/portal_templates.xml:204` | `portal.portal_my_home` — `/my` dashboard grid |
| `addons/portal/views/portal_templates.xml:237` | `portal.portal_docs_entry` — one dashboard card |
| `addons/portal/views/portal_templates.xml:264` | `portal.portal_table` — list/table analogue |
| `addons/portal/views/portal_templates.xml:275` | `portal.portal_record_sidebar` — record sidebar column |
| `addons/portal/views/portal_templates.xml:311` | `portal.portal_searchbar` — sort/filter/group/search navbar (params doc at `:290`) |
| `addons/portal/views/portal_templates.xml:612` / `:621` | `portal.record_pager` / `portal.pager` |
| `addons/portal/views/portal_templates.xml:663` | `portal.message_thread` — portal chatter container |
| `addons/portal/views/portal_templates.xml:695` | `portal.signature_form` — OWL signature widget (`<owl-component>` + `signature_form_props`) |
| `addons/portal/views/portal_templates.xml:708` | `portal.portal_sidebar` — record-page body shell (inherited by account/sale) |
| `addons/portal/views/address_templates.xml:159` | `portal.address_form_fields` — hand-written editable inputs + hidden csrf_token (`:369`) |
| `addons/portal/views/address_templates.xml:436` | `portal.address_management` — `<form method="post">` wrapper (canonical editable form) |
| `addons/portal/controllers/portal.py:22` | `pager()` helper — builds the page-pagination dict |
| `addons/portal/controllers/portal.py:96` | `get_records_pager()` — builds `prev_record`/`next_record` for `record_pager` |
| `addons/portal/controllers/portal.py:358` | GET `/my/address` controller (`type='http'`, `@route` at `:349`, renders `portal.address_management`) |
| `addons/portal/controllers/portal.py:473` | POST `/my/address/submit` controller (`@route` at `:465`, validate + write, returns `json.dumps`) |
| `addons/portal/controllers/portal.py:582` | `_parse_form_data` — allow-listed manual form→ORM conversion |
| `addons/portal/controllers/portal.py:613` | `_validate_address_values` — server-side validation |
| `addons/portal/controllers/portal.py:961` | `_document_check_access` — sudo + `access_token`/`consteq` security |
| `addons/portal/controllers/portal.py:982` | `_get_page_view_values` — wires `object`/`token`/`pid`/`hash` + records pager for chatter |
| `addons/portal/models/res_partner.py:11` | `_get_frontend_writable_fields` — allow-list (set) of portal-writable partner fields |
| `addons/portal/models/mail_thread.py:65` | `_sign_token` — signs the partner token for non-logged chatter posting |
| `addons/account/views/account_portal_templates.xml:150` | `portal_invoice_page` — record page via report iframe (`:242`) + sidebar + chatter (`:247`) |
| `addons/account/views/account_portal_templates.xml:40` | `portal_my_invoices` — list page using `portal_searchbar` + `portal_table` |
| `addons/sale/views/sale_portal_templates.xml:576` | `sale_order_portal_content` — field-by-field "form": info table (`:604`), address blocks (`:648`), lines table (`:721`) |
| `addons/portal/static/src/interactions/portal_composer.js:12` | Chatter composer interaction (mounts on `.o_portal_chatter_composer`, registered `:219`) |
| `addons/portal/static/src/scss/portal.scss:292` | `o_portal*` CSS (e.g. `.o_portal_my_doc_table`) |
