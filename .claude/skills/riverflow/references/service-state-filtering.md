---
title: "Riverflow — Service State Filtering"
description: "Layer 0 primitives for filtering owner records by related service states: is_initial_state, is_info_state, riverflow.team.short_name, SearchBar many2many state autocomplete, and riverflow.service.state.filter.mixin."
---

# Riverflow — Service State Filtering

Layer 0 primitives for filtering owner models by related Riverflow service states, separating informational states, rendering compact team labels, and enabling SearchBar `many2many` state autocomplete (part of [Riverflow](../SKILL.md)).

## Overview

Filtering an owner model by related service states and summarizing child-service trees raises four recurring Layer 0 needs: distinguishing unstarted services from started ones across workflows, separating non-actionable informational states from open work, rendering compact team labels in tight spaces, and letting users expand `many2many` state suggestions directly in Odoo's SearchBar.

`riverflow` provides five generic building blocks without duplicating domain-parsing or UI logic across consumer modules:

- **`riverflow.state.is_initial_state`** — stored, indexed Boolean marking each workflow's starting state(s).
- **`riverflow.state.is_info_state`** — stored, indexed Boolean marking active non-end states that have no active outgoing transitions (informational states).
- **`riverflow.team.short_name`** — compact team badge label (`get_short_label()` and `_derive_short_label()`) for space-constrained UI chips.
- **`SearchBar` `many2many` state autocomplete (`riverflow/static/src/search/search_bar_patch.js`)** — enables Odoo's `▸` dropdown suggestions on `many2many` search fields targeting `riverflow.state`.
- **`riverflow.service.state.filter.mixin`** (`riverflow/models/riverflow_service_state_filter.py`) — abstract mixin translating Odoo 19 search domains on `Many2one` and `Many2many` `riverflow.state` fields into owner-model domains covering both existing services and virtual states.

## Initial Workflow State (`riverflow.state.is_initial_state`)

`riverflow.state.is_initial_state` (`store=True`, `index=True`) identifies the starting state(s) of a workflow. It matches the rule in `riverflow.service._is_started()`, which treats a service as started only when its state sequence is strictly greater than the workflow's lowest sequence.

- **Computation (`_compute_is_initial_state`):** Computes the minimum `sequence` among active states for each `workflow_id`. A state gets `is_initial_state = True` when `state.active` is True and `state.sequence == min_seq`.
- **Tie and archive handling:** Multiple active states tied at the lowest sequence all receive `is_initial_state = True`. Archived states always receive `is_initial_state = False`.
- **Context safety:** `_compute_is_initial_state` reads `workflows.with_context(active_test=False).state_ids` and checks `state.active` explicitly, so ambient `active_test` context during archive or unarchive writes cannot skew `min_seq`. Unsaved records in `self` (`not state.id`) are also folded into `min_seq`.
- **Cross-workflow filters:** Because the field is stored and indexed, search views and domains can filter across all workflows without hardcoding state names:
  - Unstarted work: `[("main_service_state_id.is_initial_state", "=", True)]`
  - Started work: `[("main_service_state_id", "!=", False), ("main_service_state_id.is_initial_state", "=", False)]`

## Info-Only Workflow States (`riverflow.state.is_info_state`)

`riverflow.state.is_info_state` (`string="Info-Only State"`, `store=True`, `index=True`) identifies active non-end states that have no active outgoing transitions. Consumer modules use it to separate read-only informational child services from actionable open child services without hardcoding workflow or state names.

- **Computation (`_compute_is_info_state`):** Depends on `active`, `is_end_state`, `from_transition_ids`, and `from_transition_ids.active`. Evaluates `self.with_context(active_test=False)` across the whole batch so transitions prefetch in one query and ambient `active_test` context cannot skew results: `state.is_info_state = bool(state.active and not state.is_end_state and not any(t.active for t in state.from_transition_ids))`.
- **Lifecycle:** Archived states and end states always receive `is_info_state = False`. Adding an active outgoing transition clears `is_info_state`; archiving or removing the last active outgoing transition sets it to `True`.

## Compact Team Short Labels (`riverflow.team.short_name`)

`riverflow.team` (`riverflow/models/riverflow_team.py`, `views/riverflow_team_views.xml`) provides compact badge labels for space-constrained UI chips without hardcoding client team names:

