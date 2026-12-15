---
name: odoo-views-and-wizards-patterns
description: Odoo 19 view requirement patterns, user feedback channels, XML view patterns, wizard attachment/download/inheritance patterns, and OWL frontend patterns.
---

# Views, Wizards, and Frontend (OWL) Patterns

Part of [Odoo Development](../SKILL.md). Covers centralized requirement booleans, user feedback channels, XML view patterns, transient wizard patterns, and OWL component lifecycle rules.

## View Requirement Patterns

### Centralized `is_required_*` Computed Booleans

When a form view has multiple fields whose `required` attribute depends on complex or shared logic (e.g., type configuration flags, application-phase relaxation, holder applicability), extract the requirement logic into non-stored computed Boolean fields on the model. XML views then use `required="is_required_field_name"` instead of inline expressions.

```python
# Model: centralized requirement logic
is_required_number = fields.Boolean(compute="_compute_is_required_fields")
is_required_country = fields.Boolean(compute="_compute_is_required_fields")

@api.depends("has_number", "has_country", "application_date")
def _compute_is_required_fields(self):
    for rec in self:
        in_application = bool(rec.application_date)
        rec.is_required_number = rec.has_number and not in_application
        rec.is_required_country = rec.has_country
```

```xml
<!-- View: clean required attributes -->
<field name="number" required="is_required_number" />
<field name="country_id" required="is_required_country" />
```

**Benefits**: requirement logic is testable in Python, shared across views (form, list, wizard), and avoids duplicating complex boolean expressions in XML. The `is_required_*` fields are non-stored (no database column) and recomputed on every form load.

Applied in: `rivercreds.credential` (10 `is_required_*` fields for holder applicability, data field relaxation during application phase, validity period). Note: as of 2026-09 only the credential upload wizards bind `required="is_required_number"`; the credential form loads the `is_required_*` fields invisibly but binds none of them, so the model constraints are the only enforcement there.

### Warn on Values, Not on Entry Modes

A record that can be filled in more than one way (an AI read of a
document, values typed by hand, a bulk import) gets one set of checks, on
the values. Do not branch the checks on the entry mode.

- **A blank optional value gives no warning.** A user who types the record
  often cannot fill a value that only the document carries (a BSN, an ENI),
  so a "value missing" warning there is noise the user must click away.
- **A present value is checked**: not found, a name mismatch, another
  record.
- **A blank required value is the `required` / `is_required_*` rule's
  job**, not a warning.
- **Warn about a gap in the result, not about a blank input**: the record
  ends with no holder, or its link is a guess (a fallback lookup).
- **Why not a mode flag** ("manual" vs "AI"): it doubles the rules, and a
  context flag is lost on a queue step or a later re-run of an import job.
- **Watch the reverse check**: a check whose subject is the blank itself
  ("the document names no employer") cannot tell "not read" from "read:
  none named". It needs the reader to state the blank explicitly, or it
  fires on every typed entry.

