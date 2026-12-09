"""Deterministic rendering of rule trees back into English.

Used by the entailment check: the tree is rendered to plain conditions and a
model is asked whether each is stated in the source prose. Rendering must be
deterministic and boring -- any cleverness here would be a second place for
meaning to drift.
"""

from . import attributes as A

_OP_TEXT = {
    "eq": "is", "ne": "is not", "lte": "is at most", "gte": "is at least",
    "in": "is one of", "not_in": "is none of",
}


def render_atom(atom) -> str:
    if "unsupported" in atom:
        return f"(uncompiled condition: \"{atom['unsupported']}\")"
    if "requires_document" in atom:
        return f"the applicant holds a {atom['requires_document'].replace('_', ' ')}"

    attr = atom["attr"].replace("_", " ")
    op, value = atom["op"], atom.get("value")
    if isinstance(value, dict) and "var" in value:
        value = value["var"].replace("_", " ")
    if op == "between":
        return f"the applicant's {attr} is between {value[0]} and {value[1]}"
    if op == "contains":
        return f"the applicant's {attr} includes {value}"
    if op == "exists":
        return f"the applicant has at least one {attr.rstrip('s')}"
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    if isinstance(value, bool):
        value = "yes" if value else "no"
    return f"the applicant's {attr} {_OP_TEXT[op]} {value}"


def render(node, indent=0) -> str:
    pad = "  " * indent
    if "all" in node:
        lines = [f"{pad}ALL of:"]
        lines += [render(c, indent + 1) for c in node["all"]]
        return "\n".join(lines)
    if "any" in node:
        lines = [f"{pad}ANY of:"]
        lines += [render(c, indent + 1) for c in node["any"]]
        return "\n".join(lines)
    if "not" in node:
        return f"{pad}NOT:\n{render(node['not'], indent + 1)}"
    if "at_least" in node:
        lines = [f"{pad}AT LEAST {node['at_least']} of:"]
        lines += [render(c, indent + 1) for c in node["of"]]
        return "\n".join(lines)
    return f"{pad}- {render_atom(node)}"


def atoms(node):
    """Yield every atom in the tree (compiled and unsupported alike)."""
    for key in ("all", "any", "of"):
        if key in node:
            for child in node[key]:
                yield from atoms(child)
            return
    if "not" in node:
        yield from atoms(node["not"])
        return
    yield node
