---
name: oteny-cloud-filestore
description: "Generic Odoo 19 module storing ir.attachment files in an S3-compatible bucket. Covers modes (off, production, clone), setup, save/read/download/delete, GDSF read cache, outage fallback, catch-up cron, cloud_dump, and reverse migration."
sync_to_knowledge: false
---
# Cloud Filestore (oteny_cloud_filestore)

The module stores the contents of user files in an S3-compatible bucket instead
of only in the local filestore. A copy of a production database (a test or
staging clone) can then read the real files with a read-only key and cannot
damage production objects.

## When to Use This Skill

- **Administrators**: Set up the bucket, read an outage message, move files
  back to the local filestore.
- **Developers**: Debug a file that is missing on a clone, extend the module,
  run its tests.
- **AI Agents**: Check the mode of a database before changing a file operation,
  and keep a clone from ever writing to the bucket.

Measured timings are in [lab-results.md](references/lab-results.md). Live test
bucket configuration is in [test-store.md](references/test-store.md).

## The Three Modes

Odoo decides the mode on every file operation, in this order:

1. **Off**: `oteny_cloud_filestore.endpoint_url` or
   `oteny_cloud_filestore.bucket` is empty. Odoo behaves as without the module.
2. **Production**: both write options are set in `odoo.conf` AND
   `database.is_neutralized` is not set. The database writes and reads with the
   write key.
3. **Clone**: every other case. The database reads with the read key from
   system parameters and never puts or deletes an object, even if a write key
   exists in `odoo.conf`, because a neutralized database is always a clone.

An incomplete key never falls back to ambient credentials (environment
variables, `~/.aws`, or an instance profile). The store disables itself and
production saves stay local.

## Setup

1. Create a bucket at an S3-compatible provider (such as Google Cloud Storage
   via S3 HMAC interoperability or AWS S3). Add `boto3>=1.36` to
   `requirements.txt` before installing the module (`botocore>=1.36` is
   required for checksum options).
2. Create two scoped keys: a write key (put, get, head, delete on the target
   prefix) and a read-only key (`s3:GetObject` only; no list permission).
3. Configure system parameters (all prefixed `oteny_cloud_filestore.`):
   - `endpoint_url`, `region`, `bucket`, `addressing_style` (default `path`),
     `key_prefix` (default empty), `read_access_key_id`,
     `read_secret_access_key`.
   - `hold_days` (default `365`, hard minimum `120` so backups remain readable).
   - `cache_limit_mb` (default `100`, `0` disables cache; set before enabling
     `endpoint_url`/`bucket`; production uses `128`).
   - `alert_channel_id` (ID of `discuss.channel` for outage messages; created
     on install as "Cloud filestore alerts" via `noupdate` data; admins join it
     themselves).
   - Internal state parameters (do not edit): `outage_since`,
     `not_server_wide_alerted`.
4. Add the write key to `odoo.conf` on the production server only, in its own
   section (never under `[options]`, where Odoo 19 logs `unknown option`
   WARNINGs into `ir_logging`, and never in the database so non-neutralized
   clones stay read-only):

   ```ini
   [oteny_cloud_filestore]
   write_access_key_id = ...
   write_secret_access_key = ...
   ```

5. Add the module to `server_wide_modules` in `odoo.conf`, keeping `rpc`:
   `server_wide_modules = base,rpc,web,oteny_cloud_filestore`. Loading the
   module server-wide ensures reads from the bucket work during `-u` upgrades
   before database modules finish loading. If missing in production mode, Odoo
   logs a startup warning and posts one alert to `alert_channel_id` (tracked by
   `not_server_wide_alerted`, cleared automatically once fixed).
6. Restart Odoo so the config file is read (the module reads `[oteny_cloud_filestore]`
   once per process). Note that a new staging build on Odoo.sh resets
   `/home/odoo/.config/odoo/odoo.conf` to stock `dbfilter=`, so re-add the
   lines on staging builds when testing writes.

The object key in the bucket is `key_prefix` + `ir.attachment.store_fname`
(for example `main/ab/ab12...`).

## What Happens

- **Save (production)**: Odoo writes locally, then sends `HEAD` to the bucket.
  If an object of the same content-hash name and size already exists, upload is
  skipped (avoiding duplicate writes and GCS per-object rate limits). Otherwise
  the module uploads the bytes. After confirmation, the local copy stays as a
  read-cache copy if its size is at most 25% of `cache_limit_mb`; otherwise the
  local file is deleted.
