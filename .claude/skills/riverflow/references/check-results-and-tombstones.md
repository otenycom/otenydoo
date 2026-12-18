---
name: riverflow-check-results-and-tombstones
description: Check results (including actionable popovers, detail_html, action_resolve), writing screen texts, and tombstone retirement in riverflow.
---
# Riverflow — Check Results and Tombstones

Part of [Riverflow](../SKILL.md).

### Check Results on a Service (19.0.1.1294)

A check result (`riverflow.check.result`: check type, severity info/warning/error,
name) is the project's mechanism for a note that tells someone working a record
something about it. It shows as a coloured Issue tag on the record's form and in the
Radar **Issues** column of its state record, and it matches the Radar "Has Issues"
filter. A result disappears when its condition stops holding; there is no per-check
"ignore".

Services can carry check results since 2026-10-04 (Ries: the mechanism and its view
belong in riverflow; an app only produces checks):

- `riverflow.check.result.service_id`, and the base `_compute_state_record_id` routes a
  service-anchored result to the service's own state record (Radar row). An app that
  adds other anchors (log entry, employee, ship) routes those itself and calls `super()`
  for the rest.
- `riverflow.service` inherits `riverflow.check.results.mixin` and has a stored
  `check_result_ids` (`models/riverflow_service_check_results.py`), shown on the service
  form as the regular field Issues after Tags, hidden when empty, as on the log entry
  form (19.0.1.1338; until then a line at the top of the page). Every list of services
  shows them as an optional Issues column, shown by default: the services list, the
  supply order list, the child services on the form, and the apps' Services tabs
  (radar credential dependencies follow-up, Ries 11-Oct-2026). A new list of services
  gets the same column.
