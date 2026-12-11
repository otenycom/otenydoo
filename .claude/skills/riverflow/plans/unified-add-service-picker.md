# Unified Add Service / New Service Picker and Praktijk Examen Matroos Group Event

Draft plan for unifying the **New Service** / **+ Add Service** dialog (`riverflow`), filtering blank start transitions and service templates using verified `crmain` usage data, and converting `Praktijk Examen Matroos` into a Group Event template (`crewradar_cuneus_sign`).

*Plan, 11-Dec-2026 (Ries Vriend). Modules: `riverflow` (`otenydoo`), `crewradar`, `crewradar_sign`, `crewradar_creds`, `crewradar_cuneus_sign`. Basecamp: [BC 10598001310](https://3.basecamp.com/5527227/buckets/38887735/todos/10598001310) (New Service screen), [BC 10598001283](https://3.basecamp.com/5527227/buckets/38887735/todos/10598001283) (Praktijk Examen Matroos Group Event). Status: **built (`riverflow 19.0.2.1`, `crewradar 19.0.15.1`, `crewradar_sign 19.0.2.1`, `crewradar_creds 19.0.4.1`, `crewradar_cuneus_sign 19.0.9.1`, merged to `otenydoo main` & `radar dev` on 11-Dec-2026; verified with 3,968 tests + browser walk in light and dark mode)**.*

---

## 1. Goal

Make **Radar → New → New Service** and every record's **+ Add Service** / **+ Add Child Service** dialog a pit of success for Operations NL, HR, Finance, and Planning:

1. Users see **one integrated catalog** with **one Search box** that searches templates and blank services together.
2. Users see only the templates and blank workflows that belong in the current context (standalone, log entry, employee, ship, contact, or child service), with auto-added templates tucked behind a collapsible **Show auto-added & other templates** section.
3. Users opening **Radar → New → New Service** see one plain-language line explaining that they are creating a standalone service and where to find record-specific templates.
4. Operations NL starts `Praktijk Examen Matroos` from **Radar → New → New Service** as a **Group Event**, matching `VHF Exam`.

---

## 2. Empirical audit from `crmain` (`2026-12-10`, 41,118 services)

All 31 active `riverflow.service` start transitions (`from_state_id IS NULL`) and all 70 active root service templates were audited against `crmain` for services created after `2026-10-15` (after `template_service_id` tracking shipped in `riverflow 19.0.1.1284`).

### 2.1 Blank start transitions (`template_service_id IS NULL`, human `create_uid != 1`, since `2026-10-15`)

Only **3** non-recurring start transitions are ever used by humans to start a blank service, plus **1** recurring transition owned by **Services → Recurring → New Recurring Service**:

| Decision | Module & XML ID | Workflow — Transition | `crmain` manual blank uses (since 15-Oct) | Allowed subjects / rule |
|---|---|---|---|---|
| **Show** | `riverflow.trans_task_new_to_not_started` | Task — Not Started | 5 log entry (non-review), 5 standalone, 2 employee, 1 ship | Any (standalone, record, child) |
| **Show** | `riverflow.trans_se_1` | Send Email — Start | 3 root log entry, 21 child log entry, 2 child ship (+ chatter Send Email) | Any (standalone, record, child) |
| **Show** | `crewradar.transition_other_charge_create` | Other Charge — Create | 78 log entry, 6 employee (Agustina, Gabriele, Tiemen; 0 templates exist) | `crewradar.log.entry`, `hr.employee` only |
| **Recurring only** | `crewradar_cuneus_sign.trans_weekly_initial` | Collect Work Permits at AB — Awaiting Pickup Request | 0 manual (recurring workflow) | Shown only when `recurring_only=True` |
| **Hide** | `riverflow.trans_task_new_to_done` | Task — Done | 0 (never started already Done) | Hidden in normal picker |
| **Hide** | `riverflow.trans_review_new_to_not_started`, `trans_review_new_to_done` | Review — Not Started / Done | 0 human clicks (all 27 rows are system-created appointment review children) | Hidden in normal picker |
| **Hide** | `riverflow.trans_arrange_1`, `trans_sn_initial` | Arrange and Send Document, Send Notification | 0 manual | Hidden in normal picker |
| **Hide** | `riverflow.trans_taxi_initial_to_not_started`, `trans_train_initial_to_not_started` | Taxi Supply Order, Train Ticket | 0 manual blank (users pick `Taxi Order` 252× and `Train Ticket` 115×; blank misses tags/journeys) | Hidden in normal picker |
| **Hide** | `crewradar.trans_bfs_start`, `trans_ge_start`, `transition_journey_invoicing_start`, `trans_tft_initial`, `trans_unpaid_leave_letter_initial` | Flight Booking, Group Event, Journey Invoicing, Arrange TFT Contract, Collect Unpaid Leave Request | 0 manual blank (template-driven or auto-added; blank Group Event has no `attendee_template_id`) | Hidden in normal picker |
| **Q1 (Hide)** | `crewradar.trans_pr_start` | Payment Request — Start | 0 manual blank (shipped 30-Nov as child template under `VHF Exam`) | Recommended: hide (see Q1) |
| **Hide** | `crewradar_creds.trans_passport_initial` | Renew Passport — Not Started | 0 manual blank (template + auto-add) | Hidden in normal picker |
| **Hide** | `crewradar_cuneus_sign`: all 13 non-recurring start transitions (`trans_a1_initial`, `trans_auv_initial`, `trans_mfnl_initial`, `trans_wp_initial`, `trans_poa_initial`, `trans_rijnvaart_initial`, `trans_standing_initial`, `trans_wa_initial`, `trans_coord_initial`, `trans_inform_travel_start`, `trans_a1e_initial`, `trans_a1s_initial`, `trans_wph_initial`) | All Cuneus credential, coordination, travel-plan, and A1 receive/send workflows | 0 manual blank (all template-driven, deferred children, or auto-added; starting blank broke saves in `BC 10386800385`) | Hidden in normal picker |

*Authoring bypass:* When `default_is_this_a_template=True` (**Services → Templates → New Service Template**), the wizard ignores `show_in_start_wizard`, `allowed_subject_model_ids`, and the `is_recurring` exclusion so admins can create templates for any workflow.

### 2.2 Active root service templates (`crmain`, 70 active root templates)

Splitting active templates by whether an active `riverflow.auto.add.service` rule owns them immediately separates everyday manual picks from auto-added catalog entries:

- **Standalone (`Radar → New → New Service`, no subject):**
  - **Primary (2):** `VHF Exam` (`42073`), `Praktijk Examen Matroos` (new Group Event) — both `standalone_only=True`.
  - **Removed from standalone:** `Review email bounce` (`36716`, `picker_visibility='hidden'`, 26 bot uses / 0 human uses), `Generate Documents` (`22219`, 7 human uses all on `hr.employee` → restrict `allowed_subject_model_ids` to `hr.employee`, `crewradar.log.entry`, `crewradar.site`).
- **Log Entry (`+ Add Service` on `crewradar.log.entry`, root):**
  - **Primary (6 templates + 3 blank):** `Book Hotel` (12 child), `Doctor or Dentist Appointment` (13 root), `Medical+Riverbook` (2 root, 1 child), `SAB Appointment Riverbook` (12 root, 1 child), `Taxi Order` (4 root, 248 child), `Train Ticket` (3 root, 112 child) + blank `Other Charge`, `Send Email`, `Task`. *(Down from 44 templates + 31 blank = 75 rows to 9 rows.)*
  - **Collapsible "Show auto-added & other templates" (~32):** All 28 auto-added log-entry templates (`Book Flight ON/OFF`, `Arrange Sign ON/OFF transport`, `Send AUV`, `Send MFNL`, `Arrange A1 Application`, `Send Timesheet`, etc.) plus 4 unused legacy templates (`Dismissal`, `New Visa Applicant for ODI`, `Send Issued A1 to Employee`, `Send Pension Fund info to Employee`) and `VHF course and exam Novikontas` (see Q2) set to `picker_visibility='more'`.
  - **Archived:** Old log-entry `Matroos examen` (`15753`) once the Group Event template is live.
- **Child Service (`+ Add Child Service` under a log-entry service, e.g. `Arrange Transport`):**
  - **Primary (4 templates + 2 blank):** `Book Flight (Journey)` (`42061`, child-only), `Book Hotel`, `Taxi Order`, `Train Ticket` + blank `Send Email`, `Task`.
  - **Hidden:** `VHF Exam — Attendee` (`42062`) and `Praktijk Examen Matroos — Attendee` (`picker_visibility='hidden'`, cloned only by **Add Attendees**).
- **Employee (`+ Add Service` on `hr.employee`):**
  - **Primary (1 template + 3 blank):** `Generate Documents` (5 uses by Cindy) + blank `Other Charge` (6 uses by Gabriele), `Send Email`, `Task`.
  - **Collapsible "Show auto-added & other templates" (16):** All 16 auto-added HR templates (`Arrange Work Permit at AB`, `Renew Passport`, `Work Permit Handover`, `Onboard/Offboard Employee`, `Collect ...`).
- **Ship (`+ Add Service` on `crewradar.site`):**
  - **Primary (1 template + 2 blank):** `Generate Documents` + blank `Send Email`, `Task`.
  - **Collapsible "Show auto-added & other templates" (6):** `Onboard Ship`, `Collect Rijnvaartverklaring`, `Collect WA`, `Collect Certificaat van Onderzoek`, `Collect Certificaat van goedkeuring`, `Collect Schiffsdaten`.
- **Contact (`+ Add Service` on `res.partner`):**
  - **Primary (2 blank):** `Send Email`, `Task`.
  - **Collapsible "Show auto-added & other templates" (1):** `Collect Company Register Extract`.

---

## 3. Technical design (strict module boundaries)

### Part A — Generic `riverflow` (`~/oteny/otenydoo/riverflow`)

1. **Start-transition visibility and subject scoping (`riverflow/models/riverflow_transition.py`, `riverflow/views/riverflow_transition_views.xml`):**
   - Add `show_in_start_wizard = fields.Boolean("Show in Add Service", default=True)`.
   - Add `allowed_subject_model_ids = fields.Many2many("ir.model", "riverflow_transition_allowed_subject_model_rel", "transition_id", "model_id", string="Allowed Subject Models")`.
   - Show both fields in the transition form view only when `not from_state_id` (start transitions), under `groups="base.group_no_one"`.
2. **Template placement and picker visibility (`riverflow/models/riverflow_service.py`, `riverflow/views/riverflow_service_views.xml`):**
   - Add `standalone_only = fields.Boolean("Standalone Only (No Subject)", default=False)`. In `_template_placement_allowed(template_service, res_model=None, is_child_add=False)`: when `template_service.standalone_only`, return `not res_model and not is_child_add`. Also give a clear error message in `_check_template_placement` (`"'%s' can only be created as a standalone service (without a subject)."`).
   - Add `picker_visibility = fields.Selection([("auto", "Automatic (common unless auto-added)"), ("pinned", "Always show in Common"), ("more", "Tuck under Show all"), ("hidden", "Hide from Add Service")], string="Add Service Visibility", default="auto", required=True)`.
   - Show both fields in `Template Settings` (`groups="base.group_no_one"`).
3. **Filtered, unified payload (`riverflow/wizards/riverflow_start_wizard.py`, `riverflow/wizards/riverflow_start_service_wizard.py`):**
   - Keep `riverflow.start.wizard` generic so `New Log Entry`, `New Employee`, and `New Ship` keep working unchanged (their start transitions keep `show_in_start_wizard=True` and empty `allowed_subject_model_ids`).
   - Override `_default_start_transition_ids` in `riverflow.start.service`:
     - When `default_is_this_a_template=True`: return all service start transitions (no filtering, authoring mode).
     - When `recurring_only=True`: return only transitions where `workflow_id.is_recurring = True`.
     - Otherwise (normal **New Service** / **+ Add Service**): require `workflow_id.is_recurring = False`, `show_in_start_wizard = True`, and filter by `allowed_subject_model_ids` against `default_res_model` (empty = allowed everywhere; non-empty = requires matching `default_res_model`).
   - In `_add_template_start_transitions`:
     - Skip templates with `picker_visibility == "hidden"`.
     - When `not recurring_only` and `not default_is_this_a_template`, skip templates of recurring workflows (`workflow_id.is_recurring = True`).
     - Compute `auto_added_template_ids` in one query (`self.env["riverflow.auto.add.service"].search([("active", "=", True)]).mapped("service_template_id").ids`).
     - Tag each template button with `section`: `"primary"` when `picker_visibility == "pinned"` or (`picker_visibility == "auto"` and root template id not in `auto_added_template_ids`), else `"more"`.
     - For child rows (`indent_level > 0`), include parent search matching metadata so searching for a child step name also reveals its parent template.
   - Clean blank-service captions on `riverflow.start.service` (when `not default_is_this_a_template`): when a workflow has only one visible start transition, use `transition.workflow_name` (e.g. `Task`, `Send Email`, `Other Charge`) instead of `Task - Not Started` / `Send Email - Start` / `Other Charge - Create`.
   - Include `context_hint` in `transition_buttons_json` when standalone (`not res_model and not is_child_add and not recurring_only and not is_template_create`):
     `"Creating a standalone service (not linked to a log entry, employee, or ship). To add a service for a specific record, open that record and click + Add Service."`
4. **Integrated single-column picker UI (`riverflow/static/src/components/transition_buttons/transition_buttons.xml`, `.js`, `.scss`):**
   - Replace the 2-column split in `useFullListLayout()` with **one unified single-column layout**:
     - Optional muted `context_hint` line at the top (no `alert-*` box).
     - **One Search input** at the top (`placeholder="Search services..."`, autofocused) that filters **both** templates (including matching child template captions) **and** blank services together.
     - **Primary list:** Common templates (checkbox + icon + caption + child expand chevron `>` + muted `Template` / `N steps` badge) and blank services (icon + caption + muted `Blank` badge, 1-click open) in one consistent visual row style (see Q4 for grouping vs flat order).
     - **Collapsible disclosure:** `▸ Show auto-added & other templates (N)` at the bottom of the list. Collapsed by default; **automatically expands and shows matching rows when the user types in Search** (and collapses back when Search is cleared, unless manually toggled open).
     - **Bottom bar** (only rendered when templates are present): `Deadline` date input + primary `Create` button (showing `Create (N)` when templates are checked) + inline validation text right beside Deadline/Create if clicked with no selection or no deadline (**removing** the two `this.notification.add` warning toasts in `transition_buttons.js:390-403`).
     - When no templates exist (e.g. `New Log Entry`, `New Employee`, `New Ship`, `New Service Template`), the same unified search + single list renders the start transitions cleanly without the template footer.
   - Use Odoo 19 SCSS variables and Bootstrap classes for both light and dark mode (no hardcoded colors).
5. **Riverflow XML & post-migration (`riverflow`):**
   - Update `riverflow` workflow XMLs (`show_in_start_wizard = False` on the 7 hidden riverflow transitions) and `template_service_review_email_bounce` (`picker_visibility = "hidden"`).
   - Post-migration in `riverflow` updates those existing live records.

### Part B — CrewRadar modules (`crewradar`, `crewradar_sign`, `crewradar_creds`, `crewradar_cuneus_sign`)

Each module updates only its own XML records (for fresh installs) and runs a small post-migration (for live DBs):

1. **`crewradar`:**
   - Set `allowed_subject_model_ids = [crewradar.log.entry, hr.employee]` on `crewradar.transition_other_charge_create`.
   - Set `show_in_start_wizard = False` on `trans_tft_initial`, `trans_unpaid_leave_letter_initial`, `trans_bfs_start`, `trans_ge_start`, `transition_journey_invoicing_start`, and (per Q1) `trans_pr_start`.
   - Post-migration sets `picker_visibility = "more"` on unused legacy log-entry templates (`Dismissal`, `New Visa Applicant for ODI`, `Send Pension Fund info to Employee`).
2. **`crewradar_sign`:**
   - Restrict `crewradar_sign.template_service_generate_documents` (`22219`) to `allowed_subject_model_ids = [hr.employee, crewradar.log.entry, crewradar.site]` (XML + post-migration).
3. **`crewradar_creds`:**
   - Set `show_in_start_wizard = False` on `crewradar_creds.trans_passport_initial` (XML + post-migration).
4. **`crewradar_cuneus_sign`:**
   - Set `show_in_start_wizard = False` on all 13 non-recurring Cuneus start transitions (XML + post-migration).
   - Set `standalone_only = True, picker_visibility = "pinned"` on `template_service_vhf_exam_budapest`; set `picker_visibility = "hidden"` on `template_service_vhf_exam_attendee`; set `picker_visibility = "more"` on `template_service_send_a1_to_employee` (and `VHF course and exam Novikontas`, per Q2).

### Part C — `Praktijk Examen Matroos` Group Event (`crewradar_cuneus_sign`, `BC 10598001283`)

Pure configuration (XML + migration, zero exam-specific Python):

1. **Two clean external mail templates** (`crewradar_cuneus_sign/data/matroos_exam_email_templates.xml`, `use_default_to=False`, `auto_delete=False`, `crewradar.mail_signature_responsible_team`):
   - `email_template_matroos_exam_client`: `partner_to = {{ object.site_partner_ids_for('crew_logistics') }}`, subject `{{ object.site_id.name or '' }} | {{ object.employee_id.name or '' }} | {{ object.parent_id.supply_actual_date.strftime('%d %B') if object.parent_id.supply_actual_date else '' }} | Praktijk Examen Matroos`, preserving Kajal's Dutch wording (MS Horizon Haven, 2921 AA Krimpen aan den IJssel, paspoort/werkkleding/werkschoenen, 4–6 weeks certificate, transport follow-up), replacing literal `Naam` with `{{ object.employee_id.name or '' }}` and removing the broken `<t bij="" .../>` tag from live template `65`.
   - `email_template_matroos_exam_crew`: `partner_to = {{ object.employee_id.work_contact_id.ids }}`, `email_to = {{ object.employee_id.work_email if not object.employee_id.work_contact_id else '' }}`, subject `{{ object.site_id.name or '' }} | {{ object.employee_id.name or '' }} | {{ object.parent_id.supply_actual_date.strftime('%d %B') if object.parent_id.supply_actual_date else '' }} | Praktijk Examen Matroos`, preserving Kajal's English wording from live template `66` with automatic exam date (`object.parent_id.supply_actual_date`).
2. **Group Event service template tree** (`crewradar_cuneus_sign/data/matroos_exam_service_templates.xml`):
   - Root template **`Praktijk Examen Matroos`** (`template_service_matroos_exam`): Group Event workflow, `Operations NL`, `standalone_only=True`, `can_be_root_service=True`, `can_be_child_service=False`, `picker_visibility='pinned'`, `attendee_template_id = template_service_matroos_exam_attendee`.
   - Attendee template **`Praktijk Examen Matroos — Attendee`** (`template_service_matroos_exam_attendee`): Task workflow, `subject_from='own'`, `is_service_with_journey=True`, tag `Exam`, `use_project_deadline_from='root_appointment'`, `days_relative_to_project=0`, `weekend_deadline_rule='allow'`, `can_be_root_service=False`, `can_be_child_service=True`, `picker_visibility='hidden'`.
   - Four child templates under Attendee (all `use_project_deadline_from='root_appointment'`, `Operations NL`, `can_be_root_service=False`):
     1. **Inform Client** (`Send Email`, `-30d`, `friday_before`, `email_template_matroos_exam_client`)
     2. **Inform Crew** (`Send Email`, `-14d` per Q3, `friday_before`, `email_template_matroos_exam_crew`)
     3. **Arrange Transport** (`Task`, `-3d`, `friday_before`, tag `Arrange Transport` (`is_journey_transport=True`))
     4. **Check if Diploma Is In** (`Task`, `+30d`, `monday_after`)
3. **Post-migration:** Archive legacy log-entry template `Matroos examen` (`15753`) so Operations NL only sees the new Group Event template.

---

## 4. Verification plan

1. **Python tests (`otenydoo/riverflow`):**
   - Extend `test_service_template_placement.py` for `standalone_only`, `picker_visibility` (`auto`, `pinned`, `more`, `hidden`), auto-add bucketing, `show_in_start_wizard`, `allowed_subject_model_ids` on start transitions, and the `default_is_this_a_template=True` authoring bypass.
   - Update `test_recurring_services.py` so normal **New Service** excludes recurring workflows while `recurring_only=True` includes them.
   - Keep `test_start_transition_name.py` and `test_single_open_workflow.py` green.
2. **HOOT JS tests (`otenydoo/riverflow`):**
   - Test unified search filtering across templates (including child captions), blank services, and auto-expanded `"more"` items; test collapsible toggle; test inline Deadline/selection validation (no toast); test standalone `context_hint`.
3. **Python tests (`crewradar`, `crewradar_cuneus_sign`):**
   - Verify exact visible items in `riverflow.start.service` across all 5 contexts (standalone, log entry, child service, employee, ship) after migrations.
   - Add `test_matroos_exam_group_event.py` verifying starting `Praktijk Examen Matroos` standalone, adding 2 candidates via **Add Attendees**, stepped relative deadlines, `other` journey card, `Crewchanges OPS` visibility, and rendered Dutch client + English crew emails.
4. **Live browser walk on `crmain` (light and dark mode):**
   - Walk **Radar → New → New Service** (verify 2 Group Events + 2 blank items + context hint, zero clutter), **Log Entry → + Add Service** (verify ~9 primary items + collapsible auto-added disclosure + unified search finding `"AUV"` and `"Task"`), **Child Service → + Add Child Service** (verify `Book Flight (Journey)`, `Taxi Order`, `Train Ticket`, `Book Hotel`), **Employee → + Add Service** (verify `Generate Documents` + `Other Charge`), **New Service Template** (verify all 31 workflows remain available), and full E2E creation of a `Praktijk Examen Matroos` Group Event.

---

## 5. Settled decisions (Ries, 11-Dec-2026)

1. **Payment Request blank start transition (`crewradar.trans_pr_start`):** Hidden (`show_in_start_wizard = False`); Operations uses it via templates (`VHF Exam`) and admins can tick it on anytime Finance wants ad-hoc blank requests.
2. **Legacy `VHF course and exam Novikontas` (`39387`):** Tucked under **Show auto-added & other templates** (`picker_visibility = 'more'`) instead of archiving.
3. **`Praktijk Examen Matroos` — `Inform Crew` deadline offset:** Set to `-14d` (`friday_before`), matching `VHF Exam`.
4. **Unified single-column ordering:** When Search is empty, show **Common** templates on top, **Blank services** immediately below, and a collapsed **Show auto-added & other templates (N)** disclosure at the bottom. As soon as the user types in Search, show one merged flat result list across all three (auto-expanding matching rows from **Show all**).
5. **Bidirectional standalone hint on record-based `+ Add Service` (verified):** When opened on a record (`res_model` set, not child add, not template authoring) and active `standalone_only` templates exist (such as `Praktijk Examen Matroos` and `VHF Exam`), include `standalone_only_names` in `transition_buttons_json` and show a quiet hint line (*"Looking for Praktijk Examen Matroos or VHF Exam? Start standalone services from Radar → New → New Service."*). When the user searches on a record for a word matching a `standalone_only` template name (e.g. `"exam"`, `"matroos"`, `"vhf"`), surface that hint right in the search results so users never think the template is missing.
6. **Template authoring bypass on both `New Service Template` and `+ Add Child Service` on a template (verified):** `add_child_service()` on a template (`parent.is_root_a_template`) does not pass `default_is_this_a_template=True` and has `res_model=False`. Define `is_template_authoring = bool(default_is_this_a_template or (parent and parent.is_root_a_template))` in `riverflow.start.service` and `_check_template_placement`: in authoring mode, bypass `show_in_start_wizard`, `allowed_subject_model_ids`, `standalone_only`, `is_recurring`, and `picker_visibility == 'hidden'` (keeping auto-added/hidden templates accessible via the collapsible **Show all templates** section and showing all 31 blank start transitions), so template authors can always add restricted child workflows or templates while building a template tree.
