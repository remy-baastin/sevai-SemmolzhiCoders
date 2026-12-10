"""Sev-ai API (new stack).

Run:  ./venv/Scripts/python.exe -m uvicorn server:app --port 8000
Demo: http://localhost:8000/extractor  ·  Swagger: http://localhost:8000/docs

The profile endpoint is the privacy boundary made executable: it accepts only
attributes from the rule engine's closed vocabulary, and actively rejects any
key that smells like an identifier -- so even a buggy or malicious client
cannot land PII here. What the server never receives, it can never leak.
"""

import re
import threading
import time
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rules import attributes as A

app = FastAPI(
    title="Sev-ai API",
    description="Scheme discovery with deterministic eligibility. "
                "Documents never reach this server; only derived attributes do.",
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

# Keys refused outright, whatever the value. Defense in depth: the client
# already withholds these; the server refuses them anyway.
FORBIDDEN_KEYS = {
    "name", "full_name", "first_name", "last_name", "father_name", "mother_name",
    "dob", "date_of_birth", "aadhaar", "aadhaar_number", "pan", "pan_number",
    "phone", "mobile", "email", "address", "pincode", "photo", "raw_text",
    "account_number", "ifsc", "voter_id",
}


class AttributePayload(BaseModel):
    attributes: Dict[str, Any] = Field(
        ..., description="Values for the closed attribute vocabulary only "
                         "(age, gender, state, annual_income, ...).")
    provenance: Dict[str, Any] = Field(
        default_factory=dict,
        description="Per-attribute: which document type evidenced it and how.")
    documents_held: List[str] = Field(
        default_factory=list,
        description="Document *types* the user holds (never the documents).")


class AttributeReceipt(BaseModel):
    accepted: Dict[str, Any]
    rejected: Dict[str, str]
    stored_at: str


# Demo persistence, in memory only, one record per browser session. The
# client sends a random X-Session-Id; sessions expire after 24 h and at most
# MAX_SESSIONS are kept (least recently used dropped first).
MAX_SESSIONS = 2000
SESSION_TTL = 24 * 3600
_sessions: "OrderedDict[str, dict]" = OrderedDict()
_sessions_lock = threading.Lock()
_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _sid(x_session_id: Optional[str]) -> str:
    return x_session_id if x_session_id and _SESSION_RE.match(x_session_id) else "default"


def _get_mem(sid: str) -> Optional[dict]:
    with _sessions_lock:
        now = time.time()
        for key in [k for k, v in _sessions.items() if now - v["_t"] > SESSION_TTL]:
            _sessions.pop(key, None)
        rec = _sessions.get(sid)
        if rec:
            _sessions.move_to_end(sid)
            return rec["data"]
        return None


def _set_mem(sid: str, data: Optional[dict]):
    with _sessions_lock:
        if data is None:
            _sessions.pop(sid, None)
            return
        _sessions[sid] = {"data": data, "_t": time.time()}
        _sessions.move_to_end(sid)
        while len(_sessions) > MAX_SESSIONS:
            _sessions.popitem(last=False)


@app.post("/api/profile/attributes", response_model=AttributeReceipt,
          summary="Submit derived attributes (the ONLY user data this API accepts)")
def submit_attributes(payload: AttributePayload,
                      x_session_id: Optional[str] = Header(None)):
    accepted, rejected = {}, {}

    for key, value in payload.attributes.items():
        low = key.lower()
        if low in FORBIDDEN_KEYS:
            rejected[key] = "identifier — this API refuses PII by design"
            continue
        if low not in A.ATTRIBUTES:
            rejected[key] = "not in the attribute vocabulary"
            continue
        if not A.is_valid_value(low, value):
            rejected[key] = f"invalid value for {low}"
            continue
        accepted[low] = value

    if not accepted:
        raise HTTPException(422, detail={"rejected": rejected,
                                         "message": "no valid attributes in payload"})

    # Merge into what this session already holds: a document upload adds to
    # facts typed into the form or said in chat instead of wiping them.
    sid = _sid(x_session_id)
    prev = _get_mem(sid) or {"attributes": {}, "provenance": {}, "documents_held": []}
    provenance = {k: v for k, v in (payload.provenance or {}).items() if k in accepted}
    record = {
        "attributes": {**prev["attributes"], **accepted},
        "provenance": {**prev["provenance"], **provenance},
        "documents_held": sorted(set(prev["documents_held"]) | set(payload.documents_held)),
        "stored_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _set_mem(sid, record)
    return AttributeReceipt(accepted=accepted, rejected=rejected,
                            stored_at=record["stored_at"])


@app.get("/api/profile/attributes/last",
         summary="Inspect exactly what the server stored (demo)")
def last_received(x_session_id: Optional[str] = Header(None)):
    return _get_mem(_sid(x_session_id)) or {"message": "nothing received yet"}


@app.get("/api/memory", summary="Everything the server knows about this user")
def get_memory(x_session_id: Optional[str] = Header(None)):
    """Everything the server holds for this session. Deliberately small: derived
    attributes, where each came from, and document *types* -- never a document."""
    return _get_mem(_sid(x_session_id)) or {"attributes": {}, "provenance": {}, "documents_held": [],
                     "stored_at": None}


@app.delete("/api/memory", summary="Forget everything (demo reset)")
def clear_memory(x_session_id: Optional[str] = Header(None)):
    _set_mem(_sid(x_session_id), None)
    return {"cleared": True}


# ---- Chat (scheme discovery + Q&A) ----------------------------------------

class ChatRequest(BaseModel):
    message: str
    profile: Dict[str, Any] = Field(default_factory=dict)
    history: List[str] = Field(default_factory=list)
    current_scheme: Optional[str] = None


_chat = None


def _get_chat():
    # Lazy singleton: loading the index + embedder takes a few seconds and
    # only chat needs it -- the extractor endpoints stay instant.
    global _chat
    if _chat is None:
        from rag.chat import Chat
        from rag.index import Index
        _chat = Chat(Index())
    return _chat


@app.post("/api/chat", summary="Scheme discovery chat: declares attributes, "
                               "matches schemes, asks what would unlock more")
def chat_turn(req: ChatRequest, x_session_id: Optional[str] = Header(None)):
    sid = _sid(x_session_id)
    last = _get_mem(sid)
    profile = dict(req.profile)
    # Convenience: attributes established via document upload seed the chat.
    if last:
        for k, v in last["attributes"].items():
            profile.setdefault(k, v)

    result = _get_chat().turn(req.message, profile=profile, history=req.history,
                              current_scheme=req.current_scheme)

    # Attributes the user simply *told* us are memory too: a declaration is
    # as good as a document here, so both paths write to the same store.
    declared = result.get("declared") or {}
    if declared:
        base = last or {"attributes": {}, "provenance": {}, "documents_held": []}
        base["attributes"].update(declared)
        for key in declared:
            base["provenance"][key] = {"document": None, "method": "self_declared_in_chat"}
        base["stored_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _set_mem(sid, base)
    # card details for the UI (state, level, categories)
    meta = _scheme_meta()
    for r in result.get("results") or []:
        m = meta.get(r.get("id"))
        if m:
            r.setdefault("state", m.get("state"))
            r.setdefault("level", m.get("level"))
            r.setdefault("categories", m.get("categories"))
    return result


# ---- Attribute vocabulary (for profile forms) -------------------------------

@app.get("/api/attributes", summary="The closed attribute vocabulary the rules use")
def attribute_vocabulary():
    out = {}
    for name, spec in A.ATTRIBUTES.items():
        item = {"type": spec.get("type")}
        if spec.get("values"):
            item["values"] = list(spec["values"])
        for k in ("min", "max"):
            if spec.get(k) is not None:
                item[k] = spec[k]
        out[name] = item
    return out


# ---- Scheme catalogue -------------------------------------------------------

MYSCHEME_URL = "https://www.myscheme.gov.in/schemes/{}"
_meta_cache: Optional[dict] = None


def _scheme_meta() -> dict:
    global _meta_cache
    if _meta_cache is None:
        _meta_cache = {s["id"]: s for s in _get_chat().index.schemes}
    return _meta_cache


def _card(s: dict) -> dict:
    return {"id": s["id"], "name": s["name"], "state": s.get("state"),
            "level": s.get("level"), "categories": s.get("categories") or []}


@app.get("/api/schemes/facets", summary="Counts by state, category and level")
def scheme_facets():
    schemes = list(_scheme_meta().values())
    cats = Counter(c for s in schemes for c in (s.get("categories") or []))
    return {
        "total": len(schemes),
        "states": Counter(s.get("state") or "All India" for s in schemes).most_common(),
        "categories": cats.most_common(),
        "levels": Counter(s.get("level") or "Unknown" for s in schemes).most_common(),
    }


@app.get("/api/schemes", summary="Browse and search the scheme catalogue")
def list_schemes(q: str = "", state: Optional[str] = None, category: Optional[str] = None,
                 level: Optional[str] = None, offset: int = Query(0, ge=0),
                 limit: int = Query(24, ge=1, le=100)):
    meta = _scheme_meta()
    if q.strip():
        scope = state if state and state != "All India" else None
        hits = _get_chat().index.search_schemes(q.strip(), state=scope, k=300)
        items = [meta[h["id"]] for h in hits if h["id"] in meta]
    else:
        items = sorted(meta.values(), key=lambda s: s["name"].strip('"').lower())

    def keep(s):
        if state:
            if state == "All India":
                if s.get("state"):
                    return False
            elif s.get("state") != state:
                return False
        if category and category not in (s.get("categories") or []):
            return False
        if level and s.get("level") != level:
            return False
        return True

    items = [s for s in items if keep(s)]
    return {"total": len(items), "offset": offset,
            "items": [_card(s) for s in items[offset:offset + limit]]}


@app.get("/api/schemes/{scheme_id}", summary="One scheme in full, with your verdict")
def get_scheme(scheme_id: str, x_session_id: Optional[str] = Header(None)):
    chat = _get_chat()
    rec = chat.store.records.get(scheme_id)
    meta = _scheme_meta().get(scheme_id)
    if not rec or not meta:
        raise HTTPException(404, "scheme not found")
    n = rec.get("normalized", {})
    mem = _get_mem(_sid(x_session_id)) or {}
    return {
        **_card(meta),
        "details": n.get("details"), "benefits": n.get("benefits"),
        "eligibility": n.get("eligibility"), "documents": n.get("documents"),
        "application": n.get("application"), "tags": n.get("tags"),
        "official_url": MYSCHEME_URL.format(scheme_id),
        "verdict": chat.store.verdict(scheme_id, mem.get("attributes") or {},
                                      mem.get("documents_held")),
    }


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/app/")


app.mount("/extractor", StaticFiles(directory="static/extractor", html=True),
          name="extractor")
app.mount("/chat", StaticFiles(directory="static/chat", html=True), name="chat")
app.mount("/app", StaticFiles(directory="static/app", html=True), name="app")
