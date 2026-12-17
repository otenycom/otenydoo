---
name: riverflow-services-and-cascades
description: "Service template placement, subject cascade, template cloning, deferred child services, and parent/child cascade rules in riverflow."
---
# Riverflow — Services, Templates, and Child Cascades

Technical reference for riverflow service template placement guard rails, subject cascade (`subject_from`), template cloning, deferred child services, and parent/child state cascades.

Part of [Riverflow](../SKILL.md). For service deadlines, bulk transitions, Radar shortcuts, and auto-add rules, see [Deadlines, Bulk Operations, and Auto-Add](deadlines-bulk-and-auto-add.md).

### Template Placement Guard Rails

Service templates have metadata fields that control where they can be instantiated, preventing users from creating services in the wrong context (e.g. log-entry-only templates on employees/ships, or child-only templates as root services).

**Why**: Services on Employee and Ship use the same template picker as log entries. Without guard rails, users see the full 40+ template catalog when adding a service — most templates are meaningless or broken outside their intended subject (mail templates reference `log_entry_id`, deadline modes depend on log entry dates, etc.).

**Three fields on `riverflow.service`** (template metadata, not copied to instances):

| Field | Type | Default | Purpose |
|-------|------|---------|---------|
| `can_be_root_service` | Boolean | True | When False, template cannot be created as a standalone root service |
| `can_be_child_service` | Boolean | True | When False, template cannot be added as a child of another service |
| `allowed_subject_model_ids` | Many2many(`ir.model`) | (empty) | Restricts which subject types (log entry, employee, ship) the template can be attached to. Empty = any subject allowed |

**Shared helper**: `_template_placement_allowed(template, res_model, is_child_add)` — evaluates placement rules for a single template. Returns True if the template is allowed in the given context. Used by both server-side validation and wizard filtering to avoid logic drift.

**Central validation**: `_check_template_placement()` runs inside `_prepare_template_member_vals` — the single choke point used by the start service wizard, auto-add rules, and deferred children. It resolves `effective_parent_id = parent_id or self.env.context.get("default_parent_id")` (and `_create_services_from_templates_batch` passes `default_parent_id` as `root_parent_id`) so child-only templates (`can_be_root_service=False, can_be_child_service=True`) added via **+ Add Child Service** pass placement checks cleanly. Raises `UserError` with a descriptive message if placement is disallowed. Can be bypassed with `skip_service_template_placement_check` in context (for programmatic creation that intentionally breaks placement rules, e.g. Wilma AI).

**Wizard filtering**: `_add_template_start_transitions` in `riverflow.start.service.wizard` evaluates placement rules for each root template and excludes the entire subtree when the root is disallowed. No JS changes needed — the OWL component already restricts checkboxes to `indent_level === 0`, so Python-side filtering is sufficient.

**Deferred children**: `_create_deferred_children` always passes `parent_id` and a clean context with `default_res_model` from the parent service. For an ordinary `'default'`-subject child this is correct — it inherits the parent's subject. For a child that **derives its own subject** via a custom `subject_from` (e.g. the "AB Appointment" marker, `'most_fitting_log_entry'`, restricted to `crewradar.log.entry` but parented under an `hr.employee`-anchored WP root), the parent's `res_model` is only the derivation *source*, not the child's eventual subject — so `_template_placement_allowed` **skips the `allowed_subject_model_ids` gate when `is_child_add` and `subject_from != 'default'`**. Without this guard the deferred clone validated the parent's employee against the marker's log-entry allow-list and booking AB raised `'AB Appointment' can only be used on: Logbook Entry.` (regression test `TestABAppointmentMarker.test_marker_placement_allows_employee_anchored_root` in `crewradar_cuneus_sign`).

**Form visibility**: The three fields are visible in the "Template Settings" group on the service form (debug mode only).

### Subject Cascade and `subject_from`