- **Field:** `short_name = fields.Char(string="Short Name", size=12)`, displayed on the team form (`placeholder="e.g. HR, Ops, Sales"`) and team list (`optional="show"`).
- **Instance helper (`team.get_short_label()`):** Returns stripped `short_name` when set; otherwise delegates to `@api.model def _derive_short_label(self, name)`.
- **Generic fallback (`_derive_short_label(name)`):** Normalizes whitespace, strips trailing generic suffixes (`team`, `department`, `dept`, `dept.`), maps standard department names (`Human Resources → HR`, `Operations → Ops`, `Finance → Fin`, `Planning → Plan`, `Management → Mgmt`, `Information Technology → IT`, `Customer Support → Support`, `Administration → Admin`, `Accounting → Acct`, `Engineering → Eng`, `Marketing → Mktg`, `Procurement → Proc`, `Compliance → Compl`), preserves strings `<= 8` characters, and otherwise derives uppercase initials (or an 8-character prefix for single long words).
- **Seeding & migration (`19.0.2.42`):** Fresh installs seed `Ops`, `HR`, `Plan`, `Fin`, and `Sales` on the five standard teams in `riverflow/data/riverflow_teams_data.xml`. Existing databases receive the same values via the guarded idempotent `riverflow/migrations/19.0.2.42/post-migrate.py` migration, which fills `short_name` only when blank so admin customizations are preserved.
- **SQL caller pattern:** Join `res_partner rp ON rp.id = s.responsible_team_id LEFT JOIN riverflow_team rt ON rt.id = rp.riverflow_team_id` (or `rt.partner_id = s.responsible_team_id`), prefer `NULLIF(TRIM(rt.short_name), '')`, and fall back to `env["riverflow.team"]._derive_short_label(team_name)`.

## SearchBar `many2many` State Autocomplete

Odoo 19's `SearchBar` enables the expandable `▸` autocomplete dropdown (`computeSubItems` via `name_search`) for `many2one` search fields, but renders plain text search rows for `many2many` fields.

`riverflow/static/src/search/search_bar_patch.js` (registered in `web.assets_backend`) patches `SearchBar.prototype.getItems(searchItem, trimmedQuery)` so any `searchItem.type === "field"` entry whose field has `type === "many2many"` and `relation === "riverflow.state"` sets `item.isParent = true`, tracks `item.isExpanded`, and appends `this.subItems[searchItem.id]`.

- **Scoped suggestions:** Odoo's native `computeSubItems` automatically evaluates any `<field domain="..."/>` on the search view field via `name_search`, showing only matching states in the dropdown.
- **Domain parity:** Picking a suggestion emits `[[fieldName, "=", stateId]]`, which `riverflow.service.state.filter.mixin` handles directly alongside text `ilike` searches.
- **Strict scope:** All non-`riverflow.state` `many2many` fields and `field_property` search items stay untouched.

## Service State Filter Mixin (`riverflow.service.state.filter.mixin`)

Owner models inherit `riverflow.service.state.filter.mixin` to back custom `search=` methods on non-stored `Many2one("riverflow.state")` or `Many2many("riverflow.state")` fields. The mixin exposes three `@api.model` helpers:

| Method | Role |
|---|---|
| `_resolve_service_state_query(operator, value)` | Normalizes `(operator, value)` into `{"state_ids": set[int], "include_empty": bool, "negate": bool}`; raises `NotImplementedError` for unsupported operators or value types. |
| `_search_by_related_service_state(operator, value, *, existing_owner_ids_fn, virtual_owner_ids_fn=None)` | Builds an owner-model `Domain` combining existing related services and optional virtual states, returning `NotImplemented` for unsupported operators. |
| `_combine_service_state_search_domains(operator, value, domain_builders)` | Composes multiple component search callables (such as main and secondary state searches) into a single union `Many2many` search `Domain`. |

### Odoo 19 `any` / `any!` / `Query` Handling

In Odoo 19, `DomainCondition._optimize_field_search_method` pre-evaluates dotted-path queries (for example `main_service_state_id.is_initial_state = True`) and relational pattern queries on `riverflow.state`, then calls the field's custom `search=` method with `operator="any!"` (or `"any"`, `"not any"`, `"not any!"`) and a `Domain` or `Query` value.

`_ids_from_state_domain(domain)` handles that pre-evaluated form directly:

