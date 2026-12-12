---
sync_to_knowledge: false
---

# Testing Guidelines

Unit test execution commands, test-run troubleshooting, external HTTP and secret hygiene, Odoo.sh CI-safe test patterns, and validation checklist for Odoo 19 addons.

Part of [Odoo Development](../SKILL.md). For writing Python ORM tests, common pitfalls, Hoot JS unit tests, and browser testing, see [Testing Patterns and Frontend Tests](testing-patterns-and-frontend.md).

## Unit Testing

### Test Command Structure

For crewradar, riverflow, and rivercreds tests:

```zsh
cd <business-repo> && ../../odoo/venv/bin/python3 ../../odoo/odoo19/odoo-bin \
  --stop-after-init \
  -p 8068 \
  --addons-path=../../odoo/odoo19/addons,~/oteny/otenydoo,<business-repo> \
  --without-demo=True \
  --http-interface 127.0.0.1 \
  --test-enable \
  --test-tags=.test_method_name \
  -d cr-test \
  -r ries -w ries \
  --max-cron-threads 0 \
  --limit-time-real 0 \
  --log-level=test
```

### Full radar workspace suite (Cursor `/radar/test`)

The radar workspace defines a command in `.claude/commands/test.md` that instructs running the default **combined** tag set: `/<module>` standard tags for every module in `.vscode/settings.json` → `odoo.installModules`, plus `hoot` (matching the deploy gate so `-standard` opt-in suites stay excluded). VS Code test launch configurations in `.vscode/launch.json` use the same `/<module>` standard tags + `hoot` and set `PGOPTIONS="-c synchronous_commit=off -c work_mem=32MB"` for faster local PostgreSQL writes/sorts. There is no separate `odoo.testTags` since 2026-10-07; `riverdeploy/test_deploy_module_lists.py` verifies `launch.json` and the deploy gate stay in sync with `odoo.installModules`. In the command palette, the slash command may appear with the workspace or folder prefix (e.g. `/radar/test`).

**Tag semantics**: Comma-separated values in `--test-tags` are **OR** in Odoo’s TagsSelector: a test runs if its class matches **any** of the listed tags.

Manual equivalent on database `cr-test` (same addons path and credentials as above; assumes that DB is installed with the full `odoo.installModules` list, not a single-module `-i`):

```zsh
cd <business-repo> && ../../odoo/venv/bin/python3 ../../odoo/odoo19/odoo-bin \
  --stop-after-init \
  -p 8068 \
  --addons-path=../../odoo/odoo19/addons,~/oteny/otenydoo,<business-repo> \
  --without-demo=True \
  --http-interface 127.0.0.1 \
  --test-enable \
  --test-tags=oteny_audit,oteny_shortcut,oteny_bot,oteny_backup_trigger,odoo_parallel_tests,oteny_knowledge_sync,oteny_cloud_filestore,riverflow,rivercreds,crewradar,crewradar_wilma,crewradar_cuneus_sign,crewradar_creds,crewradar_sign,crewradar_marinetraffic \
  -d cr-test \
  -r ries -w ries \
  --max-cron-threads 0 \
  --limit-time-real 0 \
  --log-level=test \
  | tee /tmp/radar_test_full_suite.txt
```

**Suite size**: The `crewradar` tag selects every class that includes it, including derived addons (e.g. `crewradar_wilma`, `crewradar_cuneus_sign`) that tag tests with both their module tag and `crewradar`. Together with the other module tags the run covers 470 classes and 4263 tests, and it finishes in about 85 seconds on 21 parallel workers (2026-08-21). A module that does not carry the `crewradar` tag (`oteny_bot`, `odoo_parallel_tests`, `oteny_knowledge_sync`, `oteny_audit`, `riverflow`) still gates a deploy because the gate runs the tag of every module in `odoo.installModules`.

**`-u` also gates test discovery.** A combined `-u <modules> --test-enable` run loads tests only from the modules named in the `-u` list. So a tag selects nothing when its module is missing from the `-u` list. `odoo_parallel_tests` hit exactly that on 2026-08-21: the tag was set, the module was not in the `-u` list, and `TestCloneReuseKey` dropped 6 tests from the run with no warning. That is why radar now takes the test tags from `odoo.installModules` itself: one list cannot drift. The same happens with method tags: `--test-tags=test_kanban_drop,test_state_record_employee_site -u crewradar` ran only the crewradar class and left out riverflow's `test_kanban_drop` (9-Oct-2026). Check the count in the log line "Parallel test runner: N classes, M tests", or run the tests of a module whose code is already loaded without `-u`.

