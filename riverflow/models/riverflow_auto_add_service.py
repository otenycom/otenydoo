from odoo import api, fields, models, tools
from odoo.fields import Domain
from odoo.tools.misc import clean_context
from odoo.tools.safe_eval import safe_eval
import ast
import functools
import logging
from odoo.exceptions import ValidationError


_logger = logging.getLogger(__name__)


# Variables of _eval_context() whose value is the same for every user and
# company, so a domain that reads no other variable can be compiled once and
# kept in the registry-level ormcache. `datetime` is safe per calendar day,
# and only through the attributes below (datetime.datetime.now() is not).
_CACHEABLE_DOMAIN_NAMES = frozenset({"ref", "datetime"})
_DAY_STABLE_DATETIME_ATTRS = frozenset({"date", "timedelta"})


@functools.lru_cache(maxsize=1024)
def _domain_cache_scope(domain_str):
    """How long the compiled form of a domain expression string stays valid.

    Returns ``""`` (until a rule or named domain changes), ``"day"`` (it reads
    today's date) or ``None`` (it reads the user, the company or the time of
    day, so it is compiled on every call).

    The decision reads the variable names of the parsed expression, never the
    text: the field name in ``('company_id', '=', 1)`` is a constant, and only
    the variable in ``('company_id', '=', company_id)`` depends on the caller.
    """
    try:
        tree = ast.parse((domain_str or "").strip(), mode="eval")
    except (SyntaxError, ValueError):
        return None
    nodes = list(ast.walk(tree))
    names = [node.id for node in nodes if isinstance(node, ast.Name)]
    if not _CACHEABLE_DOMAIN_NAMES.issuperset(names):
        return None
    datetime_uses = names.count("datetime")
    if not datetime_uses:
        return ""
    day_stable_uses = sum(
        1
        for node in nodes
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "datetime"
        and node.attr in _DAY_STABLE_DATETIME_ATTRS
    )
    return "day" if day_stable_uses == datetime_uses else None


