# TAX-02 · Smart Tax Facilitation Assistant · مساعد التيسيرات الضريبية الذكي

> **ITIDA Impact Hackathon 2026 — Track `TAX-02`** · AI for Public Finance
> Bilingual (Arabic / English) grounded AI assistant that helps **taxpayers and investors** benefit from Egyptian **tax facilitation packages**, and gives **ETA Investor Services staff** a research copilot.

**English** · [العربية](#العربية)

> ⚠️ **Data disclaimer.** `data/tax_packages.json` is **structured STARTER SAMPLE data** modelled on the Egyptian Tax Authority facilitation portal ([source](https://www.eta.gov.eg/ar/content/aladlt-altryfyt-lmbadrt-alhwafz-w-altshylat-aldrybyt)). It is **not** official or exhaustive legal text; thresholds, percentages and dates are illustrative (one entry is a deliberately fictitious expired deadline for demo). Always verify against the official source. Answers are **advisory only — not a binding tax ruling (فتوى ضريبية)**.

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
| Text, voice, and document (text/scan/PDF) input | Text; **mic button** (Web Speech API); `POST /api/chat/upload` (.txt/.pdf); Whisper adapter stub (`asr_stub.py`, `POST /api/asr`) |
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
  PII --> RAG[Hybrid retrieval rag.py<br/>AR/EN normalization + BM25 + phrase bonus]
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
Python 3.10+ · FastAPI · Pydantic · SQLite · `pypdf` · vanilla JS/CSS (no build step) · Web Speech API · optional OpenAI-compatible LLM · Docker. **No API key required.**

### 6. MVP vs full version
| Area | MVP (this repo) | Full MoF production version |
|---|---|---|
| Retrieval | BM25 + phrase bonus + coverage confidence, offline | Hybrid BM25 + multilingual embeddings in **pgvector**, reranker |
| LLM | Deterministic templates; optional OpenAI-compatible adapter | Sovereign / in-country LLM with guardrails & eval set |
| Speech | Browser Web Speech API | Self-hosted **Whisper** ASR (`asr_stub.py`) |
| Documents | .txt, text-layer PDF | OCR for scans (Arabic), table extraction |
| Knowledge | Sample data + admin hot-add | Legal-team workflow: versioning, approval, amendments feed from official gazette |
| Handoff | Ticket + copy/download + CRM stub | Real CRM / call-centre integration, SLA, agent console |
| Auth | None (demo) | SSO, RBAC for admin & staff mode, audit log |
| Ops | Docker compose | Kubernetes, monitoring, rate limiting, WAF |

### 7. Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload                           # open http://127.0.0.1:8000
pytest                                                  # run the test-suite
docker compose up --build                               # or: one-command Docker deployment
```
Optional: `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`, `OPENAI_MODEL`) lets an LLM rephrase the grounded answer; without it everything is deterministic and offline. `TAX_AI_DB` changes the SQLite path.

### 8. Project layout
```
app/            main.py (API) · rag.py (retrieval+answers) · privacy.py · store.py · models.py · analytics.py
                llm_adapter.py · asr_stub.py · crm_handoff_stub.py
data/           tax_packages.json  (starter sample knowledge, 8 entries)
db/schema.sql   PostgreSQL + pgvector schema (full version)
static/         index.html · styles.css · app.js · embed.js
tests/          conftest.py · test_api.py
Dockerfile · docker-compose.yml · requirements.txt · LICENSE (MIT)
```

### 9. API reference
| Method & path | Purpose |
|---|---|
| `GET /api/health` | Status, package count, LLM/ASR mode |
| `POST /api/chat` | `{message, mode: external\|internal, lang: auto\|ar\|en, history?, session_id?}` → answer, `citations`, `is_expired`/`expiry_warning`, `disclaimer`, `follow_ups[3]`, `escalate`/`escalation_summary`/`ticket`, `structured` (internal), `pii`, `session_id` |
| `POST /api/chat/upload` | multipart: `file` (.txt/.pdf), `question`, `mode`, `lang`, `session_id` |
| `POST /api/asr` | Whisper adapter stub (501 until implemented) |
| `GET /api/knowledge` · `POST /api/knowledge` · `DELETE /api/knowledge/{id}` | List / hot-add / remove (custom entries only) |
| `GET /api/deadlines` | Active / expiring / expired facilitations |
| `GET /api/analytics` | Totals, top topics & questions, AR/EN & mode split, escalation rate, expired-deadline hits |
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

### ٢. مطابقة متطلبات المسار للمزايا
| المتطلب | في المشروع |
|---|---|
| محادثة 24/7 للممولين والمستثمرين | الوضع **الخارجي** في الواجهة و`POST /api/chat` |
| أداة داخلية لموظفي خدمات المستثمرين | الوضع **الداخلي**: ملخص القرار، بنود الأهلية، نص مقترح مع زر نسخ |
| فهم العامية المصرية والإنجليزية والرد بفصحى مبسطة | توحيد/تجذيع عربي وإنجليزي وقاموس عامية في `rag.py` |
| نص وصوت ومستندات | الكتابة، زر الميكروفون (Web Speech API)، رفع `.txt/.pdf`، ومحوّل Whisper تجريبي |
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
uvicorn app.main:app --reload      # ثم افتح http://127.0.0.1:8000
pytest                             # تشغيل الاختبارات
docker compose up --build          # أو التشغيل بأمر واحد عبر Docker
```
لا حاجة لأي مفتاح API؛ ويمكن اختياريًا ضبط `OPENAI_API_KEY` لإعادة صياغة الإجابة المستندة للمصادر.

### ٥. خارطة الطريق: النسخة التجريبية مقابل الكاملة
استرجاع هجين بالتضمينات (pgvector) · نموذج لغوي سيادي · Whisper ذاتي الاستضافة · OCR للمستندات الممسوحة · سير عمل قانوني لاعتماد الإدخالات · ربط حقيقي بنظام CRM ومركز الاتصال · صلاحيات وتدقيق · نشر على Kubernetes.

### ٦. 🎬 سيناريو العرض أمام لجنة التحكيم (٤ دقائق)
١) تقديم المشكلة (٢٠ث) ← ٢) سؤال بالعامية: «عايز اسجل مشروعي الصغير ازاي في النظام المبسط» مع المرجع وتاريخ السريان وأزرار المتابعة ← ٣) التبديل للإنجليزية واستخدام الميكروفون ← ٤) سؤال عن التسوية المبكرة لإظهار **تنبيه انتهاء المهلة** ← ٥) إدخال رقم قومي لإظهار **تنبيه الخصوصية** ← ٦) وضع **مساعد الموظفين**: ملخص القرار ونص مقترح مع زر النسخ ← ٧) سؤال خارج النطاق لإظهار **الاعتذار والتحويل لموظف** وتنزيل الملخص وCRM ← ٨) **لوحة الإدارة**: إضافة قرار جديد فورًا والسؤال عنه + لوحة التحليلات ← ٩) خارطة الطريق.

---
MIT License · Built for the ITIDA Impact Hackathon 2026 (TAX-02) · Starter sample data, advisory only.
