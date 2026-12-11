# Send message in the chatter: one structure for every e-mail that staff send

*Plan, 8-Nov-2026. Status: built; merged on 9-Nov-2026 into otenydoo `main` `f71c1f1`
and radar `dev` `8388b91e3`; user guide and reference:
[chatter-send-email.md](../references/chatter-send-email.md). Modules: riverflow (otenydoo) for the structure; crewradar for
the services on a top-level contact (§ 5 D); rivercreds for the credential wizard. Decisions:
Ries set the structure on 8-Nov-2026 (§ 5) and answered four interviews (§ 4); no
question is open. § 7 is the inventory of every kind of staff e-mail and its home. Goal
(Ries, 8-Nov-2026): one plan with one style for every Send message function. Built on
8-Nov-2026 on `feat/send-message` (radar and otenydoo), § 9; test to-do
[BC 10487893479](https://3.basecamp.com/5527227/buckets/38887735/todos/10487893479).
Basecamp:
[BC 10487142172](https://3.basecamp.com/5527227/buckets/38887735/todos/10487142172)
(the messages that reached no one, training first). Fix built on 10-Nov-2026 in otenydoo
`main`: a follow-up to an e-mail that the writer sent (§ 10). Follow-up built on
7-Dec-2026 in otenydoo `main` (`d8f497a`, `riverflow` `19.0.1.1497`; on production since
7-Dec-2026) after Ries interviewed Kajal Raghoe (Operations NL): **Forward** with full
e-mail history, **Reply All** label, and the full signature on every reply and forward
(§ 11); test to-do
[BC 10581384791](https://3.basecamp.com/5527227/buckets/38887735/todos/10581384791).
Follow-up built on 8-Dec-2026 in otenydoo `main` (`fe3b6d1`; pinned in radar `32726f958`; on
production since 8-Dec-2026): replies in a forward side-conversation stay separate from the main
thread (§ 12); Basecamp
[BC 10586847023](https://3.basecamp.com/5527227/buckets/38887735/todos/10586847023) (in Test).*

## 1. Why

On 27-Oct-2026 Dolf wrote a request for the Rijnvaartverklaring to the skipper Teunis with
**Send message** on the service Collect Rijnvaartverklaring (Lansingh). The "To" field was
empty, so the composer showed "To: Followers only". Dolf was the only follower, and Odoo
never notifies the author. Odoo saved the message, sent no e-mail and showed no warning. In
the last 180 days, 11 Send messages went to no one in this way (the list is in BC
10487142172). Dolf probably expected Send message to reach the ship's contact.

Send message lets the user send an e-mail that the record does not guide: the user must
know who follows the record, and nothing shows where the message goes. On a riverflow
record the workflow already has the e-mail paths. This plan replaces Send message with one
structure that uses them, gives every kind of staff e-mail one home (§ 7), and adds the one
home that is missing: services on a top-level contact (§ 5 D).

## 2. What exists today (checked 8-Nov-2026)

- **The composer.** Send message e-mails the names in "To" and every follower that gets
  Discussions, except the author. With an empty "To" the field shows "Followers only"
  (`mail/static/src/core/web/recipients_input.js`). A name in "To" does not become a
  follower on our models (`mail_thread.py`, `message_post`: only `_mail_thread_customer`
  models subscribe the "To" names).
- **Reply on a message.** In the chatter, the Reply action exists only on a note, and it opens
  Log note (`message_actions.js`, `reply-to`; `canReplyTo` is true only in Discuss). So the
  chatter has no other way to answer an incoming e-mail than Send message.
- **Who becomes a follower.** The Send Email wizard posts with `mail_post_autofollow=True`,
  so every recipient of a transition e-mail becomes a follower
  (`riverflow_service_email_sender.py`, `_send_email`). The sender of an incoming e-mail
  becomes a follower when Odoo knows the contact (`mail_thread.py`, the mail gateway).
- **Incoming e-mail.** `riverflow.mail.thread.review.mixin` is on every riverflow record
  (`riverflow.service`, `crewradar.log.entry`, `hr.employee`, `crewradar.site`,
  `rivercreds.credential`). Its field `message_from_external_sender_ids` holds the messages
  that the mail gateway posted (created by the system user), that is the incoming e-mails.
  Mark as Reviewed works on them.
- **The Send Email wizard** (`riverflow.service.email.sender.wizard`) works only on a
  `riverflow.service` and only as a transition. Its default recipients are the followers
  that get Discussions, the current user included (`_followers_as_recipients` →
  `riverflow.service._get_default_recipients`); a mail template adds its `partner_to`. It
  refuses a send without a recipient ("Please select at least one recipient."), but the
  writer alone counts as a recipient. It also applies `riverflow.restrict_email_recipients_to`
  and checks that each recipient has an e-mail address.
- **Colleague message copy.** A staff message to a colleague of another team, by "To" or by
  an @mention, is also posted in that colleague's team channel. It covers Send message and
  Log note alike (`riverflow/models/mail_thread.py`, `_colleague_copy_teams`).
- **The chatter seam.** riverflow already sends a per-record value to the chatter through
  `_thread_to_store` and `requestList` (`unreviewedMessageCount`,
  `static/src/components/chatter_review/chatter_review_patch.js`).
- **Transitions that send e-mail.** The actions whose wizard sends e-mail are "Send Email
  Action" and "Generate & Email" (`riverflow.service.email.sender.wizard`), "Request
  Appointment" (inherits it), "Send Permit + Letter" and "Request Return" (post with
  `partner_ids`). No field marks such an action today. 15 workflows use them: Send Email,
  Taxi Supply Order, Arrange Work Permit, Arrange AUV Contract, Arrange and Send Document,
  Receive and Send Ship A1, Receive and Send Employee A1, Inform Employee Travel Plan, Renew
  Passport, Send Notification, Arrange MFNL Notification, Arrange TFT Contract, Work Permit
  Handover, Collect Unpaid Leave Request, Collect Work Permits at AB.
- **The credential wizard** offers pages only from the service's own chatter
  (`rivercreds_credential_wizard.py`, `service.message_ids`).

## 3. How Send message is used (`crmain`, 7-Nov-2026)

Send messages written by staff in the last 180 days, per model:

- `riverflow.service`: 1,002. 860 reached an outside party, 132 reached only colleagues, 10
  reached no one.
- `account.move`: 962. About 880 come from Odoo's invoice Send button ("Here is your
  invoice" or "credit note", with the PDF), not from the chatter. 48 are payment reminders
  that finance (Gabriele) writes in the chatter with the client in "To". About 15 are
  questions about a payment. The client follows 881 of the 882 customer invoices of these
  180 days, and 32 replies of clients came in on 23 invoices.
- `hr.employee`: 51, all reached an outside party.
- `res.partner`: 2 (questions to the colleague Bas). Over all time 75, of which 63 are one
  yearly letter to the clients in Q1-2026 ("Geachte klant, eenmaal per jaar moeten wij aan
  de Duitse autoriteiten …"), written with the client in "To". 3 replies came in on
  contacts in 180 days. Only 1 of the 500 active companies has an outside follower.
- `crewradar.log.entry`: 1 (it reached no one). `rivercreds.credential`: 0, and 6 over all
  time, the last on 15-Apr-2026; no credential has an outside follower, and no incoming
  e-mail ever reached one.

On services, the outside parties are mostly manning agencies (ODI, Quncrew), taxi and
transport suppliers (Munckhof, Taxi Botlek, ATS Taxi) and skippers. Per workflow: Taxi
Supply Order 502 sends, Send Email 355, Arrange AUV Contract 42, Inform Employee Travel Plan
29, Arrange MFNL Notification 18, Collect Rijnvaartverklaring 17 (15 of them with a name in
"To"), Arrange TFT Contract 14, the rest under 11. A sample shows replies to a supplier's or
an agency's e-mail, and messages between Operations NL and HR ("Hi Kajal, the B&B
confirmed").

So most Send messages are replies in a conversation that a transition e-mail started. A
structure without a reply would remove the main use. The first concept (hide Send message
when the workflow has an e-mail transition) did that; Ries replaced it with § 5.

## 4. Decisions (Ries, 8-Nov-2026)

1. **One structure replaces Send message** on riverflow records: the first e-mail goes
   through an e-mail transition, a reply through an ad-hoc reply wizard (§ 5).
2. **The fallback service.** When the current state has no e-mail transition and no e-mail
   went out from the record yet, the button offers it (§ 10 adds the second condition): Radar creates a blank service of the workflow Send Email (a child service on a
   service, a service on a log entry, an employee or a ship) and opens its Send Email wizard
   at once, with no recipient filled in. An error alone would send the user to Outlook, and
   the e-mail would not be on the Radar.
3. **No plain e-mail next to the workflow.** When the state has e-mail transitions, the
   button offers only those, also when each of them sends a document (Send AUV). A user
   has no reason to bypass the workflow, and no case shows the need. A user who needs
   another e-mail adds a separate service (Ries, 9-Nov-2026; the first build offered an
   "Other e-mail" here).
4. **A reply marks the incoming e-mails up to the replied one as reviewed**, because the
   reply shows that the user read them.
5. **Colleagues write a Log note with an @mention** on every riverflow record. The colleague
   is notified, the copy to the colleague's team channel works the same, and no outside
   follower gets the message.
6. **The writer is never a recipient.** No e-mail wizard puts the writer in the default
   recipients, and none counts the writer for "at least one recipient". This holds for
   every e-mail transition, not only the new paths.
7. **The credential wizard also offers the pages of the child services**, so a document that
   comes back on a child Send Email service reaches the parent's upload without a download.
8. **The change lives in riverflow**, next to the colleague message copy and Mark as
   Reviewed. The "reaches no one" error of BC 10487142172 lives there too.
9. **A credential shows no Send Email button, only Log note.** A credential is a document
   record, not a conversation (§ 3). An e-mail about it goes from its service
   (`service_id`) or its holder (`holder_employee_id`, `holder_site_id`).
10. **Invoices keep Odoo's Send message.** In an Odoo setup the invoice is the place where
    finance and the client discuss it: the invoice e-mail makes the client a follower, and
    the client's reply comes back into the invoice's chatter (§ 3: the client follows 881 of
    882 invoices; 32 replies on 23 invoices). Dolf's mistake cannot happen there, because
    the client follows. The "reaches no one" error sits in the chatter composer, not in
    `message_post`, so it never stops the invoice Send button or a message that code posts.
11. **Recipients stay the job of the Send Email wizard** (Ries' push-back on a list of
    contacts from the context). This plan does not extend how recipients are collected. The
    reply wizard reuses the wizard's recipient rules through one shared mixin, so a later
    change to how recipients are collected (for example from the ship's contacts of BC
    10407809799) is made in one place for both wizards. The only reply-specific default is
    the addressee of a reply: the sender and the known To and Cc of the e-mail replied to.
12. **No ad-hoc e-mail in a contact's chatter.** A chatter is one thread, and its subject is
    the record's name. An ad-hoc e-mail to a contact is its own conversation with its own
    subject, so it does not belong in the contact's chatter. A contact gets Send Email
    through services on its top-level contact instead (decision 14).
13. **One conversation is one record with its own subject.** This is the principle behind
    decisions 2, 9, 10 and 12. On a riverflow record a new e-mail goes out through a
    service (the e-mail transition of the service, or the fallback service), so each
    conversation gets its own thread and subject. An invoice is itself such a record. A
    reply stays in the thread where the incoming e-mail arrived.
14. **Services on a top-level contact are part of this plan** (Ries, 8-Nov-2026). A
    top-level contact becomes a subject record of services, as a log entry, an employee and
    a ship are, so a request that names a client (the yearly confirmation for the German
    authorities, § 7 kind 7) has one home per client and not one per ship. On a contact,
    Send Email works as on a riverflow record (§ 5 D).
15. **Every top-level contact, no "client" rule** (Ries, 8-Nov-2026). Radar has no field
    "client", and a rule that guesses one (for example "on a ship's contact list") is vague
    and misses contacts. A *top-level contact* is a contact without a parent company
    (`parent_id` empty): a company, or a person who is not part of a company. Odoo names it
    the commercial partner (`commercial_partner_id`). On `crmain` there are 1,315 active
    ones: 493 companies and 822 persons.
16. **The yearly confirmation goes out in Q1-2027 as a Send Email service on each client,
    with a mail template.** It needs no new workflow. Its own yearly workflow (a request, a
    reminder, the upload of the signed confirmation), the move of KvK and VAT from the ship
    to the client, and a credential scope "client" belong to the track "Ship and client
    onboarding" (BC 10376869542), because they are about documents, not about Send message.
17. **A contact with an incoming e-mail shows the reply wizard**, so the reply stays in the
    thread where the e-mail arrived (decision 13) and does not go out from Outlook.
18. **No new door to a root Send Email service.** Radar › New › New Service › Send Email
    stays the way for the rare e-mail without a record (§ 7 kind 10); the chatter of the
    record stays the first door.
19. **The reply screen keeps the subject editable** (Ries, 8-Nov-2026). A reply comes back
    into the same chatter whatever its subject, because Odoo routes an incoming e-mail by its
    `References` and `In-Reply-To` headers (`mail_thread.py`, `message_route`). A new
    subject does start a separate conversation in Outlook and Gmail, which group by subject;
    the writer chooses that.
20. **A follow-up keeps its subject when the template is switched** (Ries, 8-Nov-2026). When
    the record already has an e-mail conversation, a template that the user picks in the
    Send Email wizard brings its body but keeps the current subject, so the e-mail stays in
    the recipient's conversation. The screen still opens with the subject of the
    transition's own template, so a reminder keeps its "Reminder" subject. The user can
    still edit the subject. Built in `riverflow.service.email.sender.wizard`
    (`has_email_conversation`, `subject_filled`, `onchange_email_template_id`).

## 5. The structure (draft)

The chatter of a riverflow record (not a credential, decision 9) and of a contact (§ 5 D)
shows **Send Email** in the place of Send message. What it does depends on one question: has the record an incoming
e-mail?

**A. No incoming e-mail yet: the first e-mail.** The e-mail goes through an e-mail
transition of the current state, so the workflow records that it went out.

- An action that sends e-mail gets a flag, `sends_email` on `riverflow.transition.action`.
  riverflow sets it on its two actions; each module sets it on its own actions (Request
  Appointment, Send Permit + Letter, Request Return in crewradar_cuneus_sign). A transition
  such as "Sent already", which sends nothing, keeps the default action and is not flagged.
- The chatter button lists the flagged transitions that leave the current state (for
  example Resend, Send Reminder, Request Appointment, Request Pickup) and opens the chosen
  one. With one transition it opens it at once.
- With none, and an e-mail already went out from the record to an outside contact (a
  Registered Taxi Supply Order after Order Now), the button opens the reply screen on the
  newest such e-mail, as Reply All does in a mail program (§ 10).
- With none and no e-mail sent yet (Collect Rijnvaartverklaring today, a log entry, an
  employee, a ship), the button offers the fallback service (decision 2). With e-mail
  transitions, the list holds only those (decision 3).

**B. An incoming e-mail exists: the reply.** An ad-hoc reply wizard sends the reply. It is
not a transition: the state and the deadline stay as they are.

- It opens from the chatter button (a reply to the newest incoming e-mail) and from a Reply
  action on each incoming e-mail in the chatter (a reply to that e-mail).
- Its "To" starts with the sender of that e-mail and the known contacts in its To and Cc,
  without the writer and without staff (decision 11). The user can change it as in the Send
  Email wizard.
- It posts the reply as an e-mail on the record, with the incoming e-mail as parent, the
  subject "Re: …", and `mail_post_autofollow`, so the recipients follow the record. It
  marks the incoming e-mails up to the replied one as reviewed (decision 4).
- It works on every riverflow record, not only on a service, so it is its own transient
  model on `res_model` and `res_id`. It shares the sending rules with the Send Email wizard
  (the recipient checks, `riverflow.restrict_email_recipients_to`, the sanitizing, the
  signature) through one mixin, so the two cannot drift apart.

**C. Outside the structure.**

- Colleagues write a Log note with an @mention (decision 5).
- Invoices keep Odoo's Send message, with the "reaches no one" error (decision 10).
- A credential shows no Send button, only Log note (decision 9).

**D. Services on a top-level contact** (decisions 14 and 15).

- *Which contacts.* Every top-level contact. A service on a person of a company goes on the
  company, so Send Email on that person creates the service on the company.
- *riverflow.* Nothing new: a service holds any subject by `res_model` and `res_id`, and a
  template limits its subjects with `allowed_subject_model_ids`. The fallback service is a
  blank service, not made from a template, so no subject limit applies to it; a template
  that must go on a contact lists `res.partner` in `allowed_subject_model_ids`.
- *crewradar.* The form of a top-level contact gets a Services tab with Add Service, as
  `crewradar.site` has (`service_ids`, the caption, the count). A service on a contact
  takes the company of the contact (`_get_subject_company`). The Radar shows the contact's
  name as the subject, as it shows a ship's name.
- *Send Email on a contact.* A contact has no workflow, so path A has no transition: Send
  Email offers the fallback service on the top-level contact (decision 2). An incoming
  e-mail on that service follows path B there. An incoming e-mail on the contact itself
  (an answer to an old message) gets the reply wizard on the contact (decision 17).
- *Not in this plan:* where a document lives and a credential scope "client"
  (decision 16).

## 6. Edge cases

1. **Two or more e-mail transitions in one state** (Arrange Work Permit, Not Started:
   Request Appointment and Request Pickup): the button lists them, and the user picks one.
2. **An e-mail transition that sends a document.** In Arrange AUV Contract, Not Started, the
   only e-mail transition is Send AUV, which renders and sends the contract. The button
   opens Send AUV; it offers no plain e-mail next to it (decision 3).
3. **A transition with a gate.** Send AUV refuses when a required field is empty. The chatter
   button then shows the same error as the header button. No new rule.
4. **A state that the bot owns** (`is_owned_by_bot`, Arrange MFNL Notification): a person
   does not run the bot's transitions there, so the button falls back as with no transition.
5. **An e-mail transition went out, and no reply came yet.** Path A applies again. When the
   state still offers Resend or Send Reminder, the user sends it, and the workflow records
   it. When the state offers none (an end state such as Registered), the button replies to
   the e-mail that went out (§ 10).
6. **An incoming e-mail that is not part of a conversation** (a bounce, an auto-reply, a
   copy that the team-channel rules posted): the reply wizard proposes its sender. A bounce
   already opens its own review service. No new rule.
7. **A reply that carries a document** to a child Send Email service: decision 7 makes the
   pages reachable from the parent's credential wizard.
8. **Colleague messages on a record with outside followers.** Today a Send message "to the
   colleague" on such a record also e-mails the agency or the supplier. With Log note and an
   @mention for colleagues (decision 5), this stops.
9. **The fallback service starts with an empty "To"** (decisions 2 and 6). It opens only on a
   record from which no e-mail went out yet (§ 10), so no earlier recipient is lost. The
   user picks the contact; the wizard refuses a send without one. Help to find the right contact is the
   later topic of decision 11.
10. **Bots and code** post with `message_post` and do not use the chatter button. No change.
11. **Staff and team contacts are top-level contacts too** (15 active contacts belong to a
    user). Decision 15 makes no exception: Send Email there creates a Send Email service, as
    on any contact.

## 7. Inventory: every kind of staff e-mail and its home

*Source: `crmain`, 7-Nov-2026, staff messages of the last 365 days with the subtype
Discussions, outside Discuss. Each kind gets one home, and the pit of success is the path
that the screen offers first.*

1. **Transition e-mails** (8,746 on services): Send Email, Order Now, Send AUV, Request
   Appointment and the other e-mail transitions. *Home:* the service, through its workflow.
   No change, except decision 6 (the writer is never a recipient).
2. **Replies in a conversation that a transition started** (about 860 on services in 180
   days; agencies, suppliers, skippers). *Home:* the same service, through the reply wizard
   (§ 5 B).
3. **Replies that staff write from their own mailbox** (248 on services, 11 on employees, 7
   on invoices, 4 on contacts, 1 on a log entry). The mail gateway posts them into the
   thread they answer. *Home:* that thread. No change.
4. **Messages to colleagues** (132 on services in 180 days, and most of the few on contacts
   and credentials). *Home:* a Log note with an @mention on the record (decision 5).
5. **A new e-mail about a service, a log entry, an employee or a ship** (Dolf's request; on
   employees 104 in the year: "please sign the General Terms", an enrolment for the exam,
   the letter about an A1 document, a taxi time, a note to the agency KMS). *Home:* the e-mail
   transition of the service, else a Send Email service on that record (§ 5 A). A kind that
   comes back often (the A1 letter to the employee, the General Terms) is a candidate for its
   own transition later; this plan does not build those.
6. **Invoice e-mails** (about 880 from the invoice Send button in 180 days, 48 payment
   reminders, about 15 questions). *Home:* the invoice and Odoo's Send message
   (decision 10).
7. **The yearly confirmation for the German authorities** (63 in Q1-2026, on the client
   companies). The client signs it and sends it back ("Hierbij retour"), so it is a yearly
   document request, not an ad-hoc e-mail. *Home:* a Send Email service on the client's
   top-level contact (§ 5 D), one per client, from Q1-2027 on (decision 16).
8. **A conversation about a client's contact data** (Luboil: two questions to the colleague
   Bas, and 3 replies of clients on contacts in 180 days). The questions to Bas are kind 4.
   A new e-mail to the client goes through a service on its top-level contact (§ 5 D). An
   incoming reply on a contact gets the reply wizard there (decision 17).
9. **Credentials** (4 in the year, all to colleagues or a remark). *Home:* Log note
   (decision 9).
10. **An e-mail with no record at all.** 10 root Send Email services exist (no subject
    record), made through Radar › New › New Service › Send Email; 4 in the last year, and
    most are tests ("Testbericht", "Test email Ries/Kirsten/Fred"). The others had a record
    that fits: "Send Pension Fund info to employee" (the employee), "Book Hotel" (the log
    entry). *Home:* the record that fits; else Radar › New › New Service › Send Email
    (decision 18).

## 8. Open questions

None. Q1 to Q12 were answered on 8-Nov-2026 (decisions 2 to 5 and 9 to 18).

## 9. Build (8-Nov-2026, `feat/send-message`)

What was built, by module:

- **riverflow.** The flag `sends_email` on `riverflow.transition.action` (set on Send Email
  Action). `models/mail_thread_send_email.py`: the mode per record
  (`_riverflow_chatter_email_mode`, sent to the chatter as `riverflowEmailMode` with the ids
  of the incoming e-mails), `action_riverflow_send_email`, `action_riverflow_reply` and the
  fallback service. `riverflow.mail.send.mixin` holds the recipient rules for the Send Email
  wizard and the reply wizard. New wizards `riverflow.mail.reply.wizard` and
  `riverflow.send.email.choice`. The create mode of the transition wizard starts a new
  record in the transition's from-state, so the fallback service is made only on Send.
  Services on a top-level contact: `service_ids` and a Services tab with Add Service on
  `res.partner`, for service readers. JS: `chatter_send_email_patch.js` (the button, the
  Reply action, the guard on Odoo's Send message).
- **rivercreds.** A credential is `note_only`; the credential wizard offers the pages of the
  child services (`_chatter_services`).
- **crewradar_sign, crewradar_cuneus_sign.** `sends_email` on Generate & Email, Request
  Appointment, Send Permit + Letter and Request Return, with a post-migrate in 19.0.1.337
  and 19.0.6.348 (the records are noupdate).
- **Tests.** `riverflow/tests/test_chatter_send_email.py` (10 tests); two tests in
  `rivercreds/tests/test_credential_wizard.py`. The full suite ran with 0 failures; the one
  oteny_bot error it found (the contact form read services for a user without service
  rights) is fixed by the group on the Services tab.

Where the build differs from § 5:

- The first build had a selection `email_kind` ("plain" or "document") for the first
  decision 3. The revised decision 3 (9-Nov-2026) made "document" change no behaviour, so
  the flag became the boolean `sends_email` of § 5 A.
- Services on a contact live in riverflow, not crewradar: the Send Email button of a
  contact needs them, and `res.partner` and the services are both riverflow's concern.
- Edge case 4 (a state that the bot owns): the chatter lists the transitions that the form
  header offers, so it follows the header's bot rules; no separate rule.
- Odoo's Reply All and Forward open their own full composer; on a record with Send Email they
  are hidden, so Send Email stays the one door (decision 1).
- The fallback service takes the team of the service, else the writer's home team, because
  the Send Email wizard requires a responsible team.
- The fallback service skips the Start transition of Send Email, so it also applies the action
  context of Start (`riverflow.trans_se_1`). The service then starts as Add Service starts it:
  in crewradar with the template Blank Email (9-Nov-2026, Ries: a contact's Send Email opened
  with an empty Template).
- A change of the team or the deadline on the Send Email screen renders the template again,
  because the text can show them (the signature names the team). Before 9-Nov-2026 this
  overwrote a subject and a text that the user had typed. The screen now remembers what it
  rendered last (`subject_last_rendered`, `body_last_rendered`) and renders again only what
  the user did not change; the text is compared without its markup, because the HTML editor
  rewrites inline styles. Cost: an edited text keeps the signature of the team before the
  change. A template switch still replaces the text.
- The chatter hides Odoo's Send message until the thread data says which button applies, so
  the old button does not flash while a riverflow record loads.


## 10. Fix: a follow-up to an e-mail that the writer sent (10-Nov-2026, built)

**The report.** On 10-Nov-2026 Ka Sin (Operations NL) wanted to tell the taxi supplier a new
pick-up time on the Taxi Supply Order "Panta Rhei |" (service 40791, a child service of AB
Arrange Transport 38077, Anasco). Send Email opened a screen with an empty "To". On service
38024 (E-Ticket, Kajal) the same button opened the reply screen with the agency in "To".

**The evidence (prod, read-only JSON-2 and the audit log; times UTC).** 10:40 Order Now
(Not Started to Ordered) sent message 100818 to Hey Shuttle (Saricam) (1035) and V.O.F.
Weijma Shipping (742); both became followers. 13:45 a Log note "pick up 09:45 oc clock, not
08:30 o clock". 14:08 Confirmed, then Register, so the state is Registered. About 14:14 Send
Email; no Send Email child service exists, so the screen was cancelled. The supplier never
e-mailed back. Service 38024 has two incoming e-mails from ODI, so it took path B.

**The cause.** `action_riverflow_send_email` knows a thread to answer only when an e-mail
came in (path B). Registered offers Return to Confirmed and Cancel, and neither sends
e-mail, so the button fell to the fallback service of decision 2: a new thread with a new
subject and an empty "To". Edge case 5 assumed that the state after an e-mail transition
still offers Resend; an end state does not. Every Taxi Supply Order ends in Registered, the
workflow with the most sends (§ 3). The fallback also breaks decision 13: the follow-up
belongs in the thread where the order went out.

**The fix (riverflow).**

1. **Send Email replies to the record's own last e-mail.** The order of the button becomes:
   an incoming e-mail opens the reply screen on it (path B, as today); else an e-mail
   transition of the state opens (path A, as today); else, when an e-mail already went out
   from the record to an outside contact, the reply screen opens on the newest such e-mail;
   else the fallback service opens (decision 2). Such an e-mail is a message of the record
   with the subtype Discussions whose recipients (`partner_ids`) hold at least one contact
   that is not staff. This covers e-mails of a transition, of the reply screen, of Odoo's old
   Send message, and replies that a colleague wrote from their own mailbox. A transition
   keeps priority over this reply, so a state with Re-order or Resend still records the
   resend in the workflow (edge case 5).
2. **The reply screen also takes the recipients of the message.**
   `_riverflow_reply_recipients` adds `message.partner_ids` to the sender and the known To
   and Cc. On an e-mail that went out these are the people it went to: the template's Cc is
   among them, because the Send Email wizard turns `partner_to`, `email_to` and `email_cc`
   into partners. On an incoming e-mail they are the known To and Cc contacts already, so
   nothing changes there. The writer and staff stay out (decisions 5 and 6).
3. **The Reply arrow also shows on an e-mail that went out from the record**, not only on an
   incoming one. `action_riverflow_reply` accepts such an e-mail, and the chatter gets its
   ids next to `riverflowIncomingEmailIds`. This gives back what the hidden Odoo Reply All
   gave (§ 9): a reply to any e-mail of the thread.
4. **Tests** in `riverflow/tests/test_chatter_send_email.py`: a service sent an e-mail and
   stands in a state without an e-mail transition; Send Email opens the reply screen on that
   e-mail with its recipients and without the writer, and no fallback service. Controls: a
   state with an e-mail transition still opens it; a record with only a Log note or only an
   e-mail to a colleague still gets the fallback service. A hoot test for the Reply arrow
   on a sent e-mail.
5. **The user guide** [chatter-send-email.md](../references/chatter-send-email.md) has the
   new rule.

**Built (10-Nov-2026).** `_riverflow_sent_emails()` in `models/mail_thread_send_email.py`
(the sent e-mails, also sent to the chatter as `riverflowSentEmailIds`);
`action_riverflow_send_email` replies to the newest one after the e-mail transitions;
`action_riverflow_reply` accepts it. The rule "not staff" is one method,
`_riverflow_outside_contacts` on `riverflow.mail.send.mixin`, used by the sent e-mails and
by the reply recipients. The reply recipients add `message.partner_ids`. JS: the Reply
arrow also shows for `riverflowSentEmailIds`. Tests: three new Python tests and one hoot
test; the two main ones failed on the old code and pass on the new. `riverflow` and
`rivercreds` ran 841 tests with 0 failures, and all hoot suites passed.

**Checked: it works as Reply All in a mail program.** In Outlook and Gmail, Reply All on an
e-mail in Sent addresses the original To and Cc, without the writer, with the subject
"Re: …", in the same conversation. The fix does the same:

- *Recipients.* Odoo's own Reply All, which § 9 hid, proposes `partner_ids` and the author
  of the message plus its incoming To and Cc (`mail/models/models.py`,
  `_message_get_suggested_recipients_batch`, `reply_message`). Fix item 2 gives the reply
  screen the same set; then it removes the writer and staff, which a mail program does not
  do for staff (decision 5).
- *One conversation for the recipient.* The reply is posted with the sent e-mail as parent,
  subject "Re: …". Odoo puts the message ids of the last three public messages of the record
  in the `References` header (`mail_thread.py`, `_notify_by_email_get_base_mail_values`),
  so the supplier's mail program files the follow-up under the order e-mail. Every
  recipient sees the others in "To" (`X-Msg-To-Add`), as in Reply All.
- *The answer comes back.* The supplier's answer carries those `References`, so the mail
  gateway posts it on the same service (`message_route`), and it becomes an incoming e-mail
  for path B.

**A fact to check in the data, not in the code.** The e-mail address of the contact Hey
Shuttle (Saricam) is `kirstenmax@cuneuscrew.eu`, a Cuneus address, and V.O.F. Weijma Shipping
(`Florisweijma@hotmail.com`) also got the order. The follow-up goes to the same people as
the order.


## 11. Follow-up: Forward, Reply All label, and signature on every reply and forward (7-Dec-2026, built)

**The report and interview.** On 7-Dec-2026 Operations NL reported that **Reply All** and
**Forward** were gone from the chatter (screenshot on a taxi service for Progresso, showing
the incoming confirmation from ATS Taxi with `Send Email`, `Log note`, and our inline
`Reply` arrow). Code and git history showed that `chatter_send_email_patch.js` hid Odoo's
`reply-all` and `forward` on 9-Nov-2026 (§ 9) so every e-mail stays inside `riverflow`'s
recipient rules; nothing in the 4-Dec-2026 release changed them. Ries interviewed Kajal
Raghoe (Operations NL, 7-Dec-2026, 13:36) to check what Operations NL needs in daily work.

**Interview summary and transcript (Dutch, 7-Dec-2026, 13:36):**

- **Reply All without quoted thread, but always with signature.** Ries explained that people
  in an ongoing thread already received the earlier e-mails, so a reply sends only the new
  message. Kajal accepted that, on condition that every reply includes the staff signature
  (*"Ja, maar we moeten wel onze handtekening erbij houden... Ja, bij iedere reply moet dat
  wel"*).
- **Forward is required for two daily cases.** First, a skipper says he did not receive an
  e-mail, so Operations NL must forward it to him alone without e-mailing the other parties
  in the thread. Second, the Manila office (Ronald) frequently asks whether a crew member
  already received an e-mail, and Operations NL wants to click **Forward** and send it to
  him one-off (*"hier, alsjeblieft"*).
- **One-off delivery, no follower pollution, full e-mail history.** Ries and Kajal agreed
  that a forwarded e-mail goes only to the chosen recipients, does not notify existing
  followers, does not add the forward recipient as a follower, and includes the full e-mail
  history (*"En in die forward moet dan ook die hele historie erin?" — "Ja."*).

<details>
<summary>Transcript (Dutch, 7-Dec-2026, 13:36, Ries Vriend &amp; Kajal Raghoe)</summary>

- **Ries:** Weet je wat het is, deze mensen zitten al in die vorige mails, hè, want het is een vervolg. Mensen krijgen steeds een mailtje. Als hier wat gebeurt, krijgen zij een mail. Dus zij krijgen, als je nu reply doet en jij zegt "okiedokie", dan krijgen ze alleen maar "okiedokie" als antwoord, en geen [vorige mail].
- **Kajal:** Ja, maar we moeten wel onze handtekening erbij houden, want...
- **Ries:** Bij iedere reply wil je dat?
- **Kajal:** Ja, bij iedere reply moet dat wel, want...
- **Ries:** Weet je of dat ook zo was of is dat nieuw? Ik denk dat dat misschien nieuw wordt, maar dat weet ik niet zeker. Maakt mij niet zoveel uit hoor, het is alleen meer als we steeds...
- **Kajal:** Nee, maar die moet er wel bij komen te staan. En stel je voor een schipper zegt "ja, ik heb die mail niet gehad" op de een of andere manier...
- **Ries:** Dan wil je echt die tekst eronder.
- **Kajal:** ...moet ik hem wel gewoon kunnen forwarden. Want ik kan dit nu niet doorsturen. Hieronder stond *Forward* toen al...
- **Ries:** Ja, die ga ik toevoegen. Ja. Maar je wil hem niet dan nog een keer replyen met hem erbij, want dan komt hij in die hele berichten erbij, en dan stuurt hij naar iedereen, en dat is het vervelende. Je zou dus reply kunnen doen, en dan iedereen weghalen tijdelijk...
- **Kajal:** Ja, dat kan, maar nee.
- **Ries:** ...en dan die ene weer erbij die het gemist heeft.
- **Kajal:** Nee, ik wil gewoon *Forward*. Want wij krijgen te veel vragen nu ook vanuit Manila, want Ronald die zit overal op, en zegt hij "heeft die en die dit al gehad?" En dan willen we gewoon *Forward*: hier, alsjeblieft.
- **Ries:** En dan doe je — als je dat bijvoorbeeld naar Ronald doet, dan gaat hij niet mee doen in alle followers...
- **Kajal:** Nee.
- **Ries:** ...hij is gewoon even eenmalig dat hij dat dingetje krijgt. En in die forward moet dan ook die hele historie erin?
- **Kajal:** Ja.
- **Ries:** Ja, dan snap ik wat je wil.
- **Kajal:** Oké.
- **Ries:** Merci.

</details>

**Verified against the code and `crmain` data (7-Dec-2026):**

- **Why the signature was missing on screen and incomplete on send.** Today
  `riverflow.mail.reply.wizard` opens with an empty `body` and posts with Odoo's default
  `email_add_signature=True`. Odoo's `mail.mail_notification_layout` then appends
  `<div>-- <br/>{author_user.signature}</div>` invisibly at send time (`mail_thread.py`,
  `_notify_by_email_prepare_rendering_context`). That has three faults: the writer sees no
  signature in the dialog or in the chatter (staff have been typing `"Met vriendelijke
  groet, ..."` by hand, e.g. messages `104057`, `104123`, `104476` on `crmain`); every user
  signature already starts with `--`, so Odoo prints a double `--`; and it omits the team
  name and phone number (`responsible_team_id.name` and `.phone`) that every workflow e-mail
  template includes.
- **Why forwarding only the clicked message loses history.** Because `riverflow.mail.reply.wizard`
  does not quote previous messages in Reply All, a later reply on a multi-message thread
  (for example service `41619`, message `104057`) contains only the last short message, not
  the flight details or offer from messages `104055` and `104034`. Assembling the record's
  public e-mail history up to the clicked message solves this without bloating every reply.
- **Why inline images must be filtered from forwarded attachments.** On `crmain`, incoming
  e-mails (such as `105160` on service `42086`) link signature images (`image001.jpg`..`image005.png`)
  in `message_attachment_rel` even though they already render inline in `message.body` as
  `src="/web/image/<id>?access_token=..."`. Real file attachments (such as e-tickets and
  train routes on `105147`) are not embedded in `message.body`.
- **Why removing an attachment chip in the wizard is safe.** Odoo 19's `many2many_binary`
  widget calls `useX2ManyCrud(..., true)` → `list.forget(record)` (`Command.unlink`,
  `web/static/src/views/fields/relational_utils.js`), so removing a pre-filled file from
  the Forward wizard never deletes the original `ir.attachment` on the record, and
  cancelling the wizard leaves zero orphan copies.
- **Why one-off forwards must stay out of the `Send Email` fallback.** Without a marker on
  the posted message, `_riverflow_sent_emails()` would pick a one-off forward (for example
  to an agency contact) as the record's latest sent e-mail and make the top-bar **Send
  Email** button reply to that one-off recipient instead of the record's main conversation.

**The design (module: `riverflow` in `otenydoo`):**

1. **Label `riverflow-reply` as `Reply All`.** Keep its icon (`fa fa-reply`, sequence 15) on
   incoming and sent e-mails. Change its action tooltip and wizard title from **Reply** to
   **Reply All**. Keep its behavior unchanged: no quoted previous thread in the reply body,
   `mail_post_autofollow=True`, and marks incoming e-mails up to the replied message as
   reviewed.
2. **Pre-fill the full signature in `riverflow.mail.reply.wizard` (for both Reply All and
   Forward).** Build the signature in a generic helper on `riverflow.mail.reply.wizard` from
   the writer's `res.users.signature` (when not empty) plus the team contact's `name` and
   `phone` (`record.responsible_team_id` when present on the record, else
   `env.user.home_team_id.partner_id`), matching the layout used by workflow e-mail
   templates. Place a blank line above the signature in `body`, and pass
   `email_add_signature=False` to `message_post` so Odoo never appends a second signature or
   double `--`. Store the rendered default body (`body_default`) so Reply All mode still
   refuses to send with `"Write the reply first."` when the user typed no text above the
   signature; Forward mode allows sending with no extra note above the forwarded history.
3. **Add `mode` (`"reply"` / `"forward"`) to `riverflow.mail.reply.wizard` and
   `action_riverflow_forward(message_id)` to `mail.thread`.** Keep one transient model so
   Reply All and Forward share `riverflow.mail.send.mixin` (empty `To` refused, writer alone
   refused, missing e-mail address refused, `riverflow.restrict_email_recipients_to`
   applied, `no_create: True`).
   - **To:** empty in forward mode.
   - **Subject:** `Fwd: <subject>` (without duplicating an existing `Fwd:` prefix).
   - **Body:** blank line, writer's signature, then the full public e-mail history up to the
     clicked message, newest first. The history includes every incoming and sent outside
     e-mail on the record (`_riverflow_incoming_emails() | _riverflow_sent_emails()`) with
     `(m.date, m.id) <= (clicked.date, clicked.id)`, excluding earlier one-off forwards
     unless the user clicked Forward on that forward itself, and never including Log notes,
     tracking messages, or colleague-only messages. Each entry has a plain header
     (`---------- Forwarded message ----------`, `From`, `Date`, `To`, `Subject`) and its
     sanitized body. For every entry that has an older entry below it in the history, strip
     Odoo-tagged reply quote blocks (`data-o-mail-quote-node="1"`, `divRplyFwdMsg`,
     `gmail_quote`, `gmail_extra`) so earlier messages are not duplicated, while keeping
     each author's own signature. The user can edit or trim the HTML before sending.
   - **Attachments:** pre-fill `attachment_ids` with the attachments of the messages in the
     forwarded history (newest message first, deduplicated by `id`), skipping inline images
     already referenced via `/web/image/<att.id>` in that message's HTML body. Existing
     attachments stay on the record; any new upload in the wizard moves to `record` on Send.
   - **One-off delivery on Send:** post with `notify_skip_followers=True`,
     `email_add_signature=False`, `is_riverflow_forward=True`, and context
     `mail_post_autofollow=False`, `mail_create_nosubscribe=True`,
     `email_notification_allow_footer=False`. Existing followers receive no e-mail, the
     forward recipients do not become followers, and `last_external_message_review_time` is
     not changed.
   - **View:** hide the collapsed `<details>` preview ("The e-mail you reply to") in forward
     mode because the forwarded history is already in the editable `body`.
4. **Mark one-off forwards on `mail.message`.** Add `is_riverflow_forward = fields.Boolean(default=False)`
   on `mail.message` (no migration needed). In `action_riverflow_send_email()`, the fallback
   to the record's own last sent e-mail skips messages with `is_riverflow_forward=True` so a
   one-off forward never hijacks the top-bar **Send Email** button. Forwarded messages stay
   in `riverflowSentEmailIds` so a user can still click **Reply All** or **Forward** directly
   on that message in the chatter if needed.
5. **Register `riverflow-forward` in `chatter_send_email_patch.js`.** Show it on the same
   e-mails as `riverflow-reply` (`riverflowIncomingEmailIds` and `riverflowSentEmailIds`,
   when `riverflowEmailMode === "send_email"`), with icon `fa fa-share`, name `"Forward"`,
   calling `action_riverflow_forward(message.id)`. Keep Odoo's built-in `reply-all` and
   `forward` hidden on `send_email` and `note_only` records.
6. **Tests.** Python tests in `riverflow/tests/test_chatter_send_email.py`:
   - Reply All pre-fills the user signature and team name/phone, sends with
     `email_add_signature=False`, and still refuses an unedited body.
   - Forward starts with an empty `To`, `Fwd:` subject, signature, full multi-message public
     history (excluding Log notes and colleague-only messages, stripping nested quotes), and
     non-inline attachments from the history.
   - Forward sends only to `recipient_partner_ids` (existing followers receive no
     notification), does not add the forward recipient as a follower, does not mark incoming
     e-mails as reviewed, sets `is_riverflow_forward=True`, and does not change which
     message the top-bar **Send Email** button replies to.
   - Forward enforces `riverflow.mail.send.mixin` (writer alone and missing e-mail refused).
   - Hoot tests in `riverflow/static/tests/chatter_send_email.test.js`: **Reply All** and
     **Forward** show on incoming and sent e-mails, call `action_riverflow_reply` and
     `action_riverflow_forward`, and Odoo's built-in `reply-all` and `forward` stay hidden.

**Decision Q13 (Ries, 7-Dec-2026):** **Forward** sits inline at sequence 20 right next to
**Reply All** (sequence 15), moving Add Star into `⋮`, so both e-mail actions are one click
away without opening `⋮`.

**Built (7-Dec-2026, `riverflow` in `otenydoo`):**

- `models/mail_thread_send_email.py`: `is_riverflow_forward` on `mail.message` (whitelisted
  in `_get_message_create_valid_field_names`), `action_riverflow_forward`, `_riverflow_forward_action`,
  **Reply All** title on `_riverflow_reply_action`, and one-off forwards filtered out of the
  `Send Email` fallback.
- `wizards/riverflow_mail_reply_wizard.py`: `mode` (`"reply"` / `"forward"`), `body_default`,
  `_riverflow_signature_html` (`res.users.signature` plus `responsible_team_id` or writer's
  `home_team_id.partner_id` name and phone), `_riverflow_forward_history`,
  `_strip_nested_quotes`, `_riverflow_forward_attachments` (skips inline `/web/image/<id>`
  images), one-off `message_post` (`notify_skip_followers=True`, `mail_post_autofollow=False`,
  `mail_create_nosubscribe=True`, `mail_post_autofollow_author_skip=True`,
  `email_add_signature=False`, `is_riverflow_forward=True`), and `email_add_signature=False`
  with unedited-body check on Reply All.
- `wizards/riverflow_mail_reply_wizard_view.xml`: `mode` hidden field, `attachment_ids` right
  below `subject` so attached PDFs stay visible above long forwarded threads, auto-growing
  `body` (`options="{'style-inline': true}"`, fixed `height: 260` removed after the first
  browser walk showed it clipping forwarded messages), and `<details>` hidden in forward mode.
- `static/src/components/chatter_send_email/chatter_send_email_patch.js`: `riverflow-reply`
  renamed to **Reply All** (sequence 15) and `riverflow-forward` (**Forward**, `fa fa-share`,
  sequence 20) registered inline next to it.
- **Tests:** `riverflow/tests/test_chatter_send_email.py` (21 tests total, 0 failed) and
  `riverflow/static/tests/chatter_send_email.test.js` (2 tests, 18 assertions). Full
  `/riverflow,hoot` run on `cr-test`: 0 failed, 0 error(s) of 365 tests (155 hoot tests
  passed).
- **Browser walk on `crmain` (7-Dec-2026):** Verified on service `41619` (`Grevelingen |
  Balitaan | vluchtoptie`, 4-message thread) and service `42086` (`URGENT | Carpe Auroram |
  Pasok | 1 DEC`, 2 real PDFs + 5 inline logo images): inline **Reply All** and **Forward**
  icons without duplicates in `⋮`, full signature with Cuneus logo + `Operations NL` +
  `+31 181 712 314`, empty-reply refusal, 4-message newest-first history with nested quote
  stripped, only the 2 real PDFs pre-filled (no `image001..005`), chip removal + Cancel
  leaving the service's paperclip count at `7`, and zero console or server errors.


## 12. Follow-up: Forward side-conversation stays separate across replies (8-Dec-2026, built)

**Problem.** A one-off **Forward** (§ 11) goes only to its recipient, does not notify
existing followers, and does not subscribe the recipient. When that recipient replies by
e-mail, the reply lands on the same record through `In-Reply-To` / `References`. Before this
change, two leaks happened:

1. Odoo notified every existing external follower on the record as soon as the forward
   recipient replied.
2. When staff clicked **Reply All** on that reply, `riverflow.mail.reply.wizard` filled
   **To** with all To/Cc partners, notified every existing follower, and subscribed the
   forward recipient as a permanent follower. The incoming reply also hijacked the top-bar
   **Send Email** button and appeared in later **Forward** histories of the main thread.

**Decisions (built as recommended, Ries, 8-Dec-2026, BC 10586847023):**

1. **Propagate `is_riverflow_forward = True` down the forward side-conversation.** In
   `mail.thread._message_create`, any non-internal `email`, `comment`, or `email_outgoing`
   message whose `parent_id` points to a message with `is_riverflow_forward = True` inherits
   `is_riverflow_forward = True` (unless the caller explicitly sets `is_riverflow_forward`).
   Because Odoo's `_get_parent_message` links incoming replies by `In-Reply-To` /
   `References`, every round-trip reply in the forward side-conversation carries the flag.
2. **Keep flat-thread fallback posts off forward side-conversations.** In
   `mail.thread._message_compute_parent_id`, when no explicit `parent_id` is passed and
   `_mail_flat_thread` picks a message with `is_riverflow_forward = True`, fall back to the
   newest non-forward message on the record. Workflow e-mail transitions, Log notes, tracking
   messages, and a second independent Forward therefore never attach under an earlier forward
   side-conversation.
3. **Skip existing external followers on incoming forward replies (open question 1: yes).**
   In `mail.thread._notify_get_recipients`, when `is_riverflow_forward = True` and
   `notify_skip_followers` is not set, drop followers with `share = True` that are not in the
   explicit `partner_ids`. Internal staff followers (`share = False`) still receive the
   reply, explicit recipients (such as the external parent author when a colleague replies
   from their own mailbox) stay notified, and `riverflow.mail.thread.review.mixin` still
   copies the incoming reply to the responsible team's Discuss channel and increments
   `unreviewed_message_count`.
4. **Top-bar Send Email skips incoming forward replies (open question 2: yes).**
   `action_riverflow_send_email` filters `not m.is_riverflow_forward` on
   `_riverflow_incoming_emails()` (as it already does on `_riverflow_sent_emails()`), and
   `_riverflow_has_email_conversation` excludes forward messages. Top-bar **Send Email**
   stays on the main conversation, while incoming forward replies remain in
   `riverflowIncomingEmailIds` so staff answers them via the inline **Reply All** button on
   that message.
5. **Isolate `References` headers between the main thread and each forward chain.** In
   `mail.thread._notify_by_email_get_base_mail_values`, a message with
   `is_riverflow_forward = True` puts only its own forward-chain `parent_id` ancestors (up to
   3) plus itself in `References`, and a main-thread message omits any forward-chain message
   IDs. Mail clients thread each side-conversation cleanly, and replies whose `In-Reply-To` is
   missing or rewritten by a mail relay still route to the right side.
6. **Reply All on a forward-thread message stays one-off and marks reviewed.** In
   `riverflow.mail.reply.wizard._riverflow_reply_recipients`, when
   `message.is_riverflow_forward` is `True`, **To** holds only `message.author_id` (outside
   contacts, without the writer) for outside-authored messages — ignoring `partner_ids` and
   incoming `To`/`Cc` — or `message.partner_ids` when staff clicks **Reply All** directly on
   their own sent forward. `action_send` posts with `parent_id`, `notify_skip_followers=True`,
   `is_riverflow_forward=True`, `mail_post_autofollow=False`, `mail_create_nosubscribe=True`,
   `mail_post_autofollow_author_skip=True`, and `email_add_signature=False`, and still calls
   `_riverflow_mark_reviewed_up_to`.
7. **Later Forward of the main thread excludes the side-conversation.** Because every reply
   in the side-conversation carries `is_riverflow_forward = True`, `_riverflow_forward_history`
   already excludes all of them (and their attachments) from any later Forward of a
   main-thread message.

**Built (8-Dec-2026, `riverflow` in `otenydoo`):**

- `models/mail_thread_send_email.py`: `_message_compute_parent_id`, `_message_create`,
  `_notify_get_recipients`, `_notify_by_email_get_base_mail_values`, `action_riverflow_send_email`
  filter on incoming forwards, and `_riverflow_has_email_conversation` filter.
- `wizards/riverflow_mail_reply_wizard.py`: forward-side-conversation recipient selection in
  `_riverflow_reply_recipients` and one-off posting with `parent_id` and
  `_riverflow_mark_reviewed_up_to` in `action_send`.
- **Tests (`cr-test`):** 4 new tests in `riverflow/tests/test_chatter_send_email.py` (25
  tests total in `test_chatter_send_email`, 0 failed); `/riverflow,hoot` ran 369 tests (156
  HOOT tests, 487 assertions), 0 failed, 0 errors; `/rivercreds,/crewradar,/crewradar_creds,/crewradar_cuneus_sign`
  ran 3,889 tests, 0 failed, 0 errors.
- **Verification on `crmain` (8-Dec-2026, rolled-back shell dry run on service `41619`,
  `Grevelingen | Balitaan | vluchtoptie`):** Forwarded to a non-follower external contact,
  routed a reply through `mail.thread.message_process`, verified external follower
  `Grevelingen` got no notification while internal follower `Ka Sin Hau` and the
  `Operations NL` channel received it (`unreviewed_message_count` = `1`), verified top-bar
  **Send Email** stayed on main message `104053`, verified inline **Reply All** sent only to
  the forward recipient without subscribing them and cleared `unreviewed_message_count` to
  `0`, and verified a later **Forward** of the main message excluded the side-conversation.
