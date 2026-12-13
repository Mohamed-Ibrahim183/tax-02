# Official ETA sources · المصادر الرسمية لمصلحة الضرائب

**Status (fetched 2026-12-13):** the ETA facilitation portal page was publicly reachable with a normal HTTP/1.1
request and a browser User-Agent (HTTP 200, no WAF block). All **16 PDF links** on the page were downloaded and
their text was extracted. **Nothing in the official corpus is invented**: every passage comes from the PDF via the
pypdf text layer (9 documents) or Tesseract OCR "ara+eng" (7 scanned documents), then cleaned (see below).

| Item | Location |
|---|---|
| Portal page (الأدلة التعريفية والقوانين والقرارات لمبادرة الحوافز والتسهيلات الضريبية) | https://www.eta.gov.eg/ar/content/aladlt-altryfyt-lmbadrt-alhwafz-w-altshylat-aldrybyt |
| Manifest: exact official URL + Arabic title per PDF (English titles are unofficial translations) | data/official/manifest.json |
| Downloaded PDFs (git-ignored, ~13 MB, re-download with the CLI) | data/official/*.pdf |
| Extracted corpus (committed) | data/official_corpus.json |
| Ingestion CLI | data/ingest_eta.py |
| Loader used by the app at start-up (TAX_AI_LOAD_OFFICIAL=1, default) | app/official.py |

## Documents (from the portal page)

| # | Official title (Arabic, as published) | File | Extraction |
|---|---|---|---|
| 1 | الحزمة الأولي من التسهيلات الضريبية (دليل الحوافز والتسهيلات الضريبية) | the_tax_incentives_and_facilitation_guide.v1.pdf | OCR, 48 pages |
| 2 | القانون رقم 148 لسنة 2026: رسم تنمية الموارد المالية للدولة | law.no_.148.of_.2026.pdf | text layer |
| 3 | القانون رقم 149 لسنة 2026: تعديل قانون الضريبة على القيمة المضافة | law.no_.149.of_.2026.pdf | text layer |
| 4 | القانون رقم 150 لسنة 2026: تعديل قانون الإجراءات الضريبية الموحد | law.no_.150.of_.2026.pdf | text layer |
| 5 | القانون رقم 151 لسنة 2026: تعديل قانون الضريبة على الدخل | law.no_.151.of_.2026.pdf | text layer |
| 6 | القانون رقم 152 لسنة 2026: تجديد العمل بالقانون 79 لسنة 2016 (إنهاء المنازعات الضريبية) | law.no_.152.of_.2026.pdf | text layer |
| 7 | القانون رقم 153 لسنة 2026: تعديل قانون ضريبة الدمغة | law.no_.153.of_.2026.pdf | text layer |
| 8 | القانون رقم 5 لسنة 2025: تسوية أوضاع بعض الممولين والمكلفين | law_no.5.of_.2025.pdf | text layer |
| 9 | القانون رقم 6 لسنة 2025: حوافز وتيسيرات للمشروعات حتى 20 مليون جنيه حجم أعمال | law_no.6.of_.2025.pdf | text layer |
| 10 | القانون رقم 7 لسنة 2025: تعديل قانون الإجراءات الضريبية الموحد | law_no.7.of_.2025.pdf | text layer |
| 11 | قرار رقم 167 لسنة 2025: مد مدة الثلاثة شهور (القانون 5 لسنة 2025) | qarar_no.167_of_2025.pdf | OCR |
| 12 | القرار رقم 90 لسنة 2025 | decision.no_.90.of_.2025.pdf | OCR |
| 13 | تعليمات تنفيذية رقم 17 لسنة 2025 | instructions.no_.17.of_.2025.pdf | OCR |
| 14 | تعليمات تنفيذية رقم 25 لسنة 2025 | instructions.no_.25.of_.2025.pdf | OCR |
| 15 | نموذج 1 تيسيرات (طلب تسوية نزاع) | nmwdhj_1_tysyrat_tlb_tswyt_nza_0.pdf | OCR |
| 16 | نموذج 2 تيسيرات (طلب محاسبة عن تصرف عقاري / أرباح رأسمالية) | nmwdhj_2_tysyrat_tlb_mhasbt_n_tsrf_qary_-arbah_rasmalyt_0.pdf | OCR |

## Verified effective / expiry dates (read from the PDFs, 2026-12-13)
Dates live in data/official/manifest.json (`effective_date`, `expiry_date`, `date_precision`, `date_kind`, `date_source_note`) and flow through
data/official_corpus.json into every official package/citation. Nothing was guessed: the gazette laws were read from the text
layer, the scanned decisions/instructions from the page images.

| Document | effective_date | expiry_date | Source in the PDF |
|---|---|---|---|
| Laws 148-153 / 2026 | 2026-07-29 | - (152: **2026-12-31**) | Gazette issue 30 bis (A) of 28 Jul 2026 + final article "يعمل به اعتبارًا من اليوم التالي لتاريخ نشره"; Law 152 renews Law 79/2016 "حتى 31 ديسمبر 2026" |
| Law 5 / 2025 | 2025-02-13 | - | Gazette 6 bis (و) of 12 Feb 2025 + Art. 11 (next day); Instructions 17/25 print "13/2/2025" |
| Law 6 / 2025 | 2025-03-01 | - | Art. 16: first day of the month following publication (12 Feb 2025) |
| Law 7 / 2025 | 2025-02-13 | - | Art. 2: next day after publication |
| Decision 167 / 2025 | 2025-05-13 | - | Art. 1: extension "تبدأ من 13/5/2025" (3 months; relative window, so no expiry) |
| Decision 90 / 2025 | 2025-03 (month only) | - | Art. 2 "من تاريخ صدوره"; issue line prints "/ 3 / 2025", day blank |
| Instructions 17 and 25 / 2025 | 2025-02-13 (inherited) | - | No date of their own (issue line "/ / 2025"); they state Law 5/2025's effective date 13/2/2025 |
| Forms 1 and 2 | 2025-03 (inherited) | - | Undated blank forms; inherited from Decision 90/2025 by subject matter |
| First-package guide | 2025-02 (month only) | - | Cover/footer "الإصدار الأول – فبراير 2025" |

Only the date printed on the document is used; `date_kind: inherited` marks documents that have no date of their own and show the
date of the law/decision they implement, and `date_precision: month` marks documents whose PDF prints no day (ISO `YYYY-MM`).

## Extraction cleanup (data/ingest_eta.py)
* `fix_reversed_arabic_digits`: the 2026/2025 gazette PDFs store digits in visual order (pypdf returns "٦٢٠٢" for 2026, "٨٤١" for 148,
  "٥,٢١" for 12,5, and a few scrambled runs such as "٠٢٢٦"). Digit runs are repaired against poppler's `pdftotext` reading-order digits
  (falls back to a year-plausibility heuristic when poppler is missing). Result on the 9 text-layer PDFs: 86 reversed-year artifacts -> 0,
  and every multi-digit number now equals the poppler reading-order number.
* `clean_arabic_pdf_text`: NFKC, bidi/zero-width/tatweel noise, Persian -> Arabic-Indic digits, mirrored parentheses, detached tanween,
  repeated gazette running headers and bare page numbers; for OCR text also Tesseract symbol noise (`| ~ ¢`...), stray Latin tokens and garbage lines.

## Known limitations (be honest with judges)
* Effective dates are verified for all 16 documents, but four have **month precision** only (Decision 90, the guide, Forms 1-2) and four
  are **inherited** (Instructions 17/25, Forms 1-2) because the PDFs print no exact/own date. Relative windows (3 months from the effective
  date, the Decision 167 extension) are described in `date_source_note` and deliberately not turned into a computed expiry_date.
* OCR text of the 7 scanned documents (stamps, handwriting, low-contrast scans) still contains recognition errors (e.g. Decision 167's date line
  is garbled in OCR; its date was read from the page image). Remaining pypdf word-split artifacts in the gazette laws (e.g. "هذ ا") are not rewritten. The official PDF always prevails.
* data/tax_packages.json remains **STARTER SAMPLE data** (structured demo entries, one with a deliberately expired
  window for the expiry-alert demo). It is labelled as such in the UI and in every answer.

## Still needed (manual)
* **Stage-2 Technical Support Guide** (دليل الدعم الفني للتيسيرات الضريبية): released by ITIDA only to Stage-2 qualifiers.
  Save it into data/official/ and run:
  python data/ingest_eta.py extract --files data/official/<guide>.pdf --title-ar "دليل الدعم الفني للتيسيرات الضريبية" --url "<official link>"
  then restart the app (or run: python data/ingest_eta.py load).
* If eta.gov.eg ever blocks automated downloads (WAF / 403 / timeout), download the PDFs listed in manifest.json in a
  browser into data/official/ with the same file names and run "extract" then "load".

## Commands
    python data/ingest_eta.py discover   # re-parse the portal page, refresh manifest.json
    python data/ingest_eta.py download   # fetch PDFs into data/official/
    python data/ingest_eta.py extract    # text layer, OCR fallback -> data/official_corpus.json
    python data/ingest_eta.py load       # upsert into the SQLite knowledge base
    python data/ingest_eta.py all
