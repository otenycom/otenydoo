from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tests import TransactionCase, tagged


@tagged("riverflow", "post_install", "-at_install", "test_service_state_filter")
class TestServiceStateFilter(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Workflow = cls.env["riverflow.workflow"]
        cls.State = cls.env["riverflow.state"]
        cls.Service = cls.env["riverflow.service"]
        cls.Partner = cls.env["res.partner"]
        cls.Mixin = cls.env["riverflow.service.state.filter.mixin"]

        service_model = cls.env["ir.model"]._get("riverflow.service")

        cls.wf_alpha = cls.Workflow.create({
            "name": "Filter Test Alpha WF",
            "model_id": service_model.id,
        })
        cls.st_a_init = cls.State.create({
            "workflow_id": cls.wf_alpha.id,
            "name": "Not Started",
            "sequence": 10,
        })
        cls.st_a_prog = cls.State.create({
            "workflow_id": cls.wf_alpha.id,
            "name": "Requested",
            "sequence": 20,
        })
        cls.st_a_done = cls.State.create({
            "workflow_id": cls.wf_alpha.id,
            "name": "Done",
            "sequence": 30,
            "is_end_state": True,
        })

        cls.wf_beta = cls.Workflow.create({
            "name": "Filter Test Beta WF",
            "model_id": service_model.id,
        })
        cls.st_b_init = cls.State.create({
            "workflow_id": cls.wf_beta.id,
            "name": "Not Started",
            "sequence": 10,
        })
        cls.st_b_renew = cls.State.create({
            "workflow_id": cls.wf_beta.id,
            "name": "To Renew",
            "sequence": 12,
        })
        cls.st_b_review = cls.State.create({
            "workflow_id": cls.wf_beta.id,
            "name": "To Review",
            "sequence": 20,
        })

        cls.wf_sec = cls.Workflow.create({
            "name": "Filter Test Secondary WF",
            "model_id": service_model.id,
        })
        cls.st_sec_wait = cls.State.create({
            "workflow_id": cls.wf_sec.id,
            "name": "Awaiting Handover",
            "sequence": 10,
        })
        cls.st_sec_recv = cls.State.create({
            "workflow_id": cls.wf_sec.id,
            "name": "Received",
            "sequence": 20,
        })

        # Six real owner records (res.partner) so we can execute returned Domains
        # through Odoo's real SQL compiler.
        cls.o_real_init = cls.Partner.create({"name": "Owner Real Initial"})
        cls.o_real_prog = cls.Partner.create({"name": "Owner Real In Progress"})
        cls.o_virt_init = cls.Partner.create({"name": "Owner Virtual Initial"})
        cls.o_virt_multi = cls.Partner.create({"name": "Owner Virtual Multi-State"})
        cls.o_sec_only = cls.Partner.create({"name": "Owner Secondary Only"})
        cls.o_empty = cls.Partner.create({"name": "Owner Empty"})
        cls.all_owners = (
            cls.o_real_init
            | cls.o_real_prog
            | cls.o_virt_init
            | cls.o_virt_multi
            | cls.o_sec_only
            | cls.o_empty
        )

    def _run_owner_domain(self, domain):
        return self.Partner.search(Domain("id", "in", self.all_owners.ids) & Domain(domain))

    def _make_main_callbacks(self, call_log=None):
        """Main state mapping across all_owners:
        - o_real_init: actual st_a_init
        - o_real_prog: actual st_a_prog
        - o_virt_init: no actual service, virtual {st_a_init}
        - o_virt_multi: no actual service, virtual {st_b_init, st_b_renew}
        - o_sec_only: no actual main service, no virtual main state
        - o_empty: no actual main service, no virtual main state
        """
        actual_map = {
            self.o_real_init.id: {self.st_a_init.id},
            self.o_real_prog.id: {self.st_a_prog.id},
        }
        virtual_map = {
            self.o_virt_init.id: {self.st_a_init.id},
            self.o_virt_multi.id: {self.st_b_init.id, self.st_b_renew.id},
        }

        def existing_fn(state_ids):
            if call_log is not None:
                call_log.append(("existing", None if state_ids is None else frozenset(state_ids)))
            if state_ids is None:
                return set(actual_map.keys())
            return {oid for oid, sids in actual_map.items() if sids & state_ids}

        def virtual_fn(state_ids, get_owners_with_any_service):
            if call_log is not None:
                call_log.append(("virtual", None if state_ids is None else frozenset(state_ids)))
            if state_ids is not None:
                candidates = {oid for oid, sids in virtual_map.items() if sids & state_ids}
                if not candidates:
                    return set()
            else:
                candidates = set(virtual_map.keys())
            with_any = get_owners_with_any_service()
            return candidates - with_any

        return existing_fn, virtual_fn

    def _make_secondary_callbacks(self):
        """Secondary state mapping across all_owners:
        - o_virt_init: actual secondary st_sec_wait (tests simultaneous virtual main + actual secondary!)
        - o_sec_only: actual secondary st_sec_recv
        """
        sec_map = {
            self.o_virt_init.id: {self.st_sec_wait.id},
            self.o_sec_only.id: {self.st_sec_recv.id},
        }

        def existing_fn(state_ids):
            if state_ids is None:
                return set(sec_map.keys())
            return {oid for oid, sids in sec_map.items() if sids & state_ids}

        return existing_fn

    # ------------------------------------------------------------------
    # 1. riverflow.state.is_initial_state
    # ------------------------------------------------------------------

    def test_is_initial_state_lifecycle_and_is_started_consistency(self):
        """Verify is_initial_state across single min, ties, resequencing, archiving, creation, and _is_started()."""
        service_model = self.env["ir.model"]._get("riverflow.service")
        wf = self.Workflow.create({"name": "Initial State Test WF", "model_id": service_model.id})
        s10 = self.State.create({"workflow_id": wf.id, "name": "Start", "sequence": 10})
        s20 = self.State.create({"workflow_id": wf.id, "name": "Middle", "sequence": 20})
        s30 = self.State.create({"workflow_id": wf.id, "name": "End", "sequence": 30, "is_end_state": True})

        # Single min sequence
        self.assertTrue(s10.is_initial_state)
        self.assertFalse(s20.is_initial_state)
        self.assertFalse(s30.is_initial_state)

        # Consistency with _is_started()
        svc_init = self.Service.create({"name": "Svc Init", "workflow_id": wf.id, "state_id": s10.id})
        svc_mid = self.Service.create({"name": "Svc Mid", "workflow_id": wf.id, "state_id": s20.id})
        self.assertFalse(svc_init._is_started())
        self.assertTrue(svc_mid._is_started())

        # Tied min sequence: both active states at seq=10 are initial
        s10_tie = self.State.create({"workflow_id": wf.id, "name": "Alt Start", "sequence": 10})
        self.assertTrue(s10.is_initial_state)
        self.assertTrue(s10_tie.is_initial_state)
        self.assertFalse(s20.is_initial_state)
        svc_tie = self.Service.create({"name": "Svc Tie", "workflow_id": wf.id, "state_id": s10_tie.id})
        self.assertFalse(svc_tie._is_started())

        # Archiving one tied min state keeps the other initial and sets archived one False
        s10_tie.active = False
        self.assertFalse(s10_tie.is_initial_state)
        self.assertTrue(s10.is_initial_state)
        self.assertFalse(s20.is_initial_state)

        # Archiving the sole min-seq state promotes the next active state
        s10.active = False
        self.assertFalse(s10.is_initial_state)
        self.assertTrue(s20.is_initial_state)
        self.assertFalse(s30.is_initial_state)

        # Unarchiving s10 restores it as initial and demotes s20
        s10.active = True
        self.assertTrue(s10.is_initial_state)
        self.assertFalse(s20.is_initial_state)

        # Creating a new state with a lower sequence flips the old initial state off
        s5 = self.State.create({"workflow_id": wf.id, "name": "Pre-Start", "sequence": 5})
        self.assertTrue(s5.is_initial_state)
        self.assertFalse(s10.is_initial_state)
        self.assertFalse(s20.is_initial_state)

        # Resequencing s20 below s5 flips initial to s20
        s20.sequence = 1
        self.assertTrue(s20.is_initial_state)
        self.assertFalse(s5.is_initial_state)
        self.assertFalse(s10.is_initial_state)

        # Unlinking s20 promotes s5 back to initial
        svc_mid.unlink()
        s20.unlink()
        self.assertTrue(s5.is_initial_state)
        self.assertFalse(s10.is_initial_state)

        # Existing pre-installed workflows were auto-populated with zero NULLs on -u riverflow
        self.env.cr.execute("SELECT COUNT(*) FROM riverflow_state WHERE is_initial_state IS NULL")
        self.assertEqual(self.env.cr.fetchone()[0], 0)
        task_wf = self.env.ref("riverflow.workflow_service_task", raise_if_not_found=False)
        if task_wf:
            task_initial = task_wf.state_ids.filtered("is_initial_state")
            self.assertTrue(task_initial)
            min_seq = min(task_wf.state_ids.filtered("active").mapped("sequence"))
            self.assertEqual(
                task_initial,
                task_wf.state_ids.filtered(lambda s: s.active and s.sequence == min_seq),
            )

    # ------------------------------------------------------------------
    # 1b. riverflow.state.is_info_state
    # ------------------------------------------------------------------

    def test_is_info_state_lifecycle(self):
        """Verify is_info_state across transitions, archiving, end states, and DB backfill."""
        service_model = self.env["ir.model"]._get("riverflow.service")
        Transition = self.env["riverflow.transition"]
        wf = self.Workflow.create({"name": "Info State Test WF", "model_id": service_model.id})
        s_open = self.State.create({"workflow_id": wf.id, "name": "Info", "sequence": 10})
        s_other = self.State.create({"workflow_id": wf.id, "name": "Other", "sequence": 20})
        s_end = self.State.create(
            {"workflow_id": wf.id, "name": "Done", "sequence": 30, "is_end_state": True}
        )

        # Active non-end states with 0 active outgoing transitions are info-only; end states are not.
        self.assertTrue(s_open.is_info_state)
        self.assertTrue(s_other.is_info_state)
        self.assertFalse(s_end.is_info_state)

        # Adding an inactive outgoing transition leaves is_info_state True.
        tr_inactive = Transition.create({
            "name": "Archived Step",
            "from_state_id": s_other.id,
            "to_state_id": s_end.id,
            "active": False,
        })
        self.assertTrue(s_other.is_info_state)

        # Adding an active outgoing transition flips is_info_state to False.
        tr_active = Transition.create({
            "name": "Complete",
            "from_state_id": s_open.id,
            "to_state_id": s_end.id,
        })
        self.assertFalse(s_open.is_info_state)

        # Archiving the sole active outgoing transition flips is_info_state back to True.
        tr_active.active = False
        self.assertTrue(s_open.is_info_state)

        # Unarchiving flips it back to False.
        tr_active.active = True
        self.assertFalse(s_open.is_info_state)

        # Moving from_state_id updates both the old and new source states.
        tr_active.from_state_id = s_other.id
        self.assertTrue(s_open.is_info_state)
        self.assertFalse(s_other.is_info_state)

        # Unlinking the active transition flips s_other back to True (inactive transition ignored).
        tr_active.unlink()
        self.assertTrue(s_other.is_info_state)
        tr_inactive.unlink()

        # Marking a state as an end state flips is_info_state to False; clearing restores True.
        s_open.is_end_state = True
        self.assertFalse(s_open.is_info_state)
        s_open.is_end_state = False
        self.assertTrue(s_open.is_info_state)

        # Archiving the state flips is_info_state to False; unarchiving restores True.
        s_open.active = False
        self.assertFalse(s_open.is_info_state)
        s_open.active = True
        self.assertTrue(s_open.is_info_state)

        # Pre-installed states were auto-backfilled with zero NULLs on -u riverflow.
        self.env.cr.execute("SELECT COUNT(*) FROM riverflow_state WHERE is_info_state IS NULL")
        self.assertEqual(self.env.cr.fetchone()[0], 0)
        taxi_leg_info = self.env.ref("riverflow.state_taxi_leg_info", raise_if_not_found=False)
        if taxi_leg_info:
            self.assertTrue(taxi_leg_info.is_info_state)
        task_wf = self.env.ref("riverflow.workflow_service_task", raise_if_not_found=False)
        if task_wf:
            self.assertFalse(task_wf.state_ids.filtered("is_info_state"))

    # ------------------------------------------------------------------
    # 1c. riverflow.team.short_name & get_short_label()
    # ------------------------------------------------------------------

    def test_team_short_name_and_short_label(self):
        """Verify explicit short_name, generic fallback derivation, and standard team seeds."""
        Team = self.env["riverflow.team"]

        # Explicit short_name wins (with surrounding whitespace trimmed).
        custom = Team.create({"name": "Operations Germany", "short_name": " Ops DE "})
        self.assertEqual(custom.get_short_label(), "Ops DE")

        # Blank or whitespace-only short_name falls back to generic derivation.
        custom.short_name = "   "
        self.assertEqual(custom.get_short_label(), "Ops")
        custom.short_name = False
        self.assertEqual(custom.get_short_label(), "Ops")

        # Generic derivation covers common department words, suffix stripping, short names,
        # multi-word initials, and single-word truncation (always <= 8 chars).
        cases = [
            ("Operations NL", "Ops"),
            ("Human Resources", "HR"),
            ("Finance Team", "Fin"),
            ("Planning Team", "Plan"),
            ("Sales Team", "Sales"),
            ("Management", "Mgmt"),
            ("Administration Department", "Admin"),
            ("Legal", "Legal"),
            ("Quality Assurance", "QA"),
            ("Back-Office", "BO"),
            ("Documentation", "Document"),
            ("Team", "Team"),
            ("", ""),
            (False, ""),
        ]
        for raw_name, expected in cases:
            derived = Team._derive_short_label(raw_name)
            self.assertEqual(derived, expected, f"_derive_short_label({raw_name!r})")
            self.assertLessEqual(len(derived), 8)

        # Standard riverflow teams carry seeded short names on both fresh and upgraded DBs.
        expected_standard = [
            ("riverflow.team_logistics", "Ops"),
            ("riverflow.team_hr", "HR"),
            ("riverflow.team_planning", "Plan"),
            ("riverflow.team_finance", "Fin"),
            ("riverflow.team_sales", "Sales"),
        ]
        for xml_id, expected_label in expected_standard:
            team = self.env.ref(xml_id, raise_if_not_found=False)
            if team:
                self.assertEqual(team.short_name, expected_label, xml_id)
                self.assertEqual(team.get_short_label(), expected_label, xml_id)

    # ------------------------------------------------------------------
    # 2. _resolve_service_state_query
    # ------------------------------------------------------------------

    def test_resolve_service_state_query_all_shapes(self):
        """Test operator normalization and value unpacking across all supported input types."""
        # Single int, recordset, list, False/None, empty list
        self.assertEqual(
            self.Mixin._resolve_service_state_query("=", self.st_a_init.id),
            {"state_ids": {self.st_a_init.id}, "include_empty": False, "negate": False},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("!=", self.st_a_init.id),
            {"state_ids": {self.st_a_init.id}, "include_empty": False, "negate": True},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("=", self.st_a_init),
            {"state_ids": {self.st_a_init.id}, "include_empty": False, "negate": False},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("=", False),
            {"state_ids": set(), "include_empty": True, "negate": False},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("!=", False),
            {"state_ids": set(), "include_empty": True, "negate": True},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("=", None),
            {"state_ids": set(), "include_empty": True, "negate": False},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("in", [self.st_a_init.id, False]),
            {"state_ids": {self.st_a_init.id}, "include_empty": True, "negate": False},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("not in", [self.st_a_init.id, False]),
            {"state_ids": {self.st_a_init.id}, "include_empty": True, "negate": True},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("in", []),
            {"state_ids": set(), "include_empty": False, "negate": False},
        )
        self.assertEqual(
            self.Mixin._resolve_service_state_query("not in", []),
            {"state_ids": set(), "include_empty": False, "negate": True},
        )

        # String names: exact name and display_name
        res_name = self.Mixin._resolve_service_state_query("=", "Not Started")
        self.assertTrue({self.st_a_init.id, self.st_b_init.id}.issubset(res_name["state_ids"]))
        self.assertFalse(res_name["include_empty"])
        self.assertFalse(res_name["negate"])

        res_display = self.Mixin._resolve_service_state_query("=", self.st_a_init.display_name)
        self.assertEqual(res_display["state_ids"], {self.st_a_init.id})

        res_mixed = self.Mixin._resolve_service_state_query(
            "in", [self.st_a_prog.display_name, self.st_b_renew.id, False]
        )
        self.assertEqual(res_mixed["state_ids"], {self.st_a_prog.id, self.st_b_renew.id})
        self.assertTrue(res_mixed["include_empty"])

        # Pattern operators (ilike / not ilike / =ilike / like / not like)
        res_ilike = self.Mixin._resolve_service_state_query("ilike", "Filter Test Alpha WF")
        self.assertEqual(
            res_ilike["state_ids"],
            {self.st_a_init.id, self.st_a_prog.id, self.st_a_done.id},
        )
        self.assertFalse(res_ilike["negate"])

        res_not_ilike = self.Mixin._resolve_service_state_query("not ilike", "Filter Test Alpha WF")
        self.assertEqual(res_not_ilike["state_ids"], res_ilike["state_ids"])
        self.assertTrue(res_not_ilike["negate"])

        res_eq_ilike = self.Mixin._resolve_service_state_query("=ilike", self.st_b_renew.display_name.lower())
        self.assertEqual(res_eq_ilike["state_ids"], {self.st_b_renew.id})

        # Query object (direct and wrapped in Domain('id', 'any!', query) as Odoo 19 emits)
        q = self.State._search([("workflow_id", "=", self.wf_beta.id), ("is_initial_state", "=", True)])
        res_q = self.Mixin._resolve_service_state_query("in", q)
        self.assertEqual(res_q["state_ids"], {self.st_b_init.id})

        res_any_dom = self.Mixin._resolve_service_state_query("any", Domain("id", "any!", q))
        self.assertEqual(res_any_dom, {"state_ids": {self.st_b_init.id}, "include_empty": False, "negate": False})

        res_not_any_dom = self.Mixin._resolve_service_state_query("not any!", Domain("id", "any!", q))
        self.assertEqual(res_not_any_dom, {"state_ids": {self.st_b_init.id}, "include_empty": False, "negate": True})

        # Hierarchy operators (flat fallback on riverflow.state)
        res_child = self.Mixin._resolve_service_state_query("child_of", [self.st_a_init.id])
        self.assertEqual(res_child, {"state_ids": {self.st_a_init.id}, "include_empty": False, "negate": False})

        # Unsupported operator raises NotImplementedError (and search helpers return NotImplemented)
        with self.assertRaises(NotImplementedError):
            self.Mixin._resolve_service_state_query("<", 10)

    # ------------------------------------------------------------------
    # 3. _search_by_related_service_state (actual + virtual + lazy cache)
    # ------------------------------------------------------------------

    def test_search_by_related_service_state_operators_and_lazy_memo(self):
        """Test all operators, virtual multi-state sets, and lazy non-invocation of get_owners_with_any_service."""
        call_log = []
        existing_fn, virtual_fn = self._make_main_callbacks(call_log)

        def search_main(op, val):
            call_log.clear()
            dom = self.Mixin._search_by_related_service_state(
                op, val, existing_owner_ids_fn=existing_fn, virtual_owner_ids_fn=virtual_fn
            )
            return self._run_owner_domain(dom)

        # '=' on state shared by actual + virtual owners
        self.assertEqual(search_main("=", self.st_a_init.id), self.o_real_init | self.o_virt_init)
        # Lazy cache called existing_fn(None) exactly once when virtual matched
        self.assertEqual(call_log.count(("existing", None)), 1)

        # '=' on non-virtual state (st_a_prog): virtual_fn returns empty WITHOUT calling get_owners_with_any_service!
        self.assertEqual(search_main("=", self.st_a_prog.id), self.o_real_prog)
        self.assertEqual(call_log.count(("existing", None)), 0)

        # '!=' excludes both actual and virtual matches, keeps other states AND empty owners
        self.assertEqual(
            search_main("!=", self.st_a_init.id),
            self.o_real_prog | self.o_virt_multi | self.o_sec_only | self.o_empty,
        )

        # Multi-state virtual set matches EITHER of its virtual states
        self.assertEqual(search_main("=", self.st_b_init.id), self.o_virt_multi)
        self.assertEqual(search_main("=", self.st_b_renew.id), self.o_virt_multi)
        self.assertEqual(
            search_main("in", [self.st_a_prog.id, self.st_b_renew.id]),
            self.o_real_prog | self.o_virt_multi,
        )
        self.assertEqual(
            search_main("not in", [self.st_a_prog.id, self.st_b_renew.id]),
            self.o_real_init | self.o_virt_init | self.o_sec_only | self.o_empty,
        )

        # '= False' matches ONLY owners with neither actual nor virtual state
        self.assertEqual(search_main("=", False), self.o_sec_only | self.o_empty)
        self.assertEqual(call_log.count(("existing", None)), 1)

        # '!= False' matches all owners with actual OR virtual state
        self.assertEqual(
            search_main("!=", False),
            self.o_real_init | self.o_real_prog | self.o_virt_init | self.o_virt_multi,
        )

        # Mixed [state_id, False] positive and negative (lazy memo still calls existing_fn(None) at most once!)
        self.assertEqual(
            search_main("in", [self.st_a_init.id, False]),
            self.o_real_init | self.o_virt_init | self.o_sec_only | self.o_empty,
        )
        self.assertEqual(call_log.count(("existing", None)), 1)

        self.assertEqual(
            search_main("not in", [self.st_a_init.id, False]),
            self.o_real_prog | self.o_virt_multi,
        )
        self.assertEqual(call_log.count(("existing", None)), 1)

        # Empty list
        self.assertFalse(search_main("in", []))
        self.assertEqual(search_main("not in", []), self.all_owners)

        # Cross-workflow string & ilike / not ilike
        self.assertEqual(
            search_main("ilike", "Not Started"),
            self.o_real_init | self.o_virt_init | self.o_virt_multi,
        )
        self.assertEqual(
            search_main("not ilike", "Not Started"),
            self.o_real_prog | self.o_sec_only | self.o_empty,
        )
        self.assertEqual(
            search_main("=", "Not Started"),
            self.o_real_init | self.o_virt_init | self.o_virt_multi,
        )
        self.assertFalse(search_main("ilike", "No Such State Anywhere XYZ"))
        self.assertEqual(search_main("not ilike", "No Such State Anywhere XYZ"), self.all_owners)

        # Query object (e.g. dotted is_initial_state)
        q_init = self.State._search([
            ("workflow_id", "in", [self.wf_alpha.id, self.wf_beta.id]),
            ("is_initial_state", "=", True),
        ])
        self.assertEqual(
            search_main("any", Domain("id", "any!", q_init)),
            self.o_real_init | self.o_virt_init | self.o_virt_multi,
        )
        self.assertEqual(
            search_main("not any", Domain("id", "any!", q_init)),
            self.o_real_prog | self.o_sec_only | self.o_empty,
        )

        # Unsupported operator returns NotImplemented
        self.assertIs(
            self.Mixin._search_by_related_service_state(
                ">", 1, existing_owner_ids_fn=existing_fn, virtual_owner_ids_fn=virtual_fn
            ),
            NotImplemented,
        )

    # ------------------------------------------------------------------
    # 4. _combine_service_state_search_domains (union of main + secondary)
    # ------------------------------------------------------------------

    def test_combine_service_state_search_domains(self):
        """Test union composition across main (actual+virtual) and secondary states."""
        main_existing, main_virtual = self._make_main_callbacks()
        sec_existing = self._make_secondary_callbacks()

        def build_main(op, val):
            return self.Mixin._search_by_related_service_state(
                op, val, existing_owner_ids_fn=main_existing, virtual_owner_ids_fn=main_virtual
            )

        def build_sec(op, val):
            return self.Mixin._search_by_related_service_state(
                op, val, existing_owner_ids_fn=sec_existing
            )

        def search_any(op, val):
            dom = self.Mixin._combine_service_state_search_domains(op, val, [build_main, build_sec])
            return self._run_owner_domain(dom)

        # Matches main (real + virtual)
        self.assertEqual(search_any("=", self.st_a_init.id), self.o_real_init | self.o_virt_init)
        # Matches secondary (including owner with simultaneous virtual main + actual secondary)
        self.assertEqual(search_any("=", self.st_sec_wait.id), self.o_virt_init)
        self.assertEqual(search_any("=", self.st_sec_recv.id), self.o_sec_only)
        # Union across main + secondary
        self.assertEqual(
            search_any("in", [self.st_a_prog.id, self.st_sec_recv.id]),
            self.o_real_prog | self.o_sec_only,
        )
        self.assertEqual(
            search_any("not in", [self.st_a_prog.id, self.st_sec_recv.id]),
            self.o_real_init | self.o_virt_init | self.o_virt_multi | self.o_empty,
        )
        # '= False' requires BOTH main AND secondary to be empty (only o_empty!)
        self.assertEqual(search_any("=", False), self.o_empty)
        # '!= False' matches any owner with main OR secondary
        self.assertEqual(search_any("!=", False), self.all_owners - self.o_empty)
        # Mixed [state_id, False]
        self.assertEqual(
            search_any("in", [self.st_a_prog.id, False]),
            self.o_real_prog | self.o_empty,
        )
        self.assertEqual(
            search_any("not in", [self.st_a_prog.id, False]),
            self.o_real_init | self.o_virt_init | self.o_virt_multi | self.o_sec_only,
        )
        # Empty list
        self.assertFalse(search_any("in", []))
        self.assertEqual(search_any("not in", []), self.all_owners)
        # Unsupported operator returns NotImplemented
        self.assertIs(
            self.Mixin._combine_service_state_search_domains("<", 1, [build_main, build_sec]),
            NotImplemented,
        )

    # ------------------------------------------------------------------
    # 5. End-to-end Odoo 19 Domain.optimize_full + dotted-path traversal
    # ------------------------------------------------------------------

    def test_odoo19_dotted_path_and_ilike_end_to_end(self):
        """Verify real Odoo 19 ORM search() pipeline on a custom-search M2O field.

        Specifically verifies how Odoo 19 translates dotted boolean traversal
        ('state_id.is_initial_state', '=', True/False), negation, and ilike/not ilike
        into calls to the custom search method.
        """
        svc_real_init = self.Service.create({
            "name": "E2E Real Init",
            "workflow_id": self.wf_alpha.id,
            "state_id": self.st_a_init.id,
        })
        svc_real_prog = self.Service.create({
            "name": "E2E Real Prog",
            "workflow_id": self.wf_alpha.id,
            "state_id": self.st_a_prog.id,
        })
        svc_virt_init = self.Service.create({
            "name": "E2E Virtual Init",
            "workflow_id": self.wf_alpha.id,
            "state_id": False,
        })
        svc_empty = self.Service.create({
            "name": "E2E Empty",
            "workflow_id": self.wf_alpha.id,
            "state_id": False,
        })
        scope = svc_real_init | svc_real_prog | svc_virt_init | svc_empty
        scope_dom = Domain("id", "in", scope.ids)

        actual_map = {
            svc_real_init.id: {self.st_a_init.id},
            svc_real_prog.id: {self.st_a_prog.id},
        }
        virtual_map = {
            svc_virt_init.id: {self.st_a_init.id},
        }

        def custom_search(_records, operator, value):
            return self.Mixin._search_by_related_service_state(
                operator,
                value,
                existing_owner_ids_fn=lambda sids: (
                    set(actual_map) if sids is None else {k for k, v in actual_map.items() if v & sids}
                ),
                virtual_owner_ids_fn=lambda sids, get_any: (
                    (set(virtual_map) if sids is None else {k for k, v in virtual_map.items() if v & sids})
                    - get_any()
                ),
            )

        state_field = self.Service._fields["state_id"]
        with patch.object(state_field, "search", custom_search):
            # Dotted boolean True: matches actual initial + virtual initial, excludes prog & empty
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id.is_initial_state", "=", True)),
                svc_real_init | svc_virt_init,
            )
            # Dotted boolean False: Odoo translates to any(is_initial_state not in [True])
            # -> matches non-initial states (svc_real_prog) and excludes empty (svc_empty)
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id.is_initial_state", "=", False)),
                svc_real_prog,
            )
            # Negated dotted boolean True ('!' wraps 'any' -> 'not any'):
            # matches non-initial AND empty records
            self.assertEqual(
                self.Service.search(scope_dom & ~Domain("state_id.is_initial_state", "=", True)),
                svc_real_prog | svc_empty,
            )
            # Relational ilike / not ilike (Odoo rewrites to any/not any + Query)
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id", "ilike", "Not Started")),
                svc_real_init | svc_virt_init,
            )
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id", "not ilike", "Not Started")),
                svc_real_prog | svc_empty,
            )
            # Empty / non-empty / mixed [id, False]
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id", "=", False)),
                svc_empty,
            )
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id", "!=", False)),
                svc_real_init | svc_real_prog | svc_virt_init,
            )
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id", "in", [self.st_a_init.id, False])),
                svc_real_init | svc_virt_init | svc_empty,
            )
            self.assertEqual(
                self.Service.search(scope_dom & Domain("state_id", "not in", [self.st_a_init.id, False])),
                svc_real_prog,
            )
            # Unsupported operator cleanly raises UserError through Odoo 19's NotImplemented fallback
            with self.assertRaises(UserError):
                self.Service.search(scope_dom & Domain("state_id", "<", 10))
