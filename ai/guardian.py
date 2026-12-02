"""Small, server-side payment intent and simulated consent state."""
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Amount = Annotated[int, Field(strict=True, gt=0, le=10**15)]
Token = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Intent(StrictRequest):
    purpose: Text
    amount_vnd: Amount
    recipient: Text


class Payment(StrictRequest):
    intent_id: Token
    purpose: Text | None = None
    amount_vnd: Amount | None = None
    recipient: Text | None = None


class Consent(StrictRequest):
    session_id: Token
    participant: Literal["buyer", "seller"]
    granted: StrictBool


class SandboxAnalysis(StrictRequest):
    session_id: Token
    transcript: str = Field(min_length=1, max_length=30000)


def fail(status: int, code: str, message: str):
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


class EphemeralStore:
    """Bounded per-app memory; opaque IDs are bearer capabilities."""
    def __init__(self, ttl_seconds=900, capacity=1000):
        self.ttl = ttl_seconds
        self.capacity = capacity
        self.items = {}
        self.lock = Lock()

    def _prune(self):
        now = monotonic()
        for key, (expires, _) in list(self.items.items()):
            if expires <= now:
                del self.items[key]

    def create(self, value):
        with self.lock:
            self._prune()
            if len(self.items) >= self.capacity:
                fail(503, "state_unavailable", "Vui lòng thử lại sau.")
            key = token_urlsafe(32)
            self.items[key] = (monotonic() + self.ttl, value)
            return key

    def _get(self, key):
        self._prune()
        if key not in self.items:
            fail(404, "state_not_found", "Phiên hoặc ý định đã hết hạn hoặc không tồn tại.")
        return self.items[key][1]

    def read(self, key):
        with self.lock:
            return self._get(key)

    def consent(self, key, participant, granted):
        with self.lock:
            state = self._get(key)
            state[participant] = granted
            return all(state.values())

    def allowed(self, key):
        with self.lock:
            return all(self._get(key).values())


def normalize(value):
    return " ".join(value.split()).casefold() if isinstance(value, str) else value


def build_router(analyze_transcript, *, ttl_seconds=900):
    router = APIRouter()
    intents = EphemeralStore(ttl_seconds)
    sessions = EphemeralStore(ttl_seconds)

    @router.post("/intent/confirm")
    def confirm(body: Intent):
        intent_id = intents.create(body.model_copy())
        return {"intent_id": intent_id, **body.model_dump()}

    @router.post("/payment/check")
    def check(body: Payment):
        intent = intents.read(body.intent_id)
        mismatches = []
        missing = False
        for field in ("amount_vnd", "recipient", "purpose"):
            expected, actual = getattr(intent, field), getattr(body, field)
            if actual is None:
                missing = True
            elif normalize(expected) != normalize(actual):
                mismatches.append({"field": field, "expected": expected, "actual": actual})
        if mismatches:
            status, action = "mismatch", "pause"
        elif missing:
            status, action = "insufficient_context", "verify"
        else:
            status, action = "match", "verify"
        return {"status": status, "mismatches": mismatches, "recommended_action": action}

    @router.post("/sandbox/session")
    def session():
        return {"session_id": sessions.create({"buyer": False, "seller": False})}

    @router.post("/sandbox/consent")
    def consent(body: Consent):
        both = sessions.consent(body.session_id, body.participant, body.granted)
        return {"mode": "full" if both else "limited", "both_granted": both}

    @router.post("/sandbox/analyze")
    def sandbox_analyze(body: SandboxAnalysis):
        if not sessions.allowed(body.session_id):
            fail(403, "consent_required", "Cần sự đồng ý của cả hai bên mô phỏng.")
        # No transcript persistence; authorization is checked for each new call.
        return analyze_transcript(body.transcript)

    return router
