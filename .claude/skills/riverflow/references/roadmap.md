---
name: riverflow-roadmap
description: Active and pending roadmap items for the Riverflow workflow engine module.
sync_to_knowledge: false
---

# Riverflow Development Roadmap

Development items for the Riverflow workflow engine module.

## Pending

- [ ] **Requests to outside parties: automatic reminders, then a request portal** *(plan [outside-requests-inspired-by-content-snare.md](../plans/outside-requests-inspired-by-content-snare.md), decisions D1 to D8)*. First build: waiting states run Send Reminder automatically twice in the responsible team's name, holding while an outside reply is unread or bounced, then escalate. Follow-up: request portal (private link + PIN, document upload). · [BC 10587181288](https://3.basecamp.com/5527227/buckets/38887735/todos/10587181288) · [BC 10587181958](https://3.basecamp.com/5527227/buckets/38887735/todos/10587181958)
- [ ] **Incoming email inbox and Change Service Subject wizard** *(plan [incoming-email-inbox-and-service-subject.md](../plans/incoming-email-inbox-and-service-subject.md))*. Forwarded emails/scans land as standalone services via `message_new`, with a `riverflow.change.subject.wizard` to attach them to the right subject later. Open: Q1–Q5. · [BC 10502996732](https://3.basecamp.com/5527227/buckets/38887735/todos/10502996732)
- [ ] **Internal Question service** *(plan [internal-question-service.md](../plans/internal-question-service.md), decisions settled)*. Dedicated `Internal Question` workflow (`Asked` → `Answered` → `Closed` / `Cancelled`) with custom start/reply/answer screens, chatter **Team Question** button, Email Sender Wizard colleague redirect, and feature toggle `riverflow.internal_question_enabled`. · [BC 10441898203](https://3.basecamp.com/5527227/buckets/38887735/todos/10441898203)
- [ ] **Team membership (`res.users.member_team_ids`)** *(Priority: later)*. Plain many2many team membership on `res.users` (`SELF_WRITEABLE_FIELDS`, no default team, no record filtering), removing legacy `home_team_id` and colleague message copy. · [BC 10447209848](https://3.basecamp.com/5527227/buckets/38887735/todos/10447209848)
- [ ] **Radar favorites per team & responsive shortcut banner** *(Priority: later)*. Share `ir.filters` by `riverflow.team` alongside `user_ids`, plus responsive one-line `oteny_shortcut` banner with `+N` expander/search and mobile bottom sheet. · [BC 10436040736](https://3.basecamp.com/5527227/buckets/38887735/todos/10436040736)
- [ ] **Run Transition on every model with workflow states and on all Radar row types.** Bind **Actions > Run Transition** to the list view of every model carrying `riverflow.state.mixin`, resolve all `riverflow.state.record` rows via `(master_model, master_res_id)` (deduplicating `start`/`end` pairs), make derived transition wizards bulk-safe, and enable `allow_bulk` on built-in Task and Review transitions. · [BC 9429383457](https://3.basecamp.com/5527227/buckets/38887735/todos/9429383457)
- [ ] **Save check, phase 3**: Migrate remaining consumer wizards (`cuneus.weekly.bulk.upload.wizard`, `crewradar_sign.document.wizard`, `mfnl.ask.barney.wizard`) to `_save_check()`.
- [ ] **Move remaining hard-coded child state moves to `execute_child_transitions`**: Migrate `_cascade_done_to_children` (`auto_done_children_on_enter` on normal end states) and two-way computed info-service state syncs where appropriate. (Note: cancel cascades via `auto_done_children_on_enter` and `cancel_children` are already migrated.)
- [ ] **Add Service picker follow-ups**: Optional `allowed_subject_workflow_ids` restriction (narrowing templates by subject workflow, not only subject model), group-prefixed template naming convention, and optional keyboard shortcut inside Add Service.
- [ ] **`_ids_ref` key in `action_context`**: Resolve a list of xmlids (for example `default_tag_ids_ref`) alongside existing `_id_ref`.
- [ ] **Recurring service with a subject or parent**: Define end-state / cancel-cascade / `refuse_with_open_services` rules before building a subject-bound recurring workflow.
- [ ] **Bulk transition with `next_deadline_weekday`**: Compute per-record proposed deadline when running in bulk rather than applying the first record's proposal to all records.
- [ ] **Show `res_name` ("Subject of Service") on child-service links/lists** so the cascaded subject is visible directly on the Child Services tab.
- [ ] **Move Services wizard**: Allow repointing a root service to another employee (not only another log entry) where `allowed_subject_model_ids` allows.
- [ ] **19.0.1.1266 pre-migrate edge case**: On databases with partial-update drift where both `riverflow` and `crewradar` declare `team_cuneus_yangon`, drop the duplicate `riverflow` xmlid row before moving.
- [ ] **Documentation follow-ups**: Auto-add domain examples, transition action extension guide, service tree customization, and workflow visualization diagram generator.

## Completed

- [x] **Unified Add Service picker, blank start transition filtering, and template authoring mode** (`19.0.2.1`, live 11-Dec-2026). Single-column picker with one search box, collapsible **Show auto-added & other templates**, `show_in_start_wizard` / `allowed_subject_model_ids`, `standalone_only` / `picker_visibility`, inline validation, and template authoring mode. See [add-service-and-templates.md](add-service-and-templates.md). · [BC 10598001310](https://3.basecamp.com/5527227/buckets/38887735/todos/10598001310)
- [x] **Actionable check results (`detail_html`, `action_label`, `action_resolve`, pill popover)** (`19.0.1.1503`, `5a6343fd`). Compact pills (≤ 31 chars) open popovers with HTML details, SPA links, and one-click `Fix` resolution. See [check-results-and-tombstones.md](check-results-and-tombstones.md).
- [x] **Chatter Send Email, Reply All, one-off Forward, and forward side-conversation isolation** (`f71c1f1`, `fe3b6d1b`, live Nov–Dec 2026). See [chatter-send-email.md](chatter-send-email.md). · [BC 10586847023](https://3.basecamp.com/5527227/buckets/38887735/todos/10586847023)
- [x] **Group Event coordination service foundation** (`84322f34`, live 30-Nov-2026): `subject_from='own'` on child attendee services under a subjectless root coordination service, plus child-only placement fix.
- [x] **Wizard attachment persistence and autovacuum GC** (`19.0.1.1407`, live 8-Nov-2026): `_move_uploads_to_service` and `ir.attachment._gc_wizard_uploads` (sparing `access_token` pasted images).
- [x] **Appointment-linked service deadlines** (`19.0.1.1391`, narrowed `19.0.1.1437`): Appointment deadlines lock read-only for day-0 templates and follow appointment changes.
- [x] **Recurring services** (`19.0.1.1382`, live 29-Oct-2026). See [recurring-services.md](recurring-services.md).
- [x] **Service company follows parent / subject** (`19.0.1.1374`, live 27-Oct-2026). See [service-company.md](service-company.md). · [BC 10446199806](https://3.basecamp.com/5527227/buckets/38887735/todos/10446199806)
- [x] **Transition remarks in audit log** (`19.0.1.1373`, `oteny_audit 19.0.1.687`): `_audit_log_remark` writes `transition` and `process` remarks.
- [x] **Mark as Reviewed in chatter top bar** (`19.0.1.1358`, live 23-Oct-2026): live `unreviewedMessageCount` pill + bus updates. See [review-messages.md](review-messages.md).
- [x] **Kanban drop as transition step + moved-card highlight** (`19.0.1.1311`, `19.0.1.1317`).
- [x] **Save Check mixin (phases 1 & 2)** (`19.0.1.1288`): `_save_check()` confirm-warnings gate on transition wizards.
- [x] **Deferred child services (`create_on_state_id`), `execute_child_transitions`, auto-progress on children done, and incomplete-children warning** (`19.0.1.1284`, `19.0.1.1321`).
- [x] **Review email bounce task** (`19.0.1.1281`), **Team Channels** (`19.0.1.1275`), **Bot Execute door & One Live Slot** (`19.0.1.1218`, `19.0.1.1237`, signed-in `work`-exit login-park resume), **Wizard upload-race prevention** (`many2many_binary_upload_patch.js`, `92bd590a`), **Workflow icon FA 4.7 audit** (`19.0.1.1198`), **Weekend deadline rule** (`19.0.1.1025`), and **Radar view shortcuts**.
