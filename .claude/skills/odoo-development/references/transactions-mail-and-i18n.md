---
name: odoo-transactions-mail-and-i18n
description: Odoo 19 date/time, float and invoice rounding, inline_template mail rendering, cron transaction management (_commit_progress, savepoints, bus), message_post, translations, and PDF indexing.
---

# Transactions, Mail, Rounding, and i18n Patterns

Part of [Odoo Development](../SKILL.md). Covers date/time helpers, float and invoice rounding, `inline_template` rendering, cron cursor isolation and `_commit_progress`, `message_post`, translations, and PDF `index_content`.

## Date and Time

### Current Date/Time

```python
from odoo import fields

# Current date (date object)
today = fields.Date.today()

# Current datetime (datetime object)
now = fields.Datetime.now()

# Convert string to date
date = fields.Date.from_string('2024-01-15')

# Convert date to string
date_str = fields.Date.to_string(date)
```

### Date Arithmetic

```python
from datetime import timedelta
from dateutil.relativedelta import relativedelta

# Add days
next_week = fields.Date.today() + timedelta(days=7)

# Add months (use relativedelta for month arithmetic)
next_month = fields.Date.today() + relativedelta(months=1)

# First/last day of month
first_of_month = date.replace(day=1)
last_of_month = (date.replace(day=1) + relativedelta(months=1)) - timedelta(days=1)
```

## Float Comparison

Python `float` values computed as `a + b - c` in binary arithmetic rarely land on exactly zero. Never use `==` or `!=` against `0` for floats derived from arithmetic on money, hours, or quantities — use Odoo's helpers from `odoo.tools`:

```python
from odoo.tools import float_is_zero, float_compare

if not float_is_zero(balance, precision_digits=2):
    ...

if float_compare(amount, threshold, precision_digits=2) > 0:
    ...
```

**Precision guidance**:

- Match the precision at which the value is **displayed** to the user. A value that displays as `0.0 hours` (via `.1f`) must not fire a "non-zero" check at a stricter precision — it produces user-visible inconsistency.
- For currency, prefer the currency's `decimal_places` (`precision_rounding=currency.rounding`) rather than a hardcoded `precision_digits`.

**Crewradar example**: The `vacation_balance_at_contract_end` check on `hr.employee` originally used `vacation_balance != 0` and fired on residue like `1.4e-14` hours while displaying "0.0 hours" to the user. The fix uses `float_is_zero(vacation_balance, precision_digits=2)` — balances under 0.01 h (≈36 s) count as zero. Full case documented in the consuming business's own skill bundle.

## Invoice Line Rounding (price_subtotal vs amount_currency)

When summarizing or exporting `account.move.line` data (e.g., DATEV exports, custom reporting wizards), prefer **`-amount_currency`** over `price_subtotal` as the per-line base. They can disagree by 0.01 cent on the same line.

### Why they disagree

The disagreement is the standard **per-item-vs-sum rounding** problem: `round(a) + round(b) + round(c) ≠ round(a + b + c)` whenever the per-item raw values land on sub-cent fractions. In Crewradar this happens routinely because the half-day boundary convention bills with quantities like `9.5` or `22.5` (half-days), and an exact 2-decimal rate multiplied by `0.5` lands on a half-cent (e.g. `9.5 × 12.61 EUR/day = 119.795`).

Odoo handles it like this:

1. `_compute_totals` runs **per line in isolation**: it stores `price_subtotal = round(quantity × price_unit)` (`total_excluded_currency`).
2. During posting, `_round_tax_details_base_lines` (always called, even for 0% tax) compares `round(sum of raw line amounts)` (the document-level truth, which becomes `invoice.amount_total`) against `sum of per-line rounded subtotals`. Any gap is **distributed onto the largest-by-raw-amount line** as `delta_total_excluded_currency`.
3. `line.amount_currency` reflects the post-distribution value (`total_excluded_currency + delta_total_excluded_currency`); `line.price_subtotal` does **not** — the field stores only the pre-distribution per-line round.

