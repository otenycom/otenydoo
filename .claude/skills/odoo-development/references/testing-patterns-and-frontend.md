---
sync_to_knowledge: false
---

# Testing Patterns and Frontend Tests

Patterns for writing Odoo 19 Python ORM tests, non-superuser ACL checks, recompute-migration tests, common pitfalls, Hoot JS unit tests, and browser testing.

Part of [Odoo Development](../SKILL.md). For test commands, Odoo.sh CI-safe rules, and external HTTP/secret hygiene, see [Testing Guidelines](testing-guidelines.md).

## Writing Tests

### Test Setup: Prefer setUpClass Over setUp

Use `setUpClass` (runs once per class) instead of `setUp` (runs before every test method) for shared test data. Odoo's `TransactionCase` creates savepoints per test method, so data created in `setUpClass` persists while per-test changes are rolled back automatically. This is safe and significantly faster for classes with many tests.

**Pattern**: Create shared base records (employees, ships, contracts, rates, state refs) in `setUpClass`. Keep per-test data creation (log entries, invoices, services that tests modify) in individual test methods or helper methods.

**Conversion rules**:

- `def setUp(self)` becomes `@classmethod def setUpClass(cls)`
- `super().setUp()` becomes `super().setUpClass()`
- All `self.` references become `cls.` within the setUpClass body only
- Test methods continue using `self.xxx` (Python class attribute lookup)
- Helper methods called from test methods stay as instance methods
- Assertions (`self.assertTrue`) cannot be used in `setUpClass` -- use `if not ...: raise ValueError(...)` instead
- If `setUpClass` calls a helper that is an instance method, either inline the call or make the helper a classmethod

**When to keep setUp**: Only if a test class genuinely needs fresh records before every single test method (rare -- savepoint rollback handles most cases).

### Audit Logging Is Skipped Automatically During Tests

`oteny_audit` (`oteny_audit/models/base_patch.py:_should_skip_audit_logging`) skips automatic ORM write logging (`create`/`write`/`unlink`/`_flush`) whenever `odoo.modules.module.current_test` is truthy — across single-process runs, Odoo.sh, and `odoo_parallel_tests` workers — avoiding ~15–20% wasted audit-table inserts and `precommit.data` deepcopy overhead on non-audit tests. Automatic audit logging stays **enabled** in three cases:

1. The running test class lives in `odoo.addons.oteny_audit.*`.
2. The running test class declares `enable_audit_logging = True` (use this on cross-module audit test classes such as `TestTransitionAuditRemark`, `TestSalaryTimelineAudit`, `TestWilmaAuditIgnore`, `TestCloudFilestoreCacheAudit`). A few large end-to-end classes set it too, so that the audit hooks stay under test on the business models' writes: `TestCuneusDeEmployeeLifecycle`, `TestCredentialServiceFollowsCredential`, `TestLogEntryCheckResults`, `TestBillingTftSegments` (5-Dec-2026).
3. The call passes `oteny_audit_force=True` in `env.context` (useful for a single audit-checking method inside a large unrelated test class, e.g. `TestOtenyBot.test_activity_log_models_are_audit_ignored`).

Note: tests that insert rows into `oteny.audit.log` directly via `env["oteny.audit.log"].create(...)` do not need any opt-in.

### General Best Practices

