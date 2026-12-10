"""Score eligibility verdicts on the cases built by evals.build_verdict_set.

For every testable scheme the engine sees two people:
  eligible person   -> should get "eligible"
  ineligible person -> should get "ineligible"
"needs_info" means the rules wanted an attribute the case did not give; it is
reported separately (it is a safe answer, not a wrong one). "likely_eligible"
(all checkable conditions met, some clauses left to the person) counts as a
"yes", so it is held to the same false-eligible standard as "eligible".

Reported: accuracy on decided cases, false-eligible rate (the costly error:
telling someone they qualify when they don't), false-ineligible rate, and the
needs_info rate.

    python -m evals.verdicts      # writes evals/results/verdicts.{json,md}
"""
import json
from collections import Counter
from pathlib import Path

from pipeline import io as pio
from rag.chat import SchemeStore

HERE = Path(__file__).parent
CASES = HERE / "data" / "verdict_cases.jsonl"
OUT = HERE / "results"


def main():
    store = SchemeStore()
    cases = [c for c in pio.read_jsonl(CASES) if c["testable"] and store.rules.get(c["scheme_id"], {}).get("tree")]
    tally = Counter()
    rows = []
    for c in cases:
        for kind in ("eligible", "ineligible"):
            if not c[kind]:
                continue
            v = store.verdict(c["scheme_id"], c[kind])["verdict"]
            v = "eligible" if v == "likely_eligible" else v  # a "yes" to the user either way
            tally[(kind, v)] += 1
            rows.append({"scheme_id": c["scheme_id"], "case": kind, "verdict": v,
                         "profile": c[kind], "reason": c.get("ineligible_reason", "")})

    def n(kind, v=None):
        return sum(cnt for (k, vv), cnt in tally.items() if k == kind and (v is None or vv == v))

    decided = sum(cnt for (k, v), cnt in tally.items() if v in ("eligible", "ineligible"))
    correct = n("eligible", "eligible") + n("ineligible", "ineligible")
    total = n("eligible") + n("ineligible")
    res = {
        "schemes": len(cases), "cases": total,
        "accuracy_on_decided": round(correct / decided, 3) if decided else None,
        "false_eligible_rate": round(n("ineligible", "eligible") / max(n("ineligible"), 1), 3),
        "false_ineligible_rate": round(n("eligible", "ineligible") / max(n("eligible"), 1), 3),
        "needs_info_rate": round((n("eligible", "needs_info") + n("ineligible", "needs_info")) / max(total, 1), 3),
        "confusion": {f"{k}->{v}": cnt for (k, v), cnt in sorted(tally.items())},
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "verdicts.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    pio.write_jsonl(OUT / "verdict_errors.jsonl",
                    [r for r in rows if (r["case"] == "eligible" and r["verdict"] == "ineligible")
                     or (r["case"] == "ineligible" and r["verdict"] == "eligible")])
    md = [f"Eligibility benchmark: {res['schemes']} schemes with compiled rules, {res['cases']} test people "
          "written from each scheme's plain-text eligibility by a different model than the compiler.", "",
          "| Metric | Value |", "|---|---:|",
          f"| Accuracy (when the engine decides) | {res['accuracy_on_decided']} |",
          f"| False 'eligible' (says yes, should be no) | {res['false_eligible_rate']} |",
          f"| False 'not eligible' (says no, should be yes) | {res['false_ineligible_rate']} |",
          f"| Asks for more info | {res['needs_info_rate']} |", ""]
    (OUT / "verdicts.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
