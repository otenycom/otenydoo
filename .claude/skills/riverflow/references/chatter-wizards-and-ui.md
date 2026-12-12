---
name: riverflow-chatter-wizards-and-ui
description: Technical reference for riverflow models, transition wizards, Save Check, chatter review and Send Email, upload-race prevention, wizard attachments, bounce tasks, and Key Files.
sync_to_knowledge: false
---
# Riverflow — Technical Reference: Wizards, Chatter, and UI

Part of [Riverflow](../SKILL.md).

### Key Models

| Model | Purpose |
|-------|---------|
| `riverflow.workflow` | Workflow definitions |
| `riverflow.state` | State definitions. Credential planning flags on the form since 19.0.1.1274: `counts_as_active_employment` (an employee in the state counts as (possibly) employed for holder credentials, e.g. Agreement Signed / Employed / Offboarding) and `requires_onboarding_credentials` |
| `riverflow.transition` | Transition definitions |
| `riverflow.transition.action` | Transition action handlers |
| `riverflow.service` | Service instances. `_get_template_clone_vals(template_service)` hook for adding fields during template cloning. Template placement fields: `can_be_root_service`, `can_be_child_service` (Booleans, default True), `allowed_subject_model_ids` (Many2many to `ir.model`); `_template_placement_allowed()` shared helper; `_check_template_placement()` validation in `_create_service_member_from_template`. `daily_prio` (Integer, labeled "Priority") controls display order of services with the same deadline in list views and journey timelines — lower numbers first. `supply_time_of_day` (Float, 0.0–23.99, `float_time` widget) records the time of day for services — appointment times (AB), taxi pickup times, train departure times. Visibility on the Supply Order tab controlled by `has_supply_time` workflow flag; shown as "Appointment" (date + time on one row) in the left column for appointment services — a journey parent (`is_journey_parent`) or any non-supply-order service with an appointment date set (`supply_actual_date`), so a proposed slot shows before a journey is armed; supply orders excluded. When set and `daily_prio` is at default (1), auto-syncs to HHMM `daily_prio`. Extended by `crewradar_sign` with `credential_type_id`, `credential_id`, `sign_direct_generate`, and `_prepare_sent_dto()` hook for credential-producing document workflows. Extended by `rivercreds` with `credential_type_group_id` (which credential group the service arranges) and `email_credential_type_id` (default credential type for email-wizard auto-attach; overridable per transition via `action_context` key `email_credential_type_code` — see Transition Action Context). Extended by `crewradar` with `is_service_with_journey` (journey anchor, configured on Template Settings tab only). Document metadata (`sent_dto`, `application_date`) is stored on `rivercreds.credential`, not on the service |
| `riverflow.named.domain` | Named, reusable domain on one model (was `riverflow.auto.add.domain` until 19.0.1.1274). Used by auto-add rules (`domain_id`) and by other modules; the form lists where it is used. |
| `riverflow.auto.add.service` | Auto-add rules. Hooks: `_filter_auto_add_candidates()` (pre-dedup filtering), `_get_service_creation_context()` (context injection at creation). Extended by rivercreds with `credential_type_group_id` and plan-item-aware filtering/linking. |
| `riverflow.state.record` | State tracking per record. Underpins the Radar app view (list + calendar with shortcut banner), used by users to query across different models |
| `riverflow.mail.thread.review.mixin` | Chatter mixin with message classification, internal notes summary, external messages summary |

### Transition Wizard Hierarchy

Transition wizards follow a three-level inheritance chain:

```text
riverflow.transition.wizard (AbstractModel)
  └── riverflow.service.wizard (TransientModel)
        ├── riverflow.service.email.sender.wizard  (+ mail.render.mixin)
        ├── riverflow.enter.train.ticket.wizard
        ├── riverflow.enter.airline.ticket.wizard
        ├── riverflow.service.register.wizard
        ├── riverflow.enter.distance.wizard
        ├── riverflow.verify.trip.locations.wizard
        └── riverflow.set.deadline.tomorrow.wizard
```

**Key extension points** (override in derived wizards):