- **Read**: Local disk is checked first. On a local miss, the module reads from
  the bucket (verifying SHA-1) and keeps a local cache copy when eligible. A
  bucket error returns empty bytes (never raises) and alerts in production; a
  single missing or refused object logs a warning without opening an outage.
- **Browser download**: The bucket stays invisible to browsers. Cache-eligible
  files download to local disk first so `X-Accel-Redirect` and `Range` requests
  work. Uncached large files stream in 64 KB chunks (`CloudStore.open().iter_chunks()`,
  peak ~0.15 MB RAM for a 29 MB file); `Range` requests on uncached files
  return `200` with the full body, and `HEAD`/`304` responses close the stream
  without reading the body. A missing bucket object returns `404` (never an
  empty `200`). Response header `X-Cloud-Filestore` reports `bucket` or `local`
  (omitted in mode off).
- **Delete**: Local GC removes local files as usual. In production, Odoo's local
  `checklist/` marker modification time (`os.utime`) tracks `hold_days` (default
  365, minimum 120) from the last delete of that hash — lost or restored markers
  only delay deletion and never drop active objects. A daily cron deletes
  expired objects in batches of up to 1,000 (`DeleteObjects`) under Odoo's
  `SHARE` lock on `ir_attachment` (10 s `lock_timeout`), rechecking each hash
  inside the lock. On a clone, GC drops local files and checklist markers
  silently with one summary log line.
- **Read cache**: Cached files live at Odoo's normal filestore paths and carry
  an "in bucket" row in `oteny.cloud.filestore.cache` (`_oteny_audit_ignore =
  True`), written after commit (`_cloud_filestore_cache_mark_after_commit`) so
  saves never flush the caller transaction. Read counts buffer in worker memory
  and flush at most once per minute; batch jobs (`cloud_dump`, reverse
  migration) bypass the cache. An hourly cron evicts lowest-value GDSF entries
  (`recent_reads * (1 + (limit / 100) / file_size)`, with `recent_reads` halving
  daily) down to 90% of `cache_limit_mb` after confirming each object via
  `HEAD`; files read within 5 minutes are protected, and eviction pauses during
  outages.
- **Inspection (debug mode)**: **Settings › Technical › Oteny › Cloud Filestore
  Cache** shows read-only cache rows; the attachment form shows the **Cloud
  Filestore** group (`store_fname`, size, checksum, `cloud_local_only`).
- **Backup and DR copy (`cloud_dump`)**: `odoo-bin --addons-path=<path>
  cloud_dump -d <db> [--with-cloud-files]` writes a standard Odoo zip (with
  `--with-cloud-files`, downloads every bucket object and clears "in bucket"
  marks so restores stay local). `cloud_dump -d <db> --into <folder>
  [--checklist <folder>] [--seed <folder>]` copies every hash used by the
  database plus `checklist/` markers using only the read key (no bucket
  listing), tracking state in `.cloud_copy_state.json`. Matching SHA-1 files in
  `--seed` are hard-linked instead of downloaded; names absent for 30 days are
  pruned. Exit codes: `0` ok, `1` partial/I/O error, `2` module not installed or
  mode off, `3` crash, `4` mode on but store unusable. For a business standby
  setup (three-folder hard-link union), see the consuming business's
  infrastructure docs.

## Outages and Catch-Up Cron

Saves never fail during an outage: files remain local, and the module posts one
outage start alert and one recovery alert to `alert_channel_id`. Whole-store
refusals (`401`, `403`, `AccessDenied`, `InvalidAccessKeyId`,
`SignatureDoesNotMatch`, `NoSuchBucket`, `AllAccessDisabled`,
`InvalidBucketName`) trigger an outage alert and stop the cron; single-file
refusals (such as `400 EntityTooLarge`) and missing-object reads log a warning
without triggering an outage.

The cron **Cloud filestore: upload local files to the bucket** runs every 10
minutes and uses `ir.cron._commit_progress` to continue immediately while a
backlog exists (up to 500 files or 24 s per call, `MIN_RUNS_PER_JOB = 10`,
total ~240 s per run). It walks sorted local hashes in sweeps, remembering the
last cursor in process memory (`_UPLOAD_RESUME_AFTER`), and stops immediately on
an outage error. The same cron performs the initial migration of an existing
database.

## Files That Stay Local

Asset bundles (`/web/assets/...`), files written during module install/update,
and pre-existing attachments belonging to real module records stay local
(`cloud_local_only = True`). Attachments of imported records (xmlid module
`__import__` or `__export__`) are user data and upload normally; legacy rows
under an `import` xmlid module remain local harmlessly. When a user file and a
local-only file share a content hash, the local copy stays on disk while the
bucket also holds the object.

