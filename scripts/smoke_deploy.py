"""Smoke-test a Gotcha service using synthetic data only.

Usage: python scripts/smoke_deploy.py https://YOUR-SERVICE.onrender.com
Makes one AI analysis request. No client-side API key needed.
"""
import argparse
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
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
    session = call("/sandbox/session", {})["session_id"]
    denied = call("/sandbox/analyze", {"session_id": session, "transcript": "A: Xin xac minh."}, 403)
    assert denied["detail"]["code"] == "consent_required"
    call("/payment/check", {**intent, "intent_id": key})
    disabled = call("/transcribe", {}, 403)
    assert disabled["detail"]["code"] == "uploads_disabled"
    result = call("/analyze", {"transcript": "Nguoi ban: Chuyển cọc 500.000 đồng ngay, chỉ còn 5 phút.\nNguoi mua: Tôi muốn xác minh thông tin người nhận trước."})
    assert result["risk_level"] in {"insufficient_context", "no_indicators_found", "verify", "pause"}
    assert isinstance(result["timeline"], list) and isinstance(result["recommendations"], list)
    print("Smoke checks passed. Review real-model evidence and quality separately.")


if __name__ == "__main__":
    main()