**Example red test from a full combined-tag run**: `crewradar_cuneus_sign.tests.test_a1_workflow.TestA1SendIssuedA1AutoProgress.test_full_workflow_credentials_linked_to_parent` can fail with an `AssertionError` comparing two `riverflow.state` records (expected vs actual state after Send Issued A1 / parent credential linking). Numeric ids in the message are database-specific. Reproduce in isolation with `--test-tags=.test_full_workflow_credentials_linked_to_parent` on a database installed with the full `odoo.installModules` list.

After changes to Arrange Work Permit or Cuneus DE employee lifecycle code in `crewradar_cuneus_sign`, a focused run with `--test-tags=crewradar_cuneus_sign` (or `.test_auto_complete_state` for a single method) validates faster than only relying on the full combined tag set; the consuming business documents its own command line and common failure interpretation in its own skill bundle.

For oteny_audit tests (not in use / disregard):

```zsh
cd <business-repo> && ../../odoo/venv/bin/python3 ../../odoo/odoo19/odoo-bin \
  --stop-after-init \
  -p 8068 \
  --addons-path=~/odoo/odoo19/addons,~/oteny/otenydoo,<business-repo> \
  --without-demo=True \
  --http-interface 127.0.0.1 \
  -i oteny_audit \
  --test-enable \
  --test-tags=oteny_audit \
  -d oteny-audit-test \
  -r ries -w ries \
  --max-cron-threads 0 \
  --limit-time-real 0 \
  --log-level test
```

### Test Tag Formats

| Scope | Format | Example |
|-------|--------|---------|
| Single method | `.method_name` | `--test-tags=.test_site_id_required_for_actual_work` |
| Functional area | `tag_name` | `--test-tags=test_billing` |
| Standard tests of a module | `/module_name` | `--test-tags=/crewradar` |
| All tests of a module (incl. `-standard`) | `module_name` | `--test-tags=crewradar` |

**Important**: Use `.method_name` format (with dot prefix), NOT `Class.method_name`.

**Gating opt-in suites with `-standard`**: In Odoo 19's `TagsSelector`, every test class automatically carries its own module name as a tag. Passing a bare `--test-tags=<module>` matches `-standard` classes in that module too. Use `--test-tags=/<module>` when you want only standard tests of a module, and do not add bare module names to `@tagged(...)` on `-standard` opt-in classes (use `"post_install", "-at_install", "-standard", "<opt_in_tag>"`).

### Test Class Tags

Add tags to new test classes:

- For base `crewradar` module tests, use `crewradar` as the module tag.
- CrewRadar-derived addons (`crewradar_wilma`, `crewradar_cuneus_sign`, `crewradar_creds`, `crewradar_sign`, `crewradar_marinetraffic`) and `rivercreds`: include `crewradar` in `@tagged(...)` alongside the module-specific tag so `--test-tags=crewradar` still runs that stack as a convenience.
- Generic modules in `otenydoo` (`oteny_shortcut`, `oteny_knowledge_sync`, `riverflow`, `oteny_audit`, …) gate a deploy through their **own** addon tag; the radar gate runs the tag of every module in `odoo.installModules`. Do not add a leftover `crewradar` tag on a generic module — that is how `oteny_shortcut` used to hide from the gate, and how a class tagged only `oteny_knowledge_sync` never ran.

```python
from odoo.tests import tagged

@tagged("crewradar", "post_install", "-at_install", "test_billing")
class TestBilling(TransactionCase):
    """Tests for billing functionality."""
    
    def test_invoice_creation(self):
        # Test implementation
        pass
```

Tags explained:

- `crewradar` - Module identifier
- `post_install` - Run after module installation
- `-at_install` - Don't run during installation
- `test_billing` - Functional area tag for selective running

Derived addon example:

```python
@tagged("crewradar_creds", "crewradar", "post_install", "-at_install", "test_credential_plan")
class TestCrewradarCredentialPlan(TransactionCase):
    pass
```

### Database Management

| Scenario | Action |
|----------|--------|
| Fresh start | `dropdb -f cr-test` then run with `-i` and the full module list from `odoo.installModules` in `.vscode/settings.json` (the consuming business documents its own full-install recipe) — **do not** use `-i crewradar` alone; `crewradar_creds`, `crewradar_sign`, and others must be installed explicitly. |
| Schema changes | Add `-u riverflow,crewradar,crewradar_creds` etc. to update modules |
| Subsequent runs | No `-i` or `-u` needed if schema unchanged |