- When `domain` is a single condition `DomainCondition("id", "any" | "any!", Query)`, it calls `Query.get_result_ids()` directly instead of executing a second search on `riverflow.state`.
- When `domain.is_false()`, it returns an empty set immediately.
- When `domain.is_true()`, it searches `riverflow.state` with `active_test=False` so tautological sub-domains match all states consistently.

### Set-Theoretic Operator Semantics

`_resolve_service_state_query` normalizes all relational operators into one exact representation (`state_ids`, `include_empty`, `negate`), and `_search_by_related_service_state` always applies negation to the complete positive domain (`~positive`):

| Operator group | Accepted values | Semantics |
|---|---|---|
| `=`, `==`, `in` | `int`, `str` (exact `name` or `display_name`), `riverflow.state` recordset, `Query`, `Domain`, `False`/`None`, or iterable mixing them | Matches owners whose real or virtual state set intersects `state_ids`, plus empty owners when `include_empty=True`. `=` with `[]` or empty recordset sets `include_empty=True`; `in []` returns `Domain.FALSE`. |
| `!=`, `<>`, `not in` | Same as above | Exact complement (`~positive`) of the positive domain. Empty owners match `!= X` and `not in [X]`. `not in []` returns `Domain.TRUE`. `!= False` matches all non-empty owners (real or virtual). |
| `ilike`, `not ilike`, `=ilike`, `not =ilike`, `like`, `not like`, `=like`, `not =like` | `str` or empty/`False` | Searches `riverflow.state.display_name` (stored *State \| Workflow*, trigram-indexed). Empty/`False` patterns mirror Odoo 19 `_optimize_like_str`: `ilike ""` acts as `!= False`, `not ilike ""` acts as `= False`, `=ilike ""` acts as `= False`, and `not =ilike ""` acts as `!= False`. |
| `any`, `any!`, `not any`, `not any!` | `Query`, `Domain`, list/tuple domain, `riverflow.state` recordset, or `False`/`None` | Resolves state IDs with `include_empty=False`; `not any` / `not any!` negate the matched owner set (including empty owners). |
| `child_of`, `parent_of` | `int`, `str`, recordset, or iterable | Resolves seed state IDs (via `display_name ilike` for strings) and expands through `_parent_name` if present. |
| Other operators (such as `<`, `>`) | Any | `_search_by_related_service_state` and `_combine_service_state_search_domains` return `NotImplemented`, causing Odoo to raise a `UserError`. |

### Virtual States and Lazy Memoized Owner Exclusion

Consumers map owners that lack a related service to a virtual state (one state for a `Many2one` field) or a set of virtual states (for a `Many2many` field) by supplying two callbacks:

1. **`existing_owner_ids_fn(state_ids: set[int] | None) -> Iterable[int]`**
   - When `state_ids` is a `set[int]`, returns owner IDs with an existing related service in those states.
   - When `state_ids is None`, returns every owner ID that has at least one existing related service in any state.
2. **`virtual_owner_ids_fn(state_ids: set[int] | None, get_owners_with_any_service: Callable[[], set[int]]) -> Iterable[int]`** (optional)
   - When `state_ids` is a `set[int]`, returns owner IDs that have no existing related service and whose virtual state set intersects `state_ids`.
   - When `state_ids is None`, returns every owner ID that has no existing related service and has a non-empty virtual state set.

To prevent unnecessary full scans, the mixin passes a lazy, per-call memoized closure `get_owners_with_any_service()` to `virtual_owner_ids_fn`:

- `existing_owner_ids_fn(None)` runs **at most once** per search, even when both `state_ids` matching and `include_empty` evaluation run in the same call.
- If `virtual_owner_ids_fn` determines early that no owner can map virtually to `state_ids` (for example, when searching for a mid-workflow state that no virtual rule emits), it returns `set()` without calling `get_owners_with_any_service()`, avoiding the unfiltered existing-owner query.
- When `include_empty=True` (`= False`, `!= False`, or mixed lists such as `in [False, state_id]`), the mixin computes `all_non_empty = all_actual | all_virtual`. An owner with a virtual state is therefore treated as non-empty: it is excluded by `= False` and included by `!= False`.

### Combining Multiple State Fields (`_combine_service_state_search_domains`)

When an owner model exposes a combined `Many2many` field representing the union of several state fields (for example main service state plus secondary service states), delegate its search to `_combine_service_state_search_domains(operator, value, domain_builders)`:

