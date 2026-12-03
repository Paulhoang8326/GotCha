# Product Specification v3.0 — Embedded AI Agent (scope freeze)
**Decision approved 03/12/2026:** Gotcha is a Web-first, integration-ready AI anti-scam agent. The agent is the product; standalone web and a minimal embedded chat playground are access points to the same experience. Browser extension is optional P1; native MoMo integration is roadmap only.

## Product vision
Think before you pay. Help Vietnamese users understand a suspicious payment request, verify its details and decide what to do before sending money or sensitive information. Initial users: online shoppers, peer-to-peer payments, new recipients and less experienced users. USP: evidence-grounded contextual guidance + deterministic payment verification within one session, not just a chatbot/risk score. No claim of fraud detection certainty or real MoMo access.

## P0 scope and UX
- V3-01 Shared Agent UI: mobile-first, one main workspace, natural-language entry, editable text, examples secondary. Reusable agent panel (side panel desktop, bottom sheet mobile), Vietnamese, clear loading/error/reset.
- V3-02 Contextual analysis: preview/minimize authorized anonymized text before explicit permission; real Gemini via existing pipeline; risk signals, exact evidence from redacted input, curated RAG sources and uncertainty. No automatic scanning or uploads.
- V3-03 Guided conversation: follow-up questions reference the same authorized case; clarify missing facts, propose safe next steps and draft verification replies that the user can edit/copy. Do not invent facts or send messages. If a follow-up requires new data, preview and consent again; implement minimal bounded session state, no new database. No free-form bypass of evidence/consent gate. If multi-turn model support is absent, implement and test it; do not present static answers as live AI.
- V3-04 Payment verification: agent offers relevant verification only when useful; suggest intent from evidence, require user confirmation, enter independent draft, compare amount VND/recipient/purpose using existing deterministic endpoints. Missing fields = insufficient context; matched fields do not prove safety. Actions: verify independently, correct draft, stop or acknowledge; never transfer money.
- V3-05 Integration Playground: small editable synthetic chat host (not a MoMo clone), visible shield tool button or message selection opens the SAME agent panel. Optional @Gotcha shortcut is private, not sent to chat. Keep simulated role-scoped dual consent, revocation and Limited Mode; no AI chat request until permitted, payment-only checks remain available. Synthetic trigger optional if already supported; no automatic transcript collection. Label host and roles simulated, not real integration.
- V3-06 Public release: fresh browser can enter unseen text without installing anything; real AI analysis plus at least one useful follow-up, payment mismatch/match, consent denial/revocation, error handling, reset and responsive checks. No fabricated test results. Keep text-only upload restriction enforced server-side.

## P1 / out of scope
Optional Chrome MV3 extension: user selects text, context menu opens side panel, preview/redact/authorize before sending; same API, no broad scanning or native mobile access. Only after P0 stable; install guide if built. No store publication required. Future: SDK/API partnerships, native MoMo integration, OCR after privacy review. No messaging app, wallet, real payments, login, new DB, broad platform adapters or autonomous actions.

## Core journey
Open Web → describe/paste authorized situation → preview & consent → analysis with evidence → ask follow-up / choose recommended action → confirm intent → compare independent proposed payment → guidance/outcome/reset.
Embedded path: synthetic host → click shield/select message → consent (both roles) → same agent panel → same actions. Denial/revocation → Limited Mode, no transcript or derived private context sent to provider. No payment needed for non-payment cases.

## Technical baseline and release gates
Reuse FastAPI + HTML/CSS/JS + Gemini structured output + evidence validator + RAG + payment rules. Existing endpoints POST /analyze, /intent/confirm, /payment/check, GET /health; sandbox API differs between develop and PR #24. PR #24 (5828dcd, draft) adds role tokens, transcript digest, revocation/reset and rate limits; retain and verify, do not merge blindly. New agent follow-up contract must be documented and tested before implementation; preserve existing routes. Do not expose secrets, raw prompts, or private state; no-store; bounded input/turns; reset clears context; reject injection and invalid model responses. No claims of zero retention. PR #24 reports 110 tests + 14 subtests with stub browser tests; live model on target commit not confirmed by this review.

## Acceptance criteria (v3 release gate)
- V3-AC01 fresh public URL accepts new authorized text; live provider result (not fixture).
- V3-AC02 exact evidence and sourced patterns; uncertainty; benign and ambiguous inputs not treated as confirmed fraud.
- V3-AC03 follow-up uses same case, does not hallucinate, handles missing data; draft reply editable/copyable and never auto-sent.
- V3-AC04 confirmed 500k vs independently entered 5m and changed recipient flagged; match/insufficient context handled.
- V3-AC05 host tool opens shared agent; no fake native integration; desktop and mobile.
- V3-AC06 no chat provider call on denied/pending/revoked/scope change; role/session isolation; limited mode available; reset clears private context.
- V3-AC07 provider error/timeout/rate limit and invalid input honest; no safe default; uploads disabled server-side.
- V3-AC08 public fresh-session end-to-end, regression, actual metrics only; no post-deadline changes per prior contest brief.
Retain all applicable v2 privacy/test controls. No new feature may displace live deployment and submission.

## Execution & backlog (GitHub Issues is canonical)
| Priority | Issues | Owner/workstream | Deliverable |
| --- | --- | --- | --- |
| P0 | #7 #8 #9 | Văn | Shared agent workspace/panel, authorized entry, evidence & action UI |
| P0 | #4 #5 #20 + new follow-up task | Hoàng | Real grounded analysis, RAG, bounded follow-up & action contract |
| P0 | #3 #2 #21 | Paul + Văn | Reuse matching, contract, role-scoped consent/privacy |
| P0 | #16 | Văn + Paul | Minimal host playground reusing agent, not MoMo replica |
| P0 | #10 #11 #6 #12 | All / Paul deploy | End-to-end, real provider evaluation, regression, public release |
| P0 | #13 #14 | All | Pitch, video, guide, source ZIP and submission |
| P1 | new extension task | Unassigned | Optional selected-text side panel after P0 |
| Deferred | #15 | — | OCR/uploads disabled |
Existing completed issues retain history; new scope goes into a new or reopened work item only when required. Owner names are existing workstreams/proposed, not new GitHub assignments.

## Demo & submission
Hero: new editable shopping deposit conversation → live agent evidence → ask what to verify → draft reply → confirmed 500k vs 5m mismatch → outcome. Then show small embedded host tool opening same agent and denied-consent Limited Mode; benign case / fresh input. Label simulation; no claimed money saved. Three-minute video tells user journey, not module inventory. Web URL is primary submission, not extension ZIP. Freeze P0 first, verify live public build before recording; retain submission checklist and internal 21:00 / official 23:59:59 ICT deadlines from v2 (confirm official rules before submit).

Source of truth: https://app.notion.com/p/428fb05f1e5b814da6fed973c6cd6661
