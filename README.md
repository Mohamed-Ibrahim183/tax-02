# TAX-02 · Smart Tax Facilitation Assistant · مساعد التيسيرات الضريبية الذكي

> **ITIDA Impact Hackathon 2026 — Track `TAX-02`** · AI for Public Finance
> Bilingual (Arabic / English) grounded AI assistant that helps **taxpayers and investors** benefit from Egyptian **tax facilitation packages**, and gives **ETA Investor Services staff** a research copilot.

**English** · [العربية](#العربية)

## What's new in v1.2: roles, admin ingestion, statistics and the Groq LLM

| Feature | What it does | Where |
|---|---|---|
| Role selection on open | Bilingual screen: **Customer** (default), **Admin**, **Super Admin**; remembered in `localStorage`, "Switch role" in the top bar. Admin / super-admin routes are enforced server-side with `ADMIN_TOKEN` / `SUPERADMIN_TOKEN` (`X-Role-Token` header); **dev mode** (both unset) opens them and shows a banner | `app/auth.py`, `static/` |
| Groq LLM answers | With `LLM_PROVIDER=groq` + `GROQ_API_KEY`, the LLM (`openai/gpt-oss-120b` by default) writes the customer answer from the retrieved passages, citing `[n]`, in the user's language; expiry warnings, disclaimer, follow-ups and escalation are kept; any failure falls back to the deterministic answer | `app/llm_adapter.py`, `app/rag.py` |
| Chat with AI | Multi-turn conversation (`POST /api/ai-chat`): the LLM sees the history and fresh retrieval results every turn, and says when the corpus does not cover something | `app/main.py`, `static/app.js` |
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
| Answers only from sources, cites reference + effective date | Strict grounding: answer built only from matched entries; `citations[]` with reference, URL, effective/expiry dates |
| Warn on expired deadlines | `is_expired` + bilingual `expiry_warning`, banner in UI, deadlines widget (`/api/deadlines`) |
| Advisory only, not a ruling | `disclaimer` (AR+EN) in **every** response + UI footer |
| Apologise on uncovered questions, ask for clarification | Out-of-scope reply + `clarifying_question` |
| Hand over to a human with a conversation summary | `escalate=true`, persisted **EscalationTicket**, copy/download summary, CRM handoff stub (`crm_handoff_stub.py`) |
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
  PII --> RAG[Hybrid retrieval rag.py<br/>dense embeddings + BM25 + phrase bonus]
  RAG --> KB[(SQLite store.py<br/>packages · citations · chunks)]
  RAG --> LLM[LLM adapter stub<br/>optional, offline by default]
  RAG --> ANS[Grounded answer + citations + expiry check + disclaimer + 3 follow-ups]
  RAG -->|no confident match| ESC[Apology + clarification + EscalationTicket]
  ESC --> CRM[CRM handoff stub]
  API --> DB[(chat_sessions · chat_turns zero-PII · analytics events)]
  ADMIN[Admin Console] -->|POST /api/knowledge| KB
  ADMIN -->|GET /api/analytics| DB
```

### 4. Data model (`app/models.py`, `app/store.py`, `db/schema.sql`)
`FacilitationPackage` · `LegalCitation` · `DocumentChunk` (one bullet per chunk; `embedding vector(1024)` in the PostgreSQL/pgvector schema) · `ChatSession` · `ChatTurn` (**zero-PII**, stored only after masking) · `EscalationTicket` · `FaqAnalyticsEvent`.
MVP persists to **SQLite** (stdlib, zero setup, file `data/tax02.db`, git-ignored); `db/schema.sql` is the PostgreSQL + pgvector migration for the full version.

### 5. Tech stack
Python 3.10+ · FastAPI · Pydantic · SQLite · NumPy · `pypdf` · Tesseract OCR + poppler · optional sentence-transformers & faster-whisper (`requirements-ml.txt`) · vanilla JS/CSS (no build step) · MediaRecorder + Web Speech API · optional OpenAI-compatible LLM/embeddings/Whisper · Playwright · Docker. **No API key required.**

### 6. MVP vs full version
| Area | MVP (this repo) | Full MoF production version |
|---|---|---|
| Retrieval | **Hybrid dense vectors + BM25** (embeddings stored per chunk in SQLite) | Same hybrid in **pgvector** (db/schema.sql) + reranker |
| LLM | Deterministic templates; optional OpenAI-compatible adapter | Sovereign / in-country LLM with guardrails & eval set |
| Speech | **Server Whisper** (faster-whisper `tiny` by default, or Whisper API) + Web Speech fallback | Larger sovereign Whisper models, telephony/IVR |
| Documents | .txt, text-layer PDF, **scanned PDF + image OCR** (ara+eng) | Table extraction, handwriting |
| Knowledge | 16 **official ETA PDFs** + starter sample entries + admin hot-add | Legal-team workflow: versioning, approval, verified effective dates, gazette feed |
| Handoff | Ticket + copy/download + CRM stub | Real CRM / call-centre integration, SLA, agent console |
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
| `EMBEDDING_PROVIDER` | `auto` | `auto` · `openai` · `sentence-transformers` · `hashing` (auto = OpenAI if key, else cached sentence-transformers model, else offline hashing) |
| `EMBEDDING_MODEL` / `EMBEDDING_BASE_URL` | `paraphrase-multilingual-MiniLM-L12-v2` / OpenAI | embedding model / OpenAI-compatible base URL |
| `ASR_PROVIDER` | `auto` | `auto` · `faster-whisper` · `openai` · `none` |
| `ASR_MODEL` | `tiny` | faster-whisper model (`small`/`medium` = better Egyptian Arabic) |
| `OCR_LANG` | `ara+eng` | Tesseract languages |
| `TAX_AI_LOAD_OFFICIAL` | `1` | index `data/official_corpus.json` at start-up |
| `LLM_PROVIDER` | `auto` | `groq` · `openai` · `none` · `auto` (groq if `GROQ_API_KEY`, else openai if `OPENAI_API_KEY`, else deterministic) |
| `GROQ_API_KEY` (+ `GROQ_MODEL`, `GROQ_BASE_URL`, `GROQ_REASONING_EFFORT`) | (unset) / `openai/gpt-oss-120b` / `https://api.groq.com/openai/v1` / `low` | Groq LLM for grounded answers and Chat with AI (never used for embeddings) |
| `ADMIN_TOKEN` / `SUPERADMIN_TOKEN` | (unset = dev mode) | tokens for the Admin and Super Admin roles (`X-Role-Token` header); when both are unset every role is open and the UI shows a dev-mode banner |
| `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`, `OPENAI_MODEL`) | (unset) | optional OpenAI-compatible LLM / embeddings / Whisper API |
| `TAX_AI_DB` | `data/tax02.db` | SQLite path |
| `TAX_AI_DOTENV` | `1` | load `.env` at start-up (python-dotenv; real environment variables win) |

