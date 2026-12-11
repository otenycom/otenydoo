from odoo import api, models, _, fields
from odoo.tools.misc import clean_context


class ServiceNewWizard(models.TransientModel):
    _name = "riverflow.start.service"
    _inherit = ["riverflow.start.wizard", "riverflow.save.check.mixin"]
    _description = "Service Start Transition selection Wizard"

    _workflow_model = "riverflow.service"

    def _default_project_deadline(self):
        if self._is_template_authoring():
            return False
        parent = self._get_effective_parent()
        return parent.project_deadline if parent and parent.project_deadline else False

    project_deadline = fields.Date(
        string="Deadline",
        default=lambda self: self._default_project_deadline(),
    )
    selected_template_ids = fields.Json(default=list)
    has_templates = fields.Boolean(compute="_compute_picker_flags")
    is_template_authoring = fields.Boolean(compute="_compute_picker_flags")

    @api.depends("transition_buttons_json")
    def _compute_picker_flags(self):
        for wizard in self:
            payload = wizard.transition_buttons_json or {}
            buttons = payload.get("buttons", [])
            wizard.has_templates = any(
                b.get("is_template") and b.get("indent_level") == 0 for b in buttons
            )
            wizard.is_template_authoring = bool(payload.get("is_template_authoring"))

    def _save_check(self):
        findings = super()._save_check()
        if not self.selected_template_ids:
            findings.append(
                {
                    "level": "error",
                    "kind": "missing_template",
                    "message": _("Select at least one template before clicking Create."),
                }
            )
        if not self._is_template_authoring() and not self.project_deadline:
            findings.append(
                {
                    "level": "error",
                    "kind": "missing_deadline",
                    "message": _("Select a Deadline date before creating services."),
                }
            )
        return findings

    def action_save(self):
        self.ensure_one()
        context = clean_context(self.env.context)
        for key in ("default_res_model", "default_res_id", "default_parent_id", "default_is_this_a_template"):
            if key in self.env.context:
                context[key] = self.env.context[key]

        deadline = False if self._is_template_authoring() else self.project_deadline
        first_root_id = None
        for template_id in self.selected_template_ids or []:
            new_services = (
                self.env["riverflow.service"]
                .with_context(context)
                ._create_services_from_template(template_id, deadline)
            )
            if first_root_id is None and new_services:
                first_root_id = new_services.ids[0]

        return {
            "type": "ir.actions.act_window",
            "res_model": "riverflow.service",
            "res_id": first_root_id,
            "view_mode": "form",
            "target": "current",
        }

    def _get_effective_parent(self, ctx=None):
        ctx = ctx if ctx is not None else self.env.context
        parent_id = ctx.get("default_parent_id")
        if not parent_id:
            return self.env["riverflow.service"]
        return self.env["riverflow.service"].browse(parent_id).exists()

    def _get_effective_res_model(self, ctx=None):
        ctx = ctx if ctx is not None else self.env.context
        res_model = ctx.get("default_res_model")
        if res_model:
            return res_model
        parent = self._get_effective_parent(ctx)
        return parent.res_model if parent else None

    def _is_template_authoring(self, ctx=None):
        ctx = ctx if ctx is not None else self.env.context
        if ctx.get("default_is_this_a_template"):
            return True
        parent = self._get_effective_parent(ctx)
        return bool(parent and parent.is_root_a_template)

    def _default_start_transition_ids(self):
        domain = [("from_state_id", "=", False), ("model", "=", self._workflow_model)]
        is_authoring = self._is_template_authoring()
        recurring_only = bool(self.env.context.get("recurring_only"))

        if is_authoring:
            return self.env["riverflow.transition"].search(domain, order="workflow_name,sequence,id")

        if recurring_only:
            domain.append(("workflow_id.is_recurring", "=", True))
        else:
            domain.append(("workflow_id.is_recurring", "=", False))
            domain.append(("show_in_start_wizard", "=", True))

        transitions = self.env["riverflow.transition"].search(domain, order="workflow_name,sequence,id")
        res_model = self._get_effective_res_model()

        allowed = self.env["riverflow.transition"]
        for transition in transitions:
            allowed_models = transition.allowed_subject_model_ids
            if allowed_models:
                if not res_model or res_model not in allowed_models.mapped("model"):
                    continue
            allowed |= transition
        return allowed

    def _get_start_transition_caption(self, transition, workflow_transition_counts):
        if not self._is_template_authoring() and workflow_transition_counts.get(transition.workflow_id.id) == 1:
            return transition.workflow_name or transition.name
        return super()._get_start_transition_caption(transition, workflow_transition_counts)

    def _add_template_start_transitions(self, transition_buttons, defaults_context):
        is_authoring = self._is_template_authoring(defaults_context)
        recurring_only = bool(self.env.context.get("recurring_only"))

        template_domain = [("is_root_a_template", "=", True)]
        if recurring_only:
            template_domain.append(("workflow_id.is_recurring", "=", True))
        elif not is_authoring:
            template_domain.extend(["|", ("workflow_id", "=", False), ("workflow_id.is_recurring", "=", False)])
        template_services = self.env["riverflow.service"].search(template_domain)

        # Sort alphabetically by root template name, preserving tree structure
        # within each root (root before children, ordered by display_order)
        sorted_templates = sorted(
            template_services,
            key=lambda s: (s.root_id.name.lower(), s.display_order),
        )

        # Determine placement context from the wizard defaults
        parent = self._get_effective_parent(defaults_context)
        res_model = self._get_effective_res_model(defaults_context)
        is_child_add = bool(parent)
        Service = self.env["riverflow.service"]

        # Pre-compute which root templates are allowed so we never emit children
        # of an excluded or archived root template.
        allowed_root_ids = set()
        for tpl in sorted_templates:
            if tpl.indent_level == 0:
                if is_authoring:
                    # Prevent cloning a template into its own subtree.
                    if is_child_add and tpl.root_id.id == parent.root_id.id:
                        continue
                    allowed_root_ids.add(tpl.root_id.id)
                else:
                    if tpl.picker_visibility == "hidden":
                        continue
                    if Service._template_placement_allowed(
                        tpl, res_model=res_model, is_child_add=is_child_add
                    ):
                        allowed_root_ids.add(tpl.root_id.id)

        # Templates owned by an active Auto Add Service rule go under the
        # collapsible "Show auto-added & other templates" section unless pinned.
        auto_added_ids = set(
            self.env["riverflow.auto.add.service"]
            .search([("active", "=", True), ("service_template_id", "!=", False)])
            .mapped("service_template_id")
            .ids
        )

        # Collect descendant names per root so unified search matches child steps too.
        root_child_names = {}
        root_child_counts = {}
        for tpl in sorted_templates:
            rid = tpl.root_id.id
            if rid not in allowed_root_ids:
                continue
            if tpl.indent_level > 0:
                root_child_names.setdefault(rid, []).append(tpl.name or "")
                root_child_counts[rid] = root_child_counts.get(rid, 0) + 1

        index = 0
        root_index_by_id = {}
        root_section_by_id = {}
        for template_service in sorted_templates:
            rid = template_service.root_id.id
            if rid not in allowed_root_ids:
                continue

            if template_service.indent_level == 0:
                root_index_by_id[rid] = index
                vis = template_service.picker_visibility
                if vis == "pinned":
                    section = "primary"
                elif vis in ("more", "hidden"):
                    section = "more"
                else:
                    section = "more" if rid in auto_added_ids else "primary"
                root_section_by_id[rid] = section
                child_names = " ".join(root_child_names.get(rid, []))
                search_text = f"{template_service.name or ''} {child_names}".lower()
                child_count = root_child_counts.get(rid, 0)
            else:
                section = root_section_by_id.get(rid, "primary")
                search_text = (template_service.name or "").lower()
                child_count = 0

            button_context = defaults_context.copy()
            button_context["template_service_id"] = template_service.id
            icon = template_service.workflow_id.icon or "plus"

            transition_buttons["buttons"].append(
                {
                    "index": index,
                    "root_index": root_index_by_id.get(rid, index),
                    "is_template": True,
                    "section": section,
                    "indent_level": template_service.indent_level,
                    "child_count": child_count,
                    "icon": icon,
                    "caption": f"{template_service.indented_name}",
                    "search_text": search_text,
                    "help": "",
                    "action": "action_apply_template",
                    "context": button_context,
                }
            )
            index += 1

    def _extend_transition_buttons_payload(self, transition_buttons, defaults_context):
        is_authoring = self._is_template_authoring(defaults_context)
        parent = self._get_effective_parent(defaults_context)
        res_model = self._get_effective_res_model(defaults_context)
        is_child_add = bool(parent)
        recurring_only = bool(self.env.context.get("recurring_only"))

        transition_buttons["is_template_authoring"] = is_authoring
        transition_buttons["standalone_only_names"] = []

        if is_authoring:
            transition_buttons["context_hint"] = _(
                "Template authoring mode: all workflows and templates are available."
            )
        elif not res_model and not is_child_add and not recurring_only:
            transition_buttons["context_hint"] = _(
                "Creating a standalone service (not linked to a log entry, employee, or ship). "
                "To add a service for a specific record, open that record and click + Add Service."
            )
        elif res_model and not is_child_add and not recurring_only:
            standalone_templates = self.env["riverflow.service"].search(
                [
                    ("is_this_a_template", "=", True),
                    ("parent_id", "=", False),
                    ("can_be_root_service", "=", True),
                    ("standalone_only", "=", True),
                    ("picker_visibility", "!=", "hidden"),
                    "|",
                    ("workflow_id", "=", False),
                    ("workflow_id.is_recurring", "=", False),
                ],
                order="name",
            )
            transition_buttons["standalone_only_names"] = standalone_templates.mapped("name")

    def action_apply_template(self):
        self.ensure_one()

        template_service_id = self.env.context.get("template_service_id")

        # Read the deadline from the client-side input field
        project_deadline = self.env.context.get("default_project_deadline")

        # Convert the date string if needed
        if isinstance(project_deadline, str):
            project_deadline = fields.Date.from_string(project_deadline)

        # The start screen's default_* keys describe the service the user starts:
        # its subject, its parent and the date typed on the screen. The template
        # clone also makes the sub-services of that service, and a default key
        # reaches every service it creates, so the typed date became the date of
        # every sub-service as well, whatever its own deadline mode (radar
        # pipeline applicants plan, decision 87: the same leak as in the
        # auto-add). Keep the keys the clone reads for the new service; the date
        # goes to the started service only, through the deadline argument.
        context = clean_context(self.env.context)
        for key in ("default_res_model", "default_res_id", "default_parent_id", "default_is_this_a_template"):
            if key in self.env.context:
                context[key] = self.env.context[key]
        new_services = (
            self.env["riverflow.service"]
            .with_context(context)
            ._create_services_from_template(template_service_id, project_deadline)
        )

        return {
            "type": "ir.actions.act_window",
            "res_model": "riverflow.service",
            "res_id": new_services.ids[0],
            "view_mode": "form",
            "target": "current",
        }
