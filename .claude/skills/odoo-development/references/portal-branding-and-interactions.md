---
sync_to_knowledge: false
---
# Odoo 19 Portal — Template Inheritance, Asset Bundles, Branding & Interactions

Reference for customizing and re-skinning the Odoo 19 portal via QWeb template inheritance, frontend SCSS/JS asset bundles, `public.interactions`, OWL signature/dialog islands, and a minimal branding addon recipe.

> Odoo 19 Community developer reference (anchored to `~/odoo/odoo19/addons` `file:line`).
> Companion portal references: [Architecture](portal-architecture.md) · [Access Tokens](portal-access-tokens.md) · [Security & Users](portal-security-and-users.md) · [Views & Forms](portal-views-and-forms.md) · [Controllers](portal-controllers.md).

This guide explains how to re-skin the Odoo 19 customer portal to a custom house style, grounded in the Odoo 19 `portal` addon and its standard consumers (`sale`, `account`, `project`).

The portal is deliberately a *thin* frontend layer: it renders QWeb server-side, ships a small SCSS/JS asset bundle, and uses a lightweight client-side framework called **"interactions"** (`public.interactions` registry) — **not** the backend OWL webclient. Heavy OWL components (signature pad, dialogs) are mounted as isolated islands via `<owl-component>`. Understanding this split is the key to customizing it cleanly.

> **Odoo 19 idioms used below:** route type `'jsonrpc'` (not the legacy `'json'`); `<list>` not `<tree>` in any backend views you add; `Command.*` for x2many writes. All confirmed against v19 source.

---

### 1. The layout chain (what `t-call` reuses)

A portal page is built by stacking QWeb layers. Always reuse them rather than re-inventing the page chrome:

```
web.layout                         (raw <html><head><body>)
  └─ web.frontend_layout           (public site: header/footer, loads web.assets_frontend)
       └─ portal.frontend_layout   (portal navbar w/ logo, user dropdown, lang selector, RTL)
            └─ portal.portal_layout (breadcrumbs, record pager, #wrap.o_portal_wrap container)
                 └─ portal.portal_my_home  (the /my landing grid of cards)
```

`web.frontend_layout` is itself a *primary* inherit of `web.layout` (`web/views/webclient_templates.xml:38`), and `portal.frontend_layout` is a (non-primary) inherit of `web.frontend_layout`.

**`web.frontend_layout`** is the public-site shell. It injects the frontend asset bundle and defines `#wrapwrap > header / main / footer` (`web/views/webclient_templates.xml:58-85`):

```xml
<!-- web/views/webclient_templates.xml:59 -->
<div id="wrapwrap" t-attf-class="#{pageName or ''}">
    <header t-if="not no_header" id="top" data-anchor="true">
        <img class="img-responsive d-block mx-auto"
            t-attf-src="/web/binary/company_logo"
            alt="Logo"/>
    </header>
    <main><t t-out="0"/></main>
    <footer t-if="not no_footer" id="bottom" data-anchor="true" t-attf-class="bg-light o_footer">
        <div id="footer"/>
        <div t-if="not no_copyright" class="o_footer_copyright">
            ...<span t-field="res_company.name" itemprop="name">Company name</span>...
            <t t-call="web.brand_promotion"/>   <!-- "Powered by Odoo" -->
        </div>
    </footer>
</div>
```

Note the `no_header` / `no_footer` / `no_copyright` flags — set them via `t-set` to suppress chrome (`web.login_layout` does exactly this at `webclient_templates.xml:114-115`). `web.brand_promotion` is the "Powered by Odoo" badge (`web/views/webclient_templates.xml:101`), which renders via `web.brand_promotion_message` (`:87`).

**`portal.frontend_layout`** (`portal/views/portal_templates.xml:3`) *inherits* `web.frontend_layout` and `position="replace"`s the bare logo `<img>` (`//div[@id='wrapwrap']/header/img`) with a real Bootstrap navbar — this is the prime branding hook (`portal/views/portal_templates.xml:14-34`):

