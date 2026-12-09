"""Six end-to-end cycles against the live index + rule store + Groq.

Run:  python demo_cycles.py
Profiles are synthetic. Output shows, per cycle: routed mode, top results
with rule-engine verdicts, and the generated grounded reply.
"""

import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from rag.chat import Chat, SchemeStore
from rag.index import Index

REMY = {  # a 21-year-old student in Thanjavur
    "state": "Tamil Nadu", "age": 21, "gender": "male",
    "caste_category": "general", "is_student": True,
    "education_level": "class_12th", "annual_income": 150000,
}
FISHER_FAMILY = {  # widow in Puducherry, fisherman household
    "state": "Puducherry", "gender": "female", "age": 42,
    "marital_status": "widowed", "occupation": "fisherman",
}
FARMER = {  # older farmer in Maharashtra, income unknown
    "state": "Maharashtra", "age": 55, "gender": "male",
    "occupation": "farmer", "land_holding_acres": 3.0,
}

CYCLES = [
    ("1. need-search (his original example)",
     dict(message="missing fisherman", profile=FISHER_FAMILY)),
    ("2. need-search, different domain",
     dict(message="crop subsidy for my farm", profile=FARMER)),
    ("3. discovery from profile",
     dict(message="what schemes can I get?", profile=REMY)),
    ("4. need-search with student profile",
     dict(message="scholarship for college students", profile=REMY)),
    ("5. scheme Q&A: documents",
     dict(message="what documents do I need for this?", profile=FARMER,
          current_scheme="namo-shetkari-mahasanman-nidhi-yojana",
          history=["user: crop subsidy", "assistant: Namo Shetkari Mahasanman Nidhi Yojana ..."])),
    ("6. scheme Q&A: benefit amount",
     dict(message="how much money will I get and when?", profile=FARMER,
          current_scheme="namo-shetkari-mahasanman-nidhi-yojana",
          history=["user: crop subsidy", "assistant: Namo Shetkari Mahasanman Nidhi Yojana ..."])),
]


def main():
    idx = Index()
    chat = Chat(idx, store=SchemeStore())
    for title, kwargs in CYCLES:
        print("=" * 78)
        print(title, "|", kwargs["message"])
        out = chat.turn(**kwargs)
        print(f"mode={out['mode']}")
        for r in (out.get("results") or [])[:6]:
            extra = ""
            if r.get("missing"):
                extra = " needs: " + ",".join(r["missing"][:4])
            if r.get("verify_manually"):
                extra += f" [+{len(r['verify_manually'])} manual]"
            print(f"   {r['verdict']:10} {r.get('name', r['id'])[:58]}{extra}")
        print("--- reply ---")
        print((out.get("reply") or "(generation degraded: structured results only)")[:600])
        print()


if __name__ == "__main__":
    main()
