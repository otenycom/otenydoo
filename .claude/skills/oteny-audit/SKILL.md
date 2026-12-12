---
name: oteny-audit
description: Automatic audit logging for all Odoo models with parent/child reference tracking, aggregated views, Audit form tab, secret redaction, remarks, and configurable cleanup. Covers coverage rules, record naming, developer hooks, end-user UI, and retention settings. Use when adding audit parent references to models, suppressing audit for specific operations, browsing audit logs, configuring retention settings, or querying audit history for record reconstruction.
sync_to_knowledge: false
---
# Oteny Audit

Automatic audit logging module for Odoo 19. Patches the ORM to log creates,
updates, deletes, database cascades, and explicit remarks across all models,
with recursive parent/child reference tracking up to 3 levels deep.

For developer integration hooks, ORM capture internals, purge phases, 64-bit
`transaction_id` architecture, querying examples, performance indexes, and Key
Files, see [architecture-and-queries.md](references/architecture-and-queries.md).
For the bot runtime audit-trail recipe, see
[`talents/oteny-audit-talent/`](../../../talents/oteny-audit-talent/SKILL.md).

## Quick Start

- **Global audit log**: **Audit > Log** shows aggregated changes from yesterday
  onwards. Click any **Transaction ID** (optional column) to filter to all
  changes in that database transaction.
- **Record audit log**: Open any record with tabs and click its **Audit** tab
  (newest 160 rows grouped by transaction, with a **Full Screen** link), or
  select records and click **Action (gear) > Audit Log**.
- **Cleanup settings**: **Audit > Configuration > Settings**.

## Core Concepts

### Field Coverage (`_is_audited_field`)

`base_patch._is_audited_field` decides at all four emitting sites (`create`,
`write` relational, `_flush` scalar, `unlink`) which fields are logged:

- **Logged**: Every stored field, including `readonly=True` fields **without a
  compute** (because code writes fields such as `account.move.state`, invoice
  links, and salary links). Selection values store their display label.
- **Skipped**: Read-only computed or related fields (explain those by reading
  the audit rows of their manual inputs), read-only `active`, `parent_path`,
  access columns (`create_uid`, `write_date`, …), and field names declared in
  `_oteny_audit_ignore_fields` (joined across the MRO).

### Three Data Models (Which Model to Query)

| Model | Type | When to Use |
|-------|------|-------------|
| **`oteny.audit.log.aggregated`** (preferred) | SQL View | Field-level history, `field_name` filters, and Group-by-Field. Reads direct rows from `oteny.audit.log` and child rows via `oteny.audit.log.ref`, and unnests delete snapshots into per-field virtual rows. |
| `oteny.audit.log` | Table | Raw audit rows: one `id` row per insert, one per-field row per update, one tombstone `snapshot` JSON row per delete, and one row per remark. Use directly only when you need the full `snapshot` dict. |
| `oteny.audit.log.ref` | Table | Parent references linking child log rows to parent records (up to 3 levels). No direct refs are written; the aggregated view reads direct rows straight from `oteny.audit.log`. |

### Inserts, Tombstone Snapshots, and Cascades

- **Insert (`change_type='i'`, `field_name='id'`)**: Writes one row with the
  record ID, user, timestamp, transaction ID, record name, and parent refs—no
  field snapshot. Updates in the same transaction as the create write no update
  row (if a later write sets the parent field, parent refs attach to the insert
  row).
- **Update (`change_type='u'`)**: Writes one row per changed field with old and
  new raw/display values.
- **Delete (`change_type='d'`, `field_name='__snapshot__'`)**: Writes one
  tombstone snapshot row containing all non-blank audited fields in `snapshot`
  (`{field: {raw, display, label}}`). Always discriminate snapshots on
  `field_name == '__snapshot__'`, never on `change_type`.
- **Database cascades**: Before SQL deletion, `_log_database_cascades` reads
  `pg_constraint` (cached per registry) and records delete snapshots for
  `ON DELETE CASCADE` children (recursively, skipping ignored models) and
  update rows for `ON DELETE SET NULL` references. Many2many join tables are
  not covered.