### Output Handling

Always redirect test output for analysis:

```zsh
cd <business-repo> && ../../odoo/venv/bin/python3 ../../odoo/odoo19/odoo-bin \
  --stop-after-init \
  --test-enable \
  --test-tags=.test_method_name \
  ... other flags ... \
  | tee /tmp/test_output.txt
```

Then analyze:

```zsh
# Check for failures
grep -E "(failed|error\(s\))" /tmp/test_output.txt

# View full output
tail -100 /tmp/test_output.txt
```

### Test Result Keywords

The Odoo test runner reports results as:

```
X failed, Y error(s) of Z tests
```

Check for **both** `failed` and `error(s)` when verifying test results.

## Odoo test run issues

### Culprit: not all intended modules installed on the test database

Post-install tests in this workspace are written for a database that matches **local/CI practice**: install the full comma-separated module list from `.vscode/settings.json` → `odoo.installModules`. That list includes `crewradar`, `crewradar_creds`, `crewradar_sign`, `crewradar_wilma`, `crewradar_cuneus_sign`, and other addons the suite depends on—not a single module such as `-i rivercreds` or `-i crewradar` in isolation.

**Why failures happen**: Odoo only loads Python and XML for modules in `installed` / `to upgrade` state on that database. Skipping modules from the intended set drops their models, records, and workflow data. The workspace post_install tests assume the same installed module graph as a full `-i` using `odoo.installModules`, not a hand-picked subset.

**Symptoms**:

- `env.ref(...)` or searches for standard records return nothing.
- Computes or plan logic return empty recordsets where the full install has rows.

**What not to do**: Do not change tests to “support” partial module installs (e.g. branching setUp on whether another addon is installed). Fix the database: `dropdb`, then `-i` with the full `odoo.installModules` list.

**Quick check**: Compare `SELECT name, state FROM ir_module_module WHERE name LIKE 'crewradar%' ORDER BY name;` against the modules you expect from `odoo.installModules`.

### Culprit: Homebrew took the `vector` extension away from PostgreSQL 16

**Symptom**: the run ends before a single test executes, with
`0 failed, 0 error(s) of 0 tests`, and above it:

```
psycopg2.errors.UndefinedFile: could not access file "$libdir/vector": No such file or directory
CONTEXT:  SQL statement "DELETE FROM ONLY "public"."ai_embedding" WHERE $1 OPERATOR(pg_catalog.=) "attachment_id""
CRITICAL cr-test odoo.service.server: Failed to initialize database `cr-test`.
```

**Cause**: Odoo pregenerates asset bundles at start-up and deletes the
attachment each rebuilt bundle replaces. `ai_embedding.attachment_id` cascades
from `ir_attachment`, and Postgres must load the `vector` extension library to
process that cascade. The library goes missing whenever Homebrew's `pgvector`
formula is (re)installed, because its bottle is built against the *current*
PostgreSQL major versions only — `postgresql@17` / `postgresql@18` — while this
workspace runs `postgresql@16`. Nothing warns you: `pg_extension` still lists
`vector`, the database still opens, and the failure appears only when a
statement touches the type. Any `brew upgrade` can trigger it.

**Cure**: rebuild pgvector for PostgreSQL 16 with the repo's own script, then
stop Homebrew from replacing it again:

```zsh
cd <business-repo>/crewradar && ./install_pgvector.sh
brew pin pgvector
```

The script clones pgvector v0.8.1, compiles it with `postgresql@16`'s
`pg_config` (overriding `PG_SYSROOT` for the installed macOS SDK), and copies
`vector.dylib` plus the SQL into the pg16 tree. Full notes travel with the
script, in the consuming business's own module.

**Diagnosis in one command** — the build targets are visible in the Cellar, so
this shows at a glance whether a pg16 library exists at all:

```zsh
ls /opt/homebrew/Cellar/pgvector/*/lib/
```

### Culprit: the test database runs older module code than the working tree

**Symptom**: a test that reads data Odoo loads from XML fails, while the file on
disk plainly contains what the test expects. The clearest case asserts on a
view: `TestOtenyBot.test_session_form_has_summary_and_technical_pages` reads
`ir.ui.view.arch_db` and looks for `name="action_open_origin"`. The button sits
in `oteny_bot/views/oteny_bot_views.xml`, but `cr-test` carried module version
`19.0.1.61` and the button shipped in `19.0.1.62`.

