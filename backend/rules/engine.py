"""Rule evaluation, verdicts, and the needs-info frontier.

evaluate() walks a validated tree against a user profile and returns a Result
carrying three things:

  verdict   -- ELIGIBLE / INELIGIBLE / NEEDS_INFO, from the root Tri value
  trace     -- the tree annotated with each node's Tri value, so the
               explanation layer can say *why* without ever asking a model
  residual  -- the tree simplified under everything we know, containing only
               the still-unknown atoms; unlock_sets() turns it into the
               minimal attribute sets that could flip the verdict to eligible

The residual is the load-bearing idea: "close match, upload an income
certificate" is not a heuristic bolted on top -- it is the simplified rule
tree itself, so the prompt to the user is correct by construction.

Profiles are plain dicts: {attribute: value}. A missing key means UNKNOWN.
`documents` is an optional set of held document-type tokens.
"""

from itertools import product as _product

from . import attributes as A
from .tristate import Tri, from_bool, tri_and, tri_not, tri_or

ELIGIBLE = "eligible"
INELIGIBLE = "ineligible"
NEEDS_INFO = "needs_info"

_VERDICT_BY_TRI = {Tri.TRUE: ELIGIBLE, Tri.FALSE: INELIGIBLE, Tri.UNKNOWN: NEEDS_INFO}

# Cap on DNF expansion in unlock_sets. Trees are depth<=3 with ~5 atoms in
# practice; the cap is a guard against pathological compiler output, not a
# tuning parameter.
_MAX_UNLOCK_SETS = 64


class Result:
    __slots__ = ("value", "verdict", "trace", "residual")

    def __init__(self, value, trace, residual):
        self.value = value
        self.verdict = _VERDICT_BY_TRI[value]
        self.trace = trace
        self.residual = residual

    def failing_atoms(self):
        """Atoms that evaluated FALSE under a failing conjunction -- the
        explanation for an INELIGIBLE verdict."""
        out = []
        _collect_failures(self.trace, out, negated=False)
        return out

    def unknown_attributes(self):
        """Attributes whose values could still change the outcome."""
        attrs = set()
        _collect_attrs(self.residual, attrs)
        return attrs

    def unlock_sets(self):
        """Minimal sets of attributes that, if resolved favourably, make the
        scheme ELIGIBLE. Each set maps to 'documents to ask for'."""
        if self.residual is None:
            return []
        sets_ = _dnf_attr_sets(self.residual)
        # keep only minimal sets (drop supersets)
        minimal = []
        for s in sorted(sets_, key=len):
            if not any(m <= s for m in minimal):
                minimal.append(s)
        return minimal


def evaluate(node, profile, documents=None) -> Result:
    documents = documents or set()
    value, trace, residual = _eval(node, profile, documents)
    return Result(value, trace, residual)


# --- evaluation -------------------------------------------------------------

def _eval(node, profile, documents):
    """Returns (Tri, trace_node, residual_node_or_None)."""
    if "all" in node or "any" in node:
        key = "all" if "all" in node else "any"
        parts = [_eval(c, profile, documents) for c in node[key]]
        values = [p[0] for p in parts]
        value = tri_and(values) if key == "all" else tri_or(values)
        trace = {key: [p[1] for p in parts], "_value": value.value}
        residual = None
        if value is Tri.UNKNOWN:
            # keep only children that can still influence the outcome
            keep = [p[2] for p in parts if p[0] is Tri.UNKNOWN and p[2] is not None]
            residual = keep[0] if len(keep) == 1 else {key: keep}
        return value, trace, residual

    if "not" in node:
        value, trace, residual = _eval(node["not"], profile, documents)
        out = tri_not(value)
        res = {"not": residual} if out is Tri.UNKNOWN and residual is not None else None
        return out, {"not": trace, "_value": out.value}, res

    if "at_least" in node:
        k = node["at_least"]
        parts = [_eval(c, profile, documents) for c in node["of"]]
        values = [p[0] for p in parts]
        true_n = sum(1 for v in values if v is Tri.TRUE)
        open_n = sum(1 for v in values if v is Tri.UNKNOWN)
        if true_n >= k:
            value = Tri.TRUE
        elif true_n + open_n < k:
            value = Tri.FALSE
        else:
            value = Tri.UNKNOWN
        trace = {"at_least": k, "of": [p[1] for p in parts], "_value": value.value}
        residual = None
        if value is Tri.UNKNOWN:
            keep = [p[2] for p in parts if p[0] is Tri.UNKNOWN and p[2] is not None]
            still_needed = k - true_n
            residual = keep[0] if len(keep) == 1 else {"at_least": still_needed, "of": keep}
        return value, trace, residual

    # atoms
    value = _eval_atom(node, profile, documents)
    trace = dict(node, _value=value.value)
    residual = dict(node) if value is Tri.UNKNOWN else None
    return value, trace, residual