- **Reconstruction rule**: A field's value at time `T` is the `old_value` of
  its first update row after `T`, or—if none exists—the record's current value
  (or its delete snapshot). Changes made during upgrades, via raw SQL, or with
  `oteny_audit_ignore=True` leave no row.

### Record Naming (`<what> on <where>`)

`base_patch._audit_record_name` builds `record_display_name` at every emitting
site:

1. Custom `_oteny_audit_display_name(record)` if declared (`mail.message` uses
   subject or first 80 plain-text body chars or subtype + `on <document>`;
   `ir.attachment` uses `<filename> on <document>`).
2. Otherwise `record.display_name`.
3. If empty or Odoo's fallback `"model,id"`, uses `<Model Label> <id> on
   <audit parent>`.

### Remarks (`change_type='r'`)

A remark records *which action* ran when field changes alone are ambiguous:

```python
self.env["oteny.audit.log"]._log_remark(records, "transition", _("Transition"), transition.name)
```

- Uses a fixed language-independent `field_name` key (for example `transition`
  or `process`), a display label, and plain-text description (always escaped on
  screen).
- Respects all normal skip rules (`oteny_audit_ignore`, ignored models, restore
  detection), carries full parent refs, and is private (leading underscore) so
  RPC callers cannot forge remarks.
- `riverflow` logs key `transition` on wizard transitions and key `process` on
  Done/Cancel cascades and parent auto-progress.

### Default-Ignored Models, Per-Record Ignore, and HTML Stripping

- **Default-ignored models (`_DEFAULT_IGNORED_MODEL_NAMES`)**: `mail.mail`,
  `mail.notification`, `mail.followers`, `mail.presence`, `discuss.channel`,
  `discuss.channel.member`, `ir.cron.progress`, `ir.cron.trigger`,
  `ir.model.constraint`, transient models, and system prefixes (`oteny.audit`,
  `ir.ui.view`, `ir.model.data`, `bus.`, `mail.push`, `mail.tracking`,
  `res.device.log`).
- **`mail.message` stays audited** (chatter dies on cascade-unlink) with
  `_oteny_audit_html_strip_fields = {"body"}` (89–95% storage reduction), while
  messages posted into an ignored container such as `discuss.channel` are
  skipped per record via `_oteny_audit_ignore_record`.
- **`ir.attachment`** skips generated thumbnails (`image_128`–`image_1024`,
  `thumbnail`) and `/web/assets/…` bundles per record.
- **MailThread tracking disabled**: `MailThread.create`, `write`, and
  `_compute_field_value` disable built-in chatter tracking so changes are not
  logged twice.

### Secret Redaction

Because `base.group_user` can read and search the audit log, every emitting
site replaces credential values with `***redacted***` (keeping who, when,
record, and field). Three levers run in order:

1. `_oteny_audit_redact_fields` set on the model class (overrides type gate).
2. Automatic field-name match (`_is_secret_field_name`): exact names
   (`password`, `passwd`, `secret`, `token`, `api_key`, `apikey`,
   `access_token`, `refresh_token`, `private_key`, `smtp_pass`, `pin`,
   `credential`), markers (`password`, `passwd`, `secret`, `token`, `apikey`),
   and suffixes (`_key`, `_credential`), excluding numeric/boolean/date/relation
   field types and measured lookup-key exceptions (`_NOT_SECRET_FIELD_NAMES`).
3. Record-aware hook `_oteny_audit_redact_record_field(field_name, record)`
   used by `ir.config_parameter` (`is_secret_param_key` word match +
   `is_secret_param_value` sparing short flags/integers; `key` itself is never
   redacted).

## End User UI Guide

- **Menus**: **Audit > Log** (aggregated, default Yesterday onwards), **Audit >
  Configuration > Settings**, **Audit > Configuration > Plain Audit Log** (raw),
  **Audit > Configuration > Enable Audit Log** (reinstalls Action menu items).
- **Action menu**: Auto-installed on every audited model (`Action > Audit Log`).
- **Audit form tab**: `models/base_audit_tab.py` appends an **Audit** tab
  (`name="oteny_audit_log"`, widget `oteny_audit_log`) to every audited stored
  model form with tabs and `write_date`. Loads lazily on tab click and shows
  the newest 160 rows grouped by transaction plus a **Full Screen** link. Opt
  out on a model with `_oteny_audit_form_tab = False`.

## Configuration

### Cleanup Settings and System Parameters

Navigate to **Audit > Configuration > Settings**. Settings persist in
`ir.config_parameter`:

| Setting / Parameter | UI Default | Runtime Fallback | Purpose |
|---|---|---|---|
| `oteny_audit.cleanup_enabled` | `True` | `True` | Toggle daily `Audit Log: Cleanup Old Records` cron |
| `oteny_audit.retention_days` | `180` | `180` | Delete log rows older than N days |
| `oteny_audit.batch_size` | `5000` | `5000` | Rows deleted per batch with commit |
| `oteny_audit.cleanup_pause_seconds` | `5` (`res_config_settings.py`) | `1` (`oteny_audit_log.py:505`) | Pause between batches (note: UI default is `5` s once saved; unset parameter falls back to `1` s in code) |
| `oteny_audit.cleanup_cron_time` | `0 2 * * *` | `0 2 * * *` | Cron schedule (02:00 daily) |

### Restore Safety and Coverage Purge

- **Restore safety**: Stop any running Odoo server before `pg_restore` so the
  cleanup cron cannot delete log rows before foreign keys are re-added. The
  module also detects `database.uuid` changes and disables auditing for the
  rest of that process.
- **One-shot coverage purge**: Scheduled action **Audit Log: Purge Rows Outside
  Coverage** (`_purge_rows_outside_coverage`) brings historical rows into
  compliance in phases (`deletes` → `fold` → `refs` → `inserts` → `vacuum` →
  `done`) using `_commit_progress`, running `VACUUM (FULL, ANALYZE)` in its own
  follow-up job only when no older transaction snapshot is open (see
  [architecture-and-queries.md](references/architecture-and-queries.md)).

## Roadmap

### Pending

- [ ] **Drop duplicate index on `oteny_audit_log_ref.audit_log_id`**:
  `oteny_audit_log_ref.py:15,52` declares both `index=True`
  (`oteny_audit_log_ref__audit_log_id_index`) and a manual index
  (`oteny_audit_log_ref_audit_log_idx`), wasting ~30 MB and extra write I/O.
- [ ] **Align `cleanup_pause_seconds` default**: Reconcile `default=5` in
  `res_config_settings.py` with the `"1"` fallback in `oteny_audit_log.py`.
- [ ] **Restrict audit log read access**: Add an audit-reader group and/or
  record-level `**No Access**` masking instead of granting `base.group_user`
  unrestricted read across all models.
- [ ] **Impersonate a user with dual-user audit trail**: Record both the
  impersonated user and the original administrator on each audit row.
- [ ] **Rotate previously exposed credentials** (one-time admin task following
  `19.0.1.519` redaction).
- [ ] Suppress remaining import-flow writes that clear `oteny_audit_ignore`.
- [ ] Add support for translated fields, company-dependent fields, and a
  per-field history popup icon.
- [ ] Support 3-level travel-leg recursive parent logging (`leg -> service ->
  entry`).

### Completed

- [x] ID-only inserts, DB cascade capture, `<what> on <where>` naming, Audit
  form tab, time-ordered aggregated view with `id` index pushdown, and
  separate-job `VACUUM FULL` (`19.0.1.748`).
- [x] Storage reduction coverage rules (`_is_audited_field`, no direct refs,
  `_oteny_audit_ignore_fields`, selection labels, night purge; `19.0.1.723`).
- [x] Remarks (`change_type='r'`, `_log_remark`; `19.0.1.687`).
- [x] 64-bit `transaction_id` (`BigInteger` / `int8`; `19.0.1.598`).
- [x] Secret redaction (`_is_secret_field_name`, `ir.config_parameter` hook,
  `19.0.1.519` scrub) and per-record ignore (`_oteny_audit_ignore_record`).
- [x] Tombstone delete snapshots, HTML stripping, default-ignored infra models,
  MailThread tracking suppression (`19.0.1.752`), and restore detection.
