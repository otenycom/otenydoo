---
name: odoo-compute-patterns
description: Odoo 19 compute method patterns, registry.loaded guards, stored computes, tombstone retirement instead of unlink in computes, wizard One2many computes, and recompute performance.
---

# Compute Method Patterns

Part of [Odoo Development](../SKILL.md). Covers declarative stored computes, `@api.depends` traps, tombstone retirement inside computes, wizard compute patterns, and recompute fan-out control.

## Compute Method Patterns

### registry.loaded Guard and Migration Pattern

Compute methods often have a `registry.loaded` guard to prevent execution during module loading:

```python
def _compute_check_results(self):
    if not self.env.registry.loaded:
        # don't recalc on startup
        return

    if any(isinstance(record.id, api.NewId) for record in self):
        return

    self._compute_check_results_impl()

def _compute_check_results_impl(self):
    # Actual computation logic here
    ...
```

**Problem**: During migrations, `registry.loaded` is `False`, so calling compute methods from post-migrate scripts does nothing.

**Solution**: Split into wrapper + `_impl` pattern:

- **Wrapper method**: Contains the `registry.loaded` and `NewId` guards
- **`_impl` method**: Contains the actual computation logic

Migrations can then call `_impl()` directly to bypass the guards:

```python
# In post-migrate.py
def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    
    # Call _impl directly to bypass registry.loaded check
    employees = env["hr.employee"].search([])
    employees._compute_check_results_impl()
```

This pattern is used in `crewradar.log.entry._compute_check_result_ids()` and `hr.employee._compute_check_results()`.

For more migration patterns including pre-migration scripts and view cache cleanup, see [Migrations](migrations.md).

### A non-stored compute assigns every record, a form's copy too

A bare `return` in a compute leaves the field without a value. Odoo then writes False for a
stored field, but for a non-stored, read-only field it raises `ValueError: Compute method failed
to assign ...` as soon as something reads it. An onchange reads it on its copy of the record (a
NewId with the record as `_origin`), for example when the browser sends the values of the parent
form with a line's onchange and those values hold a change of that field. So the `NewId` guard
above never belongs in a non-stored compute: give every record a value, and read the copy's data
through `_origin` (`record._origin.id`; a new record without an origin gets the empty value).

A stored, read-only compute also runs again on that copy. A side effect in it (a write of another
field) lands on the copy, and the onchange reports it to the browser as a change. Guard the side
effect with `if record.id:` (a NewId is falsy).

Example: radar Oops Log 18 (12-Nov-2026). The riverflow message summary compute set
`user_write_date` on the copy of each service, so every tick in the contact table of a ship
reported a changed service (`highlight_row`). The browser sent that change back with the next
tick, and the ship's `_compute_service_ids` returned without a value for the copy. Tests:
riverflow `test_highlight_row.py`, crewradar `test_service_ids_form_copy.py` and
`test_ship_contacts.py`.

A compute that creates or deletes records must not run its sync on the copy. The onchange
reaches copies of records that are not on the form, through the dependents of the changed field:
a change of a name walks to every stored field that depends on it, and reads the inverse one2many
of each record on the way, which computes it on the copy. Give the copy the value of its stored
record (`record.item_ids = record._origin.item_ids`) and sync only the records with an id; the
save syncs the stored record. Example: radar 17-Nov-2026. Since rivercreds stored the holder name
on plan items, a rename of a ship or an employee in its form ran
`rivercreds.plan.slot._compute_item_ids` on copies of the plan rows, which created items without
a plan row ("Missing required value for the field 'Slot'"). Tests: rivercreds
`test_rename_holder_in_form_keeps_plan_items`, crewradar_creds
`test_rename_ship_in_form_keeps_plan_items`.

### _register_hook() for Post-Upgrade Actions

To run code automatically after every module upgrade (not on plain restarts), use `_register_hook()` on `ir.module.module`. This hook is called once per registry load (STEP 9 in `odoo/modules/loading.py`). Check `registry.updated_modules` to gate execution:

```python
class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    def _register_hook(self):
        super()._register_hook()
        # Only run when our module was actually installed/upgraded
        if "crewradar" not in self.env.registry.updated_modules:
            return
        # Post-upgrade logic here (has env access)
        self.env["oteny.knowledge.sync"].sync_skills_to_knowledge()
```

This follows the same pattern as Odoo's `account` module (`addons/account/models/ir_module.py`). Used in crewradar for automatic skill-to-Knowledge sync on every upgrade.

