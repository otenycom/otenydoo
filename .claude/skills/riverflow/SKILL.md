---
name: riverflow
description: "Riverflow workflow engine for Odoo 19: state machines, transitions, action contexts, services, Radar state records, check results, deadlines, bot dispatch, and chatter integration. Use when building or modifying workflows, transitions, or services."
---

# Riverflow Workflow Engine

Riverflow is a workflow automation engine for Odoo 19 (`riverflow`, depends on
`base`, `mail`, `oteny_shortcut`, `oteny_bot`). It provides state machines,
transitions, services, Radar views, dynamic check results, chatter integration,
and bot execution hooks.

## When to Use This Skill

- **Developers**: Create or modify workflow XML, transition wizards, service
  cascades, deadlines, check results, or bot execution hooks.
- **AI Agents**: Generate workflow XML and understand state/service invariants.
- **Business Analysts**: Understand workflow architecture, states, and Radar
  behavior.

## Quick Start

Workflow XML files define three elements (full guide:
[workflow-xml-guide.md](references/workflow-xml-guide.md)):

```xml
<odoo noupdate="1">
    <record id="workflow_example" model="riverflow.workflow">
        <field name="name">Example Workflow</field>
        ...
    </record>

    <record id="state_not_started" model="riverflow.state">
        <field name="workflow_id" ref="workflow_example"/>
        <field name="name">Not Started</field>
        <field name="sequence">10</field>
    </record>

    <record id="trans_to_started" model="riverflow.transition">
        <field name="from_state_id" ref="state_not_started"/>
        <field name="to_state_id" ref="state_started"/>
        ...
    </record>
</odoo>
```

## Core Concepts

### Workflows

A workflow is a state machine attached to an Odoo model (`riverflow.workflow`):

