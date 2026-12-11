# Add Service & Service Templates — User and Template Author Guide

> **Who this is for.**
> - **Part 1 (All Users):** Operations, HR, Finance, and Planning users who start services from **Radar → New → New Service**, from a record's **+ Add Service** button, or from a parent service's **+ Add Child Service** button.
> - **Part 2 (Power Users & Admins):** Template authors who create or maintain service templates under **Services → Templates** and configure which templates and blank workflows appear in each picker context.

---

## Part 1: Using New Service and + Add Service

Every time you click **Radar → New → New Service**, **+ Add Service** on a record, or **+ Add Child Service** on an existing service, Radar opens one unified picker with a single search box.

### 1.1 Choosing where to start a service

The picker adapts automatically to where you opened it so you only see templates and blank services that make sense in that place:

| Where you click | What you are creating | Examples |
|---|---|---|
| **Radar → New → New Service** | A **standalone service** with no linked log entry, employee, ship, or contact | Group Events (`Praktijk Examen Matroos`, `VHF Exam`), standalone `Task`, standalone `Send Email` |
| **Log Entry → + Add Service** | A service linked to that crew member's placement | `Book Hotel`, `Doctor or Dentist Appointment`, `Generate Documents`, `Medical+Riverbook`, `SAB Appointment Riverbook`, `Taxi Order`, `Train Ticket`, blank `Other Charge`, `Send Email`, `Task` |
| **Employee → + Add Service** | A service linked directly to the employee | `Generate Documents`, blank `Other Charge`, `Send Email`, `Task`, plus auto-added HR templates under **Show auto-added & other templates** |
| **Ship → + Add Service** | A service linked to a ship | `Generate Documents`, blank `Send Email`, `Task`, plus ship credential templates under **Show auto-added & other templates** |
| **Contact → + Add Service** | A service linked to a contact or operator company | Blank `Send Email`, `Task`, plus company templates (such as `Collect Company Register Extract`) under **Show auto-added & other templates** |
| **Parent Service → + Add Child Service** | A child service inside that parent service (pre-fills **Deadline** from the parent service) | `Book Flight (Journey)`, `Book Hotel`, `Taxi Order`, `Train Ticket`, blank `Send Email`, `Task` |

#### Starting a standalone service (**Radar → New → New Service**)

When you open **Radar → New → New Service**, a muted note at the top reminds you that you are creating a standalone service (not linked to any record) and tells you where to find record-specific templates.

![Standalone New Service modal showing Group Event templates and blank services](img/add-service-standalone.png)

1. Tick one or more templates (for example **Praktijk Examen Matroos** or **VHF Exam**), pick a **Deadline**, and click **Create**.
2. Or click a **Blank** row (**Send Email** or **Task**) to open its start transition wizard immediately in one click.
3. If you click **Create** without selecting a template or a **Deadline**, Riverflow's standard **save check** box appears directly above the **Create** button in the bottom-left corner and keeps your selected templates checked.

#### Starting a service on a record (**+ Add Service**)

When you open **+ Add Service** on a log entry, employee, ship, or contact, the picker organizes options into three clean layers:

1. **Common templates** — Everyday manual templates for this record type. Multi-step templates show a child count and an expand arrow (`4 children >`) so you can inspect the child services before creating them.
2. **Blank services** — Ad-hoc blank workflows permitted on this record type (for example `Other Charge`, `Send Email`, and `Task` on a log entry).
3. **Show auto-added & other templates (N)** — Collapsed by default so templates that Radar already creates automatically via *auto-add services* (such as `Send AUV`, `Send MFNL`, `Arrange A1 Application`, or `Arrange Sign ON transport`) do not clutter everyday picking. Click the toggle whenever you need to start one manually.

![Log Entry Add Service modal showing Common templates, Blank services, collapsed auto-added disclosure, and standalone hint](img/add-service-log-entry.png)

### 1.2 One unified search across everything

The **Search** box is focused automatically when the dialog opens. As soon as you type:

- **Templates, child steps, and blank services merge into one flat alphabetical list.** You do not have to guess whether something is a template or a blank service.
- **Collapsed auto-added templates surface automatically.** Typing `auv` on a log entry immediately reveals `Send AUV` without having to click **Show auto-added & other templates** first.
- **Searching by child step name works too.** Typing a child service name surfaces its root template.

![Unified search surfacing Send AUV from the collapsed auto-added templates section](img/add-service-search-merged.png)

### 1.3 Finding standalone services when you are on a record

Group Events such as **Praktijk Examen Matroos** and **VHF Exam** are configured as **Standalone only (no subject)** because one shared exam session serves multiple Rivermen (you add attendees after creating the root service).

- At the bottom of a record's **+ Add Service** dialog, a muted hint reminds you which standalone templates exist and where to start them (**Radar → New → New Service**).
- If you type `matroos`, `vhf`, or `exam` in Search while on a record, the dialog immediately tells you that the template starts without selecting a record first and points you to **Radar → New → New Service**.

![Searching for matroos on a Log Entry displays the standalone redirect hint](img/add-service-standalone-hint.png)

---

## Part 2: Creating and Configuring Service Templates

Service templates live under **Services → Templates** (in the Radar top menu or app menu). A service template is a regular `riverflow.service` tree marked **Is This a Template**; when a user picks it in **Add Service** (or when an *auto-add service* triggers it), Radar clones the root template and all of its child templates with relative deadlines intact.

