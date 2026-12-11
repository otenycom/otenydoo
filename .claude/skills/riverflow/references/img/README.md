---
sync_to_knowledge: false
---

# Screenshots for Add Service & Service Templates Guide

Images used by [`add-service-and-templates.md`](../add-service-and-templates.md). Taken on 11-Dec-2026 on `crmain` (production copy, upgraded with `feat/unified-add-service-picker`) in headless Chromium at 2× scale, light mode.

| Filename | What it shows |
|----------|---------------|
| `add-service-standalone.png` | **Radar → New → New Service** (standalone): muted context hint, **Common templates** (`Praktijk Examen Matroos`, `VHF Exam`), **Blank services** (`Send Email`, `Task`), and the **Deadline** + **Create** footer. |
| `add-service-log-entry.png` | **Log Entry → + Add Service** (log entry `11489`): 7 **Common templates** (with `4 children >` on `SAB Appointment Riverbook`), 3 **Blank services** (`Other Charge`, `Send Email`, `Task`), collapsed **Show auto-added & other templates (34)** toggle, and the standalone service hint line. |
| `add-service-search-merged.png` | Unified search on a Log Entry typing `auv`: automatically surfaces `Send AUV` from the collapsed auto-added templates section in one flat list. |
| `add-service-standalone-hint.png` | Unified search on a Log Entry typing `matroos`: surfaces the targeted redirect hint (*"Praktijk Examen Matroos starts without selecting a record first — open Radar → New → New Service."*). |
| `service-template-settings.png` | **Template Settings** tab on `Praktijk Examen Matroos` (`43034`, Developer Mode): `Attendee Service Template`, `Can be root service`, `Can be child service`, `Standalone only (no subject)`, `Allowed subjects`, and `Add Service visibility`. |
| `template-authoring-add-child.png` | **+ Add Child Service** opened on `Praktijk Examen Matroos` template (`43034`): **Template authoring mode** banner with all workflows and restricted templates unlocked. |
