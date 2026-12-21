---
name: riverflow-deadlines-bulk-and-auto-add
description: "Service deadlines, deadline-on-entry, weekend rule, bulk deadline and transition runs, Radar view shortcuts, auto-add rules, and single-open reopen in riverflow."
---
# Riverflow — Deadlines, Bulk Operations, and Auto-Add

Technical reference for riverflow service deadlines, deadline-on-entry calculation, weekend shifting, bulk updates and transitions, Radar shortcuts, auto-add rules, and single-open reopen.

Part of [Riverflow](../SKILL.md). For service template placement, subject cascade, and child cascades, see [Services, Templates, and Child Cascades](services-deadlines-and-cascades.md).

### Service Deadlines

Service deadlines are computed from a `project_deadline` plus an optional `days_relative_to_project` offset, controlled by `use_project_deadline_from`:

| `use_project_deadline_from` | Behavior |
|---|---|
| `self` | Deadline is the `project_deadline` directly (manual/calendar-set date) |
| `credential_appointment` | Deadline is the appointment date of the task's newest active credential that has one (`application_appointment_date`; radar: the AT Appointment Book AB records), today when none (rivercreds extension, 19.0.3.318). The work permit's AB Booked state follows it. |
| `root` | Deadline is computed from the root (top-level) service's deadline + offset |
| `root_appointment` | Deadline is computed from the root service's `supply_actual_date` (appointment date) + offset. Falls back to root's deadline when no appointment date is set. Used by child services that must track a fixed appointment date even as the root's deadline changes during workflow progression (e.g., AB Appointment under Arrange Work Permit). The form shows the root's appointment date with its time next to it (`root_service_appointment_date`, `root_service_appointment_time`; the time is hidden when 0, not set), so nobody types the time in a note that can disagree with it (19.0.1.1387), in one row labelled "Appointment". A field in a form row (`o_row`) with the class `o_field_fit_content` is as wide as its value, so the next field follows right after it (`static/src/scss/form_fields.scss`; Odoo gives a field in an editable row `flex: 1 1 auto; width: 0 !important`) (19.0.1.1389). |
| `creation` | Template-only: at clone time, `_create_service_member_from_template` materializes `project_deadline = today + days_relative_to_project` and stores the cloned service in `"self"` mode with a concrete date. The template itself keeps no deadline. Used by employee/ship auto-add templates (e.g., `days_relative_to_project=1` gives a next-day deadline). |
| `log_entry_start` | Deadline is computed from the log entry's start date + offset (crewradar extension) |
| `log_entry_end` | Deadline is computed from the log entry's end date + offset (crewradar extension) |
| `credential_renewal_marker` | Deadline tracks the linked credential plan slot's `renewal_action_date` — the renewal point (`expiry − renew_before_expiry_days`), left **unclamped** (not clipped to the plan window, unlike the timeline's `renewal_marker_date`), so a permit valid past the forward horizon still dates the task at its true future renewal point instead of degrading to today. Falls back to today when the slot has no renewal point (permit missing / initial; crewradar_creds then anchors that case at a future contract start). Used by the DE Work Permit auto-add so the renewal task is dated at the start of the credential's renewal window (rivercreds extension). |

When `use_project_deadline_from != "self"`, the field `is_days_relative_to_project_applicable` is True and the deadline is computed automatically. Calendar drag-and-drop triggers `_inverse_deadline` which switches to `"self"` mode, preserving the manually chosen date.