The subject of a service (`res_model` + `res_id`) cascades from its parent
service, keyed off the `subject_from` Selection field. The base module ships
two modes: `'default'`, which is parent-aware (a service **with** a parent
pulls the parent's subject so a mid-chain change propagates to descendants; a
service with **no** parent keeps whatever subject it was created with), and
`'own'` ("Keep Own Subject"), which keeps the child's own subject even below a
parent (used by multi-person Group Event attendee services below a subjectless
root, while their own descendants cascade from the attendee via `'default'`).
Higher-layer modules extend the selection via `selection_add` and override
`_apply_custom_subject_from(mode)` to handle custom resolution (e.g.
crewradar's `'most_fitting_log_entry'` picks the parent's employee's work log
entry nearest the parent's `supply_actual_date`).

**Why one base mode, not two.** An earlier design split this into `'inherit'`
(copy the parent) and `'self'` (keep own). That was redundant: a single
parent-aware `'default'` reproduces the old riverflow behaviour exactly — a
root keeps its create-time `res_id`/`res_model`, a child cascades from its
parent — with no per-record-type default chosen in `create()`. The `'self'`
("Manual") option was never set by hand in practice, so the two were collapsed
to `'default'`. crewradar's `'most_fitting_log_entry'` is a genuinely distinct
**third** mode (custom resolution a generic cascade can't express) and stays.

**Default**: the field default is `'default'`; `create()` no longer picks a
per-record value. Root services are their own subject anchor (no parent → the
`'default'` branch keeps their own subject), so the cascade never clobbers it.

**Golden rule 1 — root anchoring.** A root service is tied to its subject,
fixed when the service is added; it cannot be re-pointed by hand. The only way
to move it is the **"Move Services to Log Entry"** wizard
(`crewradar.move.services.wizard`), which today can pick another log **entry**
(`target_log_entry_id`) but **not** an employee. *TODO:* also allow choosing an
employee where the template's `allowed_subject_model_ids` permits (see
[Template Placement Guard Rails](#template-placement-guard-rails)).

**Golden rule 2 — `most_fitting_log_entry` on appointment services.** A child
defaults to inheriting the parent's subject. Switching `subject_from` to
crewradar's `'most_fitting_log_entry'` (used on appointment services such as
"AB Appointment") instead resolves the subject to the parent employee's
best-fitting **work** log entry relative to the parent's `supply_actual_date`
(the appointment date, which is also the appointment service's deadline),
regardless of the service's or entry's status. `_find_most_fitting_log_entry`
walks a fallback chain: (1) a work entry whose `[start_date, end_date]` covers
the date → (2) the **single** work entry within a ±7-day margin
(`_APPOINT_MARGIN_DAYS`) of its `[start_date, end_date]` → (3) the next upcoming
work entry → (4) the most recent past work entry → (5) empty. The margin step
(2) exists because permit appointments are booked right around a
sign-off/sign-on: an appointment within a week of *exactly one* placement
belongs to it — e.g. one booked the day after sign-off resolves to the
just-ended placement, not a far-later upcoming one. When *both* a near-past and
a near-upcoming entry are within margin (a short gap), or *none* are, step 2 is
ambiguous and skipped, falling through to the plain next-then-past priority
(tests: `test_within_margin_picks_just_ended_placement`,
`test_both_within_margin_prefers_next`, `test_neither_within_margin_prefers_next`).
On the empty step — **or when the parent has no `supply_actual_date`
set at all** — the marker **floats** (`res_id = 0`, no subject) until OPS plans
a placement or the appointment date is filled in. A floating marker is by
design, not a bug (tested: `test_floats_when_supply_date_missing`); the open
question of *detecting* an appointment service that silently never got its date
is tracked in the consuming business's own Golden Rule & Renewal Waivers skill (§10/R6).

**Implementation**: the cascade lives in `_compute_subject` — a stored,
recursive, precomputed compute on the `res_id` and `res_model` fields with
`readonly=False` (so wizards, migrations, tests, and the `_set_resource_ref`
inverse can write through directly without needing a no-op inverse method).
Depends on `subject_from`, `parent_id.res_id`, `parent_id.res_model`.
Propagation through a chain (root → child → grandchild) is automatic via
the parent dependency — `root_id.res_id` is **not** a dependency; each
level pulls from its immediate parent.

**Critical field-shape gotcha**: `res_id` declares no literal `default=`.
A literal default (e.g. `default=0`) is applied in
`BaseModel._add_missing_default_values` **before** `_add_precomputed_values`,
which then sees `res_id` "already in vals" and skips its precompute. The
cascade silently fails — `res_id` stays at the default while `res_model`
(no literal default) cascades correctly, producing a half-set subject.
Letting precompute own the fallback (the column default 0 kicks in when
`subject_from='default'`, the service has no parent, and the caller didn't
supply `res_id`) sidesteps the collision.

**Why computed-stored on the target field, not a side-effect compute on a
separate trigger field**: an earlier iteration stored `res_id_computed` and
let its compute write `res_id`/`res_model` as side effects. That made module
upgrades very slow because populating the new column ran the side-effect
compute on every service row (~100k on production), with each cascade
writing `res_id`/`res_model`, which recursed through the tree. The current
design lets Odoo's own dependency machinery handle the cascade — populate
is per-row idempotent and only fires once. See
[Compute Method Patterns — Computed-stored target vs side-effect compute](../../odoo-development/references/compute-side-effects-and-wizards.md#computed-stored-target-vs-side-effect-compute).

**Root guard**: the `'default'` branch only writes when `service.parent_id`
exists. This makes a root keep its own subject and makes orphaning safe
(clearing `parent_id` on a child preserves its subject) — a service with no
parent is never clobbered to `(False, 0)`.

**`most_fitting_log_entry` reactivity is driven from the log-entry side, not
via deep deps on the service.** crewradar's `_compute_subject` override keeps
only *cheap* extra deps (`parent_id.employee_id`, `parent_id.supply_actual_date`).
It deliberately does **not** depend on
`parent_id.employee_id.log_entry_ids.start_date/.end_date/.work_status/.active`.
Because `res_id`/`res_model` are stored, such deep o2m deps would make Odoo
mark and rewrite every service whose parent-employee owns a touched log entry,
and each recompute walks the employee's whole `log_entry_ids` o2m — a module
upgrade fans out to ~20k recomputes (3+ min) instead of ~27s. Instead, when an
employee's planning shifts, `crewradar.log.entry._compute_most_fitting_marker_trigger`
(a stored Boolean trigger, `@api.depends` on start/end/work_status/active/employee_id,
guarded by `registry.loaded` so it is a no-op during module load) searches the
*few* `most_fitting_log_entry` marker services for that employee and re-resolves
their subject synchronously (`invalidate_recordset` + `_compute_subject`).
The trigger fires on flush, i.e. at the request/commit boundary — tests that
need same-transaction reactivity call `env.flush_all()` to simulate it.

**Profiling the cascade**: a developer-mode-only server action **"Recompute
Subject (debug)"** (restricted to `base.group_no_one`) force-recomputes
`res_id`/`res_model` on the selected services via
`action_recompute_subject_debug` (`invalidate_recordset` + `add_to_compute` +
`flush_recordset`). Enable the UI profiler, select services, run the action,
inspect the trace. Use it to confirm the cascade is no longer a bottleneck
without running a full `-u`.

Cascade direction is **parent → child** (not root → child) so a mid-chain
subject break is respected: e.g. root on `hr.employee`, marker
(`'most_fitting_log_entry'`) on `crewradar.log.entry`, marker's `'default'`
descendants on `crewradar.log.entry` (from the marker, not the root).

`subject_from` is copied by `_get_template_clone_vals()` so templates marked
`'most_fitting_log_entry'` produce instances with the same mode.

### Template Cloning Extension Point (`_get_template_clone_vals`)

When `_create_service_member_from_template()` clones a template service into a concrete instance, it calls `_get_template_clone_vals(template_service)` on the new service's model. This hook returns a dict of additional field values to merge into the `create()` vals before the record is created.

**Base implementation** (in `riverflow/models/riverflow_service.py`): Returns an empty dict.

**Override pattern**: Inheriting modules override `_get_template_clone_vals()` to copy template-specific fields or compute derived values at clone time. Examples:

| Module | Copies | Additional logic |
|--------|--------|-----------------|
| `rivercreds` | `credential_type_group_id`, `email_credential_type_id` | Auto-links to matching plan item by `(log_entry_id, credential_type_group_id)` |
| `crewradar` | `is_service_with_journey` | Journey anchor flag for appointment services |
| `crewradar` (journey invoicing) | Journey-specific billing fields | Refactored from full `_create_service_member_from_template` override to hook pattern |

This hook is the proper extension point for adding template-to-instance field copying. Prefer it over overriding `_create_service_member_from_template()` directly.

**Template notes.** `_create_service_member_from_template()` also copies the template's attachments and each internal note (`mail.mt_note` comment) onto the new service, as an `auto_comment` so it stays out of the top internal notes. Since 19.0.1.1331 (radar pipeline applicants plan, decision 160) the copy is **dated at the copy, by OdooBot** (`base.partner_root`), and its first line is "From the service template". Before, it kept the template note's author, `create_uid` and date, so every new work permit service showed a note "Ries, 6-Oct-2025" that read as an old note of that person. The template note itself does not change; a template note that is wrong is fixed on the template (and, when it matters, on the open copies with a migration, as crewradar_cuneus_sign 19.0.6.245 did for the work permit template). Test: `test_template_note_copy`.

### Deferred Child Services (`create_on_state_id`)

Template children can be deferred until the parent service reaches a specific state. The `create_on_state_id` field (Many2one to `riverflow.state`) on template children controls this:

- When set, `_create_services_from_template()` skips the child during initial cloning
- When the parent transitions to the matching state, the base `action_save()` in the transition wizard automatically clones the deferred children via `_create_deferred_children()`
- Idempotent: children are not duplicated on repeated transitions to the same state

**Template link and dedup** (19.0.1.1284): every clone remembers its template
in `template_service_id` (set in `_create_service_member_from_template`, the
one helper for roots, children and deferred children). The link is the key:

- `_create_deferred_children` finds the parent's template through
  `template_service_id` first, then the auto-add rule, then the name. A parent
  renamed by hand still finds its template.
- A deferred child is skipped when the parent has a live child (active, not
  in a cancelled state) with the same template link. A child from before the
  link existed falls back to the name match.
- Why: the email sender renames a service to the email subject ("A1-verklaring
  voor …"). The name match then missed the child, so a parent that came back to
  the state cloned a second pair. Production had one such parent (17699, a Done
  Back into the A1 Send Issued A1 state).
- A cancelled child does not block. A parent that comes back after
  `cancel_children` gets fresh children.

This is a generic mechanism used by any workflow. Example: the "Arrange Work Permit" template has children (Inform Client, Arrange Transport, Review) with `create_on_state_id = AB Booked`. The service is auto-added without children at "Not Started". When the user books an AB appointment and transitions to "AB Booked", children are automatically created.

**Recursive clone**: `_create_deferred_children()` materialises the **full** descendant tree of each matched deferred template, not just one level of grandchildren. It delegates to the shared `_clone_template_children(template, parent)` helper that `_create_services_from_template()` also uses, so the initial-clone and deferred-clone paths produce identical subtrees. This is what allows "great-grandchild" placements like the Cuneus *Inform Employee Travel Plan* service — a non-deferred child of *AB Arrange Transport* (itself an immediate child of the deferred *AB Appointment* marker) — to materialise on a live service when the parent reaches AB Booked. Before this fix, the loop only cloned the immediate children of the deferred template, silently dropping anything deeper.

**Context isolation**: The transition mixin (`riverflow_transition_mixin.py` lines 35-39) copies ALL parent service fields as `default_*` context keys when opening the transition wizard (for form pre-population). This was never intended to cascade into child service creation. `_create_deferred_children()` builds a **clean context** that strips all `default_*` keys and explicitly passes only the two defaults that `_create_service_member_from_template` needs: `default_res_model` and `default_res_id` (sourced from the parent service). This prevents parent values (tags, deadlines, `is_service_with_journey`, credential links, supply prices, etc.) from leaking into children — children get their field values exclusively from the template and `_get_template_clone_vals()`.

**Test coverage**: `riverflow/tests/test_deferred_children.py::test_deferred_clone_recurses_into_great_grandchildren` pins the recursion contract — a grandchild template under a deferred child must materialise on transition.

**Mixin narrowing**: The transition mixin (`_prepare_transition_action`) now resolves the wizard model first, then only includes `default_*` keys for fields the wizard model declares. Critically, `getattr` is still called on ALL entity fields (the loop iterates every field) — this is required because reading stored computed fields triggers their compute, which the state_record tracker depends on for consistency. Only the OUTPUT (which defaults enter context) is filtered, not the INPUT (which fields are accessed).

### Auto-Progress on Children Done

When a state has `auto_progress_on_children_done = True`, the parent service automatically advances to the next sequential workflow state (by ascending sequence, skipping `hide_in_statusbar` states) once all its active child services have reached an end state (`is_end_state = True`). Both "Done" and "Not Needed" end states count.

**Mechanism**: The check runs in the transition wizard's `action_save()` after a child service transitions. `_check_parent_auto_progress()` on the child inspects the parent's state flag and siblings' end states. If the condition is met, `_auto_progress_to_next_state()` on the parent sets `state_id` to the next state and calls `_create_deferred_children()` for the new state.

**Typical pattern**: Combine `create_on_state_id` deferred children with `auto_progress_on_children_done` on the same state to create a fan-out/fan-in pattern — the state spawns parallel child tasks and auto-completes when all finish.

**Example**: The A1 workflow's "Awaiting Issued A1" state (seq 30) has two deferred children (Send A1 to Client, Send A1 to Employee), each in its own receive-and-send workflow, and `auto_progress_on_children_done = True`. When both children reach an end state, the parent auto-progresses. The next state, the old "Send Issued A1" (seq 40), is `hide_in_statusbar`, so the parent goes straight to Done (seq 50). A cancelled child is an end state too, so a parent whose children were all cancelled by hand also moves on.

### Auto-Done Children on Enter

`auto_done_children_on_enter` is the symmetric primitive: when the **parent** enters a state flagged with this boolean, all active non-end-state children are moved to the first non-cancelled end state of **their own** workflow (by sequence). Children already in any end state (Done, Not Needed, Cancelled) are skipped — idempotent.

**Mechanism**: After the wizard writes the parent's new state, `_cascade_done_to_children()` runs in `riverflow_transition_wizard.action_save()` (right after `_check_parent_auto_progress`). For each child still in a non-end state, the helper searches the child's workflow for the first state where `is_end_state=True` and `is_cancelled_state=False` ordered by sequence and writes it. The write is a plain `state_id` assignment, not a transition, so it reaches **direct children only** — a grandchild is cascaded only if its own parent also carries the flag. (The cancel variant below deliberately breaks this rule.)

**Typical pattern**: Use on a parent terminal state whose business meaning makes any open child sub-task moot. Example: AUV `state_auv_done` cascades the OPS Review-AUV child to Task `Done`. `Not Needed` and `Cancelled` deliberately do not get the flag — those parent terminal states still need the child to reflect OPS work (e.g. hotel coordination after a cancel).

**Edge cases**:

- Parent state has the flag but no children → no-op.
- Child workflow has multiple non-cancelled end states → first by `sequence` wins.
- Child already in an end state (Cancelled or another Done) → untouched.
- Inactive child → skipped.
- To re-open after auto-Done, use the child workflow's normal Re-start transition.

#### Cancel variant — the flag on a cancelled state (19.0.1.1201)

When the state entered carries `auto_done_children_on_enter` **and** `is_cancelled_state`, the cascade flips to `_cascade_cancel_to_subtree()`. Two differences, both driven by what cancelling a parent actually means for the work under it:

- **The child lands in its own workflow's CANCELLED state**, resolved by `_cancel_end_state()`: the `is_cancelled_state` end state if the workflow has one, otherwise the **LAST** end state by sequence (workflows here are sequenced "work finished" before "no work happened" — Done 30 → Not Needed 40 → Cancelled 50 — so the last one is the closest thing to a cancel on offer; Send Email therefore lands on `Not Needed`, not `Done`). Closing a taxi that was never taken as "Done" would read as work completed.
- **The FULL subtree is walked**, not just the direct children. A cancelled parent typically sits over a marker child that is already **Done** while the bookings under *that* marker are still open — an Arrange Work Permit root at AB Booked over a Done "AB Appointment" marker whose taxis are still Registered. Those bookings are exactly what has to be dropped, so an already-finished node is **descended through** instead of stopping the walk.

**No consumer since radar 19.0.6.304** (the work permit's and the A1's Cancelled moved to `execute_child_transitions`, because this variant cancels started services too). **First consumer was** `crewradar_cuneus_sign.state_wp_cancelled` (work permit Cancelled, 19.0.5.62). Because the AB Appointment marker and Arrange Transport are generic **Task** services, the Task workflow gained `state_task_cancelled` (hidden end state, `is_cancelled_state`) plus Cancel buttons on Not started / In Progress and a Re-start off it — it had only `Done`, so a called-off task could otherwise only be closed as work completed.

**What it does not do**: cancelling a taxi/train/hotel service records the cancellation in Radar; the booking still has to be cancelled with the supplier by hand. Say so in the cancel wizard's UI.

Tests: `riverflow/tests/test_auto_done_children.py` (cancel-variant cases at the end of the class).

### Execute Child Transitions: the Parent Ends the Case (19.0.1.1321)

A parent service whose case is over closes the child services that are not started **through their own transition** (radar pipeline applicants plan, Q162; Ries, 10-Oct-2026). Two named values, one shared Selection (`CHILD_TRANSITION_SIGNALS` in `riverflow_state.py`, first value `cancel`):

- `riverflow.state.execute_child_transitions` on the **parent's** state decides **when**. Only a state that means "the case is over" sets it. An end state that only ends the parent's own part must not: a Send Email in Done can hold a follow-up taxi, an A1 in "Application Sent" holds the A1 forwarding services, and AUV Not Needed / Cancelled keep the OPS service "Check if AUV is Received" open for the fallout. So the decision sits on the parent, not on the child.
- `riverflow.transition.execute_on_parent_transitions` on the **child's** transition decides **how**: the workflow marks its own transition that closes a service that is not started. Shipped: the Cancel transition from Not started of Task, Taxi Supply Order and Train Ticket and the Not Needed transition of Send Email and Send Notification (riverflow); Generate Document Cancel (crewradar_sign); Flight Booking No Need (crewradar); Inform Employee Travel Plan Not Needed and the A1 child services' Cancel from Awaiting (crewradar_cuneus_sign). No riverflow state sets the parent side. A transition can name the value itself in its action context (`execute_child_transitions`, see the context keys), for a transition back that does not end the case (19.0.1.1393).

`riverflow.service._execute_child_transitions()` walks the tree below the service: an open child service with a marked transition from its current state executes it through its wizard (`_execute_transition_in_code`, opened and saved as the bot does in `_bot_claim_run_wizard`); a closed child service, or one the rule just closed, is descended through; a started one has no marked transition, so it stays open and the walk does not descend into it. The transition wizard calls it through `_run_state_entry_cascades(...)` after `_cascade_done_to_children`, so a state with `auto_done_children_on_enter` keeps its cascade. **Code that enters a state without a wizard calls `_enter_state_programmatically(target_state, vals=None, remark=None)`** (see below) so deadlines, audit remarks, deferred children, and child cascades stay identical to a wizard transition.

**The context is replaced, not extended.** The rule runs inside the save of the parent's transition, whose context carries that transition's keys (`set_deadline_to_today`, `cancel_children`) and the parent's `default_*` values. `_execute_transition_in_code` builds the child's wizard from the user's `lang` / `tz` / `allowed_company_ids` plus the child transition's own context, as the browser does; extending the context would set the parent's deadline key on every child. Its optional `values` are the fields a person would type on the transition wizard (for example an appointment date); they replace the defaults of the click (19.0.1.1385; radar Change Appointment books the new main service with the new date this way).

**Best practice (Ries, 10-Oct-2026).** A new rule where a parent service's state moves its child services uses this pair; do not add another direct write of a child's state. The older direct writes (`_cascade_done_to_children`, `_cascade_cancel_to_subtree`, `cancel_children`, and the radar computes for the HR info and Travel Leg services) are listed, each with its design question, in [roadmap.md](roadmap.md) ("Move the hard-coded moves of child service states").

**What it does not do**: a Back from the parent's end state does not reopen a cancelled child service; the walk is not a cascade by state write, so a transition wizard whose save check holds leaves the child open for a person.

**For any record with a workflow, and the refusal (19.0.1.1334, radar decisions 145–147).** "Child services" has one meaning for every record with a workflow (`riverflow.state.mixin._workflow_child_services`): for a service its child services, for another record (an employee, a log entry, a ship) the services whose subject it is, a service whose parent has the same subject being reached through that parent. `_execute_child_transitions` lives on the mixin, so a state of an employee that carries `execute_child_transitions` lets his services that are not started close by their marked transition, from the same transition wizard hook. `riverflow.transition.refuse_with_open_services` makes the transition screen's save check refuse with an error that names the open services below the record (`_open_services_left_by`), and only those that the transition does not close by itself: the marked transitions for the target state's value (one helper, `_closing_transition_for`, read by the walk and the refusal), and for a service the older cascades (`cancel_children` and a cancelled target state with `auto_done_children_on_enter` cancel the whole tree; another target state with that flag closes the direct child services). Code outside riverflow that closes services after the state write is not counted as closing; first user Complete Termination of the radar employee, where such code (`_auto_complete_holder_credential_services`) has already closed the renewals before. Tests: `test_execute_child_transitions`.

Tests: `riverflow/tests/test_execute_child_transitions.py`; radar `crewradar_cuneus_sign/tests/test_permit_case_end_closes_child_services.py` and `test_wp_v2_routing.test_case_end_closes_the_child_services_not_started`.

### Programmatic State Entry (`_enter_state_programmatically` & `_run_state_entry_cascades`)

When backend code (such as reactive credential arrival or auto-completion) must move a `riverflow.state.mixin` record into a state without opening a transition wizard, call `record._enter_state_programmatically(target_state, vals=None, remark=None)` instead of calling `write({"state_id": ...})` directly. `riverflow` stays strictly domain-agnostic and shares the post-write cascade pipeline with `riverflow.transition.wizard.action_save()`.

- **`_run_state_entry_cascades(self, target_state, *, cancel_children=False, child_transition_signal=None, after_deferred_children=None)`** (`riverflow/models/riverflow_state_mixin.py`): runs the unified post-write cascade order: (1) optional `_cascade_cancel_to_subtree()`, (2) `_create_deferred_children(target_state)`, (3) optional `after_deferred_children(record)` callback (used by the transition wizard for `create_related_records`), (4) `_check_parent_auto_progress()`, (5) `_cascade_done_to_children()`, (6) `_execute_child_transitions(child_transition_signal)`.
- **`_enter_state_programmatically(self, target_state, vals=None, remark=None) -> bool`**:
  - Calls `self.ensure_one()`; returns `False` if `not target_state`.
  - **Bot-claim fence:** if `not env.context.get("riverflow_bot_caller")` and `_bot_claim_is_live()`, logs info and returns `False` without writing, remarking, or cascading (matches `_bot_assert_human_transition_allowed` without raising).
  - **State change (`self.state_id != target_state`):** applies `target_state._deadline_entry_vals()` on models declaring `use_project_deadline_from` unless `vals` explicitly supplies a deadline key (`use_project_deadline_from`, `project_deadline`, `days_relative_to_project`, `deadline`); writes `state_id` + `vals` in a single `write()`; logs `_audit_log_remark("process", _("Transition"), remark)` when `remark` is set; runs `_run_state_entry_cascades(target_state)`; returns `True`.
  - **Same-state update (`self.state_id == target_state`):** strips `state_id` from `vals`; returns `False` (idempotent no-op preserving existing deadline, no remark, no cascades) if no other fields remain; otherwise writes `vals`, logs `remark` if given without re-applying `deadline_on_entry` or cascades, and returns `True`.
  - **No `flush_recordset()` calls:** relies strictly on Odoo `@api.depends` recomputation and PostgreSQL `txid_current()` transaction alignment in `oteny_audit` (`test_enter_state_programmatically.py`, 9 tests).

### Incomplete Children Warning

When a user manually transitions a service whose current state has `auto_progress_on_children_done = True`, the service wizard may warn if active child services have not reached an end state. The intent is to prevent accidentally **bypassing auto-progress** by using a circumvent transition to a normal completion state (e.g., A1 **Sent already** → Done) while child tasks are still open — not to block **Back** or **Cancel**, which do not complete the parent via the fan-in pattern.

**When the warning appears** (all must hold):

1. The service’s current state has `auto_progress_on_children_done = True`.
2. The **selected transition’s target state** (`transition_id.to_state_id`) is an end state (`is_end_state`) **and** not a cancelled end state (`not is_cancelled_state`).
3. At least one active child service is not in an end state.

**When the warning does not appear**: Transitions to a **non–end-state** (typical **Back** flows) or to a **cancelled** end state (**Cancel**) skip the warning, even if children are incomplete. Circumvent transitions that land on a normal end state (e.g., **Sent already** → Done) still show the warning when children are incomplete.

**Mechanism** (since 19.0.1.1288, 2026-10-03): the first consumer of the [save check](chatter-wizards-and-ui.md#save-check-confirm-warnings-before-save). `riverflow.service.wizard._save_check()` (`riverflow/wizards/riverflow_service_wizard.py`) returns one `warning` finding (kind `incomplete_children`) when the conditions above hold. OK holds the dialog on the yellow box; the user ticks "I confirm — save with these warnings" and clicks OK again. The old `incomplete_children_warning` field, the `ignore_incomplete_children` checkbox and the `UserError` are gone. `bot_claim` answers the held case `{ok: False, reason}`, as it answered the `UserError` before.

**UX rationale**: The warning is soft — users can override it by checking the confirmation box. This handles edge cases where child services are intentionally skipped (e.g., notification already sent manually outside the system).

**Tests**: Generic behavior in `riverflow/tests/test_auto_progress.py` (manual Done with incomplete children, Back, Cancel, all children done) and the hold-and-confirm round trip in `riverflow/tests/test_save_check.py`. A1 integration for Back from Send Issued A1 in `crewradar_cuneus_sign/tests/test_a1_workflow.py`.

#### Unified Add Service Picker & Template Authoring (`19.0.2.1`)

- **Template visibility & standalone control (`riverflow.service`)**: `standalone_only` marks templates usable only without a subject; `picker_visibility` (`auto`, `pinned`, `more`, `hidden`) controls whether a template appears directly in the picker, inside the collapsible **Show auto-added & other templates** section, or hidden from manual creation.
- **Blank start-transition filtering (`riverflow.transition`)**: `show_in_start_wizard` and `allowed_subject_model_ids` control which blank workflow start transitions appear in Add Service (recurring workflows are excluded unless `recurring_only=True`).
- **Single-column UI & hints**: `transition_buttons.js`/`.xml`/`.scss` render one searchable single-column list across templates, child services, and blank workflows, with bidirectional standalone hints (`context_hint`, `standalone_only_names`) and inline `save_check` validation instead of warning toasts.
- **Template authoring mode (`is_template_authoring`)**: **New Service Template** and **+ Add Child Service** on a template bypass placement guard rails and pre-filled deadline requirements so authors can build templates cleanly. See [Add Service & Service Templates](add-service-and-templates.md).

#### Group Event Coordination Services (`subject_from='own'`)

A multi-person appointment or training event uses one subjectless root coordination service (`res_id = 0`) with one child attendee service per person setting `subject_from = 'own'`. Each child keeps its own subject (such as an employee's fitting work entry) instead of inheriting the root's empty subject, while sub-services below each attendee child inherit that child's subject normally.
