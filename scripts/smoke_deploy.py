"""Smoke-test a Gotcha service using synthetic data only.

Usage: python scripts/smoke_deploy.py https://YOUR-SERVICE.onrender.com
Makes one analysis and one follow-up request. No client-side API key needed.
"""
from hashlib import sha256
import argparse
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("--without-provider", action="store_true", help="Verify the explicit unavailable response in a container without credentials")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        parser.error("Use HTTPS for remote services.")

    def call(path, body=None, expected=200):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=120) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status, raw = error.code, error.read()
        if status != expected:
            raise RuntimeError(f"{path}: expected HTTP {expected}, got {status}")
        result = json.loads(raw)
        print(f"PASS {path} ({status})")
        return result

    assert call("/health")["status"] == "ok"
    intent = {"purpose": "Dat coc mua hang", "amount_vnd": 500000, "recipient": "demo-shop"}
    key = call("/intent/confirm", intent)["intent_id"]
    mismatch = call("/payment/check", {**intent, "intent_id": key, "amount_vnd": 5000000})
    assert mismatch["status"] == "mismatch" and mismatch["recommended_action"] == "pause"
    text = "A: Xin xac minh."
    session = call("/sandbox/session", {"scope_digest": sha256(text.encode()).hexdigest()})
    buyer = {"session_id": session["session_id"], "role_token": session["buyer_token"]}
    seller = {**buyer, "role_token": session["seller_token"]}
    denied = call("/sandbox/analyze", {**buyer, "transcript": text}, 403)
    assert denied["detail"]["code"] == "consent_required"
    call("/payment/check", {**intent, "intent_id": key})
    disabled = call("/transcribe", {}, 403)
    assert disabled["detail"]["code"] == "uploads_disabled"
    call("/sandbox/consent", {**buyer, "participant": "buyer", "granted": True})
    call("/sandbox/consent", {**seller, "participant": "seller", "granted": True})
    call("/sandbox/analyze", {**seller, "transcript": text}, 403)
    call("/sandbox/reset", buyer)
    call("/sandbox/analyze", {**buyer, "transcript": text}, 404)
    assert call("/agent/preview", {"transcript": "Email: buyer@example.test"})["transcript"] == "Email: [EMAIL]"
    assert call("/agent/case", {"transcript": text}, 403)["detail"]["code"] == "consent_required"
    request = {
        "authorized": True,
        "transcript": "Người mua: Tôi đồng ý đặt cọc 500.000 đồng.\nNgười bán: Đổi người nhận, chuyển ngay 5.000.000 đồng, chỉ còn 5 phút.",
    }
    if args.without_provider:
        assert call("/agent/case", request, 503)["detail"]["code"] == "analysis_unavailable"
        return
    case = call("/agent/case", request)
    result = case["analysis"]
    assert result["risk_level"] in {"insufficient_context", "no_indicators_found", "verify", "pause"}
    assert isinstance(result["timeline"], list) and isinstance(result["recommendations"], list)
    follow_up = call("/agent/follow-up", {"case_id": case["case_id"], "action": "verify"})
    assert follow_up["answer"].strip() and follow_up["turns_left"] == 3
    assert all(evidence["quote"] in request["transcript"] for evidence in follow_up["evidence"])
    call("/agent/reset", {"case_id": case["case_id"]})
    print("Smoke checks passed. Review the real-model guidance for usefulness separately.")


if __name__ == "__main__":
    main()
