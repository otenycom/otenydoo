from collections import OrderedDict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BulkTransitionWizard(models.TransientModel):
    """Run Transition on many records (radar plan credential-end-follow-up, D9a).

    The action Run Transition in a list opens this chooser for the selected
    records. It lists the transitions with "Run on Many Records" that leave the
    state of at least one record (merging equivalent transitions across multiple
    ``from_state`` values into one chooser line) and that the record offers,
    each with the number of records it runs on.

    Callers may also pass ``deferred_specs`` (virtual targets such as no-service
    Missing credential slots) and ``pre_skipped`` warnings. Deferred targets are
    staged as archived ``is_draft=True`` services only inside
    ``_open_transition()`` after the user chooses a transition — cancelling the
    chooser or the transition wizard leaves zero visible services and zero audit
    rows.
    """

    _name = "riverflow.bulk.transition.wizard"
    _description = "Run Transition"

    res_model = fields.Char(required=True)
    res_ids = fields.Json(default=list)
    deferred_specs = fields.Json(default=list)
    pre_skipped = fields.Json(default=list)
    record_count = fields.Integer(compute="_compute_record_count")
    line_ids = fields.One2many("riverflow.bulk.transition.line", "wizard_id", string="Transitions")
    note = fields.Text(readonly=True)

    @api.depends("res_ids", "deferred_specs", "pre_skipped")
    def _compute_record_count(self):
        for wizard in self:
            wizard.record_count = (
                len(wizard.res_ids or [])
                + len(wizard.deferred_specs or [])
                + len(wizard.pre_skipped or [])
            )

    @api.model
    def _bulk_transition_group_key(self, transition):
        """Return the grouping key that merges equivalent allow_bulk transitions
        across multiple ``from_state`` values (for example Send Request from
        Not Started and To Renew → Requested) into one chooser line.

        Higher layers (such as ``rivercreds``) extend this tuple with domain
        fields (``apply_credential_effect``, ``credential_type_id``).
        """
        return (
            transition.workflow_id.id,
            transition.name,
            transition.action_id.id,
            transition.to_state_id.id,
            transition.to_responsible_team_id.id,
            transition.mail_template_id.id,
            (transition.action_context or "").strip(),
        )

    @api.model
    def _open_for(self, records, note=False, pre_skipped=None, deferred_specs=None, res_model=None):
        """The chooser for ``records``, records of one workflow model. A Radar row
        (riverflow.state.record) stands for its service; a row without a service
        is left out, as in Update Deadline.

        Optional ``deferred_specs`` carry virtual targets (such as no-service
        Missing credential rows) staged as ``is_draft=True`` services only after
        the user chooses a transition. Optional ``pre_skipped`` carry
        ``{"subject": ..., "message": ...}`` dicts surfaced as save-check
        warnings on the opened transition screen.
        """
        if records and records._name == "riverflow.state.record":
            records = records.mapped("service_id")
        deferred_list = list(deferred_specs or [])
        pre_skipped_list = list(pre_skipped or [])
        if not records and not deferred_list:
            if pre_skipped_list:
                reasons = "; ".join(
                    f"{item.get('subject')}: {item.get('message')}"
                    if item.get("subject")
                    else (item.get("message") or "")
                    for item in pre_skipped_list[:5]
                )
                raise UserError(
                    _("No selected record can run a transition now. %(reasons)s", reasons=reasons)
                )
            raise UserError(_("Select at least one record with a workflow."))
        effective_model = res_model or (records._name if records else "riverflow.service")
        lines = self._transition_lines(records, deferred_specs=deferred_list)
        if not lines:
            total = len(records) + len(deferred_list) + len(pre_skipped_list)
            raise UserError(
                _("No transition can run on these %(count)s records at once.", count=total)
            )
        wizard = self.create(
            {
                "res_model": effective_model,
                "res_ids": records.ids if records else [],
                "deferred_specs": deferred_list,
                "pre_skipped": pre_skipped_list,
                "note": note or False,
                "line_ids": [fields.Command.create(vals) for vals in lines],
            }
        )
        if len(wizard.line_ids) == 1 and not note:
            return wizard.line_ids.action_choose()
        return {
            "type": "ir.actions.act_window",
            "name": _("Run Transition"),
            "res_model": self._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    @api.model
    def _deferred_spec_offered(self, spec, transition):
        """Whether a deferred virtual target can take ``transition``.

        Excludes cancelled targets (nothing to cancel before a service exists)
        and defers to ``template._is_transition_offered(transition)``.
        """
        if transition.to_state_id.is_cancelled_state:
            return False
        if spec.get("from_state_id") != transition.from_state_id.id:
            return False
        template_id = spec.get("template_id")
        if not template_id:
            return False
        template = self.env["riverflow.service"].browse(template_id).exists()
        if not template:
            return False
        return bool(template._is_transition_offered(transition))

    @api.model
    def _eligible_for_transitions(self, records, transitions):
        """Existing records matching any transition in ``transitions``."""
        by_state = {t.from_state_id.id: t for t in transitions if t.from_state_id}
        return records.filtered(
            lambda r: r.state_id.id in by_state and r._is_transition_offered(by_state[r.state_id.id])
        )

    @api.model
    def _eligible_deferred_specs(self, deferred_specs, transitions):
        """Split ``deferred_specs`` into ``(eligible, skipped_specs)`` for ``transitions``."""
        by_state = {t.from_state_id.id: t for t in transitions if t.from_state_id}
        eligible = []
        skipped = []
        for spec in deferred_specs or []:
            trans = by_state.get(spec.get("from_state_id"))
            if trans and self._deferred_spec_offered(spec, trans):
                eligible.append(spec)
            else:
                skipped.append(spec)
        return eligible, skipped

    @api.model
    def _transition_lines(self, records, deferred_specs=None):
        from_state_ids = set(records.mapped("state_id").ids) if records else set()
        for spec in deferred_specs or []:
            if spec.get("from_state_id"):
                from_state_ids.add(spec["from_state_id"])
        if not from_state_ids:
            return []

        transitions = self.env["riverflow.transition"].search(
            [("allow_bulk", "=", True), ("from_state_id", "in", list(from_state_ids))]
        )
        grouped = OrderedDict()
        for transition in transitions.sorted(lambda t: (t.sequence, t.from_state_id.sequence, t.id)):
            key = self._bulk_transition_group_key(transition)
            if key not in grouped:
                grouped[key] = self.env["riverflow.transition"]
            grouped[key] |= transition

        lines = []
        for group_transitions in grouped.values():
            existing_count = (
                len(self._eligible_for_transitions(records, group_transitions)) if records else 0
            )
            eligible_deferred, _ = self._eligible_deferred_specs(deferred_specs, group_transitions)
            count = existing_count + len(eligible_deferred)
            if count:
                lines.append(
                    {
                        "transition_id": group_transitions[:1].id,
                        "transition_ids": [fields.Command.set(group_transitions.ids)],
                        "eligible_count": count,
                    }
                )
        return lines

    @api.model
    def _eligible(self, records, transition):
        return self._eligible_for_transitions(records, transition)

    @api.model
    def _subject_label(self, record):
        """How a left-out record is named: a service by its subject and its own
        name ("Aurora (21): Collect Rijnvaartverklaring"), because many services
        of one workflow share one name; another record by its display name."""
        subject = record.res_name if "res_name" in record._fields else False
        return "%s: %s" % (subject, record.display_name) if subject else record.display_name

    def _records(self):
        self.ensure_one()
        if not self.res_ids:
            return self.env[self.res_model]
        return self.env[self.res_model].browse(self.res_ids).exists()

    def _materialize_deferred_records(self, eligible_specs, transitions):
        """Stage archived ``is_draft=True`` services for deferred virtual targets
        only after the user chooses a transition."""
        self.ensure_one()
        if not eligible_specs or self.res_model != "riverflow.service":
            return self.env[self.res_model]
        batch = []
        for spec in eligible_specs:
            ctx = dict(spec.get("extra_ctx") or {})
            if spec.get("res_model"):
                ctx["default_res_model"] = spec["res_model"]
            if spec.get("res_id"):
                ctx["default_res_id"] = spec["res_id"]
            batch.append((spec["template_id"], ctx, False))
        return self.env["riverflow.service"]._stage_draft_services_from_templates_batch(batch)

    def _open_transition(self, transitions):
        """The screen of ``transitions`` for the records that can take them, with
        left-out records named as save-check warnings."""
        self.ensure_one()
        transitions = transitions if isinstance(transitions, models.BaseModel) else self.env["riverflow.transition"].browse(transitions)
        primary = transitions[:1]
        records = self._records()
        eligible_existing = self._eligible_for_transitions(records, transitions) if records else self.env[self.res_model]
        eligible_deferred, skipped_deferred = self._eligible_deferred_specs(self.deferred_specs, transitions)

        staged = self._materialize_deferred_records(eligible_deferred, transitions)
        eligible = eligible_existing | staged
        if not eligible:
            raise UserError(_("No selected record can take %(transition)s now.", transition=primary.name))

        from_names = ", ".join(
            dict.fromkeys(
                t.from_state_id.name
                for t in transitions.sorted(lambda t: (t.from_state_id.sequence, t.id))
                if t.from_state_id
            )
        )
        allowed_from_ids = set(transitions.mapped("from_state_id").ids)

        skipped = list(self.pre_skipped or [])
        for record in (records - eligible_existing) if records else self.env[self.res_model]:
            if record.state_id.id not in allowed_from_ids:
                reason = _(
                    "Left out: it is in %(state)s, not in %(from)s.",
                    state=record.state_id.name,
                    **{"from": from_names},
                )
            else:
                reason = _("Left out: %(transition)s does not fit this record now.", transition=primary.name)
            skipped.append({"subject": self._subject_label(record), "message": reason})
        for spec in skipped_deferred:
            reason = _("Left out: %(transition)s does not fit this record now.", transition=primary.name)
            skipped.append({"subject": spec.get("subject_label") or "", "message": reason})

        ctx = {"transition_id": primary.id}
        if len(transitions) > 1:
            ctx["riverflow_bulk_transition_ids"] = transitions.ids
        action = eligible.with_context(**ctx)._prepare_transition_action()
        action["context"] = dict(
            action.get("context") or {},
            riverflow_bulk=True,
            riverflow_bulk_skipped=skipped,
            riverflow_bulk_transition_ids=transitions.ids if len(transitions) > 1 else [],
        )
        if len(eligible) > 1:
            action["name"] = _(
                "%(name)s (%(count)s records)",
                name=action.get("name") or primary.name,
                count=len(eligible),
            )
        return action


class BulkTransitionLine(models.TransientModel):
    _name = "riverflow.bulk.transition.line"
    _description = "Run Transition: one transition"
    _order = "id"

    wizard_id = fields.Many2one("riverflow.bulk.transition.wizard", required=True, ondelete="cascade")
    transition_id = fields.Many2one("riverflow.transition", required=True, readonly=True)
    transition_ids = fields.Many2many("riverflow.transition", string="Transitions", readonly=True)
    eligible_count = fields.Integer(readonly=True)
    label = fields.Char(compute="_compute_label")

    @api.depends("transition_id", "transition_ids", "eligible_count", "wizard_id.record_count")
    def _compute_label(self):
        for line in self:
            transitions = line.transition_ids or line.transition_id
            from_names = ", ".join(
                dict.fromkeys(
                    t.from_state_id.name
                    for t in transitions.sorted(lambda t: (t.from_state_id.sequence, t.id))
                    if t.from_state_id
                )
            )
            line.label = _(
                "%(transition)s (%(from)s → %(to)s): %(count)s of %(total)s",
                transition=line.transition_id.name,
                count=line.eligible_count,
                total=line.wizard_id.record_count,
                **{"from": from_names, "to": line.transition_id.to_state_id.name},
            )

    def action_choose(self):
        self.ensure_one()
        return self.wizard_id._open_transition(self.transition_ids or self.transition_id)
