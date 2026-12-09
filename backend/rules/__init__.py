"""Deterministic eligibility rule engine.

The LLM compiles prose into these rule trees offline; this package evaluates
them online. No model is ever in the decision path: same profile, same rules,
same answer, with a trace explaining every verdict.
"""