The method must return a marshalable dict (`{"articles_synced": N}`), never `None` — Odoo 19 XML-RPC dumps with `allow_none=False`. Full history and the manual-call recipe: [oteny-knowledge-sync — Manual admin call](../../oteny-knowledge-sync/SKILL.md#manual-admin-call-xml-rpc).

### `x and y` with a recordset assigns the recordset, not `False`

An empty recordset is falsy, so `record and _("text")` returns the **empty recordset itself**
when `record` is empty. Assigned to a `Char`/`Text` field, Odoo stores its string form, the
literal text `rivercreds.credential()`, which is truthy: a view guarded by
`invisible="not my_message"` then shows a banner with that text on every record. Write the
condition out, `value = _("…") if record else False`. Seen in radar 2026-10-04
(`riverflow.service.placement_covered_by_message`: a yellow `rivercreds.credential()` bar on
every A1 service); a test that asserts the field is empty on a record without a match catches it.

### @api.depends Declaration

Always declare all dependencies. The ORM uses this for automatic recomputation:

```python
@api.depends('line_ids', 'line_ids.amount', 'discount_percent')
def _compute_total(self):
    for record in self:
        subtotal = sum(record.line_ids.mapped('amount'))
        record.total = subtotal * (1 - record.discount_percent / 100)
```

**A stored compute that reads a field of a related record depends on that field, not only on the Many2one.** `@api.depends("state_id")` recomputes when the record gets another state, never when its state is renamed. Real example: the stored name of a radar log entry holds the state name; when a migration renamed "Unpaid Leave Approved" to "Unpaid Leave", 288 entries on a staging database kept the old name. The fix is `"state_id.name"` in the depends (the cost: a rename rewrites the names of all records in that state, once), plus a migration that recomputes the records renamed before the fix (`env.add_to_compute(Model._fields[name], records)`, then `env.flush_all()`).

### Stored Computed Fields

Use `store=True` when the computed value needs to be:

- Searched/filtered on
- Used in reports
- Persisted for performance

```python
total = fields.Float(
    compute='_compute_total',
    store=True,  # Stored in database
)
```

### M2M Cascade Bypasses the Dependency Tracker

When a record is deleted, the SQL `ON DELETE CASCADE` on Many2many junction tables removes the relation rows directly at the database level. **Odoo's `@api.depends` notification machinery is not invoked**, so stored computed fields on the *inverse* side that depend on the M2M relation do **not** recompute and silently go stale.

Symptoms:

- `record.related_m2m_ids` correctly reads as empty after the parent is deleted (junction is cleared).
- But a stored compute like `is_active = bool(related_m2m_ids)` keeps the pre-deletion value in the database column.
- Search filters and code paths that read the stored boolean diverge from reality.

The cascade is already on by default — it's how Odoo creates the M2M FKs. The notification gap is the issue, not the cascade itself.

**Pattern:** Override `unlink()` on the side being deleted to capture the inverse records first, then call `modified()` on the M2M field name from the inverse side after `super().unlink()`:

```python
def unlink(self):
    # Capture inverse records before deletion. SQL ON DELETE CASCADE clears
    # the junction tables without notifying Odoo's dependency tracker, so
    # stored computes on the inverse side that depend on the M2M relation
    # go stale. modified() walks the @api.depends graph and triggers the
    # recomputation against the now-empty relation.
    inverse_a = self.inverse_a_ids
    inverse_b = self.inverse_b_ids
    result = super().unlink()
    inverse_a.modified(["my_m2m_field"])  # field name from inverse_a's side
    inverse_b.modified(["my_m2m_field"])  # field name from inverse_b's side
    return result
```

Notes:

- The field name passed to `modified()` is the field on the **inverse** model that points back at the deleted model (i.e., the same field used in the dependent compute's `@api.depends("that_field")`).
- `modified()` propagates through transitive `@api.depends` chains — e.g., a timeline whose `is_exported` depends on `salary_ids.export_file_ids` will recompute when you call `salaries.modified(["export_file_ids"])`.
- The new value lands in the ORM cache immediately and is flushed to the database on the next commit (Odoo's usual lazy flush). Don't add raw SQL assertions in tests immediately after the unlink — read via the ORM instead.
- The same notification gap exists for One2many inverses when the *one* side is deleted with cascade; the same `modified()` pattern applies.

**Reference implementation:** `crewradar.salary.export.file.unlink()` notifies `medical_expense_ids` and `salary_ids` so the stored `is_exported` compute on `crewradar.medical.expense` and `crewradar.salary.timeline` resets to False.

### `create=True` skips every many2one hop

`BaseModel.modified(..., create=True)` walks `_modified_triggers`. Any tree
item whose field type is `many2one` or `many2one_reference` is skipped:
Odoo assumes no other record can already point at a row that is being
created. That assumption fails when the dependent field sits behind a
**computed stored Many2one with no inverse One2many**.

`riverflow.state.record.service_id` is that shape. A credential created
with its `number` already in vals never marks
`riverflow.state.record.credential_search_terms`. `flush_all` and commit
do not fill a field that was never put in `tocompute`. The next HTTP
Name search reads the empty SQL column. A later `read()` of the service
field can still look correct, because `__get__` runs a pending service
compute. `search()` on the mirror does not: it flushes only the domain
field and does not `flush_all()`.

The hole is common. About 22 stored Radar mirrors depend on
`service_id.*`. Those stay correct because staff **write** the source
on an existing service. A credential is **created** with `number`
already set (File wizard `_create_credential_without_attachments`).
Radar Name search is the only product `search()` of a hop-computed
stored column, so only `_mark_credential_search_term_mirrors` closes
that hop. Services / Supply Orders can fill via the service
`credential_ids` One2many. A Concept write on an existing service
already notifies. The mark was kept.

Assigning a stored compute also does not call `modified()`. A Radar
mirror that `@api.depends` the service stored field therefore stays
unmarked when that field is assigned inside a compute. Depend on the
source fields instead (`service_id.credential_ids.number` /
`service_id.mfnl_concept_number`) and read the service concat so a
to-compute / cache-miss runs the service compute.

A later module cannot fill a stored column that `_auto_init` already
created. `load_module_graph` imports one module, then calls
`init_models`. rivercreds creates `credential_search_terms` and
backfills it before `crewradar_cuneus_sign` is imported. An override on
that field never runs on the first `-u`. Put the Concept concat on a
Cuneus-owned stored field (`mfnl_search_terms`) so the column is created
when Cuneus inits. Do not add a migrate that rewrites the rivercreds
column. Do not put Concept back on that override.

**Pattern:** from a real write path that `create=True` cannot skip, call
`env.add_to_compute` on the dependent stored field. Use a stored Many2one
that already points at the row (`state_record_id` on the service), not a
`search()` on the computed Many2one. Do not paper the test with
`flush_all()`. Do not switch the mirror to `related=` to dodge the
notification gap.

**Reference implementation:**
`riverflow.service._mark_credential_search_term_mirrors()` in rivercreds,
called from `rivercreds.credential` create/write/unlink. Cuneus extends
that mark for `mfnl_search_terms`. Decision
record lives with the consuming business's own credential module.

### Disabling Group Aggregation

Use `aggregator=None` on the field definition to disable automatic sum/avg in grouped list views. Since Odoo 18, `aggregator` replaces the deprecated `group_operator`:

```python
# Disable aggregation - no sum shown in grouped views
quantity = fields.Float(
    "Quantity",
    aggregator=None,
)

# Custom aggregation function (default for Float is "sum")
unit_price = fields.Float(
    "Unit Price",
    aggregator="avg",  # Use average instead of sum
)
```

**Important**: `aggregator` is a **field definition** attribute, not an XML view attribute. It affects all views that display the field in grouped mode.

### Editable Computed One2many (Wizard Pattern)

When a wizard has a computed One2many that users need to partially edit (e.g., toggle checkboxes),
use `readonly=False` on the model field and `force_save="1"` on readonly child fields in the view.

**Problem**: Computed stored One2many fields are readonly by default. Adding `readonly="0"` in the
view XML only affects rendering — the ORM still re-runs the compute on save, overwriting user edits.
Additionally, the web client silently drops field values that are not visible in the view or are
marked readonly, causing data loss on round-trip saves.

**Solution**: Four complementary techniques are needed for robust wizard lists:

```python
# Model: readonly=False tells the ORM to accept user writes
# without triggering recomputation (compute only runs when
# actual dependencies change).
# store=True is essential — without it, inverted compute values
# entered by the user are lost on the next server round-trip.
exporter_line_ids = fields.One2many(
    "my.wizard.line",
    "wizard_id",
    compute="_compute_lines",
    store=True,
    readonly=False,  # Allows user edits to persist
)
```

```xml
<!-- View: force_save="1" on readonly child fields ensures the web client
     includes them in the save payload. Without this, the web client strips
     readonly fields from the data, causing NOT NULL constraint violations.

     Hidden fields (invisible="1" + force_save="1") preserve values that
     the user doesn't need to see but must survive the client-server
     round-trip (e.g., IDs, computed references, intermediate state).

     editable="bottom" enables inline editing with new rows appended at
     the bottom. Omit editable to open a popup form for editing instead. -->
<field name="line_ids">
    <list create="0" delete="0" editable="bottom">
        <field name="selected" />
        <field name="name" readonly="1" force_save="1" />
        <field name="count" readonly="1" force_save="1" />
        <field name="internal_ref" invisible="1" force_save="1" />
    </list>
</field>
```

**Why all four techniques are needed**:

- `store=True` on model: Ensures inverted compute values entered by the user are persisted and not lost when the wizard re-renders
- `readonly=False` on model: Prevents ORM from re-running the compute when users edit the field (preserves user changes across saves)
- `force_save="1"` on view: Prevents web client from stripping readonly child field values from the save payload (avoids null constraint errors). Also needed on `invisible="1"` fields
- Hidden fields (`invisible="1"` + `force_save="1"`) in view: Ensures values that are not displayed are still included in the client recordset and posted back to the server on save

Neither `readonly=False` nor `force_save` works alone — `readonly=False` without `force_save` causes null errors on save;
`force_save` without `readonly=False` causes the compute to overwrite user edits.

**Inline vs popup editing**: Use `editable="bottom"` on `<list>` to allow adding and editing lines inline. Omit the `editable` attribute to have each line open in a popup form instead — useful when lines have many fields or complex sub-forms.

### A Wizard That Reloads Keeps Only What the Database Holds

A dialog wizard often comes back from the database: a button returns an
`act_window` on the same `res_id` (a retry), or the form reloads after a
held OK (riverflow's save check, since 2026-10-03; before it, a JS
controller saved, called a server check and ran `record.load()`). Whatever only the
browser held is gone then. Verified on Odoo 19 (2026-10-03, rivercreds
credential wizard):

- **The web client never saves a readonly field without `force_save`.**
  `record.js` `_getChanges` skips a field whose `readonly` evaluates true
  unless the view node has `force_save="1"`. `invisible` alone does not
  drop a field, so the "also on `invisible`" advice above matters only when
  the field is also readonly.
- **On create, the server fills a dropped field from `default_get`.**
  `create()` calls `default_get` for every field missing from the values, so
  a readonly field that `default_get` derives from the context (a
  transition's credential type) survives the drop. A value that an onchange
  or a widget changed in the browser does not: the record keeps the default.
  Put `force_save="1"` on every readonly field the browser changes.
- **A plain unstored field (no compute) reads back empty after a reload.**
  Make it `related=` or computed from stored fields when it must survive.
- **A returned `act_window` without `name` titles the dialog "Odoo".** Give
  a reopen the title of the action that opened the dialog.
- **Test it with `odoo.tests.Form`.** On save it drops readonly fields
  without `force_save` exactly like the web client, so a red test shows the
  loss: open the form with the opening action's context and view, change
  the field through its onchange, `save()`, and assert the stored value.

### A Gate That Runs Before Every Override

A check that must run before a method does anything (a confirmation before a
save) cannot live in the base method: an override does its work before its
`super()` call, so the gate would run after the work. Calling the gate from
each override does not work either: the load order decides which override
runs first. Odoo's own answer (`base_automation`, `create` / `write`) is to
wrap the method on the final registry class. Verified on Odoo 19 for
riverflow's save check (2026-10-03):

- **Wrap in `_register_hook`, unwrap in `_unregister_hook`.**
  `setattr(self.env.registry[self._name], name, wrapper)`. Odoo calls
  `_unregister_hook` before it sets the models up again (a module install in
  a running registry) and `_register_hook` after, so the wrapper always wraps
  the current method. Mark the wrapper (`wrapper._my_marker = True`) and
  check the class's own `__dict__`, not `getattr`, to skip a second wrap.
- **A child model with its own `_name` has the parent's registry class as a
  base** (`odoo/orm/model_classes.py`, `add_to_registry`). A child
  override's `super()` therefore reaches the parent's wrapper. Gate only
  when `type(self) is` the class the wrapper was set on, or the check runs
  twice, the second time after the child's work.
- **Skip abstract models** (`self._abstract`): `_register_hook` runs on
  every model in the registry.
- **Return, do not raise, when the gate stops the call.** A `UserError`
  rolls back what the gate stored (the findings to show, a cache of an
  expensive check).

Real example: riverflow `riverflow.save.check.mixin`
(`riverflow/models/riverflow_save_check_mixin.py`); tests
`test_save_check_runs_once_per_call`, `test_guard_sits_on_the_registry_class`.

### Do Not Unlink Inside a Compute That a Read Can Trigger

`unlink()` is not a plain delete (`odoo/orm/models.py`, `BaseModel.unlink`).
It first runs **every** pending compute of the transaction (`flush_all()`),
in the middle of the compute that called it, and it ends by clearing the
**whole** cache (`invalidate_all()`). Both reached production:

- **A field read in flight loses its value.** A field read (`Field.__get__`)
  takes its cache mapping first, then fetches; the fetch flushes pending
  recomputes. When such a recompute deletes records, the read's mapping is
  detached, the fetched value lands in the new one, and Odoo raises "Record
  does not exist or has been deleted" for a record that exists (`fields.py`,
  the SENTINEL check after `_fetch_field`). The error names the record being
  read, not the compute. Found 2026-10-03: an AT Applied wizard failed on its
  own `records_to_transition_ids` after a manual import, because the import
  had queued credential plan slot recomputes that deleted plan items.
- **A nested flush computes a field too early, and nothing computes it
  again.** A record created inside the compute of field F asks for F's
  recompute, and Odoo drops that request while F is being computed (the
  field is protected). Found 2026-10-08 (radar, Cancel Offboarding): the log
  entry check sync unlinked a result, that unlink computed the employee check
  results, their own sync unlinked a row, and that second unlink ran the
  auto-add, which created the work permit service. The employee kept "No open
  Arrange Work Permit service" for good.

**The way to do it: `riverflow.tombstone.mixin` (otenydoo riverflow).** A
model whose rows a compute removes inherits it, and the compute calls
`records._retire()` instead of `unlink()`:

1. One write for the set, `{"to_be_deleted": True, "active": False}`, with
   chatter tracking off. A write runs no flush and clears no cache.
   `to_be_deleted` says why the row goes; `active` makes Odoo hide it by
   itself: searches, x2many reads (`fields_relational.py`,
   `convert_to_record` tests `active` of each row when it hands out the
   list) and path domains.
2. The stored, non-computed `ondelete="set null"` Many2one links that point
   at the rows are cleared at once (found once per registry from the field
   definitions). A **computed** link is left to its compute, which must skip
   retired rows, clear a link to a retired row, and depend on `<link>.active`
   (example: crewradar_creds `riverflow.service._compute_credential_plan_slot_id`).
3. The `ondelete="cascade"` children that also use the mixin are retired
   with the parent (a retired plan slot retires its items, a retired log
   entry its check results, segments, timesheet lines and services). Other
   children go with the database cascade at the purge.
4. One pre-commit step (`_tombstone_purge`, guarded by a key in
   `precommit.data`) deletes the flagged rows when no read is in flight, then
   flushes; a compute that retires again in that flush registers the next
   step, and Odoo runs it in the same commit (`Callbacks.run` loops). An
   `@api.autovacuum` method is the fallback. `init()` gives `active` and
   `to_be_deleted` database defaults, so a row inserted with SQL is live.

**Where Odoo does not hide a retired row, the code does:**

- **`active_test=False`.** The UI writes with it, and it reaches computes.
  Searches and readers that run there filter `("to_be_deleted", "=", False)`.
  For a model without a user archive, give the One2many lists to it
  `context={"active_test": True}`: the field context wins over the env, so
  every read, domain and fetch of that list sees live rows only (radar
  crewradar: missing timesheets, timesheet lines, vacation segments).
- **`("x_ids", "!=", False)` / `("x_ids", "=", False)`** read the comodel with
  `active_test=False`. Use `("x_ids", "any", [])` / `("x_ids", "not any", [])`.
- **SQL readers** add `AND NOT to_be_deleted`.
- **`@api.depends`** sees `active` only when named: a compute that sums up a
  list depends on `<x2many>.active` (the retire does not touch the inverse,
  so the list itself does not change). Keep `active` and `to_be_deleted` out
  of any field-based sync fingerprint.
- **Syncs** skip flagged existing rows and create a new row instead of
  reviving one; a compute gives a retired parent no new children.

**Models with a user archive** (`riverflow.service`, `crewradar.log.entry`)
redefine `active` with `readonly=False` (the mixin's is read-only, so the
list's Archive action disappears otherwise). A write guard on manual archive
skips a write that sets `to_be_deleted`, and an unlink guard checks only
unflagged rows: the purge deletes what a compute removed. The purge deletes
flagged rows only, so a user-archived row is never deleted.

**The unlink also flushed everything first.** Code or tests that relied on
that side effect (a stored compute with side effects ran along the way) now
see the compute run at the next full flush. A search flushes only the fields
in its domain. A test reproduces a nested-flush fault only with the read
order of the real request: `flush_all()` after the wizard, as the request
end does, not an early read of the trigger field.

**`Command.clear()` on a One2many whose inverse is `ondelete="cascade"` is
an `unlink()` too.** Retire the old lines and assign only the
`Command.create(...)` list.

**How to find it:** replay the failing call in `odoo-bin shell` on a copy of
the database, wrap `Environment.invalidate_all` (and `invalidate_model` /
`invalidate_recordset`) or the model's `unlink` to print a stack while the
failing field is read.

### Set-Based Reads in Computes

A tombstone or any other change must not turn one query for a set into one
query per record. Measured on the radar production copy (8-Oct-2026): the log
entry check recompute of the 363 entries of the ten busiest employees took 140
queries, 38 after the rules below.

- **`filtered()` narrows the prefetch set.** `filtered()` and
  `filtered_domain()` return `self.browse(ids)`, and so does a union `|`:
  the result prefetches only its own records. After
  `employee.log_entry_ids.filtered(...)` inside a loop, every x2many or
  computed read on the result is one query for that employee alone.
  `sorted()` keeps the prefetch set; `mapped()` on a relational field
  prefetches the whole set.
- **Re-attach the shared prefetch set** when a loop needs the narrowed set:
  `entries.with_prefetch(employee.log_entry_ids._prefetch_ids)`.
- **Or test inline:** loop over the x2many and `continue` on the rows to
  skip, instead of `filtered()` per record.
- **No search per record:** collect the records of the whole set, search
  once, group in Python.
- **Batch the writes:** retire the obsolete rows of all parents with one
  call, create the new rows with one `create(vals_list)`.
- **An assignment in a compute is a full `write()` unless the compute
  protects the record.** Odoo 19 `Field.__set__` treats a record that the
  running compute does not protect (another record, or a plain field the
  compute does not compute) as a business write: every dependent is
  searched for, once per write, and a `state_id` write runs the state hooks.
  Assign such a field only when it changes, and write other records with only
  the values that differ (`riverflow.service._write_changed(vals)`). A
  pending sibling of a `recursive=True` field (`display_order`) can be stored
  under `env.protecting([field], record)`: its dependents were marked with it.
  On the radar production copy these writes made a billing month move cost
  650,067 queries; written only on a change, 41,187 (2026-10-08).
- **`env.ref()` checks the record with a query on every call:** resolve it
  once before the loop.
- **A search with the same domain in every record of a compute** runs once
  per batch: search before the loop, or hold the ids for the batch (radar
  `crewradar.log.entry._compute_tag_ids`, transfer tags in `env.cr.cache`
  for the duration of the compute).
- **Measure** with a per-line profile before guessing: wrap
  `odoo.sql_db.Cursor.execute` in an `odoo-bin shell` script, count the
  queries by the first frame in the project code, and compare one record with
  several (`assertQueryCount` style test: three employees cost no more than
  one; example radar `crewradar/tests/test_check_result_query_counts.py`).

### A One2many's Inverse Must Point at the Model That Holds It

A One2many reads the comodel rows whose inverse field equals this record's
id. When the inverse Many2one points at another model, the ids come from
another table and the list reads the wrong rows. Two ways this happens,
both found on 2026-10-03:

- **Inherited by a model with its own `_name`.** A child wizard
  (`_inherit = "parent.wizard"`, new `_name`) gets the parent's One2many,
  but the inverse still points at the parent's table. The child's record 1
  reads the lines of the parent's record 1, or a save fails with a foreign
  key error. Fix: the line names its owner by model and id
  (`owner_model` Char + `fields.Many2oneReference(model_field="owner_model")`);
  Odoo's One2many adds the model filter by itself, but it does not fill the
  model field on create, so `default_get` and the list view carry it.
  Example: rivercreds `rivercreds.credential.wizard.chatter.line`.
- **Declared on the template, keyed on the variant.** A One2many on
  `product.template` whose inverse is a `product.product` Many2one reads
  the rows of the variant whose id equals the template id. Right on a fresh
  install, wrong once the ids drift (a second variant). Fix: the One2many on
  `product.product`, and on the template `related=
  "product_variant_ids.<field>", readonly=False`. Go through the stored
  `product_variant_ids`, not `product_variant_id`: an unstored link cannot
  carry the recompute triggers ("Cannot convert ... to SQL because it is
  not stored"). Example: crewradar `crewradar_product_country_konto_ids`.

**Find them all:** loop over `env.registry`, and list every One2many whose
inverse Many2one's `comodel_name` is not the model that holds the field.

### `default_get` Must Be Side-Effect-Free (Idempotent or Deferred)

The web client may invoke a wizard's `default_get` **several times in a single open** — observed as 8 record-creates in one transaction on one wizard open (the onchange protocol re-evaluates defaults). So any code that **creates a persistent record inside `default_get`** (or a method it calls) multiplies that record per open, leaving orphans.

**Rules**:

- Prefer to defer persistent side effects to the action method (the button handler), not `default_get`.
- If a record must exist at open time (e.g. to preview an `ir.attachment` in the form — see the round-trip note below), make the create **idempotent**: search for an existing matching record (e.g. by content `checksum` + `create_uid`) and reuse it instead of creating a new one. Within one open, the later `default_get` passes find the first pass's record (writes are flushed before a `search`), so exactly one results.
- Do not bind such a draft to the *target business record* until the action fires — bind it to the wizard model (`res_model=self._name`, `res_id=0`) so an abandoned wizard leaves nothing on the business record; rebind on the action.

Real example: `crewradar_sign` email sender "Generate-and-Email" — `_get_or_create_draft_attachment` (checksum-idempotent, wizard-bound `res_id=0`) on open, rebound to the service in `_send_email`. Pre-fix it created a service-bound attachment in `default_get` and left 8 orphan PDFs per open.

### Per-User Memory for a Non-Stored View Toggle

A `store=False` Boolean in a form (a filter toggle above a list) belongs to the person looking at the screen, not to the record. It therefore has no home, and every user meets the same starting value on every record they open. To remember it per user:

- **Store it on `res.users.settings`** — Odoo's own per-user preference model (`base`), one row per user, created on demand by `_find_or_create_for_user`, with a record rule that limits a user to their own row. Prefix the field with the module name; it is a shared core model.
- **Read it in the field's `default`**, through a small `@api.model` helper, and **read only** — `self.env.user.sudo().res_users_settings_ids[:1]` and fall back to the shipped value when there is no row. `default_get` runs on every form open, so creating a row there would violate the side-effect rule above.
- **Write it in `@api.onchange`** on the toggle. `onchange` runs only when a person works the form, so a click is stored while code that creates records never touches anybody's preference. Guard on "value differs from the stored preference": the client also replays onchange when a form opens on a new record, and the no-op must stay free (and must not create a row).
- **Do not use `ir.default`** for a value that changes on a mouse click: `ir.default.create/write` calls `self.env.registry.clear_cache()`, flushing the whole registry cache instance-wide on every toggle.
- A new Boolean column with a Python `default` needs **no migration** — Odoo's `_init_column` fills existing rows on `-u`.
- **Pick a widget that runs the onchange.** `boolean_toggle` autosaves by default: it calls `record.update(changes, {save: true})`, which Odoo turns into `withoutOnchange: true` plus an immediate save, so the `@api.onchange` never runs and the preference is never stored (the list still refreshes, because the save re-reads the compute, which is why nobody noticed). `selection_badge` and `radio` call `record.update()` without save, so the onchange runs. Found on 2026-09-14 after the toggle version had been live for four days with nothing stored.

Real example (historical, crewradar 19.0.10.67 to 19.0.10.68; the control was retired in 19.0.10.69 in favour of oteny_shortcut Forms shortcuts, which keep no per-user memory at all — the pattern below stays valid for a preference that must be remembered): the Services tab **Show** control (`crewradar.service.filter.mixin.service_filter`, a required non-stored Selection with the `selection_badge` widget; first shipped as a `boolean_toggle` in 19.0.10.57, where the memory never fired) — documented in full in the consuming business's own skill bundle, § Services Tab Filters. Since 19.0.10.68 the control uses `crewradar_service_filter`, a subclass of the badge widget: `record.update()` also marks the record dirty, and a view preference must not show the save / discard buttons, so on a clean record the widget stores the choice with an ORM call (`set_service_filter`) and calls `record.load()`; the non-stored field re-reads its default, which reads the stored choice, and the record stays clean. On a dirty or new record it keeps `record.update()`, because a reload discards unsaved edits.

### Depend on records that a compute creates through their parent's One2many

When a compute creates child records (a plan row whose `_compute_item_ids` creates its
items), a dependent on another model that reaches those children through a different
inverse path (a log entry's `credential_plan_item_ids`, inverse of the item's stored related
`log_entry_id`) is not marked: the children did not exist when the parent was marked, and
their creation inside the compute does not reach the other path. Depend through the parent
instead (`credential_plan_slot_ids.item_ids`, `credential_plan_slot_ids.item_ids.status`):
a change that marks the parent's compute marks this dependent in the same step, and its
compute then reads the fresh children. Real case: the log entry's
`credential_auto_add_trigger` (crewradar_creds, 19-Oct-2026) never ran after an extension of
the placement until its depends went through the rows. In a test, read the parent's field
(the row's `item_ids`) before the dependent, as the end of a request computes them in that
order.

### A dotted `@api.depends` cannot cross a non-stored, search-based One2many

`@api.depends("service_ids.deadline")` only works when Odoo can find, from a changed `riverflow.service`, which parent records hold it in `service_ids`. It does that through the One2many's inverse field, or, when there is none, by `search([("service_ids", "in", ids)])` on the parent model. A `compute=` One2many without `inverse_name` and without `search=` has neither: `fields.py` warns at load time that the field "should be searchable", and the runtime search raises `Cannot convert ... to SQL because it is not stored`. The failure does not show in a test that only reads the compute; it shows the first time a service is created or written while a parent form is in cache.

- **Declare only the One2many itself** in that case, and say so in a comment beside the decorator. A non-stored compute is recomputed on every fresh read anyway, so the undeclared sub-fields only affect the same-transaction cache.
- **If the dependency is really needed**, give the parent a stored One2many with a real `inverse_name` as the dependency handle (the pattern of `hr.employee.service_dependency_ids`), or add a `search=` method to the One2many.

Real example (historical, crewradar 19.0.10.67 to 19.0.10.68; the mixin was removed in 19.0.10.69): `crewradar.service.filter.mixin._compute_filtered_service_ids` read `deadline` and `is_end_state` of each service but depended on `service_ids` only, because on `hr.employee` and `crewradar.site` that field is a non-stored One2many with neither `inverse_name` nor `search=` (crewradar 19.0.10.67, documented in the consuming business's own skill bundle, § Services Tab Filters). On `crewradar.log.entry` the same field is stored with `inverse_name="log_entry_id"`, so the limit is per model, and a mixin shared by several models must follow the weakest one.

### Transient Binary Values Do Not Survive the Save Round-Trip

A value placed in a `fields.Binary` on a **transient/new** wizard record (e.g. set in `default_get`) is **not sent back to the server** when the user triggers the action that saves the wizard — so reading it back in the action method yields empty. Two consequences:

- **Don't stash bytes in a transient Binary to read at action time.** Either re-derive the bytes in the action, or persist them as an `ir.attachment` and carry the **id** — `Many2one`/`Many2many` of ids *do* survive the round-trip (this is why wizard attachment flows pass `attachment_ids`, not bytes).
- A `widget="binary"` on an **unsaved** record can't render a download link (it builds `/web/content/<model>/<id>/<field>` and there is no real id yet). To show a downloadable document in an open-but-unsaved wizard, use a real `ir.attachment` listed in a `Many2many` (the `many2many_binary` widget downloads by attachment id), not an inline Binary.

### `ir.attachment` Re-encodes Images (checksum ≠ sha1 of the source)

Odoo re-encodes image attachments on store (its image-processing path re-saves the bitmap), so an attachment's `checksum` is the sha1 of the **transformed** bytes, not of the bytes you passed in — a 271 KB PNG comes back ~290 KB with a different sha1. **Don't dedupe image attachments by comparing your own `sha1(file_bytes)` to `ir.attachment.checksum`** — it never matches, so you create a fresh attachment on every run. Key on a marker you control instead (e.g. store `sha1(source)` in `description` and search that), and `sudo()` the search so `res_id=0` / access-restricted attachments aren't hidden. Real example: the Knowledge skill-sync image embedding (`SkillSyncService._embed_body_images`, § Duplicate image attachments in that module's own skill bundle).

### One2many Line-to-Line Cascade (Onchange Gotcha)

When one line in an editable One2many needs to update **sibling lines** (e.g., a parent checkbox selecting all children), placing `@api.onchange('field')` on the **line model** does NOT work in the browser. The web client only returns changes to `self` (the edited line); modifications to other lines in the same One2many are silently discarded. Tests pass because `_onchange_*()` is called as a plain Python method in-process.

**Wrong** — line-level onchange modifying siblings (works in tests, breaks in browser):

```python
class WizardLine(models.TransientModel):
    @api.onchange("selected")
    def _onchange_selected(self):
        # These writes to sibling records are LOST in the browser
        siblings = self.wizard_id.line_ids.filtered(lambda l: l.id != self.id)
        for sibling in siblings:
            sibling.selected = self.selected
```

**Correct** — wizard-level onchange modifying all lines (returned to browser):

```python
class Wizard(models.TransientModel):
    line_ids = fields.One2many(...)

    @api.onchange("line_ids")
    def _onchange_line_ids(self):
        # Modifications to ALL lines are returned to the browser
        for line in self.line_ids:
            if line.some_condition:
                line.some_field = new_value
```

For change detection (distinguishing which line was edited), add a tracking field (e.g., `previous_state`) on the line model. Include it in the view as `invisible="1" force_save="1"` so the web client round-trips it. See `crewradar_sign.document.wizard` (`parent_was_selected` field) for a working example of two-way parent/child checkbox cascade.

### One2many Computed Fields for Side Effects

When you need to create/update multiple records as a side effect of changes:

```python
generated_entry_ids = fields.One2many(
    'crewradar.log.entry',
    'generated_by_employee_id',
    compute='_compute_generated_entries',
    store=True,  # Required for One2many computed fields
)

@api.depends('contract_end_date', 'ignore_for_planning')
def _compute_generated_entries(self):
    for employee in self:
        if employee.ignore_for_planning:
            continue
        # Create/update entries based on contract changes
        ...
```

### A context key cannot pause the side effects of a stored compute

Odoo recomputes a stored field at any flush, in the environment that
flushes, not in the environment that changed its dependencies. Every
`cr.savepoint()` flushes in the transaction's default environment, which has
no context, and savepoints come in the middle of a save: Odoo's own modules
open them, and `oteny_cloud_filestore` did it after each upload until 12-Nov-2026
(it now writes its cache row after the commit). A context key
that pauses the side effects of a compute (`with_context(skip_...=True)`) is
then lost, and the side effect runs anyway.

Keep such a pause on the cursor: `env.cr.cache` is shared by every
environment of the transaction and cleared only when the cursor closes. End
the block with a flush of the guarded field only (`flush_model([fname])`), so
the field is computed while the pause holds; a flush of everything there
changes the order of other pending work.

```python
@contextmanager
def _pause_holder_auto_add(self):
    cache = self.env.cr.cache
    cache[KEY] = cache.get(KEY, 0) + 1
    try:
        yield
        self.env["hr.employee"].flush_model(["credential_auto_add_trigger"])
    finally:
        cache[KEY] -= 1

# In the compute:
if not self.env.cr.cache.get(KEY):
    ...  # the side effects
```

Example: radar `rivercreds.credential._pause_holder_auto_add`. On 12-Nov-2026
every Upload Signed PoA on production failed with "Another user just updated
this record": the cloud filestore's savepoint ran the employee's auto-add
trigger without the save's context key, and it closed the service before the
transition checked its state. The test reproduces it by opening a savepoint in
`ir.attachment._file_write`. A local database without the cloud filestore
never showed the fault.

### A Field Must Not Depend on the One2many Whose Compute Depends on It

A One2many that a compute fills for its side effects (radar
`crewradar.site.log_entry_ids`, computed by `_refresh_generated_log_entry_ids`,
which creates the "To be planned" entries) often depends on flags of its own
record. When such a flag becomes a compute over that One2many
(`ignore_for_planning` over `log_entry_ids.is_end_state`), the two fields depend
on each other: every entry change marks the flag, the flag marks the One2many,
and its compute creates entries that mark the flag again. Point the One2many's
`@api.depends` at the flag's own sources instead (here
`state_id.excluded_from_planning`), and read the flag in the method body only
where its value cannot come from the One2many (radar crewradar 19.0.11.15).

### A Read-Only Compute Can Keep a Written Value Where It Has No Rule

A stored compute without an inverse may still receive a value in `create()` or
`write()` from code (fixtures, tests, scripts). Where the compute has no rule
for a record, assign the field to itself, and the written value stays:

```python
for ship in self:
    if not ship.state_id:
        ship.ignore_for_planning = ship.ignore_for_planning   # no lifecycle: keep what was written
    ...
```

The value given to `create()` is in the cache when the compute runs, so this
holds for new records too (radar test
`test_a_ship_without_a_lifecycle_state_keeps_its_written_value`; riverflow's
`_compute_front_office_workflow_id` uses the same pattern). The screens show the
field read-only; about 300 radar test lines kept working unchanged.

### Avoid write() and create() Overrides

Prefer declarative stored computes with `@api.depends(...)` over imperative `create()`, `write()`, or `unlink()` triggers whenever possible:

```python
# Avoid: Overriding write
def write(self, vals):
    res = super().write(vals)
    if 'state' in vals:
        self._update_related_records()  # Side effect
    return res

# Better: Computed field triggered by dependency
related_state = fields.Selection(
    compute='_compute_related_state',
    store=True,
)

@api.depends('state')
def _compute_related_state(self):
    for record in self:
        record.related_state = self._determine_related_state()
```

When a wide foreign key would fan out across too many unrelated rows (for example `riverflow.service.site_id` spans tens of thousands of closed log-entry services while only a handful of open ship coordination services need to react), introduce a **sparse stored computed FK** (`index="btree_not_null"`, populated only for the narrow active subset — such as `coordination_site_id` on open ship coordination services or `partner_id` on `res.partner` services) paired with a plain inverse `One2many` dependency handle (not shown in views, no domain). That keeps the dependency graph 100% declarative across `create`, `write`, archive, and `unlink` with bounded fan-out and zero imperative refresh hooks (Ries, 08-Dec-2026).

### Stored FK computes: guard the assignment, never the reader

When a stored Many2one (`store=True`, usually `ondelete="cascade"`) is
assigned from `res_id` / a related browse, a missing comodel row is **not**
an empty subject. `browse(missing_id)` is truthy; reading a field on it
raises `MissingError`.

The `.exists()` belongs on the compute that **assigns** the stored FK, and
only there. `_compute_log_entry_id` on `riverflow.service` resolves
`res_id` through one batched `exists()`, so a missing row becomes
`log_entry_id = False` and a dangling id never reaches the database.

Do **not** move that guard downstream into a reader such as
`_compute_employee_id_site_id`. A guard there would let the assignment
write the dangling id anyway, and flush would then raise
`ForeignKeyViolation` — a worse error, at a later moment, further from the
cause. A reader that walks an already-guarded FK needs no guard of its own.

A plain `res_id` with no FK behind it (the `hr.employee` and
`crewradar.site` subjects) has no cascade to protect it, so the deleted
record really does leave a live row pointing nowhere. There the reader
guards, and there the miss is genuinely tolerated.

A **search** path tolerates a miss for a different reason and needs no
guard at all (see `_find_plan_item_for_clone`): a search returns what
exists, so it can only come back empty.

Tests should still use a real `res_id`. An invented `999999` is a caller
bug even where the guard now absorbs it. One such id in
`test_clone_hook_copies_group_and_auto_links` was fixed twice, in opposite
ways, on branches that did not see each other: `0e6cb9b2` guarded the
model, `44d61bc5` fixed the caller and added a test forbidding the guard,
and the merge kept both. See [Testing Guidelines](testing-guidelines.md).

### Computed-stored target vs side-effect compute

When you need a derived value (`res_id`, `res_model`, `state`, etc.) to be
eagerly maintained as dependencies change, **make the target field itself
computed-stored** — don't add a separate trigger field whose compute writes
the target as a side effect.

```python
# Anti-pattern: a trigger field that writes its real target as a side effect.
# Looks innocuous, but populating the trigger on upgrade runs the side-effect
# write for every row, and each write triggers the cascade through write()
# overrides recursively. On a 100k-row table this can take minutes.
res_id_computed = fields.Integer(
    compute="_compute_res_id_computed",
    store=True,   # forces populate on column add
    recursive=True,
)

@api.depends("parent_id.res_id")
def _compute_res_id_computed(self):
    for service in self:
        service.res_id_computed = service.root_id.res_id
        if service.id != service.root_id.id:
            service.res_id = service.parent_id.res_id      # side effect
            service.res_model = service.parent_id.res_model

# Pattern: make res_id / res_model themselves computed-stored, writable via
# readonly=False (NOT a no-op inverse), so direct writes still work (wizards,
# migrations, tests).
res_id = fields.Integer(
    required=True,
    compute="_compute_subject",
    store=True,
    readonly=False,        # writable: direct assignments land on the row
    recursive=True,
    precompute=True,       # compute runs before INSERT so required check passes
    # NB: deliberately NO literal default= -- see "precompute vs default" below
)
res_model = fields.Char(
    compute="_compute_subject",
    store=True,
    readonly=False,
    recursive=True,
    precompute=True,
)

@api.depends("subject_from", "parent_id.res_id", "parent_id.res_model")
def _compute_subject(self):
    for service in self:
        if service.subject_from == "inherit" and service.parent_id:
            service.res_id = service.parent_id.res_id
            service.res_model = service.parent_id.res_model
        elif service.subject_from == "self":
            pass  # preserve manual value
```

**Writable without an inverse**: `readonly=False` on a stored compute makes it
writable directly — no `inverse=` method needed. A direct write lands on the
column; on the next recompute the `'self'` branch (or a `parent_id` guard)
leaves it alone so it sticks. A *no-op* `inverse=` was tried first and is
worse: during `precompute` the inverse swallows the compute's own assignment
and the value is lost.

**precompute vs `default=` collision (subtle, cost us hours)**: do **not** give
a `precompute=True` field a literal `default=`. `BaseModel._add_missing_default_values`
runs *before* `_add_precomputed_values`, so a literal default makes the field
"already present in vals" and the precompute loop **skips it** — the cascade
silently no-ops. Symptom: one field of a multi-field compute populates and the
other (the one with the default) stays at its default. Drop the literal default
and let precompute own the initial value (it falls back to the column default,
e.g. `0` for Integer, when the compute leaves it unset).

**Why this is faster on upgrade**: column-add populates each row once via
Odoo's batched recompute path; the write() cascade is not re-entered, and
deeper levels are reached via the dependency on `parent_id.res_id`, not by
re-firing `write()`.

**Why this is cleaner at runtime**: `@api.depends('parent_id.res_id', …)`
becomes the single source of truth for the cascade. There is no parallel
imperative path (no `_cascade_*_to_children()` helper, no `if vals.get('res_id')`
branch in `write()`, no `_retrigger_*()` hook on a related model).

Real-world reference: `riverflow.service.res_id` / `res_model` driven by
`_compute_subject` keyed off `subject_from`. See
[Riverflow — Subject Cascade and `subject_from`](../../riverflow/references/services-deadlines-and-cascades.md#subject-cascade-and-subject_from).

### Deferring an expensive stored compute during bulk migration

When a stored compute does heavy per-record work (a sibling SQL scan, a tree
rebuild) and a migration re-writes hundreds of records in a loop, each write
re-fires the compute on overlapping record sets — an N+1 storm that dominates
the upgrade. A **context-flag guard** lets the migration skip the per-write
rebuild and do one batched rebuild at the end.

```python
# On the model: opt-in deferral guard at the TOP of the compute.
def _compute_display_order(self):
    if any(isinstance(r.id, api.NewId) for r in self):
        return
    if self.env.context.get("defer_display_order"):
        # PRESERVE the stored value, do NOT bare-return: this is a stored field,
        # so a bare return flushes NULL. compute_value() has already cleared
        # these records from `tocompute` and protects the field, so reading the
        # old value is safe (no recursion) and assigning it marks the field
        # computed -- a flush inside the deferred scope then converges.
        for rec in self:
            rec.display_order = rec.display_order
        return
    ...  # expensive sibling scan + tree rebuild

# The end-of-migration rebuild (flag-free env): route through the normal
# recompute machinery so it actually rebuilds.
def _rebuild_display_order(env):
    recs = env["riverflow.service"].search([...])
    env.add_to_compute(recs._fields["display_order"], recs)
    env.flush_all()

# In the migration: defer the loop, rebuild once.
denv = env(context=dict(env.context, defer_display_order=True))
for root in roots.with_context(defer_display_order=True):
    root.write({...})
_rebuild_display_order(env)
```

Three pitfalls that cost real debugging time:

- **Do NOT `add_to_compute` in the guard.** `Field.compute_value` removes the
  records from `tocompute` *before* calling the compute (and protects the
  field). Re-adding them inside the guard means any flush inside the deferred
  scope (e.g. a `flush_model()` in an index-build helper) drives
  `Environment._recompute_all` to its `MAX_FIXPOINT_ITERATIONS` cap (`Too many
  iterations for recomputing fields!`) and leaves the field uncomputed.
  Self-assigning the current value converges instead.
- **The end rebuild needs `add_to_compute` + `flush_all` on a flag-free env.**
  The self-assign guard clears the records from `tocompute`, so the natural
  end-of-load flush will NOT recompute them — you must explicitly re-queue and
  flush. Going through `add_to_compute`/`flush_all` (not a direct
  `_compute_*()` call) routes back through `compute_value`, which clears
  `tocompute` before computing, so it does the real rebuild exactly once.
- **Cache-warmth makes it all-or-nothing across a consecutive migration chain.**
  The first deferred rebuild is *cold* and pays the full one-time recompute;
  later deferred migrations reuse that warm cache and are cheap. Deferring only
  *some* migrations (e.g. 5.2/5.5 but not 5.1) sends the first deferred rebuild
  cold and is *slower* than not deferring. Defer the whole consecutive run.

**What it does and does not buy.** Deferral removes the *redundant repeated*
recomputes across the migration chain (measured: ~9% fewer queries,
deterministic, on the WP V2 4.23→5.20 upgrade). It does **not** make the one
unavoidable rebuild cheaper — if the migration genuinely changes group
membership for N trees, those N trees must be rebuilt once regardless, and that
cold rebuild is the floor. A bigger win requires making the compute itself
cheaper (bulk-load its sort keys instead of per-node ORM reads). Real-world
reference: `riverflow.service._compute_display_order` + the `defer_display_order`
flag; `crewradar_cuneus_sign.hooks._rebuild_wp_display_order`; WP migrations
19.0.5.1 / 5.2 / 5.5.

### Recursive stored compute that READS its own field → RecursionError

A `recursive=True` stored compute must **never read its own field via the ORM
getter on a record whose recompute is still pending**. Recursive fields are
recomputed **one record at a time** (`Field.recompute` → `recursive_compute`,
odoo/orm/fields.py). Reading a still-pending sibling re-enters the compute for
*that* sibling, which walks its tree and reads the next pending record — nesting
~10 Python frames per dirty record. When a single change dirties a whole tree at
once, the DFS blows Python's 1000-frame limit.

```python
# Anti-pattern: display_order is recursive=True (its deps root_name/deadline
# self-reference via root_id). This write-avoidance read re-enters the compute
# for every dirty sibling.
def assign_sequence(service_id, ...):
    service = service_dict[service_id]
    if service.display_order != display_order:   # READ on a pending sibling → recompute → recurse
        service.display_order = display_order

# Fix: guard the read. When the record is still pending, assign WITHOUT reading.
order_field = self._fields["display_order"]
...
def assign_sequence(service_id, ...):
    service = service_dict[service_id]
    if self.env.is_to_compute(order_field, service) or service.display_order != display_order:
        service.display_order = display_order
```

Why the guarded assign is safe and converges (verified against odoo/orm):

- `env.is_to_compute(field, rec)` (environments.py) is True exactly for records
  still queued in `tocompute` — i.e. the ones whose read would re-enter.
- Assigning a stored compute goes `Field.__set__` → `Field.write`, which calls
  `env.remove_to_compute(self, records)` **first** (fields.py) and **never
  triggers the getter**. So the assign both avoids the re-entrant read and clears
  the pending computation.
- Records in the batch currently being computed are **not** pending —
  `Field.compute_value` removes `self` from `tocompute` before invoking the
  compute — so they take the cheap read-and-compare path (their read is a plain
  cache/DB fetch, no recursion).

**Cost of the guard**: a pending record has no cache value, so the assign marks
it dirty even when the DB value is unchanged → one redundant `UPDATE` per record
in a whole-tree-dirty flush. Acceptable — that exact path previously *crashed*.
This is the targeted form of "bulk-load the sort keys instead of per-node ORM
reads" flagged in the deferral subsection above: it removes only the read of the
field *being computed*; the bounded sort-key reads (`deadline`, `daily_prio`,
`name`) recurse only by parent-chain depth and are left alone.

**How it surfaces (production trigger, not just theory)**: editing
`planned_end_date` on a `crewradar.log.entry` cascaded down the whole attached
service tree (entry deadline → root deadline → child `project_deadline` →
`deadline` → `display_order`), leaving every service's `display_order` pending at
once. A later `riverflow.service.search()` inside `auto_add_services` flushed the
model → per-record recompute → `RecursionError` on trees of ~100+ services.
Real-world reference: `riverflow.service._compute_display_order`; regression test
`riverflow/tests/test_service_tree.py::test_display_order_large_tree_no_recursion_error`
(builds a 150-child tree, dirties it via a root deadline change, reads a child).

### Deep o2m dependencies on a stored compute fan out to mass recompute

A computed-stored field is the right tool for a cascade keyed on *scalar* or
*immediate-parent* dependencies. It is the **wrong** tool when the reactivity
needs a deep one2many path on a large table.

```python
# Anti-pattern: res_id/res_model are stored, and this dep makes EVERY service
# whose parent-employee owns a touched log entry recompute-and-write whenever
# any of those log entries change. During an upgrade that fans out to ~20k
# recomputes (3+ min) because each recompute also walks the whole o2m.
@api.depends(
    "parent_id.employee_id.log_entry_ids.start_date",
    "parent_id.employee_id.log_entry_ids.end_date",
    "parent_id.employee_id.log_entry_ids.work_status",
    "parent_id.employee_id.log_entry_ids.active",
)
def _compute_subject(self):
    ...
```

On the **old non-stored mirror field** these same deep deps were cheap (a
non-stored compute only invalidates cache, never writes). Promoting the target
to stored turns every dep change into a write — the cost the mirror field was
quietly avoiding.

**Fix — invert the reactivity to a scoped trigger on the related model.** Keep
only the cheap deps on the compute (`parent_id.employee_id`,
`parent_id.supply_actual_date`). Put the o2m reactivity on the *log entry* side,
where it can be scoped to the handful of affected records:

```python
# On crewradar.log.entry:
@api.depends("start_date", "end_date", "work_status", "active", "employee_id")
def _compute_most_fitting_marker_trigger(self):
    for entry in self:
        entry.most_fitting_marker_trigger = bool(entry.employee_id)  # dummy host value
    if not self.env.registry.loaded:
        return                       # no-op during module load/upgrade -> fast -u
    if any(isinstance(r.id, NewId) for r in self):
        return
    markers = self.env["riverflow.service"].search([
        ("subject_from", "=", "most_fitting_log_entry"),
        ("parent_id.employee_id", "in", self.employee_id.ids),
    ])
    if markers:
        # Re-resolve synchronously: the marker runs a fresh ORM search, so a
        # deferred env.add_to_compute risks resolving before THIS entry's
        # fields are visible to that search.
        markers.invalidate_recordset(["res_id", "res_model"])
        markers._compute_subject()
```

**Trade-off**: the trigger is a stored compute, so it fires on *flush* — i.e.
at the request/commit boundary, not necessarily the same in-Python statement.
That is correct for production (the next request sees the update); tests that
assert same-transaction reactivity must call `env.flush_all()` to simulate the
boundary. The `registry.loaded` guard is what keeps the upgrade fast — it makes
the trigger a no-op during module load, when live data is already consistent.

Real-world reference: `crewradar.log.entry._compute_most_fitting_marker_trigger`
re-resolves `most_fitting_log_entry` marker services (e.g. the AB Appointment
under a Work Permit). This kept `-u` at ~27s instead of 3+ min on a ~100k-row
service table.

### A dependency path needs a reverse field at every hop, or the ORM searches

When a field changes, the ORM walks every `@api.depends` path back to the
records that must recompute. At each many2one hop it reads the reverse one2many
from the cache when one exists. When none exists, it runs
`search([(hop, "in", ids)])` — once per change, with a flush, and without an
index this reads the whole table. A non-stored related many2one never has a
usable reverse, so `"supply_order_service_id.deadline"` (related to
`supply_leg_id.service_id`) searched once per changed service.

- Depend on the stored path the related field stands for:
  `"supply_leg_id.service_id.deadline"`. The trigger then follows `leg_ids` and
  stops at once for a record without legs.
- Give a hot many2one a reverse one2many, even when nothing reads it
  (`riverflow.service.leg.supply_service_ids`). The ORM keeps its cache in step
  on every write of the many2one, also inside a compute.

- Never let a dependency path cross a **computed** one2many backwards. In
  `"credential_plan_item_ids.slot_id.blocked_by_dependency_id"` the hop
  `slot_id` has the reverse `rivercreds.plan.slot.item_ids`, a stored compute.
  When the row's flag is marked, the ORM reads `row.item_ids` to find the
  entries, and a pending compute runs right there, inside the write that
  marked it. Depend on a path with a plain reverse field instead
  (`"credential_plan_slot_ids.blocked_by_dependency_id"`), even when it
  triggers on a few more records. In one planning save this cut 3,183 row
  computes to 200 and 10.5 s to 2.9 s.

Find these with a patched `BaseModel.search` that counts calls whose caller
frame is `_modified_triggers`, keyed on `(model, domain field)`. For an
expensive compute that runs too often, wrap it and walk the frames up to
`_modified_triggers`: its locals `self`, `invf`, `tree.root` and `subtree`
name the field the walk reads and the dependency behind it. The planning
save of 10 log entries had 2,899 + 536 such searches (8.9 s of 24 s) on
9-Oct-2026: crewradar-development `references/planning-save-performance.md`.
