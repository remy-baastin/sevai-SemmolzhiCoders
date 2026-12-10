"""Chat orchestration: route -> retrieve/evaluate -> grounded generation.

The LLM's three jobs here, and the one it never gets:
  1. route a message to a mode (discover / find / ask / smalltalk)
  2. rewrite conversational follow-ups into standalone queries
  3. write the reply -- grounded strictly in retrieved passages and rule
     verdicts handed to it, never from its own knowledge of schemes

Eligibility never comes from the model. Verdicts arrive pre-computed from the
rule engine and are passed into the prompt as facts to be explained, not
questions to be answered. If generation fails entirely, the structured
results still go back to the caller -- the system degrades from
"conversational" to "structured", never from "working" to "down".
"""

import json
import re

from compiler.client import LLMError, make_llm
from pipeline import config as pconfig
from pipeline import io as pio
from rules.engine import evaluate
from rules.render import render_atom

ROUTER_SYSTEM = """Route a user message in a government-scheme assistant. Output ONLY JSON.

Modes:
  "discover"  -- user wants to know what they are eligible for overall
  "find"      -- user states a need/topic ("crop subsidy", "help for widows")
  "ask"       -- user asks about the current scheme under discussion
  "smalltalk" -- greetings or off-topic

Also:
1. Rewrite the message into a standalone search query (resolve pronouns from
   the conversation context).
2. Extract attributes the user DECLARES ABOUT THEMSELVES (declaration is
   enough; no proof needed). Only these keys, only when clearly stated:
   state (Indian state/UT), age (integer), gender (male|female|transgender),
   caste_category (general|obc|sc|st|pvtg|dnt), annual_income (rupees/year),
   occupation (farmer|fisherman|construction_worker|artisan|weaver|student|
   entrepreneur|unemployed|other...), education_level (below_10th|class_10th|
   class_12th|diploma|undergraduate|postgraduate|doctorate), is_student (bool),
   bpl (bool), disability (bool), minority (bool),
   marital_status (single|married|widowed|divorced|deserted).
   "I am a 12th graduate" -> education_level="class_12th".
   "12th pass student from Trichy" -> education_level, is_student=true, state="Tamil Nadu".
   Facts about OTHER people (a missing husband, a parent) are NOT the user's
   attributes -- do not extract those.

Output: {"mode":"...","query":"...","declared":{...}}"""

ANSWER_SYSTEM = """You are Sev-ai, a helpful Indian government-scheme assistant.

Answer the user using ONLY the CONTEXT below. Rules:
- Never invent scheme facts. If the context does not contain the answer, say so and name which scheme detail is missing.
- Eligibility verdicts in the context are computed by a deterministic rule engine. Report them as given -- never second-guess them, never produce your own eligibility judgement.
- A "needs more info" verdict lists what is unknown; tell the user what to provide or upload.
- "likely_eligible" means every condition that could be checked is met; tell the user to confirm the "verify manually" clauses.
- Clauses marked "verify manually" could not be checked automatically; quote them to the user as things to confirm themselves.
- If the context contains "ask_the_user_next" questions, end your reply by asking them (naturally, at most three) — they are computed from the eligibility rules and each answer will unlock schemes.
- An "unverified" verdict only means the rules were not checked automatically. Do not apologise for it: present the most relevant schemes, say in one line what each gives (from its "benefits") and who it is for (from its "eligibility"), and tell the user to confirm eligibility on the scheme page.
- Be concise and concrete. Amounts in ₹. Use a short bulleted list, one line per scheme; no tables."""