Result: `sum(line.price_subtotal) ≠ invoice.amount_untaxed` and `sum(line.price_total) ≠ invoice.amount_total` on ~12% of Crewradar invoices in production. Recomputing tax-inclusive amounts as `price_subtotal × (1 + tax_rate / 100)` per line drifts from the customer's invoice total by 0.01-0.03 EUR.

This applies under both `round_globally` (the default `res.company.tax_calculation_rounding_method`) and `round_per_line`, but the redistribution amount changes; `amount_currency` is the right field in either case because it always reflects what Odoo will actually book.

### Sign convention

For product lines, `amount_currency` is **negative** for `out_invoice` (a credit on revenue) and **positive** for `out_refund`. Using `-amount_currency` yields the correct customer-facing sign for both directions, so no separate `if move_type == "out_refund"` flip is needed.

### Residual cent reconciliation (tax-bearing invoices)

For tax-bearing invoices the same per-item-vs-sum drift can re-emerge after multiplying each rounded base by `(1 + tax_rate)`. A per-invoice reconciliation pass that compares `sum(computed DATEV amounts)` against `invoice.amount_total` and pushes any residual cent onto the largest-absolute-amount line guarantees an exact match, in line with the standard "smallest relative impact" rule for distributing rounding cents.

```python
amount_total = currency.round(
    -line.amount_currency * (1 + line.tax_ids.amount / 100)
)
```

### Empirical example (INV/2026/00445)

```
L10420 Airfare:  qty=9.5  × pu=12.61 = 119.795          → price_subtotal=119.80
L10424 Airfare:  qty=22.5 × pu=12.61 = 283.725          → price_subtotal=283.73
(four other lines have clean 2-decimal raw products)

Document raw total:    9131.78 = invoice.amount_total
Sum(price_subtotal):   9131.79  ← drifts by +0.01

Odoo absorbs delta=-0.01 into the largest line:
  L10423: price_subtotal=6037.20, amount_currency=-6037.19
```

**Crewradar example**: The DATEV export wizard (`crewradar/wizards/crewradar_datev_export_wizard.py`) was previously using `price_subtotal` and recalculating per line; switched to `-amount_currency` plus a per-invoice reconciliation pass. Full case documented in the consuming business's own skill bundle.

### This is Odoo's own pattern

The fix is not Crewradar-specific; it is what Odoo itself does in every journal-side export it ships:

- **SAF-T** (EU government bookkeeping export, `account_saft/models/account_general_ledger.py`): reads `account_move_line.amount_currency`, `debit`, `credit`, `balance` directly from journal entries; uses `_get_query_tax_details` for tax breakdowns.
- **General Ledger Report** (`account_reports/models/account_general_ledger.py`): same — reads `amount_currency`, `debit`, `credit`, `balance` from journal entries.

`price_subtotal` does **not** appear anywhere in Odoo's production code for `account_reports`, `account_saft`, `l10n_de_reports`, or `l10n_de_intrastat` — only in test fixtures. Odoo treats `price_subtotal` as a customer-facing invoice display field; journal-side exports always read the journal.

**When to use which field**:

| Audience | Field to read |
|---|---|
| Customer-facing invoice display (PDF, portal, line subtotals) | `price_subtotal` / `price_total` |
| Bookkeeping export, accounting report, tax filing, anything that must reconcile to `invoice.amount_total` | `amount_currency` / `debit` / `credit` / `balance` |

**Before writing a new accounting export**: read this section, then mirror SAF-T's pattern in `account_saft/models/account_general_ledger.py`.

## Mail template rendering (inline_template)

When `mail.render.mixin._render_template()` (or equivalent) runs with **`engine='inline_template'`**, the template is **not** full Jinja2. **Block/control tags are not supported** — `{% if %}`, `{% endif %}`, `{% for %}`, and similar appear as **literal text** in the output.

**Rule**: Use only **`{{ }}`** expression interpolation. For conditional fragments, use a Python-style ternary inside an expression, including conditional HTML:

```text
{{ '<p>Extra paragraph</p>' if condition else '' }}
```

