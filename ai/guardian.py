"""Small, server-side payment intent and simulated consent state."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from secrets import compare_digest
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


Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
POLICY_VERSION = "2.0"
CONSENT_PURPOSE = "private_risk_analysis"


class SessionRequest(StrictRequest):
    scope_digest: Digest


class SessionAccess(StrictRequest):
    session_id: Token
    role_token: Token


class Consent(SessionAccess):
    participant: Literal["buyer", "seller"]
    granted: StrictBool


class SandboxAnalysis(SessionAccess):
    transcript: str = Field(min_length=1, max_length=30000)


@dataclass
class ConsentState:
    scope_digest: str
    buyer_token: str = field(default_factory=lambda: token_urlsafe(32))
    seller_token: str = field(default_factory=lambda: token_urlsafe(32))
    buyer: bool = False
    seller: bool = False
    revision: int = 0
    consent_times: dict = field(default_factory=dict)
    purpose: str = CONSENT_PURPOSE
    policy_version: str = POLICY_VERSION

    def authorize(self, token, participant):
        expected = self.buyer_token if participant == "buyer" else self.seller_token
        if not compare_digest(expected.encode(), token.encode()):
            fail(403, "access_denied", "Vai trò này không có quyền thực hiện yêu cầu.")

    @property
    def both_granted(self) -> bool:
        return self.buyer and self.seller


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

    def discard(self, key):
        with self.lock:
            self.items.pop(key, None)

    def consent(self, key, token, participant, granted):
        with self.lock:
            state = self._get(key)
            state.authorize(token, participant)
            setattr(state, participant, granted)
            state.consent_times[participant] = datetime.now(timezone.utc).isoformat()
            if not granted:
                state.revision += 1
            return state.both_granted

    def require_consent(self, key, token, digest, *, revision: int | None = None) -> int:
        with self.lock:
            state = self._get(key)
            state.authorize(token, "buyer")
            if not compare_digest(state.scope_digest, digest):
                fail(403, "scope_changed", "Phạm vi hội thoại đã thay đổi. Hãy tạo phiên và xin lại quyền.")
            if not state.both_granted or (revision is not None and revision != state.revision):
                fail(403, "consent_required", "Cần sự đồng ý của cả hai bên mô phỏng.")
            return state.revision

    def reset(self, key, token):
        with self.lock:
            state = self._get(key)
            state.authorize(token, "buyer")
            del self.items[key]


def normalize(value):
    return " ".join(value.split()).lower() if isinstance(value, str) else value


def build_router(analyze_transcript, *, ttl_seconds=900, sessions=None, forget_session=None):
    router = APIRouter()
    intents = EphemeralStore(ttl_seconds)
    sessions = sessions if sessions is not None else EphemeralStore(ttl_seconds)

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
    def session(body: SessionRequest):
        state = ConsentState(scope_digest=body.scope_digest)
        return {"session_id": sessions.create(state), "buyer_token": state.buyer_token,
                "seller_token": state.seller_token, "purpose": state.purpose,
                "policy_version": state.policy_version}

    @router.post("/sandbox/reset")
    def reset(body: SessionAccess):
        sessions.reset(body.session_id, body.role_token)
        if forget_session:
            forget_session(body.session_id)
        return {"status": "reset"}

    @router.post("/sandbox/consent")
    def consent(body: Consent):
        both = sessions.consent(body.session_id, body.role_token, body.participant, body.granted)
        if not body.granted and forget_session:
            forget_session(body.session_id)
        return {"mode": "full" if both else "limited", "both_granted": both}

    @router.post("/sandbox/analyze")
    def sandbox_analyze(body: SandboxAnalysis):
        digest = sha256(body.transcript.encode("utf-8")).hexdigest()
        revision = sessions.require_consent(body.session_id, body.role_token, digest)
        result = analyze_transcript(body.transcript)
        sessions.require_consent(body.session_id, body.role_token, digest, revision=revision)
        return result

    return router