Applied in: crewradar_cuneus_sign `_compute_a1_anchor_warnings`
(2026-10-03, Ries: "it's just a matter of the values being optional or
not, skipping if blank, validating if present"). The reverse case is still
open there: `_compute_wp_employer_contract_warnings` treats an absent
`nebenbestimmungen_employer` as "names no employer".

### User Feedback Channels: No Ephemeral Chatter, Avoid Toasts and Ad-Hoc Banners

Choose the feedback channel that matches the lifetime of the information (Ries, 08-Dec-2026):

- **Never use chatter (`message_post`) for ephemeral situations.** Chatter is a permanent audit log of completed events (for example an uploaded document's parsed summary or a recorded state transition). Do not post chatter notes for transient blockers, skipped buttons, or missing master data — those clutter history permanently and stay behind even after the user fixes the issue.
- **Discourage toasts (`display_notification`).** Toasts disappear automatically and are too easy to miss. Use persistent, reactive UI (check results, status/note columns) for ongoing states, and raise a blocking `UserError` modal when a user clicks an action that cannot proceed.
- **Discourage ad-hoc banners (`alert-warning` / `alert-success`).** Do not add one-off alert divs to forms or wizards whenever a standardized generic mechanism is available — surface ongoing issues through reactive `riverflow.check.result` rows, existing list status/note columns (such as `riverflow.service.tracked.group.status_note`), or standard read-only comparison fields.

## XML View Patterns

### Developer-only server action (debug menu)

A server action bound to a model's Action (cog) menu but visible only in
developer mode: restrict it with `group_ids` referencing `base.group_no_one`.
In Odoo 19 the field on `ir.actions.server` is **`group_ids`**, not `groups_id`
— using the old name raises `ValueError: Invalid field 'groups_id'` and the
registry fails to load.

```xml
<record id="action_recompute_subject_debug" model="ir.actions.server">
    <field name="name">Recompute Subject (debug)</field>
    <field name="model_id" ref="model_riverflow_service"/>
    <field name="binding_model_id" ref="model_riverflow_service"/>
    <field name="group_ids" eval="[(4, ref('base.group_no_one'))]"/>
    <field name="binding_view_types">list,form</field>
    <field name="state">code</field>
    <field name="code">
        if records:
        records.action_recompute_subject_debug()
    </field>
</record>
```

Use this for profiling/diagnostic actions (e.g. force-recompute a stored
compute on the selected records, then capture it with the UI profiler) without
exposing the action to ordinary users.

### Odoo 19 Syntax Changes

```xml
<!-- Odoo 19: Use <list> not <tree> -->
<list string="Entries">
    <field name="name"/>
    <field name="date"/>
</list>

<!-- No <data> wrapper needed -->
<record id="view_entry_list" model="ir.ui.view">
    <field name="name">entry.list</field>
    <field name="model">crewradar.log.entry</field>
    <field name="arch" type="xml">
        <list>
            <field name="name"/>
        </list>
    </field>
</record>
```

### `<i class="fa ...">` Must Have Accessible Text

Odoo 19's `ir_ui_view` validator emits a WARNING when an `<i>` with a `fa` class has no accessible text:

```
A <i> with fa class (fa fa-exclamation-circle) must have title in its tag,
parents, descendants or have text
```

This warning lands in `ir_logging` on Odoo.sh dev builds and turns them red even though the view loads fine. Self-closing icons with the label as a sibling **do not** satisfy the rule — the validator looks at the `<i>` element's own tag/parents/descendants, not adjacent text:

```xml
<!-- ✗ WARNING: <i> has no text/title and the label is a sibling, not a descendant -->
<div class="alert alert-danger" role="alert">
    <i class="fa fa-exclamation-circle" />
    <strong>Cannot generate yet.</strong> Required fields are empty.
</div>

<!-- ✓ Add title + role + aria-label so screen readers and the linter see the icon's purpose -->
<div class="alert alert-danger" role="alert">
    <i class="fa fa-exclamation-circle" title="Warning" role="img" aria-label="Warning"/>
    <strong>Cannot generate yet.</strong> Required fields are empty.
</div>
```

`role="alert"` on the parent does **not** silence the warning — it's the `<i>` itself that needs an accessible label.

### Adding Files to Module

When creating new files, update the module configuration:

**Python files** - Add to `__init__.py`:

```python
# models/__init__.py
from . import crewradar_log_entry
from . import crewradar_site
from . import new_model  # Add new model
```

**XML files** - Add to `__manifest__.py`:

```python
# __manifest__.py
{
    'data': [
        'security/ir.model.access.csv',
        'views/existing_views.xml',
        'views/new_views.xml',  # Add new view file
        'data/new_data.xml',    # Add new data file
    ],
}
```

### Per-record scoped Selection options (`filterable_selection` + `whitelist_fname`)

A `Selection` field's options are resolved once per `fields_get` (per view load), **not per record** — so a `selection=` function cannot return options based on the specific record being edited. To scope the *shown* options per record, keep a broad base selection and filter it in the widget with the `filterable_selection` field widget:

```python
# Base selection: broad (a superset). A dynamic function keeps it maintenance-free —
# here it derives from another model's own selection so new values appear automatically.
some_type = fields.Selection(selection="_some_type_selection")

# Per-record whitelist the widget reads. Json so record.data[fname] is a JS array.
some_type_whitelist = fields.Json(compute="_compute_some_type_whitelist")

@api.model
def _some_type_selection(self):
    values = self.env["other.model"].fields_get(["kind"])["kind"]["selection"]
    return [(v, label) for v, label in values if v not in ("excluded",)]

@api.depends("driver_field")
def _compute_some_type_whitelist(self):
    allowed = {v for v, _ in self._some_type_selection()}
    for rec in self:
        rec.some_type_whitelist = sorted(allowed & rec._values_valid_here())
```

```xml
<!-- The whitelist field must be present (invisible) so it loads into record.data -->
<field name="some_type_whitelist" invisible="1"/>
<field name="some_type" widget="filterable_selection"
       options="{'whitelist_fname': 'some_type_whitelist'}"/>
```

The widget (`web/…/fields/selection/filterable_selection_field.js`) shows only options whose value is in `record.data[whitelist_fname]`, **always keeping the currently-stored value** even if outside the whitelist (so existing data never disappears). It also accepts `whitelisted_values` / `blacklisted_values` (static arrays) instead of a field name. Because a whitelist can only narrow the visible options — never enforce them at other entry points — pair it with a runtime guard where the value is consumed (e.g. an `@api.constrains`, or a client-side check before acting on it). Real example: `oteny_shortcut` scopes `ir.filters.shortcut_view_type` to the view types a filter's model actually has.

**Pitfall — never combine `compute=` with `default=list`:** On a new form or wizard, Odoo's initial `onchange()` (`addons/web/models/models.py`) adds every field returned by `default_get()` into `env.protecting()` before running `record.modified()`. Putting `default=list` on a **computed** `fields.Json` whitelist field causes `default_get()` to return `[]` and protects the field from recomputation, so the compute method never runs on open and the dropdown shows only the single current value. Reserve `default=list` for non-computed `fields.Json` fields populated in `default_get()`.

## Comments and Formatting

- **Write comments for the next reader of the business logic.** The reader codes at a
  professional level; the comment says the purpose of the code and why it is as it is
  (the business reason, the consideration, the trap it avoids). Do not narrate what the
  code does, unless the code is complex or uses a trick.
- **Keep existing comments**, unless they are no longer true. When you refactor, update
  the comments that describe the changed code.
- **Keep existing indentation and line breaks.** Python is formatted with Black; do not
  reformat code you did not change.

## Backend Record Links in an Html Field

Odoo 19's router builds a record URL with no action path as
**`/odoo/m-<model>/<id>`** (`web/static/src/core/browser/router.js`, the
`path.push(\`m-${model}\`)` branch). A plain anchor with that href is clickable
anywhere an Html field is rendered:

```python
Markup('<a href="/odoo/m-%s/%s">%s</a>') % (record._name, record.id, record.display_name)
```

Do not reach for `_get_html_link()` here. That helper emits
`<a href=# data-oe-model=... data-oe-id=...>`, which only becomes clickable
where the chatter's link handler is present — it is inert in an ordinary Html
field on a form.

The reverse holds for a **message body**. Inside any `mail.message` rendered by
the mail Message component — the chatter **and** a Discuss channel — the
backend store's `handleClickOnLink`
(`mail/static/src/core/web/store_service_patch.js`) opens a
`data-oe-model` / `data-oe-id` link as a form. So `_get_html_link()` is the
right helper for a link inside a channel post (riverflow's team channel copy).
The mail sanitizer stores it as `<a href="#" data-oe-model="…" data-oe-id="…">`
(double quotes) and drops styles such as `border-left`; a test that looks for
the link must match that sanitized form.

`crewradar.issue.mixin.get_record_link()` wraps this, and its `issues_details`
renderer shows the pattern for mixing trusted and untrusted text: an issue may
supply `description_html` (markup our own code built, emitted as-is) or
`description` (plain text, escaped through `Markup("%s") % value`). Keeping the
two keys separate means checks written before the field became Html keep
rendering correctly, and no caller can inject markup by accident.

## Hiding "Create" for one target model on every screen

To stop users creating records of one model (say `res.partner`) from any
dropdown, do not add `options="{'no_create': True}"` field by field. That misses
Odoo's own screens (mail composer, Add followers, Sign, invoices) and every
field added later.

Odoo already hides every create option when the user lacks the `create` right
on the target model. The view compiler marks each editable many2one/many2many
field, and the root of each embedded x2many list, with `model_access_rights`;
`ir.ui.view._postprocess_access_rights` then turns that marker into
`can_create` (field) or `create` (embedded list) on **every** `get_view` call,
after the view cache. The web client reads those attributes for "Create 'x'",
"Create and edit...", the "New" button in "Search More..." and the new row of
an embedded list.

When the access-rights lever is closed (for example nearly every user is an
Administrator, and `base.group_system` implies `base.group_partner_manager`),
override that one method:

```python
def _postprocess_access_rights(self, tree):
    if tree.get("model_access_rights") == "res.partner":
        return super()._postprocess_access_rights(tree)  # the model's own screens
    # Collect before super(): it pops the marker.
    nodes = tree.xpath("//*[@model_access_rights='res.partner']")
    tree = super()._postprocess_access_rights(tree)
    for node in nodes:
        node.set("can_create" if node.tag == "field" else "create", "False")
    return tree
```

- `can_write` stays computed, so tag editing and opening the record keep working.
- On a many2many list, "Add a line" still picks existing records: the x2many
  field gates it on the "link" right, not on "create".
- The chatter recipient field (`@mail/core/web/recipients_input`,
  `RecipientsInput.getAutoCompleteSources()`) is not a view field and is not
  reached; patch it in JS and drop the option with class
  `o_m2o_dropdown_option_create`. Note that the chatter then does **not** send
  to a typed address without a partner: `/mail/message/post` resolves
  `partner_emails` with `no_create` and silently drops what it cannot find.
- Worked example: crewradar 19.0.10.80 (`crewradar/models/ir_ui_view.py`).

## Wizard File Download via act_url

When a wizard needs to trigger a file download AND close the dialog, use `ir.actions.act_url` with the `close` flag. Without `close: True`, the dialog stays open because Odoo's `_executeActURLAction` in `action_service.js` only dispatches `act_window_close` when `action.close` is truthy.

```python
def action_download(self):
    attachment = self.env["ir.attachment"].create({
        "name": "output.pdf",
        "datas": base64.b64encode(pdf_bytes),
        "mimetype": "application/pdf",
        "res_model": self._name,
        "res_id": self.id,
    })
    return {
        "type": "ir.actions.act_url",
        "url": f"/web/content/{attachment.id}?download=true",
        "target": "new",
        "close": True,
    }
```

**`target` values** for `act_url` (from `action_service.js`):

- `"self"` — navigates the current window (`location.assign`); for file downloads the browser downloads without navigating away
- `"new"` — opens a new tab/window via `window.open`; respects `close` flag for dialog handling
- `"download"` — opens a new tab/window; no `close` flag handling

**`close` flag** (only effective when target is not `"self"` or `"download"`):

- `True` — dispatches `act_window_close` after opening the URL, which closes the wizard dialog and refreshes the parent view
- Falsy/absent — calls `options.onClose()` if available, but the dialog may stay open

**Non-wizard buttons** (e.g., form view button actions) don't need `close: True` since there's no dialog to close. The `rivercreds.credential.action_download_combined_pdf()` pattern uses `target: "new"` without `close` because it's a form button, not a wizard.

Applied in: `sign_document_wizard.py` (`_download_combined_pdf`).

## Wizard Attachments Posted to Chatter

When a TransientModel wizard uploads attachments and posts them to a record's chatter via `message_post(attachment_ids=...)`, Odoo's `_process_attachments_for_post` only re-links attachments whose `res_model` is `'mail.compose.message'` or `'mail.scheduled.message'`. Wizard-originated attachments (e.g., `res_model='my.wizard'`) are **not** re-linked and remain orphaned with `res_id=0` after the wizard is garbage-collected.

This causes two problems:

1. **Server-side delete fails**: `_has_attachments_ownership` checks `has_access("write")` on the attachment's `res_model`/`res_id` -- a non-existent wizard record fails this check.
2. **Client-side delete button hidden**: Odoo's JS `showDelete` getter requires `hasTextContent` or 2+ attachments. A `message_post` without `body` and with a single attachment has no delete button. The message itself is also undeletable because `notification` type messages are not editable.

The fix (follows the pattern in `purchase_order.py`):

```python
# Include file names as body so showDelete works for any attachment count
att_names = ", ".join(self.attachment_ids.mapped("name"))
service.message_post(
    body=att_names,
    attachment_ids=self.attachment_ids.ids,
)
# Re-link from wizard to the target record
self.attachment_ids.write(
    {"res_model": service._name, "res_id": service.id}
)
```

**Do not use `message_type='comment'` with `subtype_xmlid='mail.mt_note'`** for these attachment messages. The riverflow mixin's `internal_notes_summary` field picks up all `comment` + `internal=True` messages into the top-3 summary, so file-name listings would pollute it. The default `notification` type is deliberately excluded from both `internal_notes_summary` and `external_messages_summary`. The tradeoff: individual attachment delete buttons work, but the message itself cannot be deleted (notification messages are not editable in Odoo's JS).

Applied in: `riverflow_enter_train_ticket.py`, `riverflow_enter_airline_ticket.py`, and the email sender wizard (`_move_uploads_to_service`, riverflow 19.0.1.1407). A wizard that copies the bytes elsewhere and does not move its upload needs no code: riverflow's `ir.attachment._gc_wizard_uploads` deletes a wizard upload that nothing holds after one day ([Riverflow — Wizard Attachment Posting](../../riverflow/references/chatter-wizards-and-ui.md#wizard-attachment-posting)).

## Hidden Wizard Fields Must Live in the View XML

Any `TransientModel` field populated in `default_get()` or `onchange()` that `create()` or an action method relies on must appear in the wizard form XML (`<field name="..." invisible="1" force_save="1" />`). Odoo's web client only sends fields declared in the view on `web_save`; an omitted field triggers a second `default_get()` inside `create()` — which on multi-worker production can execute on a different HTTP worker and create a second record or attachment that disagrees with the preview shown in the dialog.

When `default_get(fields)` runs expensive or side-effecting logic (such as rendering a draft PDF), gate it on whether one of the produced fields is actually in `fields`. Even when a hidden field is present in the view, `create()` still calls `default_get()` for any other model fields omitted from the view.

Test wizard round-trips with `odoo.tests.Form(Wizard)` (not only `Wizard.create(Wizard.default_get(list(Wizard._fields)))`): `Form` reads the compiled XML view and catches missing hidden fields that raw `default_get` tests hide.

## Inheriting Transient Wizards Need Their Own `ir.model.access`

A wizard created with `_name = "x.new.wizard"` **and** `_inherit = "base.wizard"` is a **new model** (prototype inheritance), not an extension of the base. It does **not** inherit the base wizard's `ir.model.access` rules — it needs its own row, or non-superuser users hit *"You are not allowed to access '…' (x.new.wizard). No group currently allows this operation."*

Grant access matching the sibling wizards in the same flow (auto-generated model xmlid is `model_` + the dotted name with dots → underscores):

```csv
crewradar_cuneus_sign.access_crewradar_cuneus_sign_wp_waive_wizard,access_crewradar_cuneus_sign_wp_waive_wizard,crewradar_cuneus_sign.model_crewradar_cuneus_sign_wp_waive_wizard,base.group_user,1,1,1,1
```

This is easy to miss because **tests run as superuser, which bypasses ACLs entirely** — a wizard test that passes in CI can still fail for real users. See [Testing Patterns and Frontend Tests](testing-patterns-and-frontend.md#acls-are-bypassed-by-superuser--add-a-non-superuser-access-test) for the regression-test pattern. Real example: `crewradar_cuneus_sign.wp.waive.wizard` (Waive Work Permit Renewal) shipped without an ACL; the gap only surfaced when an HR user opened the transition. Second example: `crewradar_cuneus_sign.appointment.email.wizard` (Request AB) — same gap, caught by a `with_user(base.group_user)` create test.

## Subclassing a wizard into a new model — re-declare inherited Many2many fields

Giving a wizard a **new `_name`** with `_inherit = "some.base.wizard"` (prototype inheritance) creates a **separate model** that **copies** every field of the base, including its Many2many fields. Two failure modes appear at registry setup (`_setup_fields`), *before* any test runs:

1. **`Table name '…_rel' is too long`** — a base m2m **without** an explicit `relation=` derives its junction-table name from the *new* model's table (`{model_table}_{comodel_table}_rel`). Long client model names (e.g. `crewradar_cuneus_sign_appointment_email_wizard`, 46 chars) push this past Postgres's **63-char** limit.
2. **`Many2many fields A and B use the same table and columns`** — a base m2m **with** an explicit `relation=` (shared table name) can't be reused by a second model, because the `column1` FK would reference two different models.

**Fix:** re-declare the offending inherited m2m fields on the subclass with a **short, unique explicit `relation=`** (and `column1`/`column2`), keeping any inherited `compute`. Only m2m fields need this; auto-named m2m to short comodels that still fit, and non-stored computed m2m (no table), are fine. Example — `crewradar_cuneus_sign.appointment.email.wizard` subclassing `riverflow.service.email.sender.wizard` re-declares `records_to_transition_ids`, `tag_ids`, and `attachment_ids`:

```python
records_to_transition_ids = fields.Many2many(
    "riverflow.service",
    relation="appt_email_wiz_service_rel",
    column1="wizard_id", column2="service_id",
    string="Services to Transition",
)
```

The base `riverflow.service.wizard` even flags `records_to_transition_ids` as `# to be overridden` for this reason. (Also add the new model's `ir.model.access` row — see the section above.)

**The form view must be `mode="primary"`.** When the subclass reuses the base wizard's form via `inherit_id`, set `<field name="mode">primary</field>` on the view. A default (extension) inheritance is resolved against the **parent view's model**, so the web client silently **drops the subclass's own fields** (they don't exist on the parent model) — the wizard opens but the new fields are invisible, even though a server-side `env[child].get_view(view_id=...)` resolves them (it validates against the child model, masking the bug). Real example: `view_wp_request_ab_wizard_form` inherits the primary `view_service_email_sender_form` for the `crewradar_cuneus_sign.appointment.email.wizard` model; without `mode="primary"` its `appointment_date`/`appointment_time` never rendered. The sibling `view_wp_at_applied_wizard_form` / `view_wp_upload_permit_wizard_form` show the correct pattern (`mode="primary"` + `inherit_id`). Extension mode only works when the parent view shares the same model (or its base) — e.g. Book AB, whose parent is itself a `riverflow.service.wizard` extension.

## Frontend (OWL) Patterns

### OWL draws only on an animation frame — a hidden page draws nothing

OWL's scheduler renders inside `requestAnimationFrame`, and it captures that
function once, when `owl.js` loads (`Scheduler.requestAnimationFrame`). A hidden
page gets no animation frames (0 in 1.5 s, measured 8-Oct-2026), while timers
and network calls still run: the RPCs finish, but the screen never draws. This
stalled AI-agent walks in the Claude desktop app's built-in browser whenever the
pane was hidden behind another panel. Fix, for local development servers only:
`riverflow/static/src/core/hidden_page_animation_frames.js`, prepended to
`web._assets_core` (before `owl.js`); on `localhost` / `127.0.0.1` / `::1` a
frame requested while the page is hidden falls back to a 16 ms timer, and pending
frames move between the two modes on `visibilitychange`. Production is never
served from localhost and keeps the browser's behaviour. A patch of
`window.requestAnimationFrame` that loads after `owl.js` has no effect on OWL.
Agent procedure (condition waits, no fixed waits): radar
`.claude/skills/crewradar-development/references/browser-walk.md`.

### Async work must check the component is still alive

`useService("orm")` returns a **protected** service: once the component is destroyed, every call rejects with `Component is destroyed` (before the call) or never resolves (after it). `useService("http")` is **not** protected, and neither is `useFileUploader`, which sits on it. So an async chain that starts on `http` and later touches `orm` can run its second half on a dead component. The stock case is `FileInput` + `Many2ManyBinaryField`: the file posts through `http`, and when the response lands after the dialog closed, `onUpload` links the attachment through the form controller's ORM and raises `Component is destroyed`; a second `TypeError: Cannot set properties of null (setting 'value')` follows because OWL nulls `useRef` elements on destroy. Users saw it as a red "Odoo Client Error" popup after clicking OK, Send, Import or Escape before the file tile appeared, and the file was lost (three wizards, June to September 2026).

Two rules, both in `riverflow/static/src/patch/many2many_binary_upload_patch.js`:

- **After an unprotected await, check `status(this) === "destroyed"`** (`status` from `@odoo/owl`) before touching props, refs or the record; on a dead component report (the `notification` service is unprotected and still works) and return.
- **Block the UI for the whole modal-length operation** (`useService("ui")`, `block()` in a `try`, `unblock()` in `finally`): the overlay stops clicks and the hotkey service ignores Escape while blocked, so the dialog cannot be closed under the operation in the first place.

Proof pattern: a browser tour that holds the upload response (patch `browser.fetch` from `@web/core/browser/browser`, not `window.fetch`, which is bound at module load), closes the dialog under it, and asserts the warning and no error dialog (`rivercreds/static/tests/tours/document_import_upload_race_tour.js`). The upstream fix, a `status` check in `FileInput.onFileInputChange` with a Hoot test, is [odoo/odoo#286831](https://github.com/odoo/odoo/pull/286831).

### A cache shared by components must not hold a `useService` promise

The same protection bites a module-level cache. A promise from
`useService("orm")` stays pending forever once its component is destroyed, so a
`Map` or module variable that keeps that promise for the page (one request per
model, one per session) strands every later component that awaits it — the
form or field simply never renders, with only `onWillStart's promise hasn't
resolved after 3 seconds` in dev mode. Load a shared cache through the unbound
service (`this.env.services.orm`) and keep `useService` for work that belongs to
one component. A setting the client needs on every page belongs in the session
info (`ir.http.session_info` override, read as sudo) rather than in a cached
RPC: no request, no access check for users without the Settings right.
Incident and fix: oteny_shortcut 19.0.1.246 (`x2many_field_patch.js`,
`form_wide_toggle.js`, `models/ir_http.py`); the browser tour
`riverflow_team_form_opens` reproduces it, server-side tests cannot.

### Selection fields in JS `relatedFields` must declare `selection`

For an `x2many` field widget that defines `relatedFields` (for example a `many2many_tags` subclass), `Field.parseFieldNode` passes those descriptors straight into `views.default.fields` instead of copying metadata from `models[comodel].fields`. When a record arrives with value `false` — which `SampleServer` always emits for co-model fields outside `id`, `display_name`, and `color` on any empty `sample="1"` list or kanban view — `parseServerValue` calls `field.selection.find(...)` and crashes with `TypeError: Cannot read properties of undefined (reading 'find')` if `selection` was omitted. Always include `selection: [["key", _t("Label")], ...]` on any `{ name, type: "selection" }` entry in `relatedFields` (matching core `many2many_avatar_resource_field.js`), and add a Hoot test that mounts an empty `<list sample="1">` view. Incident and fix: `riverflow/static/src/components/check_result_tags/check_result_tags_field.js` (Oops Log 37, 15-Dec-2026).