**Preview vs send dates**: Templates that reference `object.sent_date` (or similar) may show an **empty date** in wizard previews if that field is only set when the user clicks Generate. Prefer a value available in the rendering context at preview time (e.g. `datetime.date.today().strftime('%d.%m.%Y')` when the context exposes `datetime`), or another field that is always set before render.

**Crewradar example**: A1 cover letter `mail.template` bodies in `crewradar_cuneus_sign/data/a1_cover_letter_template.xml` must follow these rules; full case documented in the consuming business's own skill bundle.

**Calling a model method from a template**: a QWeb body (or an inline field such as `partner_to`) may call a **public** method on the record — `object.site_partner_ids_for('crew_hiring')`, `object.employee_id.next_placement_start_date()` — but the template safe-eval blocks underscore names, so a `_private` helper needs a public twin. Such a method **must accept an empty recordset**: `mail.template` renders the body at save time against a record whose relations are empty ("Error while checking if template can be rendered for field body_html"), and `ensure_one()` on `hr.employee()` raises where a plain field access would just be falsy. Return `False` for an empty `self` before `ensure_one()`. Seen 2026-09-09 on the passport reminder: the failure surfaced inside a `convert_file(mode="init")` migration, before any test ran.

## Transaction Management

**Never commit transactions manually** - the framework handles this:

```python
# NEVER do this (except with explicit cursor you created)
cr.commit()
cr.rollback()
```

The framework commits after successful RPC calls and rolls back on errors.

### Per-Record Cursor Isolation (Cron Workers)

For long-running cron jobs that process many records, open a fresh cursor per record to isolate failures and release DB connections between items. This mirrors Odoo's own `ir.cron` `job_cr` pattern:

```python
def _process_batch(self):
    record_ids = self.search([("state", "=", "pending")]).ids
    for record_id in record_ids:
        with self.pool.cursor() as cr:
            env = api.Environment(cr, self.env.uid, self.env.context)
            Model = env[self._name]
            # Atomic claim: only one worker succeeds per record
            cr.execute(
                "UPDATE my_table SET state = 'running' "
                "WHERE id = %s AND state = 'pending' RETURNING id",
                [record_id],
            )
            if not cr.fetchone():
                continue  # already claimed by concurrent worker
            record = Model.browse(record_id)
            record._do_work()
            # cr commits on context manager exit; rolls back on exception
```

Benefits: (a) failed records don't roll back the batch, (b) main cursor is freed between records, (c) concurrent cron invocations safely skip claimed records via the atomic `UPDATE ... WHERE state = 'pending'`. For crash recovery, reset records stuck in `running` beyond a timeout threshold.

**Testing caveat**: `TransactionCase` tests run in a savepoint that is invisible to cursors opened via `self.pool.cursor()`. Test the claiming logic indirectly (e.g., call `_generate_review()` directly) rather than through the per-cursor wrapper.

### A Cron With a Backlog Reports Its Progress (`_commit_progress`)

A cron job that handles a fixed batch per run (`limit=500`) and does not report progress counts as "fully done" after every run. It then waits its whole interval, also when thousands of records are left. The backlog drains at one batch per interval.

Odoo 19 has a progress API for this: `ir.cron._commit_progress(processed=0, *, remaining=None, deactivate=False)`.

- It adds `processed` to `done`. Without `remaining`, it subtracts `processed` from the last `remaining`. With `remaining`, it sets the value.
- It commits.
- It returns the seconds left until `cron_end_time`, or 0. `cron_end_time` is the start of the run plus `MIN_TIME_PER_JOB` (10 s), so after the first call the value is almost always 0. It is not a budget for the run: do not use it to size a call.
- Outside a cron (no `ir_cron_progress_id` in the context), it only commits and returns `float("inf")`.
- The counters live in the model `ir.cron.progress`. `_notify_progress(done=, remaining=)` is the deprecated older form: do not use it.

`ir.cron._run_job` calls the job in a loop: 10 calls (`MIN_RUNS_PER_JOB`), and more only while the run is under 10 s (`MIN_TIME_PER_JOB`). The loop ends earlier when a call sets the status. After each call:

| Result of the call | Status |
|---|---|
| No error, `remaining = 0` (or no report at all) | fully done: the cron waits its normal interval |
| No error, progress, `remaining > 0` | call again |
| No error, 0 done, `remaining > 0`, first call | partially done, with the warning "processed no record" |
| No error, 0 done, `remaining > 0`, a later call | partially done |
| Error, but this call committed progress (`done > 0`) and `remaining > 0` | call again |
| Any other error (no progress, or `remaining = 0`) | failed |

When the loop ends with work left, the status is partially done and `_process_job` calls `_reschedule_asap`. That inserts an `ir.cron.trigger` for now. The next poll of a cron worker runs the job again, after the other ready jobs. This also holds for a call that reports 0 done and `remaining > 0`: Odoo runs the job again as soon as possible, again and again. Odoo has no built-in stop for it. `CONSECUTIVE_TIMEOUT_FOR_FAILURE` (3) timeouts in a row without progress count as failed.

Rules:

1. **`remaining` counts only work that a new call can do.** Items kept back on purpose (refused, skipped, kept local) never count. If they do, `remaining` never reaches 0 and the cron runs without end. Items kept back BEFORE the stop point also cost: a job that walks from the start again checks them in every call. When they use up the budget of a call, each call stops with little or no work done and `remaining > 0`, and the cron runs again as soon as possible without end. Keep a resume point (the next call continues after the last item reached), or make the walk skip kept-back items cheaply.
2. **A call is short.** One cron run is 10 calls (`MIN_RUNS_PER_JOB`), and more only while the run is under 10 s (`MIN_TIME_PER_JOB`). So the budget of a call is the budget of the run divided by `MIN_RUNS_PER_JOB`. A call that uses the whole run budget makes a run ten times too long. A budget that is checked before each item lets a call pass it by one item.
3. **On an outage report `remaining=0`.** The cron then waits its interval, and does not call a broken service ten times at once.
4. **Report only inside a cron: `self.env.context.get("cron_id")`.** `TransactionCase` forbids `cr.commit()`. A run by hand reports nothing, and the caller commits: `odoo-bin shell` rolls back on exit, so call `env.cr.commit()` after the run.

```python
from odoo.addons.base.models.ir_cron import MIN_RUNS_PER_JOB

RUN_BUDGET_SECONDS = 240
CALL_BUDGET_SECONDS = RUN_BUDGET_SECONDS / MIN_RUNS_PER_JOB

@api.model
def _upload_pending(self, limit=500):
    started = time.monotonic()
    done = 0
    remaining = 0
    ids = self._pending_ids()  # only work that a new call can do
    for index, record_id in enumerate(ids):
        if done >= limit or time.monotonic() - started > CALL_BUDGET_SECONDS:
            remaining = len(ids) - index
            break
        try:
            self.browse(record_id)._upload()
        except ServiceUnavailable:
            remaining = 0  # outage: wait the interval
            break
        done += 1
    if self.env.context.get("cron_id"):
        self.env["ir.cron"]._commit_progress(done, remaining=remaining)
    return done
```

To test it, patch `ir.cron._commit_progress` and call the method with `with_context(cron_id=...)`. Assert the call: `progress.assert_called_once_with(1, remaining=2)`. Assert that a call without `cron_id` reports nothing. Cover the outage (`remaining=0`) and a refused item (not in `remaining`).

```python
def _progress_patch(self):
    return patch.object(type(self.env["ir.cron"]), "_commit_progress", return_value=0.0)

def _as_cron(self):
    cron = self.env.ref("my_module.ir_cron_upload")
    return self.model.with_context(cron_id=cron.id)
```

Found in otenydoo `oteny_cloud_filestore` (19-Oct-2026): the upload cron moved 500 files per 10 minutes and did not report progress. A first push of a large filestore took 8.5 hours for 1 hour of work. It now reports `remaining`, and Odoo calls it again at once. It keeps a resume point per database in process memory (`_UPLOAD_RESUME_AFTER`), so a file kept local is checked once per sweep, not once per call.

