# Internal Question: a question to another team lands in that team's Radar

*Draft plan, 25-Oct-2026. Module: riverflow in otenydoo (the full build); the Cuneus skill
files get a guide text. Status: interview done (Q1 to Q13 answered, 25 and 26-Oct-2026); the
display of the questions in the parent's chatter is a later build (Q13); nothing
is built. When the design is settled, the generic rules move to the riverflow skill in otenydoo, and
this plan keeps the Cuneus side. Comes from decision 11 and Q2 of
[Radar favorites per team](../references/roadmap.md): that build removes the colleague message
copy, and this plan is its replacement. It is built before the
[Team membership](../references/roadmap.md), which has priority later: the user picks the team that
asks and the team that must answer, and Radar fills them once the membership exists (Ries,
27-Oct-2026). Basecamp:
[BC 10441898203](https://3.basecamp.com/5527227/buckets/38887735/todos/10441898203).*

## 1. Why

Operations NL often asks one person in Human Resources for something: "can you book the B&B or
the apartment", "can you arrange the taxi after the AB appointment". Today they ask by email,
mostly with the Email Sender Wizard of a service. Every staff user has the setting "Handle by
Emails", so the request reaches only that one mailbox. When the person is away, the request is
lost (30-Jun-2026 and 21-Jul-2026). From 15-May to 15-Sep-2026 about 420 staff messages had a
colleague as recipient; 256 of them went from Operations NL to Kirsten or Kerstin, about 65 a
month (`plans/team-channel-colleague-copy.md`). In October 2026 Kajal (Operations NL) reported
the need again, as a general one: there is no easy way to inform all of HR. The case that
started it was an apartment question to Kirsten on a day that she did not work; Operations
found out two hours later (talk of Ries and Thijs, 27-Oct-2026).

What is needed: the team owns the question, as the team that asks and as the team that
answers. When the person who usually answers is away (a day off, two weeks ill), the colleagues
see the question on the side and can pick up the work. A tagged person is secondary (decision
5; Ries, 27-Oct-2026).

Thijs answered this on 28-Sep-2026 with the colleague message copy: a copy of the message in the
recipient's team channel. Ries judges it the wrong tool (25-Oct-2026). A copy in a channel has
no owner, no deadline and no state, and nobody can close it. HR is cleaning out its Radar
backlog (the "radarberg"), and a second place for requests adds chaos where structure is needed.
A question to another team must be a service, so that it lands in the Radar of the team that
must answer.

## 2. Decisions (Ries, 25-Oct-2026)

1. **A question to another team is a service**, made from a service template "Internal
   Question". The service lands in the Radar of the team that must answer (the HR Radar, the
   Operations NL Radar).
2. **The colleague message copy goes** in the build of
   [Radar favorites per team](../references/roadmap.md) (its Q2), with Thijs's agreement. It
   has never run on production, because no user has a home team.
3. **The question has its own small workflow "Internal Question"** in riverflow (Ries,
   26-Oct-2026, Q3; revised by Thijs, 26-Oct-2026, Q11): Asked (with a deadline), Answered
   (not an end state), Closed (end state) and Cancelled (hidden end state). From Asked there
   are Reply (to Asked, with a new team; Q5), Answer (to Answered) and Cancel. Answer gives the
   service back to the team that asked, with today's deadline, so the answer shows at the top
   of that team's Radar; that team reads it and closes the service. No In Progress, no
   Re-start.
4. **One start screen of its own** (Ries, 26-Oct-2026, Q4): the team that must answer
   (required), the question (required, the first note of the service) and the deadline, by
   default today.
5. **The start screen and Reply show the Tags field** (Ries, 26-Oct-2026). Users already use
   tags for the subject and for the name of the person who they expect to answer. A question to
   a team replaces a message to one person, so a tag lets the asker hint at that person: an
   apartment question from Operations NL to HR can carry the tag of the HR colleague the asker
   would have written to (for example Kerstin). The team stays the owner; the tag is a hint,
   not an assignment.
