"""Deterministic grounding checks: the wall between the model and the data.

The compiler's output contract requires every atom to carry a verbatim
`quote`. These checks:

  1. locate the quote in the scheme's normalised text (whitespace-tolerant),
     assigning the span ourselves -- a quote that cannot be found means the
     atom was fabricated, and the whole tree is rejected;
  2. reconcile numeric thresholds against what the deterministic extractors
     can find in the quote itself -- an income of 250000 whose quote contains
     no such amount is a hallucinated threshold.

Nothing here calls a model. A tree that passes grounding may still be wrong
(that is what entailment is for); a tree that fails grounding is wrong for
sure.
"""

import re

from pipeline.extract.money import find_amounts
from rules.render import atoms

# Fields an eligibility quote may legitimately come from, in search order.
QUOTE_FIELDS = ("eligibility", "details", "documents", "benefits")

# Attributes whose values are rupee amounts (checked via the money extractor,
# which understands lakh/crore) vs. plain integers (checked as digits).
RUPEE_ATTRS = {"annual_income"}
INTEGER_ATTRS = {"age", "disability_pct", "land_holding_acres"}


class GroundingFailure(Exception):
    def __init__(self, kind, atom, detail):
        self.kind = kind
        self.atom = atom
        super().__init__(f"{kind}: {detail}")


def _find_quote(quote: str, text: str):
    """Whitespace-tolerant search; returns (start, end) or None."""
    tokens = quote.split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    match = re.search(pattern, text, re.IGNORECASE)
    return (match.start(), match.end()) if match else None


def _numbers_in(quote: str):
    """Every integer readable from the quote, including lakh/crore forms."""
    values = {v for v, _, _, _ in find_amounts(quote)}
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", quote):
        raw = m.group(0).replace(",", "")
        try:
            values.add(int(float(raw)))
        except ValueError:
            pass
    return values


def ground_tree(tree, normalized: dict):
    """Locate every atom's quote and reconcile thresholds, in place.

    Returns the number of grounded atoms; raises GroundingFailure on the
    first atom that cannot be tied to the source text.
    """
    grounded = 0
    for atom in atoms(tree):
        if "unsupported" in atom:
            # The escape hatch still needs to quote the clause it gave up on.
            quote = atom["unsupported"]
        else:
            quote = atom.get("quote")
        if not quote or not isinstance(quote, str):
            raise GroundingFailure("missing_quote", atom, "atom carries no quote")

        located = None
        for field in QUOTE_FIELDS:
            span = _find_quote(quote, normalized.get(field, ""))
            if span:
                located = (field, span)
                break
        if not located:
            raise GroundingFailure(
                "quote_not_found", atom, f"quote not in source: {quote[:80]!r}"
            )
        atom["source_field"], atom["span"] = located[0], list(located[1])

        # Threshold reconciliation for numeric atoms.
        attr = atom.get("attr")
        if attr in RUPEE_ATTRS | INTEGER_ATTRS:
            wanted = atom.get("value")
            wanted = wanted if isinstance(wanted, list) else [wanted]
            present = _numbers_in(quote)
            for w in wanted:
                if isinstance(w, dict):  # {"var": ...} has no literal to check
                    continue
                if int(w) not in present:
                    raise GroundingFailure(
                        "threshold_unsourced", atom,
                        f"{attr}={w} not present in quote {quote[:60]!r}",
                    )
        grounded += 1
    return grounded
