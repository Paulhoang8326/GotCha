from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai.guardian import build_router
from ai.knowledge import SimilarPattern, context_prompt, minimize_messages, retrieve_patterns
from ai.http_limits import LimitInputBody
from ai.model_config import get_analysis_provider
from ai.pipeline import analyze_messages
from ai.provider import ChatProvider, ModelOutputError, ProviderError
from ai.risk import RiskLevel, VerificationStep, assess_risk
from ai.schemas import MAX_CONVERSATION_CHARS, AnalysisResult, Conversation, Message


FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
ASSETS = {
    "app.css": FRONTEND / "app.css",
    "app.js": FRONTEND / "app.js",
    "hero.webp": FRONTEND / "assets" / "hero.webp",
}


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
    similar_patterns: list[SimilarPattern] = Field(default_factory=list)


def create_app(provider: ChatProvider | None = None) -> FastAPI:
    app = FastAPI(title="Gotcha!", version="0.2.0")
    app.add_middleware(LimitInputBody)

    @app.middleware("http")
    async def set_response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.rstrip("/") in {"/analyze", "/transcribe"} or request.url.path.startswith(("/intent/", "/payment/", "/sandbox/")):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": {"code": "invalid_input", "message": "Dữ liệu đầu vào không hợp lệ."}},
        )

    @app.exception_handler(ProviderError)
    async def provider_failure(_request: Request, error: ProviderError) -> JSONResponse:
        if isinstance(error, ModelOutputError):
            return JSONResponse(
                {"detail": {"code": "invalid_model_output", "message": "AI chưa trả về kết quả hợp lệ."}},
                status_code=502,
            )
        return JSONResponse(
            {"detail": {"code": "analysis_unavailable", "message": "Tạm thời chưa kết nối được dịch vụ AI."}},
            status_code=503,
        )

    @app.get("/", include_in_schema=False)
    def homepage() -> FileResponse:
        return FileResponse(FRONTEND / "index.html", media_type="text/html")

    @app.get("/assets/{filename}", include_in_schema=False)
    def asset(filename: str) -> FileResponse:
        path = ASSETS.get(filename)
        if path is None or not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path)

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

        model = provider if provider is not None else get_analysis_provider()
        messages = minimize_messages(conversation.messages)
        patterns = retrieve_patterns(messages)
        result = analyze_messages(messages, model, context=context_prompt(patterns))
        assessment = assess_risk(result)
        return AnalyzeResponse(
            status=result.status,
            timeline=result.timeline,
            signals=result.signals,
            risk_level=assessment.level,
            recommendations=assessment.recommendations,
            similar_patterns=patterns,
        )

    @app.post("/transcribe", include_in_schema=False)
    def reject_upload() -> None:
        raise HTTPException(
            status_code=403,
            detail={"code": "uploads_disabled", "message": "Tính năng tải tệp đã tắt. Hãy dán nội dung hội thoại."},
        )

    app.include_router(build_router(lambda transcript: analyze(TranscriptRequest(transcript=transcript))))
    return app


app = create_app()
