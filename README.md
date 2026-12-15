# يُسْر · Yousr — الضرائب أصبحت أسهل · Taxes have become easier

> **Yousr (يُسْر)** is the product name of the TAX-02 Smart Tax Facilitation Assistant (repository, package and module names are unchanged).

> اسم «يُسْر» يعكس بشكل مباشر توجه وزارة المالية نحو التيسيرات الضريبية وتسهيل التعامل مع الممولين.

> **ITIDA Impact Hackathon 2026 — Track `TAX-02`** · AI for Public Finance
> **Yousr** is a bilingual (Arabic / English) grounded AI assistant that helps **taxpayers and investors** benefit from Egyptian **tax facilitation packages**, and gives **ETA Investor Services staff** a research copilot.

**English** · [العربية](#العربية)

## Public assistant and staff workspace

The homepage opens into the Arabic-first assistant with an English switch, suggested questions, and voice and attachment options. Common Arabic and English greetings get short replies in chat and calls. Tax answers surface eligibility, next steps, deadlines, and source links when available. For tax questions beyond the available sources or when someone asks for a specialist, the assistant offers the Egyptian Tax Authority's published contact channels.

Use **Staff sign-in** at `/staff`. Data Editors open the Source Library at `/data-editor`, Customer Support Agents open their inbox at `/support`, and Super Admins open the dashboard at `/superadmin`. Data Editors receive aggregate knowledge-gap reports and can review and publish draft sources. Support agents claim unassigned tickets, add internal notes, and resolve their cases. Super Admins assign and reopen tickets, monitor the queue, and manage staff accounts.

In **Data Editor → Reviewed answers**, create a bilingual draft with one supported question per line, an effective date, and excerpts selected from indexed official sources. Use numbered citations in both answers. Save the draft, submit it for review, then explicitly approve it to publish. The approval history records who acted, when, and any review note. Chat and voice use editor-published answers for the approved question variants while their date range and evidence remain valid. Withdraw an approved answer to take it out of use.

Built-in and editor-approved answers use the same serving checks. Each citation in the requested language needs its approved URL and an active official passage containing the supporting excerpt. Both paths check the reviewed effective dates, citation numbers and applicable facts for known routes such as property type and transfer date. Editor approval requires evidence for both languages. Built-in wording ships with the app and is available when its supporting passages are present in the active library.

With Groq or an OpenAI-compatible provider configured, chat and voice also match unfamiliar phrasings to reviewed answers. The provider receives the masked question and reviewed options and returns candidate numbers. يُسْر checks the selected answer's approval, dates, and official evidence before displaying or speaking it. If several options fit, it asks which the taxpayer means. Exact and rule-based matching remain available when the provider is unavailable.

Chat and calls share an anonymous server-owned conversation. The store keeps masked conversation turns, the active topic, relevant user-provided facts, pending choices, and a reference to the last reviewed reply. Routing uses a bounded window of recent turns and those references. The semantic router distinguishes a complete reviewed match, a request that needs clarification, and a request the catalog cannot cover. Clarification uses server-written prompts and can offer verified choices from the current catalog. For follow-up intent classification, the configured model receives only the current masked message. The server checks approval, effective dates, and official excerpts before publishing a reviewed answer. Common requests can still work when the model is unavailable. A correction updates the relevant fact for the current topic. Choosing **New conversation** starts a fresh session. Treat the conversation ID as private.

Select a chat title to return to its text and voice messages, citations, and follow-up options. Right-click a chat title or focus it and press Shift+F10 to open **Delete chat**. Confirm to permanently delete its messages and context. Submitted support tickets remain available. The public assistant remembers saved chats in the same browser profile. Staff conversations are remembered in the current browser tab. Keep the browser profile private when using it for tax questions.

To update an imported answer, withdraw it, reopen it as a draft, and submit the revision for approval. The same record retains its approval history and topic routing. On another PostgreSQL installation with the same official passages indexed, run `python -m app.migrate_property_answers` for the reviewed real estate answers and `python -m app.migrate_eta_answers` for the remaining reviewed ETA answers. Re-running either import preserves edits and withdrawals.

### Conversation state shadow mode

Set `TAX_AI_CONVERSATION_SHADOW=1` to compare typed topic state against the serving resolver after each committed turn. This is opt-in for chat and voice. It replays up to 64 committed messages through that reply and keeps up to eight topic frames in memory. The replay is read-only and uses known clarification options and published review IDs from earlier replies. Older turns and unrecognized options can limit what it resolves.

Look for `conversation_shadow` in the server's INFO log. Events report the language, transport, transition, changed fact categories, differences in active subject or facts, and replay time. Logs omit messages, fact values, and session or turn IDs. Remove the setting to disable the comparison.

### Conversation state pilot

Set `TAX_AI_CONVERSATION_PILOT_PERCENT=5` before starting Yosr to enroll approximately 5% of new public conversations. Enrollment stays with the server-issued conversation ID across chat and both voice transports. The pilot stores typed topic frames with the existing session state and passes restored facts through the same reviewed-answer and evidence checks.

Create an empty `.conversation-pilot-off` file in the project root to roll back immediately for subsequent turns on that checkout. `/api/health` reports an effective `conversation_pilot_percent` of zero while the marker is present. A pilot conversation that sends a turn during rollback continues on the existing resolver. Remove the marker to reopen enrollment. Setting the percentage to zero also disables the pilot when the server starts.

Set `TAX_AI_FEEDBACK_ENABLED=1` to collect optional feedback on eligible replies in enrolled public conversations. Users can rate chat replies or individual replies in the collapsed call recap. A negative vote is saved before the user selects an optional reason. The Data Editor’s **Answer feedback** section shows the reason, suggested owner, answer route, review reference and cited source IDs. It stores no extra transcript or audio and leaves publication in the existing review workflow. Set the flag back to `0` and restart to stop accepting feedback while retaining the staff review queue.

### Production-like local staging

`python -m scripts.staging_catalogue prepare` captures the local PostgreSQL catalogue from `.env.local` in a read-only transaction. It uses a role with `CREATEDB` to create a dedicated `yosr_stage_` database on the local server and writes a versioned catalogue manifest under `output/staging/`. The manifest records the source revision, row counts, and SHA-256 fingerprints. The copy includes official documents, pgvector embeddings, approved reviews, and the IDs of inactive managed reviews. It excludes conversations, tickets, accounts, unpublished wording, and review notes.

Run `python -m scripts.staging_catalogue validate <manifest>` to check fingerprints and run the PostgreSQL integration tests. Validation uses temporary schemas for bilingual chat, HTTP voice, WebSocket voice, source and approval changes, and SQLite-to-PostgreSQL migration. Voice checks use fixtures. PostgreSQL and Qwen3 retrieval use the local services.

Run `python -m scripts.staging_catalogue serve <manifest>` for a loopback preview on port 8004. The preview uses the staging database, local Qwen3 embeddings and 5% typed-state enrollment. A `.conversation-pilot-off` file next to the manifest pauses only this staging pilot.

#### Bilingual conversation and speech benchmark

On Windows with Egyptian Arabic and US English speech voices and Chromium installed, run `python -m scripts.measure_conversations <manifest>`. The benchmark verifies the catalogue snapshot, runs scripted conversations on an isolated PostgreSQL schema with typed state enabled, then removes that schema. It sends the synthetic prompts and recordings to the configured Groq account for Whisper transcription and any language-model calls. The benchmark requires a Groq key in `.env`, the local PostgreSQL and Qwen3 services, and Playwright. It reads no user conversations.

The JSON report alongside the manifest includes expected routes and citations, indexed excerpt checks, transcription coverage and normalized word error rate, time to first verified answer, time to first audio and playback, total response delivery time, and estimated provider charges. Use `--voice-only --scenario transfer_date --pace 7` to rerun one scenario per language over both voice transports at a lower request rate. Inter-turn pacing is excluded from measured latency. Windows voice synthesis supplies the fixtures and reply audio. Chromium confirms playback start with muted output. This baseline uses synthetic speech and does not measure microphone capture, full playback, or hosted synthesis.

### Customer Support pilot

- On localhost with both bootstrap tokens unset, select **Customer Support Agent** and continue with an empty token to try the local demo. Ask to speak to a person from chat or a call, then check the ticket from the link in the assistant's reply.
- For shared use, configure `ADMIN_TOKEN` and `SUPERADMIN_TOKEN` and serve the app over HTTPS. Sign in as Super Admin and open **Escalations → Manage staff accounts** to create named accounts. The app stores a hash of each generated token and shows the token once. Disabling an agent returns their active cases to the queue.
- The inbox accepts new requests when an active support account exists or during the localhost demo. Name the receiving team and agree how often it reviews the inbox. Set `SUPPORT_APPROVED_FOLLOWUP=1` after the team has an approved way to contact taxpayers outside the app. This enables the **Waiting for taxpayer** status. The assistant provides official contact options when no support account is active.
- The taxpayer's private receipt link exposes the status of one ticket. Case details, notes, and downloads require staff authorization. Historic cases with a free-text owner stay under Super Admin review until reassigned.

The chat API still returns its retrieval and provider metadata. `POST /api/ai-chat` is a compatibility alias of `/api/chat`.

## Live calls with Yousr

1. Open `http://localhost:8000` or the HTTPS preview. Select the **Call / مكالمة** control in the header and grant microphone access.
2. Speak in the interface language or choose العربية or English in call settings. The browser ends each turn after a pause.
   You can also hold **Push-to-talk** and release it to end the turn.
3. The written answer appears as Yousr speaks. Use **Mute** or **Stop speaking** to take control. **Interrupt by speaking** is available in call settings.
4. Select **End call / إنهاء المكالمة** to stop the microphone. The chat shows a recap with next steps, sources, and open questions when available.

By default the browser recognizes speech (`ar-EG` or `en-US`) and sends the transcript to `/api/voice/turn`. Yosr masks personal
data and applies the same reviewed-answer policy as chat. The browser reads the resulting answer with `speechSynthesis` and
Yosr displays the official links in the conversation. Browser recognition support varies by browser and the browser may use its
own online speech service. Use **Stop speaking** to interrupt playback. Audio file uploads and automatic interruption by speaking
are available when a server recognizer such as local `faster-whisper` is configured. Groq credentials alone enable no speech services.

| WebSocket message | Direction | Meaning |
|---|---|---|
| `{"type":"start","lang","mode","session_id","mime"}` + binary chunks + `{"type":"end"}` | client → server | one spoken turn (`{"type":"text","text"}` sends a typed turn through the same voice pipeline) |
| `transcribing`, `transcript` | server → client | Whisper result (PII-masked, language, model) |
| `delta` | server → client | completed response text after the answer policy has run |
| `audio` (`seq`, `text`, base64 WAV, `engine`, `model`) / `speak` (browser TTS fallback) | server → client | spoken sentences, in order |
| `answer` | server → client | the full `/api/chat`-shaped response (citations, `answered_by`) |
| `turn_end` (`timings`: `asr_ms`, `first_token_ms`, `first_audio_ms`, `total_ms`), `no_speech`, `error` | server → client | end of turn |

`POST /api/tts {text, lang}` returns one WAV sentence (503 + browser fallback hint when no server voice is available).

## What's new in v1.2: roles, admin ingestion, statistics and the Groq LLM

| Feature | What it does | Where |
|---|---|---|
| Staff sign-in | The public assistant opens directly. Staff select Data Editor, Customer Support Agent, or Super Admin at `/staff`. The server checks the role token. | `app/auth.py`, `static/` |
| Tax answers | The assistant matches supported questions to fixed bilingual guidance checked against official provisions. Requests outside that coverage prompt clarification or a referral. `/api/ai-chat` uses the same policy. | `app/tax_answers.py`, `app/rag.py` |
| Source editing | The optional configured LLM suggests metadata for draft sources. The suggestion workflow checks the document excerpts before presenting a suggestion. | `app/llm_adapter.py`, `app/source_metadata.py` |
| Admin ingestion | Upload PDF / scanned PDF / images / .txt / .docx, or add a link (SSRF-safe fetch); text layer → OCR fallback → passages → embedded into `data/tax02.db`; sources list with delete and ingestion status | `app/ingest.py`, `/api/admin/*` |
| Super-admin dashboard | Day / week / month / year: questions, top topics & questions, escalation rate, language split, Q&A vs AI chat, navigation trends (`POST /api/track`), inline-SVG charts | `app/analytics.py`, `/api/stats` |

Details: [`docs/ROLES_AND_LLM.md`](docs/ROLES_AND_LLM.md).

## What's new in v1.1: all TAX-02 gaps closed

| Gap | Now | Where |
|---|---|---|
| Vector retrieval | **Hybrid retrieval**: dense embeddings (multilingual sentence-transformers, OpenAI-compatible API, or an offline hashing embedder) + BM25 + phrase bonus. Every passage is embedded at start-up and on admin hot-add; scores are visible in `GET /api/search` and `/api/health` | `app/embeddings.py`, `app/rag.py` |
| Server-side Whisper | `POST /api/asr` transcribes .webm/.wav/.mp3/.m4a/.ogg with local **faster-whisper** or the **OpenAI Whisper API**; HTTP 503 with setup steps if neither is configured. The UI records with MediaRecorder (Web Speech fallback) and also accepts audio uploads | `app/asr.py` (re-exported by `app/asr_stub.py`), `static/app.js` |
| Scanned PDFs & images | Text layer first, then **Tesseract OCR (ara+eng)** via pdftoppm for image-only PDFs; .png/.jpg/.jpeg/.webp/.tiff uploads | `app/ocr.py`, `POST /api/chat/upload` |
| Browser UI tests | Real headless-Chromium **Playwright** suite (RTL load with zero console errors, language toggle, citations/disclaimer/3 follow-ups, staff mode, PII masking, admin analytics + live hot-add) | `tests/test_ui_playwright.py` |
| Official ETA data | **16 official PDFs** from the ETA facilitation portal downloaded and extracted (9 text layer, 7 OCR) and indexed as `source="official"` with exact URLs | `data/OFFICIAL_SOURCES.md`, `data/ingest_eta.py`, `data/official_corpus.json` |
| Stage-1 proposal | Arabic proposal with an English executive summary, covering all 8 ITIDA sections | `docs/STAGE1_PROPOSAL.md` |
| Pitch deck | 10-slide deck + editable generator | `docs/TAX-02_Pitch_Deck.pptx`, `scripts/generate_pitch_deck.py` |

> ⚠️ **Data disclaimer.** The official corpus (`data/official_corpus.json`) is text extracted automatically from 16 official ETA PDFs (extraction/OCR errors possible; the PDF prevails). `data/tax_packages.json` is **structured STARTER SAMPLE data** modelled on the Egyptian Tax Authority facilitation portal ([source](https://www.eta.gov.eg/ar/content/aladlt-altryfyt-lmbadrt-alhwafz-w-altshylat-aldrybyt)). It is **not** official or exhaustive legal text; thresholds, percentages and dates are illustrative (one entry is a deliberately fictitious expired deadline for demo). Always verify against the official source. Answers are **advisory only — not a binding tax ruling (فتوى ضريبية)**.

---

## English

### 1. Track overview (TAX-02)
**Smart assistant for taxpayers and investors on tax facilitation packages.** Taxpayers struggle to learn which incentives exist, their conditions and procedures, because legislation is spread out and changes often. Today inquiries go through call centres, e-mail and visits — slow, and a load on ETA staff. The track asks for a 24/7 conversational assistant for outsiders and a fast research tool for ETA Investor Services staff. Competition runs in 5 stages (apply → screening → development → preliminary live evaluation → finals). Eligible teams: Egyptian startups or multidisciplinary professional teams. *(Summary of the public track page; confirm details on the official ITIDA site.)*

### 2. Requirement → feature map
| TAX-02 requirement | Where it lives in this repo |
|---|---|
| External 24/7 chat for taxpayers & investors | Web UI **External mode** (`static/`), `POST /api/chat` `mode=external` |
| Internal tool for ETA Investor Services staff | **Internal mode**: decree summary, eligibility bullets, suggested script + copy button (`rag.py`) |
| Understands Egyptian colloquial Arabic & English, replies in simple MSA / English | Colloquial + verb-form normalization, AR/EN stemming (`rag.py`), `lang=auto` detection |
| Text, voice, and document (text/scan/PDF) input | Text; **mic button** records audio → server **Whisper** (`POST /api/asr`, Web Speech fallback) + audio-file upload; `POST /api/chat/upload` (.txt, PDF, **scanned PDF / images via OCR ara+eng**) |
| Answers only from sources, cites reference + effective date | Fixed guidance checked against an official provision, with the provision link and effective date in `citations[]` |
| Warn on expired deadlines | `is_expired` + bilingual `expiry_warning`, banner in UI, deadlines widget (`/api/deadlines`) |
| Advisory only, not a ruling | `disclaimer` (AR+EN) in **every** response + UI footer |
| Apologise on uncovered questions, ask for clarification | Out-of-scope reply + `clarifying_question` |
| Hand over to a human with a conversation summary | Ticket saved in the Customer Support inbox, taxpayer status receipt, and staff-only summary download |
| 3 contextual follow-up questions | `follow_ups[3]` in every response, clickable chips |
| Update knowledge without rebuilding | `POST /api/knowledge` + Admin Console hot-add form |
| Dashboard of most frequent questions | `GET /api/analytics` + Admin Console dashboard |
| Privacy & Personal Data Protection Law 151/2020 | `privacy.py`: masks 14-digit National IDs & 9-digit Tax Registration Numbers **before** processing/logging; zero-PII storage |
| Future integration with ETA site / call centre | `static/embed.js` widget, REST API, Docker, CRM stub |

### 3. Architecture
```mermaid
flowchart LR
  U[Taxpayer / Investor / ETA staff] -->|text · voice · .txt/.pdf| UI[Web UI RTL/LTR + embed.js]
  UI --> API[FastAPI app/main.py]
  API --> PII[PII Guard privacy.py]
  PII --> POLICY[Reviewed guidance tax_answers.py]
  POLICY --> ANS[Cited guidance, clarification, or referral]
  POLICY -->|explicit support request| SUPPORT[Customer Support inbox]
  API --> SEARCH[Hybrid source search]
  SEARCH --> KB[(PostgreSQL / pgvector or SQLite<br/>packages · chunks)]
  API --> DB[(chat_sessions · chat_turns zero-PII · analytics events)]
  ADMIN[Admin Console] -->|POST /api/knowledge| KB
  ADMIN -->|GET /api/analytics| DB
```

### 4. Data model (`app/models.py`, `app/store.py`, `db/schema.sql`)
`FacilitationPackage` · `LegalCitation` · `DocumentChunk` (one passage per chunk; pgvector with a 1,024-dimension constraint for Qwen3) · `ChatSession` · `ChatTurn` (stored after masking) · `EscalationTicket` · `FaqAnalyticsEvent`.
The store uses PostgreSQL with pgvector when `TAX_AI_DATABASE_URL` is set. SQLite (`data/tax02.db` by default) remains available for standalone use and testing.

### 5. Tech stack
Python 3.10+ · FastAPI · Pydantic · SQLite · NumPy · `pypdf` · Tesseract OCR + poppler · optional sentence-transformers & faster-whisper (`requirements-ml.txt`) · vanilla JS/CSS (no build step) · MediaRecorder + Web Speech API · optional OpenAI-compatible LLM/embeddings/Whisper · Playwright · Docker. **No API key required.**

### 6. MVP vs full version
| Area | MVP (this repo) | Full MoF production version |
|---|---|---|
| Retrieval | **Hybrid dense vectors + BM25**, with exact cosine scoring in pgvector on PostgreSQL | Same retrieval with legally reviewed coverage and production scaling |
| LLM | Deterministic templates; optional OpenAI-compatible adapter | Sovereign / in-country LLM with guardrails & eval set |
| Speech | **Server Whisper** (faster-whisper `tiny` by default, or Whisper API) + Web Speech fallback | Larger sovereign Whisper models, telephony/IVR |
| Documents | .txt, text-layer PDF, **scanned PDF + image OCR** (ara+eng) | Table extraction, handwriting |
| Knowledge | 16 **official ETA PDFs** + starter sample entries + admin hot-add | Legal-team workflow: versioning, approval, verified effective dates, gazette feed |
| Handoff | Agent inbox, ticket ownership and history, and taxpayer status receipt | Real CRM / call-centre integration and approved response targets |
| Auth | None (demo) | SSO, RBAC for admin & staff mode, audit log |
| Ops | Docker compose | Kubernetes, monitoring, rate limiting, WAF |

### 7. Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
sudo apt-get install tesseract-ocr tesseract-ocr-ara poppler-utils   # OCR (macOS: brew install tesseract tesseract-lang poppler)
cp .env.example .env                                    # then set GROQ_API_KEY (and ADMIN_TOKEN / SUPERADMIN_TOKEN)
uvicorn app.main:app --reload                           # open http://127.0.0.1:8000
pytest                                                  # run the test-suite (never calls Groq; ignores .env)
docker compose up --build                               # or: one-command Docker deployment

# optional local ML (multilingual embeddings + local Whisper)
pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements-ml.txt
# optional browser tests + deck generator
pip install -r requirements-dev.txt && python -m playwright install chromium
```

| Env var | Default | Meaning |
|---|---|---|
| `EMBEDDING_PROVIDER` | `auto` | `auto` · `qwen3` · `openai` · `sentence-transformers` · `hashing` (auto = OpenAI if key, else cached sentence-transformers model, else offline hashing) |
| `QWEN_EMBEDDING_URL` | `http://127.0.0.1:11434` | Ollama server URL for `qwen3-embedding:0.6b-fp16` |
| `EMBEDDING_MODEL` / `EMBEDDING_BASE_URL` | `paraphrase-multilingual-MiniLM-L12-v2` / OpenAI | embedding model / OpenAI-compatible base URL |
| `ASR_PROVIDER` | `none` | `none` uses browser recognition for the microphone. `faster-whisper` enables local server transcription and audio uploads. |
| `ASR_GROQ_MODEL` | `whisper-large-v3-turbo` | Groq Whisper model (`whisper-large-v3` = most accurate Arabic) |
| `TTS_PROVIDER` | `browser` | Browser voices. `espeak` uses the local `espeak-ng` engine when installed. |
| `GROQ_FALLBACK_MODEL` | `openai/gpt-oss-20b` | answers when `GROQ_MODEL` is rate-limited (429) or down; empty = off |
| `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_AI_MODEL` | (unset) / (unset) / `@cf/openai/gpt-oss-20b` | When both Cloudflare credentials are set, Workers AI answers after Groq chat models fail with HTTP 429. Create a Workers AI API token and copy the account ID in the Cloudflare dashboard. The fallback covers LLM requests, including voice answer text, reviewed-answer matching, and source metadata suggestions. |
| `ASR_MODEL` | `tiny` | faster-whisper model (`small`/`medium` = better Egyptian Arabic) |
| `OCR_LANG` | `ara+eng` | Tesseract languages |
| `TAX_AI_LOAD_OFFICIAL` | `1` | index `data/official_corpus.json` at start-up |
| `LLM_PROVIDER` | `auto` | `groq` · `openai` · `none` · `auto` (groq if `GROQ_API_KEY`, else openai if `OPENAI_API_KEY`, else deterministic) |
| `GROQ_API_KEY` (+ `GROQ_MODEL`, `GROQ_BASE_URL`, `GROQ_REASONING_EFFORT`) | (unset) / `openai/gpt-oss-120b` / `https://api.groq.com/openai/v1` / `low` | Groq for optional source metadata suggestions and compatible voice services |
| `ADMIN_TOKEN` / `SUPERADMIN_TOKEN` | (unset = dev mode) | tokens for the Admin and Super Admin roles (`X-Role-Token` header); when both are unset every role is open and the UI shows a dev-mode banner |
| `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`, `OPENAI_MODEL`) | (unset) | optional OpenAI-compatible LLM / embeddings / Whisper API |
| `TAX_AI_DB` | `data/tax02.db` | SQLite path |
| `TAX_AI_DATABASE_URL` | (unset) | PostgreSQL connection string for the live store and SQLite migration command |
| `TAX_AI_DOTENV` | `1` | load `.env.local` and `.env` at start-up, in that order. Process environment variables take precedence |

For Qwen3 search, start Ollama, run `ollama pull qwen3-embedding:0.6b-fp16`, and set `EMBEDDING_PROVIDER=qwen3` in `.env.local`. The app creates 1,024-dimensional vectors for new passages and reuses existing Qwen3 vectors. Same-language search uses a 90% cosine / 10% normalized keyword blend. Vector-only matches require 0.57 cosine. Matches with enough keyword evidence can qualify at 0.38. If Ollama cannot embed new content, indexing stops before replacing its stored vectors. Search returns HTTP 503 if it cannot embed the query.

When the library contains official tax material, keyword and vector search exclude the built-in demo examples in both languages. The examples remain in the library marked **Outside search**, and are searchable in demo-only setups. Published custom sources remain eligible for search. The ITIDA track brief and Q&A alone do not activate this rule.

Qwen3 embeds extracted Arabic and English passages in their original language. Uploaded files, imported pages, and official documents use this same path, and `/api/search` returns the original source URL. Display labels and date-verification notes stay with the source record outside the search index for extracted documents.

For English queries against Arabic-only sources, Qwen3 uses a retrieval instruction that allows evidence in either language. This path uses 95% cosine and 5% normalized BM25. It requires a best cosine of at least 0.52 and a gap of at least 0.10 from the median Arabic-source score. Eligible candidates need a cosine of at least 0.49. An explicit instrument type, number, and year can also locate the corresponding indexed official source. The health endpoint reports this profile under `english_cross_language`. Search scores are used for finding sources. Chat and voice use separately reviewed evidence for tax claims.

**Tests.** `pytest` runs API, embeddings/hybrid retrieval, OCR (real Tesseract when installed, mocked fallback test otherwise), ASR (real faster-whisper transcription of `tests/fixtures/sample_en.wav` when installed; OpenAI path mocked) and the Playwright UI suite (skipped if no Chromium). CI needs no paid keys: tests force the offline hashing embedder.

#### Local PostgreSQL and migration

1. Set `POSTGRES_PASSWORD` in the git-ignored `.env.postgres.local` file and run `docker compose --profile postgres up -d --wait postgres`. This starts PostgreSQL on `127.0.0.1:55432` and stores the data in a Docker volume.
2. Stop the SQLite-backed app and use SQLite's backup API to make a snapshot, or use the existing database while the app is stopped. Set `TAX_AI_DATABASE_URL` in your shell to the new database, for example `postgresql://yosr:YOUR_LOCAL_PASSWORD@127.0.0.1:55432/yosr`.
3. Run `python -m app.migrate_sqlite data/tax02.db` before starting the app against the new database. The copy verifies every migrated table in a transaction. You can rerun it against the same contents. It rejects a target whose rows differ and keeps the SQLite source intact.
4. Save the PostgreSQL URL in `.env.local` and start the app as usual. `/api/health` reports `database` as `postgresql` and `retrieval.cosine_engine` as `pgvector`. `YOSR_TEST_POSTGRES_URL` enables the integration test in an isolated PostgreSQL schema.

To publish a prepared official-source corpus into the running PostgreSQL store, run `python data/ingest_eta.py load --corpus PATH` with `EMBEDDING_PROVIDER=qwen3`. The importer prepares the vectors before writing the batch, stores each original source URL as its citation, and refreshes the search index through the shared database revision. The corpus can contain original source text, OCR, native-language captions, and explicitly labelled publisher metadata for media.

### 8. Project layout
```
app/            main.py (API) · rag.py (hybrid retrieval+answers) · embeddings.py · asr.py (+asr_stub.py shim) · ocr.py
                official.py · privacy.py · store.py · models.py · analytics.py · llm_adapter.py (Groq/OpenAI) · crm_handoff_stub.py
                auth.py (roles) · ingest.py (admin file/URL ingestion)
data/           tax_packages.json (starter sample, 8 entries) · official_corpus.json (16 official ETA PDFs, extracted)
                official/manifest.json · ingest_eta.py · OFFICIAL_SOURCES.md
docs/           STAGE1_PROPOSAL.md · TAX-02_Pitch_Deck.pptx · ROLES_AND_LLM.md
scripts/        generate_pitch_deck.py
db/schema.sql   PostgreSQL + pgvector schema
static/         index.html · styles.css · app.js · embed.js
tests/          conftest.py · test_api.py · test_features.py · test_roles_groq.py · test_ui_playwright.py · fixtures/sample_en.wav
Dockerfile · docker-compose.yml · requirements.txt · LICENSE (MIT)
```

### 9. API reference
| Method & path | Purpose |
|---|---|
| `GET /api/health` | Status, packages, official docs, `retrieval_backend`, `embedding_provider`, vector index stats, ASR + OCR status |
| `GET /api/search?q=` | Retrieval debug: hybrid / dense / BM25 scores per entry (PII-masked query) |
| `POST /api/chat` | `{message, mode: external\|internal, lang: auto\|ar\|en, history?, session_id?}` → answer, `citations`, `is_expired`/`expiry_warning`, `disclaimer`, `follow_ups[3]`, `escalate`/`escalation_summary`/`ticket`, `structured` (internal), `pii`, `session_id` |
| `GET /api/chat/history` | Use `X-Chat-Session` with the conversation ID. Returns masked messages and answer details. Pass `before` from the response to load earlier messages. `mode=internal` requires staff credentials. |
| `DELETE /api/chat/history` | Permanently deletes the conversation with the same `X-Chat-Session` and mode requirements as history retrieval. Returns `204` on success. |
| `POST /api/chat/upload` | multipart: `file` (.txt, .pdf, scanned .pdf, .png/.jpg/.jpeg/.webp/.tiff), `question`, `mode`, `lang`, `session_id` → `attachment.extraction` = plain-text / text-layer / ocr |
| `POST /api/asr` | multipart `file` (.webm/.wav/.mp3/.m4a/.ogg), `lang` → `{text (PII-masked), provider, model, duration}`; 503 + setup hint if no ASR backend |
| `POST /api/ai-chat` | Deprecated alias of `/api/chat` (same pipeline; `channel: "ai_chat"`) |
| `WS /api/voice/ws` | Streams audio to a configured server recognizer and applies the shared chat answer policy |
| `POST /api/tts` | `{text, lang}` → WAV (Groq Orpheus / espeak-ng); 503 + browser fallback hint |
| `GET /api/roles` · `GET /api/auth/check?role=` | Role / dev-mode status · validate an `X-Role-Token` |
| `POST /api/admin/upload` · `POST /api/admin/url` · `GET /api/admin/sources` · `DELETE /api/admin/sources/{id}` | **Admin**: ingest a file / link into the vector index, list sources with status, delete |
| `GET /api/stats?period=day\|week\|month\|year` | **Super Admin**: period statistics + navigation trends |
| `POST /api/track` | Navigation events `{event, target, role}` (slugs only, no PII) |
| `GET /api/knowledge` · `POST /api/knowledge` · `DELETE /api/knowledge/{id}` | **Admin**: list / hot-add / remove (custom entries only) |
| `GET /api/deadlines` | Active / expiring / expired facilitations |
| `GET /api/analytics` | **Admin**: totals, top topics & questions, AR/EN & mode split, escalation rate, expired-deadline hits |
| `GET /api/escalations` · `GET/PATCH /api/escalations/{id}/workspace` · `GET /api/escalations/{id}/download` | Staff inbox, ticket workflow, and authorized summary download |
| `GET /api/escalations/{id}/receipt` | Taxpayer status using the private `X-Ticket-Receipt` value |
| `GET/POST /api/support/accounts` · `POST /api/support/accounts/{id}/disable` | Super Admin staff provisioning and revocation |
Interactive docs: `/docs`.

### 10. Privacy & safety
- PII guard (Law No. 151 of 2020): 14-digit National IDs and 9-digit Tax Registration Numbers are masked *before* retrieval, storage, analytics and escalation summaries; the user gets a bilingual reminder.
- Strict grounding: if no entry meets the confidence threshold, the assistant apologises, asks a clarifying question and escalates instead of guessing.
- Every response carries the advisory disclaimer; sample-data note is shown in the UI.

### 11. 🎬 4-minute judging demo script
1. **0:00 — Pitch (20 s).** "Taxpayers can't navigate scattered incentives; ETA staff drown in repeat questions. TAX-02 is a bilingual, grounded, privacy-safe assistant for both."
2. **0:20 — Arabic colloquial (40 s).** External mode, type: *"عايز اسجل مشروعي الصغير ازاي في النظام المبسط"*. Point to the MSA answer, **source pill with effective date**, disclaimer footer, and **3 follow-up chips**; click one.
3. **1:00 — English + voice (30 s).** Switch to EN (instant LTR). Press 🎤 and ask: "How do I get late-payment penalties waived?".
4. **1:30 — Expired deadline (30 s).** Click the preset *"Is the early settlement window still open?"* → orange **expired-deadline banner**; show the right-hand deadlines widget (expired vs active).
5. **2:00 — Privacy (25 s).** Type "my ID is 29001011234567, how do I amend my return?" → red **PII banner**, answer still works; explain nothing is stored.
6. **2:25 — Staff Copilot (35 s).** Toggle **ETA Staff Copilot**, ask about the simplified regime → structured decree summary, eligibility bullets, **suggested script → Copy**.
7. **3:00 — Escalation (30 s).** Ask “I want to talk to a human agent”. Open the ticket receipt. Sign in as Customer Support, find the case under **Unassigned**, and claim it.
8. **3:30 — Admin (30 s).** Admin Console: **add a new decree live**, ask about it immediately in chat; show the **analytics dashboard**.
9. **4:00 — Close.** Roadmap: pgvector + sovereign LLM + Whisper + CRM; embeddable via `embed.js`.

---

## العربية

### ١. نبذة عن المسار (TAX-02)
**مساعد ذكي للتيسيرات الضريبية لخدمة الممولين والمستثمرين.** يواجه الممولون صعوبة في معرفة الحوافز والتيسيرات المتاحة وشروطها وإجراءاتها بسبب تعدد التشريعات وتغيّرها، وتتم الاستفسارات حاليًا عبر مراكز الاتصال والبريد والزيارات مما يبطئ الاستجابة ويضغط على الموظفين. المطلوب مساعد محادثة على مدار الساعة للجمهور وأداة بحث سريعة لموظفي الإدارة العامة لخدمات المستثمرين. (ملخص للصفحة العامة للمسار؛ راجع موقع ITIDA الرسمي للتفاصيل.)

> ⚠️ **تنبيه:** ملف `data/tax_packages.json` يحتوي **بيانات نموذجية منظمة للتجربة فقط** مستوحاة من بوابة التيسيرات بمصلحة الضرائب المصرية، وليست نصًا قانونيًا رسميًا أو شاملًا، والأرقام والمواعيد توضيحية (أحد الإدخالات مهلة منتهية افتراضية لعرض ميزة التنبيه). الإجابات **استرشادية وليست فتوى ضريبية**.

### الجديد في الإصدار 1.1
- **استرجاع هجين بالمتجهات:** تضمينات متعددة اللغات (sentence-transformers أو واجهة متوافقة مع OpenAI أو بديل حتمي يعمل دون إنترنت) + BM25، مع عرض الدرجات في `/api/search` و`/api/health` (`app/embeddings.py`).
- **Whisper على الخادم:** `POST /api/asr` عبر faster-whisper محليًا أو Whisper API، وزر ميكروفون يسجل الصوت ويرسله، مع رفع ملفات صوتية (`app/asr.py`).
- **OCR للملفات الممسوحة والصور:** Tesseract عربي/إنجليزي (`app/ocr.py`).
- **اختبارات واجهة حقيقية في المتصفح:** Playwright (`tests/test_ui_playwright.py`).
- **وثائق رسمية:** تم جلب **16 ملف PDF رسميًا** من بوابة مصلحة الضرائب واستخراج نصوصها وفهرستها (`data/OFFICIAL_SOURCES.md`، `data/ingest_eta.py`).
- **المقترح الفني للمرحلة الأولى:** `docs/STAGE1_PROPOSAL.md` · **العرض التقديمي:** `docs/TAX-02_Pitch_Deck.pptx` (ومولده `scripts/generate_pitch_deck.py`).

### ٢. مطابقة متطلبات المسار للمزايا
| المتطلب | في المشروع |
|---|---|
| محادثة 24/7 للممولين والمستثمرين | الوضع **الخارجي** في الواجهة و`POST /api/chat` |
| أداة داخلية لموظفي خدمات المستثمرين | الوضع **الداخلي**: ملخص القرار، بنود الأهلية، نص مقترح مع زر نسخ |
| فهم العامية المصرية والإنجليزية والرد بفصحى مبسطة | توحيد/تجذيع عربي وإنجليزي وقاموس عامية في `rag.py` |
| نص وصوت ومستندات | الكتابة، تسجيل صوتي يُحوَّل إلى نص عبر **Whisper على الخادم** (مع بديل Web Speech) ورفع ملف صوتي، ورفع `.txt/.pdf` و**ملفات PDF الممسوحة والصور مع OCR عربي/إنجليزي** |
| الالتزام بالمصادر وذكر المرجع وتاريخ السريان | إجابات مراجعة مقابل نصوص رسمية محددة، مع رابط النص وتاريخ السريان في `citations` |
| تنبيه انتهاء المهلة | `is_expired` وتنبيه ثنائي اللغة + لوحة المواعيد |
| إجابة استرشادية فقط | إخلاء مسؤولية عربي/إنجليزي في كل رد |
| التحويل لموظف مع ملخص | تذكرة محفوظة في صندوق دعم الممولين، ورابط لمتابعة حالتها، وملخص متاح للموظف المخوّل |
| ٣ أسئلة متابعة سياقية | `follow_ups` أزرار قابلة للنقر |
| تحديث المعرفة دون إعادة بناء | `POST /api/knowledge` ونموذج الإضافة في لوحة الإدارة |
| لوحة بأكثر الأسئلة تكرارًا | `GET /api/analytics` ولوحة التحليلات |
| الخصوصية وقانون ١٥١ لسنة ٢٠٢٠ | `privacy.py` يخفي الرقم القومي (١٤ رقمًا) ورقم التسجيل الضريبي (٩ أرقام) قبل المعالجة والتخزين |
| التكامل المستقبلي مع الموقع ومركز الاتصال | `embed.js` وواجهة REST وDocker |

### ٣. البنية ونموذج البيانات
المخطط في القسم الإنجليزي (Mermaid). الكيانات: `FacilitationPackage`، `LegalCitation`، `DocumentChunk`، `ChatSession`، `ChatTurn`، `EscalationTicket`، `FaqAnalyticsEvent`. يدعم التطبيق PostgreSQL وpgvector، ويستخدم SQLite عند عدم تحديد عنوان PostgreSQL. مخطط PostgreSQL في `db/schema.sql`.

### ٤. التشغيل السريع
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
sudo apt-get install tesseract-ocr tesseract-ocr-ara poppler-utils   # للتعرف الضوئي OCR
uvicorn app.main:app --reload      # ثم افتح http://127.0.0.1:8000
pytest                             # تشغيل الاختبارات
docker compose up --build          # أو التشغيل بأمر واحد عبر Docker
```
لا حاجة لأي مفتاح API للتشغيل الأساسي. لتفعيل النموذج اللغوي Groq انسخ `.env.example` إلى `.env` واضبط `GROQ_API_KEY` و`LLM_PROVIDER=groq`.

**الأدوار** يفتح التطبيق على المساعد مباشرة. من «دخول الموظفين» يمكن اختيار «محرّر البيانات» أو «مسؤول أعلى» لمراجعة المسودات ونشرها ومتابعة التذاكر والتحليلات. تُفرض صلاحيات الموظفين على الخادم عبر `ADMIN_TOKEN` و`SUPERADMIN_TOKEN`.

### ٥. خارطة الطريق: النسخة التجريبية مقابل الكاملة
نقل الاسترجاع الهجين إلى pgvector · نموذج لغوي سيادي · نماذج Whisper أكبر · إدخال دليل الدعم الفني للمرحلة الثانية · التحقق من تواريخ السريان من الجريدة الرسمية · سير عمل قانوني لاعتماد الإدخالات · ربط حقيقي بنظام CRM ومركز الاتصال · صلاحيات وتدقيق · نشر على Kubernetes.

### ٦. 🎬 سيناريو العرض أمام لجنة التحكيم (٤ دقائق)
١) تقديم المشكلة (٢٠ث) ← ٢) سؤال بالعامية: «عايز اسجل مشروعي الصغير ازاي في النظام المبسط» مع المرجع وتاريخ السريان وأزرار المتابعة ← ٣) التبديل للإنجليزية واستخدام الميكروفون ← ٤) سؤال عن التسوية المبكرة لإظهار **تنبيه انتهاء المهلة** ← ٥) إدخال رقم قومي لإظهار **تنبيه الخصوصية** ← ٦) وضع **مساعد الموظفين**: ملخص القرار ونص مقترح مع زر النسخ ← ٧) طلب التحدث إلى موظف، ثم فتح رابط متابعة التذكرة واستلامها من **صندوق دعم الممولين** ← ٨) **لوحة الإدارة**: إضافة قرار جديد فورًا والسؤال عنه + لوحة التحليلات ← ٩) خارطة الطريق.

---
MIT License · Built for the ITIDA Impact Hackathon 2026 (TAX-02) · Starter sample data, advisory only.
