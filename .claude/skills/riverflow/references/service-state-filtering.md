---
title: "Riverflow — Service State Filtering"
description: "Layer 0 primitives for filtering owner records by related service states: riverflow.state.is_initial_state and riverflow.service.state.filter.mixin with virtual state mapping for owners without a service yet."
---

# Riverflow — Service State Filtering

Layer 0 primitives for filtering any owner model by the states of its related Riverflow services, including owner records that do not have a service yet (part of [Riverflow](../SKILL.md)).

## Overview

Filtering an owner model by related service states raises two common problems. First, workflows define different state names, so cross-workflow filters need a generic way to distinguish unstarted services from started ones. Second, actionable owner records often have no service record yet, yet users expect a filter for unstarted work to include them alongside owners that already hold an unstarted service.

`riverflow` provides two generic building blocks to solve both problems without duplicating domain-parsing logic across consumer modules:

- **`riverflow.state.is_initial_state`** — a stored, indexed Boolean field marking each workflow's starting state(s).
- **`riverflow.service.state.filter.mixin`** (`riverflow/models/riverflow_service_state_filter.py`) — an abstract mixin that translates Odoo 19 search domains on `Many2one` and `Many2many` `riverflow.state` fields into owner-model domains covering both existing services and virtual states.

## Initial Workflow State (`riverflow.state.is_initial_state`)

`riverflow.state.is_initial_state` (`store=True`, `index=True`) identifies the starting state(s) of a workflow. It matches the rule in `riverflow.service._is_started()`, which treats a service as started only when its state sequence is strictly greater than the workflow's lowest sequence.

- **Computation (`_compute_is_initial_state`):** Computes the minimum `sequence` among active states for each `workflow_id`. A state gets `is_initial_state = True` when `state.active` is True and `state.sequence == min_seq`.
- **Tie and archive handling:** Multiple active states tied at the lowest sequence all receive `is_initial_state = True`. Archived states always receive `is_initial_state = False`.
- **Context safety:** `_compute_is_initial_state` reads `workflows.with_context(active_test=False).state_ids` and checks `state.active` explicitly, so ambient `active_test` context during archive or unarchive writes cannot skew `min_seq`. Unsaved records in `self` (`not state.id`) are also folded into `min_seq`.
- **Cross-workflow filters:** Because the field is stored and indexed, search views and domains can filter across all workflows without hardcoding state names:
  - Unstarted work: `[("main_service_state_id.is_initial_state", "=", True)]`
  - Started work: `[("main_service_state_id", "!=", False), ("main_service_state_id.is_initial_state", "=", False)]`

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

Unit tests for `is_initial_state`, `_resolve_service_state_query`, `_search_by_related_service_state`, lazy memoization, Odoo 19 `any`/`any!`/`Query` handling, and `_combine_service_state_search_domains` live in `riverflow/tests/test_service_state_filter.py` (tag `test_service_state_filter`).