**A deadline on the appointment day is hidden** (`19.0.1.1391`, narrowed in `19.0.1.1437`). The computed field `is_deadline_on_appointment` is True when Deadline From is one of `_appointment_deadline_modes()` (`root_appointment` in riverflow, and `credential_appointment`, which rivercreds adds) and the template of the service puts the deadline on the appointment day (day 0). A template with days before or after the appointment keeps the fields editable, also when the service is set to day 0 (Thijs, 16-Nov-2026). For such a service the form shows the appointment and hides Deadline, Priority, Deadline From, the days and Weekend. Debug mode shows them: each hidden field has a twin with `groups="base.group_no_one"` that shows only while the flag is set. Why: the deadline moves only with the appointment. A typed date switched the service to `"self"`, so it stopped following a later change of the appointment, and the form showed the appointment date twice (radar copy of 3-Nov-2026: HR typed 13 deadlines on booked work permit services). It is no block: a calendar drag or a write still changes the deadline (Ries, 3-Nov-2026). A module that adds a mode that follows an appointment adds it to `_appointment_deadline_modes()`. Tests: `test_deadline_follows_appointment`.

**A form can show the workflow of a linked record in its header** (radar: a credential shows its service, 21-Nov-2026). The two header widgets act on the record of the form (`props.record`). For a linked record, give the form two computed fields from that record: `record._linked_transition_buttons_json()` (the buttons JSON with `res_model`, `res_id`, `layout` `form_header` and `reload_on_close`), shown with `widget="transition_buttons"`, which then runs each transition on the linked record and loads the form again; and its `state_id_statusbar_json`, read by `widget="riverflow_statusbar"` on a Many2one to its state with `options="{'statusbar_json_field': '<field>'}"`. Name the linked record above the states with the option `caption_field` of `riverflow_statusbar` (22-Nov-2026): a Many2one to the linked record, kept in the view with `invisible="1"`; the widget loads its name through `fieldDependencies` (Odoo reads only the id of an always-invisible Many2one) and shows it right-aligned above the states, as a link that opens the record. When `caption_field` is empty (for example a **Missing Credential** dialog with no service yet), `riverflow_statusbar` falls back to a plain-text `caption` key in `statusbar_json_field` so the service template name still stands above **No Service → Not Started → …**. The transition buttons then align with the states, below the name. So the user sees whose buttons they are, and the name does not take room from the buttons on the header line. Test: `test_linked_transition_buttons.py`, hoot `riverflow_statusbar_caption.test.js`.

**A workflow module can hide a transition button for one record** (19.0.1.1398). `riverflow.state.mixin._is_transition_offered(transition)` returns True; `_compute_transition_buttons_json` skips a transition for which it returns False, so the button strip and a card dropped on a board (`action_kanban_drop` reads the buttons) both follow it. It hides a button only: a step a module must refuse also needs a save check in its wizard. First user: radar's Create Follow-up Appointment, shown from Appointment Booked only from the day of the appointment (radar plan `crewradar-cuneus/plans/work-permit-follow-up-visit.md`).

**Relative-timing badge prefix**: Each computed mode has a human-readable prefix shown in the service's relative-timing badge (e.g. `Start-30d`, `Appointment+0d`, `Renewal marker+0d`), produced by `relative_to_project_days_prefix()`. Labels: `root` → "Top-level service", `root_appointment` → "Appointment" (riverflow base); `log_entry_start` → "Start", `log_entry_end` → "End" (crewradar); `credential_renewal_marker` → "Renewal marker" (rivercreds). Each module overrides the method for the modes it adds and falls back to `super()` (MRO: crewradar → rivercreds → riverflow). **When adding a new mode, add its label here too** — an unhandled mode renders as `(unknown: use_project_deadline_from)`.

### Deadline on Entry: the State Decides (19.0.1.1316)

**Why.** The deadline used to belong to the task alone. A plain step (Back,
Restart, Resend, "Sent already") carried over whatever date the task had, and a
task added by hand on a start step kept the start screen's fixed date (the field
default `self`) for good. In radar a work permit renewal task then sat for months
on a date that no longer followed its permit (task 32423, Andres; radar pipeline
applicants plan, release R5c). Ries, 9-Oct-2026: "the rule and date is driven by
the transition screens, that should be the leading principle"; the rule sits on
the state as the default, and the steps align with it unless they explicitly
override.

**The setting.** `riverflow.state.deadline_on_entry`:

