---
name: riverflow-bot-execute
description: Bot Execute API, one-live-slot gating, inline queue drain, signed-in login-park resume, and human transition fence in riverflow.
---
# Riverflow — Bot Execute and One Live Slot

Part of [Riverflow](../SKILL.md).

## Bot Execute

**One live slot (derived).** Why: a bot that shares one browser and one login must not run two isolated turns at once. `_bot_dispatch_gate` defers when `_bot_one_live_slot_defers()` is true. The gate is generic. Which states hold the slot is a workflow XML flag (`bot_login_hold`). Strict at dispatch: any other claimed in-progress peer defers a fresh-work queue. A SLA-less login park does not occupy. Relaxed at consume: only a consumed, in-SLA peer defers (`_bot_claim_is_live`). Exclude-self: a parked login's own resume always admits. Fresh work never jumps it. Drain: `_bot_drain_peers` is the **primary** release. It runs in the occupant's own `write` transaction when that record leaves `in_progress` or `bot_login_hold`. A queued sibling wins. If none waits, drain resumes one fresh SLA-less login park (`_bot_resume_login_park`). Dequeue means the **slot is free after a fill ends**. It does not mean a browser is available. Linger reuse is how Relogin can skip a new sign-in. The mixin `_bot_resume_login_park` is a no-op. An owning app overrides it. The MFNL override writes *Needs Login* → *Register Login* (inline Relogin claim). It skips the login wizard. It skips when a dance is live. A leftover park older than `_BOT_LOGIN_PARK_FRESH_HOURS` (4) stays human-owned. The 3-min `bot_dispatch_queue` cron is the catch-up belt for queue. It does not promote parks. If the next adopt lands more than 2 min after the occupant's linger, the drain missed. The inline dispatch and the park resume each run under a savepoint, and every failure but one stays there, so a hand-off or an exit never breaks. The one exception is Odoo's own retryable class (`PG_CONCURRENCY_EXCEPTIONS_TO_RETRY`: a serialization failure, a deadlock, a lock timeout). That error propagates, because the HTTP layer rolls the whole request back and replays it up to five times. Why: the drain's channel post and the bot's own narration post bump the same `discuss_channel` row, and on test1 (2026-09-06 14:50:24 UTC) the collision was swallowed and became the belt's delay instead of a replay. Tests: `test_bot_one_live_slot` (drain and park resume propagate; a plain error still never breaks the exit) and `test_bot_harness_seam` (the hand-off write propagates). Mid-turn (`linger_until == 0` on the browser row) is not adoptable. No occupancy fields on `oteny.bot`. D238 lock mechanics stand. Which states set `bot_login_hold` stays in the owning app's workflow XML. The operator surface for the same derived slot lives on **Oteny Bots** (`/odoo/oteny-bots`), not in this engine. See [oteny-bot](../../oteny-bot/SKILL.md). Helpers `_bot_one_live_slot_occupant_of_workflow` and `_bot_one_live_slot_queued_of_workflow` feed that UI.

**The bot crons on a neutralized copy (Radar dev team, 2026-10-20).** Neutralize turns off every cron, and both bot crons (`ir_cron_bot_dispatch_queue`, the catch-up belt, and `ir_cron_bot_reap_timeouts`, the backstop for a dead run) sit in a `noupdate` block, so no deploy turns them on again (on test1 the belt was still off after two deploys, three days after the restore). A copy with a bot but without its crons looks healthy, because a hand-off still dispatches inline, until the first lost dispatch, which then never recovers. Binding a bot to its channel (`oteny.bot.bind_discuss_channel`) on a neutralized database (`database.is_neutralized`) arms both crons, because binding is the deliberate act that connects a bot to this copy. Every provisioner that binds a bot gets the crons; none keeps its own runbook check. Production is never neutralized, so a bind there never changes a cron. This is not the side effect Odoo's `ir.cron.toggle` refuses on a neutralized database: that guard stops a record change from re-enabling a cron by accident. Code: `models/riverflow_oteny_bot.py` (`BOT_CRON_XMLIDS`, `_arm_bot_crons_on_neutralized_copy`, `sudo` because a bot binds as its own seam user). The bind answers `bot_crons_armed`, the xml ids it switched on, so a provisioner can print them. A bot row created directly, without a bind (the pilot path, [pilot-bot-commissioning.md](../../oteny-bot/references/pilot-bot-commissioning.md) §4), does not arm them. Test: `test_bot_crons_armed_on_bind`.

