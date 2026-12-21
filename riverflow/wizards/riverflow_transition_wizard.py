from datetime import timedelta

from odoo import models, fields, api, _, Command
from odoo.exceptions import UserError, ValidationError
from odoo.tools import is_html_empty

from ..models.riverflow_state import DEADLINE_FIELDS


WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _normalized(key, value):
    """One form per deadline value, so a screen value and a record value compare
    equal: a date string and a date are the same date; an empty value is False."""
    if key == "project_deadline":
        return fields.Date.to_date(value) if value else False
    if key == "days_relative_to_project":
        return int(value or 0)
    return value or False


class TransitionWizard(models.AbstractModel):
    _name = "riverflow.transition.wizard"
    # Every transition wizard can hold its OK on errors and warnings by
    # overriding _save_check(); the root view below shows the findings box.
    _inherit = ["riverflow.save.check.mixin"]
    _description = "Transition action base Wizard"

    _workflow_model = "definedInDerivedClass"

    transition_id = fields.Many2one("riverflow.transition", "Transition")
    transition_description = fields.Html("Description", compute="_compute_transition_description")
    transition_description_invisible = fields.Boolean()

    # in each derived class, define the records_to_transition_ids field to be of the correct co-model
    # active_test=False: a transition may start from an archived record (a state that
    # archives, or a user's Archive). A Many2many leaves out inactive records in a normal
    # context, so the wizard saw no record on OK, built an empty new one and refused with
    # "Another user just updated this record". The button passes the record itself in
    # active_ids, so nothing else can slip in. Derived classes that redefine the field
    # inherit this context, because Odoo merges the definitions.
    records_to_transition_ids = fields.Many2many(
        "riverflow.service", context={"active_test": False}
    )  # to be overridden
    responsible_team_id = fields.Many2one(
        "res.partner",
        string="Responsible",
        help="Team or user who is assigned to this record.",
        # domain="['|', ('is_user', '=', True), ('is_riverflow_team', '=', True)]",
        domain="[('is_riverflow_team', '=', True)]",
    )

    responsible_team_id_invisible = fields.Boolean()

    internal_notes_summary = fields.Text(
        string="Top 3 Internal Notes",
        help="Recent internal notes from the record being transitioned",
        compute="_compute_internal_notes_summary",
        store=False,
    )
    internal_notes_summary_invisible = fields.Boolean()

    new_note = fields.Html(string="Internal Note")
    new_note_invisible = fields.Boolean()

    # A transition can offer the next one on its screen: the action context key
    # offer_next_transition_id_ref names a transition that leaves the target
    # state. Ticked, OK saves and then opens that transition's screen on the
    # same record, as a click on its button would (radar: Approve Unpaid Leave
    # offers Send Approval, 6-Nov-2026).
    next_transition_id = fields.Many2one("riverflow.transition", string="Next Transition")
    next_transition_name = fields.Char(related="next_transition_id.name")
    run_next_transition = fields.Boolean(string="Then", default=True)

    def _resolve_bulk_transition_by_state(self, primary_transition):
        """Return ``{from_state_id: transition}`` covering single-transition and
        multi-from_state bulk transition contexts."""
        bulk_ids = self.env.context.get("riverflow_bulk_transition_ids")
        if bulk_ids:
            transitions = self.env["riverflow.transition"].browse(bulk_ids).exists()
            if primary_transition and primary_transition not in transitions:
                transitions |= primary_transition
            return {t.from_state_id.id: t for t in transitions if t.from_state_id}
        if primary_transition and primary_transition.from_state_id:
            return {primary_transition.from_state_id.id: primary_transition}
        return {}

    def _save_check(self):
        """A transition with ``refuse_with_open_services`` refuses while services
        below a record are still open (radar pipeline applicants plan, decision
        145): the error names them. What the transition closes by itself does not
        count (``_open_services_left_by``, the rule of the closing walk). A new
        record has no services yet."""
        findings = super()._save_check()
        transition = self.transition_id or self.env["riverflow.transition"].browse(
            self.env.context.get("transition_id")
        )
        # Run Transition on many records (D9a): the records that the transition
        # leaves out, with the reason. A warning, so the user confirms them.
        for skipped in self.env.context.get("riverflow_bulk_skipped") or []:
            findings.append(
                {
                    "level": "warning",
                    "kind": "bulk_skipped",
                    "subject": skipped.get("subject") or "",
                    "message": skipped.get("message") or "",
                }
            )
        transition_by_state = self._resolve_bulk_transition_by_state(transition)
        for record in self.records_to_transition_ids:
            rec_transition = transition_by_state.get(record.state_id.id) or transition
            if not rec_transition.refuse_with_open_services:
                continue
            if not hasattr(record, "_open_services_left_by"):
                continue
            open_services = record._open_services_left_by(rec_transition)
            if open_services:
                findings.append(
                    {
                        "level": "error",
                        "kind": "open_services",
                        "subject": record.display_name,
                        "message": _(
                            "Close the open services first: %(services)s.",
                            services="; ".join(open_services.mapped("display_name")),
                        ),
                    }
                )
        return findings

    @api.model
    def default_get(self, form_fields):
        defaultValues = super().default_get(form_fields)

        transition_id = self.env.context.get("transition_id")
        transition_id = self.env["riverflow.transition"].browse(transition_id)
        defaultValues["transition_id"] = transition_id.id

        if transition_id.to_responsible_team_id:
            defaultValues["responsible_team_id"] = transition_id.to_responsible_team_id.id

        if self.env.context.get("offer_next_transition_id"):
            defaultValues["next_transition_id"] = self.env.context["offer_next_transition_id"]

        records_to_transition = self.env[self._workflow_model]
        records_to_transition_ids = []
        # if we are in a wizard that is triggered by a record,
        # as opposed to a start-transition selection wizard,
        # then use the active ids
        if self.env.context.get("active_model") == self._workflow_model:
            records_to_transition_ids = self.env.context.get("active_ids")
        if records_to_transition_ids:
            records_to_transition = records_to_transition.with_context(active_test=False).browse(
                records_to_transition_ids
            )

        if records_to_transition.ids:
            defaultValues["records_to_transition_ids"] = records_to_transition.ids

        self.default_get_using_records(defaultValues, records_to_transition)

        visibility_defaults = self.get_visibility_defaults(transition_id)
        # Update defaultValues with new values, without overwriting existing ones, so that
        # the defaults given by the calling action are kept (e.g. from action_context)
        for key, value in visibility_defaults.items():
            if key not in defaultValues:
                defaultValues[key] = value

        return defaultValues

    def get_visibility_defaults(self, transition_id):
        return {
            "responsible_team_id_invisible": transition_id.to_state_id.is_end_state,
            "internal_notes_summary_invisible": True,
        }

    def action_save(self):
        for wizard in self:
            transition = wizard.transition_id

            if not transition:
                raise ValidationError("Workflow Transition not specified")

            recordsToTransition = wizard.records_to_transition_ids

            createNewRecord = len(recordsToTransition) == 0
            create_vals = {}
            if createNewRecord:
                create_vals["workflow_id"] = transition.workflow_id.id
                # A start transition has no from-state. A transition that has one (the
                # chatter's Send Email creates a Send Email service with its Send Email
                # transition, plan chatter-send-message.md § 5 A) creates the record as if it
                # stood in that state, so the state check below holds and the transition's
                # own wizard runs once, on save.
                in_memory_record = self.env[self._workflow_model].new(
                    dict(create_vals, state_id=transition.from_state_id.id)
                )

                recordsToTransition = [in_memory_record]

                action = {
                    "type": "ir.actions.act_window",
                    "res_model": self._workflow_model,
                    "res_id": 0,  # NewId value, will be updated below
                    # "views": [(self.env.ref("riverflow.view_service_form").id, "form")],
                    "view_mode": "form",
                    "target": "current",
                    "context": {},
                }
            else:
                action = {"type": "ir.actions.act_window_close"}

            # Collect the property values that need to be updated and pass
            # them in one go write(), so that the validations @api.constrains
            # get triggered on a record with all the new property values
            transition_by_state = wizard._resolve_bulk_transition_by_state(transition)
            for record in recordsToTransition:
                current_state = record.state_id
                if createNewRecord or not transition.from_state_id:
                    rec_transition = transition
                else:
                    rec_transition = transition_by_state.get(current_state.id)
                    if not rec_transition:
                        raise UserError(_("Another user just updated this record. Please refresh and try again."))

                # The bot fence. A person may not move a record under a live
                # claim. bot_claim and a flagged bot open/OK reach this method
                # so the wizard still runs. Re-checked here, not only at the
                # button, because a run can start while the wizard sits open.
                # hasattr: the wizard also drives pre-bot-layer models.
                if hasattr(record, "_bot_assert_human_transition_allowed"):
                    record._bot_assert_human_transition_allowed(rec_transition)

                was_draft = bool(
                    not createNewRecord and "is_draft" in record._fields and record.is_draft
                )
                if was_draft and hasattr(record, "_check_draft_can_activate"):
                    record._check_draft_can_activate()

                write_vals = {"state_id": rec_transition.to_state_id.id}
                if was_draft:
                    write_vals["active"] = True
                    write_vals["is_draft"] = False
                self.update_write_values(record, write_vals)

                # Deadline overrides from transition action_context:
                # clear_deadline: permanently remove the deadline
                # set_deadline_to_today: freeze deadline as today (e.g. A1 Done)
                # followup_in_days: set deadline to the wizard's project_deadline
                #   (pre-filled as today + N days, user may have adjusted).
                #   A wizard without a deadline field (a custom action) gets
                #   today + N, so the key never silently does nothing.
                if self.env.context.get("clear_deadline"):
                    write_vals["use_project_deadline_from"] = "self"
                    write_vals["project_deadline"] = False
                    write_vals["days_relative_to_project"] = 0
                elif self.env.context.get("set_deadline_to_today"):
                    write_vals["use_project_deadline_from"] = "self"
                    write_vals["project_deadline"] = fields.Date.today()
                    write_vals["days_relative_to_project"] = 0
                elif self.env.context.get("followup_in_days"):
                    followup_deadline = getattr(self, "project_deadline", None) or (
                        fields.Date.today() + timedelta(days=int(self.env.context["followup_in_days"]))
                    )
                    write_vals["use_project_deadline_from"] = "self"
                    write_vals["project_deadline"] = followup_deadline
                    write_vals["days_relative_to_project"] = 0
                elif self.env.context.get("next_deadline_weekday") or self.env.context.get("ask_deadline"):
                    # The date on the screen is the deadline, as a fixed date,
                    # so the target state's setting does not overwrite it.
                    # next_deadline_weekday: a wizard without a deadline field
                    # (a custom action) gets the proposal. ask_deadline: no
                    # proposal exists, so an empty date is refused.
                    screen_deadline = getattr(self, "project_deadline", None)
                    if not screen_deadline and self.env.context.get("next_deadline_weekday"):
                        screen_deadline = self._next_weekday_deadline(record)
                    if not screen_deadline:
                        raise UserError(_("Enter the deadline for this transition."))
                    write_vals["use_project_deadline_from"] = "self"
                    write_vals["project_deadline"] = screen_deadline
                    write_vals["days_relative_to_project"] = 0
                elif self.env.context.get("set_deadline_relative"):
                    spec = self.env.context.get("set_deadline_relative")
                    if not isinstance(spec, dict) or "from" not in spec or "days" not in spec:
                        raise UserError(_(
                            "set_deadline_relative must be a dict with from and days."
                        ))
                    write_vals["use_project_deadline_from"] = spec["from"]
                    write_vals["days_relative_to_project"] = int(spec["days"])
                    write_vals.pop("project_deadline", None)
                else:
                    # No deadline key on the step: the target state's setting
                    # applies (release R5c), unless the user chose a deadline
                    # on the step screen. For a staged draft self-looping in a
                    # non-end state without deadline_on_entry, the staged +14d
                    # self deadline stays intact.
                    self._apply_state_deadline_setting(record, rec_transition.to_state_id, write_vals)

                if not createNewRecord:
                    record.write(write_vals)
                    if was_draft:
                        draft_children = record.env[record._name]
                        if "child_ids" in record._fields:
                            draft_children = record.with_context(active_test=False).child_ids.filtered(
                                lambda c: c.is_draft and not c.active
                            )
                            if draft_children:
                                draft_children.write({"active": True, "is_draft": False})
                        activated = record | draft_children
                        if hasattr(activated, "_compute_state_record_id"):
                            activated._compute_state_record_id()
                    # Flush stored computes that depend on state_id (e.g. auto_add_trigger)
                    # so side-effects like auto-add services run before create_related_records.
                    record.flush_recordset()
                    # After the flush, so the remark has the transaction of the state change.
                    record._audit_log_remark("transition", _("Transition"), rec_transition.name)
                    record._run_state_entry_cascades(
                        rec_transition.to_state_id,
                        cancel_children=bool(self.env.context.get("cancel_children")),
                        child_transition_signal=self.env.context.get("execute_child_transitions"),
                        after_deferred_children=self.create_related_records,
                    )
                else:
                    # Merge write_vals into create_vals
                    create_vals.update(write_vals)

                    new_record = (
                        self.env[self._workflow_model]
                        .with_context(
                            mail_create_nosubscribe=True,  # current user not made followers of the record thread
                            mail_auto_subscribe_no_notify=True,  # recipients are not notified of the record thread
                        )
                        .create(create_vals)
                    )
                    action["res_id"] = new_record.id
                    # Flush stored computes that depend on state_id (e.g. auto_add_trigger)
                    new_record.flush_recordset()
                    new_record._audit_log_remark("transition", _("Transition"), rec_transition.name)
                    self.create_related_records(new_record)

        return self._next_transition_action() or self._bulk_result_action() or action

    def _bulk_result_action(self):
        """After Run Transition on many records (D9a): the list of the records that
        it moved, so the user sees the result at once."""
        if len(self) != 1 or not self.env.context.get("riverflow_bulk"):
            return False
        records = self.records_to_transition_ids
        if len(records) < 2:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("%(transition)s: %(count)s records", transition=self.transition_id.name, count=len(records)),
            "res_model": records._name,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", records.ids)],
            "target": "current",
            # The web client passes this screen's context keys on to the returned
            # action; clear the bulk keys, so the next screen opened from the list
            # shows no stale warnings.
            "context": {
                "riverflow_bulk": False,
                "riverflow_bulk_skipped": [],
                "riverflow_bulk_transition_ids": [],
            },
        }

    def _next_transition_action(self):
        """The screen of the transition that this one offers next, or False.

        Only for one wizard on one existing record, and only while the record
        is in the state the next transition starts from: the same check the
        button makes, so a record that another step moved on opens nothing."""
        if len(self) != 1 or not self.run_next_transition or not self.next_transition_id:
            return False
        records = self.records_to_transition_ids
        if len(records) != 1 or records.state_id != self.next_transition_id.from_state_id:
            return False
        action = records.with_context(transition_id=self.next_transition_id.id).prepare_transition_action()
        # The web client puts the keys of this screen's context under the context
        # of the returned action (Odoo web action_service.js, doActionButton); it
        # leaves out only default_*, search_default_*, show_* and a few others.
        # So a key of this transition's action context would act on the next
        # screen too: offer_next_transition_id made Send Approval offer itself,
        # and every OK opened it again (test2, 6-Nov-2026). Clear each key that
        # the next transition does not set itself.
        for key in records._prepare_action_context(self.transition_id):
            if not key.startswith(("default_", "search_default_", "show_")):
                action["context"].setdefault(key, False)
        return action

    # abstract methods
    def _new_note_importance(self):
        return 0

    def create_related_records(self, record):
        if not self.new_note_invisible and self.new_note and not is_html_empty(self.new_note):
            self.env["mail.message"].create(
                {
                    "body": self.new_note,
                    "model": self._workflow_model,
                    "res_id": record.id,
                    "message_type": "comment",
                    "subtype_id": self.env.ref("mail.mt_note").id,
                    "riverflow_importance": self._new_note_importance(),
                    "child_ids": [],
                    "parent_id": [],
                }
            )

    @api.depends("transition_id")
    def _compute_transition_description(self):
        for wizard in self:
            description = ""
            if wizard.transition_id.description:
                description = wizard.transition_id.description

            wizard.transition_description = description

    @api.depends("records_to_transition_ids")
    def _compute_internal_notes_summary(self):
        for wizard in self:
            # Get internal notes from the first record being transitioned
            if wizard.records_to_transition_ids and len(wizard.records_to_transition_ids) == 1:
                record = wizard.records_to_transition_ids[0]
                # Check if the record has internal_notes_summary field (from mail.thread.review.mixin)
                if hasattr(record, "internal_notes_summary"):
                    wizard.internal_notes_summary = record.internal_notes_summary
                else:
                    wizard.internal_notes_summary = False
            else:
                wizard.internal_notes_summary = False

    def default_get_using_records(self, defaultValues, records_to_transition):
        pass

    def update_write_values(self, record, vals):
        if not self.responsible_team_id_invisible:
            vals["responsible_team_id"] = self.responsible_team_id.id

    def _next_weekday_deadline(self, record):
        """The first weekday named by the context key next_deadline_weekday that
        falls strictly after ``max(record.project_deadline, today)``. Counting
        from today when the current deadline is in the past ensures catching up
        on an overdue recurring service always proposes an upcoming date, while
        an early click still advances from the future deadline."""
        name = self.env.context.get("next_deadline_weekday")
        if name not in WEEKDAYS:
            raise UserError(
                _(
                    "next_deadline_weekday must be a weekday name in English, such as 'monday'. Got: %s.",
                    name,
                )
            )
        today = fields.Date.context_today(self)
        deadline = record.project_deadline if record and "project_deadline" in record._fields else False
        current = max(deadline, today) if deadline else today
        return current + timedelta(days=(WEEKDAYS.index(name) - current.weekday() - 1) % 7 + 1)

    def _is_to_end_state(self):
        return self.transition_id.to_state_id.is_end_state

    def _apply_state_deadline_setting(self, record, state, write_vals):
        """Give the record the deadline setting of the state it enters.

        The state's setting is the default of every step into it (release R5c):
        a Back or a Restart into Not Started puts a renewal task on its rule
        again, and a task made by hand on a start step follows the rule of its
        first state instead of a fixed date. The user still decides on the
        screen: a deadline he chose there wins. A screen that only shows the
        task's own values, or the state's proposal, chose nothing. A screen that
        writes its own date later (create_related_records, e.g. an appointment)
        overrides this as before."""
        if "use_project_deadline_from" not in record._fields or not state:
            return
        entry_vals = state._deadline_entry_vals()
        if not entry_vals or self._deadline_chosen_on_screen(record, write_vals, entry_vals):
            return
        for key in DEADLINE_FIELDS:
            write_vals.pop(key, None)
        write_vals.update(entry_vals)

    def _deadline_chosen_on_screen(self, record, write_vals, entry_vals):
        """True when the step screen chose the deadline.

        A screen with its own date logic (an appointment, a ticket, an e-mail
        follow-up) hides the generic deadline fields and writes its own date:
        that is always a choice. A screen that shows the generic fields chose
        only when its values differ from both the record's own values and the
        state's proposal."""
        screen = {key: write_vals[key] for key in DEADLINE_FIELDS if key in write_vals}
        if not screen:
            return False
        if getattr(self, "use_project_deadline_from_invisible", True) and getattr(
            self, "project_deadline_invisible", True
        ):
            return True

        def same(values):
            return all(
                _normalized(key, values.get(key, record[key])) == _normalized(key, value)
                for key, value in screen.items()
            )

        own = {key: record[key] for key in DEADLINE_FIELDS}
        return not same(entry_vals) and not same(own)