| Value | A task entering the state gets |
|---|---|
| `keep` (default) | its own date, as before |
| `rule` | `use_project_deadline_from = deadline_rule_from`, `days_relative_to_project = deadline_days` |
| `followup` | a fixed date `today + deadline_days` |
| `today` | a fixed date today |
| `clear` | no deadline |

`deadline_rule_from` offers the task's Deadline From values except `self` and
`creation` (a selection method mirrors `riverflow.service.use_project_deadline_from`,
so modes added by rivercreds or crewradar appear too).

**Who wins.** In `riverflow.transition.wizard.action_save`, after
`update_write_values`:

1. A step key (`clear_deadline`, `set_deadline_to_today`, `followup_in_days`,
   `next_deadline_weekday`, `ask_deadline`, `set_deadline_relative`) wins.
2. A screen with its own date logic wins: it hides the generic deadline fields
   (`use_project_deadline_from_invisible` and `project_deadline_invisible`) and
   writes its own date (an appointment, a ticket). The e-mail screen is not
   such a screen: it hides only `project_deadline`, so a target state with a
   rule wins over its "tomorrow". An e-mail step into such a state that must
   keep a follow-up date carries `followup_in_days` (radar Collect Unpaid Leave
   Request, Ask for Request Letter, 6-Nov-2026).
3. On a screen that shows the generic fields, a value the user changed wins. A value
   equal to the task's own value or to the state's proposal is no choice.
4. Otherwise the state's setting applies (`_apply_state_deadline_setting`), also on
   a start step that makes the task.

The task step screen (`riverflow.service.wizard`) proposes the state's setting, so
it shows the deadline the task will get. A date typed or dragged on the task itself
still turns it to `self` (the manual override stays) and holds until the next step
into a state with a setting.

**Setting a state.** Give a state a rule only when every template that starts in
it carries that same rule; a workflow whose templates start in one state with
different rules (radar: Send Email, Task, Flight Booking, Journey Invoicing) keeps
`keep`. States are usually noupdate data, so a new setting needs the XML (fresh
install) and a post-migrate (existing databases). For open tasks already on a fixed
date, `riverflow.state._put_fixed_open_tasks_on_rule()` puts them on the state's
rule with a note that names the old date (rule settings only; a fixed-date setting
would move every task to the day of the migration). **A fixed date can be on purpose:** a
person who typed it chose it (radar decision 161, 10-Oct-2026: HR decides when a
crewman can visit the AB, so a typed work permit date stays). So a migration passes
`only=<the services whose fixed date came by accident>`; the method then changes
only those, and only while they are still open, in that state and on Self. Without
`only` it resets every such task of the state (19.0.1.1332).

Tests: `riverflow/tests/test_state_deadline_on_entry.py`.

### Weekend Deadline Rule

Dispatchers don't work weekends. The system automatically shifts deadlines that fall on Saturday or Sunday.

Each service has a **"Weekend"** field with three options:

- **Allow weekend** -- deadline stays on Saturday/Sunday (default for manually set dates)
- **Bring to Friday** -- deadline shifts to the preceding Friday
- **Delay to Monday** -- deadline shifts to the following Monday

**What gets shifted:**

- Computed deadlines from the log entry or parent service (e.g. Start -3d, End +1d)
- Example: "Book Flight" deadline falls on Sat 21 Mar -> becomes Fri 20 Mar

**What does not get shifted:**

- Manually set dates (via calendar drag or wizard) -- if you choose a date, it stays
- Appointment dates like AB, SAB, Doctor and Matroos examen -- the appointment is on that day
- Taxi, Train and Hotel -- added manually with a specific travel date

**Which templates get which rule:** this is a per-template assignment made by the
consumer module's own service templates, not a riverflow fact. A consuming
business's own services-and-workflows inventory records the current
assignment for its templates.

**Where to find it:**

- The "Weekend" field is only visible on the service form when the deadline is computed (not for manual dates)
- You can adjust the setting per service if needed

