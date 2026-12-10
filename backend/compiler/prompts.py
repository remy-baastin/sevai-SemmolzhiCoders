"""Prompts for the compile call and the entailment check.

Two different framings on purpose: the compiler *generates*, the entailment
checker *audits*. A model re-reading its own generation frame tends to agree
with itself; the audit frame ("find conditions that are NOT supported") breaks
that bias.
"""

import json

from rules import attributes as A

_ATTR_LINES = []
for name, spec in A.ATTRIBUTES.items():
    kind = spec["type"]
    if kind in (A.CATEGORICAL, A.ORDERED) and spec["values"]:
        detail = f"{kind}: " + ", ".join(spec["values"])
        if kind == A.ORDERED:
            detail += "  (ordered low->high; lte/gte/between allowed)"
    elif kind == A.NUMERIC:
        detail = f"numeric [{spec['min']}..{spec['max']}]"
    elif kind == A.SET:
        detail = "set of tokens; ops: contains, exists"
    else:
        detail = kind
    _ATTR_LINES.append(f"  {name}: {detail}")

ATTRIBUTE_BLOCK = "\n".join(_ATTR_LINES)

COMPILE_SYSTEM = """You compile Indian government scheme eligibility text into a strict JSON rule tree. You output ONLY JSON, no commentary.

GRAMMAR
  node  = {"all":[node,...]} | {"any":[node,...]} | {"not":node}
        | {"at_least":k,"of":[node,...]} | atom
  atom  = {"attr":NAME,"op":OP,"value":V,"quote":"<verbatim source text>"}
        | {"requires_document":"<doc_type>","quote":"..."}
        | {"unsupported":"<verbatim clause you cannot express>"}

ATTRIBUTES (closed vocabulary -- anything else is invalid)
""" + ATTRIBUTE_BLOCK + """

OPS by type: categorical eq/ne/in/not_in; ordered adds lte/gte/between; numeric eq/ne/lte/gte/between; boolean eq; set contains/exists.

HARD RULES
1. Every atom MUST carry "quote": an exact verbatim substring of the source text that states that condition. Never paraphrase inside quote.
2. Numeric values must be the number as written in the text (₹2,00,000 or "2 lakh" -> 200000; use rupees, not lakhs). If a land size is given in hectares, do NOT convert -- use unsupported.
3. Only HARD requirements become atoms. "Priority/preference will be given to X" is not a requirement -- omit it entirely.
4. Exclusions ("X are not eligible", "should not be a government employee") become {"not": ...}.
5a. "Should possess / own agricultural land" (no size given) compiles to land_holding_acres gt 0. An income ceiling for the applicant's family ("annual family income should not exceed ₹X") compiles to annual_income lte X.
5. A residency/domicile requirement compiles to state eq <State>. Registration with a welfare board compiles to board_registrations contains "<state_snake_case_board>".
6. If a clause states a real eligibility condition that this vocabulary cannot express (specific crops, "children in need of care", hectare land sizes, institution approvals, dates, conditions about a person other than the applicant), emit {"unsupported":"<the verbatim clause>"}. Never force a bad mapping, never drop a hard condition silently.
6b. SPLIT compound clauses: when one sentence mixes an expressible condition with an inexpressible one, compile the expressible part AND park the remainder. "The applicant should belong to the Brahmin community and reside in Andhra Pradesh" becomes {"all":[{"attr":"state","op":"eq","value":"Andhra Pradesh","quote":"reside in Andhra Pradesh"},{"unsupported":"The applicant should belong to the Brahmin community"}]}. Park the smallest fragment you cannot express, never the whole sentence.
7. Procedural/documentation lines ("application form must be attested") are not eligibility -- omit.
8. Output shape: {"tree": <node>}. If the text contains no compilable eligibility conditions at all, output {"tree": {"unsupported":"<first key clause>"}}.
"""

