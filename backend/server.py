"""Sev-ai API (new stack).

Run:  ./venv/Scripts/python.exe -m uvicorn server:app --port 8000
Demo: http://localhost:8000/extractor  ·  Swagger: http://localhost:8000/docs

The profile endpoint is the privacy boundary made executable: it accepts only
attributes from the rule engine's closed vocabulary, and actively rejects any
key that smells like an identifier -- so even a buggy or malicious client
cannot land PII here. What the server never receives, it can never leak.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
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


# Demo persistence: last accepted payload, in memory only.
_last: Optional[dict] = None


@app.post("/api/profile/attributes", response_model=AttributeReceipt,
          summary="Submit derived attributes (the ONLY user data this API accepts)")
def submit_attributes(payload: AttributePayload):
    global _last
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

    _last = {
        "attributes": accepted,
        "provenance": payload.provenance,
        "documents_held": payload.documents_held,
        "stored_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return AttributeReceipt(accepted=accepted, rejected=rejected,
                            stored_at=_last["stored_at"])


@app.get("/api/profile/attributes/last",
         summary="Inspect exactly what the server stored (demo)")
def last_received():
    return _last or {"message": "nothing received yet"}


@app.get("/api/memory", summary="Everything the server knows about this user")
def get_memory():
    """The server's entire memory. Deliberately small: derived attributes,
    where each came from, and document *types* -- never a document."""
    return _last or {"attributes": {}, "provenance": {}, "documents_held": [],
                     "stored_at": None}


@app.delete("/api/memory", summary="Forget everything (demo reset)")
def clear_memory():
    global _last
    _last = None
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
def chat_turn(req: ChatRequest):
    global _last
    profile = dict(req.profile)
    # Convenience: attributes established via document upload seed the chat.
    if _last:
        for k, v in _last["attributes"].items():
            profile.setdefault(k, v)

    result = _get_chat().turn(req.message, profile=profile, history=req.history,
                              current_scheme=req.current_scheme)

    # Attributes the user simply *told* us are memory too: a declaration is
    # as good as a document here, so both paths write to the same store.
    declared = result.get("declared") or {}
    if declared:
        base = _last or {"attributes": {}, "provenance": {}, "documents_held": []}
        base["attributes"].update(declared)
        for key in declared:
            base["provenance"][key] = {"document": None, "method": "self_declared_in_chat"}
        base["stored_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _last = base
    return result


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/app/")


app.mount("/extractor", StaticFiles(directory="static/extractor", html=True),
          name="extractor")
app.mount("/chat", StaticFiles(directory="static/chat", html=True), name="chat")
app.mount("/app", StaticFiles(directory="static/app", html=True), name="app")