**Technical details**: The `weekend_deadline_rule` field on `riverflow.service` only applies in the `is_days_relative_to_project_applicable` branch of `_compute_deadline`. When a dispatcher sets a date via calendar drag or the service wizard, `use_project_deadline_from` switches to `"self"` and the rule has no effect. The rule is copied from template to service in `_create_service_member_from_template()`. Templates have the rule set based on a structural convention: `days_relative_to_project <= 0` -> `friday_before`, `> 0` -> `monday_after`, `use_project_deadline_from = "self"` -> `allow`.

### Bulk Deadline Update

When many services share the same deadline change -- for example, a batch of A1 applications whose response date has shifted -- the **Update Deadline** action lets you select multiple services and set (or clear) the deadline in one go, instead of editing each service individually.

**How to use it:**

1. Open the **Services** list or the **Radar** list
2. Select the services (or radar rows) you want to update
3. Open the action (cog) menu and choose **Update Deadline**
4. Enter the new deadline date, or check **Clear Deadline** to remove the deadline
5. Click **Update Deadline** to apply

When invoked from the Radar, the wizard resolves the selected state records to their underlying services automatically. Subject-only rows (log entry rows without a service) are filtered out.

Setting a deadline through this wizard switches each service to manual deadline mode (`use_project_deadline_from = "self"`), the same as a calendar drag-and-drop. Clearing the deadline sets `project_deadline` to empty.

**Technical reference**: The wizard model is `crewradar.service.deadline.wizard` (TransientModel in `crewradar/wizards/crewradar_service_deadline_wizard.py`). Server actions bind to both `riverflow.service` and `riverflow.state.record` list views.

### Run a Transition on Many Records

When the same transition must run on many services, **Run Transition** runs it on all of them at
once, with the same screen as the button of one service.

**How to use it:**

1. Open the **Services** list or the **Radar** list, and select the services or rows.
2. Open the action (gear) menu and choose **Run Transition**.
3. Radar lists the transitions that can run on the selection, each with the number of records it
   runs on, for example "Close (Waiting → Done): 2 of 3". Click **Choose**. When only one
   transition fits, its screen opens at once.
4. The transition's own screen opens, for the records that can take the transition. When all
   records share a value (the Responsible, the tags), the screen proposes it; a value that the
   records do not share is hidden, so each record keeps its own. Fill in the screen and click
   **OK**.
   When records are left out, a warning box names each one by its subject and why (for example
   "Left out: it is in Waiting, not in Done"); tick the confirmation and click **OK** again.
5. Radar runs the transition on every record, or on none when one fails, and opens the list of
   the records it moved.

Only a transition with **Run on Many Records** is offered: many screens are made for one record
(an upload, an e-mail with attachments, a ticket). A workflow designer turns the flag on per
transition.

**Technical reference:** the flag is `riverflow.transition.allow_bulk`. The chooser is
`riverflow.bulk.transition.wizard` (`_open_for(records, note=False)`); it opens the transition
through `_prepare_transition_action`, which passes all records in `active_ids` when more than one
is selected. `_bulk_transition_defaults` proposes each screen input (a wizard field with a flag
`<field>_invisible`) that all records share, and sets the flag for an input whose values differ,
so OK does not write it: an empty Tags field cleared the tags of every record before (radar walk
of 23-Nov-2026). It sets the context keys
`riverflow_bulk` and `riverflow_bulk_skipped`. The screen's `_save_check` turns
`riverflow_bulk_skipped` into warnings; `action_save` runs in one transaction and returns the list
of the records, with both keys cleared so the next screen shows no stale warnings. A module binds
the server action to its own workflow model with `code`
`action = env["riverflow.bulk.transition.wizard"]._open_for(records)`; riverflow binds it to
`riverflow.service` and to `riverflow.state.record` (a Radar row stands for its service). Tests:
`riverflow/tests/test_bulk_transition.py`. First user: radar's Collect Newer on many Done
services, which puts their credentials To Renew (radar plan
`rivercreds/plans/credential-end-follow-up.md`, D9).

### Radar View Shortcuts