| Method | Purpose |
|--------|---------|
| `default_get_using_records(defaultValues, records)` | Pre-populate wizard fields from the service being transitioned |
| `update_write_values(record, vals)` | Add wizard field values to the dict that will be written to the service |
| `create_related_records(record)` | Create side-effect records after the service is written (e.g., internal notes) |
| `get_visibility_defaults(transition_id)` | Control field visibility based on the transition |
| `_save_check()` | Return error and warning findings; OK holds until errors are fixed and warnings confirmed. See [Save Check](#save-check-confirm-warnings-before-save) |
| `_after_ticket_attachment_posted(service)` | Hook called after ticket attachments are posted (train/airline wizards). Overridden by crewradar_wilma to trigger AI PDF parsing |

### Dynamic Selection Fields on Wizards

When a wizard mirrors a Selection field from its parent model (e.g., `riverflow.service`), both the base module and inheriting modules can add options via `selection_add`. Hardcoding the selection list on the wizard creates a maintenance hazard: if a new option is added to the service model but not to the wizard, Odoo raises `ValueError` when `_prepare_transition_action` copies the service value as a `default_*` context key and Odoo validates it against the wizard's selection.

**Pattern**: Use a dynamic selection function (`selection="_selection_method_name"`) on the wizard field that reads from the parent model's field at runtime:

```python
use_project_deadline_from = fields.Selection(
    selection="_selection_use_project_deadline_from",
    ...
)

@api.model
def _selection_use_project_deadline_from(self):
    """Mirror the selection from riverflow.service so the wizard always
    accepts every value the service model can store."""
    service_field = self.env["riverflow.service"]._fields["use_project_deadline_from"]
    return service_field._description_selection(self.env)
```

This way the wizard automatically accepts any value the service can store, including options added by `selection_add` in inheriting modules. Inheriting modules no longer need their own `selection_add` on the wizard field.

**UI filtering**: To restrict which options the user _sees_ on the wizard form (while still accepting all values), use the `filterable_selection` widget with a JSON whitelist field (`use_project_deadline_from_options`). Here `use_project_deadline_from_options` is a non-computed `fields.Json(default=list)` populated in `default_get_using_records` and passed via `options="{'whitelist_fname': 'use_project_deadline_from_options'}"`. Note: never add `default=list` to a **computed** `fields.Json` whitelist field (Odoo's initial `onchange()` protects `default_get()` keys from recomputation; see [Views and Wizards Patterns](../../odoo-development/references/views-and-wizards-patterns.md)).

**Structural test**: `riverflow/tests/test_wizard_selection_sync.py` contains a guard test (`test_wizard_selection_is_superset_of_service`) that asserts the wizard selection keys are always a superset of the service selection keys.

**Appointment-style service wizards**: When the wizard has a dedicated appointment date field and should hide the generic **Project deadline** / **Deadline From** row on the transition form, set `use_project_deadline_from_invisible` (and optionally `project_deadline_invisible`) in `default_get_using_records`, and still set `project_deadline` / `use_project_deadline_from` on the service in `update_write_values` (base `update_write_values` skips copying hidden deadline fields from the wizard).

The `action_save` method orchestrates the transition: validates state hasn't changed (optimistic concurrency), calls `update_write_values` to collect vals, writes them to the record, calls `flush_recordset()` to force recomputation of stored computed fields (e.g., `auto_add_trigger` that creates side-effect services), then calls `create_related_records`. For new records (no `records_to_transition_ids`), it creates the service instead and also flushes before `create_related_records`.

**Why `flush_recordset()`**: Odoo lazily flushes stored computed fields. Without explicit flush, side-effect computes (like auto-add service creation triggered by `state_id` change) may not run until a later operation triggers a flush. The explicit flush after write/create ensures all state-dependent computes run immediately, so `create_related_records` sees the complete state.

### In-Wizard Results / Warnings Gate (no self-loop state)

**Superseded for new work by the [save check](#save-check-confirm-warnings-before-save)** (2026-10-03): return the findings from `_save_check()` instead of a reopen with a custom confirm field. The weekly bulk upload below moves in phase 3 of `radar/plans/save-check.md`.

When a transition's action processes a batch (e.g. a bulk document upload) and some items may fail, show the warnings **in the wizard** and let the user retry or confirm — do **not** model this as a back-office "warn" self-loop state.

**Mechanism**: the transition wizard runs its action, renders a per-item results table into a computed Html field (e.g. `result_html`), then:

- If there are warnings and the user has **not** ticked a confirm checkbox (e.g. `confirm_warnings`), the wizard **re-opens** itself — it returns `_reopen_wizard()` (flipping its own state back, e.g. `'done'` → `'upload'`) **instead of** calling `super().action_save()`. The service stays on the from-state; **no transition fires**.
- On a clean batch, or once the user ticks the confirm box, it calls `super().action_save()` to fire the transition normally.

This mirrors the document-import wizard's results view and the credential wizard's warning gate.

**Worked example** — the "Weekly Work Permit Issue Request" bulk-upload transition (`cuneus.weekly.bulk.upload.wizard`, Permits Picked up → Done): drag-drop the scanned permit stack, classify AT vs FB, bind each to its holder; on unreadable/unmatched scans the wizard re-opens with `result_html` populated and does not advance — the weekly service reaches Done only when the batch is clean or HR confirms.

**Design rule** (see [Riverflow — Transitions](../SKILL.md#transitions)): "show warnings and let the user retry/confirm" belongs **in** the wizard (a reopen-with-results gate), not in a workflow self-loop state.

### Save Check: Confirm Warnings Before Save

Built 2026-10-03 (19.0.1.1288), plan `radar/plans/save-check.md` (phases 1
and 2; phase 3 moves three more radar wizards later). Why: at least eight
wizards showed a warning with a confirm checkbox, each in its own way (five
field names, four save behaviours, error versus warning mostly an icon, a
stale tick that let a different warning through).

**Terms.** A *save check* judges a record before a *guarded method* runs
(default `action_save`, the OK button). It returns *findings*: an *error*
holds the save (no checkbox, the message says how to fix it); a *warning*
holds it until the user ticks the *confirmation* "I confirm — save with
these warnings". No `info` level: an info needs no confirmation but would
still stop the first save, so it stays a toast after the dialog closes.

**Server.** `riverflow.save.check.mixin`
(`riverflow/models/riverflow_save_check_mixin.py`); every
`riverflow.transition.wizard` inherits it, and any other model can. A
consumer overrides `_save_check()`, calls `super()` and appends dicts
`{level, message, kind?, subject?, ref?}`. Fields: `save_check_state`
(`warning` / `error`), `save_check_findings` (Json), `save_check_confirmed`.

- **The gate wraps the guarded method on the final registry class.**
  `_register_hook` sets a wrapper on `self.env.registry[model]` for every
  name in `_save_check_methods` (precedent: `base_automation` patches
  `create`); `_unregister_hook` removes it, so a module install in a running
  registry re-wraps the current method. The wrapper is the outermost layer,
  so the check runs before every override, in any load order: an override
  that imports or uploads before its `super()` has not run when the gate
  holds.
- **Once per call, also for a child with its own `_name`.** Odoo puts the
  parent's registry class in the bases of a child class (`add_to_registry`),
  so an override's `super()` reaches the parent's wrapper too. A wrapper
  gates only when `type(self)` is its own class. Test:
  `test_save_check_runs_once_per_call` (also on
  `riverflow.set.deadline.tomorrow.wizard`).
- **The gate, on every call:** no findings → go on (and clear what a hold
  stored); an error → hold; warnings only → go on when they equal the stored
  findings (level, message, subject) and the confirmation is ticked, else
  hold. A hold stores the findings, clears the confirmation, and returns
  `{"type": "ir.actions.client", "tag": "riverflow_save_check_hold",
  "params": {res_model, res_id, state, findings}}`. It returns normally, so
  the transaction commits the findings and a consumer's cache; a `UserError`
  would roll both back.
- **No fingerprint** (Ries): every guarded call checks again, so findings
  are never stale. A consumer with an expensive step caches that step
  itself, keyed by what it reads.
- `action_save_check()` is a "Check now" button: check, store, hold.

**Browser.** `static/src/components/save_check/`: the field widget
`save_check` (errors in a red box, warnings in a yellow box, `subject:
message`) and the function client action `riverflow_save_check_hold`. It
returns nothing, so the action service neither closes the dialog nor opens
anything; it triggers `RIVERFLOW:SAVE_CHECK_HOLD` on `env.bus`.
`static/src/patch/save_check_form_controller_patch.js` reloads the
`FormController` whose `resModel` / `resId` match, so the box and the
checkbox show. After the reload renders, it scrolls the save check box into
view (the bottom of the group when it fits, or the top of the findings when
the list is taller than the dialog), so tall transition wizards never hide a
hold below the visible area.

`save_check_field.scss` (19.0.1.1328, radar pipeline applicants plan, decision
154) draws the checkbox row as the **footer of the yellow box**: checkbox
first, label across both columns, in the `--warning-*` colours that
`.alert-warning` reads (dark mode follows without a `.dark.scss`). Before it,
Odoo drew the row as an ordinary boolean, the label squeezed into the 150px
label column and the checkbox apart from it, and Fred read the first OK on
Cancel Offboarding as "the OK button does not work" (Q138 (a)). The rules
select by field name (`[name="save_check_confirmed"]`, `:has()`), so a form
that carries the three view lines below gets them without a change; the field
stays a real field node, so a bot still ticks it through `oteny.form.session`.

**Views.** Every transition wizard form carries three lines in a group
`name="save_check"`, the **last element of the sheet**, so the findings box
and the confirmation sit right above the OK button (Ries, 2026-10-03: the
user reads the box where they click). The root view
`riverflow.view_transition_wizard_form` has the group; a form that does not
inherit it adds the group itself:

```xml
<group name="save_check">
    <field name="save_check_state" invisible="1"/>
    <field name="save_check_findings" widget="save_check" nolabel="1" colspan="2"
           invisible="not save_check_findings"/>
    <field name="save_check_confirmed" invisible="save_check_state != 'warning'"/>
</group>
```

An inheriting view that adds content to the end of the sheet puts it
`before` `//group[@name='save_check']`, so the box stays last.

`test_every_transition_wizard_form_shows_the_save_check_box` runs on the
full install and names every primary form of a transition wizard without
them. The confirmation is a real field node because a bot can only change a
visible, editable field (`oteny.form.session._assert_amendable`).

**The bot follows the person's path** (Ries: "the user manual for the UI is
the manual for the bot"). `save`, `action_save` → a hold carries the
findings in `params` → `open` the form again with `res_id` (the photo now
shows `save_check_confirmed`) → `set` it, `save`, `action_save`.
`bot_claim` (no one to tick) turns a hold into `{ok: False, reason: <the
messages>}` in `_bot_claim_run_wizard`.

**Consumers** (2026-10-03): the incomplete-children warning
(`riverflow.service.wizard`, phase 1); in radar (phase 2) the credential
upload wizard (rivercreds: the missing document is an error finding;
crewradar_wilma: the Wilma scan, cached per file) and the airline and
train ticket wizards (one batch scan per file set). Phase 3 (later, one at
a time): the weekly bulk upload, the sign document wizard, MFNL Ask Barney.
Out of scope: the billing and salary month wizards and DATEV.

**Tests.** `riverflow/tests/test_save_check.py` (Python, with
`odoo.tests.Form`): hold then confirm, same warnings keep the confirmation,
different findings clear it, an error ignores a tick, one check per call,
the wrapper on the registry class, a clean wizard writes nothing,
`bot_claim`, the bot path, every form has the box. Hoot tests in
`riverflow/static/tests/save_check.test.js`: reload after a hold, numbered
lists, scrolling the box into view, and client-side required-field validation
(`mountView` needs `defineMailModels()` and an `onRpc` answer for
`ir.config_parameter.get_param`, which oteny_shortcut's wide-form toggle
reads).

**Client-side required fields.** On any form view carrying
`save_check_findings`, `save_check_form_controller_patch.js` intercepts
Odoo's `Record._displayInvalidFieldNotification()` so missing required or
invalid fields show as a red error finding inside `.o_riverflow_save_check`
(using the form's field labels, scrolled into view) instead of Odoo's corner
toast. The client finding mutates only `record.data` (never `_changes`, so
it is never written to the server), preserves existing server warnings, hides
`save_check_confirmed` until fixed, and clears automatically once the user
fills the fields. Forms without `save_check_findings` keep Odoo's standard
toast.

**Layout.** The box shows each level (errors red, warnings yellow) in its own alert. Two or more findings of one level are a numbered list, one finding is a plain line (19.0.1.1324, Ries 10-Oct-2026); each item keeps the class `o_riverflow_save_check_error` or `o_riverflow_save_check_warning`.

### Chatter Mixin (`riverflow.mail.thread.review.mixin`)

Every model with the mixin shows the review count and **Mark as Reviewed** in its chatter top bar, with no change to its views; the count comes with the thread data and the bus (`riverflow 19.0.1.1358`). User guide: [Reviewing messages](review-messages.md).

The mixin also copies a message from an outside sender into the Responsible team's Discuss channel. A staff user's message to a colleague of another team is copied by a separate `mail.thread` hook (`models/mail_thread.py`) into the colleague's home team channel, on every record with a chatter. Which messages reach which team channel, and why, is in [Team Channels](team-channels.md).

The mixin extends `mail.thread` and adds message classification used by `riverflow.service` and `crewradar.log.entry`. Key fields:

| Field | Source | Purpose |
|-------|--------|---------|
| `internal_note_ids` | `message_type` in `[comment, email, email_outgoing]` + `subtype_id.internal=True` | Internal dispatcher notes |
| `external_message_ids` | Same message types + `subtype_id.internal=False` | Customer/supplier emails |
| `internal_notes_summary` | Top 3 most recent `internal_note_ids`, plain-text formatted | Shown in list/calendar/form views |
| `external_messages_summary` | Top 3 most recent `external_message_ids` | Shown in list/calendar/form views |
| `most_recent_attachment_id` | Latest attachment across all chatter messages | Used by ticket wizards to detect existing uploads |

**Message classification rules** (`_get_filtered_messages`):

- Only `message_type` in `["email", "comment", "email_outgoing"]` is considered
- `notification` type messages are deliberately excluded from both summaries
- The `subtype_id.internal` flag determines internal vs. external classification
- `mail.mt_note` (subtype id 2) has `internal=True`; `mail.mt_comment` (subtype id 1) has `internal=False`

This classification has a direct impact on how wizard-posted messages should be typed — see "Wizard Attachment Posting" below.

### Wizard Attachment Posting

When ticket wizards (train, airline) post uploaded attachments to the service chatter, two things must happen after `message_post`:

1. **Re-link attachments** from the transient wizard to the service record — Odoo's `_process_attachments_for_post` only re-links attachments from `mail.compose.message`, not from custom wizards. Without re-linking, attachments stay with `res_model='wizard' / res_id=0` and the server-side delete access check fails.

2. **Include file names as body text** — Odoo's JS `showDelete` getter requires `hasTextContent` or 2+ attachments. Without body text, single-attachment messages have no delete button.

```python
att_names = ", ".join(self.attachment_ids.mapped("name"))
service.message_post(
    body=att_names,
    attachment_ids=self.attachment_ids.ids,
)
self.attachment_ids.write(
    {"res_model": service._name, "res_id": service.id}
)
```

**Do not use `message_type='comment'` with `subtype_xmlid='mail.mt_note'`** for these messages. Because of the mixin's classification rules (see above), `comment` + `internal=True` messages are picked up by `internal_notes_summary`, so file-name listings would pollute the top-3 notes. The default `notification` type is deliberately excluded from both summaries. Tradeoff: individual attachment delete buttons work, but the message itself cannot be deleted (notification messages are not editable in Odoo's JS).

Applied in: `riverflow_enter_train_ticket.py`, `riverflow_enter_airline_ticket.py`, and since 19.0.1.1407 the email sender wizard (`_move_uploads_to_service`, below). See also [Views and Wizards Patterns: Wizard Attachments Posted to Chatter](../../odoo-development/references/views-and-wizards-patterns.md#wizard-attachments-posted-to-chatter) for the general Odoo pattern.

**The garbage collection of wizard uploads (19.0.1.1407).** An upload that no code moves stays on the wizard model after Odoo vacuums the wizard: a wizard closed without saving, or a wizard that copies the bytes into its own record (the credential, document import and permit wizards of the apps, which get no code of their own, Ries, 7-Nov-2026). `ir.attachment._gc_wizard_uploads` (`models/ir_attachment.py`, an `@api.autovacuum`, so it runs in the daily "Base: Auto-vacuum internal data" cron) deletes an attachment when its `res_model` is a transient model, `res_field` is empty, it has no `access_token`, `create_date` and `write_date` are more than one day old, and no row outside a wizard points to it. An image pasted into the HTML text of a wizard has an `access_token`, and a sent email or the chatter shows it through `/web/image/<id>?access_token=...`, which no database link reveals, so it stays (Ries, 7-Nov-2026). `_wizard_upload_links` reads the links from the database: every foreign key to `ir_attachment`, minus the tables of transient models and the relation tables whose other side is such a table. So a link that an app adds (a credential document, an import job) keeps the file without code in the app. On the production copy of 27-Oct-2026 that is 23 links, and the first run deletes 2,086 uploads in 30 s; the 31 pasted images stay. oteny_audit audits `ir.attachment`, so each delete writes one snapshot row to the audit log (about 2,100 on the first run). Test: `test_wizard_uploads`.

### Email Sender Wizard (`riverflow.service.email.sender.wizard`)

The email sender wizard is the transition action for `transition_action_email_sender`. It opens a full email composer with template rendering, editable content, recipient management, and file attachments. Used by workflows that need to send outgoing emails as part of a state transition (e.g., taxi supply orders, crew change confirmations, A1 child email services).

**Two-layer content model**: The wizard maintains raw template fields (`subject`, `body`) and rendered/editable fields (`subject_updatable`, `body_updatable`). When a `mail_template_id` is selected, the template is rendered via `mail.render.mixin` with QWeb (body) and inline_template (subject) engines. The rendered output populates the editable fields, which the user can then modify before sending. This allows template-based defaults with full manual override.

**Recipients**: Default recipients come from `service._get_default_recipients()` (chatter followers). When a template is selected, `partner_to` recipients from the template are merged in. The user can add or remove recipients in the wizard.

**Supply order mode**: When `is_supply_order=True`, additional fields appear (supplier, supply date, instructions) and the supplier is automatically added as a recipient. Used by taxi order workflows.

**Attachments**: Template attachments (`mail_template_id.attachment_ids`) are auto-loaded. Users can add/remove files via the `many2many_binary` widget. After `message_post`, `_move_uploads_to_service` moves the files that still belong to the wizard model (`res_model` = the wizard, `res_id = 0`) to the service (19.0.1.1407). Before, a sent file was in the chatter but did not count as an attachment of the service (`message_attachment_count`), and a user who is not an administrator could not read it with their own rights (`ir.attachment._check_access` lets only the creator and administrators read an attachment with `res_id = 0`); the chatter still showed it through its `raw_access_token`. A file of the mail template, and a file that an app already moved (the form that `crewradar_sign` binds to the service), belong to another model and stay. The 19.0.1.1407 post-migrate moved the 8,382 older chatter files of the wizards to the record of their message.

**Attachment warning**: A footer alert "Attachments not yet added" appears when the email body mentions attachment-related keywords but no attachments are present. The keywords are matched via a case-insensitive regex from system parameter `riverflow.email_attachment_warning_regex`. Covers English, Dutch, and German terms (e.g., attach, bijlage, Anhang). The warning reacts live to body edits and attachment changes.

**Email domain restriction**: System parameter `riverflow.restrict_email_recipients_to` (comma-separated domains) restricts outgoing emails to specific domains. If set, recipients with email addresses outside the allowed domains are rejected with an error.

**System parameters**:

| Parameter | Purpose | Default |
|-----------|---------|---------|
| `riverflow.email_attachment_warning_regex` | Regex for body keywords that trigger the attachment warning | `attach\|enclos\|herewith\|bijlage\|bijge\|ingesloten\|meegezonden\|anhang\|anbei\|beigefüg\|beilieg\|anliegend` |
| `riverflow.restrict_email_recipients_to` | Comma-separated email domains to restrict recipients to | (empty -- no restriction) |

**Sending**: On confirm, the wizard calls `service.message_post()` with `message_type="email"` and `subtype_id=mail.mt_comment` (external). Recipients are auto-followed on the service chatter. The `email_layout_xmlid` from the template is used as the email layout.

### Review email bounce

A bounced outgoing email leaves a failed `mail.notification` on the
record that sent it. The team that owns that record gets no task
unless one is opened. The template
`riverflow.template_service_review_email_bounce` (name Review email
bounce, Task workflow, state Not started) is that task. There is no
new workflow. Version `19.0.1.1281`.

The live hook is `mail.thread._routing_handle_bounce`, after the write
that sets `notification_status` to `bounce` and `failure_type` to
`mail_bounce`. The temporary exception that `mail.mail._send` writes
does not open a task.

One open child per bounced `mail.message`
(`bounced_mail_message_id`). A later notification on that message
replaces the same internal note. An open child for that message gets
the new address appended to the sentence. The sentence is
`Bounced email to` and then each recipient as `name <email>`, joined
by a comma. The mail.message id is not in that sentence.
`failure_reason` follows in its own paragraph. The same internal note
is posted on the parent and on the child. The mail body cleaner
drops an unknown data attribute, so the wrapper id is
`riverflow-bounced-mail-message-<id>`. A later bounce finds the note
by that id. A later message gets its own child. A closed child means a
new one. The parent is the record that owns the message. A
`riverflow.service` gets `parent_id`.
Any other owner that can own a service gets `res_model` and `res_id`
and no `parent_id`. The clone copies the template team. The parent's
`responsible_team_id` and today's `project_deadline` are set after the
clone. The notes are `message_type` `comment`, subtype `mail.mt_note`,
with no `partner_ids`.

The note is posted as OdooBot. OdooBot is not a staff user, so the
external message copy would treat the note as outside mail and post it
in the Responsible team channel as `message_type` `email`. That post
can email the channel members. The copy skips `subtype_id.internal`,
so this note does not take that path. See
[Team Channels](team-channels.md).

Archiving the template, or removing its xmlid, turns the feature off.
An open child stays. Nothing new is created and no note is posted.

`riverflow/migrations/19.0.1.1281/post-migrate.py` uses the same
create path. It opens a service only when the bounced message is the
latest `email` or `email_outgoing` on the record and
`mail.message.date` is within 72 hours of the run. A later successful
send, a note, or a tracking message does not qualify. It does not
send email.

The code lives in `~/oteny/otenydoo` and lands on `main`.

Tests: `riverflow/tests/test_review_email_bounce.py`, tag
`test_review_email_bounce`.

### Reset Workflow to XML (`reset_workflow_to_xml`)

Developer tool on `riverflow.workflow` that resets a workflow's states and transitions back to their XML data file definitions. Useful when manual UI changes have drifted from the source XML.

**Button**: "Reset to XML" in the workflow form header (with confirmation dialog).

**Behavior**:

1. Finds all `ir.model.data` entries for the workflow, its states (`riverflow.state`), and transitions (`riverflow.transition`)
2. Scans owning modules + installed dependent modules' XML data files for matching record XML IDs
3. Re-imports matching records via `odoo.tools.convert.xml_import._tag_record` (with `mode='init'`, `noupdate=False`) — selectively re-imports only matching `<record>` elements, avoiding side effects on other records in the same file
4. Re-activates XML-defined states/transitions that were manually archived, unless the XML `active` field's element text is `false` or `0`. The check reads that text only. `eval="False"` has empty text, so the reset turns the button back on. Write `<field name="active">0</field>`. A migration that must keep the button off also writes `active = False` after the reset. Records already flagged as XML-orphans (step 5) are skipped
5. **Archives XML-orphan records** — states/transitions whose `ir.model.data` entry still points at this workflow but whose XML id no longer appears in any of the scanned data files. This is the noupdate-safe orphan cleanup: a workflow file loaded with root-level `noupdate="1"` (e.g. `work_permit_workflow.xml`) is invisible to Odoo's standard `_process_end` orphan deletion, so removing a `<record>` from such a file leaves the database row behind. `reset_workflow_to_xml` closes that gap by archiving the orphans explicitly
6. Archives manually-added states/transitions (those without XML IDs)
7. Logs a summary of changes — counts for "XML records re-imported", "orphan archived", and "manual archived"

**Caller's job — rehoming live services**: archiving a state does not touch `riverflow.service` rows that point at it. When a migration removes a state from XML, the per-workflow post-migrate must re-home any in-flight services to a surviving state *before* calling `reset_workflow_to_xml()` (the helper cannot know the correct target — it's workflow-specific). The full reshape recipe: (1) remove the dropped state/transition `<record>`s from the XML, (2) in post-migrate re-home live services off the dying states to a survivor, (3) **then** call `workflow.reset_workflow_to_xml()` (re-imports field values with `noupdate=False` AND archives the now-orphan records). Always re-home **before** reset, so no service still points at an about-to-be-archived state. A consuming business's own migration history documents this pattern's worked examples in full.

**Cross-workflow re-home (splitting one service off a shared workflow into its own):** when a service type moves onto a **new parallel** workflow while the old states stay alive for other consumers, the migration maps each in-flight instance's `state_id` from the old workflow's states to the equivalent new-workflow states. Writing **`state_id` alone is enough — `riverflow.state.mixin.write` auto-syncs `workflow_id` from `new_state.workflow_id`** (`_sync_workflow_with_state`), so a cross-workflow re-home needs no explicit `workflow_id` write. Discriminate the instances to move by a stable marker (a service tag), not shared-workflow membership, so siblings that legitimately stay on the shared workflow are left untouched. The template that seeds new instances is itself `noupdate="1"`, so the same migration must also force-write its `state_id` + `days_relative_to_project` (the XML change is skipped on `-u`). A consuming business's own migration history documents a worked example of this split in full.

**Tests**: `riverflow/tests/test_reset_workflow.py` — 6 tests covering field restore, transition restore, manual state archive, manual transition archive, re-activate archived state, and error on non-XML workflow.

### Shared Timeline Frontend Components

`riverflow/static/src/components/timeline/` holds the pure timeline building blocks shared by the crew planning timeline (`crewradar`) and the credential planning timeline (`rivercreds`/`crewradar_creds`). Both consumers import from `@riverflow/components/timeline/...`:

| File | Contents |
|------|----------|
| `range.js` | Window/column maths: `getRangeWindow`, `getIntervalUnit`, `snapWindowToColumns`, `computeSnappedGeometry`, `calculateColumns` — the rendered grid is snapped to whole interval boundaries (ISO Monday for weeks, the 1st for months) so week columns match their ISO-week header labels, while the user-chosen dates stay exact |
| `projection.js` | Date-to-percentage bar positioning: `getItemPctPosition`, `getItemPositionStyle` |
| `tracks.js` | Vertical track assignment for overlapping bars: `assignVerticalTracks`, `calculateTrackCount` |
| `row_heights.js` | Row height constants (CRED/CREW) + height helpers for both timelines |
| `timeline_scale_selector.js/.xml/.scss/.dark.scss` | `TimelineScaleSelector` — scale dropdown extending web's `ViewScaleSelector` with a "custom" scale (From/to date pickers, Apply button), optional `minDate`/`maxDate` picker clamping and a 10-year span cap |
| `layout_range.js` | `layoutFromRange` / `rangeParamsFromLayout` — a planning window ⇄ an oteny_shortcut layout: a scale id means "its default window around today", a custom period is fixed `start_date`/`stop_date` or `relative_period {start_month_offset, months}` in whole months from the start of today's month; the view injects its scale map and horizon clamp. (`range_persistence.js`, the localStorage format of the chosen range, was removed on 09-Sep-2026: the planning views no longer remember their range across visits.) |

Hoot unit tests in `riverflow/static/tests/` (`timeline_range.test.js`, `timeline_range_state.test.js`, `timeline_layout_range.test.js`, `timeline_projection.test.js`, `timeline_tracks.test.js`, `timeline_row_heights.test.js`) cover the pure timeline maths. They are registered via the `web.assets_unit_tests` bundle in `riverflow/__manifest__.py` and run in the browser Hoot runner at `/web/tests` — see [Testing Patterns and Frontend Tests § JS Unit Tests (Hoot)](../../odoo-development/references/testing-patterns-and-frontend.md#js-unit-tests-hoot).

Full behaviour documentation (scales, data-horizon clamping, focus-date retention, sticky-left pinning) lives with the main consumer, in its own credential-planning skill.

#### Chatter Mark-as-Reviewed Technical Mechanics (`chatter_review/`)

- `_thread_to_store` returns `unreviewedMessageCount` when requested by the chatter top bar, and `_bus_send_unreviewed_message_count` pushes live count updates over the bus to internal followers when an external reply arrives or messages are marked reviewed.
- `static/src/components/chatter_review/` renders the single action-colored pill (`N to review` + **Mark as Reviewed**) in the chatter top bar (using Odoo SCSS variables for dark-mode compatibility; the legacy service-form review button is removed).
- `last_external_message_review_time` truncates to whole seconds, matching PostgreSQL's `mail_message.date` precision.

### Wizard Upload-Race Prevention (`many2many_binary_upload_patch.js`)

Because Odoo's `many2many_binary` field uploads bytes via the unprotected `http` service and only links attachments via the protected form controller ORM afterward, closing a wizard dialog while an upload is in flight previously crashed with `Component is destroyed` and orphaned the file. `riverflow/static/src/patch/many2many_binary_upload_patch.js` fixes this generically for every wizard:

1. **Prevention**: `Many2ManyBinaryField` renders `BlockingUploadFileInput`, calling `ui.block()` from file selection until `onUpload` finishes linking the attachment (blocking clicks, Escape, and Ctrl+Enter while in flight).
2. **Containment**: Patched `onFileUploaded` checks `status(this) === "destroyed"` first; if a dialog was closed externally (e.g., route change), it displays a sticky warning naming the unattached file instead of crashing.
3. **Browser tour prerequisite guard**: Consuming suites (such as `rivercreds/tests/test_browser_prerequisites.py`) assert that Chrome and `websocket-client` are present so browser tours cannot silently skip.

### Key Files

```
riverflow/
├── models/
│   ├── riverflow_workflow.py          # Workflow definitions (is_recurring, enforce_single_open)
│   ├── riverflow_state.py             # States (is_end_state, bot_login_hold, execute_child_transitions, deadline on entry)
│   ├── riverflow_transition.py        # Transitions (show_in_start_wizard, allowed_subject_model_ids, action_context)
│   ├── riverflow_transition_action.py # Action definitions (sends_email)
│   ├── riverflow_state_mixin.py       # Mixin for workflow-enabled models (_audit_log_remark, _is_started)
│   ├── riverflow_state_bot_mixin.py   # Bot claim, one-live-slot gate, inline drain, login-park resume
│   ├── riverflow_service.py           # Service model, subject cascade, company compute, template placement
│   ├── riverflow_state_record.py      # Unified Radar record
│   ├── riverflow_check_result.py      # Dynamic check results (detail_html, action_label, action_resolve)
│   ├── riverflow_tombstone_mixin.py   # Retire-instead-of-delete mixin
│   ├── riverflow_auto_add_service.py  # Auto-add rules
│   ├── riverflow_team.py              # Responsible teams & Discuss channels
│   ├── riverflow_mail_thread_review_mixin.py # Unreviewed count + bus notifications
│   ├── mail_thread_send_email.py      # Chatter Send Email, Reply All, Forward isolation
│   ├── ir_attachment_wizard_gc.py     # _gc_wizard_uploads autovacuum
│   └── riverflow_save_check_mixin.py  # Save Check confirm-warnings mixin
├── wizards/
│   ├── riverflow_transition_wizard.py # Base transition wizard + _audit_log_remark
│   ├── riverflow_service_wizard.py    # Service transition wizard
│   ├── riverflow_service_email_sender.py # Email sender wizard + _move_uploads_to_service
│   ├── riverflow_mail_reply_wizard.py # Reply All and one-off Forward wizard
│   ├── riverflow_start_service_wizard.py # Unified Add Service / New Service picker
│   ├── riverflow_bulk_transition_wizard.py # Run Transition on many records
│   └── riverflow_move_service_wizard.py # Move service tree
├── static/src/
│   ├── components/
│   │   ├── chatter_review/            # Top-bar "N to review" + Mark as Reviewed pill
│   │   ├── chatter_send_email/        # Send Email / Reply All / Forward chatter buttons
│   │   ├── check_result_tags/         # riverflow_check_result_tags popover widget
│   │   ├── state_record_calendar/     # Radar calendar view
│   │   ├── timeline/                  # Shared timeline frontend components
│   │   └── transition_buttons/        # Unified Add Service & transition button widgets
│   └── patch/
│       ├── kanban_renderer_patch.js   # Kanban drop as transition step
│       ├── kanban_record_patch.js     # Recently changed card highlight
│       └── many2many_binary_upload_patch.js # Blocking upload + destroyed-dialog guard
└── tests/
    ├── test_auto_progress.py
    ├── test_bot_execute.py
    ├── test_bot_one_live_slot.py
    ├── test_chatter_send_email.py
    ├── test_deferred_children.py
    ├── test_kanban_drop.py
    ├── test_recurring_services.py
    ├── test_review_chatter.py
    ├── test_review_email_bounce.py
    ├── test_service_company.py
    ├── test_service_template_placement.py
    ├── test_subject_cascade.py
    ├── test_transition_audit_remark.py
    ├── test_wizard_uploads.py
    └── test_workflow_icons.py
```