COMPILE_EXAMPLES = [
    {
        "text": "The applicant must be a resident of Jharkhand state or must have "
                "passed class 10th from a recognized school in Jharkhand. The annual "
                "income of the applicant should not exceed Rs. 2,50,000/-.",
        "output": {"tree": {"all": [
            {"any": [
                {"attr": "state", "op": "eq", "value": "Jharkhand",
                 "quote": "must be a resident of Jharkhand state"},
                {"all": [
                    {"attr": "education_level", "op": "gte", "value": "class_10th",
                     "quote": "passed class 10th from a recognized school in Jharkhand"},
                    {"attr": "education_state", "op": "eq", "value": "Jharkhand",
                     "quote": "passed class 10th from a recognized school in Jharkhand"},
                ]},
            ]},
            {"attr": "annual_income", "op": "lte", "value": 250000,
             "quote": "annual income of the applicant should not exceed Rs. 2,50,000/-"},
        ]}},
    },
    {
        "text": "Cultivable land holding farmer families are eligible. All serving or "
                "retired officers and employees of Central/State Government are not "
                "eligible. Persons who paid Income Tax in the last assessment year are "
                "not eligible. Priority will be given to women farmers.",
        "output": {"tree": {"all": [
            {"attr": "occupation", "op": "eq", "value": "farmer",
             "quote": "Cultivable land holding farmer families are eligible"},
            {"not": {"attr": "employment_sector", "op": "eq", "value": "government",
                     "quote": "serving or retired officers and employees of Central/State Government are not eligible"}},
            {"unsupported": "Persons who paid Income Tax in the last assessment year are not eligible"},
        ]}},
    },
    {
        "text": "The applicant should be a woman aged between 18 and 40 years, "
                "registered with the Puducherry Building and Other Construction "
                "Workers Welfare Board for at least 1 year.",
        "output": {"tree": {"all": [
            {"attr": "gender", "op": "eq", "value": "female",
             "quote": "The applicant should be a woman"},
            {"attr": "age", "op": "between", "value": [18, 40],
             "quote": "aged between 18 and 40 years"},
            {"attr": "board_registrations", "op": "contains",
             "value": "puducherry_construction_workers_board",
             "quote": "registered with the Puducherry Building and Other Construction Workers Welfare Board"},
            {"unsupported": "registered with the Puducherry Building and Other Construction Workers Welfare Board for at least 1 year"},
        ]}},
    },
]


def compile_messages(eligibility_text: str, scheme_name: str, state):
    shots = []
    for ex in COMPILE_EXAMPLES:
        shots.append({"role": "user", "content": ex["text"]})
        shots.append({"role": "assistant", "content": json.dumps(ex["output"])})
    context = f"Scheme: {scheme_name}"
    if state:
        context += f" (a {state} state scheme)"
    return (
        [{"role": "system", "content": COMPILE_SYSTEM}]
        + shots
        + [{"role": "user", "content": f"{context}\n\nELIGIBILITY TEXT:\n{eligibility_text}"}]
    )


ENTAILMENT_SYSTEM = """You are auditing a rule compilation for errors. You will see SOURCE TEXT from a government scheme and a list of CONDITIONS someone claims it imposes.

For each numbered condition, decide:
  SUPPORTED     -- the source text states or directly implies it as a hard requirement
  NOT_SUPPORTED -- the text does not state it, states it differently, or states it only as a preference/priority rather than a requirement

Be adversarial: your job is to find compilation errors. A condition that inverts a threshold, hardens a preference into a requirement, or names a value the text never gives is NOT_SUPPORTED.

The most common error: attributing to THE APPLICANT a condition the text imposes on someone else. If the text says a DECEASED WORKER / a PARENT / a SPOUSE must be registered, aged, or employed, then "the applicant's registration/age/employment ..." is NOT_SUPPORTED. Read carefully who each condition is about.

Output ONLY JSON: {"verdicts":[{"n":1,"verdict":"SUPPORTED"},...]} with one entry per condition, in order."""


def entailment_messages(source_text: str, conditions: list):
    numbered = "\n".join(f"{i+1}. {c}" for i, c in enumerate(conditions))
    return [
        {"role": "system", "content": ENTAILMENT_SYSTEM},
        {"role": "user",
         "content": f"SOURCE TEXT:\n{source_text}\n\nCONDITIONS:\n{numbered}"},
    ]