The radar screen (list and calendar views of `riverflow.state.record`) supports a shortcut banner — a row of quick-access buttons above the view that activate saved Favorites and optionally switch between list and calendar views. This is powered by the `oteny_shortcut` module.

- No view opt-in is needed: oteny_shortcut renders the banner from Odoo's `Layout` on every multi-record view (since oteny_shortcut 19.0.1.220; the earlier `js_class="shortcut_list"` and the `ShortcutCalendarController` parent are gone, `StateRecordCalendarController` extends Odoo's `CalendarController`)
- Shortcuts are configured on `ir.filters` records by setting `shortcut_sequence > 0` (placement Views or Both)

See [oteny-shortcut](../../oteny-shortcut/SKILL.md) for full details on configuring shortcuts.

### Auto-Add Rules

Rules that automatically create services when conditions are met. Auto-add rules are evaluated by `auto_add_services()` on the `riverflow.auto.add.service` model.

```xml
<record id="auto_add_check_permits" model="riverflow.auto.add.service">
    <field name="name">Check Permits</field>
    <field name="domain">[('work_status', '=', 'work')]</field>
    <field name="service_workflow_id" ref="workflow_check_permits"/>
</record>
```

**Named domains** (`riverflow.named.domain`, Configuration > Named Domains): an auto-add rule does not carry its own domain; its `domain_id` points to a named, reusable domain record (name, description, `applies_to_model_id`, `domain`). Other modules point to the same table for their own conditions — rivercreds for the applicability of a credential type group, crewradar for the extra condition of a salary auto-add component — so one domain can serve several users, and its form lists them (auto-add rules here, credential type groups added by rivercreds). Editing a shared domain changes every user. The model was `riverflow.auto.add.domain` until 19.0.1.1274 (Thijs 2026-09-28); that version's pre-migrate renamed it in place — table, sequence, constraints, indexes, every model-name reference including `ir_model_data.model` of all modules, and riverflow's own XML ids (an old-named field XML id would make `_process_end` drop the column). Odoo 19 has no model-rename helper and the upgrade-util library is not installed, so a rename is plain SQL in a pre-migrate.

**Cached rule lookup and Kleene Python domain evaluation**: `riverflow.auto.add.service._get_active_rule_specs(model_name)` caches active rule tuples `(rule_id, rule_name, template_id, domain_str)` via `@tools.ormcache("model_name")` (always queried with `active_test=True`), and `_compile_cached_domain(model_name, domain_str, today_key)` caches parsed tokens and compiled evaluators for context-independent domains. The module function `_domain_cache_scope(domain_str)` decides from the variable names of the parsed expression, never from the text, so a field name such as `('company_id', '=', 1)` does not stop the cache: a domain that reads only constants and `ref` is cached until a rule or named domain changes; one that also reads `datetime.date` or `datetime.timedelta` is cached per day, keyed on `tools.safe_eval.datetime.date.today().isoformat()` for `freeze_time` safety; one that reads any other variable (`user`, `company_id`, `company_ids`, `time`, `datetime.datetime`) is compiled on every call. On `crmain` (5-Dec-2026) this caches all 18 distinct domains of the active auto-add services, against 6 with the text check before it. Both `riverflow.auto.add.service` and `riverflow.named.domain` call `self.env.registry.clear_cache()` on `create()`, `write()`, and `unlink()`. `_compile_tokens` evaluates `&`, `|`, `!`, direct stored fields (without custom `search=`), and stored `Many2one` dotted paths (empty hop → `False`, `active_test=False` on comodel, matching Odoo 19 `m2o any` semantics) in Python using Kleene three-valued logic (`True` / `False` / `None`), short-circuiting known branches (`True | None → True`, `False & None → False`) and falling back to SQL `Model.search()` only for unresolved records. Dedup and `_filter_single_open` use narrow `search_fetch`, and `riverflow.service._fetch_template_extras` skips the `riverflow.service.leg` query when no template in the batch has stored `has_legs=True`.