```xml
<!-- portal/views/portal_templates.xml:14 -->
<xpath expr="//div[@id='wrapwrap']/header/img" position="replace">
    <nav class="navbar navbar-expand navbar-light bg-light">
        <div class="container">
            <a href="/" class="navbar-brand logo">
                <img t-att-src="'/logo.png?company=%s' % res_company.id"
                     t-att-alt="'Logo of %s' % res_company.name"
                     t-att-title="res_company.name"/>
            </a>
            <ul id="top_menu" class="nav navbar-nav ms-auto">
                <t t-call="portal.placeholder_user_sign_in">...</t>
                <t t-call="portal.user_dropdown">...</t>
            </ul>
        </div>
    </nav>
</xpath>
```

It also adds the `o_portal` class to `#wrapwrap` when `is_portal` is truthy (`portal/views/portal_templates.xml:9`: `<attribute name="t-attf-class" add="#{'o_portal' if is_portal else ''}" separator=" "/>`), giving you a `.o_portal …` CSS scope for the entire portal. RTL handling and the `o_rtl` class are added in the same template (`:5`, `:8`). The OG/Twitter image meta is only emitted when the company does **not** use the default logo, gated on `not_uses_default_logo` (= `not company.uses_default_logo`) at `portal/views/portal_templates.xml:47,51,59`.

**`portal.portal_layout`** (`portal/views/portal_templates.xml:144`) sets `is_portal=True`, renders the breadcrumb bar (`.o_portal.container` with `portal.portal_breadcrumbs` + optional `portal.record_pager`), then wraps your content in `<div id="wrap" class="o_portal_wrap"> > .container`. **This is the template your own pages should `t-call`.**

---

### 2. QWeb template inheritance for the portal

#### Pattern A — add a card to the `/my` home grid

The landing page `portal.portal_my_home` (`portal/views/portal_templates.xml:204`) is a grid of category `<div>`s (`portal_client_category`, `portal_vendor_category`, `portal_alert_category`, …), each gated by a `*_enable` flag, plus two `oe_structure` drop-zones (`portal/views/portal_templates.xml:208,233`). Business modules inherit it, flip the flag on, and inject a `portal.portal_docs_entry` card. The canonical, copy-me example is sale (`sale/views/sale_portal_templates.xml:21`):

```xml
<template id="portal_my_home_sale" name="Quotations / Sales Orders"
          customize_show="True" inherit_id="portal.portal_my_home" priority="20">
    <!-- 1. enable the category containers -->
    <xpath expr="//div[hasclass('o_portal_docs')]" position="before">
        <t t-set="portal_client_category_enable" t-value="True"/>
        <t t-set="portal_alert_category_enable" t-value="True"/>
    </xpath>
    <!-- 2. drop a card into one (sale also adds one to portal_alert_category) -->
    <div id="portal_client_category" position="inside">
        <t t-call="portal.portal_docs_entry">
            <t t-set="title">Quotations</t>
            <t t-set="url" t-value="'/my/quotes'"/>
            ...
            <t t-set="placeholder_count" t-value="'quotation_count'"/>
        </t>
    </div>
</template>
```

