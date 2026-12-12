---
name: riverflow-services-deadlines-and-cascades
description: Service template placement, unified Add Service picker, subject cascade, Group Events, child cascades, deadlines, bulk transitions, and auto-add rules in riverflow.
sync_to_knowledge: false
---
# Riverflow — Services, Deadlines, Cascades, and Auto-Add

Part of [Riverflow](../SKILL.md).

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
[Compute Method Patterns — Computed-stored target vs side-effect compute](../../odoo-development/references/compute-patterns.md#computed-stored-target-vs-side-effect-compute).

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

`riverflow.service._execute_child_transitions()` walks the tree below the service: an open child service with a marked transition from its current state executes it through its wizard (`_execute_transition_in_code`, opened and saved as the bot does in `_bot_claim_run_wizard`); a closed child service, or one the rule just closed, is descended through; a started one has no marked transition, so it stays open and the walk does not descend into it. The transition wizard calls it after `_cascade_done_to_children`, so a state with `auto_done_children_on_enter` keeps its cascade. **Code that writes such a state without a transition calls it itself** (radar: the weekly work permit bulk upload, `_apply_uploaded_permit_outcome`; the automatic close of holder services, `_auto_complete_holder_credential_services`).

**The context is replaced, not extended.** The rule runs inside the save of the parent's transition, whose context carries that transition's keys (`set_deadline_to_today`, `cancel_children`) and the parent's `default_*` values. `_execute_transition_in_code` builds the child's wizard from the user's `lang` / `tz` / `allowed_company_ids` plus the child transition's own context, as the browser does; extending the context would set the parent's deadline key on every child. Its optional `values` are the fields a person would type on the transition wizard (for example an appointment date); they replace the defaults of the click (19.0.1.1385; radar Change Appointment books the new main service with the new date this way).

**Best practice (Ries, 10-Oct-2026).** A new rule where a parent service's state moves its child services uses this pair; do not add another direct write of a child's state. The older direct writes (`_cascade_done_to_children`, `_cascade_cancel_to_subtree`, `cancel_children`, and the radar computes for the HR info and Travel Leg services) are listed, each with its design question, in [roadmap.md](roadmap.md) ("Move the hard-coded moves of child service states").

**What it does not do**: a Back from the parent's end state does not reopen a cancelled child service; the walk is not a cascade by state write, so a transition wizard whose save check holds leaves the child open for a person.

**For any record with a workflow, and the refusal (19.0.1.1334, radar decisions 145–147).** "Child services" has one meaning for every record with a workflow (`riverflow.state.mixin._workflow_child_services`): for a service its child services, for another record (an employee, a log entry, a ship) the services whose subject it is, a service whose parent has the same subject being reached through that parent. `_execute_child_transitions` lives on the mixin, so a state of an employee that carries `execute_child_transitions` lets his services that are not started close by their marked transition, from the same transition wizard hook. `riverflow.transition.refuse_with_open_services` makes the transition screen's save check refuse with an error that names the open services below the record (`_open_services_left_by`), and only those that the transition does not close by itself: the marked transitions for the target state's value (one helper, `_closing_transition_for`, read by the walk and the refusal), and for a service the older cascades (`cancel_children` and a cancelled target state with `auto_done_children_on_enter` cancel the whole tree; another target state with that flag closes the direct child services). Code outside riverflow that closes services after the state write is not counted as closing; first user Complete Termination of the radar employee, where such code (`_auto_complete_holder_credential_services`) has already closed the renewals before. Tests: `test_execute_child_transitions`.

Tests: `riverflow/tests/test_execute_child_transitions.py`; radar `crewradar_cuneus_sign/tests/test_permit_case_end_closes_child_services.py` and `test_wp_v2_routing.test_case_end_closes_the_child_services_not_started`.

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

**A form can show the workflow of a linked record in its header** (radar: a credential shows its service, 21-Nov-2026). The two header widgets act on the record of the form (`props.record`). For a linked record, give the form two computed fields from that record: `record._linked_transition_buttons_json()` (the buttons JSON with `res_model`, `res_id`, `layout` `form_header` and `reload_on_close`), shown with `widget="transition_buttons"`, which then runs each transition on the linked record and loads the form again; and its `state_id_statusbar_json`, read by `widget="riverflow_statusbar"` on a Many2one to its state with `options="{'statusbar_json_field': '<field>'}"`. Name the linked record above the states with the option `caption_field` of `riverflow_statusbar` (22-Nov-2026): a Many2one to the linked record, kept in the view with `invisible="1"`; the widget loads its name through `fieldDependencies` (Odoo reads only the id of an always-invisible Many2one) and shows it right-aligned above the states, as a link that opens the record. The transition buttons then align with the states, below the name. So the user sees whose buttons they are, and the name does not take room from the buttons on the header line. Test: `test_linked_transition_buttons.py`, hoot `riverflow_statusbar_caption.test.js`.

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
