---
sync_to_knowledge: false
---

# Bulk Email Sending on Workflow Transitions

Developer reference for running `riverflow.service.email.sender.wizard` across multiple services in one batch via **Actions > Run Transition** (`allow_bulk=True` on `riverflow.transition`).

## Why Bulk Mode Exists

Standing-credential campaigns (such as an annual Equal Pay Statement / WA batch) require HR to send personalized request or reminder e-mails to dozens of holders at once. Before `riverflow` added per-service bulk rendering, `riverflow.service.email.sender.wizard` read only `records_to_transition_ids[0]`, leaking the first service's recipients, subject, body, and uploaded attachments onto every other service in the batch.

## Behaviour and Contracts

- **Activation (`is_bulk_mode`)**: Computed boolean (`len(records_to_transition_ids) > 1`). Single-service transitions keep full interactive editing of recipients, subject, and body. In bulk mode, `subject_updatable` and `body_updatable` become read-only sample previews rendered from `records_to_transition_ids[0]`, and `recipient_partner_ids` is replaced by `bulk_recipient_summary`.
- **Per-service recipient resolution (`_resolve_service_recipients(service)`)**: Combines `_followers_as_recipients(service)` (empty when `template_recipients_only` is set in `action_context`), `_render_recipients_from_template(service)`, and (for supply orders) `supplier_partner_id`. Addon modules can extend this hook (for example `crewradar` adds `ship.operator_id` when `add_operator_as_recipient` is set).
- **Pre-flight recipient preview (`bulk_recipient_summary`)**:
  - When every selected service resolves valid recipients, displays a green summary (`"N of N services have valid recipients ready"`) listing up to 8 `<Subject — Service> → <Partner <email>>` lines (plus `"… and M more service(s)"` for larger batches).
  - When any service has no valid recipient or an e-mail-less partner, displays a warning (`alert-warning` when partial, `alert-danger` when 0 ready) naming each affected service via `_bulk_service_label(service)`.
  - When neither `mail_template_id` nor `body` is set, displays a red alert asking the user to select an e-mail template.
- **Save-check gate (`_save_check`)**: In bulk mode, runs before sending and blocks with `level: "error"` findings (`bulk_missing_template` or `bulk_missing_recipient` with `subject=_bulk_service_label(service)`) if any service cannot be mailed. No partial batch is sent.
- **Per-service rendering (`_render_email_content_for_service(service, write_service=False)`)**: Renders `subject` (`inline_template`) and `body` (`qweb` with `post_process=True`) separately for each service in `_send_email(service)`. `self.env.context` — including `transition.action_context` keys such as `is_reminder: True` — flows into `ctx` for both subject and body rendering.
- **Per-service attachments (`_get_email_attachments_for_service(service)`)**:
  - Static template attachments (`res_model != self._name`) are shared safely by ID.
  - Wizard-uploaded files (`res_model == self._name`) are copied per service (`att.copy({"res_model": service._name, "res_id": service.id})`) so every service receives its own accessible copy instead of moving one row from service to service.
  - Addon modules override this hook to inject per-service attachments at send time (for example `rivercreds` injects credential attachments and `credential_type_group_id.request_attachment_ids` per service without leaking service 0's documents).
- **Service naming**: When `keep_service_name` is omitted in bulk mode, `update_write_values()` writes each service's own rendered subject rather than service 0's `subject_updatable`.

## Key Files and Tests

- Wizard & view: `riverflow/wizards/riverflow_service_email_sender.py`, `riverflow/wizards/riverflow_service_email_sender_view.xml`
- Tests: `riverflow/tests/test_bulk_email_sender.py` (`TestBulkEmailSender`: per-service rendering + upload copying, missing-recipient save-check block, missing-template save-check block)