def _eval_atom(node, profile, documents):
    if "unsupported" in node:
        # A clause the compiler could not express. Fail-open by design: it can
        # gate a verdict at NEEDS_INFO but can never assert TRUE or FALSE.
        return Tri.UNKNOWN

    if "requires_document" in node:
        return Tri.TRUE if node["requires_document"] in documents else Tri.UNKNOWN

    attr, op = node["attr"], node["op"]
    if attr not in profile:
        return Tri.UNKNOWN
    actual = profile[attr]

    value = node.get("value")
    if isinstance(value, dict) and "var" in value:
        if value["var"] not in profile:
            return Tri.UNKNOWN
        value = profile[value["var"]]

    spec = A.ATTRIBUTES[attr]
    if spec["type"] == A.ORDERED and op in ("lte", "gte", "between"):
        actual_key = A.rank(attr, actual)
        if op == "between":
            value = [A.rank(attr, value[0]), A.rank(attr, value[1])]
        else:
            value = A.rank(attr, value)
        actual = actual_key

    if op == "eq":
        return from_bool(actual == value)
    if op == "ne":
        return from_bool(actual != value)
    if op == "in":
        return from_bool(actual in value)
    if op == "not_in":
        return from_bool(actual not in value)
    if op == "lte":
        return from_bool(actual <= value)
    if op == "gte":
        return from_bool(actual >= value)
    if op == "between":
        return from_bool(value[0] <= actual <= value[1])
    if op == "contains":
        return from_bool(value in set(actual))
    if op == "exists":
        return from_bool(len(actual) > 0)
    raise AssertionError(f"unreachable op {op!r} (validator should have rejected it)")


# --- explanations -----------------------------------------------------------

def _collect_failures(trace, out, negated):
    value = trace.get("_value")
    if "all" in trace or "any" in trace:
        key = "all" if "all" in trace else "any"
        # under negation, AND/OR flip roles for what counts as a failure
        failing = "false" if not negated else "true"
        if value == ("false" if not negated else "true"):
            for child in trace[key]:
                if child.get("_value") == failing:
                    _collect_failures(child, out, negated)
        return
    if "not" in trace:
        _collect_failures(trace["not"], out, not negated)
        return
    if "of" in trace:
        for child in trace["of"]:
            if child.get("_value") == ("false" if not negated else "true"):
                _collect_failures(child, out, negated)
        return
    if trace.get("_value") == ("false" if not negated else "true"):
        out.append({k: v for k, v in trace.items() if k != "_value"})


def _collect_attrs(residual, attrs):
    if residual is None:
        return
    for key in ("all", "any", "of"):
        if key in residual:
            for child in residual[key]:
                _collect_attrs(child, attrs)
            return
    if "not" in residual:
        _collect_attrs(residual["not"], attrs)
        return
    if "attr" in residual:
        attrs.add(residual["attr"])
    elif "requires_document" in residual:
        attrs.add(f"document:{residual['requires_document']}")
    elif "unsupported" in residual:
        attrs.add("unsupported")


def _dnf_attr_sets(residual):
    """Expand the residual into attribute sets, one per way of satisfying it.

    unsupported atoms are excluded from unlock sets: no user action resolves
    them, so advertising them as 'upload X to qualify' would be dishonest.
    """
    if residual is None:
        return [frozenset()]
    if "all" in residual:
        combos = [frozenset()]
        for child in residual["all"]:
            child_sets = _dnf_attr_sets(child)
            combos = [a | b for a, b in _product(combos, child_sets)][:_MAX_UNLOCK_SETS]
        return combos
    if "any" in residual:
        out = []
        for child in residual["any"]:
            out.extend(_dnf_attr_sets(child))
        return out[:_MAX_UNLOCK_SETS]
    if "of" in residual:
        # choose any k of the open children
        from itertools import combinations
        k = residual["at_least"]
        out = []
        for combo in combinations(residual["of"], k):
            combos = [frozenset()]
            for child in combo:
                combos = [a | b for a, b in _product(combos, _dnf_attr_sets(child))]
            out.extend(combos)
            if len(out) >= _MAX_UNLOCK_SETS:
                break
        return out[:_MAX_UNLOCK_SETS]
    if "not" in residual:
        sets_ = set()
        _collect_attrs(residual, sets_)
        sets_.discard("unsupported")
        return [frozenset(sets_)] if sets_ else [frozenset()]
    if "attr" in residual:
        return [frozenset([residual["attr"]])]
    if "requires_document" in residual:
        return [frozenset([f"document:{residual['requires_document']}"])]
    if "unsupported" in residual:
        return [frozenset()]
    return [frozenset()]
