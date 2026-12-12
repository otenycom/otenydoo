---
name: oteny-cloud-filestore-test-store
description: Generic setup guide for configuring an S3-compatible or Google Cloud Storage test bucket for live integration tests of oteny_cloud_filestore.
sync_to_knowledge: false
---

# Live Test Store Setup

The live integration tests in `oteny_cloud_filestore` run against a real
S3-compatible bucket (for example Google Cloud Storage via its S3 HMAC
interoperability endpoint, AWS S3, or Hetzner Object Storage). Never commit
bucket names, project IDs, or credentials to this repository.

## Required Bucket Layout

Use a dedicated test prefix (for example `dev/`) inside a bucket with:

- Public access blocked and uniform bucket-level access enabled.
- Soft delete or versioning enabled on production buckets.
- Separate IAM isolation between the test prefix (`dev/`) and any production
  prefix (`main/`), so a test key can never read or write production objects.
  Each test run writes under `<key_prefix>/test-<uuid>/` and deletes its test
  objects on teardown.

## Two Scoped Keys

Live tests verify least-privilege behavior using two credentials:

1. **Write key:** object read/write/delete permissions restricted to the test
   prefix only (for example `roles/storage.objectAdmin` on `dev/` in GCS).
   Verified by `test_write_key_stays_in_its_folder`.
2. **Read-only key:** narrow `GetObject` / `HeadObject` permission only, with
   no `ListObjects` permission (for example a custom GCS role with only
   `storage.objects.get`). Verified by `test_read_key_cannot_list`.

## Local Configuration

Point the test runner at a local `0600` INI file outside the repository via the
`OTENY_CLOUD_FILESTORE_TEST_CONFIG` environment variable (see
`../SKILL.md`, Tests):

```ini
[cloud_filestore]
endpoint_url = https://storage.googleapis.com
region = auto
bucket = <your-test-bucket>
key_prefix = dev/
addressing_style = path
write_access_key = <write-key-id>
write_secret_key = <write-secret>
read_access_key = <read-key-id>
read_secret_key = <read-secret>
```

Keep secrets in a password manager (such as 1Password with `op inject`) and
render the INI file only to a local user-only path (such as
`~/.config/oteny/cf-lab/cloud_filestore_test.ini`).

## Provider Notes

- **Google Cloud Storage (GCS):** Use endpoint `https://storage.googleapis.com`,
  `region = auto`, path-style addressing, and service-account HMAC keys. If an
  organization enforces `iam.disableServiceAccountKeyCreation`, creating a new
  HMAC key requires a temporary project-level exception (propagate ~3 minutes,
  create key, then restore policy inheritance).
- **Local S3 emulators (such as Garage):** Useful for offline smoke checks, but
  some emulators grant `ListObjectsV2` whenever read access is granted and
  therefore cannot verify the narrow no-list read-key test.