### Exception Handling with Savepoints

Catch only specific exceptions. Use savepoints to isolate error handling:

```python
# BAD: catches everything, leaves ORM in undefined state
try:
    do_something()
except Exception as e:
    _logger.warning(e)  # ValidationError wasn't rolled back!

# GOOD: use savepoint to isolate
try:
    with self.env.cr.savepoint():
        do_stuff()  # flushes on enter, rolls back on exception
except SomeSpecificError:
    handle_error()
```

**Warning**: More than 64 savepoints in a transaction slows PostgreSQL significantly.

### A bus message sent in a long request arrives at the commit

`bus.bus._sendone` (and everything built on it: `_notify_typing`, a
transient chat message, a channel update) writes a row that the browser
gets only when the transaction commits. In a request that runs for minutes
(an LLM tool loop, a long import), a "typing" or "progress" message sent
from it shows up at the end, all at once. Two working ways:

- send it through a separate cursor that commits at once
  (`with self.env.registry.cursor() as cr: api.Environment(cr, uid,
  {})["bus.bus"]._sendone(...)`), best-effort, never breaking the work;
- let the client show the state itself while it waits for the RPC (set
  `member.isTyping` on the Discuss member, and renew it before the client's
  one-minute typing timeout ends).

Two more Discuss facts that such a build meets (Odoo 19):

- `discuss.channel.create` always adds the creating user as a member (except
  in install mode or for a public user), whatever `channel_member_ids` says.
  A channel that code creates in a cron gets the cron user (OdooBot).
- A `group` channel has no single correspondent (`computeCorrespondent`
  returns nothing for `channel` and `group`); in a two-member group, the
  other member is `thread.correspondents[0]`.

## message_post Body Handling

In Odoo 19, `message_post` distinguishes between plain text and HTML bodies by type:

- **`str` body** → Odoo escapes the content (treats it as plain text) and wraps it in `<p>` tags. Passing `body="<p>Hello</p>"` produces double-encoded HTML: `<p>&lt;p&gt;Hello&lt;/p&gt;</p>`.
- **`Markup` body** → Odoo stores as-is (treated as trusted HTML). This is the correct way to post HTML content.

```python
from markupsafe import Markup

# Good: Markup body — stored as proper HTML
service.message_post(
    body=Markup("<p>%s</p>") % clean_text,
    message_type="comment",
    subtype_xmlid="mail.mt_note",
)

# Bad: plain str body — Odoo escapes the <p> tags
service.message_post(
    body=f"<p>{clean_text}</p>",  # double-encoded!
    message_type="comment",
    subtype_xmlid="mail.mt_note",
)
```

The `Markup("<p>%s</p>") % text` pattern is safe: the `%` operator on `Markup` automatically escapes the interpolated value, preventing XSS while keeping the `<p>` wrapper as trusted HTML.

There is also a `body_is_html=True` parameter, but Odoo logs a deprecation warning for it and recommends using `Markup` instead.

## No Translated Fields in Radar

The radar workspace does not use translated fields: no `translate=True` on a `Char`,
`Text` or `Html` field of its models (Ries, 10-Nov-2026). Users type a name or a
description in one language. A translated field gives the input a language button that
opens a dialog with one box per active language (English and German on Cuneus), which
only confuses them. Write `fields.Char(required=True)`, not
`fields.Char(required=True, translate=True)`. This is about stored record values; the
texts of the code (`_()`, view labels, help texts) stay translatable as below.

First case: the ship contact type (`crewradar.site.contact.type`, crewradar 19.0.12.24)
had a translated name and description; Ries saw the dialog on the Ship Contact Types list
and asked to remove it. Note for a removal: a translated field is a `jsonb` column. After
`translate=True` was removed, `-u crewradar` on `cr-test` left both columns `jsonb` (cause
not found, 10-Nov-2026). Here the field was new and never on production, so the staging
databases were restored or installed again instead; a field that is already on production
needs a pre-migrate that converts the column (`USING "<column>"->>'en_US'`).

## Translation Method