**Tests.** `pytest` runs API, embeddings/hybrid retrieval, OCR (real Tesseract when installed, mocked fallback test otherwise), ASR (real faster-whisper transcription of `tests/fixtures/sample_en.wav` when installed; OpenAI path mocked) and the Playwright UI suite (skipped if no Chromium). CI needs no paid keys: tests force the offline hashing embedder.

### 8. Project layout
```
app/            main.py (API) · rag.py (hybrid retrieval+answers) · embeddings.py · asr.py (+asr_stub.py shim) · ocr.py
                official.py · privacy.py · store.py · models.py · analytics.py · llm_adapter.py (Groq/OpenAI) · crm_handoff_stub.py
                auth.py (roles) · ingest.py (admin file/URL ingestion)
data/           tax_packages.json (starter sample, 8 entries) · official_corpus.json (16 official ETA PDFs, extracted)
                official/manifest.json · ingest_eta.py · OFFICIAL_SOURCES.md
docs/           STAGE1_PROPOSAL.md · TAX-02_Pitch_Deck.pptx · ROLES_AND_LLM.md
scripts/        generate_pitch_deck.py
db/schema.sql   PostgreSQL + pgvector schema (full version)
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
| `POST /api/chat/upload` | multipart: `file` (.txt, .pdf, scanned .pdf, .png/.jpg/.jpeg/.webp/.tiff), `question`, `mode`, `lang`, `session_id` → `attachment.extraction` = plain-text / text-layer / ocr |
| `POST /api/asr` | multipart `file` (.webm/.wav/.mp3/.m4a/.ogg), `lang` → `{text (PII-masked), provider, model, duration}`; 503 + setup hint if no ASR backend |
| `POST /api/ai-chat` | Chat with AI: `{message, history?, lang?, mode?, session_id?}` → same shape as `/api/chat` + `channel: "ai_chat"`, `llm_used` |
| `GET /api/roles` · `GET /api/auth/check?role=` | Role / dev-mode status · validate an `X-Role-Token` |
| `POST /api/admin/upload` · `POST /api/admin/url` · `GET /api/admin/sources` · `DELETE /api/admin/sources/{id}` | **Admin**: ingest a file / link into the vector index, list sources with status, delete |
| `GET /api/stats?period=day\|week\|month\|year` | **Super Admin**: period statistics + navigation trends |
| `POST /api/track` | Navigation events `{event, target, role}` (slugs only, no PII) |
| `GET /api/knowledge` · `POST /api/knowledge` · `DELETE /api/knowledge/{id}` | **Admin**: list / hot-add / remove (custom entries only) |
| `GET /api/deadlines` | Active / expiring / expired facilitations |
| `GET /api/analytics` | **Admin**: totals, top topics & questions, AR/EN & mode split, escalation rate, expired-deadline hits |
| `GET /api/escalations` · `GET /api/escalations/{id}` · `/download` · `POST /{id}/handoff` | Tickets, text download, CRM stub |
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
7. **3:00 — Escalation (30 s).** Ask "How do I renew my passport?" → apology + clarifying question + **escalation card**; open **Escalation Tickets** tab, **Download**, click **CRM handoff**.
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
| الالتزام بالمصادر وذكر المرجع وتاريخ السريان | إجابة مبنية فقط على الإدخالات المطابقة + `citations` |
| تنبيه انتهاء المهلة | `is_expired` وتنبيه ثنائي اللغة + لوحة المواعيد |
| إجابة استرشادية فقط | إخلاء مسؤولية عربي/إنجليزي في كل رد |
| الاعتذار وطلب التوضيح ثم التحويل لموظف مع ملخص | `escalate` + تذكرة محفوظة + نسخ/تنزيل + محاكاة CRM |
| ٣ أسئلة متابعة سياقية | `follow_ups` أزرار قابلة للنقر |
| تحديث المعرفة دون إعادة بناء | `POST /api/knowledge` ونموذج الإضافة في لوحة الإدارة |
| لوحة بأكثر الأسئلة تكرارًا | `GET /api/analytics` ولوحة التحليلات |
| الخصوصية وقانون ١٥١ لسنة ٢٠٢٠ | `privacy.py` يخفي الرقم القومي (١٤ رقمًا) ورقم التسجيل الضريبي (٩ أرقام) قبل المعالجة والتخزين |
| التكامل المستقبلي مع الموقع ومركز الاتصال | `embed.js` وواجهة REST وDocker |

### ٣. البنية ونموذج البيانات
المخطط في القسم الإنجليزي (Mermaid). الكيانات: `FacilitationPackage`، `LegalCitation`، `DocumentChunk`، `ChatSession`، `ChatTurn` (بدون أي بيانات شخصية)، `EscalationTicket`، `FaqAnalyticsEvent`. النسخة التجريبية على SQLite، ومخطط PostgreSQL + pgvector للنسخة الكاملة في `db/schema.sql`.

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

**الأدوار:** عند فتح التطبيق تظهر شاشة لاختيار الدور: **عميل** (افتراضي: الأسئلة والمحادثة مع الذكاء الاصطناعي)، **مسؤول** (رفع الملفات وإضافة الروابط إلى قاعدة المعرفة مع OCR والفهرسة المتجهية)، **مسؤول أعلى** (لوحة إحصاءات يومية/أسبوعية/شهرية/سنوية). تُفرض الصلاحيات على الخادم عبر `ADMIN_TOKEN` و`SUPERADMIN_TOKEN`؛ وإذا لم يُضبطا يعمل التطبيق في **وضع التطوير** مع شريط تنبيه واضح. التفاصيل في `docs/ROLES_AND_LLM.md`.

### ٥. خارطة الطريق: النسخة التجريبية مقابل الكاملة
نقل الاسترجاع الهجين إلى pgvector · نموذج لغوي سيادي · نماذج Whisper أكبر · إدخال دليل الدعم الفني للمرحلة الثانية · التحقق من تواريخ السريان من الجريدة الرسمية · سير عمل قانوني لاعتماد الإدخالات · ربط حقيقي بنظام CRM ومركز الاتصال · صلاحيات وتدقيق · نشر على Kubernetes.

### ٦. 🎬 سيناريو العرض أمام لجنة التحكيم (٤ دقائق)
١) تقديم المشكلة (٢٠ث) ← ٢) سؤال بالعامية: «عايز اسجل مشروعي الصغير ازاي في النظام المبسط» مع المرجع وتاريخ السريان وأزرار المتابعة ← ٣) التبديل للإنجليزية واستخدام الميكروفون ← ٤) سؤال عن التسوية المبكرة لإظهار **تنبيه انتهاء المهلة** ← ٥) إدخال رقم قومي لإظهار **تنبيه الخصوصية** ← ٦) وضع **مساعد الموظفين**: ملخص القرار ونص مقترح مع زر النسخ ← ٧) سؤال خارج النطاق لإظهار **الاعتذار والتحويل لموظف** وتنزيل الملخص وCRM ← ٨) **لوحة الإدارة**: إضافة قرار جديد فورًا والسؤال عنه + لوحة التحليلات ← ٩) خارطة الطريق.

---
MIT License · Built for the ITIDA Impact Hackathon 2026 (TAX-02) · Starter sample data, advisory only.
