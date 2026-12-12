---
name: odoo-compute-side-effects-and-wizards
description: "Odoo 19 side-effect computes, tombstone retirement instead of unlink, wizard One2many computes, onchange cascades, and deferring stored computes."
sync_to_knowledge: false
---

# Compute Side Effects and Wizard Patterns

Patterns for side-effecting computes, tombstone retirement instead of `unlink()`, editable wizard One2many computes, `default_get` idempotency, onchange cascades, and deferring expensive stored computes.

Part of [Odoo Development](../SKILL.md). For core `@api.depends`, stored compute, and recompute fan-out patterns, see [Compute Method Patterns](compute-patterns.md).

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

### `default_get` Must Be Side-Effect-Free (Idempotent or Deferred)

The web client may invoke a wizard's `default_get` **several times in a single open** — observed as 8 record-creates in one transaction on one wizard open (the onchange protocol re-evaluates defaults). So any code that **creates a persistent record inside `default_get`** (or a method it calls) multiplies that record per open, leaving orphans.

**Rules**:

- Prefer to defer persistent side effects to the action method (the button handler), not `default_get`.
- If a record must exist at open time (e.g. to preview an `ir.attachment` in the form — see the round-trip note below), make the create **idempotent**: search for an existing matching record (e.g. by content `checksum` + `create_uid`) and reuse it instead of creating a new one. Within one open, the later `default_get` passes find the first pass's record (writes are flushed before a `search`), so exactly one results.
- Do not bind such a draft to the *target business record* until the action fires — bind it to the wizard model (`res_model=self._name`, `res_id=0`) so an abandoned wizard leaves nothing on the business record; rebind on the action.

Real example: `crewradar_sign` email sender "Generate-and-Email" — `_get_or_create_draft_attachment` (checksum-idempotent, wizard-bound `res_id=0`) on open, rebound to the service in `_send_email`. Pre-fix it created a service-bound attachment in `default_get` and left 8 orphan PDFs per open.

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
