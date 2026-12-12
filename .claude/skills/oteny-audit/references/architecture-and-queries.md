---
name: oteny-audit-architecture-and-queries
description: Developer integration hooks, ORM capture internals, purge phases, 64-bit transaction_id architecture, querying examples, performance indexes, and Key Files for oteny_audit.
---

# Oteny Audit — Architecture, Integration, and Queries

Deep technical reference for [oteny-audit](../SKILL.md).

## Developer Integration Hooks

### Parent References (`_oteny_audit_parent_field`)

Set `_oteny_audit_parent_field` on a child model so its audit entries appear in
its parent record's audit log (resolved recursively up to 3 levels):

```python
class MyLine(models.Model):
    _name = "my.line"
    _oteny_audit_parent_field = "order_id"
```

For polymorphic models, `OtenyAuditLog._model_parent_keys` maps `(model, id)`
pairs:

```python
_model_parent_keys = {
    "mail.message": "model,res_id",
    "ir.attachment": "res_model,res_id",
    "mail.followers": "res_model,res_id",
    "res.partner": "parent_id",
}
```

### Ignoring Models (`_oteny_audit_ignore`)

Set `_oteny_audit_ignore = True` on models that are regenerated in bulk or
already act as machine-written logs (such as `oteny.bot.session`,
`oteny.bot.turn`, `oteny.oops.log`, or regenerated cache/calculation tables):

```python
class MyEphemeralCache(models.Model):
    _name = "my.ephemeral.cache"
    _oteny_audit_ignore = True
```

Decision rule: if no ordinary user can write the model and a cron or builder
regenerates rows from audited inputs, ignore the model and keep auditing its
parent. If the model carries a genuine user-editable field (such as remarks),
keep the model audited and pass `with_context(oteny_audit_ignore=True)` only
around automated rebuilds.

### Ignoring Fields (`_oteny_audit_ignore_fields`)

Declare a set of field names to skip on a model. `base_patch._ignored_field_names`
unions sets across the entire MRO (cached on the registry class), so mixins and
subclasses each declare only the fields they own:

| Model or Mixin | Ignored Fields | Reason |
|---|---|---|
| `riverflow.service` | `end_date_for_calendar` | Computed mirror of `end_date or deadline` |
| `riverflow.tombstone.mixin` | `to_be_deleted` | Written by `_retire()` immediately before unlink |
| `riverflow.highlight.row.mixin` | `user_write_date` | Repeats the audit row timestamp |
| `riverflow.state.mixin` (bot mixin) | `bot_released_token` | One-time release token |
| `mail.message` | `reply_to`, `record_alias_domain_id`, `record_company_id`, `email_layout_xmlid`, `email_add_signature`, `reply_to_force_new`, `message_id` | Delivery plumbing (`email_from` stays audited) |
| `ir.attachment` (`oteny_audit`) | `index_content`, `checksum`, `mimetype`, `file_size` | Derived file metadata (`store_fname` stays audited) |
| `ir.attachment` (`oteny_cloud_filestore`) | `cloud_local_only` | Cloud filestore routing flag |
| `res.users` | `oauth_access_token`, `odoobot_state`, `odoobot_failed` | System-written login/onboarding fields |
| `oteny.article` | `html_field_history` | Article revision history JSON |

### HTML Stripping, Secret Redaction, and Per-Record Ignore

- **`_oteny_audit_html_strip_fields = {"body"}`**: Removes HTML tags, decodes
  common entities, and collapses whitespace across raw values, display values,
  updates, and snapshots.
- **`_oteny_audit_redact_fields = {"vault_handle"}`**: Forces `***redacted***`
  on fields missed by `_is_secret_field_name` (also overrides the type deny
  list). Use `_oteny_audit_redact_record_field(field_name, record)` when
  redaction depends on the record (as on `ir.config_parameter`).
- **`_oteny_audit_ignore_record(self, record)`**: Runs at all four emitting
  sites and fails open so audit hooks never break business writes. Keep the
  predicate invariant between create and delete, and pair it with
  `_oteny_audit_purge_record_sql()` for purge consistency.

### Context Suppression, Tests, Mixin, and Restore Detection

```python
records.with_context(oteny_audit_ignore=True).write({"field": value})
records.with_context(oteny_audit_ignore=False).write({"field": value})
```

- **Automatic test skip**: `base_patch._should_skip_audit_logging()` skips
  automatic ORM audit logging during test runs (`current_test` truthy) unless
  the test lives in `odoo.addons.oteny_audit.*`, sets
  `enable_audit_logging = True`, or passes `oteny_audit_force=True` in context.