- Don't rely on global demo data
- Set up test records in `setUpClass` (preferred) or `setUp`
- A `riverflow.service` on `crewradar.log.entry` should use a **real** `res_id`. A fake `1` or `999999` no longer raises — `_compute_log_entry_id` resolves `res_id` through a batched `exists()`, so the subject degrades to "no log entry" and `employee_id` / `site_id` come back empty. That is a silent pass, not a correct test: an invented id gives the clone hooks nothing to bind to and quietly hollows out whatever the test meant to assert. Reuse the fixture entry when the test only needs a second **service**. Pin: `test_dangling_subject_reference_resolves_to_no_subject` in `crewradar/tests/test_log_entry_service.py`.
- Combine related edge cases in single test for performance
- Test both positive and negative scenarios
- **Prefer `BaseCase` for pure-Python test classes** that never touch `self.env` or `self.cr`: `TransactionCase` opens a cursor, creates a savepoint, and clears registry caches per test method, whereas `BaseCase` runs in <1 ms with zero database work.
- **Avoid triggering planning/timeline cascades on unrelated fixtures**: set `ignore_for_planning=True` on test employees and sites when the test does not exercise crew planning, so fixture creation does not build planning slots or generated gap entries.
- **Match flush scope to the assertion**: in test helpers, prefer targeted `record.flush_recordset(["field"])` / `Model.flush_model(["field"])` over `self.env.flush_all()` when flushing everything would fire unrelated stored triggers; conversely, call `self.env.flush_all()` before `Model.search(...)` when asserting that a `setUpClass` child record was retired by a parent field write (since `search()` only flushes fields on the searched model, not pending inverse computes on the parent).
- **Deterministic PDF checksums in tests**: when testing SHA-1 checksum reuse after ReportLab overlay merges, build a clean blank page with `PdfFileWriter().addBlankPage(...)` rather than a fixture PDF that declares `/F1` (which causes PyPDF2 `mergePage` to rename the overlay font with a random UUID on every render).
- **Test contracts, not prompt prose or diagnostic logs.** For LLM prompts and knowledge articles, assert wiring, code-read JSON keys, and prompt-assembly invariants; do not assert exact natural-language substrings that break on copy edits. Never commit a diagnostic test method that only logs output without assertions.

```python
@tagged("crewradar", "post_install", "-at_install", "test_logbook")
class TestLogEntry(TransactionCase):
    
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Create shared test data once for all tests in class
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Employee',
            'department_id': cls.env.ref('crewradar.hr_department_crewradar').id,
        })
        cls.ship = cls.env['crewradar.site'].create({
            'name': 'Test Ship',
            'ignore_for_planning': True,
        })
        cls.state_work = cls.env.ref('crewradar.log_entry_crew_change_working')
    
    def test_work_entry_requires_ship(self):
        """Work entries must have a ship assigned."""
        with self.assertRaises(ValidationError):
            self.env['crewradar.log.entry'].create({
                'employee_id': self.employee.id,
                'work_status': 'work',
                'start_date': '2024-01-01',
                'end_date': '2024-01-15',
                # Missing site_id - should raise
            })
```

### ACLs Are Bypassed by Superuser — Add a Non-Superuser Access Test

