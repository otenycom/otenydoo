from datetime import timedelta
from random import randint

from odoo import _, api, fields, models

# The context keys a step uses to set the deadline itself
# (riverflow.transition.wizard.action_save). A step with one of them overrides
# the deadline setting of its target state. next_deadline_weekday proposes the
# first such weekday after the service's current deadline; ask_deadline shows
# the deadline field empty and required (plan riverflow/plans/recurring-services.md, A2).
STEP_DEADLINE_KEYS = (
    "clear_deadline",
    "set_deadline_to_today",
    "followup_in_days",
    "set_deadline_relative",
    "next_deadline_weekday",
    "ask_deadline",
)
# The task fields a deadline setting writes.
DEADLINE_FIELDS = ("use_project_deadline_from", "project_deadline", "days_relative_to_project")
# The named values that link a parent service's state to the transitions of its
# child services: a state with execute_child_transitions "cancel" makes every
# open child service below it execute its transition marked
# execute_on_parent_transitions "cancel". A named value, not an on/off flag, so
# one mechanism can carry another meaning later and a transition answers only
# the value it names.
CHILD_TRANSITION_SIGNALS = [("cancel", "Cancel the child services that are not started")]


class RiverflowWorkflowState(models.Model):
    _name = "riverflow.state"
    _description = "Workflow state"
    _order = "workflow_id,sequence,name,id"
    _rec_name = "display_name"
    _oteny_audit_parent_field = "workflow_id"

    name = fields.Char("State name", required=True)
    description = fields.Text("Description", required=False)
    active = fields.Boolean("Active", default=True)
    workflow_id = fields.Many2one("riverflow.workflow", "Workflow", copy=True, index=True, required=True)
    workflow_model = fields.Char(related="workflow_id.model", readonly=True)
    workflow_is_supply_order = fields.Boolean(related="workflow_id.is_supply_order", readonly=True)
    sequence = fields.Integer(default=10)
    hide_in_statusbar = fields.Boolean(
        "Hidden in Status Bar",
        default=False,
        help="Hides this state from the status bar unless it is the record's current state, "
        "and skips it when advancing automatically to the next state.",
    )
    is_initial_state = fields.Boolean(
        string="Initial State",
        compute="_compute_is_initial_state",
        store=True,
        index=True,
        help="True for the starting state(s) with the lowest sequence among active states of this workflow.",
    )
    is_info_state = fields.Boolean(
        string="Info-Only State",
        compute="_compute_is_info_state",
        store=True,
        index=True,
        help="True for non-end active states that have no active outgoing transitions (informational states).",
    )
    is_end_state = fields.Boolean(
        "End State",
        default=False,
        help="Marks this state as a final state of the workflow. Records in an end state "
        "count as closed in filters, deadlines, and child-service checks.",
    )
    is_owned_by_bot = fields.Boolean(
        "Owned by Bot",
        default=False,
        help="Marks that a service in this state is owned by a bot rather than a human user. "
        "Used for ownership badges, human review filters, and suppressing primary button "
        "highlights while the bot holds the service. Bot dispatch itself is controlled by Bot Stage.",
    )
    bot_stage = fields.Selection(
        [("queue", "Queue — the bot should act"),
         ("in_progress", "In progress — claimed, the bot is working"),
         ("watch", "Watch — the bot monitors, no action")],
        string="Bot Stage",
        help="Defines how the bot acts on a service in this state. Queue: the bot claims the "
        "service and starts a run. In progress: the bot is actively working on the service and "
        "human transitions are paused until it finishes or times out. Watch: informational marker "
        "that triggers no automated action.",
    )
    bot_timeout_minutes = fields.Integer(
        "Bot Timeout (minutes)",
        default=0,
        help="Maximum minutes a service may stay in a bot In Progress or Queue state before "
        "the system automatically hands it back through the state's timeout transition. "
        "Set to 0 to disable the timeout.",
    )
    bot_login_hold = fields.Boolean(
        "Hold Bot for Human Sign-In",
        default=False,
        help="Pauses fresh bot runs on this workflow while a person signs in for this service. "
        "The service's own resume after sign-in is still allowed. Set this on login-park and "
        "login-resume states.",
    )

    """
    SERVICE STATE COLORS
    Aministrative & Financial (Orange - 2)
    Back Office Workflow: Registered, Approved, Booked states
    To Be Invoiced Workflow: To Be Invoiced, Ready for Invoicing, Invoiced states
    Rationale: Orange represents official/formal processes related to finance and administration
    
    Transportation & Travel (Teal - 7)
    Taxi Order Workflow: Not Started, Ordered, Confirmed states
    Train Ticket Workflow: Not Started, Booked states
    Taxi Leg Workflow: Info state
    Rationale: Teal provides good visibility without conflicting with blue used for log entries
    
    Task Management (Raspberry/Pink - 9)
    Task Workflow: Not Started, In Progress, Done states
    Rationale: Distinctive color that stands out for action items and tasks
    
    Communication (Purple - 5)
    Email Workflow: Not Started, Sent, Not Needed states
    Rationale: Purple represents communication and information exchange
    

    ENTRIES
    Work-Related Workflows (Blue - 8)
    Crew Change (already blue)
    Sales (already blue)

    Availability/Waiting Workflows (Green - 10)
    Available
    Standby Home
    Standby Away
    No Replacement Needed

    Time Off Workflows (Yellow - 3)
    Vacation (already yellow)
    Own Request

    Health-Related Workflows (Purple - 5)
    Sick At Home
    Sick Away

    Administrative Workflows (Orange - 2)
    Cash Payout
    Terminated
    Special States

    Cancelled states: Red (1)
    Default/To be planned: Gray (0)

        The 12 colors in $o-colors are:
        0 #a2a2a2 - Gray (for "No color" option)
        1 #ee2d2d - Red
        2 #dc8534 - Orange
        3 #e8bb1d - Yellow
        4 #5794dd - Cyan/Light Blue
        5 #9f628f - Purple
        6 #db8865 - Almond/Light Brown
        7 #41a9a2 - Teal
        8 #304be0 - Blue
        9 #ee2f8a - Raspberry/Pink
        10 #61c36e - Green
        11 #9872e6 - Violet
    """
    color_int = fields.Integer("Color", default=11)

    # todo: add to radar.
    # Extend filters, 'Is Pending' should be 'Pending in Front Office' and 'Pending in Back Office'
    is_back_office_state = fields.Boolean(
        "Back Office State",
        help="Marks this state as back-office work (for example, ready for invoicing or "
        "financial administration) rather than front-office operations.",
        default=False,
    )
    is_cancelled_state = fields.Boolean(
        "Cancelled State",
        default=False,
        help="Marks this state as cancelled so the record is excluded from active planning, "
        "billing, and reporting, and any child-service cascade cancels rather than completes.",
    )
    is_supply_order_delivered = fields.Boolean(
        "Supply Order Delivered",
        help="If true, this state indicates the supply/service has been delivered to the customer, "
        "even if administrative work (verification, billing) remains. Used by info services to track "
        "when the actual service completion occurred.",
        default=False,
    )
    auto_progress_on_children_done = fields.Boolean(
        "Advance When Child Services Finish",
        help="Automatically moves a service in this state to the next visible state once all "
        "active child services have reached an end state. Use this for states that spawn "
        "child services (for example parallel email services) and should advance when they finish.",
        default=False,
    )
    auto_done_children_on_enter = fields.Boolean(
        "Close Child Services on Entry",
        help="When a service enters this state, automatically closes its open child services. "
        "On a normal state, direct child services move to their first non-cancelled end state. "
        "On a cancelled state, every open child service in the full subtree moves to its "
        "cancelled end state.",
        default=False,
    )
    # A parent service's state that ends the case says so to the child services
    # below it, and each child service closes through its OWN transition (radar
    # pipeline applicants plan, Q162). The parent decides WHEN: only a state whose
    # end means "the case is over" sets it, because an end state such as "Sent"
    # of an e-mail or "Application Sent" of an A1 means "my part is done" while
    # the child services below are follow-up work. The child service's workflow
    # decides HOW: it marks the transition that closes a service that is not
    # started (Cancel, Not Needed), so the transition wizard, its note and its
    # side effects run as when a person clicks it. A started child service has no
    # such transition from its state and stays open.
    execute_child_transitions = fields.Selection(
        CHILD_TRANSITION_SIGNALS,
        string="Trigger Child Transitions on Entry",
        help="When a record enters this state, every open child service below it that has a "
        "matching transition from its current state runs that transition through its own "
        "transition wizard. Started child services without a matching transition stay open "
        "for a user to decide. Set this only on states that end the case.",
    )

    # The deadline of a task follows the step that brings it into its state
    # (radar pipeline applicants plan, release R5c, decisions Q151 and Q156).
    # Before, the deadline belonged to the task alone: a plain step (Back,
    # Restart, Resend, "Sent already") carried over whatever date the task had,
    # and a task added by hand kept the fixed date of its start screen for good,
    # so a renewal task could sit on a date that no longer followed its permit.
    # The setting on the state is the default for every step into it and for a
    # task made in it. A step overrides it only explicitly: its own deadline key
    # (STEP_DEADLINE_KEYS) or a date the user chooses on its screen. A date typed
    # or dragged on the task itself stays possible and holds until the next step
    # into a state with a setting (Q155: the manual override stays). "Keep" is
    # the default, so a state without a setting behaves as before.
    deadline_on_entry = fields.Selection(
        [
            ("keep", "Keep the service's date"),
            ("rule", "Follow a rule"),
            ("followup", "Follow-up after set days"),
            ("today", "Today"),
            ("clear", "No deadline"),
        ],
        string="Deadline on Entry",
        default="keep",
        required=True,
        help="Sets the service's deadline when a transition enters this state or when a "
        "service is created in this state. Keep: leaves the date unchanged. Follow a rule: "
        "follows the Deadline Rule plus Deadline Days. Follow-up: today plus Deadline Days. "
        "Today: today's date. No deadline: clears the date. A transition that sets its own "
        "deadline, or a date chosen in the transition wizard, overrides this.",
    )
    deadline_rule_from = fields.Selection(
        selection="_selection_deadline_rule_from",
        string="Deadline Rule",
        help="The reference date used when Deadline on Entry is 'Follow a rule' (the same "
        "choices as Deadline From on a service).",
    )
    deadline_days = fields.Integer(
        "Deadline Days",
        help="For a rule: days before (negative) or after the rule's date. "
        "For a follow-up: days after the transition.",
    )

    @api.model
    def _selection_deadline_rule_from(self):
        """The task's Deadline From choices that follow a source, so modules that
        add a mode (rivercreds, crewradar) add it here as well. 'Self' and
        'Creation Date' are fixed dates, which the other kinds already cover."""
        service_field = self.env["riverflow.service"]._fields["use_project_deadline_from"]
        return [
            (value, label)
            for value, label in service_field._description_selection(self.env)
            if value not in ("self", "creation")
        ]

    def _deadline_entry_vals(self):
        """The deadline values a task takes when it enters this state, or {} when
        the state keeps the task's date (also for a rule without a source)."""
        self.ensure_one()
        today = fields.Date.today()
        kind = self.deadline_on_entry
        if kind == "rule" and self.deadline_rule_from:
            return {
                "use_project_deadline_from": self.deadline_rule_from,
                "days_relative_to_project": self.deadline_days,
            }
        if kind == "followup":
            fixed = today + timedelta(days=self.deadline_days)
        elif kind == "today":
            fixed = today
        elif kind == "clear":
            fixed = False
        else:
            return {}
        return {"use_project_deadline_from": "self", "project_deadline": fixed, "days_relative_to_project": 0}

    def _put_fixed_open_tasks_on_rule(self, only=None):
        """Put the open tasks of this state that sit on a fixed date (Self) back
        on the state's rule, each with a note that names the old date. Returns
        the tasks it changed.

        For a migration that gives a state its rule (release R5c, decision Q157):
        a task added by hand, or carried along by a plain step, kept a fixed
        date that no longer followed its source (Andres, radar task 32423). Only
        a rule: a fixed-date setting (follow-up, today) would move every task to
        the day of the migration. Checks active explicitly: a migration can run
        with active_test=False.

        ``only`` (a recordset of services) limits the reset to those tasks, and
        only while they are still open, in this state and on Self (radar
        decision 161, revising Q157): a fixed date can be a date a person typed
        on purpose, so a migration names the tasks whose fixed date came by
        accident. Without it, every such task of the state is reset."""
        self.ensure_one()
        entry_vals = self._deadline_entry_vals()
        if self.deadline_on_entry != "rule" or not entry_vals:
            return self.env["riverflow.service"]
        domain = [
            ("state_id", "=", self.id),
            ("is_this_a_template", "=", False),
            ("use_project_deadline_from", "=", "self"),
        ]
        if only is not None:
            domain.append(("id", "in", only.ids))
        tasks = self.env["riverflow.service"].search(domain).filtered(
            lambda task: task.active and not task.is_end_state
        )
        rule_label = dict(self._fields["deadline_rule_from"]._description_selection(self.env)).get(
            self.deadline_rule_from, self.deadline_rule_from
        )
        date_format = self.env["riverflow.service"].DATE_FORMAT
        for task in tasks:
            old = task.project_deadline
            task.write(entry_vals)
            task.message_post(
                body=_(
                    "The deadline follows the rule of the step %(state)s again (%(rule)s). "
                    "The task had a fixed date: %(old)s.",
                    state=self.name,
                    rule=rule_label,
                    old=old.strftime(date_format) if old else _("none"),
                ),
                subtype_xmlid="mail.mt_note",
            )
        return tasks

    from_transition_ids = fields.One2many(
        "riverflow.transition",
        "from_state_id",
        string="From-transitions",
        help="Transitions from this state",
    )

    def bot_timeout_transition(self):
        """This state's ``is_bot_timeout`` exit — the one hand-back door out of a stalled bot
        run, and an empty recordset when the state has none.

        TWO callers share this lookup on purpose. ``_bot_reap_timeouts`` takes the door on the
        CLOCK, once the state's ``bot_timeout_minutes`` SLA passes.
        ``_bot_assert_human_transition_allowed`` lets a person take the SAME door ON DEMAND,
        before the SLA, when a run looks abandoned. One lookup keeps those two from drifting
        into two meanings: a workflow that declares one timeout exit gets one hand-back, however
        it is triggered. ``[:1]`` because a state with two flagged exits has an ambiguous
        hand-back, and the first by sequence is the declared one."""
        self.ensure_one()
        return self.from_transition_ids.filtered("is_bot_timeout")[:1]

    display_name = fields.Char("Display Name", compute="_compute_display_name", store=True, index="trigram")

    @api.depends(
        "workflow_id",
        "workflow_id.state_ids",
        "workflow_id.state_ids.sequence",
        "workflow_id.state_ids.active",
        "sequence",
        "active",
    )
    def _compute_is_initial_state(self):
        # Compute per workflow with explicit active checks so ambient active_test
        # cannot skew min_seq during archive/unarchive writes.
        workflows = self.mapped("workflow_id")
        all_states = workflows.with_context(active_test=False).state_ids
        min_seq_by_workflow = {}
        for state in all_states:
            if not state.active:
                continue
            wf_id = state.workflow_id.id
            if wf_id not in min_seq_by_workflow or state.sequence < min_seq_by_workflow[wf_id]:
                min_seq_by_workflow[wf_id] = state.sequence
        for state in self:
            if not state.id and state.active and state.workflow_id:
                wf_id = state.workflow_id.id
                if wf_id not in min_seq_by_workflow or state.sequence < min_seq_by_workflow[wf_id]:
                    min_seq_by_workflow[wf_id] = state.sequence

        for state in self:
            min_seq = min_seq_by_workflow.get(state.workflow_id.id)
            state.is_initial_state = bool(
                state.active and min_seq is not None and state.sequence == min_seq
            )

    @api.depends("active", "is_end_state", "from_transition_ids", "from_transition_ids.active")
    def _compute_is_info_state(self):
        # Read transitions with active_test=False on the whole batch so ambient
        # active_test cannot skew the result and transitions prefetch in one query.
        for state in self.with_context(active_test=False):
            has_active_outgoing = any(t.active for t in state.from_transition_ids)
            state.is_info_state = bool(
                state.active and not state.is_end_state and not has_active_outgoing
            )

    @api.depends("name", "workflow_id.name")
    def _compute_display_name(self):
        for state in self:
            state.display_name = f"{state.name} | {state.workflow_id.name}"

    def workflow_add_from_transition(self):
        return {
            "type": "ir.actions.act_window",
            "name": "Add Transition from: " + self.name,
            "view_mode": "form",
            "res_model": "riverflow.transition",
            "context": {
                "default_workflow_id": self.workflow_id.id,
                "default_from_state_id": self.id,
                "is_start_transition": False,
            },
            "target": "current",
        }