- **Optional `oteny.audit.mixin`**: Adds a computed `audit_log_ids` field for
  custom views (not required for the Action menu or Audit form tab).
- **Restore detection**: When `database.uuid` changes, auditing disables itself
  for the rest of the process (`patched_write` and `patched_flush` become
  passthroughs). Remember this when profiling `-u` on a restored copy.

## ORM Capture Internals

1. **Create (`patched_create`)**: Writes one row per record with
   `change_type='i'`, `field_name='id'`, `new_value=str(record.id)`, and
   parent refs. Records `insert_log_ids` in `env.cr.precommit.data["oteny_audit"]`.
2. **Write relational (`patched_write`)**: Captures old m2m/o2m values before
   `super().write()` and logs `change_type='u'` immediately after.
3. **Write scalar (`patched_write` + `patched_flush`)**: Captures old cached
   values before write and logs diffs after flush. Writes to a record created in
   the same transaction emit no update row (if the write sets the parent field,
   `_parent_refs_for_insert_transaction` attaches the parent refs to the insert
   row). In tests, call `tests/common.py:end_transaction(env)` before testing
   update rows.
4. **Unlink (`patched_unlink`)**: Reads all stored audited fields before SQL
   delete, writes one `change_type='d'`, `field_name='__snapshot__'` tombstone
   row, then runs `_log_database_cascades` for `ON DELETE CASCADE` and
   `ON DELETE SET NULL` foreign keys.
5. **Transaction-scoped deduplication**: `env.cr.precommit.data["oteny_audit"]`
   tracks `old_values`, `logged_changes`, `newly_created_records`,
   `insert_log_ids`, and `most_recent_logs`.

## 64-Bit Transaction Number (`transaction_id`)

`transaction_id` stores PostgreSQL's 64-bit `txid_current()` using
`oteny_audit/models/oteny_audit_fields.py` (`BigInteger` → `int8`) on
`oteny_audit_log`, `oteny_audit_log_ref`, and `oteny_audit_log_aggregated`.

Keep three properties in mind:

- A logical dump/restore to another PostgreSQL server resets the server XID, so
  `transaction_id` can decrease over time and is not globally unique across
  server moves.
- XIDs are assigned on first write, not at commit, so always sort by
  `create_date`, `log_id`, `id`—never by `transaction_id`.
- Odoo's web client integer parser rejects inputs above `2^31 - 1`, so do not
  expose `transaction_id` as a free-typed numeric search input.

## One-Shot Coverage Purge Phases

**Audit Log: Purge Rows Outside Coverage** (`_purge_rows_outside_coverage`)
tracks progress in `oteny_audit.purge_phase`, `oteny_audit.purge_next_id`, and
`oteny_audit.purge_vacuum_after_xid` (written via `_purge_params()` with
`oteny_audit_ignore=True`):

1. `deletes`: Removes rows for ignored/removed models, unaudited fields, and
   `_oteny_audit_purge_record_sql()` matches.
2. `fold`: Folds same-transaction updates into legacy insert snapshots and
   strips unaudited snapshot keys.
3. `refs`: Deletes legacy `is_direct = True` ref rows.
4. `inserts`: Converts legacy insert snapshots to ID-only rows when the record
   still exists or has a delete tombstone.
5. `vacuum`: Runs in a separate cron job (1 minute after the last batch) so the
   previous cron cursor does not pin dead tuples. Waits while
   `_purge_vacuum_blocked` sees any older open transaction snapshot (retrying
   every minute until `05:00 UTC`), then executes
   `VACUUM (FULL, ANALYZE) oteny_audit_log, oteny_audit_log_ref` on an
   autocommit connection with `lock_timeout = 60s`.
6. `done`: Deactivates the cron via `_commit_progress(deactivate=True)`.

On a database with crons disabled, call
`env["oteny.audit.log"]._purge_rows_outside_coverage()` in a loop with
`env.cr.commit()` until `oteny_audit.purge_phase == 'done'`. Use
`_purge_all_now()` in unit tests (no commit, no `VACUUM`).

## Querying Audit Data

Default to `oteny.audit.log.aggregated` (one row per event and field, with
snapshots already unnested):

