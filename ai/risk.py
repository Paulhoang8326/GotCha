from enum import StrEnum

from pydantic import BaseModel

from ai.schemas import AnalysisResult, SignalKind


class RiskLevel(StrEnum):
    INSUFFICIENT_CONTEXT = "insufficient_context"
    NO_INDICATORS_FOUND = "no_indicators_found"
    VERIFY = "verify"
    PAUSE = "pause"


class VerificationStep(BaseModel):
    code: str
    text: str


class RiskAssessment(BaseModel):
    level: RiskLevel
    recommendations: list[VerificationStep]


PAUSE_PAYMENT = VerificationStep(
    code="pause_payment",
    text="Tạm dừng chuyển tiền cho đến khi xác minh được yêu cầu.",
)
VERIFY_INDEPENDENTLY = VerificationStep(
    code="verify_independently",
    text="Xác minh qua số liên hệ bạn đã lưu hoặc kênh chính thức do bạn tự mở.",
)
KEEP_CODES_PRIVATE = VerificationStep(
    code="keep_codes_private",
    text="Giữ kín mã xác thực, mã PIN và mật khẩu.",
)
ADD_CONTEXT = VerificationStep(
    code="add_context",
    text="Bổ sung đoạn trao đổi liên quan sau khi che thông tin cá nhân.",
)
CHECK_DETAILS = VerificationStep(
    code="check_details",
    text="Đối chiếu người nhận và mục đích thanh toán trước khi quyết định.",
)

REVIEW_SIGNALS = frozenset({
    SignalKind.RECIPIENT_CHANGE,
    SignalKind.SECRECY,
    SignalKind.UNVERIFIED_CHANNEL,
    SignalKind.UPFRONT_FEE,
})


def assess_risk(result: AnalysisResult) -> RiskAssessment:
    kinds = {signal.kind for signal in result.signals if signal.evidence}
    requests_payment = SignalKind.PAYMENT_REQUEST in kinds

    if SignalKind.OTP_REQUEST in kinds:
        return RiskAssessment(
            level=RiskLevel.PAUSE,
            recommendations=[PAUSE_PAYMENT, KEEP_CODES_PRIVATE, VERIFY_INDEPENDENTLY],
        )

    if requests_payment and kinds.intersection({SignalKind.SECRECY, SignalKind.RECIPIENT_CHANGE}):
        return RiskAssessment(
            level=RiskLevel.PAUSE,
            recommendations=[PAUSE_PAYMENT, VERIFY_INDEPENDENTLY],
        )

    if kinds.intersection(REVIEW_SIGNALS) or (requests_payment and SignalKind.URGENCY in kinds):
        return RiskAssessment(level=RiskLevel.VERIFY, recommendations=[VERIFY_INDEPENDENTLY])

    if result.status == "insufficient_context":
        return RiskAssessment(
            level=RiskLevel.INSUFFICIENT_CONTEXT,
            recommendations=[ADD_CONTEXT, VERIFY_INDEPENDENTLY],
        )

    return RiskAssessment(level=RiskLevel.NO_INDICATORS_FOUND, recommendations=[CHECK_DETAILS])