6. **Apartment requests go as an Internal Question** until the apartment workflow exists
   (Ries, 26-Oct-2026, Q6). The apartment workflow is in the Build group since 27-Oct-2026
   (Ries; [BC 10446461890](https://3.basecamp.com/5527227/buckets/38887735/todos/10446461890)).
7. **The full build lives in riverflow in otenydoo** (Ries, 26-Oct-2026, Q8; Thijs,
   26-Oct-2026): the workflow, the template, the start and step screens, the chatter button,
   the note on the parent and the redirect in the Email Sender Wizard. Radar gets no code. The
   Cuneus side is only a guide text for HR and Operations NL in the Cuneus skill files; the
   person tags are records that users make on production, not module data. The radar commit
   holds the new otenydoo pin and the skill texts, made with
   `python -m riverdeploy commit-with-otenydoo`.
8. **Internal Question is an optional feature, switched on by a system parameter** (Ries,
   26-Oct-2026). Not a separate module that must be installed: riverflow always has the
   workflow and the template, and a system parameter (`ir.config_parameter`, the same way as
   `riverflow.restrict_email_recipients_to`) turns the feature on. When it is off, the chatter
   button, the template in Add Service and the redirect in the Email Sender Wizard do not show
   or run. Proposed name: `riverflow.internal_question_enabled` (to confirm in the build).
9. **A question does not raise the review count in the first build** (Ries, 26-Oct-2026, Q9).

## 3. What exists today (checked 25-Oct-2026)

- **The Radar shows services by Responsible team.** A team's to-do favorite filters on
  `responsible_team_id`. A service template carries a team; a service made from it takes that
  team.
- **The review count covers only outside mail.** A reply from a client, a supplier or an
  authority raises the count "to review" of the record, and the team's inbox favorite lists it
  (riverflow `references/review-messages.md`). A message from a colleague does not count, so a
  request by email from Operations NL does not reach the HR inbox favorite.
- **A precedent for a service that an event opens:** "Review email bounce"
  (`riverflow.template_service_review_email_bounce`, riverflow 19.0.1.1281). It is a Task
  service, a child of the record that owns the bounced message, with the parent's Responsible
  team and today's deadline. No new workflow was needed.
- **The Task workflow** has Not started, In Progress, Done and a hidden Cancelled state
  (`state_task_cancelled`). None of its transitions sets `to_responsible_team_id`
  (`riverflow/data/workflow_service_task.xml`, checked 26-Oct-2026). So Start Progress, Stop
  Progress and Re-start open the step screen with an empty, required Responsible team field (see
  the next point): the user must pick the team again at each step.
- **The step screen sets the team of a step to a state that is not an end state.** It shows
  `responsible_team_id` (required) and fills it from the transition's `to_responsible_team_id`
  (`riverflow_transition_wizard.py` and its view, checked 26-Oct-2026). When the transition has
  no team, the field is empty and the user must pick one. The riverflow skill ("Footgun") says
  that such a step clears the team silently; that holds for a call of the wizard without its
  screen, not for a user on the screen. A workflow that keeps a team on the service sets it on
  every such transition.
- **The step screen of a service can show its Tags** (`tag_ids` of `riverflow.service`,
  model `riverflow.service.tag`). `riverflow_service_wizard.py` has `tag_ids` and
  `tag_ids_invisible`, and writes the tags when the field shows (checked 26-Oct-2026).
- **The company apartment** has its own plan, a request-and-confirm workflow: Operations NL
  requests, HR confirms (`crewradar-cuneus-apartment`). Nothing of it is built; it is in the
  Build group since 27-Oct-2026 ([BC 10446461890](https://3.basecamp.com/5527227/buckets/38887735/todos/10446461890)).

## 4. Draft design

- **A template "Internal Question"** in riverflow, on its own workflow "Internal Question"
  (Q3, Q11): Asked → Answer → Answered (back in the Radar of the team that asked) → Close →
  Closed, or Asked → Cancel → Cancelled.
- **The asker starts it from the chatter of the service that the question is about**, with a
  button "Team Question" (Q10), or from the subject when there is no such service. The asker names
  the team that must answer and writes the question. The service is a child of that record (Q2,
  answered).
- **The answer comes back through the Radar** (Q11): Answer moves the service to the
  Responsible team that asked, so the asker sees the answer as a row at the top of the team's
  Radar, not in the chatter of the parent.
- **The service has the answering team as its Responsible team**, so it shows in that team's
  Radar to-do list with a deadline.
- **A reply is optional** (Q5). When the other team must look again, the user runs Reply, writes
  the message and names the team; the same service moves to that team's Radar. The service goes
  back and forth between the teams until one of them runs Answer.

### Build requirements (Ries, 26-Oct-2026, open)

- [ ] **A custom workflow with custom step screens that feel like writing an email.** The
  Internal Question workflow gets its own, well-made screens for every step: the start screen
  (Q4), Reply (Q5), Answer and Cancel. The user must feel that they send a message, not that
  they fill in a workflow form.
- [ ] **An optional attachment on each message**, on the start screen, Reply and Answer. The
  files go on the message in the chatter of the question service.
- [ ] **The message is rich text (HTML)**, with Odoo's HTML editor, so that the message looks
  good. The text keeps its layout in the chatter of the question service and in the note on
  the parent (Q11).

### Later build: the questions in the chatter of the parent (Ries, 26-Oct-2026; moved to a later build by Q13)

- [ ] **Show the notes of the question child services in the chatter of the parent.** Today a
  user writes an internal note on the chatter of the record, and everybody who opens the record
  reads it. With Internal Question the question and the answer go to a child service, so they
  leave the chatter of the record: the user must look in the list of child services, which has
  a column for the notes, but where a message is easily missed. Ries considers a feature that
  shows the internal notes of the child services that are a question in a section of the
  chatter of the parent. Two forms to weigh: a section at the top of the chatter (the open
  questions and their last message), or the messages woven into the parent's message list by
  date. Checked 26-Oct-2026: Odoo's chatter loads only the messages of its own record, and
  riverflow's only chatter patch (`chatter_review_patch.js`) adds the Mark as Reviewed count, so
  either form is new frontend and server work. This point is option (b) of Q11; Q11 decides
  between it and the simpler note copy on the parent (a).

  **Agreed approach (Ries, 26-Oct-2026).** The design point stays in the plan. The feature is
  built (with AI, which is fast), then the team reviews the result and adjusts it. If it turns
  out to be too much, they simplify it again, so that the chatter does not get too busy.

## 5. Open questions

Each question has the shape Situation → Question → Recommended.

- [x] **Q1 — A new service, or the existing service in the other team's inbox**

  **Situation.** Operations NL asks from the service it already works on. A separate service per
  question is one more step for them. A smaller change does a part of the job: a message from a
  colleague of another team raises the review count of the service, as an outside reply does, so
  the service shows in the inbox favorite of the recipient's team. But the service keeps its own
  Responsible team and deadline, so the question has no owner and no deadline of its own in the
  answering team.

  **Question.** Is the question a service of its own (decision 1), or a review count on the
  existing service?

  **Recommended.** A service of its own. It gives the answering team an owner, a deadline and a
  state, and it closes when the answer is given. The cost is one step for the asker; Q4 keeps it
  to one screen.

  **Answer (Ries, 25-Oct-2026).** A service of its own. It shows as its own row in the Radar of
  the answering team. Ries considers that the question note could also raise the review count,
  so that the question also shows in the team's inbox favorite and is not lost in the backlog of
  services. He thinks it is possibly not needed: the services that tell HR and Operations NL
  about a changed start or end date of a log entry work well for both teams without it. Open:
  Q9.

- [x] **Q2 — Where the question service hangs**

  **Situation.** The bounce task is a child of the record that owns the message. A question is
  almost always about a service (a sign-on, an AB appointment, a work permit).

  **Question.** Is the question a child service of the service it is about, and else a service of
  the subject (employee, ship, log entry)?

  **Recommended.** Yes. The question and its answer then stay in the history of the case, and the
  parent shows that a question is open.

  **Answer (Ries, 25-Oct-2026).** Yes. Users need a simple way to ask the question from the
  service and to read the questions while they look at the chatter. Ries's idea, not decided: a
  chatter button "Team Question", and the messages of the question service also in the chatter
  of the parent service. Open: Q10 and Q11.

- [x] **Q3 — Which workflow**

  **Situation.** The Task workflow has no state that says "answered, the asker must read it". A
  new workflow can have Asked → Answered → Closed, and give the service back to the asker's team
  at Answered. Found on 26-Oct-2026: no transition of the Task workflow sets
  `to_responsible_team_id`, so at each step to a state that is not an end state (Start
  Progress, Stop Progress, Re-start) the user must pick the Responsible team again, and a wrong
  pick moves the question out of the Radar of the answering team. A fixed team on the
  transitions does not help, because the answering team differs per question. (Corrected
  26-Oct-2026: the first text said that the team is cleared silently.)

  **Question.** The generic Task workflow, or a new Internal Question workflow?

  **Recommended (first round, replaced).** The Task workflow first. Done means "answered"; the
  answer goes to the asker as in Q5. A new workflow only when the asker must confirm the answer.

  **Answer (Ries, 26-Oct-2026).** A small workflow of its own, "Internal Question", in
  riverflow. States: Asked (with a deadline), Answered (end state), Cancelled (hidden end
  state). From Asked there are only Answer (to Answered) and Cancel; no In Progress, no
  Re-start. Each step from Asked goes to an end state, so the team of the question stays.
  Q5 adds Reply (Asked to Asked), the one step on which the user picks the team on purpose. When
  an answer is not good enough, the asker asks a new question, with its own owner and deadline.
  The asker does not confirm the answer.

- [x] **Q4 — How the asker starts the question in one screen**

  **Situation.** Add Service makes a service from a template with the team of the template. A
  question needs the team that must answer, which differs per question.
  Added 26-Oct-2026 (decision 5): the screen also shows the Tags field.

  **Question.** Does Add Service with "Internal Question" ask for the answering team, the question
  text and the deadline in the same screen?

  **Recommended.** Yes: the team is required, the question becomes the first note of the
  service, and the deadline is the next working day unless the asker changes it.

  **Answer (Ries, 26-Oct-2026).** Yes, a start screen of its own with the team that must answer
  (required), the question (required; it becomes the first note of the service) and the
  deadline. The deadline is **today** by default, not the next working day; the asker can change
  it. Save makes the service in Asked, a child of the record (Q2), with the asker as a follower.
  Add Service (the "New Service" screen, `riverflow.start.service`) makes a copy of a template at
  once and asks for no team or text, so it cannot be this screen as it is. Where the screen opens
  (the chatter button, Add Service, or both) is Q10.

- [x] **Q5 — How the asker gets the answer**

  **Situation.** Every staff user has "Handle by Emails". A follower of a service gets its
  messages and state changes by email.

  **Question.** How does the answer reach the asker?

  **Recommended (first round, replaced).** The asker follows the question service. The answering team writes the answer
  in the transition Answer (Q3), which posts it on the question service and on its parent service.
  The asker gets it by email as a follower, and it stays on the case.

  **Found on 26-Oct-2026.** The step screen posts its text as an internal note
  (`mail.mt_note`, made with `mail.message.create`), so no follower gets an email of it, and
  Radar makes the creator of a service no follower (`mail_create_nosubscribe`).

  **Answer (Ries, 26-Oct-2026).** A reply is optional, and it does not go by email. It uses the
  same mechanism as the question: a message that shows in the Radar of the other team as a
  question or message from a team. The workflow gets a step **Reply** (Asked to Asked): the
  user writes the message (required; it becomes the note of the step) and names the team that
  must look next. The step screen already asks for the team on a step to a state that is not an
  end state, so Reply sets no fixed team. Reply also shows the Tags field (decision 5), so
  the user can tag the person who they expect to answer. The deadline is today by default, as in Q4. The service
  moves to the Radar of that team, and so goes back and forth between the teams. Answer closes
  the question when no reply is needed. Open for the build: whether Reply also offers the team
  of the asker as the default.

- [x] **Q6 — The company apartment until its own workflow exists**

  **Situation.** The apartment plan has its own request-and-confirm workflow, not built.

  **Question.** Do apartment requests go as an Internal Question until that workflow exists?

  **Recommended.** Yes. The apartment workflow later replaces it for that one request.

  **Answer (Ries, 26-Oct-2026).** Yes. Apartment requests go as an Internal Question until the
  apartment workflow exists.

- [x] **Q7 — Email to a colleague after the build (revised 26-Oct-2026)**

  **First round (replaced).** A rule in the guide of both teams, no block. Ries revised it on
  26-Oct-2026: the easy way must be the right way (a "pit of success"). When a user writes to a
  colleague with the Email Sender Wizard, Radar makes a Team Question instead of an email.

  **Situation (checked in the code, 26-Oct-2026).**
  - The Email Sender Wizard (`riverflow.service.email.sender.wizard`,
    `riverflow/wizards/riverflow_service_email_sender.py`) is a step screen. It inherits the
    service step screen, and the step `action_save` runs `update_write_values` (the service
    name becomes the subject, the deadline becomes tomorrow, the team is set) and then
    `create_related_records`, which calls `_send_email`. `_send_email` checks the recipients
    and the allowed mail domains, and posts the mail with `message_post` (type email, the
    recipients as `partner_ids`, the attachments). Each recipient who is a staff user gets it
    in the own mailbox, because of "Handle by Emails".
  - The wizard is the step of many workflows: the generic Send Email workflow
    (`service_email_workflow.xml`: Send Email, Resend, Send email after all), Send
    Notification, Arrange and Send, the taxi order, and in radar the work permit, AUV, A1,
    passport renewal, AB travel and the weekly permit request. Most of these steps write to an
    outside party (the AB, a client, a supplier).
  - A recipient is a colleague when the partner has an active internal user (`share` False).
    The colleague message copy already uses this test (`_colleague_copy_teams` in
    `riverflow/models/mail_thread.py`), and it finds the team of a recipient from the home team
    or from a team contact (team 2 has partner 9, team 1 partner 8). That code goes in the
    favorites build (its Q2), and no user has a home team on production. So Radar cannot find
    the team of a person today; only a mail to a team contact names the team.
  - Send message in the chatter (Odoo's composer) does not go through the wizard, so a redirect
    in the wizard does not cover it.

  **Feasible: yes**, in the wizard, before the step writes anything: when all the recipients are
  colleagues, the Send button opens the Internal Question start screen (Q4) instead, filled
  from the wizard. The subject and the rich text body become the question, the attachments
  come along, and the service the wizard runs on becomes the parent (Q2). The team that must
  answer is filled when a recipient is a team contact; otherwise the user picks it (required).
  The tag of each colleague is set when a tag with that name exists (decision 5). The step of
  the wizard does not run, so the service keeps its state, and no mail goes out.

  **Consequences.**
  - Only an all-colleague mail is redirected. A mail with an outside recipient and a colleague
    as a copy goes out as now, so the steps that write to the AB, a client or a supplier keep
    working.
  - Inside a domain workflow (for example a work permit step) a redirect skips the step, so the
    state does not change. Therefore the first build applies the redirect only to the generic
    Send Email workflow, where Operations NL writes its ad hoc mails to HR. Another workflow can
    switch it on per transition later.
  - A colleague who did not get an email learns of the question only through the Radar of the
    team. That is the purpose: the question no longer waits in the mailbox of one person.
  - The user picks the team that must answer, unless a team contact names it. This build does
    not wait for the team membership ([Team membership](../references/roadmap.md), `member_team_ids`,
    its decision 1), which has priority later (Ries, 27-Oct-2026). Once the membership exists,
    Radar fills the team that must answer when the colleagues are all members of exactly one
    team; otherwise the user still picks it (revised by Thijs, 27-Oct-2026: there is no default
    team).
  - Send message in the chatter stays open. A rule in the guide covers it; a later step can show
    a hint there.

  **Question.** Do we build the redirect like this: only all-colleague mails, first only in the
  generic Send Email workflow, the team picked by the user unless a team contact names it?

  **Recommended.** Yes.

  **Answer (Thijs, 26-Oct-2026).** Yes, as described: the Email Sender Wizard opens the
  Internal Question start screen instead of sending, only when every recipient is a colleague,
  in the first build only in the generic Send Email workflow, with the team picked by the user
  unless a recipient is a team contact. Send message in the chatter is not redirected.

- [x] **Q8 — Which layer owns it**

  **Situation.** Any business with more than one team on the Radar has the same need. The bounce
  task lives in riverflow for the same reason.

  **Question.** Does the template and its start screen live in riverflow?

  **Recommended.** Yes. crewradar_cuneus_sign adds nothing but the guide texts for HR and
  Operations NL.

  **Answer (Ries, 26-Oct-2026).** Yes. Everything generic goes in riverflow in otenydoo;
  crewradar_cuneus_sign gets only the Cuneus guide texts. Commit otenydoo first, then radar
  with `riverdeploy commit-with-otenydoo`. The feature is optional in otenydoo through a system
  parameter, not through a module to install (decision 8).

- [x] **Q9 — Does the question also raise the review count?**

  **Situation.** With Q1, the question is a row in the to-do list of the answering team. HR's
  to-do list is long (1,981 rows on 25-Oct-2026), so one row can be missed. The review count
  would also put the question in the team's inbox favorite, which is short. Ries reports that the
  services about a changed start or end date of a log entry work well for HR and Operations NL
  without a review count. Which services those are is not checked yet: no template or code for
  them was found by the name "date change".

  **Question.** Does the question note raise the review count of the question service?

  **Recommended.** No, not in the first build. The date change services show that a row in the
  to-do list is enough, and a review count adds a second thing to clear (Mark as Reviewed) on the
  same question. Ries names the date change services, so that the plan can check how they reach
  the teams.

  **Found on 26-Oct-2026 (Ries named them "start or end change").** The services are the review
  services of a log entry: `_add_review_service` in `crewradar/models/crewradar_log_entry_review.py`.
  When the start or end date of a log entry changes in a state with
  `add_review_service_on_change` (for example Arrange Sign On and Working of the crew change
  workflow), within `review_on_change_max_days_in_future` days, Radar makes a service "Review
  <start or end date> from <old> to <new>" on the log entry. It has the team of the log entry,
  the deadline today and the state Not started of the Task workflow; when the team is Operations
  NL (`partner_team_logistics`) and the company is Cuneus DU, a second one goes to HR. It sets no
  review count: the row in the to-do list with today's deadline is enough. Tests:
  `crewradar/tests/test_review_service_on_change.py`. These services run on the Task workflow,
  so they have the same team step as the bounce task (§ 6).

  **Answer (Ries, 26-Oct-2026).** As recommended: in the first build a question does not raise
  the review count. Like the date review services, it is a row with today's deadline in the to-do
  list of the team.

- [x] **Q10 — A chatter button "Team Question"**

  **Situation.** Users write to colleagues from the chatter today (Send message, the Email Sender
  Wizard). Add Service is on the record, not in the chatter. A button next to Send message and
  Log note is where the user already is.

  **Question.** Does the chatter get a button "Team Question" that opens the start screen of Q4,
  on every record that can have a service?

  **Recommended.** Yes. Q4 and Q10 are then one screen: the team that must answer, the question,
  the deadline. Save makes the question service, a child of the record (Q2).

  **Answer, in part (Ries, 26-Oct-2026).** The inline reply button is part of Q10, not later
  work: a question message in the chatter gets a Reply button on the message itself, which opens
  the Reply step (Q5) of that question service with the message in view. Still to confirm: the
  chatter button "Team Question" and the template in Add Service open the same start screen
  (Q4). Both show only when the system parameter is on (decision 8).

  **Answer (Thijs, 26-Oct-2026).** Yes, the chatter gets a button "Team Question" that opens
  the start screen of Q4. The template "Internal Question" in Add Service opens the same
  screen. Found in the code (26-Oct-2026): Add Service (`riverflow.start.service`,
  `riverflow/wizards/riverflow_start_service_wizard.py`) shows a button per template, and
  `action_apply_template` copies the template at once; for this template the button must open
  the start screen instead. Add Service already hides a template that may not hang on the
  record (`_template_placement_allowed`); the chatter button follows the same rule.

- [x] **Q11 — The question and the answer in the chatter of the parent**

  **Situation.** The question service has its own chatter. A user who reads the parent's chatter
  does not see it. Two ways: (a) Radar posts the question and the answer also as a note on the
  parent, as the bounce task posts the same note on the parent and the child; (b) the parent's
  chatter also loads the messages of its question services, which changes how Odoo's chatter
  loads messages.

  **Question.** Which way?

  **Recommended.** (a). It uses Odoo's chatter as it is, and each note links to the question
  service. A reply goes on the question service, not on the parent note; the note says so.

  **Answer (Thijs, 26-Oct-2026).** Neither (a) nor (b) for the answer. Answer gives the
  question service back to the team that asked, so the answer appears at the top of that
  team's Radar. Example: Operations NL asks whether the apartment is free; HR sees the question
  in its Radar and answers it; Operations NL now sees the service back in its Radar and goes on
  with its work. This revises decision 3: Answered is no longer an end state, and the team that
  asked closes the question.

- [x] **Q12 — How Radar knows the team that asked**

  **Situation.** Answer gives the service back to the team that asked (Q11). Radar cannot find
  the team of a user today: no user has a home team on production, and the default team comes
  only with the favorites build. The service stores only the team that must answer.

  **Question.** Does the start screen get a field "Asked by team" that the service keeps, and
  that Answer uses as the new Responsible team?

  **Recommended.** Yes, required, filled from the user's default team once the favorites build
  gives one, else picked by the user. It keeps this build independent of the favorites plan.

  **Answer (Thijs, 26-Oct-2026).** Yes. The question service gets a field for the team that
  asked; the start screen fills it with the default team of the user, and the user can change
  it. Answer makes this team the Responsible team. Until the favorites build gives users a
  default team, the field starts empty and the user picks the team.

  **Revised (Thijs, 27-Oct-2026).** There is no default team: the
  [Team membership](../references/roadmap.md) plan gives a user a list of teams (`member_team_ids`)
  and nothing more (its decisions 1 and 2). The start
  screen fills the field when the user is a member of exactly one team; otherwise the user
  picks it, because only the user knows for which team the user asks (for example Bastiaan, a
  member of Planning and of Sales). Answer makes this team the Responsible team.

  **Order (Ries, 27-Oct-2026).** The Internal Question is built first, and the team membership
  later. Until the membership exists, the field starts empty and the user picks the team that
  asked.

- [x] **Q13 — The chatter of the parent after Q11**

  **Situation.** Ries asked for the questions in the chatter of the parent (the open design
  point in § 4, agreed to build and then simplify). Q11 solves another part: the asker gets the
  answer. A user who opens the parent record still does not see the question or the answer in
  its chatter, only in the list of child services.

  **Question.** Is the display of the questions in the chatter of the parent dropped, or kept
  for a later build?

  **Recommended.** Kept for a later build. The first build has the round trip through the Radar;
  the team then judges whether the list of child services is enough.

  **Answer (Thijs, 26-Oct-2026).** Kept for a later build. Ries's design gave the answer back
  in two ways: Reply to the asker's team, or Answer with the answer shown in the chatter of the
  parent. The second way had no notice: nothing put the parent back in the asker's Radar. Q11
  adds that notice and does not replace what Ries wanted from the chatter, so the chatter
  display stays in the plan for the build after the first one.

## 6. Separate point: the bounce task loses its team

*Found 26-Oct-2026, not part of this build.* "Review email bounce"
(`riverflow.template_service_review_email_bounce`, riverflow 19.0.1.1281) runs on the Task
workflow and takes the Responsible team of its parent. No Task transition sets
`to_responsible_team_id`, so on Start Progress, Stop Progress and Re-start the user must pick
the team again on the step screen; a wrong pick moves the bounce task out of the Radar of the
team. Not checked yet: whether this happened on production.
To decide: give the bounce task a workflow that keeps the team (as the Internal Question
workflow does), or a generic riverflow fix. The review services of a changed start or end date
of a log entry (`crewradar_log_entry_review.py`, Q9) are on the Task workflow too, and have the
same team step. Basecamp to-do (Ries, 26-Oct-2026):
[BC 10441471477](https://3.basecamp.com/5527227/buckets/38887735/todos/10441471477). Roadmap line:
`radar:crewradar-intro/references/roadmap.md`, *Data Entry and UX*.