- **Non-empty state match:** `Domain.OR(builder("in", sorted_state_ids) for builder in builders)` — matches an owner when **any** component has a matching state.
- **Empty match (`= False`):** `Domain.AND(builder("=", False) for builder in builders)` — an owner is empty only when **all** components are empty.
- **Negation (`!= X`, `not in`, `not ilike`, `!= False`):** Applies `~positive` to the combined union result. For example, `!= X` excludes owners where any component has state `X`, and `!= False` matches owners where at least one component is non-empty.

## Consumer Recipe

Follow this pattern to add real + virtual service-state filtering to any owner model:

```python
from odoo import api, fields, models


class ExampleCase(models.Model):
    _name = "example.case"
    _inherit = ["riverflow.service.state.filter.mixin"]

    main_service_state_id = fields.Many2one(
        "riverflow.state",
        string="Main Service State",
        compute="_compute_service_state_fields",
        search="_search_main_service_state_id",
    )
    secondary_service_state_ids = fields.Many2many(
        "riverflow.state",
        string="Secondary Service State",
        compute="_compute_service_state_fields",
        search="_search_secondary_service_state_ids",
    )
    service_state_ids = fields.Many2many(
        "riverflow.state",
        string="Service State (Any)",
        compute="_compute_service_state_fields",
        search="_search_service_state_ids",
    )

    @api.model
    def _search_main_service_state_id(self, operator, value):
        def _existing_owner_ids(state_ids):
            # Query open main services linked to example.case; filter by state_ids when not None.
            return self._query_case_ids_by_main_service_state(state_ids)

        def _virtual_owner_ids(state_ids, get_owners_with_any_service):
            # Narrow to actionable cases whose virtual state intersects state_ids first;
            # call get_owners_with_any_service() only when candidates exist.
            candidates = self._query_actionable_virtual_case_ids(state_ids)
            if not candidates:
                return set()
            return candidates - get_owners_with_any_service()

        return self._search_by_related_service_state(
            operator,
            value,
            existing_owner_ids_fn=_existing_owner_ids,
            virtual_owner_ids_fn=_virtual_owner_ids,
        )

    @api.model
    def _search_secondary_service_state_ids(self, operator, value):
        return self._search_by_related_service_state(
            operator,
            value,
            existing_owner_ids_fn=self._query_case_ids_by_secondary_service_state,
            virtual_owner_ids_fn=None,
        )

    @api.model
    def _search_service_state_ids(self, operator, value):
        return self._combine_service_state_search_domains(
            operator,
            value,
            [self._search_main_service_state_id, self._search_secondary_service_state_ids],
        )
```

**Implementation guidelines:**

- **Guarantee compute == search parity:** Back `_compute_service_state_fields` and `_search_*` with the same resolution helpers so every stored or virtual state displayed in List/Form views matches searches identically. For a `Many2one` field, clamp any virtual state mapping to a single state ID.
- **Flush before raw SQL:** If your `existing_owner_ids_fn` or `virtual_owner_ids_fn` queries PostgreSQL directly, call `self.env.flush_all()` first and guard `active IS TRUE`, `is_this_a_template IS FALSE`, `COALESCE(is_draft, FALSE) IS FALSE`, and `COALESCE(to_be_deleted, FALSE) IS FALSE`.
- **Expose search view fields and filters:** Add `<field name="service_state_ids"/>`, `<field name="main_service_state_id"/>`, and `<field name="secondary_service_state_ids"/>` to `<search>`, and define cross-workflow quick filters using `main_service_state_id.is_initial_state`.

## Testing

- **Python unit tests (`riverflow/tests/test_service_state_filter.py`, tag `test_service_state_filter`):** Covers `is_initial_state`, `is_info_state` (`test_is_info_state_lifecycle`), `riverflow.team.short_name` / `get_short_label()` / `_derive_short_label()` (`test_team_short_name_and_short_label`), `_resolve_service_state_query`, `_search_by_related_service_state`, lazy memoization, Odoo 19 `any`/`any!`/`Query` handling, and `_combine_service_state_search_domains`.
- **HOOT JS unit tests (`riverflow/static/tests/search_bar_state_autocomplete.test.js`, tag `hoot`):** Verifies `SearchBar` `▸` dropdown expansion and domain-filtered `name_search` for `many2many` `riverflow.state` fields while keeping non-`riverflow.state` `many2many` fields unchanged.
