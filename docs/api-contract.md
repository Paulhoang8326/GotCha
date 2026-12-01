# AI analysis API contract

The FastAPI app (`ai.api:app`) serves the web interface at `GET /` and the API on the same origin. The model key is configured in the API process.

## Request

`POST /analyze` accepts JSON. Paste plain text with one message per line:

```json
{"transcript":"A: Em đã đối chiếu tên người nhận với hợp đồng.\nB: Khoản thanh toán đã thống nhất sẽ đến hạn ngày mai."}
```

Alternatively, supply `messages` with `id` and `text`, plus optional `speaker` and `timestamp`. Send the oldest message first. IDs are unique within a request. Input is limited to 100 nonblank messages, 6,000 characters per message and 30,000 characters of message text. For a transcript, the API creates `m1`, `m2` and subsequent IDs from nonblank lines.

## Prepare an uploaded conversation

`POST /transcribe` accepts `{"files":[{"name":"conversation.txt","data":"BASE64"}]}`. Use ordinary base64 without a data URL prefix. The response is `{"transcript":"…"}`. The web UI shows this text for review and editing before the user submits it to `/analyze`.

- Supported uploads include 1–4 PNG, JPG, JPEG or WebP files, or a single PDF, TXT, CSV or JSON file. Send images in chronological order. Each file can be at most 4 MiB and all files combined at most 10 MiB.
- TXT, CSV and JSON use UTF-8. CSV recognizes a `text`, `content` or `message` column, optionally with `sender` or `speaker`. JSON accepts a text array, an array of message objects or an object containing `messages`.
- The server parses text documents locally and sends images and PDFs to Gemini for transcription. The output is subject to the conversation limits above.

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
| 422 | `invalid_file` | Show the safe validation message for the file. |
| 502 | `invalid_model_output` | Show that no usable analysis was returned and allow a retry. |
| 503 | `analysis_unavailable` | Show that analysis is temporarily unavailable and allow a retry. |

`GET /health` checks that the API is running. Use a fresh synthetic `POST /analyze` to check model readiness after deployment.
