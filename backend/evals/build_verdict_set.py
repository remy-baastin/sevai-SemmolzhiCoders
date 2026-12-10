"""Build the eligibility benchmark: test people for schemes that have compiled rules.

For each compiled scheme, an LLM reads the scheme's plain-text eligibility --
never the compiled rule tree -- and writes two people in the attribute
vocabulary:
  * "eligible":   meets every stated condition
  * "ineligible": meets all but one stated condition, which it clearly fails
The rule engine must then return eligible / ineligible respectively. Because
the writer never sees the rules, the benchmark cannot simply echo them.

Use a different model from the compiler (default on
Groq: qwen3.8-27b) so the two do not share blind spots.

    python -m evals.build_verdict_set
"""
import argparse
import json
from pathlib import Path

from compiler.client import GroqJSON, LLMError, QuotaExhausted, make_llm
from pipeline import config as pconfig
from pipeline import io as pio
from rules import attributes as A

OUT = Path(__file__).parent / "data" / "verdict_cases.jsonl"
RULES = pconfig.DERIVED_DIR / "04_rules.jsonl"


def vocabulary_text():
    lines = []
    for name, spec in A.ATTRIBUTES.items():
        t = spec.get("type")
        if spec.get("values"):
            lines.append(f"- {name} ({t}): one of {list(spec['values'])}")
        elif t == "numeric":
            lines.append(f"- {name} (number, {spec.get('min')}..{spec.get('max')})")
        else:
            lines.append(f"- {name} ({t})")
    return "\n".join(lines)


SYSTEM = """You write test cases for an eligibility checker for Indian government schemes.

Read the scheme's eligibility text and describe two people using ONLY these attributes:
{vocab}

Return JSON:
{{"eligible": {{...attributes...}},
  "ineligible": {{...attributes...}},
  "ineligible_reason": "which single stated condition the second person fails",
  "testable": true/false}}

Rules:
- "eligible" meets EVERY condition in the text that these attributes can express. Fill every attribute the text mentions.
- "ineligible" is the same person but clearly fails exactly ONE condition the text states (e.g. wrong state, income above the limit, age outside the range).
- Use only attribute names and values from the list. Numbers are plain numbers (annual_income in rupees per year).
- Attributes describe the APPLICANT only. Conditions about another person (a deceased worker, a spouse, a child, a company) are not testable with these attributes.
- If the text has no condition about the applicant that these attributes can express, set "testable": false."""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen/qwen3.8-27b")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    records = {r["id"]: r for r in pio.read_jsonl(pconfig.STAGE_OUTPUTS[3])}
    compiled = [e for e in pio.read_jsonl(RULES) if e.get("tree")]
    done = {c["scheme_id"]: c for c in pio.read_jsonl(OUT)} if OUT.exists() else {}
    try:
        llm = GroqJSON(model=args.model, requests_per_second=0.5)
    except LLMError:
        llm = make_llm(requests_per_second=0.5)
    system = SYSTEM.format(vocab=vocabulary_text())
    todo = [e for e in compiled if e["id"] not in done][: args.limit]
    print(f"writer: {llm.model}; {len(compiled)} compiled schemes, {len(done)} done, {len(todo)} to do")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for e in todo:
        n = records[e["id"]]["normalized"]
        user = (f"SCHEME: {n['scheme_name']}\n"
                f"STATE OF THE SCHEME: {records[e['id']]['derived']['state']['value'] or 'all India'}\n"
                f"ELIGIBILITY TEXT:\n{n.get('eligibility', '')[:2500]}")
        try:
            out = llm.ask([{"role": "system", "content": system}, {"role": "user", "content": user}])
        except QuotaExhausted as exc:
            print(f"stopped: quota used up ({str(exc)[:100]}). Rerun later to continue.")
            break
        except LLMError as exc:
            print(f"  ! {e['id']}: {str(exc)[:80]}")
            continue

        def clean(p):
            ok = {}
            for k, v in (p or {}).items():
                k = str(k).lower()
                if k in A.ATTRIBUTES and A.is_valid_value(k, v):
                    ok[k] = v
            return ok

        done[e["id"]] = {
            "scheme_id": e["id"], "scheme_name": n["scheme_name"],
            "testable": bool(out.get("testable", True)),
            "eligible": clean(out.get("eligible")), "ineligible": clean(out.get("ineligible")),
            "ineligible_reason": out.get("ineligible_reason", ""), "writer": llm.model,
        }
        pio.write_jsonl(OUT, list(done.values()))
    print(f"done: {len(done)} schemes -> {OUT}")


if __name__ == "__main__":
    main()
