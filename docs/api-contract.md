# AI analysis API contract

The reference FastAPI app (`ai.api:app`) offers this interface for frontend and backend integration. A Next.js server route can forward the request and present the result. The model key is configured in the API process.

## Request

`POST /analyze` accepts JSON. Paste plain text with one message per line:

```json
{"transcript":"A: Em đã đối chiếu tên người nhận với hợp đồng.\nB: Khoản thanh toán đã thống nhất sẽ đến hạn ngày mai."}
```

Alternatively, supply `messages` with `id` and `text`, plus optional `speaker` and `timestamp`. Send the oldest message first. IDs are unique within a request. Input is limited to 100 nonblank messages, 6,000 characters per message and 30,000 characters of message text. For a transcript, the API creates `m1`, `m2` and subsequent IDs from nonblank lines.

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
| 422 | `invalid_input` | Ask the user to check the input format and length. |
| 502 | `invalid_model_output` | Show that no usable analysis was returned and allow a retry. |
| 503 | `analysis_unavailable` | Show that analysis is temporarily unavailable and allow a retry. |

`GET /health` checks that the API is running. Use a fresh synthetic `POST /analyze` to check model readiness after deployment.