**Dedup mechanism**: The dedup key is `(auto_add_rule_id, res_model, res_id, auto_add_context_ref)`. When `auto_add_services()` evaluates a rule for a record, it checks if a service already exists with that combination. If so, the service is not re-created. The `auto_add_context_ref` field (Char, default False) allows the same rule to create multiple services for different occasions (e.g., initial missing credential vs. renewal of a specific credential instance).

**Why the key carries the candidate's own `res_model`**: existing services are looked up per **candidate** `res_model`, not per trigger model. A `_filter_auto_add_candidates` hook may have re-anchored a candidate onto a different subject than the model the rule fired on (credential-subject rules anchor their service on the credential's holder — see the hook table below), so searching only the trigger model would never find the already-created service, and every re-evaluation would create another one. `_filter_single_open` groups its own lookup the same way, for the same reason.

**Single-open enforcement** (opt-in per workflow via `enforce_single_open` on `riverflow.workflow`): for an enforcing workflow, `auto_add_services()` additionally drops any candidate whose subject already has an **open** service for that workflow (and de-dups candidates within the batch) via `_filter_single_open`. "Open" is `is_open` — a stored computed boolean on `riverflow.service` (`active AND not template AND state not is_end_state`). The guard is keyed on open-ness, not the occasion key, so a renewal never stacks a second open service and a manually-created open service equally blocks auto-creation. The hard backstop is riverflow's own **unique index** `riverflow_service_single_open_uniq` on `(workflow_id, res_model, res_id) WHERE is_open AND workflow_enforce_single_open` (19.0.1.1302; `workflow_enforce_single_open` is a stored related of the workflow flag, because a partial index can only read columns of its own table). It covers every workflow with the flag and every subject model, so no consumer keeps a hand-written copy with a workflow id inside; turning the flag on while two open services share a subject fails at the database. The flag is on the workflow form. On an enforcing workflow the occasion-keyed dedup also ignores **closed** services (end state or archived): a Done task for the current occasion never blocks a fresh monitoring task, because the presence side of the invariant says an in-scope subject always holds one open service (decided 10-Sep-2026 after a Renew Passport re-upload left an employee with no task). Non-enforcing workflows keep the full dedup, so a hand-in service keyed on a specific card does not return when its lifecycle state is re-entered. **Archive heals like delete (19.0.1.1302).** A person who archives (`active=False`, not a retire) or deletes the **open** service of a single-open workflow gets it back at once: `riverflow.service.write` / `unlink` read the `(workflow, subject)` keys before the removal (`_single_open_heal_keys`) and run `auto_add_services` for those subjects afterwards (`_heal_single_open_removal`); the auto-add's own rules and filters decide whether the subject still needs it. The user then gets a sticky `simple_notification` (`_notify_single_open_heal`): "<task> comes back: <subject> needs one open task on this workflow. To stop it, use <steps>." The steps are the active transitions from the new service's state into an end state that `is_cancelled_state` (a step into a normal end state records the work as done, and the next occasion follows); without one it says "close it through its workflow". The block is unchanged and symmetric: `_single_open_removal_blocked()` refuses both an archive and a delete of a service past its initial state or with a live sub-service. `bypass_user_unlink_check` and a retire (`to_be_deleted`) skip guard and heal. Why: on 16-Sep-2026 HR archived two renewal tasks that looked like noise; a delete had always come back (an app re-ran the auto-add), an archive did not, and the two people had no renewal task for three weeks (radar pipeline applicants plan, decision 89).

