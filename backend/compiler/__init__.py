"""Offline rule compiler: eligibility prose -> validated rule trees.

The model proposes; deterministic checks dispose. Every atom must carry a
verbatim quote from the source text (we locate the span ourselves -- models
are not trusted with character offsets), every numeric threshold must
reconcile against the deterministic extractors, every tree must pass the
structural validator, and every compiled tree is round-tripped through an
entailment check before it is accepted. What survives is data; what does not
is a review item, never a silent guess.
"""
