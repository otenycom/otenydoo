---
name: odoo-python-and-orm-patterns
description: Python idioms, Odoo 19 ORM patterns, active_test handling, Command syntax, context propagation, res.partner/res.users rules, extendability, and safe uninstall guards.
---

# Python and ORM Patterns

Part of [Odoo Development](../SKILL.md). Covers Python idioms, ORM queries and flushes, `active` handling, `Command` syntax, context propagation, `res.partner`/`res.users` rules, and module uninstall guards.

## Python Idioms

### Dictionary Operations

```python
# Creation with values (good)
my_dict = {'foo': 3, 'bar': 4}

# Update dict (good)
my_dict.update(foo=3, bar=4, baz=5)
my_dict = dict(my_dict, **my_dict2)

# Avoid sequential assignments
my_dict['foo'] = 3  # ok for single
my_dict['bar'] = 4  # avoid multiple like this
my_dict['baz'] = 5
```

### Collections and Iteration

```python
# Collections are booleans - use directly
if some_collection:  # good
    ...
if len(some_collection):  # avoid
    ...

# Iterate on dict directly
for key in my_dict:  # good
    ...
for key in my_dict.keys():  # avoid (creates temp list)
    ...

# Access key-value pairs
for key, value in my_dict.items():
    ...

# Use dict.setdefault
values = {}
for element in iterable:
    values.setdefault(element, []).append(other_value)
```

### List Comprehensions

```python
# Use list comprehensions (good)
cube = [(i['id'], i['name']) for i in res]

# Avoid manual appending
cube = []
for i in res:
    cube.append((i['id'], i['name']))  # avoid
```

### Know Your Builtins

```python
# dict.get() returns None by default
value = my_dict.get('key')  # good
value = my_dict.get('key', None)  # redundant

# Different meanings - choose correctly
if 'key' in my_dict:  # checks key existence
if my_dict.get('key'):  # checks key exists AND value is truthy
```

### Multiple Return Points

Multiple returns are OK when they make code simpler:

```python
# Good: clear early return
def axes(self, axis):
    if isinstance(axis, list):
        return list(axis)
    return [axis]
```

## ORM Patterns

### Property Assignment vs write()

Prefer direct property assignment for single field updates:

```python
# Good: Direct assignment
order.partner_id = new_partner
order.state = 'confirmed'

# Avoid: write() for single fields
order.write({'partner_id': new_partner.id})
order.write({'state': 'confirmed'})
```

Use `write()` only when updating multiple fields atomically or when working with recordsets.

### Avoiding Database Flushes

The ORM handles caching and flushing automatically. Avoid patterns that require explicit flushes:

```python
# Good: Navigate through recordset relations
employee = self.env['hr.employee'].browse(employee_id)
entries = employee.log_entry_ids.filtered(lambda e: e.active and e.work_status == 'work')

# Avoid: search() when you already have the relation
employee = self.env['hr.employee'].browse(employee_id)
entries = self.env['crewradar.log.entry'].search([
    ('employee_id', '=', employee.id),
    ('work_status', '=', 'work'),
])  # This may miss unflushed records
```

### XML-ID Lookups and `@tools.ormcache` in Hot Paths

- **Use `_xmlid_to_res_id` in hot loops, defaults, and `write()` hooks**: `self.env.ref(xmlid)` runs a `SELECT` existence check against the target table on every call. When only the record ID is needed (e.g. comparing `record.state_id.id`), call `self.env["ir.model.data"]._xmlid_to_res_id(xmlid, raise_if_not_found=False)` — it hits Odoo's `@ormcache` with zero SQL.
- **Cache low-churn config lookups with `@api.model @tools.ormcache(...)`**: return only immutable primitives (`tuple`, `frozenset`, `int`, `str`) and never capture `self`, `env`, or any recordset in cached values or closures. Always override `create()`, `write()`, and `unlink()` on every model the cached lookup reads to call `self.env.registry.clear_cache()` (e.g. `riverflow.auto.add.service` and `riverflow.named.domain`).

### Using filtered() and sorted()

Navigate recordsets without additional database queries:

```python
# Filter active entries with specific status
work_entries = employee.log_entry_ids.filtered(
    lambda e: e.active and e.work_status == 'work'
)

# Sort by date
sorted_entries = entries.sorted('start_date')

# Reverse sort
recent_first = entries.sorted('start_date', reverse=True)

# Multiple sort keys
sorted_entries = entries.sorted(lambda e: (e.start_date, e.employee_id.name))
```