`TransactionCase` tests run as **superuser (`SUPERUSER_ID`/admin)**, which **bypasses all `ir.model.access` and record rules**. So a wizard/model test can pass in CI while real users hit *"You are not allowed to access …"*. This blind spot shipped a missing ACL on `crewradar_cuneus_sign.wp.waive.wizard` (a new transient model needs its own access rule — see [Views and Wizards Patterns](views-and-wizards-patterns.md#inheriting-transient-wizards-need-their-own-irmodelaccess)).

When adding a new model — especially a wizard reachable by non-admin users — add a cheap regression test that checks a plain internal user has access, using `has_access(operation)` (Odoo 19; returns a bool — `check_access(op)` raises, `check_access_rights` is the legacy name):

```python
def test_wizard_accessible_to_internal_user(self):
    user = self.env["res.users"].create({
        "name": "Test HR User", "login": "test_hr_user",
        "group_ids": [Command.set([self.env.ref("base.group_user").id])],  # Odoo 19: group_ids, not groups_id
    })
    Wizard = self.env["x.new.wizard"].with_user(user)
    self.assertTrue(Wizard.has_access("create"))
    self.assertTrue(Wizard.has_access("write"))
```

### Asserting on Rendered HTML — Parse It, Never Just `assertIn`

`assertIn("role=\"combobox\"", body)` proves a **string** contains markup. It does not prove a browser will build the DOM you meant. The two differ whenever HTML's tag-omission rules apply, and then the test is green while the feature is dead.

The MFNL stub shipped exactly that. `_select()` rendered a dropdown as `<p data-mfnl-combo>…<ul role="listbox">…</ul></p>`. A `<p>` **cannot** contain a `<ul>`, so every parser closes the `<p>` first and the list becomes a **sibling** of the wrapper. The page's click handler looked the list up with `box.querySelector('[role="listbox"]')`, got `null`, and the widget could never open. Eleven `assertIn` assertions passed on that markup.

Assert on the parsed tree instead. `lxml` ships with Odoo and reproduces the same tag-omission behaviour as the browser, so no headless browser is needed for this class:

```python
from lxml import html as lxml_html

doc = lxml_html.fromstring(body)
trigger = doc.xpath('//*[@role="combobox"][@aria-controls="sector-list"]')
self.assertTrue(trigger)
wrapper = trigger[0].xpath('ancestor::*[@data-mfnl-combo][1]')
# the list must really be INSIDE the wrapper in the parsed tree
self.assertTrue(wrapper[0].xpath('.//*[@role="listbox"]'))
```

**The rule**: when a test's subject is *interactive behaviour* — a widget opening, a handler finding its target, a control being reachable — assert against a parsed DOM (or a real browser). Reserve `assertIn` for content and labels, where the string genuinely is the fact.

The block-level tags that close an open `<p>` include `ul`, `ol`, `div`, `table`, `form`, `h1`–`h6`, and another `p`. Wrapping any of them in a `<p>` is always a bug, even when the emitted string looks correct.

### Compute Method Testing

**Never call `_compute_*` methods directly**. Rely on `@api.depends` triggers:

```python
def test_total_computed_on_line_change(self):
    """Total should recompute when lines change."""
    order = self.env['sale.order'].create({...})
    
    # Don't do this:
    # order._compute_total()
    
    # Do this: modify dependency and check result
    order.line_ids = [Command.create({'amount': 100})]
    self.assertEqual(order.total, 100)
    
    order.line_ids = [Command.create({'amount': 50})]
    self.assertEqual(order.total, 150)
```

### Avoiding Flushes

Don't call `invalidate_recordset()` or rely on database flushes:

```python
def test_entry_count(self):
    """Employee entry count should update automatically."""
    employee = self.env['hr.employee'].create({'name': 'Test'})
    
    # Create entry
    entry = self.env['crewradar.log.entry'].create({
        'employee_id': employee.id,
        ...
    })
    
    # Don't do this:
    # employee.invalidate_recordset()
    # self.env.cr.commit()
    
    # Just access the field - ORM handles cache
    self.assertEqual(employee.log_entry_count, 1)
```

### Testing a Recompute Migration (the flush + SQL exception)

The two rules above (no direct `_compute_*` calls, no `invalidate_recordset` / flushes) are for tests of **normal ORM reactivity**. A test that verifies a **recompute migration** (see [migrations.md — Recomputing a Stored Field](migrations.md#recomputing-a-stored-field-after-its-formula-changes)) is a sanctioned exception, because it deliberately reproduces a **stale stored column** — a state normal ORM operations never produce.

**Load the migration** — its folder name has dots, so it is not importable; use `importlib` and call the extracted helper (same pattern as `test_auv_email_wizard.py`, `test_wp_credential_migration.py`):

```python
def _run_migration(self):
    migration_file = (
        Path(__file__).resolve().parent.parent / "migrations" / "19.0.2.151" / "post-migrate.py"
    )
    spec = importlib.util.spec_from_file_location("post_migrate_2_151", migration_file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._recompute_credential_renewal_deadlines(self.env)
```

**Plant the stale value** — the order matters:

```python
self.env.flush_all()          # settle pending recomputes: DB now holds the CORRECT value, nothing is queued
self.env.cr.execute(          # raw SQL bypasses both the compute and the field inverse
    "UPDATE riverflow_service SET project_deadline = %s WHERE id = %s", (stale, service.id))
service.invalidate_recordset(["project_deadline"])   # drop cache so the next read hits the DB
self.assertEqual(service.project_deadline, stale)    # precondition: the stale value is really planted

self._run_migration()

service.invalidate_recordset(["project_deadline"])
self.assertEqual(service.project_deadline, expected) # migration healed it
```

**Why the `flush_all()` first**: without it, creating the record leaves `project_deadline` queued for recompute (or dirty-but-unflushed). The raw `UPDATE` writes the column, but the next read sees the field is still to-compute and **recomputes it, overwriting your planted value** — the precondition assert then fails reading the correct value instead of the stale one. Flushing first clears the queue so the column read is authoritative. Cover both branches of the compute (e.g. permit-backed → renewal point, and permit-less → contract-start fallback).

### Testing a Non-Stored Compute That Reads Other Records

A non-stored compute whose value comes from **other** records, without an
`@api.depends` path to them (a label on a plan row that counts blocked rows of
other subjects), is computed once per transaction and stays in the cache. In a
web request that is right: every request starts with an empty cache. In a test,
a later read in the same test returns the first value, so an assert after a
change fails although the screen would be right. Do not invalidate the cache
(the rule above): assert the **rule** that the compute reads (the helper method)
after the change, and the field's text only in the first state. Radar example:
rivercreds `blocks_label` and `_get_rows_blocked_by` in
`tests/test_credential_dependency.py` (11-Oct-2026).

### Testing a Query Count (the cold-cache exception)

A test that guards against an **N+1 regression** is the second sanctioned exception to the no-invalidate rule. Every RPC starts with an empty ORM cache, so the test must clear the cache to read as cold as a real request does. `self.env.invalidate_all()` also flushes pending writes first, so no flush call is needed.

Compare the query count of one record with that of several records, instead of asserting a fixed number. A fixed number breaks whenever an unrelated module adds a field or a record rule; a flat count only breaks when the code runs queries per record. Give the single record its own prefetch set with `browse(id)` (indexing and slicing do the same in Odoo 19; plain iteration does not, because each record it yields keeps the prefetch set of the whole recordset and would compute all of them).

```python
def count_queries(records):
    # Every RPC starts with an empty cache
    self.env.invalidate_all()
    before = self.env.cr.sql_log_count
    records.mapped("service_infos_json")
    return self.env.cr.sql_log_count - before

one_slot = count_queries(slots.browse(slots[0].id))
four_slots = count_queries(slots)
self.assertEqual(four_slots, one_slot, "service_infos_json must not run queries per slot (N+1)")
```

Prove it red first: run the test on the old code. Workspace example: `rivercreds/tests/test_credential_plan.py::test_badge_strip_query_count_does_not_grow_with_slots` (16 queries for four slots against 7 for one before the fix; equal after it). Make sure every record in the test takes the same code path (here: every slot has one plan item with one service), or the counts differ for reasons other than N+1.

## Common Pitfalls

| Pitfall | Solution |
|---------|----------|
| Wrong test tag format | Use `.method_name` not `Class.method_name` |
| Tests don't terminate | Add `--stop-after-init` flag |
| Missing dependencies | Verify addons paths include all modules |
| `ERROR: out of shared memory` on random workers | The PostgreSQL lock table is full, not the RAM: set `max_locks_per_transaction = 1024`. See [Parallel Test Runner — lock table full](parallel-test-runner.md#error-out-of-shared-memory-on-random-workers-lock-table-full) |
| Odd failures or one parallel worker red | See [Odoo test run issues](testing-guidelines.md#odoo-test-run-issues)—often the test DB was not installed with the full `odoo.installModules` list |
| Tests not found | Check module loading and `@tagged` decorator |
| Schema errors | Add `-u module1,module2` to update |
| Slow tests | Combine related tests, use `setUpClass` instead of `setUp` |
| setUp runs per test | Convert to `setUpClass` -- runs once per class, savepoints handle isolation |
| "External requests verboten" | Test class has `standard` tag — add `-standard` to `@tagged()` for live API tests |
| Odoo.sh build red despite passing tests | WARNING/ERROR in `ir_logging` from fake PDFs, SQL constraint noise, or `_logger.warning()` in fallback code — see [CI-Safe Test Patterns](testing-guidelines.md#ci-safe-test-patterns-odoosh) |
| Flaky CI from third-party API outages | Live integration tests hard-fail on transient errors — use `skipTest()` pattern for graceful degradation |
| A list comparison in a test helper always passes | `[...].sort(...)` sorts in place and returns `None`, so `assertEqual(a.sort(), b.sort())` compares `None` with `None`. Use `sorted(...)`. Found in crewradar's airfare `assertInvoice` (2026-10-06): its quantities had never been compared, and five expectations were wrong. |
| A `fields.Json` value written as `[]` reads back as `False` | Iterate over `record.json_field or []`, never over the field itself |
| `assertEqual(sum(records.mapped("monetary_field")), stored_total)` fails with `9131.779999999999 != 9131.78` | Python float arithmetic accumulates imprecision when summing many values. Wrap the sum in `currency.round(...)` before comparing: `assertEqual(currency.round(sum(records.mapped("amount"))), stored_total)`. The individual values are already correct — only the sum needs rounding. |
| SQL-scaffolded rows lose their computed children mid-test | Rows inserted via raw SQL have NULL stored-compute columns and **no recompute queued**. If a later flush triggers a dependent compute, it reads those NULLs as real values — e.g. a `rivercreds.plan.slot` scaffolded without `requirement_start`/`requirement_end` hits the "no requirement window" branch of `_compute_item_ids`, which **deletes all the slot's items** (scaffolded ones included) and regenerates none. Symptom: a fixture that survives simple tests breaks in tests that run a heavier save (an import, a wizard). Fix: scaffold every stored-compute column a downstream compute reads (the WP slot scaffold in `test_wp_close_with_existing_permit.py` includes the requirement window for this reason). |

## JS Unit Tests (Hoot)

JS unit tests live in `riverflow/static/tests/` (pure timeline maths: window snapping, range state, projection, tracks, row heights, `layout_range`), `rivercreds/static/tests/` (`today_position.test.js`, the today line / pill / edge-note position) and `crewradar/static/tests/` (the first **component** test, `plan_timeline_track.test.js`, mounting the shared `CrewPlanTimelineTrack`). Use them as templates. A new module's suite must also be added to `TestHootSuites.SUITES` in `crewradar/tests/test_hoot.py`, or the command-line runner never loads it.

**Hoot matcher gotchas** (09-Sep-2026): `toHaveProperty` is a **DOM** matcher (it wants a node), not an object matcher — check `obj.edge` with `toBe(undefined)` instead. A computed percentage is a float (`55.000…01`), so `toEqual({ leftPct: 55 })` fails: round it (`Math.round(x * 1000) / 1000`) before `toBe`.

**Framework**: Odoo 19's Hoot (`@odoo/hoot` — `describe` / `test` / `expect`). Pure-function tests that need no DOM declare `describe.current.tags("headless")`:

```js
import { describe, expect, test } from "@odoo/hoot";
import { parseStoredRange } from "@riverflow/components/timeline/range_persistence";

describe.current.tags("headless");

describe("parseStoredRange", () => {
    test("legacy bare-string rangeId still parses", () => {
        expect(parseStoredRange("weekly").rangeId).toBe("weekly");
    });
});
```

**Registration**: add the test glob to the `web.assets_unit_tests` bundle in the module manifest (pattern established in `riverflow/__manifest__.py`):

```python
"assets": {
    "web.assets_backend": [
        "riverflow/static/src/components/**/*",
        # Dark mode files load via web.assets_web_dark only — the components
        # glob above would otherwise pull the .dark.scss into the light bundle
        ("remove", "riverflow/static/src/components/timeline/timeline_scale_selector.dark.scss"),
        ...
    ],
    "web.assets_web_dark": [
        "riverflow/static/src/components/timeline/timeline_scale_selector.dark.scss",
    ],
    "web.assets_unit_tests": [
        "riverflow/static/tests/**/*",
    ],
},
```

(The `("remove", ...)` + re-add is the dark-SCSS variant to use when a `**/*` glob already swept the `.dark.scss` into `web.assets_backend`; with explicit file lists, just listing the file under `web.assets_web_dark` suffices — see [SCSS and Dark Mode](../SKILL.md#scss-and-dark-mode).)

**Odoo.sh rule (agreed 09-Sep-2026)**: Hoot tests must not run on Odoo.sh. They are loaded only by Odoo's own `WebSuite.test_unit_desktop` (module `web`, not in this repository), and any local headless runner test class is tagged `hoot` only — not `standard`, not the module name — so it runs solely with `--test-tags hoot`.

**Running from the command line**: `crewradar/tests/test_hoot.py` (`TestHootSuites`, tagged `hoot` only) opens `/web/tests` in headless Chrome through Odoo's own `browser_js`, filtered to the `@riverflow` and `@crewradar` suites by their hoot id hash (the same hash Odoo's `HOOTCommon` uses), and passes on `[HOOT] Test suite succeeded`:

```zsh
cd <business-repo> && ~/odoo/venv/bin/python3 ~/odoo/odoo19/odoo-bin --stop-after-init -p 8068 --addons-path=~/odoo/odoo19/addons,~/oteny/otenydoo,<business-repo> --without-demo=True --http-interface 127.0.0.1 --test-enable --test-tags=hoot -u crewradar -d cr-test --max-cron-threads 0 --limit-time-real 0 --log-level=test 2>&1 | tee /tmp/hoot.log
```

`-u crewradar` is what makes Odoo run the crewradar test module; the JS bundle is rebuilt from the files on disk at page load, so no further update is needed after a JS edit. Per-test results are in the log as `[HOOT] Test "…" failed:` with the expected/received values. Do not edit JS or Python files while a run is going: the assets are read when the page loads and the Python packages at startup.

**Component test gotchas** (learned 09-Sep-2026): `mountWithCleanup` boots the web **and mail** services (crewradar depends on mail), which read `res.users` and `discuss.channel` — call `defineMailModels()` from `@mail/../tests/mail_test_helpers` at module level, `defineWebModels()` is not enough. Keep luxon `DateTime` instances out of `useState` (use a plain object plus a reactive version counter). The browser stores a style percentage with four decimals, so compare `parseFloat(el.style.left)` rounded, not the raw string. To prove a component test red, swap the fixed file for `git show HEAD:<path>` and rerun, then restore.

**Form and chatter test gotchas** (learned 29-Sep-2026):

- Since `oteny_shortcut` `19.0.1.246`, Form Wide Toggle reads its flag from session info (`session.oteny_form_wide_toggle`), so form HOOT tests no longer need `onRpc("ir.config_parameter", "get_param", ...)` (see [oteny-shortcut](../../oteny-shortcut/SKILL.md)).
- To test the **chatter**, copy the setup of mail's own tests: `startServer()`, `pyEnv["res.fake"].create({})`, `registerArchs({"res.fake,false,form": "<form><sheet/><chatter/></form>"})`, `start()`, `openFormView("res.fake", id)`, then `click("button", { text: "Send message" })` (all from `@mail/../tests/mail_test_helpers`). The mock `res.partner` has no `email_normalized`, so search with a name, not an email.
- `contains(selector, { count: 0 })` passes at once if the dropdown has not rendered yet. First wait for an element from the same render (for example a matching record), then check that the other element is absent.
- One file runs without `-u`: `--test-tags "/web:WebSuite.test_unit_desktop[@crewradar/<file name without .test.js>]"`. Never add `-u <module>` to that command: it limits test collection to that module, and the run ends with `0 tests`.
- To prove a patch test red, remove the patch file from the module's asset list in the manifest, rerun (it must fail), then restore the manifest.

**Layout and phone tests** (learned 24-Oct-2026): a layout test mounts the web client (`mountWebClient()`, then `getService("action").doAction(...)`), because `mountView` puts the form outside `.o_action_manager`, where the action rules do not apply. Fix the screen size with `patchWithCleanup(utils, { getSize: () => SIZES.XL })` from `@web/core/ui/ui_service`, and compare `queryRect` edges. The fixture turns CSS transitions off, so a rect is final at once. A file tagged `mobile` runs only at a phone viewport: one file with `/web:MobileWebSuite.test_unit_mobile[@<module>/<file>]`; radar runs every suite in `TestHootSuitesMobile`. A click on a button focuses it, and the browser scrolls the button into view. A test of a scroll position sets that position after the clicks that come before the step under test, or the test passes without the fix.

**Dates and user settings** (learned 6-Dec-2026, `oteny_home`):

- HOOT's mocked `Date` fills the missing parts of `new Date(y, m, d)` from its
  clock, elapsed milliseconds included. Build calendar dates from all seven parts
  (`new Date(y, m, d, 0, 0, 0, 0)`), in the code under test too: two midnights
  built a moment apart differ by a millisecond, and a `<` between them fails.
- To change a user setting in a HOOT test, patch the `settings` getter of `user`
  (`patchWithCleanup(user, { get settings() { return {...}; } })`). Do not
  rebuild the user from a copy of the session (`_makeUser({ ...session })`):
  the copy loses fields, and the web client stops rendering with an Owl
  lifecycle error and no cause in the log.

**Running in the browser**: open the Hoot runner at `http://localhost:8069/web/tests` (login required). The runner UI lists suites by module/file and supports filtering to a single suite or test; failures report per-assertion diffs in the browser console and page. Test files are only served from the `web.assets_unit_tests` bundle — they are never part of the production asset bundles.

## Browser Testing

### AI Agent Policy

**Browser/UI testing requires explicit user approval** before starting a session. It is slow, can interfere with the user's work, and is only justified for client-side changes (QWeb, JS, SCSS) that cannot be verified any other way.

**Prefer the Odoo shell** for verifying data, business logic, and ORM behavior — it's faster (~1.2s startup), non-intrusive, and read-only queries need no approval. See [Odoo Shell](odoo-shell.md) for usage and AI agent guidelines.

### Overview

AI agents with browser capabilities can test client-side code interactively. This is useful for:

- QWeb template changes
- JavaScript component testing
- SCSS styling verification

### Accessing the Application

Navigate to the application with debug mode:

```
http://localhost:8069/odoo/crew-planning?debug=assets
```

Login credentials: `admin/admin`

### Refreshing Changes

| Change Type | Action |
|-------------|--------|
| QWeb templates | Browser refresh (Cmd+R) |
| JavaScript | Browser refresh (Cmd+R) |
| SCSS | Browser refresh (Cmd+R) |
| Python | Restart Odoo server |

If refresh doesn't pick up changes, use the debug menu's "Regenerate Assets" option (available with `?debug=assets`).

### Stale Assets: Service Worker Beats Cmd+R

When a JS/SCSS change refuses to appear even after a server restart **and** "Regenerate Assets", the culprit is usually **Odoo's PWA service worker** caching the bundle in Cache Storage — it serves the old bundle without revalidating, so a soft **Cmd+R** loses. JS and CSS are **separate bundles** (`web.assets_web.js` vs `web.assets_web.css`) cached independently, so you can end up with fresh JS (e.g. a new class appears on the element) but stale CSS (the rule is missing) — a confusing half-applied state.

Fix order: **Cmd+Shift+R** (hard reload bypasses the SW for sub-resources) → if still stale, DevTools → **Application → Service Workers → Unregister** + **Cache Storage** clear (or **Clear site data**) → DevTools → **Network → Disable cache**, reload.

**Verify what the server actually serves with `curl`** (bypasses the browser entirely; needs the bundle is `no-cache` so the server side is always fresh). Authenticate, then fetch the debug bundles the page links (`/web/assets/debug/web.assets_web.js` and `.css`) and grep for your change:

```bash
curl -s -c /tmp/cj.txt -X POST http://127.0.0.1:8069/web/session/authenticate \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","params":{"db":"<db>","login":"admin","password":"admin"}}' -o /dev/null
curl -s -b /tmp/cj.txt http://127.0.0.1:8069/web/assets/debug/web.assets_web.js | grep -c "myNewClass"
curl -s -b /tmp/cj.txt http://127.0.0.1:8069/web/assets/debug/web.assets_web.css | grep -n "my_new_rule"
```

If the bundle contains your change but the browser doesn't reflect it, the problem is 100% browser-side caching (the SW). The individual static-file route (`/<module>/static/src/.../file.js`) always serves the raw on-disk file, so it confirms the disk is current but **not** what the bundle/browser uses — check the actual bundle.

### Debug Mode Features

With `?debug=assets`:

- Debug menu visible in UI
- Asset regeneration available
- Component inspection tools
- Network request visibility

### Browser Environment

- Browser: Chrome on MacOS
- Refresh shortcut: Cmd+R
- The browser MCP tools can navigate, click, type, and take snapshots

### Testing Workflow

1. Navigate to the page under test
2. Take a snapshot to see page elements
3. Interact with elements (click, type, etc.)
4. Re-snapshot to verify changes
5. Use screenshot tool for visual inspection if needed
6. Repeat for each feature/scenario

### Important Notes

- Don't attempt to start the dev server unless prompted
- Don't guess the port - find it in codebase or ask
- Tests should not run in sandbox (need database access)
