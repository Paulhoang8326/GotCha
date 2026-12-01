"""Conversation input and evidence-grounded analysis models."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator


MAX_CONVERSATION_CHARS = 30_000


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=6_000)
    speaker: str | None = Field(default=None, max_length=200)
    timestamp: str | None = Field(default=None, max_length=100)

    @field_validator("id", "text")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must contain non-whitespace characters")
        return value


class Conversation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[Message] = Field(min_length=1, max_length=100)

    @field_validator("messages")
    @classmethod
    def validate_messages(cls, messages: list[Message]) -> list[Message]:
        if len({message.id for message in messages}) != len(messages):
            raise ValueError("message IDs must be unique")
        if sum(len(message.text) for message in messages) > MAX_CONVERSATION_CHARS:
            raise ValueError(f"conversation text must have at most {MAX_CONVERSATION_CHARS} characters")
        return messages


class Phase(StrEnum):
    CONTACT = "contact"
    CONTEXT = "context"
    PRESSURE = "pressure"
    SENSITIVE_REQUEST = "sensitive_request"
    PAYMENT_REQUEST = "payment_request"
    VERIFICATION = "verification"
    OTHER = "other"


class ActionStatus(StrEnum):
    REQUESTED = "requested"
    REPORTED = "reported"
    UNCLEAR = "unclear"


class SignalKind(StrEnum):
    PAYMENT_REQUEST = "payment_request"
    URGENCY = "urgency"
    SECRECY = "secrecy"
    OTP_REQUEST = "otp_request"
    RECIPIENT_CHANGE = "recipient_change"
    IDENTITY_CLAIM = "identity_claim"
    UPFRONT_FEE = "upfront_fee"
    UNVERIFIED_CHANNEL = "unverified_channel"


class RawTimelineEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phase: Phase
    description: str
    action_status: ActionStatus
    message_ids: list[str]


class RawSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: SignalKind
    explanation: str
    message_ids: list[str]


class RawAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timeline: list[RawTimelineEvent]
    signals: list[RawSignal]
    needs_more_context: StrictBool


class Evidence(BaseModel):
    message_id: str
    quote: str


class TimelineEvent(BaseModel):
    phase: Phase
    description: str
    action_status: ActionStatus
    evidence: list[Evidence]


class Signal(BaseModel):
    kind: SignalKind
    explanation: str
    evidence: list[Evidence]


class AnalysisResult(BaseModel):
    status: Literal["analyzed", "insufficient_context"]
    timeline: list[TimelineEvent]
    signals: list[Signal]