- `customize_show="True"` makes the inheriting template a toggle a Key User can enable/disable under *Settings → customize* (the framework's `customize_show` mechanism).
- `priority` controls ordering of the cards (sale `20`, account/invoice `30`, project `40`).
- `placeholder_count` ties the card to the async counter mechanism (see §5, `portal_home_counters`); the card carries a `data-placeholder_count` attribute the JS reveals once the counter RPC returns a value `> 0`.
- The `portal.portal_docs_entry` card snippet itself is at `portal/views/portal_templates.xml:237` (icon + title + text + link). A `portal.portal_docs_entry_layout` variant ("Use Pictograms", `customize_show="True"`) is at `:258`.

`account` does the same for invoices/bills (`account/views/account_portal_templates.xml:15`, enabling `portal_client_category` + `portal_vendor_category`, `priority="30"`); `project` for projects/tasks (`project/views/project_portal_project_project_templates.xml:41`, `priority="40"`).

#### Pattern B — a full list page that reuses portal chrome

`t-call` the layout + searchbar + table helpers instead of rebuilding them (`sale/views/sale_portal_templates.xml:46`):

```xml
<template id="portal_my_quotations" name="My Quotations">
    <t t-call="portal.portal_layout">
        <t t-set="breadcrumbs_searchbar" t-value="True"/>
        <t t-call="portal.portal_searchbar">
            <t t-set="title">Quotations</t>
        </t>
        <div t-if="not quotations" class="alert alert-warning" role="alert">
            There are currently no quotations for your account.
        </div>
        <t t-if="quotations" t-call="portal.portal_table">
            <thead><tr class="active"><th>Quotation #</th>...</tr></thead>
            <t t-foreach="quotations" t-as="quotation">
                <tr><td><a t-att-href="quotation.get_portal_url()"><t t-out="quotation.name"/></a></td>...</tr>
            </t>
        </t>
    </t>
</template>
```

Reusable building blocks worth knowing (all in `portal/views/portal_templates.xml`):

| Template | Line | What it gives you |
|---|---|---|
| `portal.portal_table` | `:264` | Responsive striped doc table + pager |
| `portal.portal_searchbar` | `:311` | Sort / filter / groupby dropdowns (expects `searchbar_sortings`, `searchbar_filters`, `filterby`, `default_url`, …) |
| `portal.portal_record_sidebar` | `:275` | Left-rail used on record pages |
| `portal.portal_breadcrumbs` | `:124` | Breadcrumb bar |
| `portal.record_pager` | `:612` | prev/next record pager |
| `portal.portal_docs_entry` | `:237` | Home-grid card (icon + title + text + link) |

#### Pattern C — primary inheritance for a standalone variant

When you need a *separate* rendering of a layout (e.g. a public preview), inherit with `primary="True"` so the result is a new root template, not a patch of the original — see `project/views/project_portal_project_task_templates.xml:157` (`task_link_preview_portal_layout` inheriting `portal.portal_layout` with `primary="True"`), and `:144` (`task_link_preview_front_end` inheriting `portal.frontend_layout` primary).

---

### 3. Frontend asset bundles

From `portal/__manifest__.py` (the `assets` dict), the relevant bundle keys are:

| Bundle | What portal adds | Purpose |
|---|---|---|
| `web._assets_primary_variables` | `portal/static/src/scss/primary_variables.scss` | SCSS `$variables` consumed *before* Bootstrap compiles — body bg, navbar logo height |
| `web._assets_frontend_helpers` | `('prepend', '…/bootstrap_overridden.scss')` | Override Bootstrap defaults (`$body-bg`, `$btn-*`, restored BS4 palette) before BS is built |
| `web.assets_frontend` | `interactions/**/*`, `portal.scss`, `js/**/*`, `xml/**/*`, `signature_form/**/*`, `chatter/boot/boot_service.js` | The actual runtime CSS + JS shipped to every public/portal page |
| `web.assets_backend` | `portal/static/src/views/**/*` | Backend-only widgets (not portal frontend) |

```python
# portal/__manifest__.py
'assets': {
    'web._assets_primary_variables': [
        'portal/static/src/scss/primary_variables.scss',
    ],
    'web._assets_frontend_helpers': [
        ('prepend', 'portal/static/src/scss/bootstrap_overridden.scss'),
    ],
    'web.assets_backend': [
        'portal/static/src/views/**/*',
    ],
    'web.assets_frontend': [
        'portal/static/src/interactions/**/*',
        'portal/static/src/scss/portal.scss',
        'portal/static/src/js/**/*',
        'portal/static/src/xml/**/*',
        'portal/static/src/signature_form/**/*',
        'portal/static/src/chatter/boot/boot_service.js',
    ],
},
```

`web.assets_frontend` is the bundle injected into the page by `web.frontend_layout` via `<t t-call-assets="web.assets_frontend" t-js="false"/>` (`web/views/webclient_templates.xml:44`); the JS half (`assets_frontend_minimal` / `assets_frontend_lazy`) is loaded deferred/lazy at `:54,:56`.

#### How the SCSS layers interact (the three-tier theming model)

1. **`primary_variables.scss`** — only declares SCSS variables, loaded earliest. Portal's is tiny (`portal/static/src/scss/primary_variables.scss`, whole file):
   ```scss
   $o-portal-default-body-bg: white;

   $o-theme-navbar-logo-height: null;

   $o-theme-btn-icon-hover-decoration: none;
   ```
   This is where you set brand colors / theme variables. **Add yours from a module that `depends` on `portal` so your file loads *after* portal's in the bundle, and your assignments win** (Odoo concatenates bundle files in dependency order).

2. **`bootstrap_overridden.scss`** — overrides Bootstrap's own `$variables` right before BS compiles (`portal/static/src/scss/bootstrap_overridden.scss`):
   ```scss
   $min-contrast-ratio: $o-frontend-min-contrast-ratio !default;   // :5
   $body-bg: $o-portal-default-body-bg !default;                   // :23
   $btn-padding-y-sm: (1 / 16) * 1rem !default;                    // :34
   $navbar-dark-toggler-border-color: transparent;                 // :42
   $navbar-light-toggler-border-color: transparent;                // :43
   ```
   It also restores the BS4 color palette (`$blue`, `$green`, `$cyan`, `$gray-900`, …) near the top.

3. **`portal.scss`** — ordinary runtime CSS rules scoped under `header`, `.o_portal`, the portal tables, navbar, etc. (`portal/static/src/scss/portal.scss`). Put structural CSS here.

#### Adding your own SCSS/JS from a custom addon

In your module's `__manifest__.py`, append to the same bundles:

```python
'assets': {
    'web._assets_primary_variables': [
        'my_portal_branding/static/src/scss/brand_variables.scss',  # brand vars
    ],
    'web.assets_frontend': [
        'my_portal_branding/static/src/scss/brand_portal.scss',     # rules
        'my_portal_branding/static/src/interactions/*.js',           # behavior
    ],
},
```

Because your addon `depends` on `portal`, your files load *after* portal's in each bundle, so your variable assignments and CSS rules win.

#### Light/dark handling (workspace SCSS rule)

Per the workspace rule: **do not use `@media (prefers-color-scheme: dark)`**. Odoo only loads `*.dark.scss` files when the DB is actually in dark mode (driven by manifest bundle config). So:
- Put light/default rules in `brand_portal.scss`.
- Put dark overrides in `brand_portal.dark.scss` and register it in the matching dark bundle.

The portal manifest demonstrates Odoo's own pattern of stripping dark SCSS for some sub-bundles, e.g. `("remove", "mail/static/src/**/*.dark.scss")` inside `portal.assets_chatter_helpers` in `portal/__manifest__.py`.

---

### 4. Branding & house style

#### Logo

The navbar/public-header logo comes from `res_company` via the binary controller (`web/controllers/binary.py:256`, method `company_logo` at `:261`):

```python
# web/controllers/binary.py:256
@http.route([
    '/web/binary/company_logo',
    '/logo',
    '/logo.png',
], type='http', auth="none", cors="*")
def company_logo(self, dbname=None, **kw):
    imgname = 'logo'
    imgext = '.png'
    dbname = request.db
    uid = (request.session.uid if dbname else None) or odoo.SUPERUSER_ID
    if not dbname:
        response = http.Stream.from_path(file_path('web/static/img/logo.png')).get_response()
    else:
        # reads logo_web from res_company (by ?company=<id> or the user's company)
        ...
```

So uploading a logo on the company record (`res.company`, served as `logo_web`) re-skins both the public header (`/web/binary/company_logo`) and the portal navbar (`/logo.png?company=<id>` at `portal/views/portal_templates.xml:18`). `res_company.uses_default_logo` is the boolean the layout checks to decide whether to emit OG/Twitter image meta (`portal/views/portal_templates.xml:47`).

#### Overriding header / footer / copyright

- **Replace the navbar entirely:** inherit `portal.frontend_layout` and `position="replace"` the `<nav>` (or `xpath` into `#top_menu`).
- **Remove the footer / "Powered by Odoo":** set `<t t-set="no_footer" t-value="True"/>` or `<t t-set="no_copyright" t-value="True"/>`, or inherit `web.frontend_layout` and patch the `o_footer_copyright` block (the copyright name carries class `o_footer_copyright_name`).
- **Footer language selector** is itself an inheriting template (`portal.footer_language_selector`, `portal/views/portal_templates.xml:67`) that xpaths *after* `.o_footer_copyright_name` to inject `portal.language_selector` — a clean model for "inject into footer" patches.

#### Injecting custom CSS variables / colors

Two routes:
1. **SCSS-compile-time** (preferred, themes Bootstrap too): set theme variables in your `web._assets_primary_variables` SCSS file, then the Bootstrap-level overrides flow through `bootstrap_overridden.scss`.
2. **Runtime CSS custom properties**: scope rules under `.o_portal` (added by `frontend_layout` when `is_portal`) and set `--bs-primary`, `--bs-body-bg`, etc., for runtime-only tweaks that don't need a recompile.

#### Portal-only vs. website installed

The portal exists precisely so you can brand the customer area **without** the website builder. `portal` depends only on `['web', 'html_editor', 'http_routing', 'mail', 'auth_signup']` — **no `website`** (`portal/__manifest__.py`). Branding is therefore done in code (inheriting templates + asset bundles), not via the drag-and-drop editor.

When `website` *is* installed, it layers its own theme/menu/header system on top of `web.frontend_layout`, and the `oe_structure` drop-zones in `portal_my_home` (`portal/views/portal_templates.xml:208, 233`) become editable in the builder. For a portal-only (no-website) deployment, **stick to the code path** — it's simpler and not overridden by the builder.

---

### 5. The "interactions" framework (`public.interactions`)

Frontend behavior on portal/public pages uses a dedicated lightweight framework, **not** the backend OWL webclient. Each interaction is a class extending `Interaction` (`web/static/src/public/interaction.js:19`), registered in the `public.interactions` registry. The framework scans the DOM for each class's `static selector` and instantiates one per match. (Optional `static selectorHas` / `static selectorNotHas` narrow the match — `:41`, `:52`.)

**Lifecycle** (`web/static/src/public/interaction.js`):

| Hook | Line | When |
|---|---|---|
| `constructor` (sets `this.el`, `this.services`) | `:122`, `:125` | instantiation |
| `setup()` | `:149` | sync init |
| `willStart()` (async) | `:156` | before `dynamicContent` is bound — do RPCs here |
| `start()` | `:163` | after `dynamicContent` is bound |
| `destroy()` | `:170` | cleanup |

**Declarative DOM via `dynamicContent`** — event handlers, dynamic attributes, and sub-component mounting are declared as a selector→directive map; the framework binds and auto-cleans them (`dynamicContent = {}` default at `:110`). Real example (`portal/static/src/interactions/portal_security.js`):

```js
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class PortalSecurity extends Interaction {            // :9
    static selector = ".o_portal_security_body";             // :10  where it mounts
    dynamicSelectors = {                                     // :11  named lazy selectors
        ...this.dynamicSelectors,
        _modal: () => document.querySelector(".modal#portal_deactivate_account_modal"),
    };
    dynamicContent = {                                       // :15  declarative bindings
        ".o_portal_new_api_key":    { "t-on-click.prevent": this.onNewApiKeyClick },     // :17
        ".o_portal_remove_api_key": { "t-on-click.prevent": this.onRemoveApiKeyClick },  // :20
        "#portal_revoke_all_sessions_popup": { "t-on-click": this.onRevokeAllSessionsClick }, // :37
    };
    async onNewApiKeyClick() { /* ... */ }                   // :50
}
registry.category("public.interactions").add("portal.portal_security", PortalSecurity);  // :136
```

`dynamicContent` directives include `t-on-<event>` (with `.prevent`, `.stop`, `.withTarget` modifiers), `t-att-<attr>`/`t-att-class`/`t-att-style`, `t-out`, and `t-component` (mount an OWL component). Selectors are either CSS strings or the special `dynamicSelectors` keys `_root`/`_body`/`_window`/`_document` (`web/static/src/public/interaction.js:66-70`).

**Async RPC example** — `portal_home_counters` fetches the card badge counts (`portal/static/src/interactions/portal_home_counters.js`):

```js
export class PortalHomeCounters extends Interaction {       // :5
    static selector = ".o_portal_my_home";                  // :6
    async willStart() {                                     // :8
        return this.updateCounters();
    }
    async updateCounters() {                                // :21
        const needed = Object.values(this.el.querySelectorAll("[data-placeholder_count]"))
            .map((el) => el.dataset["placeholder_count"]);
        const data = await rpc("/my/counters", { counters: needed });   // :30
        // reveal each [data-placeholder_count='<name>'] card whose count > 0
    }
}
registry.category("public.interactions").add("portal.portal_home_counters", PortalHomeCounters); // :54
```

**Inheritance / extension** — base interactions are subclassed by business modules. `Sidebar` (`portal/static/src/interactions/sidebar.js:9`, **no `static selector` → abstract base**) is extended by `sale/static/src/interactions/sale_sidebar.js` (selector `.o_portal_sale_sidebar`), `account/static/src/interactions/account_sidebar.js` (`.o_portal_invoice_sidebar`), and `purchase/static/src/interactions/purchase_sidebar.js` (`.o_portal_purchase_sidebar`), each adding its own `static selector`. Useful instance helpers on the base: `this.addListener(el, evt, fn)` (`:365`), `this.insert(el, target, position, removeOnClean)` (`:386`), `this.waitFor(promise)` (`:192`), `this.services`, `this.el`.

**File upload** is handled by `portal_composer` (chatter). Its `static selector = ".o_portal_chatter_composer"` (`portal/static/src/interactions/portal_composer.js:12`); a hidden `.o_portal_chatter_file_input` is wired in `dynamicContent` via `"t-on-change": this.onFileInputChange` (`:15-17`, handler at `:111`) — the model to copy for a custom document-upload widget on a custom portal page.

> To add client-side behavior to a custom portal page: (1) write a class extending `Interaction` with a `static selector` matching a class you put in your QWeb, (2) `registry.category("public.interactions").add(...)`, (3) list the JS file in `web.assets_frontend`.

---

### 6. Signature, confirmation dialog, and Sign / Pay / Accept wiring

#### `SignatureForm` (heavy OWL island)

The signature pad is a real OWL component mounted as an island via `<owl-component>`, registered in the `public_components` registry (`portal/static/src/signature_form/signature_form.js`):

```js
export class SignatureForm extends Component {              // :14
    static template = "portal.SignatureForm";              // :15
    static components = { NameAndSignature };               // :16  reuses @web/core signature widget
    // ...
}
registry.category("public_components").add("portal.signature_form", SignatureForm);  // :103
```

The QWeb wrapper passes props as a JSON blob (`portal/views/portal_templates.xml:695`):

```xml
<template id="portal.signature_form" name="Ask Signature">
    <t t-set="signature_form_props" t-value="{
        'callUrl': call_url, 'defaultName': default_name, 'mode': mode,
        'sendLabel': send_label, 'signatureRatio': signature_ratio,
        'signatureType': signature_type, 'fontColor': font_color }"/>
    <owl-component name="portal.signature_form" t-att-props="json.dumps(signature_form_props)"/>
</template>
```

On submit it RPCs `callUrl` and reacts to the JSON response (`signature_form.js:82-97`):

```js
const data = await rpc(this.props.callUrl, { name, signature });   // :82
if (data.force_refresh) {                                          // :83
    if (data.redirect_url) {
        redirect(data.redirect_url);                               // :87
    } else {
        window.location.reload();
    }
    return new Promise(() => {});   // never resolve — page is navigating
}
// else: surface data.error / data.message / data.redirect_url into component state
```

#### How sale wires "Sign" / "Pay" / "Accept"

The sale order portal page renders a Bootstrap modal whose body `t-call`s `portal.signature_form`, pointing `call_url` at the `/accept` route (`sale/views/sale_portal_templates.xml:412`):

```xml
<template id="sale_order_portal_sign_modal" name="Sales Order Portal Sign Modal">
    <form id="accept" method="POST"
          t-att-data-order-id="sale_order.id" t-att-data-token="sale_order.access_token"
          class="js_accept_json modal-content js_website_submit_form">
        <input type="hidden" name="csrf_token" t-att-value="request.csrf_token()"/>
        ...
        <t t-call="portal.signature_form">
            <t t-set="call_url" t-value="sale_order.get_portal_url(suffix='/accept')"/>
            <t t-set="default_name"
               t-value="sale_order.partner_id.name or sale_order.partner_id.commercial_partner_id.name"/>
        </t>
    </form>
</template>
```

The trigger buttons switch label by state (`sale/views/sale_portal_templates.xml:187-208`): `Sign & Pay` when `sale_order._has_to_be_paid()`, else `Accept & Sign`; once signed → `Pay Now`.

The server endpoint is a **`type='jsonrpc'`** route returning the `force_refresh`/`redirect_url` contract the component expects (`sale/controllers/portal.py:313`):

```python
@http.route(['/my/orders/<int:order_id>/accept'], type='jsonrpc', auth="public", website=True)
def portal_quote_accept(self, order_id, access_token=None, name=None, signature=None):
    ...
    return {
        'force_refresh': True,                                          # :359
        'redirect_url': order_sudo.get_portal_url(query_string=query_string),  # :360
    }
```

This `<owl-component>` island + `<form>` wrapper + `jsonrpc`-route-returning-`{force_refresh, redirect_url}` is the **exact recipe to reuse for a custom "Sign / Approve document" portal button.** (Note: a sibling `/reject` route uses `request.redirect(...)`, not the jsonrpc contract — `sale/controllers/portal.py:393`.)

#### `InputConfirmationDialog`

A `ConfirmationDialog` subclass that adds a focused text input + Enter-to-confirm. It declares an extra `onInput` prop, focuses the input, binds `keydown` (Enter → `_confirm`) and `input`, and passes `{ inputEl: this.inputEl }` to the `confirm` callback (`portal/static/src/js/components/input_confirmation_dialog/input_confirmation_dialog.js:4`, `static template = "portal.InputConfirmationDialog"` at `:9`, `_confirm` at the bottom). Used e.g. by `portal_security` for the "type to confirm" deactivation flow. Reuse it for any "confirm by typing X" portal action.

---

### 7. Practical recipe: a custom addon that rebrands the portal

Minimal file layout:

```
my_portal_branding/
├── __manifest__.py
├── __init__.py
├── views/
│   └── portal_templates.xml          # inherit frontend_layout + portal_my_home
└── static/src/
    ├── scss/
    │   ├── brand_variables.scss      # brand SCSS vars (primary_variables bundle)
    │   ├── brand_portal.scss         # light/default rules (assets_frontend)
    │   └── brand_portal.dark.scss    # dark overrides (dark bundle) — NO media queries
    └── interactions/
        └── brand_widget.js           # optional public.interaction
```

`__manifest__.py`:

```python
{
    'name': 'Custom Portal Branding',
    'depends': ['portal'],
    'data': ['views/portal_templates.xml'],
    'assets': {
        'web._assets_primary_variables': [
            'my_portal_branding/static/src/scss/brand_variables.scss',
        ],
        'web.assets_frontend': [
            'my_portal_branding/static/src/scss/brand_portal.scss',
            'my_portal_branding/static/src/interactions/brand_widget.js',
        ],
        # register brand_portal.dark.scss in the matching dark bundle per the workspace dark-mode rule
    },
    'license': 'LGPL-3',
}
```

`views/portal_templates.xml` (rebrand navbar + add a home card):

```xml
<odoo>
    <!-- Swap the navbar logo/brand for your custom house style -->
    <template id="brand_frontend_layout" inherit_id="portal.frontend_layout">
        <xpath expr="//nav[hasclass('navbar')]" position="attributes">
            <attribute name="class">navbar navbar-expand bg-brand o_brand_navbar</attribute>
        </xpath>
    </template>

    <!-- Add a custom card to /my -->
    <template id="brand_portal_my_home" inherit_id="portal.portal_my_home" customize_show="True">
        <xpath expr="//div[hasclass('o_portal_docs')]" position="before">
            <t t-set="portal_client_category_enable" t-value="True"/>
        </xpath>
        <div id="portal_client_category" position="inside">
            <t t-call="portal.portal_docs_entry">
                <t t-set="title">My Documents</t>
                <t t-set="url" t-value="'/my/documents'"/>
                <t t-set="text">View your shared documents</t>
            </t>
        </div>
    </template>
</odoo>
```

Remember (workspace rules): register every XML/SCSS/JS file in the manifest, add new `.py` to `__init__.py`, keep dark-mode in `*.dark.scss` (no `prefers-color-scheme`), and use `<list>`/`Command.*`/`type='jsonrpc'` in any backend code you add.

---

### Key files

| File | Purpose | Anchor |
|---|---|---|
| `addons/portal/__manifest__.py` | Asset-bundle map for the portal (frontend SCSS/JS, primary_variables, bootstrap_overridden); deps list (no `website`) | `assets` dict; `depends` |
| `addons/web/views/webclient_templates.xml` | `web.frontend_layout` — header/footer/wrapwrap, loads `web.assets_frontend` | :38, :44, :58-85, brand_promotion :101 |
| `addons/portal/views/portal_templates.xml` | `frontend_layout` navbar+logo, `portal_layout`, `portal_my_home`, `portal_docs_entry`, `portal_table`, `portal_searchbar`, `record_pager`, `signature_form` | :3, :14, :144, :204, :237, :264, :311, :612, :695 |
| `addons/sale/views/sale_portal_templates.xml` | Real inheriting templates: home card, list page, Sign/Pay modal | :21, :46, :412 |
| `addons/account/views/account_portal_templates.xml` | Invoice/bill cards / list inheritance example | :15 |
| `addons/project/views/project_portal_project_project_templates.xml` | Project/task home card inheritance | :41 |
| `addons/project/views/project_portal_project_task_templates.xml` | `primary="True"` standalone layout variant | :144, :157 |
| `addons/portal/static/src/scss/primary_variables.scss` | Brand/theme SCSS variables (compile-time) | whole file |
| `addons/portal/static/src/scss/bootstrap_overridden.scss` | Bootstrap variable overrides ($body-bg, btn, palette, navbar toggler) | :5, :23, :34, :42-43 |
| `addons/portal/static/src/scss/portal.scss` | Runtime portal CSS rules (`.o_portal`, tables, navbar) | whole file |
| `addons/web/static/src/public/interaction.js` | `Interaction` base — lifecycle, `static selector`, `dynamicContent`, `dynamicSelectors`, helpers | :19, :66-70, :110, :122-125, :149-170, :192, :365, :386 |
| `addons/portal/static/src/interactions/portal_security.js` | Interaction example: selector + dynamicContent + registry | :9, :10, :15, :136 |
| `addons/portal/static/src/interactions/portal_home_counters.js` | Interaction async-RPC example (card counters) | :5, :8, :21, :30, :54 |
| `addons/portal/static/src/interactions/sidebar.js` | Abstract base extended by sale/account/purchase sidebars | :9 |
| `addons/portal/static/src/interactions/portal_composer.js` | Chatter composer + hidden file input upload pattern | :12, :15-17, :111 |
| `addons/portal/static/src/signature_form/signature_form.js` | OWL `SignatureForm`, `public_components` registry, jsonrpc submit contract | :14, :82-97, :103 |
| `addons/portal/static/src/js/components/input_confirmation_dialog/input_confirmation_dialog.js` | `ConfirmationDialog` + text-input subclass | :4, :9 |
| `addons/sale/controllers/portal.py` | `type='jsonrpc'` `/accept` route returning `{force_refresh, redirect_url}` | :313, :359-360 |
| `addons/web/controllers/binary.py` | `/logo.png` / `/web/binary/company_logo` from `res.company` | :256, :261 |
