from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged("post_install", "-at_install", "riverflow", "test_template_placement")
class TestServiceTemplatePlacement(TransactionCase):
    """Test placement guard rails for service templates.

    Placement rules (can_be_root_service, can_be_child_service,
    allowed_subject_model_ids) control which templates can be
    instantiated in which context — preventing users from creating
    log-entry-only services on employees/ships, or adding root-only
    templates as children.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.partner_model = cls.env["ir.model"]._get("res.partner")
        cls.user_model = cls.env["ir.model"]._get("res.users")

        # Subject record used for testing
        cls.subject_partner = cls.env["res.partner"].create({"name": "Test Subject"})

        # Unrestricted template (all defaults)
        cls.template_unrestricted = cls.env["riverflow.service"].create(
            {
                "name": "Unrestricted Template",
                "is_this_a_template": True,
            }
        )

        # Template restricted to res.partner only
        cls.template_partner_only = cls.env["riverflow.service"].create(
            {
                "name": "Partner Only Template",
                "is_this_a_template": True,
                "allowed_subject_model_ids": [(4, cls.partner_model.id)],
            }
        )

        # Template that cannot be a root service (child-only)
        cls.template_child_only = cls.env["riverflow.service"].create(
            {
                "name": "Child Only Template",
                "is_this_a_template": True,
                "can_be_root_service": False,
            }
        )

        # Template that cannot be a child service (root-only)
        cls.template_root_only = cls.env["riverflow.service"].create(
            {
                "name": "Root Only Template",
                "is_this_a_template": True,
                "can_be_child_service": False,
            }
        )

    # -- Subject model restriction tests --

    def test_allowed_subject_blocks_wrong_model(self):
        """Template restricted to res.partner rejects res.users subject."""
        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.users",
            default_res_id=self.env.user.id,
        )
        with self.assertRaises(UserError):
            Service._create_service_member_from_template(self.template_partner_only)

    def test_allowed_subject_accepts_correct_model(self):
        """Template restricted to res.partner accepts res.partner subject."""
        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        )
        new_service = Service._create_service_member_from_template(self.template_partner_only)
        self.assertTrue(new_service)
        self.assertEqual(new_service.res_model, "res.partner")

    def test_empty_allowed_subjects_accepts_any_model(self):
        """Template with no allowed_subject_model_ids accepts any subject."""
        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.users",
            default_res_id=self.env.user.id,
        )
        new_service = Service._create_service_member_from_template(self.template_unrestricted)
        self.assertTrue(new_service)

    # -- Root / child flag tests --

    def test_child_only_template_blocks_root_creation(self):
        """Template with can_be_root_service=False cannot be created as root."""
        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        )
        with self.assertRaises(UserError):
            Service._create_service_member_from_template(self.template_child_only)

    def test_child_only_template_accepts_child_creation(self):
        """Template with can_be_root_service=False can be created as child."""
        # First create a parent service
        parent = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({"name": "Parent Service"})

        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        )
        new_service = Service._create_service_member_from_template(
            self.template_child_only, parent_id=parent.id
        )
        self.assertTrue(new_service)
        self.assertEqual(new_service.parent_id.id, parent.id)

    def test_root_only_template_blocks_child_creation(self):
        """Template with can_be_child_service=False cannot be created as child."""
        parent = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({"name": "Parent Service"})

        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        )
        with self.assertRaises(UserError):
            Service._create_service_member_from_template(
                self.template_root_only, parent_id=parent.id
            )

    def test_root_only_template_accepts_root_creation(self):
        """Template with can_be_child_service=False can be created as root."""
        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        )
        new_service = Service._create_service_member_from_template(self.template_root_only)
        self.assertTrue(new_service)
        self.assertFalse(new_service.parent_id)

    # -- No-subject tests --

    def test_restricted_template_blocks_no_subject(self):
        """Template with allowed_subject_model_ids rejects creation without a subject."""
        Service = self.env["riverflow.service"]
        with self.assertRaises(UserError):
            Service._create_service_member_from_template(self.template_partner_only)

    def test_unrestricted_template_allows_no_subject(self):
        """Template without allowed_subject_model_ids allows creation without a subject."""
        Service = self.env["riverflow.service"]
        new_service = Service._create_service_member_from_template(self.template_unrestricted)
        self.assertTrue(new_service)

    # -- Bypass context test --

    def test_skip_context_bypasses_placement_check(self):
        """Context flag skip_service_template_placement_check disables validation."""
        Service = self.env["riverflow.service"].with_context(
            default_res_model="res.users",
            default_res_id=self.env.user.id,
            skip_service_template_placement_check=True,
        )
        new_service = Service._create_service_member_from_template(self.template_partner_only)
        self.assertTrue(new_service)

    # -- Helper method tests --

    def test_placement_allowed_helper_returns_bool(self):
        """_template_placement_allowed returns correct bool for various scenarios."""
        Service = self.env["riverflow.service"]

        # Correct model, root add
        self.assertTrue(
            Service._template_placement_allowed(
                self.template_partner_only, res_model="res.partner", is_child_add=False
            )
        )
        # Wrong model
        self.assertFalse(
            Service._template_placement_allowed(
                self.template_partner_only, res_model="res.users", is_child_add=False
            )
        )
        # Child-only as root
        self.assertFalse(
            Service._template_placement_allowed(
                self.template_child_only, res_model="res.partner", is_child_add=False
            )
        )
        # Root-only as child
        self.assertFalse(
            Service._template_placement_allowed(
                self.template_root_only, res_model="res.partner", is_child_add=True
            )
        )
        # Restricted template with no subject
        self.assertFalse(
            Service._template_placement_allowed(
                self.template_partner_only, res_model=None, is_child_add=False
            )
        )
        # Unrestricted template with no subject
        self.assertTrue(
            Service._template_placement_allowed(
                self.template_unrestricted, res_model=None, is_child_add=False
            )
        )


@tagged("post_install", "-at_install", "riverflow", "test_template_placement")
class TestWizardTemplateFiltering(TransactionCase):
    """Test that the Add Service wizard filters templates by placement rules."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.partner_model = cls.env["ir.model"]._get("res.partner")
        cls.subject_partner = cls.env["res.partner"].create({"name": "Wizard Test Subject"})

        # Template restricted to res.partner
        cls.template_for_partner = cls.env["riverflow.service"].create(
            {
                "name": "For Partner",
                "is_this_a_template": True,
                "allowed_subject_model_ids": [(4, cls.partner_model.id)],
            }
        )

        # Template restricted to res.users (should not appear for partner)
        cls.user_model = cls.env["ir.model"]._get("res.users")
        cls.template_for_user = cls.env["riverflow.service"].create(
            {
                "name": "For User Only",
                "is_this_a_template": True,
                "allowed_subject_model_ids": [(4, cls.user_model.id)],
            }
        )

    def test_wizard_excludes_templates_for_wrong_subject(self):
        """Wizard JSON should not include templates whose allowed_subject_model_ids
        excludes the current subject model."""
        wizard = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({})
        buttons_json = wizard.transition_buttons_json
        template_names = [
            b["caption"].strip()
            for b in buttons_json.get("buttons", [])
            if b.get("is_template")
        ]
        self.assertIn("For Partner", template_names)
        self.assertNotIn("For User Only", template_names)

    def test_start_wizard_adds_child_only_template_under_parent(self):
        """Adding a child-only template (can_be_root_service=False, can_be_child_service=True)
        via riverflow.start.service with default_parent_id succeeds and links to the parent."""
        child_only_tpl = self.env["riverflow.service"].create(
            {
                "name": "Child Only Step",
                "is_this_a_template": True,
                "can_be_root_service": False,
                "can_be_child_service": True,
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )
        parent_svc = self.env["riverflow.service"].create(
            {
                "name": "Parent Partner Service",
                "res_model": "res.partner",
                "res_id": self.subject_partner.id,
            }
        )
        wizard = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
            default_parent_id=parent_svc.id,
        ).create({})
        action = wizard.with_context(
            template_service_id=child_only_tpl.id,
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
            default_parent_id=parent_svc.id,
        ).action_apply_template()
        created = self.env["riverflow.service"].browse(action["res_id"])
        self.assertEqual(created.parent_id, parent_svc)
        self.assertEqual(created.res_model, "res.partner")
        self.assertEqual(created.res_id, self.subject_partner.id)

    def test_standalone_only_template_and_record_hint(self):
        """A standalone_only template shows only when no subject is open, raises UserError
        if cloned onto a subject, and is surfaced in standalone_only_names on record pickers."""
        standalone_tpl = self.env["riverflow.service"].create(
            {
                "name": "Standalone Group Event",
                "is_this_a_template": True,
                "standalone_only": True,
                "can_be_root_service": True,
                "can_be_child_service": False,
            }
        )
        # Standalone wizard includes it + context hint
        wiz_standalone = self.env["riverflow.start.service"].create({})
        payload_standalone = wiz_standalone.transition_buttons_json
        names_standalone = [
            b["caption"].strip()
            for b in payload_standalone["buttons"]
            if b.get("is_template") and b["indent_level"] == 0
        ]
        self.assertIn("Standalone Group Event", names_standalone)
        self.assertTrue(payload_standalone.get("context_hint"))

        # Record wizard excludes it, but surfaces its name in standalone_only_names
        wiz_partner = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({})
        payload_partner = wiz_partner.transition_buttons_json
        names_partner = [
            b["caption"].strip()
            for b in payload_partner["buttons"]
            if b.get("is_template") and b["indent_level"] == 0
        ]
        self.assertNotIn("Standalone Group Event", names_partner)
        self.assertIn("Standalone Group Event", payload_partner.get("standalone_only_names", []))

        # Server-side guard refuses cloning onto a subject
        with self.assertRaises(UserError):
            self.env["riverflow.service"].with_context(
                default_res_model="res.partner",
                default_res_id=self.subject_partner.id,
            )._create_services_from_template(standalone_tpl.id, False)

    def test_picker_visibility_and_auto_add_bucketing(self):
        """Auto-added templates go to section 'more' unless pinned; 'hidden' is omitted;
        non-auto-added 'auto' templates go to 'primary'."""
        tpl_hidden = self.env["riverflow.service"].create(
            {
                "name": "System Hidden Tpl",
                "is_this_a_template": True,
                "picker_visibility": "hidden",
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )
        tpl_more = self.env["riverflow.service"].create(
            {
                "name": "Legacy Tucked Tpl",
                "is_this_a_template": True,
                "picker_visibility": "more",
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )
        tpl_auto = self.env["riverflow.service"].create(
            {
                "name": "Auto Added Tpl",
                "is_this_a_template": True,
                "picker_visibility": "auto",
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )
        tpl_pinned = self.env["riverflow.service"].create(
            {
                "name": "Auto Added But Pinned Tpl",
                "is_this_a_template": True,
                "picker_visibility": "pinned",
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )
        domain_rec = self.env["riverflow.named.domain"].create(
            {
                "name": "Test Partner Domain",
                "applies_to_model_id": self.partner_model.id,
                "domain": "[]",
            }
        )
        self.env["riverflow.auto.add.service"].create(
            {
                "name": "Rule Auto",
                "domain_id": domain_rec.id,
                "service_template_id": tpl_auto.id,
                "active": True,
            }
        )
        self.env["riverflow.auto.add.service"].create(
            {
                "name": "Rule Pinned",
                "domain_id": domain_rec.id,
                "service_template_id": tpl_pinned.id,
                "active": True,
            }
        )

        wiz = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({})
        by_name = {
            b["caption"].strip(): b["section"]
            for b in wiz.transition_buttons_json["buttons"]
            if b.get("is_template") and b["indent_level"] == 0
        }
        self.assertNotIn(tpl_hidden.name, by_name)
        self.assertEqual(by_name.get(tpl_more.name), "more")
        self.assertEqual(by_name.get(tpl_auto.name), "more")
        self.assertEqual(by_name.get(tpl_pinned.name), "primary")
        self.assertEqual(by_name.get(self.template_for_partner.name), "primary")

    def test_start_transition_filtering_and_template_authoring_bypass(self):
        """Hidden or subject-scoped blank start transitions are filtered in normal Add Service,
        while Template Authoring (New Service Template or + Add Child Service on a template)
        exposes all workflows and restricted/hidden templates without placement errors."""
        service_model = self.env["ir.model"]._get("riverflow.service")
        default_action = self.env.ref("riverflow.transition_action_default")

        wf_hidden = self.env["riverflow.workflow"].create(
            {"name": "Restricted WF", "model_id": service_model.id}
        )
        st_hidden = self.env["riverflow.state"].create(
            {"name": "Start", "workflow_id": wf_hidden.id, "sequence": 10}
        )
        tr_hidden = self.env["riverflow.transition"].create(
            {
                "name": "Start",
                "from_state_id": False,
                "to_state_id": st_hidden.id,
                "action_id": default_action.id,
                "show_in_start_wizard": False,
            }
        )

        wf_scoped = self.env["riverflow.workflow"].create(
            {"name": "Partner Only Blank WF", "model_id": service_model.id}
        )
        st_scoped = self.env["riverflow.state"].create(
            {"name": "Create", "workflow_id": wf_scoped.id, "sequence": 10}
        )
        tr_scoped = self.env["riverflow.transition"].create(
            {
                "name": "Create",
                "from_state_id": False,
                "to_state_id": st_scoped.id,
                "action_id": default_action.id,
                "show_in_start_wizard": True,
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )

        # Standalone: neither hidden nor partner-scoped blank transition appears
        wiz_standalone = self.env["riverflow.start.service"].create({})
        tr_ids_standalone = {
            b["context"]["transition_id"]
            for b in wiz_standalone.transition_buttons_json["buttons"]
            if not b.get("is_template")
        }
        self.assertNotIn(tr_hidden.id, tr_ids_standalone)
        self.assertNotIn(tr_scoped.id, tr_ids_standalone)

        # On partner: partner-scoped appears with clean workflow caption; hidden stays hidden
        wiz_partner = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({})
        blank_by_id = {
            b["context"]["transition_id"]: b["caption"]
            for b in wiz_partner.transition_buttons_json["buttons"]
            if not b.get("is_template")
        }
        self.assertNotIn(tr_hidden.id, blank_by_id)
        self.assertEqual(blank_by_id.get(tr_scoped.id), "Partner Only Blank WF")

        # Authoring a child inside a service template: bypasses hide & subject filters,
        # excludes self to avoid recursion, and lets a restricted template be cloned as a child.
        parent_tpl = self.env["riverflow.service"].create(
            {"name": "Authoring Root Tpl", "is_this_a_template": True}
        )
        wiz_author_child = self.env["riverflow.start.service"].with_context(
            default_parent_id=parent_tpl.id,
        ).create({})
        payload_author = wiz_author_child.transition_buttons_json
        self.assertTrue(payload_author.get("is_template_authoring"))
        author_tr_ids = {
            b["context"]["transition_id"]
            for b in payload_author["buttons"]
            if not b.get("is_template")
        }
        author_tpl_names = {
            b["caption"].strip()
            for b in payload_author["buttons"]
            if b.get("is_template") and b["indent_level"] == 0
        }
        self.assertIn(tr_hidden.id, author_tr_ids)
        self.assertIn(tr_scoped.id, author_tr_ids)
        self.assertIn("For Partner", author_tpl_names)
        self.assertNotIn("Authoring Root Tpl", author_tpl_names)

        # Cloning a subject-restricted template as a child inside parent_tpl succeeds without UserError
        action = wiz_author_child.with_context(
            template_service_id=self.template_for_partner.id,
            default_parent_id=parent_tpl.id,
        ).action_apply_template()
        cloned_child = self.env["riverflow.service"].browse(action["res_id"])
        self.assertEqual(cloned_child.parent_id, parent_tpl)
        self.assertTrue(cloned_child.is_root_a_template)

    def test_archived_root_template_does_not_leak_children(self):
        """An archived root template whose children are still active must not leak
        orphaned child rows into the Add Service picker payload."""
        archived_root = self.env["riverflow.service"].create(
            {
                "name": "Archived Parent Tpl",
                "is_this_a_template": True,
                "allowed_subject_model_ids": [(4, self.partner_model.id)],
            }
        )
        orphan_child = self.env["riverflow.service"].create(
            {
                "name": "Orphan Child Step",
                "parent_id": archived_root.id,
            }
        )
        archived_root.active = False
        self.assertTrue(orphan_child.active)

        wiz = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({})
        captions = [b["caption"].strip() for b in wiz.transition_buttons_json["buttons"]]
        self.assertNotIn("Archived Parent Tpl", captions)
        self.assertNotIn("Orphan Child Step", captions)

    def test_start_service_save_check_missing_deadline_and_template(self):
        """Clicking Create (action_save) holds via save_check when template or deadline is
        missing, and creates the service once both are provided."""
        wiz = self.env["riverflow.start.service"].with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).create({})

        # Neither template nor deadline -> holds with both error findings
        res = wiz.action_save()
        self.assertTrue(wiz._save_check_is_held(res))
        self.assertEqual(wiz.save_check_state, "error")
        kinds = {f["kind"] for f in wiz.save_check_findings}
        self.assertEqual(kinds, {"missing_template", "missing_deadline"})

        # Template ticked, deadline still missing -> holds with missing_deadline only
        wiz.selected_template_ids = [self.template_for_partner.id]
        res = wiz.action_save()
        self.assertTrue(wiz._save_check_is_held(res))
        self.assertEqual(wiz.save_check_state, "error")
        self.assertEqual([f["kind"] for f in wiz.save_check_findings], ["missing_deadline"])

        # Deadline filled -> passes save_check, clears findings, and creates the service
        wiz.project_deadline = "2027-01-15"
        action = wiz.with_context(
            default_res_model="res.partner",
            default_res_id=self.subject_partner.id,
        ).action_save()
        self.assertFalse(wiz._save_check_is_held(action))
        self.assertFalse(wiz.save_check_findings)
        self.assertEqual(action["res_model"], "riverflow.service")
        created = self.env["riverflow.service"].browse(action["res_id"])
        self.assertEqual(created.name, "For Partner")
        self.assertEqual(str(created.project_deadline), "2027-01-15")
        self.assertEqual(created.res_model, "res.partner")
        self.assertEqual(created.res_id, self.subject_partner.id)

    def test_add_child_service_prefills_parent_deadline_and_authoring_skips_deadline(self):
        """Adding a child service on a real service pre-fills Deadline from the parent;
        adding a child template in Template authoring mode hides/skips the calendar Deadline."""
        parent_svc = self.env["riverflow.service"].create(
            {
                "name": "Parent Transport",
                "res_model": "res.partner",
                "res_id": self.subject_partner.id,
                "use_project_deadline_from": "self",
                "project_deadline": "2027-02-20",
            }
        )
        act = parent_svc.add_child_service()
        self.assertEqual(act["name"], "Add Child Service to: Parent Transport")
        wiz = self.env["riverflow.start.service"].with_context(**act["context"]).create({})
        self.assertFalse(wiz.is_template_authoring)
        self.assertEqual(str(wiz.project_deadline), "2027-02-20")

        wiz.selected_template_ids = [self.template_for_partner.id]
        result = wiz.with_context(**act["context"]).action_save()
        self.assertFalse(wiz._save_check_is_held(result))
        child_svc = self.env["riverflow.service"].browse(result["res_id"])
        self.assertEqual(child_svc.parent_id, parent_svc)
        self.assertEqual(str(child_svc.project_deadline), "2027-02-20")

        # Template authoring mode (+ Add Child Service on a template): no calendar deadline required
        parent_tpl = self.env["riverflow.service"].create(
            {"name": "Parent Exam Template", "is_this_a_template": True}
        )
        tpl_act = parent_tpl.add_child_service()
        tpl_wiz = self.env["riverflow.start.service"].with_context(**tpl_act["context"]).create({})
        self.assertTrue(tpl_wiz.is_template_authoring)
        self.assertFalse(tpl_wiz.project_deadline)

        # Clicking Create with no template still holds with missing_template only (never missing_deadline)
        held = tpl_wiz.with_context(**tpl_act["context"]).action_save()
        self.assertTrue(tpl_wiz._save_check_is_held(held))
        self.assertEqual([f["kind"] for f in tpl_wiz.save_check_findings], ["missing_template"])

        # Selecting a template creates the child template without a hardcoded calendar deadline
        tpl_wiz.selected_template_ids = [self.template_for_partner.id]
        created_act = tpl_wiz.with_context(**tpl_act["context"]).action_save()
        self.assertFalse(tpl_wiz._save_check_is_held(created_act))
        cloned_child = self.env["riverflow.service"].browse(created_act["res_id"])
        self.assertEqual(cloned_child.parent_id, parent_tpl)
        self.assertTrue(cloned_child.is_root_a_template)
        self.assertFalse(cloned_child.project_deadline)