## Reverse Migration (Back to Local Filestore)

Follow this order strictly so the upload cron and saves do not undo downloads:

1. Remove `[oteny_cloud_filestore]` from `odoo.conf` and restart Odoo (switches
   to clone mode).
2. Run in `odoo-bin shell`, committing each batch (which also clears "in
   bucket" cache marks so downloaded files are never evicted), until a batch
   writes `0` files AND its summary log reports `0` missing objects and no
   `stopped` or `not written` warnings:

   ```python
   env["ir.attachment"]._cloud_filestore_download_all(limit=500)
   env.cr.commit()
   ```

3. Clear `oteny_cloud_filestore.endpoint_url` (or `bucket`) to switch to off
   mode.

## Known Limits

- **Frozen-clock tests**: Tests using `freeze_time` (such as Odoo's
  `TestImage.test_05_web_image_access_token`) sign S3 requests with a frozen
  timestamp and receive `RequestTimeTooSkewed` (404).
- **Missing bucket on `HEAD`**: S3 returns `404` without a body; the upload
  cron treats it as unconfirmed, attempts `PUT`, receives `NoSuchBucket`, and
  alerts.
- **Outage behavior**: Downloading an uncached bucket-only file returns `404`;
  duplicating a record with an unavailable bucket-only attachment raises a user
  error rather than creating an empty copy.
- **Per-file upload timeout**: Time budget is checked before each file, not
  mid-upload, so a very large file can extend a call past 24 s.
- **Delete-vs-reupload race**: Re-saving identical content deleted `hold_days`
  ago during the exact second its delete batch runs shares Odoo's base GC race
  window (cache copies survive via `HEAD` rechecks).
- **Delete cron safety**: Run bucket deletes via cron, not inside a long shell
  transaction whose snapshot predates concurrent saves.
- **Prefetch on `raw`**: Reading `raw` on one attachment in a large recordset
  prefetches all bucket-only files in that set; browse single IDs when reading
  individually.
- **Lock timeout on cache writes**: A 1 s `lock_timeout` drops non-critical
  cache counter updates with a warning rather than blocking downloads.
- **First-party versioning**: `oteny_cloud_filestore` is listed in
  `GENERIC_MODULES` in `increment_version.py`.

## Tests

Tag: `oteny_cloud_filestore` (in-memory fake store by default). Live tests
(`test_cloud_store_live.py`, `test_end_to_end_live.py`) skip unless
`OTENY_CLOUD_FILESTORE_TEST_CONFIG` points to a local `0600` INI file (see
[test-store.md](references/test-store.md)).

```zsh
OTENY_CLOUD_FILESTORE_TEST_CONFIG=~/.config/oteny/cloud_filestore_test.ini \
~/odoo/venv/bin/python3 ~/odoo/odoo19/odoo-bin --stop-after-init -p 8071 \
  --addons-path=~/odoo/odoo19/addons,~/oteny/otenydoo \
  -d cf-test -u oteny_cloud_filestore --without-demo=True \
  --http-interface 127.0.0.1 --max-cron-threads 0 --test-enable \
  --test-tags=oteny_cloud_filestore --log-level=test
```

## Roadmap

### Completed

- [x] Core module (modes, upload, read, hold time, outage alerts, reverse job,
  live tests).
- [x] Streaming downloads (`iter_chunks`), read cache, batched `DeleteObjects`,
  `cloud_dump --into --seed` DR copy, and progress-reporting upload cron
  (`_commit_progress`).
- [x] Live production rollout (21-Oct-2026; `cache_limit_mb=128` since
  22-Oct-2026) and Odoo.sh `test3` rehearsal (~162 ms/upload, ~330 files/min,
  ~243 ms/read in clone mode).

### Pending

- [ ] **Safe module uninstall**: Add a scheduled download job plus a
  `button_uninstall()` guard (not `uninstall_hook`, which runs after
  `to remove` commits) that refuses uninstall while any bucket-only attachment
  remains outside the local filestore.
- [ ] **Faster initial push**: Parallelize uploads or confirm uploads from the
  `PUT` response instead of a separate confirming `HEAD`.
- [ ] **Module-load gap**: Files created during `-u` by a module loaded before
  `oteny_cloud_filestore` get `cloud_local_only = NULL` and upload unnecessarily
  (harmless, no data loss).
- [ ] **Operational checks (confirm if closed)**: Verify `dev/odoosh-test3/`
  test prefix cleanup and the standby 50-file offline attachment check.