- An app produces checks through three hooks: `_get_services_with_checks` (the services it
  claims — the compute does nothing, and never searches, for a service no producer
  claims), `_get_service_check_types` (the types the sync owns; it never touches another
  compute's rows) and `_get_service_check_results` (the dicts, with `service_id`).
- Base trigger: `active` and `state_id.is_end_state`. Keep a producer's triggers narrow.
  In radar, a trigger on the employee's credentials broke the plan-item link of
  auto-added services, and one on the credential plan items broke the daily auto-close
  job ("Could not find all values of rivercreds.plan.item to flush"); the first producer
  therefore recomputes in its daily job instead.
- The compute skips while the registry loads; a migration calls
  `_compute_check_result_ids_impl()` directly.
- First producer: `crewradar_creds` `placement_already_covered` (One per Placement).
  Tests: `tests/test_service_check_results.py` (hooks patched).
- **Actionable check results (`19.0.1.1503`):** `riverflow.check.result` carries optional `detail_html` (`fields.Html`, sanitized) and `action_label` (`fields.Char`), normalized in both branches of `compare()`, plus overridable `action_resolve()` (consumer modules dispatch on `check_type` and return an action with `views`). `riverflow_check_result_tags` replaces `many2many_tags` on form/list/kanban views (keep `many2many_tags` on calendar popovers): clicking a pill with `detail_html` or `action_label` opens `CheckResultPopover` with SPA `/odoo/m-<model>/<id>` links and the Fix button, without triggering list-row navigation. `_sync_check_results()` strips ambient `default_*` keys via `clean_context()` so wizard defaults never leak onto unrelated check results. Tests: `tests/test_service_check_results.py`, `static/tests/check_result_tags.test.js`.

### Writing Check Results and Screen Texts

Rules for every module that produces check results or shows warnings (moved here
from the radar CLAUDE.md on 11-Oct-2026: they belong to the concept, not to the
agent rules).

- **A screen reads the check result; it never repeats its rule** (Ries,
  10-Oct-2026). When a transition wizard, a save check or a view needs a fact that
  a check result on the record already states (radar example: "Final Salary
  Before Termination" on the employee), look up that check result
  (`check_result_ids`, by `check_type`, `active` and not `to_be_deleted`) and use
  its severity and text. Do not call or copy the rule behind it: one rule, one
  text, and the screen and the Issues never disagree.
- **Texts on screen are short and general** (Ries, 10-Oct-2026). A warning or an
  error states the rule and the way out in one or two sentences. It never names a
  context that the system cannot see (a country's law, where an employee goes, why
  he leaves), because the text then reads wrong in the other cases.
- **The topic comes first** (Ries, 11-Oct-2026). A short Issues column cuts the
  end of a tag, so the subject of the issue leads: "Rijnvaartverklaring is
  blocking", not "Blocked by Rijnvaartverklaring"; "A1 is blocked", not "Blocks
  A1". A filter name may keep the long form ("Blocked by Dependency"): a filter
  menu has room.
- **A check text has at most 31 characters** (Ries, 4-Nov-2026). The Issues tag
  (`many2many_tags`) has a fixed maximum width, in the form and in the list, and
  shows about 31 characters; the rest is only in the tooltip. Write the text so
  that what the reader acts on, a date included, is in those 31 characters: cut
  filler words ("is", "waiting") before the facts. Radar example: "DE Work Permit
  due 19-Oct-27" (28), not "DE Work Permit is waiting, due 19-Oct-27" (40),
  which hid the date. A subject name that alone is long (a credential type group)
  counts against the limit.
- **A release that changes a check's rule or text recomputes the stored results**
  (Ries, 11-Oct-2026). Check results are stored, and many have no trigger of
  their own, so without a recompute they keep the old text until the next daily
  job, which is off on a neutralized copy. The release's migration recomputes
  them in its `end-migrate.py` (after the registry is loaded; odoo-development
  `migrations.md`), so a deploy and a restore show the current texts at once.
  Radar example: crewradar_creds `migrations/19.0.2.305/end-migrate.py`.
- **A release that retires a `check_type` selection value must unlink its rows
  explicitly in a migration.** Removing a value from both `selection_add` and
  `ondelete` in the same upgrade never runs `ondelete="cascade"`: Odoo's
  `ir.model.fields.selection._process_ondelete()` looks up
  `(field.ondelete or {}).get(selection.value)` on the newly loaded Python class,
  gets `None`, and deletes only the selection metadata row while leaving existing
  `riverflow_check_result` rows behind. Because every `_sync_check_results`
  caller filters `check_type` by an explicit allowlist of current types, those
  orphaned rows stay on records permanently. In `end-migrate.py` (or
  `post-migrate.py`), find remaining rows by SQL and unlink them through the ORM
  with `active_test=False` so stored dependents recompute:
  `env["riverflow.check.result"].with_context(active_test=False).browse(ids).unlink()`.
  (Radar incident, 18-Dec-2026: 75 `site_rijnvaart_*` rows survived `19.0.7.1`
  until `crewradar_cuneus_sign` `19.0.10.5`.)

### Tombstones: Retire Instead of Delete in a Compute (19.0.1.1299)

`riverflow.tombstone.mixin` (`models/riverflow_tombstone_mixin.py`) is the one
way a compute removes records it no longer needs (radar plan
`tombstones-instead-of-deletes-in-computes`, Ries 2026-10-08). `unlink()` inside
a compute runs every pending compute and clears the cache; that left a stale
"No open Arrange Work Permit service" warning and caused "Record does not exist"
errors. `records._retire()` flags `to_be_deleted`, archives (`active` False),
clears the stored set-null links, retires the cascade children on the mixin and
registers one pre-commit purge; `_gc_tombstones` (autovacuum) is the fallback.
The rules for readers (filter the flag with `active_test=False`, `any` instead
of `!= False`, `AND NOT to_be_deleted` in SQL, depend on `.active`) are in
[Compute Side Effects and Wizard Patterns — Do Not Unlink Inside a Compute That a Read Can Trigger](../../odoo-development/references/compute-side-effects-and-wizards.md#do-not-unlink-inside-a-compute-that-a-read-can-trigger).

- **Check results** (`riverflow.check.result`) use it: `_sync_check_results`
  skips flagged rows (a caller in an `active_test=False` env finds them) and
  retires instead of `unlink()`; a retired row is never revived. Every sync
  scope search filters `("to_be_deleted", "=", False)`.
- **Services** (`riverflow.service`) use it for the services a compute removes
  (radar: the info service of a cancelled supply order, the HR info service of
  an AB appointment). Users keep archiving services: `active` stays writable
  (`readonly=False`), the manual-archive guard in `write` skips a retire, the
  unlink guards check only unflagged rows (the purge deletes what a compute
  removed), and the purge deletes flagged rows only. `display_order` and the
  auto-add dedup leave retired services out; `is_open` follows `active`, so the
  partial unique "one open service" index never counts a retired one.
- Tests: `tests/test_tombstone_mixin.py` (hide at once, no cache clear, one
  purge step, a second round when the purge's flush retires more, a
  user-archived row survives).