### A related field through a One2many reads the first record in cache order

`related="contract_ids.start_date"` gives the value of the first record of the
One2many as the cache holds it. After a `create` in the same transaction the
new record is appended to the cached list; the list is not sorted again by the
comodel's `_order`. So "the latest contract" through a related field is the
oldest one until the cache is reloaded (found 17-Oct-2026: a contract created
in a test kept the employee's related start date on the older contract). When
the field means "the latest" or "the first by some order", compute it and pick
the record explicitly:

```python
@api.depends("contract_ids.start_date", "contract_ids.end_date")
def _compute_latest_contract_dates(self):
    for employee in self:
        latest = employee.contract_ids.sorted(
            lambda c: (c.start_date or date.min, c.id), reverse=True
        )[:1]
        employee.contract_start_date = latest.start_date
        employee.contract_end_date = latest.end_date
```

### "Is under" in a hierarchy: compare the `parent_path` prefix, never search it as text

`parent_path` holds the ids from the top down, each followed by a slash
(`"68/33/"`). A record sits under `root` when its path **starts with** the
root's path. A text search for `f"{root.id}/"` also matches a record whose own
id ends in the root's id: root 33 matches article 133 (`"133/"`). Such a fault
shows up only when the id sequence reaches that number, so a test fails by
chance (crewradar_wilma knowledge banner, found by the deploy test gate on
9-Oct-2026).

```python
# Right: the prefix of the path
under_root = record.parent_path.startswith(root.parent_path)
# Wrong: "33/" in "133/" is True
under_root = f"{root.id}/" in record.parent_path
```

In a search, `("id", "child_of", root.id)` does the same and is the safer choice.

### Several extensions of one model in one module: the one loaded last runs first

When two files of one module both `_inherit` the same model and override the same method, the class that `models/__init__.py` imports **last** is the first one in the MRO (`odoo/orm/model_classes.py`). Its `super()` call runs the other override. So when override B must see what override A wrote, import B's file after A's and write a comment there, as nothing else shows that the order matters.

Example (crewradar 19.0.11.1): `crewradar_log_entry_vacation` and `crewradar_log_entry_airfare` both extend `crewradar.log.entry._compute_check_result_ids_impl`. The vacation override rebuilds the vacation scheme segments; the airfare chain reads them. With the airfare file imported first, the chain ran before the segments were rebuilt. The airfare import now comes after the vacation import, and the airfare override calls `super()` before its chain.

### Overriding an `@api.constrains` method: repeat the decorator

An override of a constraint method **must repeat `@api.constrains` with the full field list** of the base method. Odoo 19 builds `_constraint_methods` from the final class attribute only (`odoo/orm/models.py` `_constraint_methods`: `getmembers(cls, ...)` keeps a member only if it has `_constrains`). An undecorated override therefore hides the base constraint for **every** record of the model, not only for the records the override meant to relax — and nothing warns.

`@api.depends` behaves differently: `Field.get_depends` walks the whole MRO (`resolve_mro(model, self.compute, ...)`, `odoo/orm/fields.py`) and merges the `_depends` of every override. So an undecorated **compute** override is safe, and that difference is why the trap is easy to miss.

```python
# WRONG: the base check disappears for every credential type
def _check_number(self):
    super(Credential, self.filtered(lambda c: not c._is_relaxed()))._check_number()

# RIGHT: same field list as the base method
@api.constrains("number", "credential_type_id", "application_date", "application_appointment_date")
def _check_number(self):
    super(Credential, self.filtered(lambda c: not c._is_relaxed()))._check_number()
```

Guard it with a test in the module that owns the base constraint: assert the method name is in `env[model]._constraint_methods` and compare its `_constrains` set. The test database installs every module, so the guard also catches an override in a module that sits higher in the tree. Real case: a client module overrode three `rivercreds.credential` checks without the decorator; for five months no credential of any type was checked for a number, expiry date or issuing country (the consuming business's skill bundle has the full record).

### A unique index with a readable refusal: check before the write

A `models.UniqueIndex` (or `models.Constraint`) holds a rule for every write, also SQL, a
migration and two users at the same time, but its message is fixed: it cannot name the other
record. A Python check that names it must run **before** the database sees the value, in
`create()` and `write()`, with the values the record will have. An `@api.constrains` method is
too late when it searches: `search()` flushes the pending writes of the fields in its domain, the
`INSERT`/`UPDATE` reaches PostgreSQL, and the index raises `UniqueViolation` with its fixed text
before the check can raise its own. Keep both: the pre-check for the text, the index for the
guarantee.

A new partial unique index on a table whose rows still break it: Odoo logs `could not create
unique index ... is duplicated` (INFO, `odoo.schema`) when it updates the tables, and tries again
in `finalize_constraints`, after the `end-migrate` scripts. So an end-migrate that repairs the
rows lets the index come in the same upgrade; a release check confirms it in `pg_indexes`, because
a failure there is only a warning and the upgrade does not stop. Example: radar
`crewradar.site._eni_one_current_ship_version` and migration `crewradar/19.0.13.16`
(23-Nov-2026). An end-migrate that repairs named records rests on the data of its analysis: a row
that users write on production after it breaks the index again. So repeat the release check on the
newest production backup before the merge and the deploy. On 27-Nov-2026 the backup of 25-Nov-2026
had a new duplicate ENI that the analysis of 23-Nov-2026 could not see, and the migration got one
more record.

### An `_order` needs a unique tie-breaker, and a queue loop sets its own order

An `_order` on a field that is not unique (`create_date`, `date`, `sequence`, `name`) leaves the
order of equal rows to PostgreSQL, and that order changes with the plan, a `LIMIT` (a bounded
heap sort is not stable) and the load. Records that one transaction creates share their
`create_date`, so `_order = "create_date desc"` alone puts them in any order. End every `_order`
with `id` (`"create_date desc, id desc"`).

A loop that consumes a queue (a cron that takes the next batch, a deadline loop) sets its own
`order=` on the `search`, because the queue's order is a rule of the process and the model's
`_order` is a choice for the list view. Take the oldest first (`order="id"`) unless the process
says otherwise, so an old row never waits behind new ones when the batch has a `limit`.

Found in radar (rivercreds `rivercreds.document.import.job`, 17-Oct-2026): the cron loops used
`_order = "create_date desc"`, so a deadline test that expects the first job to be imported
failed at random under the parallel test gate; the loops now search with `order="id"`.

## Active Field Handling

### The active_test Context Problem

Odoo's `active_test` context flag controls whether archived records are included:

- `active_test=True` (default): Only active records returned
- `active_test=False`: All records returned (Odoo UI sets this on certain writes)

This can cause inconsistent behavior in compute methods.

### Solution: Explicit Active Checks

Always check the `active` field explicitly:

```python
@api.depends('employee_id', 'employee_id.log_entry_ids')
def _compute_work_entries(self):
    for record in self:
        # Explicit active check - consistent regardless of context
        work_entries = record.employee_id.log_entry_ids.filtered(
            lambda e: e.active and e.work_status == 'work'
        )
        record.work_entry_count = len(work_entries)
```

### Archiving Does Not Fire Bare One2many Depends

Explicit active checks in the compute body are only half the rule — the
**trigger side** needs `active` too. Writing `active` on a related record does
not change One2many membership (archive only filters *reads*), so a compute
that depends on `parent.child_ids` / `parent.child_ids.some_field` is never
re-triggered when a child is archived or unarchived. The stored result goes
stale until an unrelated dependency happens to change.

```python
# Bad: recomputes on create/unlink/number edits — but NOT on archive
@api.depends("credential_ids", "credential_ids.number", "credential_ids.expiry_date")

# Good: archive/unarchive re-fires the compute
@api.depends(
    "credential_ids",
    "credential_ids.number",
    "credential_ids.expiry_date",
    "credential_ids.active",
)
```

Rule of thumb: whenever the compute's *outcome* depends on which related
records are active (an explicit `c.active` filter in the body is the tell),
the depends list must carry the matching `<path>.active` entry. Real case:
`_compute_passport_details` on `hr.employee` (the passport of record) feeds
the credential consistency passport-number check — without
`credential_ids.active`, archiving an employee's passport left stale mismatch
rows on their permits indefinitely.

### Models Requiring Active Checks

These models in the workspace have `active` fields:

| Model | Module |
|-------|--------|
| `crewradar.log.entry` | crewradar |
| `crewradar.site` | crewradar |
| `rivercreds.credential` | rivercreds |
| `riverflow.auto.add.service` | riverflow |
| `riverflow.service` | riverflow |
| `riverflow.state.record` | riverflow |
| `riverflow.state` | riverflow |
| `riverflow.transition.action` | riverflow |
| `riverflow.transition` | riverflow |
| `riverflow.workflow` | riverflow |

### Prefer FK Field Comparison over One2many Containment

When excluding a record's own related records from a filtered set, prefer a direct FK field comparison over One2many containment (`in` / `not in` on a recordset traversal). One2many traversals are sensitive to the ambient `active_test` context, which can vary between callers (e.g., wizard `default_get` vs `@api.depends` compute triggered by a UI write). This makes `record not in parent.child_ids` return inconsistent results depending on context.

```python
# Bad: One2many containment — context-sensitive
own_creds = service.credential_ids
filtered = all_creds.filtered(lambda c: c.active and c not in own_creds)
# own_creds may include or exclude archived records depending on
# the ambient active_test flag, making the `not in` check unreliable.

# Good: direct FK comparison — context-independent
filtered = all_creds.filtered(lambda c: c.active and c.service_id != service)
# The FK field is a simple relational read, not affected by active_test.
```

When the One2many traversal is still needed for other purposes, stabilize it with `with_context(active_test=False)` and let the explicit `c.active` check in the lambda do the real filtering:

```python
# Stabilize One2many traversal, then filter explicitly
creds = employee.with_context(active_test=False).credential_ids.filtered(
    lambda c: c.active and c.credential_type_id == some_type
)
```

**Real-world example**: The A1 overlap detection in `_get_submitted_a1_credentials()` was bitten by this when a restarted service's own A1 Certificate appeared as a false overlap. The non-stored `a1_application_json` computed field ran in different ORM environments with different `active_test` flags (wizard `default_get` vs compute triggered by a state write), causing `c not in service.credential_ids` to behave differently. Fixed by replacing with `c.service_id != exclude_service`. Full case documented in the consuming business's own skill bundle.

## Command Syntax for Relational Fields

### One2many and Many2many Operations

```python
from odoo.fields import Command

# CREATE (0): Create new record and link
record.line_ids = [Command.create({
    'name': 'New Line',
    'amount': 100.0,
})]

# UPDATE (1): Update existing linked record
record.line_ids = [Command.update(line_id, {
    'amount': 150.0,
})]

# DELETE (2): Delete record from database
record.line_ids = [Command.delete(line_id)]

# UNLINK (3): Remove link without deleting
record.line_ids = [Command.unlink(line_id)]

# LINK (4): Link existing record
record.line_ids = [Command.link(existing_line_id)]

# CLEAR (5): Remove all links
record.line_ids = [Command.clear()]

# SET (6): Replace all links with new set
record.line_ids = [Command.set([line1_id, line2_id])]
```

### Combining Commands

```python
# Multiple operations in one assignment
record.line_ids = [
    Command.create({'name': 'New'}),
    Command.update(line1_id, {'amount': 200}),
    Command.delete(line2_id),
]
```

## Context Propagation

The context is a `frozendict` - use `with_context` to modify:

```python
# Replace entire context
records.with_context(new_context).do_stuff()

# Add/override context values
records.with_context(**additional_context).do_other_stuff()
records.with_context(lang='en_US', active_test=False).search([])
```

**Warning**: Context keys propagate automatically and can have side effects:

```python
# default_my_field sets default for ALL models with 'my_field' during create
# Use prefixed keys to isolate: mail_create_nosubscribe, mail_notrack, etc.
```

### Transition Mixin Context Leak

The riverflow transition mixin (`riverflow_transition_mixin.py` lines 35-39) copies ALL fields from the entity being transitioned as `default_*` context keys when opening the transition wizard. This is necessary for the wizard to pre-populate fields like `res_id`, `res_model`, `name` etc. However, it also leaks ALL other entity fields into the context — including boolean flags, One2many relations, monetary amounts, tags, and Reference fields.

**The danger**: When code in the wizard's `action_save` call chain creates NEW records (e.g., `_create_deferred_children` creating child services, credential wizard creating credentials), fields absent from the explicit `create(vals)` dict pick up values from the leaked `default_*` context. This causes:

- One2many fields: ORM reassigns parent's related records to the new child (steals records)
- Boolean flags: Children inherit parent-specific flags (e.g., `is_service_with_journey`)
- Monetary/price fields: Children get parent's values instead of template defaults
- Reference fields: Crash during `_set_resource_ref` (AttributeError on the resolved record)

**Clean context pattern** (used in `_create_deferred_children`): Strip all `default_*` keys and explicitly pass only the needed defaults:

```python
# Build a clean context — children get values from the template only.
# Only pass the 2 defaults that _create_service_member_from_template reads:
clean_ctx = {k: v for k, v in self.env.context.items()
             if not k.startswith("default_")}
clean_ctx["default_res_model"] = self.res_model
clean_ctx["default_res_id"] = self.res_id
Service = self.env["riverflow.service"].with_context(clean_ctx)
new_child = Service._create_service_member_from_template(child_template, self.id)
```

**Testing**: Tests that fire transitions via wizard must call `_prepare_transition_action()` on the entity to get the full mixin context, then create the wizard with that context. A minimal `{transition_id, active_ids}` context does not reproduce context-leak bugs. See `TestDeferredChildrenContextIsolation` in `riverflow/tests/test_deferred_children.py`.

**Bots over `/json/2/`**: Odoo refuses underscore method names on that pipe. The public twin is `prepare_transition_action()` on `riverflow.transition.mixin` (19.0.1.1237+). The defaults loop reads `ir.model` as **sudo**; wizard verbs still run as the seam user.

**Mixin narrowing (implemented)**: The transition mixin now resolves the wizard model first and only includes `default_*` keys for fields the wizard declares. The `getattr` loop still touches ALL entity fields — this is required because reading stored computed fields triggers their compute (the state_record tracker depends on this). Only the output (which defaults go into context) is filtered, not the input (which fields are accessed). Both fixes (mixin narrowing + `_create_deferred_children` clean context) are defense-in-depth.

### Suppression flags on stored-compute side effects: consumed, not deferred

A common pattern puts reactive side effects inside a stored compute (e.g. `hr.employee.credential_auto_add_trigger` runs auto-add/auto-complete when credentials change) and silences them during a wizard save with a context flag:

```python
def _compute_credential_auto_add_trigger(self):
    if not self.env.context.get("skip_credential_auto_add_trigger"):
        self._auto_complete_holder_credential_services()
        self.env["riverflow.auto.add.service"].auto_add_services(self)
    ...
```

**The trap**: a stored compute recomputes **once per dependency change**, in the same transaction, under whatever context is active at flush time. If the suppressed workflow **itself causes the triggering change** (the credential wizard creates the very credential the trigger watches), the one recompute that would ever fire the side effect runs with the flag set — and is then *spent*. The stored value is up to date; nothing recomputes it later. The flag does not defer the side effect, it silently swallows it.

**Rule**: whenever a flow runs under such a suppression flag *and* mutates the compute's dependencies, it must **explicitly re-run the suppressed work at the end** of the flow (after its own state writes are flushed, so guards see the final state). Do not rely on "the trigger will fire" — it already did.

**Reference case**: the Upload Permit close silently dropped employees off the work-permit radar until the wizard's `create_related_records` re-ran `auto_add_services` explicitly on every end-state close. Full incident record in the consuming business's own skill bundle.

**Corollary**: an invariant that matters ("always exactly one open service") needs an *enforcer* at every path that can break it. A check result that only detects the violation ("should self-heal; investigate if this persists") is a safety net, not a repair — its message must not promise healing that no code performs.

## Commercial Fields on res.partner (company → contact sync)

A field that describes the **commercial entity** rather than the address record
must be declared in `_commercial_fields()`, never synced by a `create()` or
`write()` override. Odoo already uses this seam for `vat`; `account` and 46
`l10n_*` modules extend it.

```python
@api.model
def _commercial_fields(self):
    return super()._commercial_fields() + ["vies_valid"]
```

What the seam gives you, from `odoo/addons/base/models/res_partner.py`:

| Mechanism | When it fires | Direction |
|---|---|---|
| `_commercial_sync_from_company` | `create()` with a `parent_id`, and on reparenting | company → contact |
| `_children_sync` → `_commercial_sync_to_descendants` | a write containing a commercial field | company → descendants |
| `_synced_commercial_fields()` | a write on a child | contact → company |

Two behaviours to know before you add a field:

- **`_get_commercial_values()` filters on truthiness** (`if self[fname]`), so on
  create and reparenting only a truthy value is pushed down. A falsy company
  value leaves the contact at its own default. Later *changes* do propagate a
  falsy value, because `_commercial_sync_to_descendants` uses
  `_convert_fields_to_values`, which is not filtered.
- **`_commercial_fields()` and `_synced_commercial_fields()` are different
  lists.** The base implementation is `_synced_commercial_fields() +
  ['company_registry', 'industry_id']`. Adding to the synced list makes a child
  able to overwrite its parent. Extend `_commercial_fields()` alone unless you
  genuinely want the upward direction.

**Ordering against a computed field.** If the field is `compute=... store=True
readonly=False`, the sync's `write()` marks it protected and removes it from
`tocompute`, so a later `remove_to_compute` by another module's `create()`
override is a no-op and the synced value survives. This is what makes the seam
usable to restore an inheritance that a core compute no longer performs — a
consuming business documents its own worked example of this (the `vies_valid`
case) in its own skill bundle.

## Think Extendable

Keep methods small and logic overridable for submodules:

```python
# Avoid: hardcoded logic that can't be extended
def action(self):
    partners = self.env['res.partner'].search([
        ('is_company', '=', True),
        ('country_id', '=', self.env.ref('base.be').id),
    ])
    emails = partners.filtered(lambda r: r.email and r.active).mapped('email')

# Better: extract domain/criteria to overridable methods
def action(self):
    partners = self.env['res.partner'].search(self._get_partner_domain())
    emails = partners.filtered(lambda r: r._filter_for_mailing()).mapped('email')

def _get_partner_domain(self):
    """Override in submodule to change partner selection."""
    return [('is_company', '=', True), ('country_id', '=', self.env.ref('base.be').id)]

def _filter_for_mailing(self):
    """Override to change filtering criteria."""
    self.ensure_one()
    return self.email and self.active
```

## A field on res.users must not reuse a res.partner field name

`res.users` inherits `res.partner` by delegation (`_inherits`), so every
partner field is also readable on a user. A new field on `res.users` with the
name of an existing partner field shadows the partner field on users, with a
different meaning, and `user.x` no longer equals `user.partner_id.x`. Check
the partner model (including every module's extensions) before naming a user
field. Worked example: riverflow names the user's team `home_team_id`, because
`res.partner.riverflow_team_id` already means "the team whose contact this
partner is".

## A One2many that lists existing records (a Members list)

To show and manage "which users belong to this team" on the team form, store
the link on the user (`home_team_id`, a Many2one) and put the One2many
`member_ids` on the team. Two details make it safe:

- **`widget="many2many"` on the One2many.** "Add" then opens a picker of
  existing records instead of a new-record form (Odoo core does the same on
  `stock.picking.batch.picking_ids`). Add `options="{'no_create': True}"` so the
  picker offers no "New".
- **`ondelete="set null"` on the inverse Many2one.** Odoo deletes the line on
  `Command.unlink` / `Command.set` only when the inverse cascades. With
  `set null`, removing a person from the list clears their team; with
  `cascade` it would delete the user.

When the stored side is a model that only some groups may write (`res.users`:
access-rights administrators), render the field twice with complementary
groups — an editable node with `groups="base.group_erp_manager"` and a
`readonly="1"` node with `groups="!base.group_erp_manager"` — so other users see
the list without a save that would fail. Example:
`riverflow/views/riverflow_team_views.xml`.

## Odoo 19 Field Rename: `res.users.groups_id` → `group_ids`

In Odoo 19 the user↔groups Many2many is `group_ids` (with `all_group_ids` = explicit + implied). The old `groups_id` raises `ValueError: Invalid field 'groups_id' in 'res.users'`. When creating a user in code or tests:

```python
# Odoo 19
user = self.env["res.users"].create({
    "name": "Test User", "login": "test_user",
    "group_ids": [Command.set([self.env.ref("base.group_user").id])],
})
```

**A compute on a wizard must read related records through `_origin`.** While a
form is open, Odoo computes its fields on a new record (an onchange), and the
records of its relational fields are copies (`hr.employee(<NewId origin=202>,)`)
whose own one2many fields come back empty. A compute that reads, for example,
`wizard.records_to_transition_ids[:1].log_entry_ids` then sees nothing and shows
0.0 on the screen, while the same compute on the saved wizard is right. Read the
real record: `wizard.records_to_transition_ids[:1]._origin` (radar Complete
Termination vacation balance, 9-Oct-2026).

## Refusing Module Uninstall Cleanly (`button_uninstall` vs `uninstall_hook`)

In Odoo 19, `ir.module.module.button_uninstall()` transitions modules to `state = 'to remove'` and commits before `uninstall_hook` executes. Raising `UserError` inside `uninstall_hook` therefore runs too late to keep the module cleanly installed without leaving pending uninstall state.

When a module must block uninstall unless a precondition is satisfied (for example, confirming all cloud-stored attachments exist locally before removing a filestore addon), override `ir.module.module.button_uninstall()` and raise `UserError` *before* calling `super()`.