class SchemeStore:
    """Rule trees + normalized text, loaded once."""

    def __init__(self):
        self.records = {r["id"]: r for r in pio.read_jsonl(pconfig.STAGE_OUTPUTS[3])}
        rules_path = pconfig.DERIVED_DIR / "04_rules.jsonl"
        self.rules = {}
        if rules_path.exists():
            self.rules = {e["id"]: e for e in pio.read_jsonl(rules_path)}

    def verdict(self, scheme_id, profile, documents=None):
        """Rule-engine verdict for one scheme, or an honest 'uncompiled'."""
        # A state scheme is only for that state's residents, whether or not the
        # compiled rules repeat it. Checked first, for every scheme.
        rec = self.records.get(scheme_id)
        scheme_state = rec["derived"]["state"]["value"] if rec else None
        if scheme_state and profile.get("state") and profile["state"] != scheme_state:
            return {"verdict": "ineligible", "matched": 0,
                    "failed": [f"only for residents of {scheme_state}"]}
        entry = self.rules.get(scheme_id)
        if not entry or not entry.get("tree"):
            return {"verdict": "unverified",
                    "note": "eligibility rules not yet compiled for this scheme"}
        result = evaluate(entry["tree"], profile, documents)
        out = {"verdict": result.verdict,
               "matched": _count_true_atoms(result.trace)}
        if result.verdict == "ineligible":
            out["failed"] = [render_atom(a) for a in result.failing_atoms()
                             if "unsupported" not in a]
        if result.verdict == "needs_info":
            out["missing"] = sorted(
                a for a in result.unknown_attributes() if a != "unsupported")
            if not out["missing"]:
                # Every condition the rules can check is met; what is left are
                # clauses no attribute can express. Say so instead of hiding the
                # match behind "need more info" -- they are listed below as
                # verify_manually for the person to confirm.
                out["verdict"] = "likely_eligible"
        manual = [a["unsupported"] for a in _tree_atoms(entry["tree"])
                  if "unsupported" in a]
        if manual:
            out["verify_manually"] = manual[:4]
        return out


def _tree_atoms(tree):
    from rules.render import atoms
    return atoms(tree)


def _count_true_atoms(trace):
    """Positive evidence: how many attribute atoms this user actually
    satisfies. Distinguishes 'close match' (some conditions confirmed) from
    'we merely know nothing' (all atoms unknown)."""
    count = 0
    stack = [trace]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        for key in ("all", "any", "of"):
            if key in node:
                stack.extend(node[key])
        if "not" in node:
            stack.append(node["not"])
        if "attr" in node and node.get("_value") == "true":
            count += 1
    return count


# How each missing attribute is asked for. Deterministic phrasing: question
# generation is not a place where creativity helps.
QUESTION_TEXT = {
    "state": "Which state or union territory do you live in?",
    "age": "How old are you?",
    "gender": "What is your gender (male / female / transgender)?",
    "caste_category": "Which category do you belong to (General / OBC / SC / ST / PVTG / DNT)?",
    "annual_income": "What is your family's annual income in rupees?",
    "occupation": "What do you do (farmer, fisherman, student, worker, ...)?",
    "education_level": "What is your highest education level?",
    "education_state": "In which state did you study?",
    "is_student": "Are you currently a student?",
    "bpl": "Do you hold a BPL card?",
    "disability": "Do you have a disability?",
    "disability_pct": "What is your disability percentage (as certified)?",
    "minority": "Do you belong to a minority community?",
    "marital_status": "What is your marital status?",
    "residence_area": "Do you live in an urban or rural area?",
    "land_holding_acres": "How much land do you hold (in acres)?",
    "employment_sector": "Do you work in government, private, or are you self-employed/unemployed?",
    "has_bank_account": "Do you have a bank account?",
    "board_registrations": "Are you registered with any welfare board (e.g. construction workers board)?",
}


def followup_questions(results, profile, max_questions=3):
    """Greedy set-cover: ask for the attributes that unblock the most
    NEEDS_INFO schemes. This is the rule engine driving the conversation --
    the questions are derived from what would actually change verdicts, not
    from what sounds plausible to a model."""
    from collections import Counter
    counts = Counter()
    for r in results:
        if r.get("verdict") != "needs_info":
            continue
        for attr in r.get("missing", []):
            if attr in profile or attr.startswith("document:"):
                continue
            if attr in QUESTION_TEXT:
                counts[attr] += 1
    return [
        {"attribute": attr, "question": QUESTION_TEXT[attr], "unblocks_schemes": n}
        for attr, n in counts.most_common(max_questions)
    ]


# ---- topical retrieval tuned for people describing themselves ---------------

# Words that carry no topic: they match hundreds of schemes and drown the
# words that matter ("farmer"). The user's state is applied as a filter, so
# its name is dropped from the query too.
_FILLER = {
    "scheme", "schemes", "support", "help", "helps", "assistance", "government", "govt",
    "what", "which", "can", "could", "get", "got", "i", "im", "am", "a", "an", "my", "me",
    "for", "in", "of", "the", "to", "and", "or", "is", "are", "any", "available", "benefit",
    "benefits", "please", "tell", "about", "there", "do", "does", "need", "want", "looking",
    "from", "with", "under", "options", "opportunities", "programme", "program", "plan",
}

