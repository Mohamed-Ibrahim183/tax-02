# Roles, admin ingestion, statistics and the Groq LLM

## Roles

When the app opens, a bilingual (AR/EN, RTL-aware) screen asks the visitor to choose a role. The choice is remembered in
`localStorage` (`tax02.role`); the access token, when one is needed, is kept only for the browser tab (`sessionStorage`).
The **Switch role** button in the top bar reopens the screen. The embedded widget (`/?embed=1`, `embed.js`) is always the
customer experience.

| Role | Sees | Server routes (FastAPI dependencies in `app/auth.py`) |
|---|---|---|
| **Customer** (default) | Assistant (one tab: Q&A + multi-turn chat + 📞 voice call) | `/api/chat`, `/api/chat/upload`, `/api/ai-chat` (alias), `WS /api/voice/ws`, `/api/tts`, `/api/asr`, `/api/search`, `/api/deadlines`, `/api/health`, `/api/track`, own ticket download |
| **Admin** | + Admin Console (upload files / add links, sources list, hot-add, analytics), Escalation tickets | `/api/admin/upload`, `/api/admin/url`, `/api/admin/sources`, `DELETE /api/admin/sources/{id}`, `/api/knowledge*`, `/api/analytics`, `/api/escalations` (list), `/handoff` — header `X-Role-Token: $ADMIN_TOKEN` (a super-admin token also works) |
| **Super Admin** | + Statistics dashboard | `/api/stats?period=day\|week\|month\|year` — header `X-Role-Token: $SUPERADMIN_TOKEN` |

The client role is never trusted: every protected route re-checks the token (constant-time comparison), returning 401
without a token and 403 with a wrong one. `GET /api/auth/check?role=admin|superadmin` validates a token for the UI.

**Dev mode.** If neither `ADMIN_TOKEN` nor `SUPERADMIN_TOKEN` is set, the protected routes are open, `GET /api/roles`
reports `dev_mode: true`, and the UI shows an orange "dev mode" banner for the admin roles. Set both tokens on any shared
deployment. (If only `ADMIN_TOKEN` is set, the super-admin dashboard is closed to everyone.)

## Admin ingestion (`app/ingest.py`)

* **Files** (max 20 MB): `.pdf` (text layer first, Tesseract OCR ara+eng for scanned pages via `app/ocr.py`), images (OCR),
  `.txt` / `.md`, `.docx` (stdlib zip/XML), `.html`.
* **Links**: http/https only, no credentials in the URL; every hop (redirects followed manually, max 4) must resolve to a
  public IP — loopback, private, link-local (cloud metadata), reserved and multicast addresses are blocked; 15 MB / 20 s
  limits. (Behind a fake-IP DNS proxy, e.g. a sandbox resolving everything to 198.18.0.0/15, set `INGEST_ALLOW_NETS` to that range; loopback and link-local stay blocked.) HTML is reduced to its main text (`<article>` / `<main>` when present; scripts, nav, header and footer dropped);
  PDF links are extracted like uploaded PDFs. The final URL is stored as the citation link.
* The text is split into passages (`official.split_passages`), stored as a knowledge package (`category = admin_upload |
  admin_url`, `source = custom`), and `Assistant.reload()` embeds the new passages into `document_chunks` in
  `data/tax02.db` immediately. Ingestion status (method, OCR used, chars, passages, vectors) is kept in the `admin_sources`
  table and shown in the Admin Console, with delete.

## Super-admin statistics (`analytics.period_stats`)

Day (24 hourly buckets), week / month (daily) or year (12 monthly buckets): total questions, escalations and rate, AR/EN
split, customer Q&A vs AI-chat usage, internal vs external mode, top topics, top questions (re-masked with `mask_pii`), and
navigation trends from `POST /api/track` (page/tab views, role switches, language switches). Tracking stores only
whitelisted event names and short slugs — no free text, no PII. Charts are inline SVG (no dependencies).

## Tax answer policy

Chat, the `/api/ai-chat` alias, uploads, and both voice transports share `run_chat()` and `Assistant.answer()`.
Tax answers use fixed Arabic and English text checked against the individual official provisions in `app/tax_answers.py`.
Each entry specifies the questions it covers, the official citation, supporting excerpts, and the applicable dates.
Recognized ambiguous questions ask for clarification. Questions outside the reviewed coverage receive a safe response or a support referral.

The source library and `/api/search` still index documents and starter examples for research. Adding a source to the index
does not add an approved answer. To extend coverage, verify the provision and its effective dates against the official publication,
check both language versions, and add the question and its expected response to the regression tests.

`LLM_PROVIDER`, `GROQ_API_KEY`, and the model settings configure optional staff metadata suggestions.
`/api/health` reports the configured provider and model without exposing the key.

## Voice calls (`WS /api/voice/ws`, `app/tts.py`, Groq Whisper in `app/asr.py`)

Customer-level feature (no token needed, like `/api/chat`). The browser streams the microphone (MediaRecorder chunks) over a
WebSocket. Groq Whisper (`whisper-large-v3-turbo`) transcribes it. The transcript is PII-masked and goes through the same
answer policy as chat. The completed response is then sent and synthesised sentence by sentence (Groq Orpheus → espeak-ng → browser
`speechSynthesis`) and played in order. See the README section "Real-time voice calls" for the message protocol and the
steps in the UI. The Groq Orpheus TTS models need a one-time terms acceptance by the Groq org admin in the Groq console.
