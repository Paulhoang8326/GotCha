"""Temporary PR #28 runtime probe, with fixed outputs and no credential logging."""

import json
import os
from urllib.error import HTTPError
from urllib.request import Request

from .gemini import _OPENER, _PROVIDER_REASONS


def classify(error):
    text = str(error.get("message", "")).lower()
    checks = (
        ("location_free_tier", ("free tier for gemini api is not available in your country", "free tier is not available in your country")),
        ("location_unsupported", ("user location is not supported", "location is not supported", "region is not supported")),
        ("verification_required", ("must be verified", "verification required", "verify your account", "verify the project")),
        ("project_ineligible", ("not eligible", "project has been denied", "project is not permitted", "project is not allowed")),
        ("api_key_policy", ("not allowed by policy", "standard api key", "authorization api key")),
        ("billing_precondition", ("billing", "prepay", "credit balance")),
        ("model_access", ("not found for api version", "not supported for generatecontent", "model is not available", "model is unavailable")),
    )
    for label, phrases in checks:
        if any(phrase in text for phrase in phrases):
            return label
    return "unclassified"


def probe(label, url, key, payload=None):
    data = json.dumps(payload).encode() if payload else None
    request = Request(url, data=data, headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    try:
        with _OPENER.open(request, timeout=8) as response:
            model_data = json.load(response) if label == "model_metadata" else {}
            supports_generation = "generateContent" in model_data.get("supportedGenerationMethods", [])
            print(f"GOTCHA_RELEASE_PROBE {label} http={response.status} generation_listed={supports_generation}", flush=True)
    except HTTPError as response:
        with response:
            error = json.loads(response.read(8192)).get("error", {}) if response.code >= 400 else {}
            allowed = _PROVIDER_REASONS | {"FREE_TIER_VERIFICATION_REQUIRED", "ACCESS_TOKEN_TYPE_UNSUPPORTED"}
            reasons = [error.get("status")] + [entry.get("reason") for entry in error.get("details", []) if isinstance(entry, dict)]
            labels = ",".join(sorted({item for item in reasons if isinstance(item, str) and item in allowed}))
            print(f"GOTCHA_RELEASE_PROBE {label} http={response.code} reason={labels} class={classify(error)}", flush=True)


def main():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "").strip()
    key_type = "authorization" if key.startswith("AQ.") else "standard" if key.startswith("AIza") else "other"
    print(
        f"GOTCHA_RELEASE_PROBE configured_model={model == 'gemini-3.1-flash-lite'} "
        f"gemini_key_present={bool(key)} key_type={key_type} "
        f"fallback_key_present={bool(os.getenv('LLM_API_KEY'))} fallback_model_present={bool(os.getenv('LLM_MODEL'))}",
        flush=True,
    )
    if not key or model != "gemini-3.1-flash-lite":
        return
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite"
    for label, endpoint, payload in (
        ("model_metadata", url, None),
        ("minimal_generate", url + ":generateContent", {"contents": [{"parts": [{"text": "Reply with OK."}]}]}),
    ):
        try:
            probe(label, endpoint, key, payload)
        except Exception as error:
            name = type(error).__name__
            print(f"GOTCHA_RELEASE_PROBE {label} no_result={name}", flush=True)


if __name__ == "__main__":
    main()
