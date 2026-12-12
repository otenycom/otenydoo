# Send Email in the chatter

*User guide and technical reference for staff e-mail sending, Reply All, and one-off Forward in the chatter.*

**Core principle:** One conversation is one record with its own subject. Every staff e-mail on a workflow record or contact goes through an e-mail transition, a new Send Email service, or Reply All on the existing thread.

## For users

On a service, a log entry, an employee, a ship and a contact, the chatter shows **Send
Email** in place of Odoo's Send message. On a contact, the new service goes to the top-level
contact: the company, or the person when there is no company.
Every e-mail that staff send then goes through the workflow, so the Radar shows that it went
out and what came back.

- **No e-mail came in yet.** Send Email opens the e-mail transition of the current state
  (for example Resend or Request Appointment). With two or more, a small screen lets you
  choose. When the state has no e-mail transition but an e-mail already went out from the
  record, Send Email opens the **Reply All** screen on the last e-mail that went out (one-off
  forwards are skipped): "To" holds its recipients, the subject is "Re: …", and the reply
  stays in the same conversation. Only when no e-mail went out yet does Send Email open the
  e-mail screen of a new Send Email service under the record. The service is made only when
  you press Send; Cancel leaves nothing behind.
- **Reply All on an e-mail.** Send Email (when an e-mail came in), or the inline **Reply
  All** arrow on any incoming or sent outside e-mail, opens the Reply All screen: "To" holds
  the sender and the known outside recipients, the subject is "Re: …", and the editor starts
  with your personal signature plus the responsible team's name and phone number. The reply
  marks the incoming e-mails up to that one as reviewed. A reply is not a transition: the
  state and the deadline stay.
- **Forward an e-mail (one-off).** The inline **Forward** arrow next to **Reply All** opens
  the Forward screen: "To" starts empty, the subject is "Fwd: …", the editor starts with
  your signature and team details followed by the full public e-mail history up to that
  e-mail (newest first, without internal Log notes or duplicate nested quotes), and the real
  file attachments from that history appear right below Subject as removable chips. A
  forward goes only to the recipients in "To": existing followers do not receive it, the
  forward recipients do not become followers, and unreviewed incoming e-mails stay
  unreviewed. When a forward recipient replies by e-mail, the reply lands on the same record
  without notifying existing external followers (only internal staff followers and the
  responsible team channel receive it) and without taking over the top-bar **Send Email**
  button. Answer it with the inline **Reply All** button on that message: "To" holds only
  that sender, existing followers receive nothing, the sender does not become a follower,
  the incoming reply is marked as reviewed, and the whole forward side-conversation stays
  out of any later **Forward** of the main thread.
- **To a colleague:** write a Log note with an @mention.
- A **credential** shows only Log note. An **invoice** keeps Odoo's Send message.
- The e-mail screen refuses a send to yourself alone and a recipient without an e-mail
  address.
- When you change the team or the deadline, the screen renders the template again (the
  signature names the team), but a subject or a text that you changed stays as typed. An
  edited text therefore keeps the signature of the team before the change.
- In an e-mail conversation, a switch of template keeps the subject, so the recipient's mail
  program keeps the e-mails in one conversation.

## Technical reference

- **Mode per record:** `mail.thread._riverflow_chatter_email_mode()` returns `False` (Odoo's
  Send message stays), `"send_email"` or `"note_only"`. `riverflow.mail.thread.review.mixin`
  and `res.partner` return `"send_email"`, `rivercreds.credential` `"note_only"`. The chatter
  asks for it with the request list key `riverflowEmailMode`
  (`models/mail_thread_send_email.py`, `_thread_to_store`).
- **The button:** `action_riverflow_send_email()`. Incoming replies to a one-off forward
  (`is_riverflow_forward=True`) are skipped so **Send Email** stays on the main conversation
  (while incoming forward replies stay in `riverflowIncomingEmailIds` for inline **Reply
  All**). The e-mail transitions are the form's transition buttons whose action has
  `sends_email` set, so the chatter follows the header's bot rules and hiding. One
  transition opens at once; more open `riverflow.send.email.choice`. None: the Reply All
  screen on the newest non-forward message of `_riverflow_sent_emails()` (a Discussions
  message whose `partner_ids` hold a contact that is not staff,
  `_riverflow_outside_contacts`, with `is_riverflow_forward=False`), else
  `_riverflow_email_service_action()`. `_riverflow_has_email_conversation()` also skips
  forward messages.
- **The Send Email service:** the transition `riverflow.trans_se_3` in the create mode of the
  transition wizard, with the action context of the Start transition `riverflow.trans_se_1`
  (crewradar sets the template Blank Email there). On a service the new service is a child
  service; on a contact it goes to `commercial_partner_id` (`_riverflow_email_service_defaults`).
  The team is the service's team, else the writer's home team; a writer without a home team
  chooses one on the screen.