### 2.1 Creating a new service template

1. Open **Services → Templates** and click **New Service Template**.
2. The picker opens in **Template authoring mode** (shown by the top line: *"Template authoring mode: all workflows and templates are available."*).
   - Every workflow start transition is available here — including specialized workflows that are hidden from normal **Add Service** (such as `Group Event`, `Payment Request`, `Arrange Work Permit`, or `Arrange AUV Contract`).
   - Pick the workflow that matches the root service you want to build (or clone an existing template as a starting point).
3. Fill in the template's **Service Name**, **Responsible** team, **Tags**, **Deadline From**, and **Email / Sign / Journey / Group Event** settings.

### 2.2 Adding child services to a template

1. Open the root service template and switch to the **Child Services** tab.
2. Click **+ Add Child Service**.
3. Because the parent is a template (`is_root_a_template = True`), the picker automatically opens in **Template authoring mode**:
   - **All workflows and restricted templates are unlocked.** You can add workflows that users cannot start blank (for example `Payment Request`, `Arrange Work Permit`, or `Send Notification`) and you can clone child-only, hidden, or subject-restricted templates without placement errors.
   - **No fixed calendar Deadline is asked.** Templates use relative deadlines, so the **Deadline** field is hidden in Template authoring mode.
   - **Self-cloning is blocked automatically** so a template cannot be added inside its own tree.

![Template Authoring mode when clicking Add Child Service on a service template](img/template-authoring-add-child.png)

4. Set each child template's relative deadline (**Deadline From** = `Root Service`, `Parent Service`, or `Root Appointment`, plus **Days Relative to Project** and **Weekend Deadline Rule**) and **Create on State** (when the child should only be spawned after the parent reaches a specific workflow state).

### 2.3 Configuring Template Settings (where and how the template appears)

Enable Developer Mode (`?debug=1`) and open the **Template Settings** tab on the root template to control placement and picker visibility:

![Template Settings tab showing placement and Add Service visibility fields](img/service-template-settings.png)

| Field | What it controls | Recommended setting |
|---|---|---|
| **Can be root service** | Allows the template to appear in top-level **New Service** / **+ Add Service** | Tick on standalone and record-level templates; untick on child-only building blocks (e.g. `Book Flight (Journey)`, attendee templates) |
| **Can be child service** | Allows the template to appear in **+ Add Child Service** under another service | Tick on reusable child services (`Taxi Order`, `Train Ticket`, `Book Hotel`, `Book Flight (Journey)`); untick on root-only Group Events |
| **Standalone only (no subject)** | Restricts the template to **Radar → New → New Service** (no log entry, employee, ship, or contact) and triggers the standalone redirect hint on record pickers | Tick on Group Events (`VHF Exam`, `Praktijk Examen Matroos`) and any other subjectless coordination template |
| **Allowed subjects** | Limits the template to specific record models (e.g. `Logbook Entry`, `Employee`, `Ship`, `Contact`). Empty means any subject (unless **Standalone only** is ticked) | Always set on templates that depend on a record (e.g. `Logbook Entry` for placement services; `Contact` for company-level services; `Employee`, `Logbook Entry`, `Ship` for `Generate Documents`) |
| **Add Service visibility** | Controls which section the template appears in inside **Add Service** (`picker_visibility`) | See options below |

#### **Add Service visibility** (`picker_visibility`) options

- **Automatic (common unless auto-added)** *(default)* — Shows in **Common templates** if no active *auto-add service* references this template; automatically tucks under **Show auto-added & other templates** as soon as an active *auto-add service* owns it.
- **Always show in Common** (`pinned`) — Forces the template into **Common templates** even if an *auto-add service* also uses it.
- **Tuck under Show all** (`more`) — Keeps the template active and searchable, but keeps it collapsed inside **Show auto-added & other templates** by default (good for rare or legacy templates).
- **Hide from Add Service** (`hidden`) — Removes the template from normal **Add Service** completely while keeping it active for code, bots, or **Add Attendees** (used for `Review email bounce` and Group Event attendee templates such as `VHF Exam — Attendee` and `Praktijk Examen Matroos — Attendee`). Still visible in **Template authoring mode**.

### 2.4 Configuring blank start transitions (Admins)

Blank services in **Add Service** come from workflow start transitions (`from_state_id` empty) on `riverflow.service`. Under **Riverflow → Transitions** (Developer Mode), each start transition has two controls:

- **Show in Add Service** (`show_in_start_wizard`, default `True`) — Untick on workflows that must always be started from a template, an *auto-add service*, or a deferred child rule (so users never accidentally create half-configured blank services). Leave ticked only on genuine ad-hoc workflows (`Task`, `Send Email`, `Other Charge`).
- **Allowed Subject Models** (`allowed_subject_model_ids`) — Leave empty if the blank workflow works anywhere (e.g. `Task`, `Send Email`), or restrict to specific models (e.g. `Logbook Entry` and `Employee` for `Other Charge`).

Both controls are bypassed automatically in **Template authoring mode** (**New Service Template** and **+ Add Child Service** on a template). Recurring workflows (`workflow_id.is_recurring = True`) are excluded from normal **Add Service** and appear only in **Services → Recurring → New Recurring Service** (and in Template authoring mode).