Use the underscore `_()` method for translatable strings:

```python
_ = self.env._

# Good: plain strings with optional parameters
error = _('This record is locked!')
error = _('Record %s cannot be modified!', record)
error = _('Record %(name)s is invalid.', name=record.name)

# Bad: formatting outside translation
error = _('Record %s cannot be modified!') % record  # loses fallback
error = _('Record %s cannot be modified!' % record)  # string not extracted

# Bad: dynamic strings
error = _("'" + question + "' is invalid")  # can't be translated

# Bad: translating field values (done automatically by framework)
error = _('Product %s out of stock!') % _(product.name)  # useless
```

Use `%` formatting over `.format()` for single variables, and named parameters `%(name)s` for multiple variables to help translators.

**`_()` inside a nested function logs a WARNING.** Odoo 19's `_()` finds the
language by walking up the call frames to a `self` or `env`. A helper function
defined inside a method (a closure, a lambda) has neither, so every call logs
`odoo.tools.translate: no translation language detected, skipping translation`
— a WARNING that turns an odoo.sh build red. Use `self.env._(...)` inside such a
helper, or build the text in the method itself (radar Part E repair text,
9-Oct-2026: 284 such warnings in one test run).

## Activating a Language for Translated Names

When code needs translated field values (e.g., German country names via `country.with_context(lang='de_DE').name`), the target language must be activated and its base translations loaded. Odoo ships `res.lang.csv` with all languages but only a few are active by default.

**Activation pattern** (use in post-migration or post_init_hook):

```python
from odoo import api, SUPERUSER_ID

def _activate_german_language(env):
    """Activate de_DE and load base translations for German field values."""
    ResLang = env["res.lang"]
    if not ResLang.search([("code", "=", "de_DE"), ("active", "=", True)]):
        ResLang._activate_lang("de_DE")
        # Load .po files for 'base' module only — enough for country/currency names.
        # Loading all modules is expensive; scope to base for efficiency.
        env["ir.module.module"]._update_translations(["de_DE"], modules=env["ir.module.module"].search([("name", "=", "base")]))
```

**Key details**:

- `res.lang._activate_lang('de_DE')` flips the `active` flag on the existing `de_DE` row (it exists in `base/data/res.lang.csv` but is inactive by default)
- `ir.module.module._update_translations(['de_DE'])` loads `.po` translation files. Without the `modules` kwarg, it loads translations for ALL installed modules (slow). Scoping to just `base` is enough for country names, currencies, etc.
- Place in both **migration** (for existing databases on `-u`) and **post_init_hook** (for fresh installs / test databases)
- Wrap in an idempotent check (`search` for active `de_DE`) so re-runs are safe

**Usage** — reading German translations at runtime:

```python
german_name = country_record.with_context(lang="de_DE").name
```

Applied in: `crewradar_cuneus_sign` (AUV DTO needs German country names, migration `19.0.3.69` + `_activate_german_language` in `hooks.py`).

## Injecting index_content on ir.attachment for PDFs

`ir.attachment.index_content` is `readonly=True` and `_index()` returns `None` for PDFs. To store pre-extracted text (e.g. from LLM OCR) during attachment creation:

1. Override `_get_datas_related_values` on `ir.attachment` to check for a context key:

```python
class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    def _get_datas_related_values(self, data, mimetype):
        caller_index = self.env.context.get("force_index_content")
        result = super()._get_datas_related_values(data, mimetype)
        if caller_index:
            result["index_content"] = caller_index
        return result
```

1. Pass the text via context on create:

```python
IrAttachment = self.env["ir.attachment"]
if extracted_text:
    IrAttachment = IrAttachment.with_context(force_index_content=extracted_text)
attachment = IrAttachment.create({...})
```

1. For post-creation writes, use direct property assignment (bypasses readonly):

```python
link.attachment_id.index_content = cleaned_text
```

This pattern is used by `rivercreds` to store LLM OCR text on credential attachments. The `credential.document_content` stored compute depends on `credential_attachment_ids.attachment_id.index_content` for full-text search aggregation.