# occupation -> scheme categories that serve it
OCCUPATION_CATEGORIES = {
    "farmer": {"Agriculture", "Rural & Environment"},
    "fisherman": {"Agriculture", "Rural & Environment"},
    "construction_worker": {"Skills & Employment", "Social welfare & Empowerment", "Housing & Shelter"},
    "unorganised_worker": {"Skills & Employment", "Social welfare & Empowerment"},
    "domestic_worker": {"Skills & Employment", "Social welfare & Empowerment"},
    "sanitation_worker": {"Skills & Employment", "Social welfare & Empowerment", "Utility & Sanitation"},
    "transport_worker": {"Skills & Employment", "Transport & Infrastructure"},
    "artisan": {"Business & Entrepreneurship", "Skills & Employment"},
    "weaver": {"Business & Entrepreneurship", "Skills & Employment"},
    "handloom_worker": {"Business & Entrepreneurship", "Skills & Employment"},
    "street_vendor": {"Business & Entrepreneurship", "Banking", "Financial Services and Insurance"},
    "entrepreneur": {"Business & Entrepreneurship", "Banking", "Financial Services and Insurance"},
    "student": {"Education & Learning"},
    "teacher": {"Education & Learning"},
    "homemaker": {"Women and Child", "Social welfare & Empowerment"},
}

# how schemes phrase each occupation (added to the query)
OCCUPATION_TERMS = {
    "farmer": "farmers agriculture crop kisan",
    "fisherman": "fishermen fisheries fishing",
    "construction_worker": "building and other construction workers welfare board registered worker",
    "unorganised_worker": "unorganised sector workers welfare",
    "domestic_worker": "domestic workers welfare board",
    "sanitation_worker": "sanitation workers safai karamchari",
    "transport_worker": "transport workers drivers welfare",
    "artisan": "artisans craftsmen handicrafts",
    "weaver": "weavers handloom",
    "handloom_worker": "handloom weavers",
    "street_vendor": "street vendors hawkers",
    "entrepreneur": "entrepreneurs enterprise business loan",
    "student": "students scholarship",
    "homemaker": "women",
}

# topic words in the request -> categories
KEYWORD_CATEGORIES = [
    ({"farmer", "farmers", "farm", "farming", "crop", "crops", "agriculture", "kisan", "irrigation",
      "seed", "seeds", "fertilizer", "tractor", "dairy", "cattle", "livestock", "horticulture"},
     {"Agriculture", "Rural & Environment"}),
    ({"fish", "fisherman", "fishermen", "fishing", "fisheries", "boat"}, {"Agriculture", "Rural & Environment"}),
    ({"scholarship", "scholarships", "student", "students", "college", "school", "study", "studies",
      "education", "fees", "degree", "engineering", "hostel"}, {"Education & Learning"}),
    ({"loan", "loans", "business", "startup", "enterprise", "entrepreneur", "shop", "self-employment",
      "subsidy", "credit"}, {"Business & Entrepreneurship", "Banking", "Financial Services and Insurance"}),
    ({"house", "housing", "home", "shelter", "rent"}, {"Housing & Shelter"}),
    ({"health", "hospital", "medical", "treatment", "insurance", "surgery", "disease"},
     {"Health & Wellness", "Financial Services and Insurance"}),
    ({"job", "jobs", "employment", "training", "skill", "skills", "unemployed"}, {"Skills & Employment"}),
    ({"pension", "widow", "elderly", "old"}, {"Social welfare & Empowerment"}),
    ({"pregnant", "pregnancy", "maternity", "girl", "daughter", "child", "children"}, {"Women and Child"}),
]

# Schemes reserved for a group the person has not said they belong to are
# pushed down (not removed): (words in the scheme name, does the profile/query put them in it?)
def _group_rules(profile, words):
    p = profile or {}
    return [
        (("disabled", "disability", "divyang", "handicapped", "differently abled", "blind", "deaf"),
         p.get("disability") is True or bool(words & {"disabled", "disability", "divyang", "handicapped"})),
        (("widow",), p.get("marital_status") == "widowed" or "widow" in words),
        (("transgender",), p.get("gender") == "transgender" or "transgender" in words),
        (("inter caste", "inter-caste", "intercaste"), bool(words & {"marriage", "married", "inter-caste"})),
        (("scheduled caste", "scheduled tribe", " sc ", " st ", "sc/st", "tribal", "adi dravidar"),
         p.get("caste_category") in ("sc", "st") or bool(words & {"sc", "st", "tribal", "dalit"})),
        (("minority", "minorities"), p.get("minority") is True or "minority" in words),
        (("journalist",), p.get("occupation") == "journalist" or "journalist" in words),
    ]