| Field | Purpose |
|---|---|
| `model_id` | Target Odoo model |
| `name`, `description` | Display name and description |
| `icon` | FontAwesome 4.7 glyph (see [Choosing the Workflow Icon](#choosing-the-workflow-icon)) |
| `is_recurring` | Looping workflow with no end state (see [recurring-services.md](references/recurring-services.md)) |
| `enforce_single_open` | Allows at most one open service per subject; reopening a closed service retires an unstarted sibling or refuses if started |
| `has_supply_time` | Shows `supply_time_of_day` on the Supply Order tab |

### Choosing the Workflow Icon

**Rule: pick the glyph for the completing ACTION the user performs—not the
subject and not the produced artifact.** Use **FontAwesome 4.7 only** (Odoo 19
ships FA 4.7; FA5+ classes render as empty boxes; guarded by
`riverflow/tests/test_workflow_icons.py`). Use solid glyphs for generic
communication workflows (`fa-envelope` Send Email, `fa-bell` Send Notification)
and outline glyphs for domain workflows performing that action (`fa-envelope-o`).
Avoid collisions within the same picker/model; changing a shipped icon on
existing databases requires a guarded post-migration because workflow XML is
`noupdate="1"`.

### States

Key fields on `riverflow.state`:

| Field | Purpose |
|---|---|
| `workflow_id`, `name`, `sequence`, `color_int` | Workflow parent, label, statusbar order (step by 10), color index (0–11) |
| `is_initial_state` | Stored, indexed Boolean: true for the lowest-sequence active state(s) of the workflow (matches `_is_started()`); drives cross-workflow unstarted vs in-progress filters ([service-state-filtering.md](references/service-state-filtering.md)) |
| `is_info_state` | Stored, indexed Boolean: true for active non-end states with no active outgoing transitions (informational states); separates non-actionable info rows from actionable child services ([service-state-filtering.md](references/service-state-filtering.md)) |
| `is_end_state` | Marks workflow completion (Done, Completed, Cancelled) |
| `is_cancelled_state` | Marks cancelled states (`active=True` but excluded from active logic) |
| `is_back_office_state` | Requires back-office handling |
| `is_supply_order_delivered` | Marks supply order delivery |
| `hide_in_statusbar` | Hides the state from the form status bar |
| `auto_progress_on_children_done` | Auto-advances to next state once all active child services reach an end state |
| `auto_done_children_on_enter` | Moves active non-end direct children to their first non-cancelled end state; when combined with `is_cancelled_state`, cancels the entire open subtree |
| `execute_child_transitions` | Named signal (e.g. `cancel`): executes each open child's matching `execute_on_parent_transitions` transition via its wizard |
| `is_owned_by_bot` | Marks a state worked by an automated agent (encode bot-vs-human ownership in states, never by flipping `responsible_team_id` in a self-loop) |
| `bot_login_hold` | Login-hold state for one-live-slot bot gating (see [bot-execute.md](references/bot-execute.md)) |

### Transitions

Key fields on `riverflow.transition`:

| Field | Purpose |
|---|---|
| `name`, `sequence`, `icon` | Action-oriented button label, order (restart at 10 per `from_state`), FA 4.7 icon |
| `from_state_id`, `to_state_id` | Source state (empty for initial start transition) and target state |
| `action_id` | Transition action (`transition_action_default`, `transition_action_email_sender`, `transition_action_register_service`, `transition_action_supplier_confirmed`); actions that send e-mail set `sends_email = True` |
| `action_context` | Python dict literal merged into the transition wizard context (`_prepare_action_context`) |
| `to_responsible_team_id` | Responsible team after transition |
| `execute_on_parent_transitions` | Named signal matching a parent state's `execute_child_transitions` |
| `show_in_start_wizard`, `allowed_subject_model_ids` | Controls visibility of blank start transitions in the unified Add Service picker |

**Critical transition rules:**

- **Set `to_responsible_team_id` on every non-end transition:** The transition
  wizard writes `responsible_team_id = transition.to_responsible_team_id` for
  any non-end target state; leaving it empty silently blanks the team.
- **Audit remarks (`_audit_log_remark`):** When `oteny_audit` is installed
  (`riverflow` has no hard dependency on it), `riverflow.state.mixin._audit_log_remark(key, label, text)` writes remarks with label `"Transition"`: key `"transition"` for every wizard transition (recording `transition.name`), and key `"process"` for automatic cascades (`"Done. Executed by parent."`, `"Cancelled. Executed by parent."`, `"<state>. Executed by child services."`). Test: `test_transition_audit_remark.py`.
- **Transitions from archived records:** `records_to_transition_ids` reads with
  `active_test=False` so reactivation steps work from archived records.
- **Kanban drop is a step:** Dragging a card across `state_id` columns on any
  `riverflow.state.mixin` kanban opens the first matching transition wizard
  (`action_kanban_drop`, `kanban_renderer_patch.js`) instead of writing
  `state_id` directly. After OK, moved cards pin to the top of their column
  until reload and receive the 10-second `row-bg-info` change highlight
  (`riverflow.highlight.row.mixin`).
- **Action-with-outcome = transition, not state:** Model branching outcomes as
  one transition whose wizard rewrites `vals["state_id"]` in
  `update_write_values()`, never as artificial resting states.

### Transition Action Context

`action_context` supports three kinds of keys:

1. **Bare context flags** read by wizard Python code:
   - Deadlines (checked in order after `update_write_values`): `clear_deadline`,
     `set_deadline_to_today`, `followup_in_days`, `next_deadline_weekday`,
     `ask_deadline`, `set_deadline_relative` (`{'from': ..., 'days': ...}`),
     `snooze_deadline_days` + `snooze_deadline_cap_field`.
   - Child cascades: `execute_child_transitions` (e.g. `'cancel'`; preferred
     over legacy `cancel_children`).
   - Email & chaining: `keep_service_name`, `template_recipients_only`,
     `offer_next_transition_id_ref`.
2. **`default_*` keys** passed directly to Odoo's `default_get()` for
   wizard-only fields (such as `default_name_invisible`,
   `default_planned_start_date_required`).
3. **`*_id_ref` keys** resolved from XML IDs to integer IDs by
   `_process_references()`.

### Services, Deadlines, Cascades, and Auto-Add

`riverflow.service` models tasks attached to a subject (`res_model`, `res_id`,
indexed via `_res_model_res_id_idx` and `root_id`). Key rules live in
[services-deadlines-and-cascades.md](references/services-deadlines-and-cascades.md) and [deadlines-bulk-and-auto-add.md](references/deadlines-bulk-and-auto-add.md):

- **Placement & unified Add Service picker (`19.0.2.1`)**: `can_be_root_service`,
  `can_be_child_service`, `standalone_only`, `picker_visibility`,
  `allowed_subject_model_ids`, and template authoring mode
  (`add-service-and-templates.md`).
- **Subject cascade & Group Events**: `subject_from` (`'parent'`, `'own'`, or
  domain hook). Multi-person **Group Events** use a subjectless root service
  (`res_id = 0`) with per-person child attendee services setting
  `subject_from = 'own'`.
- **Service company**: Follows supply order → parent service → subject's
  `company_id` → selected company ([service-company.md](references/service-company.md)).
- **Service lifecycle helpers**: `_is_started()` checks whether a service left
  its initial state; `_enter_state_programmatically(target_state, vals=None, remark=None)`
  and `_run_state_entry_cascades(...)` run shared programmatic state entries
  (deadline on entry, bot-claim fence, audit remark, deferred children, parent
  auto-progress, Done/Cancel child cascades, `execute_child_transitions`) with
  no `flush_recordset()` calls; deferred children (`create_on_state_id`),
  auto-progress, `execute_child_transitions`, and incomplete-children warnings.
- **Deadlines & bulk actions**: State-driven deadline on entry, appointment-linked
  day-0 deadlines, weekend shifting (`weekend_deadline_rule`), bulk deadline
  update, Run Transition on many records (grouping `allow_bulk=True` transitions
  across multiple `from_state_id` values by `(workflow_id, name, action_id)` and
  accepting optional `deferred_specs` to stage drafts atomically at bulk
  `action_save()`), and Auto-Add rules.
- **Staged draft services (`is_draft`)**: `riverflow.service.is_draft` (`Boolean`,
  indexed, `copy=False`, created with `active=False, is_draft=True` via
  `_stage_draft_service_from_template()`) lets callers open a real transition
  wizard for a service that does not exist yet without creating a live service
  if the user clicks **Cancel**. `_oteny_audit_ignore_record()` silences
  `oteny_audit` while `is_draft=True`; `riverflow.transition.wizard.action_save()`
  activates staged drafts (`active=True, is_draft=False`, creating missing
  `riverflow.state.record` rows with `clean_context`) atomically with the
  transition save so the final live service is audited cleanly; a daily cron
  unlinks unactivated drafts older than 24 hours.
- **Filtering owner records by related service state**:
  `riverflow.service.state.filter.mixin`
  (`riverflow/models/riverflow_service_state_filter.py`) provides reusable
  search-domain helpers (`_resolve_service_state_query`,
  `_search_by_related_service_state`, `_combine_service_state_search_domains`)
  with Odoo 19 `any`/`any!`/`Query` handling, lazy memoized owner exclusion, and
  virtual-state mapping for owners without a service yet. Paired with
  `riverflow.state.is_initial_state`, `riverflow.state.is_info_state`,
  `riverflow.team.short_name` (`get_short_label()` / `_derive_short_label()` for
  compact team badges), and `riverflow/static/src/search/search_bar_patch.js`
  (enabling `▸` dropdown autocomplete on `many2many` `riverflow.state` search
  fields) ([service-state-filtering.md](references/service-state-filtering.md)).
- **Built-in workflows**: Task (`workflow_service_task`), Send Email
  (`workflow_service_send_email`), Send Notification
  (`workflow_service_send_notification`), Review, and Recurring workflows
  ([recurring-services.md](references/recurring-services.md)).

### Radar & State Records

`riverflow.state.record` provides the unified Radar view across services and
workflow-tracked subjects. Full details:
[radar-state-records.md](references/radar-state-records.md).

## Writing Check Results and Screen Texts

`riverflow.check.result` stores dynamic validation findings (`info`, `warning`,
`error`) with optional `detail_html`, `action_label`, `action_resolve()`, and
the interactive `riverflow_check_result_tags` popover widget (`19.0.1.1503`),
backed by `riverflow.tombstone.mixin` (retire instead of delete in computes).

For full check-result schema, compact pill naming rules (≤ 31 chars), screen
text writing standards, and tombstone rules, see
[check-results-and-tombstones.md](references/check-results-and-tombstones.md).

## Bot Execute and One Live Slot

Bots discover transitions through `transition_buttons_json`, call public
`prepare_transition_action` over `/json/2/`, open the returned action via
`oteny.form.session`, and execute through `action_save` (never writing
`state_id` directly). `riverflow.state.bot.mixin` enforces one live slot per
workflow with inline queue drain and signed-in `work`-exit login-park resume.

- Technical spec & hooks: [bot-execute.md](references/bot-execute.md)
- Bot runtime Talent: [`talents/riverflow-execute-talent/`](../../../talents/riverflow-execute-talent/SKILL.md)
- Operator note: [talent-author-workflow.md](references/talent-author-workflow.md)

## Technical Reference: Wizards, Chatter, and UI

Full model/wizard hierarchy, dynamic selection fields, **Save Check**
(`riverflow.save.check.mixin`), **Chatter Mixin** (`unreviewedMessageCount` +
bus updates), **Wizard Upload-Race Prevention**
(`many2many_binary_upload_patch.js`), **Wizard Attachment Posting & GC**
(`_move_uploads_to_service`, `_gc_wizard_uploads`), **Email Sender Wizard**,
**Review Email Bounce**, `reset_workflow_to_xml`, shared timeline components,
and the complete **Key Files** tree live in
[chatter-wizards-and-ui.md](references/chatter-wizards-and-ui.md).

## References

- [Workflow XML Guide](references/workflow-xml-guide.md) — Complete XML syntax, patterns, and workflow retirement
- [Services, Templates, and Child Cascades](references/services-deadlines-and-cascades.md) — Placement, subject cascade, Group Events, template cloning, deferred children, parent/child cascades
- [Deadlines, Bulk Operations, and Auto-Add](references/deadlines-bulk-and-auto-add.md) — Service deadlines, deadline on entry, weekend rule, bulk deadlines and transitions, Radar shortcuts, auto-add rules, single-open reopen
- [Check Results and Tombstones](references/check-results-and-tombstones.md) — Actionable check results, screen text rules, tombstone mixin
- [Technical Reference: Wizards, Chatter, and UI](references/chatter-wizards-and-ui.md) — Models, wizards, Save Check, chatter review, upload-race patch, attachments, bounce tasks, Key Files
- [Bot Execute and One Live Slot](references/bot-execute.md) — Bot execute API, one-live-slot gating, inline drain, login-park resume
- [Add Service & Service Templates](references/add-service-and-templates.md) — End-user guide for unified Add Service and template authoring
- [Send Email in the Chatter](references/chatter-send-email.md) — Staff Send Email, Reply All, and one-off Forward isolation
- [Reviewing Messages](references/review-messages.md) — Radar inbox and Mark as Reviewed
- [Radar & State Records](references/radar-state-records.md) — Unified Radar model and views
- [Service Company](references/service-company.md) — Live company resolution order and extension points
- [Recurring Services](references/recurring-services.md) — Looping workflows without end states
- [Team Channels](references/team-channels.md) — Team Discuss channel routing
- [Bulk Email Sending](references/bulk-email-sender.md) — Per-service batch email sending
- [PDF Preview Dialog](references/pdf-preview-dialog.md) — Shared PDF viewer dialog
- [Service State Filtering](references/service-state-filtering.md) — `is_initial_state`, `is_info_state`, `riverflow.team.short_name`, `SearchBar` `many2many` state autocomplete, and `riverflow.service.state.filter.mixin`
- [Service Tree Order](references/service-tree-order.md) — `display_order` numbering
- [Roadmap](references/roadmap.md) — Pending work and active plans
- [Odoo Development](../odoo-development/SKILL.md) — Generic Odoo 19 coding, compute, view, and testing patterns
