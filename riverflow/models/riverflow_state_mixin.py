import ast
from datetime import timedelta
import json
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.addons.riverflow.models.riverflow_transition_mixin import RiverflowTransitionMixin  # type: ignore

from .riverflow_state import DEADLINE_FIELDS

_logger = logging.getLogger(__name__)
_EXPLICIT_DEADLINE_KEYS = frozenset((*DEADLINE_FIELDS, "deadline"))


class RiverflowWorkflowStateMixin(RiverflowTransitionMixin):
    _name = "riverflow.state.mixin"
    _description = "Mixin to support workflow state in any model"

    # Current workflow. Not a computed field, so it can be set in the form view
    # and the user can then select the state. If state is change later in write/create, we keep
    # the workflow_id as it was set initially, so it represents the front office workflow/work status
    workflow_id = fields.Many2one(
        "riverflow.workflow",
        domain="[('model', '=', model)]",
        string="Workflow",
        tracking=True,
        index=True,
    )

    front_office_workflow_id = fields.Many2one(
        "riverflow.workflow",
        domain="[('model', '=', model)]",
        string="Front Office Workflow",
        help="Used to remember the front office workflow, once the state is set to a back office workflow. The front office workflow is used to flag if the service is a supply order.",
        compute="_compute_front_office_workflow_id",
        store=True,
        index=True,
    )

    state_id = fields.Many2one(
        "riverflow.state",
        "State",
        tracking=True,
        index=True,
        help="Current workflow state",
    )
    state_id_statusbar_json = fields.Json(
        "Statusbar Info", compute="_compute_state_id_statusbar_json", store=False
    )
    from_transition_ids = fields.Many2many(
        "riverflow.transition",
        compute="_compute_from_transition_ids",
    )

    current_workflow_name = fields.Char(
        "Workflow name",
        related="workflow_id.name",
        store=True,
        index=True,
    )
    state_name = fields.Char("State name", related="state_id.name", store=True, index=True)

    state_json = fields.Json(string="Workflow State", compute="_compute_state_json", store=False)
    transition_buttons_json = fields.Json(
        string="State Actions",
        compute="_compute_transition_buttons_json",
        store=False,
    )

    deadline = fields.Date(
        string="Deadline",
        compute="_compute_deadline",
        store=True,
        index=True,
        help="Planning deadline.",
    )

    timing_json = fields.Json(
        "Timing",
        compute="_compute_timing_json",
        store=False,
    )

    is_end_state = fields.Boolean(
        "Is End State",
        compute="_compute_is_end_state",
        store=True,
        index=True,
    )

    # = self._name, made accessible for use in the filter-domain of the workflow dropdown
    model = fields.Char(compute="_compute_model", help="Model on which the workflow runs.")

    @api.model
    def default_get(self, fields_list):
        res = super(RiverflowWorkflowStateMixin, self).default_get(fields_list)
        res["model"] = self._name
        return res

    @api.model
    def _compute_model(self):
        for record in self:
            record.model = record._name

    @api.onchange("workflow_id", "state_id")
    def on_change_workflow_id(self):
        for s in self:
            if s.workflow_id and not s.state_id:
                startStates = self.env["riverflow.state"].search(
                    [
                        ("workflow_id", "=", s.workflow_id.id),
                    ],
                    limit=1,
                    order="sequence,name,id",
                )
                if len(startStates):
                    s.state_id = startStates[0]

    @api.depends("state_id", "state_id.from_transition_ids")
    def _compute_from_transition_ids(self):
        Transition = self.env["riverflow.transition"]
        state_ids = {s.state_id.id for s in self if s.state_id}
        start_wf_ids = {s.workflow_id.id for s in self if not s.state_id and s.workflow_id}

        by_state = {}
        if state_ids:
            transitions = Transition.search([("from_state_id", "in", list(state_ids))], order="sequence,id")
            for trans in transitions:
                by_state.setdefault(trans.from_state_id.id, []).append(trans.id)

        by_workflow = {}
        if start_wf_ids:
            start_transitions = Transition.search(
                [("from_state_id", "=", False), ("workflow_id", "in", list(start_wf_ids))],
                order="workflow_name,sequence,id",
            )
            for trans in start_transitions:
                by_workflow.setdefault(trans.workflow_id.id, []).append(trans.id)

        all_ids = [tid for tids in by_state.values() for tid in tids] + [
            tid for tids in by_workflow.values() for tid in tids
        ]
        prefetch_ids = tuple(dict.fromkeys(all_ids)) if all_ids else ()

        for s in self:
            if s.state_id:
                tids = by_state.get(s.state_id.id)
            elif s.workflow_id:
                tids = by_workflow.get(s.workflow_id.id)
            else:
                tids = None
            s.from_transition_ids = Transition.browse(tids).with_prefetch(prefetch_ids) if tids else Transition

    def _compute_state_json(self):
        # for rendering just the state name and workflow name
        for record in self:
            wf_state_text = record.current_workflow_name or ""
            if wf_state_text or record.state_name:
                state_text = record.state_name or "Not Started"
                wf_state_text = state_text  # " | ".join([wf_state_text, state_text])

            # todo: store the icon so its not a lookup
            icon = record.workflow_id.icon or ""
            is_end_state = record.is_end_state == True

            state_json = {
                "text": wf_state_text,
                "workflow_name": record.current_workflow_name,
                "workflow_icon": icon,
                "is_end_state": is_end_state,
                # this is not a start transition, so we can refresh the underlying list/form view
                "reload_on_close": True,
                "buttons": [],
            }

            record.state_json = state_json

    def _user_sees_bot_work_transitions(self):
        """True only for the bound bot user. HR never sees claim / work."""
        if "oteny.bot" not in self.env:
            return False
        return bool(
            self.env["oteny.bot"].sudo().search(
                [("bot_user_id", "=", self.env.uid)], limit=1
            )
        )

    def _format_bot_working_clock(self, when):
        """Naive UTC Datetime as the viewing user's wall clock.

        Form widgets already convert via ``env.tz``. The working-note banner
        interpolates the same instants as text, so it must convert too.
        """
        if not when:
            return ""
        local = fields.Datetime.context_timestamp(self, when)
        return fields.Datetime.to_string(local) or ""

    def _bot_working_note(self):
        """Generic strip when a live claim hides every button."""
        self.ensure_one()
        started = self.bot_work_started_at
        sla = self.state_id.bot_timeout_minutes
        deadline = started + timedelta(minutes=sla) if started and sla else False
        return _(
            "The bot is working. Started %(started)s. It is handed back at "
            "%(deadline)s if it does not finish.",
            started=self._format_bot_working_clock(started),
            deadline=self._format_bot_working_clock(deadline),
        )

    def _transition_button(self, transition, index, primary, extras_cache=None):
        """One button row for ``transition_buttons_json``. Extracted so the live-claim branch
        below can render the abort with exactly the shape every other button has — a second
        copy of this dict would drift the moment a key is added."""
        self.ensure_one()
        transition_id = (
            transition.id.origin if isinstance(self.id, api.NewId) else int(transition.id)
        )
        button = {
            "index": index,
            "caption": transition.name,
            "help": transition.description,
            "action": "action_button_click",
            "primary": primary,
            # context is posted back to the server side action method
            "context": {
                "transition_id": transition_id,
            },
        }
        if extras_cache is not None and transition_id in extras_cache:
            extras = extras_cache[transition_id]
        else:
            extras = self._transition_button_extras(transition)
            if extras_cache is not None:
                extras_cache[transition_id] = extras
        button.update(extras)
        return button

    @api.depends(
        "state_json",
        "from_transition_ids",
        "bot_work_started_at",
        "bot_run_started_at",
        "state_id.bot_stage",
        "state_id.bot_timeout_minutes",
        "state_id.is_owned_by_bot",
    )
    def _compute_transition_buttons_json(self):
        # for rendering the transition buttons below the state name
        sees_bot_work = self._user_sees_bot_work_transitions()
        hide_bot_work = not sees_bot_work
        extras_cache = {}
        for record in self:
            transition_buttons = dict(record.state_json or {})
            transition_buttons["buttons"] = []
            if (
                hasattr(record, "_bot_claim_is_live")
                and record._bot_claim_is_live()
                and not sees_bot_work
            ):
                transition_buttons["working_note"] = record._bot_working_note()
                # Every other exit stays hidden while the run is live — the fence in
                # _bot_assert_human_transition_allowed would refuse it anyway, and a button
                # that always errors is worse than no button. The state's own timeout exit is
                # the exception: it is the hand-back the reaper takes on the clock, and the
                # note beside it names the hour that will happen. A person who can see the run
                # is dead needs that door NOW, on the panel that told them to wait.
                abort = record.state_id.bot_timeout_transition()
                if abort:
                    transition_buttons["buttons"] = [
                        record._transition_button(abort, 0, False, extras_cache=extras_cache)]
                record.transition_buttons_json = transition_buttons
                continue
            transition_ids = record.from_transition_ids
            no_primary = bool(
                record.state_id
                and record.state_id.is_owned_by_bot
                and record.state_id.bot_stage in ("queue", "in_progress")
            )
            if transition_ids:
                index = 0
                for transition in transition_ids:
                    if hide_bot_work and transition.bot_role in ("claim", "work"):
                        continue
                    if not record._is_transition_offered(transition):
                        continue
                    if not record.state_id:
                        # The start transition to the first state can be skipped, as that is a no-op
                        # its typically named "Not Started" and used in the Start-new wizard to create a new record in the first state
                        # in these, we are handling a record that is already created and the null state is logically the first state
                        if transition.from_state_id.id == False and transition.name == "Not Started":
                            continue

                    primary = (not no_primary) and index == 0
                    transition_buttons["buttons"].append(
                        record._transition_button(transition, index, primary, extras_cache=extras_cache))
                    index += 1

            record.transition_buttons_json = transition_buttons

    def _linked_transition_buttons_json(self):
        """The transition buttons of this record for the header of another form that
        shows the workflow of a linked record (radar: a credential shows its
        service). The JSON names this record (``res_model``, ``res_id``), so the
        widget runs the transitions on it, and the other form loads again after
        each transition."""
        self.ensure_one()
        return dict(
            self.transition_buttons_json or {},
            res_model=self._name,
            res_id=self.id,
            layout="form_header",
            reload_on_close=True,
        )

    def _compute_state_id_statusbar_json(self):
        State = self.env["riverflow.state"]
        wf_ids = {
            (r.state_id.workflow_id.id if r.state_id else r.workflow_id.id)
            for r in self
        }
        wf_ids.discard(False)
        states_by_wf = {}
        if wf_ids:
            all_states = State.search([("workflow_id", "in", list(wf_ids))])
            for state in all_states:
                states_by_wf.setdefault(state.workflow_id.id, []).append(state)

        for record in self:
            current_state_id = record.state_id
            if current_state_id:
                workflow_id = current_state_id.workflow_id.id
            else:
                workflow_id = record.workflow_id.id

            state_ids = states_by_wf.get(workflow_id, ())

            status_json = {"states": []}
            is_first = True
            last_visible_state = None

            for state in state_ids:
                if current_state_id:
                    is_current_state = state.id == current_state_id.id
                else:
                    is_current_state = is_first
                    is_first = False

                if not state.hide_in_statusbar or is_current_state:
                    last_visible_state = state
                    status_json["states"].append(
                        {
                            "value": state.id,
                            "label": state.name,
                            "isFolded": state.hide_in_statusbar,
                            "isSelected": is_current_state,
                        }
                    )

            record.state_id_statusbar_json = status_json

            # Check if last state has transition to another workflow
            if not last_visible_state or not last_visible_state.from_transition_ids:
                continue

            first_transition = last_visible_state.from_transition_ids[0]
            if first_transition.to_state_id.workflow_id != last_visible_state.workflow_id:
                # Add the target state to next workflow (e.g 'Registered' of 'Back office' workflow)
                target_state = first_transition.to_state_id
                status_json["states"].append(
                    {
                        "value": target_state.id,
                        "label": target_state.name,
                        "isFolded": target_state.hide_in_statusbar,
                        "isSelected": False,
                    }
                )

            record.state_id_statusbar_json = status_json

    def _is_transition_offered(self, transition):
        """Whether this record shows the button of ``transition`` from its state.

        A workflow module overrides it to hide a step that does not fit the
        record now, for example a step that is right only after an appointment
        date has passed. The button strip and a card dropped on a board read
        the buttons, so both follow it."""
        return True

    def _transition_button_extras(self, transition):
        """Keys the form widget ignores. A bot reads them from the same JSON."""
        keys = self._transition_action_context_keys(transition)
        parsed = {key: True for key in keys}
        default_id = self.env["ir.model.data"]._xmlid_to_res_id(
            "riverflow.transition_action_default", raise_if_not_found=False
        )
        if default_id and transition.action_id.id == default_id:
            visible = bool(
                parsed.get("followup_in_days") or parsed.get("snooze_deadline_days")
            )
        else:
            visible = True
        return {
            "has_visible_fields": visible,
            "action_context_keys": keys,
        }

    def _transition_action_context_keys(self, transition):
        raw = transition.action_context
        if not raw:
            return []
        try:
            parsed = ast.literal_eval(raw) or {}
        except (ValueError, SyntaxError):
            return []
        if not isinstance(parsed, dict):
            return []
        return list(parsed.keys())

    def action_button_click(self):

        return self._prepare_transition_action()

    def action_kanban_drop(self, from_state_id, to_state_id):
        """A card dropped in another column of a board grouped by state (radar
        pipeline applicants plan, decision 127).

        A state changes only through a step, because the step screen does the
        step's work (a contract started, a date asked, a note required). So a drop
        never writes the state: it opens the screen of the first step that leads
        into the column, as a click on that button would. The record's own button
        strip decides which steps count, not the transitions table: the strip
        already hides the bot's claim and work steps from a person, and every exit
        but the hand-back while a bot run is live.

        ``from_state_id`` is the column the card was dragged from. The board can be
        older than the record, and a step chosen from a state the user did not see
        would surprise them, so a stale card is refused like a stale button."""
        self.ensure_one()
        if self.state_id.id != (from_state_id or False):
            raise UserError(_("Another user just updated this record. Please refresh and try again."))

        buttons = self.transition_buttons_json.get("buttons", [])
        offered = self.env["riverflow.transition"].browse(
            [button["context"]["transition_id"] for button in buttons]
        )
        step = offered.filtered(lambda transition: transition.to_state_id.id == to_state_id)[:1]
        if step:
            return self.with_context(transition_id=step.id)._prepare_transition_action()

        # No step leads there (for example Applicant to Offboarding). The card
        # stays, and the notice names the steps the card does offer, so the user
        # sees the way forward instead of only a refusal.
        from_name = self.state_id.name or _("Not Started")
        to_name = self.env["riverflow.state"].browse(to_state_id).name or _("Not Started")
        message = _("No step leads from %(from_state)s to %(to_state)s.", from_state=from_name, to_state=to_name)
        if buttons:
            message += " " + _(
                "Steps from %(from_state)s: %(steps)s.",
                from_state=from_name,
                steps=", ".join(button["caption"] for button in buttons),
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"message": message, "type": "warning", "sticky": False},
        }

    def _audit_log_remark(self, key, label, text):
        """Add a remark to the audit log of these records when oteny_audit is installed:
        which transition ran, or which process changed the state. The audit log records
        only changed values, so without the remark two transitions into the same state
        look the same, and a transition back to the same state leaves no row at all.
        Riverflow does not depend on oteny_audit; without it, this does nothing."""
        if "oteny.audit.log" in self.env:
            self.env["oteny.audit.log"]._log_remark(self, key, label, text)

    def write(self, vals):
        self._sync_workflow_with_state(vals)
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        state_ids = {vals["state_id"] for vals in vals_list if vals.get("state_id")}
        if state_ids:
            self.env["riverflow.state"].browse(list(state_ids)).fetch(["workflow_id"])
        for vals in vals_list:
            self._sync_workflow_with_state(vals)
        records = super().create(vals_list)
        # self.env["riverflow.auto.add.service"].auto_add_services(records)
        return records

    def _sync_workflow_with_state(self, vals):
        if "state_id" in vals:
            if vals["state_id"]:
                new_state = self.env["riverflow.state"].browse(vals["state_id"])
                vals["workflow_id"] = new_state.workflow_id.id
            else:
                vals["workflow_id"] = False

    def _compute_deadline(self):
        pass

    @api.depends("deadline", "is_end_state")
    def _compute_timing_json(self):
        Service = self.env["riverflow.service"]
        for record in self:
            if not record.deadline:
                record.timing_json = False
                continue

            date_str = record.deadline.strftime(Service.DATE_FORMAT)

            today = fields.Date.today()
            days_remaining = (record.deadline - today).days
            is_past = record.deadline < today
            is_today = record.deadline == today

            record.timing_json = {
                "relative_days": "",
                "date": date_str,
                "days_remaining": days_remaining,
                "is_past": is_past,
                "is_today": is_today,
                "is_end_state": record.is_end_state,
            }

    @api.depends("state_id.is_end_state")
    def _compute_is_end_state(self):
        for record in self:
            if record.state_id:
                record.is_end_state = record.state_id.is_end_state
            else:
                # start transitions are not end states
                # = len(record.from_transition_ids) == 0
                # however, a blank state is considered to be 'always active' therefore not an end state
                record.is_end_state = False

    @api.depends("state_id", "workflow_id")
    def _compute_front_office_workflow_id(self):
        for record in self:
            has_front_office_workflow = record.state_id and not record.state_id.is_back_office_state
            if has_front_office_workflow:
                record.front_office_workflow_id = record.state_id.workflow_id
            else:
                # Odoo requires compute methods to set the field, or else it will disable the compute
                record.front_office_workflow_id = record.front_office_workflow_id

    # --- Child services of a record in a workflow (radar pipeline applicants
    # plan, decisions 145-147) ---------------------------------------------------
    #
    # One meaning of "child services" for every record with a workflow: for a
    # service its child services (riverflow.service overrides the method); for
    # any other record (an employee, a log entry, a ship) the services whose
    # subject it is. The closing walk of Q162 and the refusal of decision 145
    # both read it, so a state that ends an employee's employment can close his
    # services that are not started, and a transition can refuse while his
    # services are still open.

    def _workflow_child_services(self):
        """The services whose subject is this record. A service whose parent has
        the same subject is reached through that parent. Checks active and the
        tombstone explicitly: a transition can run with active_test=False."""
        self.ensure_one()
        services = self.env["riverflow.service"].search(
            [("res_model", "=", self._name), ("res_id", "=", self.id), ("is_this_a_template", "=", False)]
        )
        return services.filtered(
            lambda service: service.active
            and not service.to_be_deleted
            and not (service.parent_id.res_model == self._name and service.parent_id.res_id == self.id)
        )

    def _execute_child_transitions(self, signal=None):
        """Let the child services below execute their own closing transition
        when this record entered a state that ends the case
        (``execute_child_transitions`` on the state; radar pipeline applicants
        plan, Q162; for any record with a workflow since decision 147).

        ``signal`` is the value that a transition names in its action context
        (``execute_child_transitions``): a transition back whose work below is moot,
        while its target state does not end the case (radar A1 Needs
        Correction). It replaces the value of the state for that save.

        Called after a transition (``riverflow.transition.wizard.action_save``)
        and by code that moves a record into such a state without a transition
        (a bulk upload, an automatic close), so every way into the state has the
        same effect.

        Each open child service whose current state has a transition marked
        with the same value (``execute_on_parent_transitions``) executes that
        transition through its own transition wizard: its note, its deadline
        setting and its side effects run as when a person clicks it, and nothing
        writes the state directly. The whole tree is walked. A child service
        that is closed, or that this rule just closed, is descended through,
        because its open child services belong to the same finished case. A
        started child service has no marked transition: it stays open and the
        walk does not descend into it, so the person who works on it also
        decides about the services below it.
        """
        for record in self:
            record_signal = signal or record.state_id.execute_child_transitions
            if record_signal:
                record._workflow_child_services()._execute_signal_down(record_signal)

    def _child_transitions_signal(self, transition):
        """The value with which ``transition`` closes the child services below:
        the one its action context names, else the one of its target state."""
        self.ensure_one()
        return (
            self._prepare_action_context(transition).get("execute_child_transitions")
            or transition.to_state_id.execute_child_transitions
        )

    def _open_services_left_by(self, transition):
        """The open child services of this record that stay open when
        ``transition`` saves (decision 145): what the transition closes by
        itself does not count. Reads the same rule as the closing walk
        (``_open_services_left`` mirrors ``_execute_signal_down``), so the
        refusal and the walk never disagree."""
        self.ensure_one()
        return self._workflow_child_services()._open_services_left(self._child_transitions_signal(transition))

    def _run_state_entry_cascades(
        self,
        target_state,
        *,
        cancel_children=False,
        child_transition_signal=None,
        after_deferred_children=None,
    ):
        """Run the post-write cascades for entering ``target_state``.

        Shared by ``riverflow.transition.wizard.action_save`` and
        ``_enter_state_programmatically`` so interactive transitions and
        programmatic state entries execute the same cascade sequence:

        1. Optional subtree cancellation (``cancel_children``) before deferred
           children so a cancelled child never blocks a fresh clone.
        2. Deferred template children (``_create_deferred_children``).
        3. Optional ``after_deferred_children(record)`` hook (used by the
           transition wizard for ``create_related_records`` so wizards see the
           full child tree before completion cascades run).
        4. Parent auto-progress (``_check_parent_auto_progress``).
        5. Child completion/cancellation cascade (``_cascade_done_to_children``).
        6. Child transition signal walk (``_execute_child_transitions``).
        """
        for record in self:
            if cancel_children and hasattr(record, "_cascade_cancel_to_subtree"):
                record._cascade_cancel_to_subtree()
            if hasattr(record, "_create_deferred_children"):
                record._create_deferred_children(target_state)
            if after_deferred_children is not None:
                after_deferred_children(record)
            if hasattr(record, "_check_parent_auto_progress"):
                record._check_parent_auto_progress()
            if hasattr(record, "_cascade_done_to_children"):
                record._cascade_done_to_children()
            record._execute_child_transitions(child_transition_signal)

    def _enter_state_programmatically(self, target_state, vals=None, remark=None):
        """Enter ``target_state`` from Python code without a transition wizard.

        Keeps programmatic state changes consistent with
        ``riverflow.transition.wizard.action_save``:

        - Respects the bot-claim fence: skips and returns ``False`` when a live
          bot run holds this record (unless ``riverflow_bot_caller`` is set in
          context), matching ``_bot_assert_human_transition_allowed`` without
          raising.
        - On a state change (``self.state_id != target_state``):
          - Applies ``target_state._deadline_entry_vals()`` on models with
            ``use_project_deadline_from`` unless ``vals`` explicitly specifies
            any deadline field (``use_project_deadline_from``,
            ``project_deadline``, ``days_relative_to_project``, or
            ``deadline``).
          - Writes ``state_id`` plus ``vals`` in one ``write()`` call, logs
            ``_audit_log_remark("process", _("Transition"), remark)`` when
            ``remark`` is given, and runs
            ``_run_state_entry_cascades(target_state)``.
          - Returns ``True``.
        - On a same-state update (``self.state_id == target_state``):
          - Omits ``state_id`` so ``_on_state_changed`` and bot-clock resets do
            not fire spuriously, leaves ``deadline_on_entry`` unapplied, and
            skips state-entry cascades.
          - Returns ``False`` when no other values remain to write (idempotent
            no-op); otherwise writes ``vals``, logs ``remark`` if given, and
            returns ``True``.
        """
        self.ensure_one()
        if not target_state:
            return False
        target_state.ensure_one()

        if (
            not self.env.context.get("riverflow_bot_caller")
            and hasattr(self, "_bot_claim_is_live")
            and self._bot_claim_is_live()
        ):
            _logger.info(
                "Skipping programmatic state entry to %s on %s(%s): live bot claim active.",
                target_state.display_name,
                self._name,
                self.id,
            )
            return False

        write_vals = dict(vals or {})
        if self.state_id == target_state:
            write_vals.pop("state_id", None)
            if not write_vals:
                return False
            self.write(write_vals)
            if remark:
                self._audit_log_remark("process", _("Transition"), remark)
            return True

        write_vals["state_id"] = target_state.id
        if (
            "use_project_deadline_from" in self._fields
            and not (_EXPLICIT_DEADLINE_KEYS & write_vals.keys())
        ):
            entry_vals = target_state._deadline_entry_vals()
            if entry_vals:
                write_vals.update(entry_vals)

        self.write(write_vals)
        if remark:
            self._audit_log_remark("process", _("Transition"), remark)
        self._run_state_entry_cascades(target_state)
        return True