def topical_search(index, query, profile, state=None, k=10):
    """Hybrid search on a cleaned query, re-ranked by category fit and
    penalising schemes reserved for groups the person is not part of."""
    from rules import attributes as A
    raw_words = set(re.findall(r"[a-z][a-z/-]*", (query or "").lower()))
    drop = set(_FILLER)
    for st in A.ATTRIBUTES["state"]["values"]:
        drop.update(st.lower().split())
    cleaned = " ".join(w for w in re.findall(r"[A-Za-z0-9/-]+", query or "")
                       if w.lower() not in drop)
    occupation = (profile or {}).get("occupation")
    if occupation:
        cleaned = f"{cleaned} {OCCUPATION_TERMS.get(occupation, occupation.replace('_', ' '))}"
    cleaned = cleaned.strip() or (query or "")

    want = set(OCCUPATION_CATEGORIES.get(occupation, set()))
    for words, cats in KEYWORD_CATEGORIES:
        if raw_words & words or (occupation and occupation in words):
            want |= cats

    hits = index.search_schemes(cleaned, state=state, k=k * 4)
    meta = {s["id"]: s for s in index.schemes}
    groups = _group_rules(profile, raw_words)

    def key(item):
        rank, h = item
        m = meta.get(h["id"], {})
        name = f" {m.get('name', h.get('name', '')).lower()} "
        score = rank
        if want and want & set(m.get("categories") or []):
            score -= k  # category fit outweighs small lexical differences
        for terms, belongs in groups:
            if not belongs and any(t in name for t in terms):
                score += 3 * k
        return score

    ranked = [h for _, h in sorted(enumerate(hits), key=key)]
    return ranked[:k]


class _NoLLM:
    """Stand-in when no API key is configured: every call takes the degraded path."""

    def ask(self, *args, **kwargs):
        raise LLMError("no LLM configured")

    ask_text = ask


