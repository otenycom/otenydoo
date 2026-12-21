# Plan: incoming email inbox and changing a service's subject

Status: draft plan (28-Nov-2026); open questions below wait for interview decisions before build. Modules: `riverflow` (generic incoming alias routing, `riverflow.service.message_new`, and the UI action to set or change a service's subject), plus consumer configuration (for example `crewradar` / `crewradar_cuneus_sign` for the inbox service template, team aliases, and allowed subject models). Related Basecamp to-do: [BC 10502996732](https://3.basecamp.com/5527227/buckets/38887735/todos/10502996732) (*Inbox in Odoo: forward an e-mail or a scanned letter, and it becomes a service on the Radar*, list *Customer Portal* `9758514601`).

## Why

Today, external letters and emails that do not reply to an existing Odoo thread stay in one person's Outlook mailbox or on paper. For example, Dolf received a hardcopy letter from a government agency asking for clarification and replied from Outlook. Other team members cannot see the incoming letter, the reply, or the attachments in the system.

Users want to forward an email or send a scanned paper letter (from the office scanner's scan-to-email feature) into the system so that it becomes a `riverflow.service`. From that service, the user can:

- link the service to the right subject record (for example an employee, a ship, or a log entry);
- reply from the service chatter (`Send Email`) so the team sees the full conversation and later replies land on the same thread;
- reuse the email attachments (for example to file a scanned document as a credential, or let Wilma classify the attachment in a later phase);
- build a lightweight **Employee Personnel File** (Fred & Ries, 21-Dec-2026, `BC 10608431795`): forward incoming HR correspondence (such as an employee complaint sent to `hr@...`) into Odoo as a service linked to that employee and tag it with coarse personnel-file tags (`riverflow.service.tag`).

## Why a dedicated `mail.alias` instead of `catchall@`

In Odoo 19, `mail.thread.message_route()` (`mail/models/mail_thread.py`) bounces every unmatched email sent to `catchall@` using `mail.mail_bounce_catchall` and discards the message. Odoo also forbids creating a `mail.alias` with the same local part as `catchall_alias` on the same `mail.alias.domain` (`mail/models/mail_alias.py`).

Intercepting `catchall@` would require overriding `mail.thread.message_route()` and would expose service creation to every external sender who sees `catchall@` in `Reply-To` headers (including spam and unthreaded out-of-office replies).

Using standard `mail.alias` records is simpler and safer:

- Odoo's mail gateway routes emails sent to a `mail.alias` directly to `riverflow.service.message_new()`, then posts the email body and all attachments onto the new service's chatter.
- `mail.alias` already provides `alias_defaults` (template, responsible team, workflow) and `alias_contact` access control (`everyone`, `partners`, `employees`, `followers`).
- `catchall@` stays dedicated to thread replies and continues to bounce stray external writes.

## Proposed design

### 1. Incoming email to `riverflow.service` (`riverflow`)

- **Alias configuration:** Add `mail.alias.mixin` to `riverflow.team` (or configure `mail.alias` records targeting `riverflow.service` — see Open Question 1). Each alias stores the target service template and `responsible_team_id` in `alias_defaults`.
- **`riverflow.service.message_new(msg_dict, custom_values=None)`:**
  - Read the service template from `custom_values` (from `alias_defaults`) and instantiate the service tree through the standard template-creation path, without requiring a subject (`res_model=False`, `res_id=0`).
  - Set `name` from the email subject (`msg_dict.get("subject")`), falling back to the template name when the subject is empty.
  - Set `responsible_team_id` from `custom_values` (or the alias's team) and let the service start in the template workflow's initial state so it appears immediately in the team's Radar.
  - Return the new `riverflow.service` record. Odoo's `_message_route_process()` then calls `message_post()` on that service with the email body, sender, recipients, and all attachments.
- **Subject-less services in the system (verified in code):**
  - `riverflow.service` already supports `res_model=False, res_id=0`: `_compute_subject()` preserves a root service's subject, `_compute_res_name()` sets `res_name=False`, `_compute_subject_active()` returns `True`, and `riverflow_service_views.xml` already has a `Standalone Services` filter (`[('res_model', '=', False)]`).
  - `riverflow.state.record` handles `res_model=False` safely in `_compute_res_model()` and `_compute_res_name()`, so a standalone service appears on the Radar list. Verify during build that Radar grouping, sorting, and `company_id` computation (`service-company-from-subject`) behave cleanly when `res_model` is empty.

### 2. Set / Change Subject (root record) in the UI (`riverflow`)

When an inbox service arrives without a subject (or sits on the wrong subject), a user needs a clear UI action to attach it to a record (for example an employee, a ship, or a log entry) or move it to another record.

- **Fixed prerequisite on `riverflow.service._set_resource_ref()`:** In `riverflow/models/riverflow_service.py`, `_set_resource_ref()` previously wrote `service.resource_ref.model` instead of `service.resource_ref._name`. Fixed on 28-Nov-2026 to write `service.resource_ref._name` and `0` for `res_id` when clearing, covered by `test_resource_ref_round_trip_and_cascade` in `riverflow/tests/test_subject_cascade.py`.
- **Wizard: "Set Subject" / "Change Subject" (`riverflow.change.subject.wizard`):**
  - Open from the `riverflow.service` form (a button or Action menu entry on top-level non-template services; hidden on child services whose `subject_from == 'default'`, because child services inherit their parent's subject).
  - Show the current subject (if any) and a record picker limited to the allowed subject models (not all `ir.model` records in Odoo). Determine the selectable models from the service's template `allowed_subject_model_ids` when set, or a `riverflow` hook method `_get_selectable_subject_models()` that higher-layer modules (such as `crewradar`) override to list business subject models (for example `hr.employee`, `crewradar.site`, `crewradar.log.entry`, `res.partner`).
  - On confirm, write `res_model` and `res_id` on the root service. `_compute_subject()` automatically cascades the new subject to all child services with `subject_from == 'default'`.
  - Log the subject change in the service chatter (or let `oteny_audit` / tracking record it) so the history stays clear.
  - Guard rails:
    - Refuse the move when `_single_open_uniq` would be violated on the target subject (surface a clear `UserError` instead of a raw database constraint error).
    - Keep `crewradar.move.services.wizard` working for log-entry-specific moves that also repatch `pax_ids` on shared transport legs (or have the generic wizard delegate/refuse when a service has `leg_ids.pax_ids` tied to a log entry).

### 3. Workflow and template (consumer configuration, e.g. `crewradar` / `crewradar_cuneus_sign`)

- Define a simple generic inbox workflow (for example: `New` → `In Progress` → `Done` / `Cancelled`, or reuse an existing generic task/review workflow) and one inbox service template with `allowed_subject_model_ids` covering the allowed target models (or left empty to allow any selectable subject model).
- Configure the `mail.alias` record(s) pointing at that template and the default team(s).

## Out of scope for phase 1

- **Wilma AI attachment classification** (reading a scanned PDF and proposing "Upload as Rijnvaartverklaring on ship X") — tracked as a later phase on [BC 10502996732](https://3.basecamp.com/5527227/buckets/38887735/todos/10502996732).
- **Intercepting unmatched `catchall@` emails** — not part of phase 1 unless decided in Open Question 1.
- **Customer Portal integration** — incoming email inbox works independently of the customer portal.

## Open questions (for the interview)

### Q1. One `inbox@` address, one alias per team, or both?
- **Situation:** Staff and the office scanner need an easy address to send forwarded emails and scanned letters into Odoo. Teams (HR, Operations, Finance) each have a `riverflow.team` record and their own Radar view.
- **Question:** Should we support one `mail.alias` per `riverflow.team` (for example `hr@`, `ops@`, `finance@`), a single shared `inbox@` alias, or both?
- **Recommended:** Add `mail.alias.mixin` to `riverflow.team` so every team can have its own alias (for example `hr@`, `ops@`), plus allow one shared `inbox@` alias that routes to a default triage team. That way both single-inbox forwarding and direct-to-team scanning work with the same mechanism.

### Q2. Who may send to the inbox alias?
- **Situation:** `mail.alias` controls who can trigger record creation (`alias_contact`). Staff send from their company email addresses, while the office scanner sends from a dedicated scanner address (not a staff `res.users` account). External agencies could also email the address if it is open to everyone.
- **Question:** Should the inbox alias accept emails only from internal staff and the office scanner, or from everyone?
- **Recommended:** Restrict the alias to internal staff and an allow-listed scanner address (or `partners` if known contacts may also email it) for phase 1, so spam does not create services on the Radar.

### Q3. Which models can a user pick in "Set / Change Subject"?
- **Situation:** `riverflow.service.resource_ref` currently lists every `ir.model` in Odoo, which makes a raw Reference field unusable for HR and Operations.
- **Question:** Which models should appear in the "Set / Change Subject" wizard in CrewRadar?
- **Recommended:** Expose `hr.employee`, `crewradar.site`, `crewradar.log.entry`, and `res.partner` via a hook on `riverflow.service` overridden in `crewradar`, and respect `allowed_subject_model_ids` when a service template sets it.

### Q4. Flat standalone services or child services under one parent inbox service?
- **Situation:** [BC 10502996732](https://3.basecamp.com/5527227/buckets/38887735/todos/10502996732) mentions creating each message "under one top-level inbox service", while standalone root services (`parent_id=False`, `res_model=False`, `res_id=0`) can each be linked directly to an employee or ship later.
- **Question:** Should each incoming email create its own top-level `riverflow.service` (so its subject can be set to an employee or ship independently), or a child service under a single parent inbox service?
- **Recommended:** Create each incoming email as its own top-level `riverflow.service`. A child service inherits its parent's subject (`subject_from='default'`), so making each email a top-level service lets the user attach it cleanly to the right employee, ship, or log entry and keeps the Radar grouping simple.

### Q5. Which workflow and states should an incoming email service use?
- **Situation:** Every `riverflow.service` belongs to a `riverflow.workflow` with states and transitions.
- **Question:** Should incoming emails use a new minimal workflow (for example `New` → `In Progress` → `Done` / `Cancelled`) or reuse an existing generic service workflow?
- **Recommended:** Use a dedicated minimal workflow (for example *Incoming Message*: `New` → `In Progress` → `Done`, plus `Cancel`) so inbox items have a clear icon, simple transitions, and a clean filter on the Radar.

## Verification plan (when built)

- **Unit tests (`riverflow`):**
  - Sending a simulated RFC2822 email with an attachment through `mail.thread.message_process()` to a configured `mail.alias` creates a `riverflow.service` in the template's initial state, sets `name` from the subject, assigns `responsible_team_id`, and attaches the file to the service's chatter.
  - A follow-up reply to that service's chatter message routes to the same service (not a new one).
  - Unmatched emails to `catchall@` still bounce as before.
  - `_set_resource_ref()` and `riverflow.change.subject.wizard` assign `res_model` and `res_id` on a standalone service, cascade to child services, and block a move that would violate `_single_open_uniq`.
- **Browser check:** Verify the service form shows the "Set Subject" / "Change Subject" action, the picker shows only the allowed models, setting a subject updates the Radar row and subject link, and sending a reply from the chatter works with no console errors.
