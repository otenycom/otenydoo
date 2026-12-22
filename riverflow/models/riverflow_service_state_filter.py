from collections.abc import Iterable

from odoo import api, models
from odoo.fields import Domain
from odoo.tools import Query

_POSITIVE_EQUALITY_OPERATORS = frozenset({"=", "==", "in"})
_NEGATIVE_EQUALITY_OPERATORS = frozenset({"!=", "<>", "not in"})
_SINGLE_EQUALITY_OPERATORS = frozenset({"=", "==", "!=", "<>"})
_LIKE_OPERATOR_MAP = {
    "ilike": ("ilike", False),
    "not ilike": ("ilike", True),
    "=ilike": ("=ilike", False),
    "not =ilike": ("=ilike", True),
    "like": ("like", False),
    "not like": ("like", True),
    "=like": ("=like", False),
    "not =like": ("=like", True),
}
_ANY_OPERATORS = {
    "any": False,
    "any!": False,
    "not any": True,
    "not any!": True,
}
_HIERARCHY_OPERATORS = frozenset({"child_of", "parent_of"})


class RiverflowServiceStateFilterMixin(models.AbstractModel):
    _name = "riverflow.service.state.filter.mixin"
    _description = "Filter Records by Related Service State"

    @api.model
    def _ids_from_state_domain(self, domain):
        """Resolve a Domain targeting riverflow.state into a set of state IDs.

        Odoo 19's DomainCondition._optimize_field_search_method pre-evaluates
        dotted-path and relational pattern queries on the comodel and passes
        DomainCondition('id', 'any!', Query) to custom search methods; reusing
        that Query directly avoids a redundant search on riverflow.state.
        """
        if domain.is_false():
            return set()
        conditions = tuple(domain.iter_conditions())
        if (
            len(conditions) == 1
            and domain == conditions[0]
            and conditions[0].field_expr == "id"
            and conditions[0].operator in ("any", "any!")
            and isinstance(conditions[0].value, Query)
        ):
            return set(conditions[0].value.get_result_ids())
        State = self.env["riverflow.state"]
        if domain.is_true():
            State = State.with_context(active_test=False)
        return set(State._search(domain).get_result_ids())

    @api.model
    def _resolve_service_state_query(self, operator, value):
        """Normalize a domain (operator, value) on a riverflow.state field.

        Returns a dict:
            {
                "state_ids": set[int],
                "include_empty": bool,
                "negate": bool,
            }
        Raises NotImplementedError for unsupported operators/values.
        """
        op = (operator or "").strip().lower()

        if op in _ANY_OPERATORS:
            negate = _ANY_OPERATORS[op]
            if isinstance(value, Query):
                state_ids = set(value.get_result_ids())
            elif isinstance(value, Domain):
                state_ids = self._ids_from_state_domain(value)
            elif isinstance(value, models.BaseModel) and value._name == "riverflow.state":
                state_ids = set(value.ids)
            elif isinstance(value, (list, tuple)):
                state_ids = self._ids_from_state_domain(Domain(value))
            elif value is False or value is None:
                state_ids = set()
            else:
                raise NotImplementedError(
                    f"Unsupported value {value!r} for operator {operator!r} on riverflow.state search"
                )
            return {"state_ids": state_ids, "include_empty": False, "negate": negate}

        if op in _LIKE_OPERATOR_MAP:
            like_op, negate = _LIKE_OPERATOR_MAP[op]
            if not value:
                # Mirror Odoo 19's _optimize_like_str for empty/False relational patterns:
                # ilike/like '' -> != False; not ilike/not like '' -> = False;
                # =ilike/=like '' -> = False; not =ilike/not =like '' -> != False.
                effective_negate = negate if "=" in like_op else not negate
                return {"state_ids": set(), "include_empty": True, "negate": effective_negate}
            state_ids = set(
                self.env["riverflow.state"].search([("display_name", like_op, str(value))]).ids
            )
            return {"state_ids": state_ids, "include_empty": False, "negate": negate}

        if op in _POSITIVE_EQUALITY_OPERATORS or op in _NEGATIVE_EQUALITY_OPERATORS:
            negate = op in _NEGATIVE_EQUALITY_OPERATORS
            is_single_eq = op in _SINGLE_EQUALITY_OPERATORS

            if value is False or value is None:
                return {"state_ids": set(), "include_empty": True, "negate": negate}
            if isinstance(value, Query):
                return {"state_ids": set(value.get_result_ids()), "include_empty": False, "negate": negate}
            if isinstance(value, Domain):
                return {
                    "state_ids": self._ids_from_state_domain(value),
                    "include_empty": False,
                    "negate": negate,
                }
            if isinstance(value, models.BaseModel):
                if value._name != "riverflow.state":
                    raise NotImplementedError(
                        f"Expected riverflow.state recordset, got {value._name!r}"
                    )
                if not value and is_single_eq:
                    return {"state_ids": set(), "include_empty": True, "negate": negate}
                return {"state_ids": set(value.ids), "include_empty": False, "negate": negate}
            if isinstance(value, int) and not isinstance(value, bool):
                return {"state_ids": {value}, "include_empty": False, "negate": negate}
            if isinstance(value, str):
                items = [value]
            elif isinstance(value, Iterable) and not isinstance(value, (bytes, dict)):
                items = list(value)
                if not items:
                    return {
                        "state_ids": set(),
                        "include_empty": is_single_eq,
                        "negate": negate,
                    }
            else:
                raise NotImplementedError(
                    f"Unsupported value {value!r} for operator {operator!r} on riverflow.state search"
                )

            state_ids = set()
            include_empty = False
            str_values = []
            for item in items:
                if item is False or item is None:
                    include_empty = True
                elif isinstance(item, models.BaseModel) and item._name == "riverflow.state":
                    state_ids.update(item.ids)
                elif isinstance(item, int) and not isinstance(item, bool):
                    state_ids.add(item)
                elif isinstance(item, str):
                    str_values.append(item)
                elif isinstance(item, Query):
                    state_ids.update(item.get_result_ids())
                elif isinstance(item, Domain):
                    state_ids.update(self._ids_from_state_domain(item))
                else:
                    raise NotImplementedError(
                        f"Unsupported item {item!r} for operator {operator!r} on riverflow.state search"
                    )

            if str_values:
                matched_states = self.env["riverflow.state"].search(
                    ["|", ("name", "in", str_values), ("display_name", "in", str_values)]
                )
                state_ids.update(matched_states.ids)

            return {"state_ids": state_ids, "include_empty": include_empty, "negate": negate}

        if op in _HIERARCHY_OPERATORS:
            if value is False or value is None:
                return {"state_ids": set(), "include_empty": False, "negate": False}
            if isinstance(value, models.BaseModel) and value._name == "riverflow.state":
                items = list(value.ids)
            elif isinstance(value, (int, str)) and not isinstance(value, bool):
                items = [value]
            elif isinstance(value, Iterable) and not isinstance(value, (bytes, dict)):
                items = list(value)
            else:
                raise NotImplementedError(
                    f"Unsupported value {value!r} for operator {operator!r} on riverflow.state search"
                )

            State = self.env["riverflow.state"]
            seed_ids = set()
            str_values = []
            for item in items:
                if isinstance(item, models.BaseModel) and item._name == "riverflow.state":
                    seed_ids.update(item.ids)
                elif isinstance(item, int) and not isinstance(item, bool):
                    seed_ids.add(item)
                elif isinstance(item, str):
                    str_values.append(item)
            if str_values:
                str_domain = Domain.OR(Domain("display_name", "ilike", s) for s in str_values)
                seed_ids.update(State.search(str_domain).ids)
            if seed_ids and State._parent_name in State._fields:
                seed_ids = set(State._search([("id", op, sorted(seed_ids))]).get_result_ids())
            return {"state_ids": seed_ids, "include_empty": False, "negate": False}

        raise NotImplementedError(
            f"Unsupported operator {operator!r} on riverflow.state search"
        )

    @api.model
    def _search_by_related_service_state(
        self,
        operator,
        value,
        *,
        existing_owner_ids_fn,
        virtual_owner_ids_fn=None,
    ):
        """Build an owner-model Domain matching actual or virtual related service states.

        :param existing_owner_ids_fn: callable(state_ids: set[int] | None) -> Iterable[int]
            Returns owner IDs having an existing related service in ``state_ids``
            (or in any state when ``state_ids is None``).
        :param virtual_owner_ids_fn: optional callable(state_ids: set[int] | None,
            get_owners_with_any_service: Callable[[], set[int]]) -> Iterable[int]
            Returns owner IDs without an existing related service whose virtual
            state set intersects ``state_ids`` (or is non-empty when ``state_ids is None``).
        """
        try:
            resolved = self._resolve_service_state_query(operator, value)
        except NotImplementedError:
            return NotImplemented

        state_ids = resolved["state_ids"]
        include_empty = resolved["include_empty"]
        negate = resolved["negate"]

        if not state_ids and not include_empty:
            return Domain.TRUE if negate else Domain.FALSE

        owners_with_any_cache = []

        def get_owners_with_any_service():
            if not owners_with_any_cache:
                owners_with_any_cache.append(set(existing_owner_ids_fn(None)))
            return set(owners_with_any_cache[0])

        matched = set()
        if state_ids:
            actual = set(existing_owner_ids_fn(set(state_ids)))
            virtual = (
                set(virtual_owner_ids_fn(set(state_ids), get_owners_with_any_service))
                if virtual_owner_ids_fn is not None
                else set()
            )
            matched = actual | virtual

        if not include_empty:
            positive = Domain("id", "in", sorted(matched)) if matched else Domain.FALSE
            return ~positive if negate else positive

        all_actual = get_owners_with_any_service()
        all_virtual = (
            set(virtual_owner_ids_fn(None, get_owners_with_any_service))
            if virtual_owner_ids_fn is not None
            else set()
        )
        all_non_empty = all_actual | all_virtual
        empty_dom = Domain("id", "not in", sorted(all_non_empty)) if all_non_empty else Domain.TRUE
        positive = (Domain("id", "in", sorted(matched)) | empty_dom) if matched else empty_dom
        return ~positive if negate else positive

    @api.model
    def _combine_service_state_search_domains(self, operator, value, domain_builders):
        """Compose multiple service-state search builders into a union search Domain.

        Each builder is a callable(operator, value) -> Domain (e.g. a field's
        ``_search_*`` method). Empty matching requires ALL components to be
        empty; non-empty state matching requires ANY component to match;
        negation applies to the combined union result.
        """
        try:
            resolved = self._resolve_service_state_query(operator, value)
        except NotImplementedError:
            return NotImplemented

        state_ids = resolved["state_ids"]
        include_empty = resolved["include_empty"]
        negate = resolved["negate"]

        if not state_ids and not include_empty:
            return Domain.TRUE if negate else Domain.FALSE

        builders = list(domain_builders)
        sorted_state_ids = sorted(state_ids)

        if not include_empty:
            positive = Domain.OR(builder("in", sorted_state_ids) for builder in builders)
        else:
            empty_dom = Domain.AND(builder("=", False) for builder in builders)
            if sorted_state_ids:
                matched_dom = Domain.OR(builder("in", sorted_state_ids) for builder in builders)
                positive = matched_dom | empty_dom
            else:
                positive = empty_dom

        return ~positive if negate else positive