```python
# All events on a record
logs = env["oteny.audit.log.aggregated"].search([
    ("model_name", "=", model_name),
    ("record_id", "=", record_id),
], order="create_date ASC, log_id ASC")

# Changes to specific fields (updates + deletes; inserts have field_name='id')
changes = env["oteny.audit.log.aggregated"].search([
    ("model_name", "=", model_name),
    ("record_id", "=", record_id),
    ("field_name", "in", ["state_id", "active"]),
])

# Reconstruct field value at create time
first_update = env["oteny.audit.log.aggregated"].search([
    ("model_name", "=", model_name),
    ("record_id", "=", record_id),
    ("change_type", "=", "u"),
    ("field_name", "=", "state_id"),
], order="create_date ASC, log_id ASC", limit=1)
state_at_create = (
    first_update.old_value_display_name if first_update
    else env[model_name].browse(record_id).state_id.display_name
)
```

Read raw `oteny.audit.log` directly when you want a full delete snapshot dict
or backward replay:

```python
logs = env["oteny.audit.log"].search(
    [("model_name", "=", model), ("record_id", "=", rid)], order="id DESC"
)
delete = logs.filtered(lambda log: log.change_type == "d")
record = env[model].browse(rid).exists()
state = (
    {f: e["raw"] for f, e in delete.snapshot.items()} if delete
    else {n: str(record[n]) for n in record._fields if record._fields[n].store}
)
for log in logs.filtered(lambda log: log.change_type == "u"):
    state[log.field_name] = log.old_value
```

## Performance and SQL View Design

- **4-branch `UNION ALL`**: `{direct from oteny_audit_log, child via
  oteny_audit_log_ref} × {plain rows, snapshot rows via LATERAL jsonb_each}`
  with no outer window function so date and value filters push directly into
  index scans.
- **Time ordering**: `_order = "create_date DESC, log_id DESC, id DESC"`
  (`log_id` duplicates `audit_log_id` as a plain integer to avoid joining
  `oteny_audit_log` during sort).
- **ID lookup pushdown**: `oteny.audit.log.aggregated._search` injects
  `audit_log_id IN (...)` whenever a top-level `id` domain appears so reading
  known view IDs uses index lookups.
- **Safe JS row IDs**: `(log.id * 1000 + idx) * 2` (even = direct) and
  `(ref.id * 1000 + idx) * 2 + 1` (odd = child), staying safely below `2^53`.
- **Indexes**: `oteny_audit_log` indexes `model_name`, `create_date DESC`,
  `transaction_id`, `(model_name, record_id, create_date DESC, id DESC)`, GIN
  `jsonb_path_ops` on `snapshot`, and partial btree on `(create_date DESC)
  WHERE field_name = '__snapshot__'`.

## Key Files

| File | Description |
|------|-------------|
| `oteny_audit/models/base_patch.py` | ORM patches (`create`/`write`/`unlink`/`_flush`), `_is_audited_field`, redaction, cascade capture, record naming |
| `oteny_audit/models/oteny_audit_log.py` | Raw audit log model, `_log_remark`, auto-setup, cleanup, and coverage purge |
| `oteny_audit/models/oteny_audit_log_ref.py` | Parent reference table linking child logs to parent records |
| `oteny_audit/models/oteny_audit_log_aggregated.py` | 4-branch SQL view with HTML captions and `_search` ID pushdown |
| `oteny_audit/models/oteny_audit_mixin.py` | Optional mixin adding `audit_log_ids` |
| `oteny_audit/models/base_audit_tab.py` | Injects the Audit notebook page onto audited forms with tabs |
| `oteny_audit/static/src/widgets/audit_log_tab/` | OWL widget for the Audit form tab |
| `oteny_audit/models/mail_thread_override.py` | Disables built-in MailThread tracking (`create`/`write`/`_compute_field_value`) |
| `oteny_audit/models/mail_message_override.py` | Body HTML stripping, ignored-container skip, ignored delivery fields, display name |
| `oteny_audit/models/ir_attachment_override.py` | Thumbnail/asset skip, ignored technical fields, display name |
| `oteny_audit/models/res_users_override.py` | Ignores OAuth/OdooBot fields |
| `oteny_audit/models/ir_config_parameter_override.py` | Record-aware secret parameter redaction |
| `oteny_audit/models/oteny_audit_fields.py` | `BigInteger` (`int8`) field |
| `oteny_audit/models/registry_patch.py` & `ir_module_module.py` | Auto-setup hooks |
| `oteny_audit/models/res_config_settings.py` & `data/ir_cron_data.xml` | Cleanup settings and cron |