**Cause**: Odoo re-reads a module's XML only on `-i` or `-u`, or when the
manifest version rises during a load. A test database left alone drifts behind
the working tree, one merge at a time. The drift is invisible: nothing in the
log says a view is stale.

**Quick check** — compare disk against database for every installed module:

```zsh
for m in $(python3 -c "import json,pathlib;print(json.loads(pathlib.Path('.vscode/settings.json').read_text())['odoo']['installModules'].replace(',',' '))"); do
  disk=$(grep -m1 '"version"' $m/__manifest__.py | sed -E 's/.*"version": *"([^"]+)".*/\1/')
  db=$(psql -d cr-test -tAc "SELECT latest_version FROM ir_module_module WHERE name='$m';")
  [ "$disk" != "$db" ] && echo "STALE $m: disk=$disk db=$db"
done
```

**Cure**: re-run with `-u`. Pass the **full** install list, not only the stale
modules — `-u` also gates test discovery, so a short list silently shrinks the
suite (see the note under [Full radar workspace suite](#full-radar-workspace-suite-cursor-radartest)).

### Culprit: a smoke-check seed left in the test database

A manual smoke check seeds records into `cr-test` with `odoo-bin shell` and
`env.cr.commit()`. A seed that stays there is seen by every later test run,
because the tests run on top of the committed data. On 3-Oct-2026 a seed
from an A1 smoke check (an employee and a credential whose file was
`base/tests/minimal.pdf`) made the duplicate-file check fire in 26 tests
of rivercreds, crewradar_wilma and crewradar_cuneus_sign: `'error' !=
'ok'`, "This file is already filed as ...". The failures looked like a
regression of the change under test.

- **Delete the seed after the smoke check**, with a second shell script
  that removes exactly what the seed made, and commit.
- **When a run fails in tests that the change does not touch**, look for
  records in the test database that no test made: `create_date` before
  the run, names like "Smoke" or "Verify". Then drop and reinstall the
  test database with the full module list.

### Culprit: a missing binary or package makes the test a no-op

Odoo skips a test whose prerequisite is absent and still reports the run green, so a feature that never ran looks healthy. Two known cases in this workspace:

- **`websocket-client` / Chrome** — without either, Odoo skips every `start_tour` and `browser_js` test. `rivercreds/tests/test_browser_prerequisites.py` fails loudly instead, and names the remedy. `websocket-client` is declared in `requirements.txt`; when the guard fires, the venv has drifted from it. Fix the venv with `~/odoo/venv/bin/pip install -r requirements.txt`, never the test.
- **`wkhtmltopdf`** — without it, `crewradar_sign`'s QWeb overlay is dropped and the document still renders as a valid PDF. There is no Homebrew formula (upstream archived the project in 2023; the one macOS build is Intel-only, from 2020), so most laptops run without it. Odoo.sh ships it.

**Write the test so the gap is visible.** Ask for the prerequisite, then `skipTest` with a reason you can read in the log:

```python
state = self.env["ir.actions.report"].get_wkhtmltopdf_state()
if state in ("install", "broken"):
    self.skipTest("wkhtmltopdf is %s, so the overlay never reaches the page" % state)
```

The states `ok`, `upgrade` and `workers` all still render, because `sign_document._html_to_pdf()` calls `_run_wkhtmltopdf` directly and never consults the state. Only `install` (no binary) and `broken` (no version answer) mean no output.

**Assert the thing, not a proxy.** `TestQwebSignItem.test_render_document_with_qweb_items` used to assert that a document with a QWeb overlay was *larger in bytes* than a text-only one. With the binary absent neither document had an overlay, so the two sizes differed only by incidental PDF structure, and the assertion became a coin flip. It failed on 2026-09-06 at `1084 not greater than 1085`. It now extracts the page text with `pypdf` and asserts the QWeb cells are on the page.

**Choose assertion values that only the feature can produce.** The first rewrite asserted on the cells `Test` and `42`, but the sign template's text item renders `Test Value` onto the same page through Odoo's base renderer, with no overlay involved — so two of the assertions could pass while the overlay was missing. The row data is now `Rivermate` / `4032`, which nothing else on the page produces.

## External HTTP Requests in Tests

### Odoo's HTTP Request Blocker

Odoo's `BaseCase.setUpClass` monkey-patches `requests.Session.send` to block all outbound HTTP requests when the test class has the `standard` tag. Since `standard` is in the default tag set (`{'standard', 'at_install'}`), all regular tests get this blocker. Blocked requests raise `BlockedRequest` with the message "External requests verboten". Only requests to `localhost` and `file://` URLs are allowed through.

The relevant code is in `odoo/tests/common.py`:

```python
# BaseCase._request_handler — allows localhost, blocks everything else
if url.hostname in (HOST, 'localhost'):
    return _super_send(s, r, **kw)
raise BlockedRequest(f"External requests verboten (was {r.method} {r.url})")

# Installed only when 'standard' is in the class tags:
if 'standard' in cls.test_tags or 'click_all' in cls.test_tags:
    patcher = patch.object(requests.sessions.Session, 'send', ...)
```

### Writing Live Integration Tests

Tests that need real external API access (e.g., Google APIs, Gemini) must opt out of the HTTP blocker by removing the `standard` tag with `-standard`. This has two effects:

1. The HTTP request blocker is not installed for the class
2. The tests are excluded from regular suite runs (e.g., `--test-tags=crewradar` selects `standard` tests)

**Pattern**: Use a dedicated functional tag (e.g., `test_wilma_live`) so tests can be targeted explicitly:

```python
@tagged("crewradar_wilma", "crewradar", "post_install", "-at_install", "-standard", "test_wilma_live")
class TestWilmaLiveIntegration(TransactionCase):
    """Live tests hitting real APIs — run with --test-tags=test_wilma_live"""
```

Run explicitly:

```zsh
--test-tags=test_wilma_live
```

**Note**: `-standard` in `--test-tags` acts as a filter that *excludes* tests with `standard`. It does **not** remove the `standard` tag from a class at runtime. The `-standard` must be in the `@tagged()` decorator on the class itself to prevent the HTTP blocker from being installed.

**Selecting a `-standard` class needs its tag in the selector.** In Odoo 19 a
selector without a tag part (`/module:Class`) means "standard tests of that
class" (`odoo/tests/tag_selector.py`: an include without a tag gets
`tag = 'standard'`), so it runs nothing for a class tagged `-standard`. Name
one of the class's own tags: `--test-tags=click_all/web:TestMenusAdmin`, not
`--test-tags=/web:TestMenusAdmin`. That class is Odoo's headless
click-everywhere test (`web/tests/test_click_everywhere.py`): it opens every
menu, action and view type as admin in headless Chrome and fails on a
JavaScript error or a view that does not load. On the full radar module list
it ran in 179 s to 244 s (17-Oct-2026). Menus whose server action runs longer
than its 30 s click limit (the Refresh and Recompute menus) are red there as a
matter of course.

### API Key Gating and Secret Hygiene

Live / e2e tests — and the CLIs that exercise the same code paths — **must not disclose API keys or client secrets** anywhere they could be observed, retained, or replayed. Treat any leak as a key-rotation event.

**Never:**

- Commit keys to the repo. They live only in `.vscode/secrets.json` (gitignored, and denied to AI sessions via `.claude/settings.json`; see `.vscode/secrets.example.json` for the expected shape) or a gitignored file under `$HOME/.config/`. No Python constants, no XML data, no test fixtures, no `secrets.example.json` with a real value.
- Pass keys on the CLI (`--api-key <KEY>`, `psql ... -w PASSWORD`, `curl -H "Authorization: Bearer $KEY"`). argv leaks to `ps aux`, shell history, tmux scrollback, and `$HISTFILE`. Use a `--api-key-file PATH` flag (the tool reads + strips in-process) or pipe the key into the child's stdin.
- Echo a key. No `print(key)`, no `_logger.info("Using key %s", key)`, not even `key[:8] + "…"`. Avoid `exc_info=True` on paths that hold the key in a local; pre-redact HTTP request reprs before any WARNING/ERROR log.
- Disclose a key to an AI-agent prompt or transcript. When debugging, paste the config key name (`ai.google_key`) — never the secret value.
- Persist a key in `ir_config_parameter` without cleanup. `TransactionCase` rolls back the main cursor, but a commit inside the code under test — or a second cursor — can leave the row behind. Always pair `set_param(...)` with an `addCleanup` that unlinks the row.

**Do:**

- Load from a gitignored file once at module import (see the `_load_vscode_settings()` pattern below).
- Call `self.skipTest(...)` — with a reason that names the missing config *key*, not the value — when the key is absent (CI, pristine dev box).
- Wrap the test-only ICP write with `addCleanup` so the row is unlinked at teardown under all exit paths:

```python
def _require_api_key(test):
    if not API_KEY:
        test.skipTest("API_KEY not set in .vscode/secrets.json — skipping live test")
    ICP = test.env["ir.config_parameter"].sudo()
    ICP.set_param("api.key_param", API_KEY)
    # Belt-and-suspenders: drop the row at teardown even if the code under
    # test commits or uses a nested cursor that escapes the savepoint.
    test.addCleanup(lambda: ICP.search([("key", "=", "api.key_param")]).unlink())
```

#### Canonical loader: merge `secrets.json` over `settings.json`

API keys live in `.vscode/secrets.json` under the `odoo.*` key — split out of `.vscode/settings.json` so AI coding sessions cannot read them. The canonical loader reads both files and overlays secrets on top of settings, so existing call sites like `settings.get("geminiApiKey")` keep working unchanged and older developer setups (keys still in `settings.json`) continue to work as a fallback:

```python
def _load_vscode_settings():
    """Load .vscode/settings.json + secrets.json under the "odoo" key."""
    vscode_dir = Path(__file__).resolve().parents[N] / ".vscode"
    merged = {}
    for name in ("settings.json", "secrets.json"):
        path = vscode_dir / name
        if path.exists():
            with open(path) as f:
                merged.update(json.load(f).get("odoo", {}))
    return merged
```

Reference implementations of this pattern exist as an Odoo test, a deployment-CLI settings loader, and a standalone tool, each in a consuming business's own codebase. Non-secret settings (database names, addons paths, `installModules`) stay in `settings.json`.

#### Defense-in-depth: Claude Code permission rules

`.claude/settings.json` blocks two exfiltration paths:

```json
"deny": [
  "Read(/.vscode/secrets.json)",    // blocks the Read tool
  "Bash(*secrets.json*)"            // blocks cat/jq/grep/python -c/etc.
]
```

The `Bash(*secrets.json*)` glob is a substring match on the full command, so it also blocks legitimate searches like `grep -rn secrets.json .` — use Grep/Read tools in AI sessions instead. The Read deny blocks the file and (as observed) anything in a denied-directory pattern; together they make API keys unavailable to AI sessions even if the bot tries every known read path.

For CLI tools (e.g. the NAS importer `wp_analyzer.py`) the equivalent pattern is `--api-key-file PATH`: a mode-`600` file under `~/.config/<tool>/` that the tool reads, strips, and keeps in process memory only. A consuming business documents its own end-to-end minting-to-file flow in its own skill bundle.

## CI-Safe Test Patterns (Odoo.sh)

Odoo.sh dev builds fail not only on test assertion errors but also on WARNING/ERROR entries in the `ir_logging` table (written via `--log-db`). The patterns below prevent test code from generating noise that turns builds red even when all tests pass. A consuming business documents its own full failure-detection mechanism in its own skill bundle.

### Valid PDF Data in Tests

Odoo PDF parsers and attachment handlers inspect PDF headers on PDF attachments. Fake PDF bytes (e.g., `b"dGVzdA=="`, `b"%PDF-1.4 test content"`, or base64 of just `"%PDF-1.4\n"`) fail PyPDF2 parsing, producing WARNING entries in `ir_logging`.

**Always use valid PDF data**. Odoo provides `base/tests/minimal.pdf`:

```python
import base64
from odoo.tools.misc import file_open

# In setUpClass:
cls.valid_pdf_data = base64.b64encode(
    file_open("base/tests/minimal.pdf", "rb").read()
)

# Or as module-level constant:
_VALID_PDF_B64 = base64.b64encode(file_open("base/tests/minimal.pdf", "rb").read())
```

### Valid VAT Numbers in Tests

`base_vat` is a declared dependency of `crewradar`, so `res.partner.check_vat`
runs on every partner and company write. An invented number fails its country
checksum and raises `ValidationError` — often inside `setUpClass`, which reports
as an **error**, not a failure, and takes the whole class down.

Use a checksum-valid number per country. The map in
`crewradar_cuneus_sign/tests/test_mfnl_all_ships.py` is the reference:

```python
_VALID_VAT = {"NL": "NL864162236B01", "DE": "DE999999903", "LU": "LU99999984",
              "CH": "CHE-100.000.006 MWST"}
```

Verify a candidate before using it:

```bash
python3 -c "import stdnum.de.vat as v; print(v.validate('999999903'))"
```

### Stubbing the VIES Lookup

`vies_valid` is computed by calling a paid IAP service. Never let a test reach
it. Patch the method, following `addons/base_vat/tests/test_vat_numbers.py`:

```python
_VIES_IAP = "odoo.addons.base_vat.models.res_partner.ResPartner._check_vies_iap"

# Give an answer: a plain function binds as a method, so it receives the record.
with patch(_VIES_IAP, lambda record: "valid"):
    ...

# Or assert no lookup happens at all: a MagicMock does not bind, so it is
# called with no arguments and raises.
with patch(_VIES_IAP, side_effect=AssertionError("VIES/IAP must not be called")):
    ...
```

The second form is the stronger assertion. It turns "the value is correct" into
"the value is correct *and* was obtained without paying for it", which is the
whole point of inheriting a VIES status from the commercial entity.

`_compute_vies_valid` also short-circuits to `False` unless some company has
`vat_check_vies = True`, and `perform_vies_validation` requires the partner's VAT
prefix to differ from the company's `account_fiscal_country_id`. A test that
needs the flag to matter must set both.

### Muting Expected Log Noise

Tests that deliberately trigger SQL constraint violations (e.g., UNIQUE) cause `odoo.sql_db` to log an ERROR before the exception propagates to `assertRaises`. This ERROR ends up in `ir_logging` on Odoo.sh.

Decorate the test method with `@mute_logger`:

```python
from odoo.tests.common import mute_logger

@mute_logger("odoo.sql_db")
def test_unique_constraint(self):
    with self.assertRaises(IntegrityError):
        ...
```

This is standard Odoo practice — many tests in the Odoo source tree use the same pattern.

**The same rule covers every deliberate fault, not only SQL.** Any test that
proves a graceful path — a refused claim, an unresolvable BSN, a missing image,
a mocked LLM timeout, a search backend that is rate limited, a migration branch
that declines to delete — makes the code narrate it at WARNING, which is right
for a real operator and fatal on Odoo.sh. Mute the logger the *code* uses, not
the test's own. A test that loads a migration through
`importlib.util.spec_from_file_location("wp_post_migrate_5_1", path)` gives that
migration `wp_post_migrate_5_1` as its logger name, so that bare name is what
you mute.

**Finding them all.** A pasted build log is usually partial, so do not work from
it. Run the suite locally and attribute every WARNING to the test that caused it
by tracking each worker's most recent `Starting <test> ...` line — the parallel
runner interleaves output, so a plain `grep -B` reads the wrong test. Then judge
each one: deliberate fault, mute it; graceful fallback the run survives, lower it
to INFO. A sweep on 2026-09-09 cleared 11 reported rows and 24 more that the
paste never showed.

### Log Level Discipline for Graceful Fallbacks

Code that gracefully handles failures (external API timeouts, missing configurations) should use `_logger.info()` not `_logger.warning()` when:

- The operation continues successfully without the failed component
- The failure is expected in certain environments (e.g., no API keys in CI)
- The caller handles the return value appropriately

Reserve `_logger.warning()` for conditions that actually require operator attention. Also avoid `exc_info=True` on INFO/WARNING calls in module install paths — the traceback in console output can independently trigger Odoo.sh failure detection.

### Do Not Launch a Browser Yourself — Use `browser_js`

`HttpCase.browser_js(url_path, code)` loads a URL in headless Chrome and runs
your snippet. `console.log("test successful")` passes; any `console.error`
fails the test with that message. `ChromeBrowser` is the **only** Chrome
launcher in Odoo — 250 test files drive a browser and every one goes through
it — so a hand-rolled subprocess is on its own for everything the framework
already solved:

- the container flags (`--no-sandbox`, `--disable-namespace-sandbox`,
  `--disable-dev-shm-usage`) without which Chrome dies on Odoo.sh;
- the viewport, which `browser_js` names through the `browser_size` class
  attribute (default `'1366x768'`, applied with
  `Emulation.setDeviceMetricsOverride`) — geometry assertions are meaningless
  against an unnamed default, which differs between macOS and Linux;
- `unittest.SkipTest` on every startup and connection fault.

`TestMfnlStub` learned this the long way. It drove its own Chrome over the
DevTools protocol against `file://` pages, and each of those three was
rediscovered as a red build. It was written before this repo could run a
browser test at all (`websocket-client` and the parallel runner's worker
filestore both landed 2026-09-04), which was a good reason then and not one
afterwards.

The one thing `browser_js` needs is a **URL**, so a test that measures markup
has to serve it. Point the test at the route that already renders that markup —
which is better anyway, because it measures what a browser really receives.

One WARNING still needs handling: a Chrome that cannot start logs
`Chrome headless failed to start` before it skips, and that row reddens an
Odoo.sh build. Wrap the call in `lower_logging(logging.INFO, logging.INFO)`,
which relabels it `_WARNING` at INFO instead of hiding it. Do **not** reach for
`mute_logger` here: it swallows the whole logger, including the `Chrome pid:`
line you are told to look for before trusting a green summary.

### A Local Tool That Cannot Start Is a Skip, Not a Failure

The rule above covers a remote service. The same reasoning covers a **local**
tool a test drives — a headless browser, a converter, a CLI. When the tool
cannot be **started**, the test learns nothing about the code under test, so it
must skip. Odoo does exactly this: `ChromeBrowser` in `odoo/tests/common.py`
raises `unittest.SkipTest` for a missing executable, an `OSError` on spawn, a
DevTools port that never appears, a connection it cannot make, and a page
target it never finds.

Guard on **"can it start"**, not on **"is it installed"**. `TestMfnlStub`
checked only that the Chrome binary existed, and on Odoo.sh the binary IS
found — it starts and then dies, because the container has no user namespaces
(`chrome exited with -5 before it published a DevTools port`). The narrow guard
never fired and the class errored a build that could never have run it.

Two details that matter:

- **Remember the failure on the class.** Otherwise every test pays the start
  cost again, and a tool that hangs rather than exits pays the full start
  timeout each time.
- **Log at `_logger.info()`.** `--log-db` copies WARNING and ERROR into
  `ir_logging` and any row turns the build red, so Odoo's own WARNING for this
  case is not available to us.

Say in the test file which assertions do not run on Odoo.sh. A skip is honest
only while somebody knows the cover is missing there.

### Resilient Live Integration Tests

Tests calling external APIs (Gemini, Google Maps, etc.) should use `skipTest()` for transient third-party errors instead of hard assertion failures. This prevents flaky CI from third-party outages:

```python
def _skip_on_third_party_error(test, result):
    """Skip test instead of failing when third-party API returns a transient error."""
    if '"error"' in result:
        _logger.info(
            "Third-party API error in %s — skipping: %s",
            test._testMethodName, result[:300],
        )
        test.skipTest(f"Third-party API error: {result[:200]}")
```

**INFO, not WARNING** — the helper exists so a third-party outage cannot redden
CI, and on Odoo.sh a WARNING does exactly that by itself. This example said
`_logger.warning` until 2026-09-09, when the live Google tests were found
reddening builds through the very helper meant to protect them.

**Call this helper on every live-API result before parsing or asserting.** The check is `'"error"' in result`, which catches more than network failures — it also catches business-level "no results" responses our wrappers return as `{"error": "...", ...}` (e.g. Google reverse-geocode returning empty `results[]` for valid-looking coordinates). Skipping this call in even one test method means a transient or no-data condition turns the whole suite red. Pattern:

```python
result = Service._ai_resolve_location_and_route(route_action="resolve_url", query=...)
_skip_on_third_party_error(self, result)
parsed = json.loads(result)
self.assertIn("place_id", parsed, ...)
```

### noupdate="1" XML Data and Fresh Installs

When removing features, migration scripts only run on existing databases. XML data with `noupdate="1"` is still applied on fresh installs (like Odoo.sh dev builds). If a cron or server action references a removed Python method:

- Set `active=False` in the XML record
- Provide a no-op code body (e.g., empty `code` field for server actions)
- Remove any `binding_model_id` from server actions

This prevents `ValueError` or `AttributeError` during fresh module install on Odoo.sh.

## Test Validation Checklist

- [ ] Test runs without errors
- [ ] Both positive and negative scenarios covered
- [ ] Edge cases and boundaries tested
- [ ] Execution time reasonable (< 1 second for simple tests)
- [ ] No side effects on other tests
- [ ] Clear error messages on failure
- [ ] Follows existing patterns in codebase