class Chat:
    def __init__(self, index, store=None, llm=None):
        self.index = index
        self.store = store or SchemeStore()
        if llm is None:
            try:
                llm = make_llm(requests_per_second=1.0)
            except LLMError:
                llm = _NoLLM()  # rules + retrieval still work without a key
        self.llm = llm

    def _route(self, message, history):
        context = "\n".join(history[-6:])
        declared = {}
        try:
            reply = self.llm.ask([
                {"role": "system", "content": ROUTER_SYSTEM},
                {"role": "user",
                 "content": f"CONVERSATION:\n{context}\n\nMESSAGE: {message}"},
            ])
            mode = reply.get("mode", "find")
            query = reply.get("query") or message
            raw = reply.get("declared") or {}
            # Same wall as the server: closed vocabulary, validated values.
            from rules import attributes as A
            for key, value in raw.items():
                key = str(key).lower()
                if isinstance(value, str):
                    value = value.strip()
                if key in A.ATTRIBUTES and A.is_valid_value(key, value):
                    declared[key] = value
        except LLMError:
            mode, query = "find", message  # degraded: treat as a search
        return mode, query, declared

    def turn(self, message, profile=None, history=None, current_scheme=None,
             documents=None):
        profile = dict(profile or {})
        history = history or []
        mode, query, declared = self._route(message, history)

        # Declared attributes count exactly like document-derived ones:
        # declaration is enough, documents are a convenience.
        profile.update(declared)

        if mode == "smalltalk":
            return {"mode": mode, "profile": profile, "declared": declared,
                    "reply": "Hello! Tell me what you need — for example "
                             "\"crop subsidy\" or \"scholarships for my daughter\" — "
                             "or share your details and I'll find schemes you can get."}

        if mode == "ask" and current_scheme:
            passages = self.index.search_passages(query, current_scheme, k=4)
            verdict = self.store.verdict(current_scheme, profile, documents)
            context = {
                "scheme": self.store.records[current_scheme]["normalized"]["scheme_name"],
                "passages": [{"field": p["field"], "text": p["text"]} for p in passages],
                "your_eligibility": verdict,
            }
            return self._generate(mode, message, context,
                                  results=[{"id": current_scheme, **verdict}],
                                  profile=profile, declared=declared, questions=[])

        # discover / find both end in ranked schemes + verdicts; find adds
        # topical retrieval first.
        state = profile.get("state")
        if mode == "find":
            hits = topical_search(self.index, query, profile, state=state, k=8)
        else:
            # Discovery is rules-first: every scheme with compiled rules is
            # evaluated against the profile (microseconds each), so nothing
            # eligible can be missed. Retrieval on a profile-derived query
            # supplies topical candidates for the not-yet-compiled rest.
            hits = [{"id": sid} for sid in self.store.rules
                    if self.store.rules[sid].get("tree")]
            # topical relevance to what the person actually said + who they are
            topical_hits = topical_search(self.index, f"{message} {query}", profile,
                                          state=state, k=40)
            topical_rank = {h["id"]: i for i, h in enumerate(topical_hits)}
            for hit in topical_hits:
                if all(h["id"] != hit["id"] for h in hits):
                    hits.append(hit)
            names = {s["id"]: s for s in self.index.schemes}
            for h in hits:
                if "name" not in h and h["id"] in names:
                    h["name"] = names[h["id"]]["name"]
                    h["state"] = names[h["id"]]["state"]
            # State filter for rule-sourced hits too: never show another
            # state's scheme to a user whose state we know.
            if state:
                hits = [h for h in hits
                        if h.get("state") in (state, None)
                        or names.get(h["id"], {}).get("level") == "Central"]

        results = []
        for hit in hits:
            verdict = self.store.verdict(hit["id"], profile, documents)
            results.append({"id": hit["id"], "name": hit["name"], **verdict})

        # eligible first, then needs_info, then unverified; ineligible last
        # needs_info with confirmed matches is a genuine close match and
        # outranks unverified; needs_info with zero positive evidence is just
        # ignorance wearing a compiled tree, and ranks below.
        def rank(r):
            v = r["verdict"]
            if v == "eligible":
                return (0, 0)
            if v == "likely_eligible":
                return (0, 1)
            if v == "needs_info":
                return (1, -r.get("matched", 0)) if r.get("matched") else (3, 0)
            if v == "unverified":
                return (2, 0)
            return (4, 0)
        results.sort(key=rank)
        if mode == "discover":
            # Eligible verdicts lead. Everything else is ordered by topical
            # relevance to the request, with confirmed rule matches as a boost:
            # a scheme that matches only "state = X" but is about something
            # else must not outrank the schemes the person asked about.
            def discover_rank(r):
                t = topical_rank.get(r["id"])
                if r["verdict"] in ("eligible", "likely_eligible"):
                    return (0, t if t is not None else 99)
                if t is None:  # rule-sourced but off-topic
                    return (2, -r.get("matched", 0))
                boost = 4 * r.get("matched", 0) if r["verdict"] == "needs_info" else 0
                return (1, t - boost)
            results = sorted((r for r in results if r["verdict"] != "ineligible"),
                             key=discover_rank)[:10]

        # The rule engine decides what to ask next: which unknown attributes
        # would unblock the most of these schemes.
        questions = followup_questions(results, profile)

        def _snip(text, n=260):
            text = " ".join((text or "").split())
            return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"

        described = []
        for r in results[:6]:
            norm = self.store.records.get(r["id"], {}).get("normalized", {})
            described.append({**r, "benefits": _snip(norm.get("benefits")),
                              "eligibility": _snip(norm.get("eligibility"))})
        context = {"matching_schemes": described,
                   "known_about_user": profile,
                   "ask_the_user_next": [q["question"] for q in questions]}
        return self._generate(mode, message, context, results=results[:10],
                              profile=profile, declared=declared,
                              questions=questions)

    def _generate(self, mode, message, context, results,
                  profile=None, declared=None, questions=None):
        try:
            text = self.llm.ask_text([
                {"role": "system", "content": ANSWER_SYSTEM},
                {"role": "user", "content":
                    f"CONTEXT:\n{json.dumps(context, ensure_ascii=False, indent=1)}"
                    f"\n\nUSER: {message}\n\nReply (plain text):"},
            ])
        except LLMError:
            text = None  # degraded mode: structured results only
        return {"mode": mode, "reply": text, "results": results,
                "profile": profile or {}, "declared": declared or {},
                "questions": questions or []}
