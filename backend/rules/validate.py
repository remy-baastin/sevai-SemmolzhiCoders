"""Structural validation of rule trees.

Every compiled tree passes through here before it is stored, and again when
loaded. The compiler is a language model; this validator is the reason its
mistakes are containable. An invalid tree is rejected wholesale -- there is no
"best effort" evaluation of a malformed rule, because a rule that half-parses
can silently mean something different from what the source prose says.

Grammar (a deliberately reviewable subset of full JsonLogic-style DSLs):

    node  := {"all": [node+]} | {"any": [node+]} | {"not": node}
           | {"at_least": int, "of": [node+]}
           | atom
    atom  := {"attr": name, "op": op, "value": v, "span"?: [a,b], "note"?: str}
           | {"requires_document": doc_type, "span"?: [a,b]}
           | {"unsupported": text, "span"?: [a,b]}
    value := literal | {"var": attribute_name}      # attribute-to-attribute
"""

from . import attributes as A

OPS_BY_TYPE = {
    A.CATEGORICAL: {"eq", "ne", "in", "not_in"},
    A.ORDERED: {"eq", "ne", "in", "not_in", "lte", "gte", "between"},
    A.NUMERIC: {"eq", "ne", "lte", "gte", "between"},
    A.BOOLEAN: {"eq"},
    A.SET: {"contains", "exists"},
}

COMPOSITES = ("all", "any", "not", "at_least")


class RuleValidationError(ValueError):
    def __init__(self, path, message):
        self.path = path
        super().__init__(f"at {path or '<root>'}: {message}")


def validate(node, path=""):
    """Raise RuleValidationError on the first structural problem."""
    if not isinstance(node, dict):
        raise RuleValidationError(path, f"node must be an object, got {type(node).__name__}")

    if "all" in node or "any" in node:
        key = "all" if "all" in node else "any"
        children = node[key]
        if not isinstance(children, list) or not children:
            raise RuleValidationError(path, f"'{key}' needs a non-empty list")
        for i, child in enumerate(children):
            validate(child, f"{path}/{key}[{i}]")
        return

    if "not" in node:
        validate(node["not"], f"{path}/not")
        return

    if "at_least" in node:
        k, of = node.get("at_least"), node.get("of")
        if not isinstance(k, int) or k < 1:
            raise RuleValidationError(path, "'at_least' must be a positive integer")
        if not isinstance(of, list) or len(of) < k:
            raise RuleValidationError(path, "'of' must list at least k nodes")
        for i, child in enumerate(of):
            validate(child, f"{path}/of[{i}]")
        return

    if "requires_document" in node:
        if not isinstance(node["requires_document"], str) or not node["requires_document"]:
            raise RuleValidationError(path, "'requires_document' must name a document type")
        return

    if "unsupported" in node:
        # The escape hatch is legal but must carry the source text it failed
        # to compile, so review can burn these down.
        if not isinstance(node["unsupported"], str) or not node["unsupported"].strip():
            raise RuleValidationError(path, "'unsupported' must carry the source clause text")
        return

    # Plain attribute atom.
    attr, op = node.get("attr"), node.get("op")
    if attr not in A.ATTRIBUTES:
        raise RuleValidationError(path, f"unknown attribute {attr!r}")
    spec = A.ATTRIBUTES[attr]
    if op not in OPS_BY_TYPE[spec["type"]]:
        raise RuleValidationError(path, f"op {op!r} not valid for {spec['type']} attribute {attr!r}")

    value = node.get("value")
    if isinstance(value, dict) and "var" in value:
        other = value["var"]
        if other not in A.ATTRIBUTES:
            raise RuleValidationError(path, f"var references unknown attribute {other!r}")
        if A.ATTRIBUTES[other]["type"] != spec["type"]:
            raise RuleValidationError(path, f"var {other!r} type differs from {attr!r}")
        return

    if op == "between":
        ok = (isinstance(value, list) and len(value) == 2
              and all(_scalar_ok(spec, v) for v in value))
        if not ok:
            raise RuleValidationError(path, "'between' takes [low, high] of valid values")
        return
    if op in ("in", "not_in"):
        if not isinstance(value, list) or not value:
            raise RuleValidationError(path, f"{op!r} takes a non-empty list")
        for v in value:
            if not _scalar_ok(spec, v):
                raise RuleValidationError(path, f"value {v!r} invalid for {attr!r}")
        return
    if op == "exists":
        if value is not None:
            raise RuleValidationError(path, "'exists' takes no value")
        return
    if op == "contains":
        if not isinstance(value, str) or not value:
            raise RuleValidationError(path, "'contains' takes a token")
        return
    if not _scalar_ok(spec, value):
        raise RuleValidationError(path, f"value {value!r} invalid for {attr!r}")


def _scalar_ok(spec, value):
    kind = spec["type"]
    if kind in (A.CATEGORICAL, A.ORDERED):
        allowed = spec["values"]
        return isinstance(value, str) and (allowed is None or value in allowed)
    if kind == A.NUMERIC:
        return isinstance(value, (int, float)) and not isinstance(value, bool) \
            and spec["min"] <= value <= spec["max"]
    if kind == A.BOOLEAN:
        return isinstance(value, bool)
    return False
