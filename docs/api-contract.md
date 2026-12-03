# AI analysis API contract

The FastAPI app (`ai.api:app`) serves the web interface at `GET /` and the API on the same origin. The model key is configured in the API process.

## Request

`POST /analyze` accepts JSON. Paste plain text with one message per line:

```json
{"transcript":"A: Em đã đối chiếu tên người nhận với hợp đồng.\nB: Khoản thanh toán đã thống nhất sẽ đến hạn ngày mai."}
```

Alternatively, supply `messages` with `id` and `text`, plus optional `speaker` and `timestamp`. Send the oldest message first. IDs are unique within a request. Input is limited to 100 nonblank messages, 6,000 characters per message and 30,000 characters of message text. For a transcript, the API creates `m1`, `m2` and subsequent IDs from nonblank lines.

## Text-only public MVP

Paste a transcript into the web interface or send text to `/analyze`. The legacy `POST /transcribe` endpoint returns HTTP 403 with `detail.code=uploads_disabled` before reading the request body.

## Example response

The following fixture illustrates a routine payment mentioned in a conversation, with an example model response already resolved to source text.

```json
{
  "status": "analyzed",
  "timeline": [
    {
      "phase": "verification",
      "description": "Một người cho biết đã đối chiếu tên người nhận với hợp đồng.",
      "action_status": "reported",
      "evidence": [{"message_id": "m1", "quote": "A: Em đã đối chiếu tên người nhận với hợp đồng."}]
    }
  ],
  "signals": [],
  "risk_level": "no_indicators_found",
  "recommendations": [
    {"code": "check_details", "text": "Đối chiếu người nhận và mục đích thanh toán trước khi quyết định."}
  ]
}
```

- `status` is `analyzed` or `insufficient_context`. The latter may include valid findings when some evidence was missing.
- `action_status` distinguishes a requested action (`requested`), an action described by a participant (`reported`) and unclear statements (`unclear`).
- `risk_level` is `insufficient_context`, `no_indicators_found`, `verify` or `pause`. All labels describe the evidence in this conversation. A `no_indicators_found` result provides no guarantee about the recipient or transaction.
- Display evidence and model descriptions as plain text. Show the fixed verification steps under `recommendations`; avoid opening links from the submitted transcript.

## Errors

Errors return `{ "detail": { "code": "...", "message": "..." } }`.

| HTTP | Code | UI behavior |
|---|---|---|
| 413 | `input_too_large` | Ask the user to reduce the request size. |
| 422 | `invalid_input` | Ask the user to check the input format and length. |
| 403 | `uploads_disabled` | Ask the user to paste the transcript into the text field. |
| 502 | `invalid_model_output` | Show that no usable analysis was returned and allow a retry. |
| 503 | `analysis_unavailable` | Show that analysis is temporarily unavailable and allow a retry. |

`GET /health` checks that the API is running. Use a fresh synthetic `POST /analyze` to check model readiness after deployment.


## Gotcha v2.0 payment and sandbox routes

Both `/analyze` and consent-gated `/sandbox/analyze` return `similar_patterns` (possibly empty), with `pattern_id`, `title`, `summary` and `source_url`. Entries are deterministic lexical matches from `ai/scam_patterns.json`; retrieved summaries augment the model prompt, but are not evidence and cannot prove fraud. The 200 evaluation cases remain separate. Before the provider call, best-effort masking removes recognizable email, phone, labelled account numbers and labelled secrets; speaker/timestamp metadata is dropped. Evidence quotes refer to the redacted source text with original message IDs. Users must still anonymize input, as masking is not exhaustive. The web UI requires explicit permission before sending text; sandbox consent controls are simulated, not real user authentication.

### Intent and payment
POST /intent/confirm
Request: {"purpose":"Đặt cọc","amount_vnd":500000,"recipient":"shop-a"}
Response: {"intent_id":"opaque-server-id","purpose":"Đặt cọc","amount_vnd":500000,"recipient":"shop-a"}

POST /payment/check
Request: {"intent_id":"opaque-server-id","amount_vnd":5000000,"recipient":"shop-a","purpose":"Đặt cọc"}
Response: {"status":"mismatch","mismatches":[{"field":"amount_vnd","expected":500000,"actual":5000000}],"recommended_action":"pause"}
Status: match, mismatch, insufficient_context. Match is not proof of safety. Positive integer VND amounts; normalize whitespace/case; do not equate distinct recipients. Unknown/expired intent must fail safely.

### Integration sandbox (simulation only)
The single-browser simulator creates a session with `POST /sandbox/session` and JSON field `scope_digest` (lowercase SHA-256 of the exact UTF-8 transcript). The response contains `session_id`, independent `buyer_token` and `seller_token` capabilities, the policy version and purpose. Keep tokens in memory. The simulator controls both roles for demonstration.

Each `POST /sandbox/consent` sends `session_id`, the participant’s `role_token`, `participant` and boolean `granted`. The server timestamps decisions. Only the buyer token can call `POST /sandbox/analyze` with the exact agreed transcript after both grants. Wrong role, changed scope or missing consent returns 403. Revocation discards pending results. Results are returned directly to the requester. `POST /sandbox/reset` takes the session ID and buyer token and deletes the session. Expired or deleted sessions return 404.

Payment checks work independently of chat permissions. Public POST quotas per client address per minute are 12 combined analysis requests and 120 other supported actions. Exhaustion returns HTTP 429 with `Retry-After`. State and quotas are per service process.

## Gotcha Agent v3 additions

The standalone workspace and the simulated chat host use the same Agent API. Existing v2 routes remain compatible.

| Route | Request | Response |
| --- | --- | --- |
| `POST /agent/preview` | `{transcript}` | `{transcript}` with the exact minimized lines used for analysis. No model call or saved case. |
| `POST /agent/case` | `{transcript, authorized: true}` on web, or `{transcript, sandbox: {session_id, role_token}}` in the playground | `{case_id, analysis, turns_left}` with the existing analysis shape. Embedded creation requires current buyer authorization and dual consent for the exact original transcript. |
| `POST /agent/follow-up` | `{case_id, action}`, plus `sandbox: {session_id, role_token}` for an embedded case. Actions are `verify`, `clarify`, `reply` and web-only `ask`. Ask additionally requires `question` (up to 600 characters) and `authorized: true`. | `{answer, missing_information, draft_reply, evidence, turns_left}`. Evidence quotes are resolved from the same minimized transcript. A draft is editable advice and is never sent. |
| `POST /agent/reset` | `{case_id}`, plus the same buyer access for an embedded case | `{status: "reset"}`. |

Cases expire 15 minutes after creation. At most four provider attempts per case, with one in flight at a time. The server retains minimized transcript and successful follow-up turns in process memory. Case IDs are private capabilities, never stored by the browser. Embedded denial, revocation and session reset invalidate associated cases. Embedded questions use predefined actions so no arbitrary new data is sent under an old consent scope. Edit the source and obtain consent again to add new facts.

Agent responses use `Cache-Control: no-store`. Invalid input is `422`, authorization or changed scope is `403`, missing/expired case is `404`, an in-flight turn is `409`, limits are `429`, invalid provider output is `502`, and unavailable provider/state is `503`. Errors retain the existing `{detail: {code, message}}` envelope. Preview and reset share the action limit. Case creation and follow-ups share the existing analysis limit.