**Reopening a closed service (Back, Restart, unarchive).** A transition or an unarchive that reopens a closed service retires an open service of the same subject without started work (`_has_started_work`), and else refuses with its name (`_single_open_make_room`). Started work means that a service in its tree has left the first state of its workflow; a review service does not count. `_is_started()` is that test for one service by itself (riverflow 19.0.1.1435); a cancelled state comes after the first state too, so a caller that needs work that still counts also checks `is_cancelled_state` (radar's review note of a date move does). The retire runs with `clean_context`, so the `default_*` keys of the transition wizard do not reach the records that the flush creates. First case: the Cuneus work permit, where Anmeldung Done makes the next main service at once (radar rivercreds plan application-processed-when-service-closes).

**Clean context (19.0.1.1302).** `auto_add_services` creates its services from `clean_context(self.env.context)` plus the rule's own defaults (`_get_service_creation_context`). It often runs inside the save of a step screen, whose context holds the open service's values as `default_*` keys (`riverflow.transition.mixin` copies every field the wizard declares); a new service took each value its template clone does not set — the due date above all — and a value given at create never runs the compute (radar service 37725: the next work permit task copied the date of the task whose step uploaded the permit; decision 87). The start-service wizard keeps only `default_res_model`, `default_res_id`, `default_parent_id`, `default_is_this_a_template` and passes the typed date as the `deadline` argument, which `_create_service_member_from_template` writes on the started service only; before, every sub-service took the typed date too. `_create_deferred_children` already cleaned its context. Rule for new code: a service created inside a step builds its context from `clean_context` and names the defaults it means.

First consumer: the Cuneus DE Work Permit "golden rule" — exactly one open work-permit service per employee, documented as the Single-open invariant in the consuming business's own credential-planning skill.

**Trigger pattern**: Models that use auto-add services implement a stored computed field (e.g., `auto_add_trigger`) with `@api.depends("state_id")`. When the state changes, the ORM recomputes the field, and the compute method calls `auto_add_services()` as a side effect. The `flush_recordset()` call in the base transition wizard ensures this recomputation happens immediately after the state write, before `create_related_records()` runs.

**Auto-add only ever CREATES. It never removes and never retries.** Two consequences, and both have bitten:

1. **Every field a rule's domain reads must also be in the trigger's `@api.depends`.** Otherwise the rule is evaluated once and never again: a record created with the field empty raises no service, someone fills the field the next day, and no service ever appears. Nothing reports the absence. `crewradar.log.entry._compute_service_ids` gained `employee_nationality_code` for exactly this reason. The same convention is written down for credential planning in the consuming business's own skill bundle, *"when adding a new domain that uses a common stored field, add the corresponding depends path"*.
2. **Narrowing a rule is one-directional.** Widening it raises the new services immediately. Narrowing it retires nothing already raised, so the old services stay and a human must close them.

**Test the domain STRING, not only the behaviour.** A domain lives in a `noupdate="1"` data file, so it is easy to change and hard to notice: a test that only checks *behaviour* can miss a leaf silently added to the domain, because the rule still fires for every case the test happens to cover. Assert the domain string itself, not only its effect on a sample record. For a worked incident where an untested domain string cost twelve days before anyone noticed, see
a worked incident is documented in the consuming business's own bot skill. Do the same for any rule whose *absence* of a service is a business risk.

**A domain edit needs a migration, always.** `riverflow_auto_add_service_data.xml` is `<odoo noupdate="1">`, so an XML-only change is silently dropped on every database that already holds the record — the "AUV gotcha". Pair the XML edit (for fresh installs) with a post-migrate that force-writes the record (see [xml-data-noupdate](../../odoo-development/references/xml-data-noupdate.md), and `crewradar/migrations/19.0.10.12/post-migrate.py` for a worked example that also re-points the rule and rewrites a pinned chatter note).

**Appointment-linked deadline fallback:** When `template_service_id` is empty on an existing service, `_template_days_relative_to_project` falls back to matching a template with the same name and workflow inside a template tree (`is_root_a_template = True`). Appointment-linked deadlines stay read-only on the service form only when the template has `days_relative_to_project == 0`.

### Single-Open Reopen and `_is_started()`

- **`_is_started()`**: Returns `True` when a service has moved past the initial state of its workflow (used by cancel/reopen/dependency checks to distinguish untouched drafts from services with work started).
- **Reopening a single-open workflow**: Running **Back**, **Restart**, or unarchiving a closed service on a single-open workflow retires any other open service on the same subject if that sibling has no started work; otherwise it refuses with a `UserError` naming the open service and its state.
