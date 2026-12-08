# Requests to outside parties: ideas from Content Snare

*Plan, 8-Dec-2026. Interview with Ries on 8-Dec-2026: decisions D1 to D8 in § 6. Nothing is
built. Open for the next session: Q6 (new glossary terms) and Q7 (who changes the To-do
favourites). Layer: riverflow (the generic mechanism) with radar as the first consumer (§ 5).
Basecamp: [BC 10587181288](https://3.basecamp.com/5527227/buckets/38887735/todos/10587181288)
(automatic reminders, reject with a reason, waiting for outside; list Rijnvaartverklaring,
group Build) and
[BC 10587181958](https://3.basecamp.com/5527227/buckets/38887735/todos/10587181958) (the
request portal: mockup, then build; list Customer Portal).*

**The decisions in short (Ries, 8-Dec-2026):**
- D1: the responsible team sends the automatic reminder, not a person.
- D2: two automatic reminders at each workflow's current interval, then a person acts
  (Operations NL phones the client; for an employee the service comes back on the Radar).
- D3: a service that waits for an outside party leaves the team's To-do favourites while the
  automatic reminders run.
- D4: the request portal follows Content Snare for now (private link, PIN, sign-in code), takes
  every file type that Wilma reads, and is designed in full before the build.
- D5: the circle of control is the ship or the employee; every member sees every open request
  of the circle.
- D6: the operator is a member of the circle of each ship that it operates.
- D7: Wilma reads each portal upload at once and shows a hint that never blocks.
- D8: build 4.1 to 4.3 first, on Collect Rijnvaartverklaring and the AUV; finish the portal
  design with a clickable mockup at the same time; build the portal after.

## 1. Why

Cuneus asks outside parties for documents and data all the time: the client for the
Rijnvaartverklaring and the signed AUV, the crew member for a new passport, the employee for
the Equal Pay statement (WA), the client for the TFT contract. Fred: "If we do not ask, we do
not get it." Clients seldom answer the first e-mail, so a person must send a reminder, and
later a person of Operations NL phones the client.

Each of these reminders is a row on the Radar on the day of the deadline, and a person runs
Send Reminder by hand. So a part of the radarberg is not work: it is waiting for an outside
party. The answer comes back as an e-mail with an attachment, and HR uploads the attachment
into the service by hand.

Content Snare is a product that sells one thing: getting documents and answers from clients
with the least effort for the client and the least chasing for the firm. This plan reads what
it does and proposes what Radar can take from it.

## 2. What Content Snare is (research of 8-Dec-2026)

Content Snare is an Australian SaaS product (about 1,900 customers by its own count). Its
main market is accounting firms and bookkeepers. It collects documents and answers from the
firm's clients for onboarding, month-end checklists and tax documents. It is not a document
management system; it copies the files into the firm's own storage. The facts below are from
its web site and help centre; the numbers are the vendor's claims.

**The request.** A request is a private online form for one client and one job. It has pages,
a page has sections, and a section has fields: text, choice, file upload, image, a table
(rows of entries, columns of text, dates, numbers or files), a signature, and a booking
field. A field can show or hide on another answer. A request, a page or a section can be a
template. A team member can prefill the answers that the firm already knows, and can add
instructions per field as text, a file or a video.

**The client experience.** The client opens the request from a private link, with no
account and no app, also on a phone. The client sets a PIN at the first visit; the one PIN
opens all protected requests of that client. Each answer saves at once, so the client can
stop and come back. The page shows one item at a time. The firm puts its logo and colours on
the page and on the e-mails (on the paid tiers above Basic).

**Reminders.** A reminder schedule is a set of rules: when the client is chased, before and
after the due date, and when the owner of the request is told. The firm picks one schedule
per request. A rule can reach every client who has not finished, or only those who started
and did not finish. Reminders go out by e-mail and by SMS. A schedule "no automatic
reminders" sends only the first notice. Reminders are unlimited on every plan. The product's
message is that the system chases, so the firm is not "the bad guy".

**The review.** The firm reviews each answer when it arrives, without waiting for the whole
request. Each answer has Approve and Reject. A reject needs a note that says what to fix; the
client gets an e-mail and fixes only that item. An approved answer is read-only for the
client until the firm removes the approval. Each field has its own comment thread; a comment
can be internal. The dashboard shows which requests wait for the client and which wait for
the firm's approval.

**Around it.** Zapier, webhooks and an API; copies of the files to Google Drive, Dropbox,
OneDrive or SharePoint (a folder per client and per request); the client list from Xero
Practice Manager; signing through outside services. The audit trail of a request logs each
e-mail as delivered, bounced or reported as spam. ISO 27001, hosted on AWS.

**Price.** From USD 43 per month (20 active requests, 2 users) to USD 146 per month (100
active requests, 10 users), and custom plans above. A request counts as active while the
client can still open it.

**The approach in one line.** The client must be able to finish without help and without an
account, and the firm must not chase by hand.

Sources: [contentsnare.com](https://contentsnare.com/),
[pricing](https://www.contentsnare.com/pricing/),
[accounting](https://contentsnare.com/industries/accounting/),
[approve and reject](https://contentsnare.com/features/approve-reject/),
[help centre](https://help.contentsnare.com/) (build requests; reminders and messaging;
review, comments and export; clients, portal and access; integrations),
[reminder schedules](https://contentsnare.com/help/knowledge-base/schedules/),
[e-mail and SMS templates](https://contentsnare.com/help/knowledge-base/email-sms-templates/).

## 3. What Radar has today (checked in the code on 8-Dec-2026)

- **Request workflows with a manual reminder.** Six workflows have a Send Reminder
  transition that a person runs: Collect Rijnvaartverklaring
  (`crewradar_cuneus_sign/data/rijnvaart_onboarding_service.xml`), the AUV
  (`auv_workflow.xml`), the standing credential and the WA
  (`collect_standing_credential_workflow.xml`, `wa_standing_credential_data.xml`), the
  passport renewal (`crewradar_creds/data/passport_renewal_workflow.xml`), the TFT
  (`crewradar/data/service_workflow_tft.xml`) and the own request letter
  (`log_entry_own_request_letter_service.xml`).
- **The deadline is the reminder date.** The key `followup_in_days` in the `action_context`
  of a transition sets the deadline of the service after the e-mail
  (`riverflow_transition_wizard.py`). On that date the service is a row on the Radar of its
  responsible team, and a person sends the reminder.
- **No scheduled action sends an e-mail to an outside party by itself.** The scheduled
  actions of riverflow, crewradar and rivercreds refresh plans, check credentials, run bots
  and run Wilma; none of them sends a reminder.
- **Outside replies are counted.** The review mixin
  (`riverflow_mail_thread_review_mixin.py`) counts the outside replies after the last Mark
  as Reviewed (`unreviewed_message_count`), and a copy goes to the channel of the
  responsible team ([review-messages.md](../references/review-messages.md),
  [team-channels.md](../references/team-channels.md)).
- **Send Email in the chatter, bulk e-mails, bounces.** Every staff e-mail goes through a
  transition or the Reply All screen ([chatter-send-email.md](../references/chatter-send-email.md)).
  A transition with `allow_bulk` sends one e-mail per service, with the request attachments
  of the credential type group ([bulk-email-sender.md](../references/bulk-email-sender.md)).
  A bounced e-mail makes a review service.
- **A review state exists for one request.** Collect Rijnvaartverklaring has the states
  Requested, Rejected and To Review: Wilma reads the document, and HR accepts it or declines
  it as a wrong upload.
- **No Radar model has a page for outside parties.** No module in radar or otenydoo depends
  on `portal`, and no model inherits `portal.mixin`. The radar skill `crewradar-portals`
  still names the Enterprise Documents and Sign apps as the upload and signing path. Both
  left with the switch to Odoo Community on 24-Oct-2026 (radar
  `crewradar-development/plans/community-migration.md`, D7 and W2), so that text is out of
  date.

## 4. What Radar can take from it

Each idea below says what Content Snare does, what Radar does today, the proposal, the
value and the cost (S: about 1–2 days, M: about 3–6 days, L: more). They are in the order
of value per day of work.

### 4.1 Automatic reminders on a waiting state (S–M, riverflow)

*Content Snare:* a reminder schedule per request; the system chases.
*Radar today:* the deadline makes a Radar row, and a person runs Send Reminder.

*Proposal:* a state that waits for an outside party can carry an automatic reminder: the
transition to run (the state's own Send Reminder), the number of reminders, and the
transition to run after the last one (the escalation). A daily scheduled action finds the
services in such a state whose deadline is today or before. It runs the Send Reminder
transition through the bot execute door that exists (riverflow skill, "Bot execute door"),
so the e-mail, the template, `followup_in_days` and the chatter entry are the same as when a
person clicks. It does not send when the service has an outside reply that nobody has
reviewed (`unreviewed_message_count` above 0), or when the last e-mail bounced: then a
person must look first. After the last reminder it runs the escalation transition, for
example a child service for Operations NL "Phone the client", as the AUV does with its child
service "Check if AUV is Received".

*Value:* the reminder rows leave the radarberg; a row comes on the Radar only when a person
must act (a reply, a bounce, the escalation). *Cost:* three fields on `riverflow.state`, one
counter on `riverflow.service`, one scheduled action, and the configuration of the six
workflows. *Risk:* a reminder to a client who already answered by phone. The hold on an
unreviewed reply covers the e-mail answer, not the phone call; a person who hears the answer
by phone runs the next transition.

### 4.2 Show who has the ball: the outside party or the team (S, riverflow)

*Content Snare:* the dashboard splits "waiting for the client" from "waiting for approval".
*Radar today:* the state name says it (Requested, To Review), but the Radar does not filter
on it.

*Proposal:* a mark on the state, "waits for an outside party". The team favourites on the
Radar can then hide the services that wait for an outside party and have an automatic
reminder (4.1), and a filter "Waiting for outside" shows them on request.

*Value:* the team sees only its own work; the radarberg gets smaller without a closed
service. *Cost:* one Boolean on `riverflow.state`, one filter, and the team favourites
(radar `crewradar-cuneus/plans/radar-favorites-per-team.md`).

### 4.3 Reject with a reason that goes to the sender (S, riverflow and radar)

*Content Snare:* a reject needs a note; the client gets an e-mail and fixes only that item.
*Radar today:* Collect Rijnvaartverklaring has Rejected, and HR writes the e-mail by hand.

*Proposal:* a pattern for each review state: the reject transition asks the reason in its
transition wizard, sends the e-mail with the reason to the sender of the document, and goes
back to the waiting state, so the automatic reminder (4.1) starts again. Wilma's findings of
the review prefill the reason.

*Value:* the client gets a precise question at once; no free e-mail. *Cost:* a mail
template with the reason and a key in the `action_context`; the configuration per workflow.

### 4.4 The request portal: the Content Snare experience (L, riverflow with `portal`)

*Content Snare:* a private link opens a page that says what to send and why, takes the files
on a phone, saves each answer at once, shows what is still missing, and lets the client fix
one rejected item without a new e-mail.
*Radar today:* the client answers the e-mail with an attachment, and HR uploads it.

*Aim (Ries, 8-Dec-2026, D4):* a portal experience that is very good and fast for the outside
party. The Radar dev team designs it in full before the build. Content Snare is the model
for now; a later decision may differ from it.

*Proposal, a draft to fill in the interview:*

- **Access as Content Snare** (D4). Each request e-mail and each reminder (D1, D2) carries a
  private link for its recipient. At the first visit the recipient sets a PIN; the one PIN
  opens every request of that recipient. On a new device or with a forgotten PIN, a sign-in
  link or a one-time code goes to the recipient's e-mail address (Content Snare: the link
  lasts 4 hours). Technically Odoo Community `portal` (`portal.mixin` on
  `riverflow.service`, an access token) with an own PIN and code step in front of it.
- **A home page of the recipient.** All open requests of this recipient in one list, each
  with its subject (for example "Rijnvaartverklaring for MS Sturre"), its due date and its
  progress ("1 of 2 received"). Which requests a recipient sees is Q8.
- **A request page.** The items that the service asks for, one at a time on a phone: the
  credential types of its credential type group, with the explanation of why Cuneus needs it
  and the request attachments of the group (a blank form, a sample). Per item an upload area
  that also opens the phone camera, and that takes several photos or pages for one item.
- **File types: every type that Wilma reads** (D4): PDF, JPEG, PNG, WEBP, HEIC and HEIF, the
  list `SUPPORTED_IMPORT_MIMETYPES` in `rivercreds/models/rivercreds_credential.py` (the same
  types as `GEMINI_FILE_MIMETYPES` in `crewradar_wilma`, without the text types). The portal
  reads that one list, so a new type for Wilma is a new type for the portal.
- **Instant save and the files shown back.** Each upload saves at once; the recipient sees a
  thumbnail of each file and can remove a file until the team reviews it.
- **A status per item:** to send, received, in review, accepted, or rejected with the reason
  (§ 4.3). An accepted item is read-only. A rejected item opens again with the reason above
  the upload area, and the reject e-mail links straight to it.
- **A question per item.** "Ask a question" on an item posts on the chatter of the service as
  an outside reply, so it reaches the team's Inbox favourite and the team channel; the answer
  of the team shows under the item.
- **Outside parties never write into live data.** An upload lands on the service, the service
  moves to its review state, and Wilma reads the document: the rule "notify, not change" of
  the radar skill `crewradar-portals`.
- **House style and language.** The Cuneus house style on the pages and the e-mails, and the
  language of the recipient (Dutch, German, English).

*Value:* the document reaches the right service with no e-mail and no hand upload; the
recipient sees what is missing, fixes a rejected item in place, and finishes on a phone.
*Cost:* large: the PIN and code step, controllers and QWeb pages for the home and the
request, an upload route, `portal.mixin` on the service, the house style in light and dark
mode, the translations, and tests of the access rules.

### 4.5 Ideas for later

- **SMS or WhatsApp for crew.** Content Snare adds SMS to reminders. A crew member on a ship
  reads the phone, not the mailbox. This needs a provider and a consent decision.
- **Prefill and confirm.** Content Snare prefills what the firm knows. The employee portal
  (radar `crewradar-portals`, roadmap) can show the address, BSN and Steuer-ID and ask the
  employee to confirm or correct them.
### 4.6 What not to take

- **A form builder.** Content Snare sells a drag-and-drop builder of pages, sections and
  fields. Radar asks for a fixed set of documents per credential type group, and the
  workflows define the steps. A builder adds a second place to define a request.
- **Zapier, cloud storage copies, Xero.** The files stay in Odoo, and the off-site backup
  covers them (radar `cuneus-infrastructure`).

## 5. First consumers in radar

- **Collect Rijnvaartverklaring** (client, HR, review by Wilma): 4.1, 4.2, 4.3, then the
  first request page of 4.4. It has one document, an outside client, the states Requested,
  Rejected and To Review, and the open plan line "HR reminder, then Operations NL chases".
- **AUV** (client): 4.1 with the escalation to the child service "Check if AUV is Received"
  of Operations NL.
- **WA and standing credentials** (employee, bulk): 4.1 after the bulk request e-mail.
- **Passport renewal** (crew member): 4.1 only after the SMS question (4.5), because the
  reminder is due when the man is at home.
- **TFT and own request letter**: 4.1.

## 6. Questions for the interview

**Q1. Who sends the automatic reminder?**
Situation: today a person of the responsible team runs Send Reminder, so the e-mail goes out
in that person's name and with the signature. An automatic reminder has no person.
Question: in whose name does the automatic reminder go out?
Recommended: in the name of the responsible team, from the team's address, with the same
mail template as the manual Send Reminder. The client then replies to the team, and the
reply reaches the team channel.

**Decision D1 (Ries, 8-Dec-2026): the responsible team sends the automatic reminder.** The
client sees the team's name (for example "Human Resources") and the team signature (name and
phone), not a person: an e-mail in the name of a person who did not send it misleads the
client and that person. The reminder goes as a reply in the same e-mail conversation, so the
client sees the first request below it. The reply routing does not change: an outside reply
already lands in the chatter of the service, and a copy goes to the channel of the
responsible team. Build notes: the reminder templates need a variant without the person's
signature (`crewradar.mail_signature_responsible_team` prints `current_user_signature`
first); the team records in `riverflow/data/riverflow_teams_data.xml` have no e-mail
address, so a team address in the From line needs one per team (not checked on production).

**Q2. How many reminders, how far apart, and what then?**
Situation: the Rijnvaartverklaring plan says "HR reminder, then Operations NL chases when
there is no reply". The AUV has a child service for Operations NL.
Question: how many automatic reminders does a request get before a person acts, and who acts?
Recommended: two reminders, 7 days apart, set per workflow on its waiting state. After the
second one, a child service for Operations NL to phone the client (for a client), or a row on
the Radar of the responsible team (for an employee).

**Decision D2 (Ries, 8-Dec-2026): two automatic reminders at the interval that each workflow
has today, then a person acts.**
- *Interval:* the automatic reminder reuses the interval of the workflow's own Send Reminder
  transition, so no new number is needed. Today: Collect Rijnvaartverklaring and the standing
  credentials (WA) 7 days (`followup_in_days`); AUV 3 days, never past the sign-on date
  (`snooze_deadline_days`, `snooze_deadline_cap_field`); TFT 3 days; own request letter 1 day;
  passport renewal 30 days.
- *Count:* two automatic reminders, as a setting on each waiting state, so one workflow can
  differ later.
- *Escalation for a client* (Rijnvaartverklaring, TFT): a child service "Phone the client" for
  Operations NL, the pattern of the AUV.
- *AUV:* its child service "Check if AUV is Received" (Operations NL) is the escalation; the
  automatic reminders stop when that child service is due, so the client does not get an
  e-mail and a call on the same day.
- *Escalation for an employee* (WA, own request letter): the service comes back on the Radar
  of the responsible team, which decides to phone, to ask the manning agency, or to stop.
- *Passport renewal* stays out of the first batch (§ 4.5, SMS).

**Q3. Does a waiting service leave the team's Radar?**
Situation: a service in Requested is a row on the Radar on its deadline, also when the only
action is a reminder.
Question: does a service that waits for an outside party, with an automatic reminder, stay
off the team's Radar until a reply, a bounce or the escalation?
Recommended: yes. The filter "Waiting for outside" shows it on request, and the escalation
(Q2) brings it back.

**Decision D3 (Ries, 8-Dec-2026): a service that waits for an outside party leaves the team's
To-do favourites while its automatic reminders run.** Why: the To-do favourites show every
open row of the team sorted by deadline, not only the due rows ("HR To-do" had 1,981 rows on
25-Oct-2026), so a waiting service stays in the list for its whole wait; moving the deadline
does not remove it. How: a field on the Radar row (`riverflow.state.record`) that is true
while the service is in a state marked "waits for an outside party" and has an automatic
reminder left to send (§ 4.2); the To-do favourites exclude these rows, and a filter "Waiting
for outside" shows them. The row comes back by the paths that exist or that D2 adds: an
outside reply puts the record in the team's Inbox favourite, a bounce makes a review service,
and after the second reminder the field is false, so the row returns with the escalation.

**Q7. Who changes the To-do favourites for D3?**
Situation: the favourites are not shared per team yet (radar
`crewradar-cuneus/plans/radar-favorites-per-team.md`, set to Later on 29-Oct-2026); each HR
and Operations NL user has an own copy of the To-do favourite, and the Radar dev team keeps
them in step by hand.
Question: does the build ship a migration that adds the exclusion to each To-do favourite, or
does the Radar dev team change them by hand at the release?
Recommended: a migration, because a hand change of about ten favourites is easy to miss for
one user, and a missed user still sees the waiting rows.

**Q4. Is an upload-only link without an account safe enough for the request page?**
Situation: an access token link works without a login, and a forwarded e-mail forwards the
link. The documents (passport, Rijnvaartverklaring) hold personal or company data.
Question: may the request page work with a link and no account, when it only takes files and
never shows a document back?
Recommended: yes, and the link stops when the service reaches an end state.

**Decision D4 (Ries, 8-Dec-2026): follow Content Snare for now, and plan a very good portal
experience that is fast for the outside party before the build.** This replaces the
upload-only link of the first draft. The portal uses Content Snare's access model (a private
link, a PIN that the recipient sets at the first visit, a sign-in link or one-time code by
e-mail on a new device), shows the uploaded files and the status of each item back, and takes
every file type that Wilma reads (PDF, JPEG, PNG, WEBP, HEIC, HEIF; one list in rivercreds).
The design is in § 4.4.

**Q8. Which requests does one recipient see on the home page?**
Situation: a request e-mail goes to the ship contacts of one ship contact type, for example
the contact for the Rijnvaartverklaring of one ship. One operator can have several ships, and
each ship can have another contact person. A crew member gets requests about himself only.
Question: does the home page show only the requests where this person is a recipient, or all
open requests of the person's company?
Recommended: only the requests where this person is a recipient, across every company and
ship that the person serves. A contact of one ship then never sees the requests of another
ship of the same operator.

**Decision D5 (Ries, 8-Dec-2026): the circle of control is the ship or the employee.** A
request belongs to the circle of one ship or one employee, and every member of that circle
sees every open request of it. There are no smaller circles under a ship: the contact for the
Rijnvaartverklaring of a ship also sees the AUV and the TFT of that ship. This replaces the
recommendation of Q8.
- *Which circle:* a request to the client side (the Rijnvaartverklaring, the AUV, the TFT)
  belongs to the ship: the ship of the service, or the ship of its log entry. A request to
  the crew member (the WA, the own request letter, the passport) belongs to the employee.
- *Members of a ship circle:* every ship contact of the ship (`crewradar.site.contact`),
  whatever its ship contact type. A contact on two ships sees both ships. A contact that is
  taken off the ship loses the access at once. Whether the operator counts is Q10.
- *Member of an employee circle:* the employee.

**Q10. Does the operator of the ship count as a member of the ship circle?**
Situation: the operator is a field of the ship (`operator_id`), not a ship contact. The A1
and the MFNL already send e-mails to the operator (`add_operator_as_recipient`). The operator
is a company, so one operator mailbox would see every ship that this operator runs.
Question: is the operator a member of the circle of each ship that it operates?
Recommended: yes, because Radar already mails it about the ship, and the operator controls
its ships; a person at the operator who must not see a ship is not given the operator's
mailbox.

**Decision D6 (Ries, 8-Dec-2026): the operator is a member of the circle of each ship that it
operates** (`operator_id` of the ship), next to the ship contacts of D5. Radar already mails
the operator about the ship (A1, MFNL), and who reads the operator's mailbox is the
operator's choice, not Radar's.

**Q9. Does Wilma check an upload while the recipient is still on the page?**
Situation: today Wilma reads a document when HR uploads it in the credential wizard (the
Wilma scan of its save check), and shows her findings to HR; for the Rijnvaartverklaring she
compares it with the current ship version. The client sent the file days before, so a wrong
file (the wrong document, an unreadable photo, an expired document, another ship) costs a
reject e-mail and a new wait.
Question: does Wilma read each upload at once and tell the recipient within seconds when the
file is clearly wrong, so the recipient fixes it before leaving the page?
Recommended: yes, as a hint only: the recipient may still send the file, and HR's review
decides. This is fast for the outside party, and it uses the parsing articles that exist.

**Decision D7 (Ries, 8-Dec-2026): Wilma reads each portal upload at once and shows a hint
that never blocks.** The page says, for example, "This does not look like a
Rijnvaartverklaring" or "This document is for ENI 02301234, not for MS Sturre"; the recipient
uploads another file or sends this one anyway. Wilma's findings go with the file to the
team's review, as in the credential wizard today, and the review decides. Content Snare
checks only the file type; this checks the content.

**Q5. Which order of build?**
Situation: 4.1 to 4.3 need no page for outside parties; 4.4 needs the `portal` module, a new
page and the house style. Ries wants the portal experience planned in full before the build
(D4).
Question: do we build 4.1, 4.2 and 4.3 first, on Collect Rijnvaartverklaring and the AUV,
while the portal design is finished with a clickable mockup, and build 4.4 after?
Recommended: yes. 4.1 to 4.3 are small, they remove the most rows, and they do not depend on
the portal: the reminder e-mail gets the portal link when 4.4 is built.

**Decision D8 (Ries, 8-Dec-2026): build 4.1, 4.2 and 4.3 first, then the portal.** The first
build is the automatic reminders, the mark "waits for an outside party" and the reject with a
reason, on Collect Rijnvaartverklaring and the AUV. At the same time the portal design of §
4.4 is finished with a clickable mockup; the portal is built after the mockup is agreed. Until
then the reminder e-mail asks the client to reply with the document; with the portal it gets
the button to the request page.

**Q6. New terms.**
Situation: the plan uses three words that the glossary does not have.
Question: may the glossary take *automatic reminder* (a reminder that the system sends on a
waiting state), *waiting for outside* (the mark on a state that waits for an outside party),
and *request page* (the upload page of a service for an outside party)?
Recommended: yes, with these meanings.

## 7. Out of date text found in this research

The radar skill `crewradar-portals` (SKILL.md and `references/portal-capabilities.md`) names
the Enterprise Documents and Sign apps as the upload and signing path. Radar runs on Odoo
Community since 24-Oct-2026, without both apps. That text needs an update in the outcome pass
of the session that agrees this plan.