**Button names are actions, not results.** `transition.name` is the form-header caption (lowest `sequence` = `btn-primary`). Name the action the clicker takes; prefix bot-driven transitions with the bot's display name (`Barney: …`). `_compute_transition_buttons_json` hides `bot_role` `claim` / `work` from HR. Why: those exits are the harness, not a human click. A live claim (`_bot_claim_is_live`) shows a working note plus **exactly one** button: that state's `is_bot_timeout` exit, resolved by `riverflow.state.bot_timeout_transition()`. Every other exit stays hidden, because the human fence would refuse it and a button that always errors is worse than none. The timeout exit is the exception because it is the door the reaper takes on that same record once the SLA passes, so a person taking it early makes the same judgement sooner and lands in the same state — one hand-back with two triggers, never a second meaning. A state that declares no timeout exit shows the note alone. A bot-owned `queue` / `in_progress` strip sets `no_primary`, so no blue primary sits on a wait or a fill, and the abort is never the primary either. The same JSON also carries `has_visible_fields` and `action_context_keys`. The form widget ignores those keys. A bot lists this field. It does not `search_read` `riverflow.transition` by name. Full rules + anti-patterns: [workflow-xml-guide — Transition / button naming](workflow-xml-guide.md#transition--button-naming).

**The dialog of a transition wizard reloads the record behind it when it closes** (`reload_on_close`), **except when Odoo closes it with `noReload`** (19.0.1.1385, `transition_buttons.js` `reloadAfterTransition`, also the kanban drop). Odoo passes `noReload` when the wizard's `action_save` returns an action that opens another record in the main window (target current). Why: the form behind the dialog is then destroyed, a load through its services never resolves (`useService`, `web/core/utils/hooks.js`), and the dialog service removes a dialog only after `onClose` resolves (`overlay_service.js`). The dialog then stayed on the screen over the new record, now and then (radar Change Appointment, 2-Nov-2026). Every `onClose` in riverflow's client code follows Odoo's pattern `async ({ noReload } = {}) => { if (!noReload) … }`. Test: hoot `transition_buttons_close.test.js`.

**The transition buttons of a form header fold into one dropdown button when they do not fit** (`transition_buttons.js` `adjustHeaderButtons`, 22-Nov-2026), also a single button; the dropdown lists the same transitions, the primary one in bold. The buttons have priority over the statusbar: they show when they fit next to the other items on the header line, with the statusbar counted at its narrowest (its single dropdown, or the caption above it when that is wider). So the fold point is the same on a load and on a resize in either direction. The statusbar then folds its states into the space that is left. Two couplings to Odoo: the measure briefly shows the statusbar's hidden single dropdown, which `statusbar_field.xml` renders as its last child; and when the fold changes, the field sends a window resize event, because Odoo's statusbar measures its space again only on a resize or on its own render. `.riverflow_header_buttons` keeps `overflow: visible` so Bootstrap's focus ring renders evenly on all four sides instead of clipping three sides between adjacent buttons. At the fold point the header can take two lines for a frame or two. Test: hoot `transition_buttons_fold.test.js`.

**Execute is the wizard door.** `prepare_transition_action` (public on `/json/2/`;
the underscore method is private) returns the same `ir.actions.act_window` a person gets. A bot then calls `oteny.form.session` `open` on that dict. `bot_claim` is open-and-save with no pause. It runs `action_save`. It does not write `state_id` raw. `riverflow_bot_caller` admits the claiming bot at the human fence. A person who clicks while a claim is live is still refused. The recipe the bot reads is the module Talent [`talents/riverflow-execute-talent/`](../../../../talents/riverflow-execute-talent/SKILL.md). Delivery is a talent git path. This skill is the operator surface. Operator pointer: [talent-author-workflow.md](talent-author-workflow.md).

**A transition wizard must carry the record's model** (19.0.1.1238). A wizard
resolves its records through `_workflow_model`. A service wizard opened on a
second, non-service carrier model (a consumer module's own log-entry model,
say) saw no record, built an empty in-memory service, and failed with
"Another user just updated this record". `_prepare_transition_action` now
refuses that pairing at the button and names both models. Give a second
carrier's transitions an action whose wizard applies to it, such as
`<carrier_module>.log_entry_transition_action`. A consumer module's own
generic-carrier test runs that way, and a second test pins the refusal.

**The wizard dialog title is one rule** (2026-10-03).
`riverflow.transition._wizard_dialog_title()` returns "workflow | transition",
or the transition name alone for a start transition (no from-state).
`_prepare_transition_action` uses it, and so must every wizard that reopens
itself (a warning, a retry): an `act_window` without `name` shows "Odoo" as
the dialog title. First consumer: rivercreds
`rivercreds.credential.wizard._reopen_wizard`, after an A1 Ship upload
reopened as "Odoo" on a manual-entry warning. Test:
`test_credential_wizard_round_trip` (crewradar_cuneus_sign, in radar).

**Execute vs. dispatch — two layers.** Execute (strip → open wizard →
footer) is always on: a person, a tester, and a bot share this layer,
and it never requires `bot_role`. Dispatch (`bot_role`, `is_owned_by_bot`,
the claim token, the isolated turn) is optional and layers on top — a
mailbox bot working a plain service can execute without ever touching
dispatch. Do not make execute depend on dispatch: today's hide ("a
person never sees `claim` / `work`") is a filter on the same compute,
and it fires only when a transition has those roles declared.

| Caller | Calls |
| --- | --- |
| Person | 0 extra — the form already has the JSON |
| Harness / reaper | 1 — `bot_claim` |
| Agent, no fields to fill | 1, after the DTO read — open-and-act |
| Agent that must fill fields | 1 open, N `set`, 1 `save` |
| Forbidden | A second strip method. Talent-built `fields_spec`. |

**`bot_token_check`.** Why: a filing skill must probe the claim epoch before an irreversible portal submit. `res_id` is optional. `work_token` alone resolves the record. Extra kwargs are ignored so a leftover `number` cannot 422. The Talent should still send both (`res_id` + `work_token`) in two-dispatch / filing Step 4A.

**Keep `state.name` unique inside one workflow.** The service list groups by `"<state> | <workflow>"`. `bot_work_queue` also returns `state.name` (not the xmlid) as `in_progress_state` / `expect_state_in`. Two states that share a label collapse into one list group, and a refusal or escalation can no longer name which state. A strip-friendly qualifier is fine (`Barney is filling (after login)`). Do not alias two states just to share one strip label.
## One Live Slot and Login-Park Resume

A bot that shares one browser session and login uses `riverflow.state.bot.mixin` (`riverflow_state_bot_mixin.py`) to prevent concurrent isolated runs on the same workflow:

- **Live slot gating (`_bot_dispatch_gate` / `_bot_one_live_slot_defers`)**: Defers dispatch when another active record of the same workflow holds the live slot (an `in_progress` claim or a `bot_login_hold` state with an SLA). A SLA-less login park does not occupy the slot.
- **Inline drain (`write` → `_bot_drain_one_peer`)**: When a record leaves a slot-holding state (`bot_stage == "in_progress"` or `bot_login_hold`), Riverflow drains the oldest queued peer of the same workflow immediately (the 3-minute `bot_dispatch_queue` cron acts as the correctness belt).
- **Signed-in `work`-exit login-park resume (`_bot_drain_login_park` / `_bot_resume_login_park`)**: If no queued peer waits, Riverflow resumes at most one fresh SLA-less login park (`write_date >= now - 4 hours`, `_BOT_LOGIN_PARK_FRESH_HOURS = 4`) **only** when the departing record left an `in_progress` state via a signed-in `work` exit (`is_bot_timeout = False`, target not `bot_login_hold`, and not `bot_reap`). An escalation, timeout, reaper exit, or another login-wall park never resumes parked peers. The domain app overrides `_bot_resume_login_park()` to move the parked record into its resume queue state (and the external host's browser start gate, e.g. `reuse_window_if_younger_than_minutes: 45`, reuses a fresh signed-in window).
- **Human transition fence (`_bot_assert_human_transition_allowed`)**: Blocks human transitions while an isolated bot run holds a live claim, except the state's `is_bot_timeout` hand-back exit.
