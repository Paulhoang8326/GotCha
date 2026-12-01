from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai.pipeline import analyze_messages
from ai.provider import (
    ChatProvider,
    ModelOutputError,
    OpenAICompatibleProvider,
    ProviderConfigurationError,
    ProviderError,
)
from ai.risk import RiskLevel, VerificationStep, assess_risk
from ai.schemas import MAX_CONVERSATION_CHARS, AnalysisResult, Conversation, Message


class TranscriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transcript: str = Field(min_length=1, max_length=MAX_CONVERSATION_CHARS)

    def to_conversation(self) -> Conversation:
        lines = [line for line in self.transcript.splitlines() if line.strip()]
        return Conversation(messages=[
            Message(id=f"m{index}", text=line)
            for index, line in enumerate(lines, start=1)
        ])


class AnalyzeResponse(AnalysisResult):
    risk_level: RiskLevel
    recommendations: list[VerificationStep]


def create_app(provider: ChatProvider | None = None) -> FastAPI:
    app = FastAPI(title="ScamJourney Analysis API", version="0.1.0")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": {"code": "invalid_input", "message": "Hội thoại không hợp lệ."}},
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/analyze", response_model=AnalyzeResponse)
    def analyze(body: TranscriptRequest | Conversation) -> AnalyzeResponse:
        try:
            conversation = body.to_conversation() if isinstance(body, TranscriptRequest) else body
        except ValidationError:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_input", "message": "Hội thoại không hợp lệ."},
            ) from None

        try:
            model = provider if provider is not None else OpenAICompatibleProvider.from_env()
            result = analyze_messages(conversation.messages, model)
        except ModelOutputError:
            raise HTTPException(
                status_code=502,
                detail={"code": "invalid_model_output", "message": "Chưa nhận được phân tích hợp lệ."},
            ) from None
        except (ProviderConfigurationError, ProviderError):
            raise HTTPException(
                status_code=503,
                detail={"code": "analysis_unavailable", "message": "Tạm thời chưa thể phân tích hội thoại."},
            ) from None

        assessment = assess_risk(result)
        return AnalyzeResponse(
            status=result.status,
            timeline=result.timeline,
            signals=result.signals,
            risk_level=assessment.level,
            recommendations=assessment.recommendations,
        )

    return app


app = create_app()
