"""Recall check: no requirement sentence may silently vanish.

Entailment audits the atoms that exist; nothing upstream notices a condition
the compiler simply dropped. This check is the deterministic complement:
sentence-split the eligibility text, flag sentences that look like hard
requirements, and require each one to intersect the span of at least one
grounded atom. Uncovered requirement sentences are auto-parked as
`unsupported` -- fail-open, counted, and visible to review -- so a dropped
condition degrades the verdict to NEEDS_INFO instead of silently widening
eligibility.
"""

import re

from rules.render import atoms

_SENTENCE_SPLIT = re.compile(r"(?<=[.;])\s+|\n+")

# A sentence is treated as a hard requirement if it carries any of these.
_REQUIREMENT = re.compile(
    r"\b(should|must|shall|eligible|not exceed|only|required|applicant|"
    r"beneficiary|criteria)\b",
    re.IGNORECASE,
)


def requirement_sentences(eligibility: str):
    """Yield (start, end, text) for requirement-bearing sentences."""
    pos = 0
    for chunk in _SENTENCE_SPLIT.split(eligibility):
        if not chunk:
            continue
        start = eligibility.find(chunk, pos)
        if start < 0:
            continue
        pos = start + len(chunk)
        text = chunk.strip()
        if len(text) >= 20 and _REQUIREMENT.search(text):
            yield start, start + len(chunk), text


def enforce_coverage(tree, eligibility: str):
    """Auto-park uncovered requirement sentences. Returns how many were added.

    Mutates the tree: if additions are needed and the root is not already a
    conjunction, it is wrapped in one -- an extra requirement can only narrow
    eligibility, so AND is the only sound combinator here.
    """
    covered = []
    for atom in atoms(tree):
        if atom.get("source_field") == "eligibility" and atom.get("span"):
            covered.append(tuple(atom["span"]))

    missing = []
    for start, end, text in requirement_sentences(eligibility):
        hit = any(a < end and b > start for a, b in covered)
        if not hit:
            missing.append({
                "unsupported": text,
                "source_field": "eligibility",
                "span": [start, end],
                "auto_parked": True,
            })

    if missing:
        if "all" in tree:
            tree["all"].extend(missing)
        else:
            inner = dict(tree)
            tree.clear()
            tree["all"] = [inner] + missing
    return len(missing)