- **The Reply All and Forward screen:** `riverflow.mail.reply.wizard` (`mode` `"reply"` or
  `"forward"`, opened by `action_riverflow_reply` and `action_riverflow_forward`). Incoming
  e-mails are `_riverflow_incoming_emails()` (message type email, created by the system user,
  author not an internal user).
  - *Signature:* `_riverflow_signature_html()` pre-fills `res.users.signature` plus the
    record's `responsible_team_id` (else `env.user.home_team_id.partner_id`) name and phone
    in `body` and posts with `email_add_signature=False`. `body_default` lets Reply All
    refuse an unedited body with `"Write the reply first."`; Forward allows sending with no
    extra note above the history.
  - *Reply All:* "To" is the author, `partner_ids` and the known incoming To and Cc, without
    staff and the writer. Posts with `mail_post_autofollow=True`, `parent_id`, and marks
    incoming e-mails up to that message reviewed. When `parent_message_id.is_riverflow_forward`
    is `True`, "To" holds only `author_id` (outside contacts, excluding the writer) for
    outside-authored replies — ignoring `partner_ids` and incoming To/Cc — or `partner_ids`
    when staff replies directly on their own sent forward; `action_send` posts one-off with
    `parent_id`, `notify_skip_followers=True`, `mail_post_autofollow=False`,
    `mail_create_nosubscribe=True`, `mail_post_autofollow_author_skip=True`, and
    `is_riverflow_forward=True`, and still calls `_riverflow_mark_reviewed_up_to()`.
  - *Forward side-conversation isolation (`models/mail_thread_send_email.py`):*
    `mail.thread._message_create` propagates `is_riverflow_forward=True` onto any
    non-internal `email`, `comment`, or `email_outgoing` reply whose `parent_id` carries
    `is_riverflow_forward=True` (incoming e-mail replies match the forwarded `mail.message`
    through `_get_parent_message`). `_message_compute_parent_id` skips forward messages on
    flat-thread fallbacks (no explicit `parent_id`), so later transitions, Log notes, and
    separate forwards never attach under an earlier forward chain. `_notify_get_recipients`
    drops followers with `share=True` that are not in explicit `partner_ids` when
    `is_riverflow_forward=True` and `notify_skip_followers` is not set, so incoming forward
    replies reach internal staff followers and the responsible team channel without leaking
    to existing external followers. `_notify_by_email_get_base_mail_values` isolates
    `References` headers per forward chain (at most 3 forward-chain `parent_id` ancestors
    plus the message) and excludes forward message IDs from main-thread `References`.
  - *Forward:* "To" starts empty; `body` holds the signature plus all public incoming and
    sent e-mails up to the clicked message newest-first (`_riverflow_forward_history`,
    skipping earlier one-off forwards and their reply chains unless that message itself was
    clicked, and stripping nested reply quotes via `_strip_nested_quotes`); `attachment_ids`
    pre-fills non-inline attachments from that history (`_riverflow_forward_attachments`,
    skipping images referenced by `/web/image/<id>` in the message HTML). Posts one-off with
    `notify_skip_followers=True`, `mail_post_autofollow=False`,
    `mail_create_nosubscribe=True`, `mail_post_autofollow_author_skip=True`, and
    `mail.message.is_riverflow_forward=True` (whitelisted in
    `_get_message_create_valid_field_names`), without changing
    `last_external_message_review_time`.
- **Contacts (`res.partner`)**: Contacts include a **Services** tab, and new
  services created from a contact attach to `commercial_partner_id` (the
  top-level company, or the person when there is no company).
- **Multi-service chatter hook (`_chatter_services`)**: Consumer wizards or
  records that span multiple child services (such as credential wizards) can
  override `_chatter_services()` to surface pages of related child services.
- **Recipient checks:** `riverflow.mail.send.mixin` (`_riverflow_check_email_recipients`).
- **Edited text on a team or deadline change:** `subject_last_rendered` and
  `body_last_rendered` on `riverflow.service.email.sender.wizard`; `onchange_supply_fields`
  keeps what differs from them (the text compared without markup).
- **JS:** `static/src/components/chatter_send_email/` (`Send Email`, inline `riverflow-reply`
  as **Reply All** at sequence `15`, inline `riverflow-forward` as **Forward** at sequence
  `20`, Odoo's `reply-all` and `forward` hidden on a record with Send Email or note-only,
  Send message hidden while the thread loads).
- **Tests:** `riverflow/tests/test_chatter_send_email.py`, hoot
  `riverflow/static/tests/chatter_send_email.test.js`, two tests in
  `rivercreds/tests/test_credential_wizard.py`.