class AutoAddService(models.Model):
    _name = "riverflow.auto.add.service"
    _description = "Auto Add Service"
    _order = "applies_to_model, template_relative_timing desc, template_daily_order"

    name = fields.Char(string="Name", compute="_compute_name", store=True, index=True)
    active = fields.Boolean(
        default=True,
        help="If unchecked, the auto-add rule will be disabled without removing it.",
    )
    domain_id = fields.Many2one(
        "riverflow.named.domain",
        string="Domain Condition",
        required=True,
        ondelete="restrict",
    )
    applies_to_model_id = fields.Many2one(
        related="domain_id.applies_to_model_id",
        store=True,
        readonly=True,
    )
    applies_to_model = fields.Char(
        related="domain_id.applies_to_model",
        store=True,
        index=True,
    )
    domain = fields.Text(
        related="domain_id.domain",
        readonly=True,
    )
    service_template_id = fields.Many2one(
        "riverflow.service",
        string="Service Template",
        required=True,
        domain=[("is_this_a_template", "=", True)],
        help="Template that will be copied to create the auto-added service",
    )
    template_relative_timing = fields.Char(
        related="service_template_id.relative_timing_formatted",
        string="Template Timing",
        store=True,
        readonly=True,
    )
    template_daily_order = fields.Integer(
        related="service_template_id.daily_prio",
        string="Priority",
        help="Sort order for services that have the same deadline",
        store=True,
        readonly=True,
    )

    @api.depends("service_template_id.name")
    def _compute_name(self):
        for record in self:
            if record.service_template_id:
                record.name = f"Auto-add: {record.service_template_id.name}"
            else:
                record.name = "New Auto Add Service"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env.registry.clear_cache()
        return records

    def write(self, vals):
        res = super().write(vals)
        self.env.registry.clear_cache()
        return res

    def unlink(self):
        res = super().unlink()
        self.env.registry.clear_cache()
        return res

    @api.model
    @tools.ormcache("model_name")
    def _get_active_rule_specs(self, model_name):
        """Return cached tuple of ``(rule_id, rule_name, template_id, domain_str)``
        for active auto-add rules on ``model_name`` in ``_order`` order.

        Invalidated on create/write/unlink of ``riverflow.auto.add.service`` and
        ``riverflow.named.domain``.
        """
        rules = (
            self.sudo()
            .with_context(active_test=True)
            .search_fetch(
                [("applies_to_model", "=", model_name)],
                ["name", "service_template_id", "domain_id"],
            )
        )
        if not rules:
            return ()
        rules.mapped("domain_id").fetch(["domain"])
        return tuple(
            (r.id, r.name, r.service_template_id.id, r.domain_id.domain)
            for r in rules
        )

    @api.model
    def _eval_context(self):
        return {
            "user": self.env.user.with_context({}),
            "time": tools.safe_eval.time,
            "datetime": tools.safe_eval.datetime,
            "company_ids": self.env.companies.ids,
            "company_id": self.env.company.id,
            "ref": self.env.ref,
        }

    def _filter_auto_add_candidates(self, new_services, model):
        """Hook for filtering auto-add candidates before dedup.

        Called between candidate building and dedup. Override in inheriting
        modules to add filtering logic (e.g. credential plan-item check).
        """
        return new_services

    @staticmethod
    def _compile_simple_leaf(model_fields, leaf):
        """Compile a simple stored scalar/Many2one domain leaf into a Python predicate.

        Returns a callable ``predicate(record) -> bool``, or ``None`` if the leaf
        should be left to SQL (relational dotted paths, unstored computes,
        display_name string searches, NULL-ambiguous operators, etc.).
        """
        field_name, op, value = leaf
        if leaf in ((1, "=", 1), [1, "=", 1]):
            return lambda _rec: True
        if leaf in ((0, "=", 1), [0, "=", 1]):
            return lambda _rec: False
        if not isinstance(field_name, str) or "." in field_name:
            return None
        field = model_fields.get(field_name)
        if not field or not field.store or field.search:
            return None

        ftype = field.type
        if ftype == "boolean":
            if op == "=" and (isinstance(value, bool) or value is None):
                target = bool(value)
                return lambda rec, f=field_name, t=target: bool(rec[f]) is t
            if op == "!=" and (isinstance(value, bool) or value is None):
                target = bool(value)
                return lambda rec, f=field_name, t=target: bool(rec[f]) is not t
            return None

        if ftype == "many2one":
            if op in ("=", "!="):
                if value is False or value is None:
                    if op == "=":
                        return lambda rec, f=field_name: not rec[f].id
                    return lambda rec, f=field_name: bool(rec[f].id)
                if isinstance(value, int) and not isinstance(value, bool):
                    if op == "=":
                        return lambda rec, f=field_name, v=value: bool(rec[f].id) and rec[f].id == v
                    return lambda rec, f=field_name, v=value: (not rec[f].id) or rec[f].id != v
                return None
            if op == "in" and isinstance(value, (list, tuple, set)):
                ids = set()
                allow_false = False
                for item in value:
                    if item is False or item is None:
                        allow_false = True
                    elif isinstance(item, int) and not isinstance(item, bool):
                        ids.add(item)
                    else:
                        return None
                if allow_false:
                    return lambda rec, f=field_name, s=ids: (not rec[f].id) or (rec[f].id in s)
                return lambda rec, f=field_name, s=ids: bool(rec[f].id) and (rec[f].id in s)
            return None

        if ftype in ("char", "selection"):
            if op == "=" and isinstance(value, str) and value:
                return lambda rec, f=field_name, v=value: rec[f] == v
            if op == "in" and isinstance(value, (list, tuple, set)) and value:
                if all(isinstance(v, str) and v for v in value):
                    val_set = set(value)
                    return lambda rec, f=field_name, s=val_set: rec[f] in s
            return None

        if ftype in ("date", "datetime"):
            if op in ("=", "!=") and (value is False or value is None):
                if op == "=":
                    return lambda rec, f=field_name: not rec[f]
                return lambda rec, f=field_name: bool(rec[f])
            if op in ("=", "<", "<=", ">", ">=") and value:
                try:
                    target = (
                        fields.Date.to_date(value)
                        if ftype == "date"
                        else fields.Datetime.to_datetime(value)
                    )
                except Exception:
                    return None
                if target is None:
                    return None
                if op == "=":
                    return lambda rec, f=field_name, t=target: bool(rec[f]) and rec[f] == t
                if op == "<":
                    return lambda rec, f=field_name, t=target: bool(rec[f]) and rec[f] < t
                if op == "<=":
                    return lambda rec, f=field_name, t=target: bool(rec[f]) and rec[f] <= t
                if op == ">":
                    return lambda rec, f=field_name, t=target: bool(rec[f]) and rec[f] > t
                if op == ">=":
                    return lambda rec, f=field_name, t=target: bool(rec[f]) and rec[f] >= t
            return None

        return None

    @classmethod
    def _compile_leaf(cls, env, model_name, leaf):
        """Compile a domain leaf into ``predicate(record) -> bool``, or ``None``.

        Handles direct stored fields via ``_compile_simple_leaf`` as well as
        dotted paths where every intermediate hop is a stored ``Many2one``
        (matching Odoo 19's ``m2o any sub_domain`` semantics: an empty Many2one
        hop evaluates to ``False``).
        """
        if leaf in ((1, "=", 1), [1, "=", 1]):
            return lambda _rec: True
        if leaf in ((0, "=", 1), [0, "=", 1]):
            return lambda _rec: False
        if not isinstance(leaf, (tuple, list)) or len(leaf) != 3:
            return None
        field_expr, op, value = leaf
        if not isinstance(field_expr, str):
            return None
        Model = env[model_name]
        if "." not in field_expr:
            return cls._compile_simple_leaf(Model._fields, leaf)

        parts = field_expr.split(".")
        hop_fields = []
        cur_model = Model
        for hop in parts[:-1]:
            field = cur_model._fields.get(hop)
            if not field or not field.store or field.search or field.type != "many2one":
                return None
            hop_fields.append(hop)
            cur_model = env[field.comodel_name]

        final_pred = cls._compile_simple_leaf(cur_model._fields, (parts[-1], op, value))
        if final_pred is None:
            return None

        hops = tuple(hop_fields)
        if len(hops) == 1:
            hop0 = hops[0]

            def _pred_one_hop(rec, h=hop0, fp=final_pred):
                rel = rec[h]
                return bool(rel.id) and fp(rel)

            return _pred_one_hop

        def _pred_multi_hop(rec, hs=hops, fp=final_pred):
            cur = rec
            for h in hs:
                cur = cur[h]
                if not cur.id:
                    return False
            return fp(cur)

        return _pred_multi_hop

    @classmethod
    def _compile_tokens(cls, env, model_name, tokens):
        """Compile normalized prefix domain tokens into a tri-state evaluator.

        Returns ``(eval_fn, mentions_active)`` where ``eval_fn(record)`` returns:
        - ``True``  — record definitely matches (no SQL needed)
        - ``False`` — record definitely does not match (no SQL needed)
        - ``None``  — unresolved (e.g. ``any`` on One2many or unstored field),
                      so the caller falls back to SQL for this record only.

        Uses Kleene three-valued logic for ``&``, ``|``, and ``!`` so known
        branches short-circuit unresolved siblings (e.g. ``True | UNKNOWN`` is
        ``True`` and ``False & UNKNOWN`` is ``False``).
        """
        mentions_active = any(
            isinstance(t, (tuple, list)) and len(t) == 3 and t[0] == "active"
            for t in tokens
        )
        n = len(tokens)
        if n == 0:
            return (lambda _rec: True), mentions_active

        def _unknown(_rec):
            return None

        def _make_and(left, right):
            def _eval_and(rec):
                lv = left(rec)
                if lv is False:
                    return False
                rv = right(rec)
                if rv is False:
                    return False
                if lv is True and rv is True:
                    return True
                return None

            return _eval_and

        def _make_or(left, right):
            def _eval_or(rec):
                lv = left(rec)
                if lv is True:
                    return True
                rv = right(rec)
                if rv is True:
                    return True
                if lv is False and rv is False:
                    return False
                return None

            return _eval_or

        def _make_not(inner):
            def _eval_not(rec):
                val = inner(rec)
                return None if val is None else (not val)

            return _eval_not

        def _parse(idx):
            if idx >= n:
                return _unknown, n
            tok = tokens[idx]
            if tok == "&":
                left, next_idx = _parse(idx + 1)
                right, end_idx = _parse(next_idx)
                return _make_and(left, right), end_idx
            if tok == "|":
                left, next_idx = _parse(idx + 1)
                right, end_idx = _parse(next_idx)
                return _make_or(left, right), end_idx
            if tok == "!":
                inner, end_idx = _parse(idx + 1)
                return _make_not(inner), end_idx
            pred = cls._compile_leaf(env, model_name, tok)
            return (pred if pred is not None else _unknown), idx + 1

        exprs = []
        idx = 0
        while idx < n:
            expr, idx = _parse(idx)
            exprs.append(expr)

        combined = exprs[0]
        for extra in exprs[1:]:
            combined = _make_and(combined, extra)
        return combined, mentions_active

    @api.model
    @tools.ormcache("model_name", "domain_str", "today_key")
    def _compile_cached_domain(self, model_name, domain_str, today_key):
        """Parse and compile a context-independent domain string once per day.

        Returns ``(tokens_tuple, eval_fn, mentions_active)``. None of the
        returned objects capture ``self``, ``env``, or any recordset.
        """
        domain = Domain(safe_eval(domain_str, self._eval_context()))
        tokens = tuple(domain)
        eval_fn, mentions_active = self._compile_tokens(self.env, model_name, tokens)
        return tokens, eval_fn, mentions_active

    @api.model
    def _get_compiled_domain(self, model_name, domain_str, rule_name, eval_context=None):
        """Return ``(tokens, eval_fn, mentions_active)`` using ormcache when safe."""
        cache_scope = _domain_cache_scope(domain_str)
        try:
            if cache_scope is not None:
                today_key = (
                    tools.safe_eval.datetime.date.today().isoformat()
                    if cache_scope == "day"
                    else ""
                )
                return self._compile_cached_domain(model_name, domain_str, today_key)
            ctx = eval_context if eval_context is not None else self._eval_context()
            domain = Domain(safe_eval(domain_str, ctx))
            tokens = tuple(domain)
            eval_fn, mentions_active = self._compile_tokens(self.env, model_name, tokens)
            return tokens, eval_fn, mentions_active
        except Exception as e:
            raise ValidationError(f"Error evaluating domain for rule {rule_name}: {e}")

    def _eval_compiled_domain(self, model_name, subjects_sudo, tokens, eval_fn, mentions_active):
        """Evaluate a compiled domain against ``subjects_sudo`` with SQL fallback."""
        Model = self.env[model_name].sudo()
        candidates = subjects_sudo
        if (
            not mentions_active
            and "active" in Model._fields
            and self.env.context.get("active_test", True)
        ):
            candidates = candidates.filtered(lambda rec: bool(rec["active"]))
            if not candidates:
                return set()

        matched = set()
        unknown_ids = []
        for rec in candidates:
            verdict = eval_fn(rec)
            if verdict is True:
                matched.add(rec.id)
            elif verdict is None:
                unknown_ids.append(rec.id)

        if unknown_ids:
            matched.update(Model.search(list(tokens) + [("id", "in", unknown_ids)]).ids)
        return matched

    def _match_subjects_for_domain(self, model_name, subjects_sudo, domain):
        """Return set of subject IDs matching ``domain`` on ``model_name``.

        Evaluates compilable boolean expressions (``&``, ``|``, ``!``, stored
        fields, and stored ``Many2one`` dotted paths) in Python from the ORM
        cache first, falling back to a single SQL search only for records whose
        match remains unresolved (e.g. ``any`` on One2many or unstored fields).
        """
        tokens = tuple(domain if isinstance(domain, Domain) else Domain(domain))
        eval_fn, mentions_active = self._compile_tokens(self.env, model_name, tokens)
        return self._eval_compiled_domain(
            model_name, subjects_sudo, tokens, eval_fn, mentions_active
        )

    @api.model
    def auto_add_services(self, subjects):
        if subjects and isinstance(subjects[0].id, api.NewId):
            """Because of the fake id in form view, we need to return
            todo: review if we can use .add() and .new() on the many2one fields in the sync below to also make this work in form view
            """
            return

        """Check rules and add services to matching records."""
        if not subjects:
            return

        model = subjects[0]._name

        """
        TODO: also make this a log_entry.applicable_auto_add_service_ids field, so that log entry services_ids can take 
        a  dependency on applicable_auto_add_service_ids.domain to make this more responsive
        """
        # Cached active rule specs (always queried with active_test=True inside
        # _get_active_rule_specs, immune to active_test=False ORM context leaks).
        rule_specs = self._get_active_rule_specs(model)
        if not rule_specs:
            return

        # Prefetch subjects once as sudo for cached predicate checks
        subjects_sudo = self.env[model].sudo().browse(subjects.ids)

        # Deduplicate rule domains (many rules share identical domain strings,
        # e.g. 27 log-entry rules share ~10 distinct domains) and reuse cached
        # compiled evaluators across calls.
        eval_context = None
        domain_matching_ids = {}
        for _rule_id, rule_name, _template_id, domain_str in rule_specs:
            if domain_str in domain_matching_ids:
                continue
            if eval_context is None and _domain_cache_scope(domain_str) is None:
                eval_context = self._eval_context()
            tokens, eval_fn, mentions_active = self._get_compiled_domain(
                model, domain_str, rule_name, eval_context=eval_context
            )
            domain_matching_ids[domain_str] = self._eval_compiled_domain(
                model, subjects_sudo, tokens, eval_fn, mentions_active
            )

        new_services = []
        for sid in sorted(subjects.ids):
            for rule_id, _rule_name, template_id, domain_str in rule_specs:
                if sid in domain_matching_ids[domain_str]:
                    new_services.append(
                        {
                            "res_id": sid,
                            "res_model": model,
                            "created_by_auto_add_service_id": rule_id,
                            "template_id": template_id,
                        }
                    )

        if not new_services:
            return

        # Hook for filtering candidates before dedup (e.g. credential plan-item check)
        new_services = self._filter_auto_add_candidates(new_services, model)
        if not new_services:
            return

        # Get existing auto-added services to avoid duplicates.
        # Dedup key is (rule_id, res_model, res_id, context_ref) so the same rule
        # can create multiple services for different occasions (e.g. initial vs
        # renewal credentials). Candidates are grouped by THEIR res_model because
        # a filter hook may have redirected them to a different subject than the
        # trigger model (e.g. credential-subject rules anchor the service on the
        # credential's holder) — searching only the trigger model would let
        # redirected candidates escape dedup on every re-evaluation.
        # context_ref defaults to False for backward compatibility with rules that don't use it.
        candidate_ids_by_model = {}
        for ns in new_services:
            candidate_ids_by_model.setdefault(ns["res_model"], set()).add(ns["res_id"])

        # On a workflow that enforces single-open, a CLOSED service (end state,
        # or archived) never counts as "already handled": the presence side of
        # that invariant says an in-scope subject always holds one open
        # service, so a Done task for the current occasion must not block a
        # fresh monitoring task. Without this, filing the passport already on
        # file through the Renew Passport task closed it and left the employee
        # with no task at all (10-Sep-2026). Only open services block here, and
        # _filter_single_open below already dedups on open-ness. Workflows
        # without single-open keep the full dedup: a hand-in service keyed on
        # a specific card must not return when its lifecycle state is
        # re-entered.
        Service = self.with_context(active_test=False).env["riverflow.service"]
        dedup_fields = [
            "workflow_id",
            "is_open",
            "created_by_auto_add_service_id",
            "res_model",
            "res_id",
            "auto_add_context_ref",
        ]
        current_service_keys = set()
        for candidate_model, candidate_ids in candidate_ids_by_model.items():
            existing = Service.search_fetch(
                [
                    ("res_id", "in", list(candidate_ids)),
                    ("res_model", "=", candidate_model),
                    ("created_by_auto_add_service_id", "!=", False),
                    # A service a compute retired is not a handled occasion.
                    ("to_be_deleted", "=", False),
                ],
                dedup_fields,
            )
            for s in existing:
                if s.workflow_id.enforce_single_open and not s.is_open:
                    continue
                current_service_keys.add(
                    (
                        s.created_by_auto_add_service_id.id,
                        s.res_model,
                        s.res_id,
                        s.auto_add_context_ref or False,
                    )
                )

        # Services to create (candidates without an existing service for their key)
        # Only create services that don't already exist - no deactivation or reactivation
        to_create = [
            ns
            for ns in new_services
            if (
                ns["created_by_auto_add_service_id"],
                ns["res_model"],
                ns["res_id"],
                ns.get("auto_add_context_ref") or False,
            )
            not in current_service_keys
        ]
        if not to_create:
            return

        # Single-open guard: for workflows that enforce one open service per
        # subject, drop any candidate whose subject already has an open service
        # for that workflow, and collapse duplicate candidates within this batch.
        # This is the application layer of the invariant; a partial-unique index
        # on enforcing workflows is the structural backstop against races.
        to_create = self._filter_single_open(to_create)
        if not to_create:
            return

        # A clean context: the services are made with this rule's defaults only
        # (radar pipeline applicants plan, decision 87). The auto-add often runs
        # inside the save of a step screen, whose context carries the open
        # service's own values as default_* keys (riverflow.transition.mixin
        # copies every field the wizard declares). A new service took every such
        # value its template clone does not set, and a value given at create
        # never runs the compute: on 7-Oct-2026 the next work permit task got the
        # due date of the task whose step uploaded the new permit (radar service
        # 37725), two years too early.
        Service = self.env["riverflow.service"].with_context(clean_context(self.env.context))
        specs = [
            (service_vals["template_id"], self._get_service_creation_context(service_vals), False)
            for service_vals in to_create
        ]
        Service._create_services_from_templates_batch(specs)

    def _filter_single_open(self, to_create):
        """Drop candidates that would create a second OPEN service for a
        subject on a workflow that enforces single-open, and collapse duplicate
        candidates within this batch (same workflow + subject).

        Keyed on workflow open-ness (riverflow.service.is_open), not the
        occasion ref, so a renewal cycle never stacks a second service on an
        already-open one, and a manually-created open service equally blocks
        auto-creation. Non-enforcing workflows are returned unchanged.

        Like the dedup above, existing open services are looked up per
        candidate res_model (not per trigger model) so redirected candidates
        are checked against their actual subject.
        """
        if not to_create:
            return to_create
        Service = self.env["riverflow.service"]
        template_ids = {c["template_id"] for c in to_create}
        templates = Service.browse(template_ids)
        templates.fetch(["workflow_id"])
        workflow_by_template = {t.id: t.workflow_id for t in templates}
        enforcing = {
            wf.id
            for wf in workflow_by_template.values()
            if wf and wf.enforce_single_open
        }
        if not enforcing:
            return to_create

        candidate_ids_by_model = {}
        for c in to_create:
            candidate_ids_by_model.setdefault(c["res_model"], set()).add(c["res_id"])

        open_existing = set()
        for candidate_model, candidate_ids in candidate_ids_by_model.items():
            for s in Service.with_context(active_test=False).search_fetch(
                [
                    ("res_id", "in", list(candidate_ids)),
                    ("res_model", "=", candidate_model),
                    ("workflow_id", "in", list(enforcing)),
                    ("is_open", "=", True),
                ],
                ["workflow_id", "res_model", "res_id"],
            ):
                open_existing.add((s.workflow_id.id, s.res_model, s.res_id))

        result = []
        seen = set()
        for c in to_create:
            wf = workflow_by_template.get(c["template_id"])
            if wf and wf.id in enforcing:
                key = (wf.id, c["res_model"], c["res_id"])
                if key in open_existing or key in seen:
                    continue
                seen.add(key)
            result.append(c)
        return result

    def _get_service_creation_context(self, service_vals):
        """Build context dict for creating a service from auto-add vals.

        Override in inheriting modules to inject additional default fields
        (e.g. credential_plan_item_id in rivercreds).
        """
        return {
            "default_res_id": service_vals["res_id"],
            "default_res_model": service_vals["res_model"],
            "default_created_by_auto_add_service_id": service_vals["created_by_auto_add_service_id"],
            "default_auto_add_context_ref": service_vals.get("auto_add_context_ref"),
        }
