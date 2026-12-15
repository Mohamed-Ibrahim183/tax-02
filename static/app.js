/* TAX-02 assistant UI — vanilla JS, no build step. */
(function () {
  "use strict";
  var I18N = {
    en: {
      app_title: "Yousr", logo_text: "Yousr", bot_name: "Yousr", slogan: "Taxes have become easier", app_sub: "Taxes have become easier · ITIDA Impact Hackathon 2026 · Track TAX-02 · Starter sample data",
      mode_external: "Taxpayer / Investor", mode_internal: "ETA Staff Copilot", tab_chat: "Assistant", tab_admin: "Admin Console",
      tab_tickets: "Escalation Tickets ", starter_title: "Quick-start questions", send: "Send", ph_input: "Ask about a tax facilitation…",
      deadlines_title: "Facilitation deadlines", embed_title: "Embed this assistant", analytics_title: "FAQ Analytics Dashboard",
      top_topics: "Top topics", top_questions: "Top questions", refresh: "Refresh", hotadd_title: "Add a decree / guide (live, no rebuild)",
      hotadd_hint: "New entries are searchable immediately. Provide a title and a summary or details in at least one language.",
      hotadd_btn: "Add to knowledge base", kb_title: "Knowledge base", th_title: "Title", th_cat: "Category", th_eff: "Effective", th_exp: "Expiry",
      tickets_title: "Escalation tickets", handoff_title: "Handoff summary", pick_ticket: "Select a ticket.",
      hint_external: "External mode: friendly 24/7 answers for taxpayers and investors.",
      hint_internal: "Internal mode: structured decree summary, eligibility bullets and a suggested script for ETA Investor Services staff.",
      welcome: "Hello, I'm **Yousr** — taxes have become easier! Ask me about Egyptian tax facilitation packages in Arabic (including Egyptian colloquial) or English. I answer only from the knowledge base and cite the source.",
      disclaimer: "Advisory only — not a legally binding tax ruling (فتوى ضريبية). Starter sample data modelled on the ETA facilitation portal; always verify with the official source. Do not share National IDs or tax registration numbers.",
      sources: "Sources", effective: "Effective", expires: "Expires", expired: "EXPIRED", followups: "Suggested follow-ups", evidence: "Closest passage",
      decree: "Decree summary", elig: "Eligibility & scope", script: "Suggested script", copy: "Copy", copied: "Copied", download: "Download",
      crm: "Send to CRM (stub)", esc_title: "Referred to an ETA specialist", ticket: "Ticket", thinking: "Thinking…", error: "Something went wrong. Please try again.",
      mic_unsupported: "Voice input is not supported in this browser — please type your question.", listening: "Listening…",
      file_attached: "Attached", active: "Active", expiring_soon: "Expiring soon", days: "days left", none: "No time-bound facilitations.",
      kpi_total: "Total queries", kpi_esc: "Escalations", kpi_rate: "Escalation rate", kpi_exp: "Expired-deadline hits", kpi_open: "Open tickets",
      split_lang: "Arabic vs English", split_mode: "External vs Internal", ar: "Arabic", en: "English", external: "External", internal: "Internal",
      added: "Added ✓ — searchable now.", delete: "Delete", custom: "custom", builtin: "built-in", no_tickets: "No escalations yet.", handed: "Handed off",
      sample_note: "Sample data", see_official: "see official text", official: "official",
      sys_title: "AI pipeline status", sys_retrieval: "Retrieval", sys_embed: "Embeddings", sys_asr: "Speech-to-text (Whisper)",
      sys_ocr: "OCR (scanned PDF / image)", sys_docs: "Official ETA documents indexed", off: "not configured",
      recording: "Recording… tap 🎤 again to stop and transcribe.", transcribing: "Transcribing with Whisper…",
      asr_fallback: "Using your browser’s speech recognition.", asr_failed: "Could not transcribe the audio",
      audio_upload_disabled: "Audio uploads require a transcription server. Use the microphone to dictate instead.",
      mic_denied: "Microphone permission denied.", ocr_used: "Text extracted with OCR",
      role_title: "Choose how you want to use the assistant", role_sub: "You can switch role at any time from the top bar.",
      role_customer: "Customer", role_customer_d: "Ask questions and chat with the AI assistant", role_default: "Default",
      role_admin: "Data Editor", role_admin_d: "Upload files and links into the knowledge base",
      role_superadmin: "Super Admin", role_superadmin_d: "Usage statistics and navigation trends",
      token_label: "Access token", continue: "Continue", token_bad: "Invalid token for this role.", switch_role: "Switch role",
      dev_note: "Dev mode: ADMIN_TOKEN / SUPERADMIN_TOKEN are not set, so every role is open.",
      dev_banner: "⚠ Dev mode — Data Editor and Super Admin areas are open because ADMIN_TOKEN / SUPERADMIN_TOKEN are not set.",
      tab_stats: "Overview", ai_new: "New conversation",
      llm_on: "LLM", llm_off: "Deterministic (no LLM)", answered_by: "Answered by", llm_fallback: "Fallback: template answer from the sources — the LLM was unavailable",
      call_start: "📞 Start voice call", call_end: "End call", call_idle: "", call_connecting: "Connecting…", call_listening: "Listening… speak now",
      call_hearing: "Hearing you…", call_thinking: "Thinking…", call_speaking: "Speaking…", call_ptt: "Push-to-talk", call_hold: "Hold to talk",
      call_lang: "Speech language", call_lang_auto: "Auto-detect", call_first_audio: "first audio after",
      call_ws_failed: "Live streaming is unavailable on this server (WebSocket) — using turn-by-turn voice mode instead.", call_http_error: "Voice call error",
      call_unsupported: "Voice calls need a browser with microphone, MediaRecorder and WebSocket support, on localhost or https.", call_closed: "Voice call ended.",
      ingest_title: "Upload files & links to the knowledge base", ingest_hint: "PDF (text or scanned), images, .txt, .docx or a web page / PDF link. Text is extracted (OCR when needed), split into passages and embedded into the vector index immediately.",
      up_file: "File", up_title: "Title (optional)", up_btn: "Upload & ingest", url_label: "Link (http/https)", url_btn: "Fetch & ingest",
      src_title: "Admin-added sources", th_kind: "Type", th_method: "Extraction", th_chars: "Chars", th_chunks: "Passages", th_status: "Status",
      ingesting: "Extracting and indexing…", ingested: "Indexed ✓", k_upload: "file", k_url: "link", no_sources: "No admin-added sources yet.",
      stats_title: "Usage overview", p_day: "Day", p_week: "Week", p_month: "Month", p_year: "Year", st_series: "Activity over time",
      dashboard_title: "Service dashboard", dashboard_intro: "Track Yousr usage, review sources, and follow up on escalations.",
      dashboard_dev: "Development mode. Staff access is open on this instance.",
      st_actions: "Quick actions", st_sources_action: "Review sources", st_sources_detail: "Add sources, review drafts, and publish approved content.",
      st_tickets_action: "Manage escalations", st_tickets_detail: "Assign tickets, update their status, and see their history.",
      st_analytics_action: "Open service analytics", st_analytics_detail: "Review service performance and assistant system status.",
      st_period: "Reporting period", st_utc: "UTC", st_view_data: "View data table", st_escalations: "Escalations",
      st_question_detail: "Inquiries and requests logged", st_rate_detail: "Share of recorded questions", st_views_detail: "Page and section views",
      st_audience: "Question breakdown", st_channel: "How people asked", st_activity: "Navigation activity", st_nav: "Pages and sections",
      st_roles: "Workspace openings by role", st_home: "Public assistant", st_embed: "Embedded assistant",
      st_loading: "Loading usage statistics…", st_error: "Usage statistics could not be loaded. Use Refresh to try again.",
      qa: "Q&A", ai_chat: "AI chat", kpi_questions: "Questions", kpi_views: "Views", none_yet: "No data for this period yet.",
      forbidden: "Not allowed for your role — switch role and enter a valid token."
    },
    ar: {
      app_title: "يُسْر", logo_text: "يُسْر", bot_name: "يُسْر", slogan: "الضرائب أصبحت أسهل", app_sub: "الضرائب أصبحت أسهل · هاكاثون إيمباكت ITIDA 2026 · المسار TAX-02 · بيانات نموذجية للتجربة",
      mode_external: "ممول / مستثمر", mode_internal: "مساعد موظفي المصلحة", tab_chat: "المساعد", tab_admin: "لوحة الإدارة",
      tab_tickets: "تذاكر التحويل ", starter_title: "أسئلة للبدء", send: "إرسال", ph_input: "اسأل عن أي تيسير ضريبي…",
      deadlines_title: "مواعيد انتهاء التيسيرات", embed_title: "تضمين المساعد في موقعك", analytics_title: "لوحة تحليلات الأسئلة الشائعة",
      top_topics: "أكثر المواضيع", top_questions: "أكثر الأسئلة", refresh: "تحديث", hotadd_title: "إضافة قرار / دليل جديد (فورًا دون إعادة بناء)",
      hotadd_hint: "تصبح الإضافة قابلة للبحث فورًا. أدخل العنوان وملخصًا أو تفاصيل بلغة واحدة على الأقل.",
      hotadd_btn: "إضافة إلى قاعدة المعرفة", kb_title: "قاعدة المعرفة", th_title: "العنوان", th_cat: "التصنيف", th_eff: "السريان", th_exp: "الانتهاء",
      tickets_title: "تذاكر التحويل لموظف", handoff_title: "ملخص التحويل", pick_ticket: "اختر تذكرة.",
      hint_external: "الوضع الخارجي: إجابات ودية على مدار الساعة للممولين والمستثمرين.",
      hint_internal: "الوضع الداخلي: ملخص منظم للقرار وبنود الأهلية ونص مقترح لموظفي خدمات المستثمرين.",
      welcome: "مرحبًا، أنا **يُسْر** — الضرائب أصبحت أسهل! اسألني عن حزم التيسيرات الضريبية المصرية بالعربية (حتى بالعامية) أو بالإنجليزية. أجيب فقط من قاعدة المعرفة مع ذكر المصدر.",
      disclaimer: "إجابات استرشادية فقط وليست فتوى ضريبية أو رأيًا قانونيًا ملزمًا. البيانات نموذجية مستوحاة من بوابة التيسيرات بمصلحة الضرائب، فتحقق دائمًا من المصدر الرسمي. لا ترسل أرقامًا قومية أو أرقام تسجيل ضريبي.",
      sources: "المصادر", effective: "السريان", expires: "ينتهي", expired: "منتهي", followups: "أسئلة متابعة مقترحة", evidence: "أقرب فقرة",
      decree: "ملخص القرار", elig: "الأهلية والنطاق", script: "نص مقترح للرد", copy: "نسخ", copied: "تم النسخ", download: "تنزيل",
      crm: "إرسال إلى CRM (تجريبي)", esc_title: "تم التحويل إلى موظف مختص", ticket: "التذكرة", thinking: "جارٍ التفكير…", error: "حدث خطأ. حاول مرة أخرى.",
      mic_unsupported: "الإدخال الصوتي غير مدعوم في هذا المتصفح — يرجى كتابة السؤال.", listening: "أستمع إليك…",
      file_attached: "مرفق", active: "ساري", expiring_soon: "ينتهي قريبًا", days: "يوم متبقٍ", none: "لا توجد تيسيرات محددة المدة.",
      kpi_total: "إجمالي الأسئلة", kpi_esc: "التحويلات", kpi_rate: "نسبة التحويل", kpi_exp: "أسئلة عن مهل منتهية", kpi_open: "تذاكر مفتوحة",
      split_lang: "عربي مقابل إنجليزي", split_mode: "خارجي مقابل داخلي", ar: "عربي", en: "إنجليزي", external: "خارجي", internal: "داخلي",
      added: "تمت الإضافة ✓ — متاحة للبحث الآن.", delete: "حذف", custom: "مضاف", builtin: "أساسي", no_tickets: "لا توجد تحويلات بعد.", handed: "تم التسليم",
      sample_note: "بيانات نموذجية", see_official: "راجع النص الرسمي", official: "رسمي",
      sys_title: "حالة مكونات الذكاء الاصطناعي", sys_retrieval: "الاسترجاع", sys_embed: "التضمينات المتجهية", sys_asr: "تحويل الصوت إلى نص (Whisper)",
      sys_ocr: "التعرف الضوئي (PDF ممسوح / صور)", sys_docs: "وثائق رسمية مفهرسة من مصلحة الضرائب", off: "غير مفعّل",
      recording: "جارٍ التسجيل… اضغط 🎤 مرة أخرى للإيقاف والتحويل إلى نص.", transcribing: "جارٍ تحويل الصوت إلى نص عبر Whisper…",
      asr_fallback: "هيتم التعرّف على الكلام من المتصفح.", asr_failed: "تعذر تحويل الصوت إلى نص",
      audio_upload_disabled: "رفع التسجيلات يحتاج لخدمة تحويل الصوت إلى نص. استخدم الميكروفون للإملاء.",
      mic_denied: "تم رفض إذن الميكروفون.", ocr_used: "تم استخراج النص بالتعرف الضوئي (OCR)",
      role_title: "اختر طريقة استخدام المساعد", role_sub: "يمكنك تغيير الدور في أي وقت من الشريط العلوي.",
      role_customer: "عميل", role_customer_d: "اطرح أسئلتك وتحدث مع المساعد الذكي", role_default: "افتراضي",
      role_admin: "محرّر البيانات", role_admin_d: "رفع الملفات وإضافة الروابط إلى قاعدة المعرفة",
      role_superadmin: "مسؤول أعلى", role_superadmin_d: "إحصاءات الاستخدام واتجاهات التصفح",
      token_label: "رمز الدخول", continue: "متابعة", token_bad: "رمز غير صحيح لهذا الدور.", switch_role: "تغيير الدور",
      dev_note: "وضع التطوير: لم يتم ضبط ADMIN_TOKEN / SUPERADMIN_TOKEN، لذا كل الأدوار مفتوحة.",
      dev_banner: "⚠ وضع التطوير — لوحات محرّر البيانات والمسؤول الأعلى مفتوحة لعدم ضبط ADMIN_TOKEN / SUPERADMIN_TOKEN.",
      tab_stats: "نظرة عامة", ai_new: "محادثة جديدة",
      llm_on: "نموذج لغوي", llm_off: "إجابات ثابتة (بدون نموذج لغوي)", answered_by: "أجاب النموذج", llm_fallback: "إجابة احتياطية ثابتة من المصادر — النموذج اللغوي غير متاح",
      call_start: "📞 بدء مكالمة صوتية", call_end: "إنهاء المكالمة", call_idle: "", call_connecting: "جارٍ الاتصال…", call_listening: "أستمع… تحدث الآن",
      call_hearing: "أسمعك…", call_thinking: "أفكر…", call_speaking: "أتحدث…", call_ptt: "اضغط للتحدث", call_hold: "اضغط مطولًا للتحدث",
      call_lang: "لغة الكلام", call_lang_auto: "اكتشاف تلقائي", call_first_audio: "أول صوت بعد",
      call_ws_failed: "البث المباشر غير متاح على الخادم (WebSocket) — تم التحويل إلى وضع الأدوار المتتابعة.", call_http_error: "خطأ في المكالمة الصوتية",
      call_unsupported: "المكالمات الصوتية تحتاج متصفحًا يدعم الميكروفون وMediaRecorder وWebSocket، على localhost أو https.", call_closed: "انتهت المكالمة الصوتية.",
      ingest_title: "رفع ملفات وروابط إلى قاعدة المعرفة", ingest_hint: "ملفات PDF (نصية أو ممسوحة) أو صور أو ‎.txt‎ أو ‎.docx‎ أو رابط صفحة / ملف PDF. يُستخرج النص (بالتعرف الضوئي عند الحاجة) ويُقسَّم إلى فقرات ويُضاف إلى الفهرس المتجهي فورًا.",
      up_file: "الملف", up_title: "العنوان (اختياري)", up_btn: "رفع وفهرسة", url_label: "الرابط (http/https)", url_btn: "جلب وفهرسة",
      src_title: "المصادر المضافة من المسؤول", th_kind: "النوع", th_method: "الاستخراج", th_chars: "الأحرف", th_chunks: "الفقرات", th_status: "الحالة",
      ingesting: "جارٍ الاستخراج والفهرسة…", ingested: "تمت الفهرسة ✓", k_upload: "ملف", k_url: "رابط", no_sources: "لا توجد مصادر مضافة بعد.",
      stats_title: "إحصاءات الاستخدام", p_day: "يوم", p_week: "أسبوع", p_month: "شهر", p_year: "سنة", st_series: "النشاط عبر الزمن",
      dashboard_title: "لوحة متابعة الخدمة", dashboard_intro: "تابع استخدام يُسْر وراجع المصادر وأدر طلبات التصعيد من مكان واحد.",
      dashboard_dev: "وضع التطوير. الوصول إلى مساحة الموظفين مفتوح في هذه النسخة.",
      st_actions: "إجراءات سريعة", st_sources_action: "راجع المصادر", st_sources_detail: "أضف المصادر وراجع المسودات وانشر المحتوى المعتمد.",
      st_tickets_action: "تابع التصعيدات", st_tickets_detail: "عيّن مسؤولًا للتذكرة وحدّث حالتها واطّلع على سجلها.",
      st_analytics_action: "افتح تحليلات الخدمة", st_analytics_detail: "راجع أداء الخدمة وحالة أنظمة المساعد.",
      st_period: "الفترة الزمنية", st_utc: "بتوقيت UTC", st_view_data: "عرض جدول البيانات", st_escalations: "التصعيدات",
      st_question_detail: "الاستفسارات والطلبات المسجّلة", st_rate_detail: "من الأسئلة المسجّلة", st_views_detail: "مشاهدات الصفحات والأقسام",
      st_audience: "تفاصيل الأسئلة", st_channel: "طريقة الاستفسار", st_activity: "نشاط التصفح", st_nav: "الصفحات والأقسام",
      st_roles: "فتح مساحة العمل حسب الدور", st_home: "المساعد العام", st_embed: "المساعد المضمّن",
      st_loading: "جارٍ تحميل إحصاءات الاستخدام…", st_error: "تعذّر تحميل الإحصاءات. اضغط على تحديث للمحاولة مرة أخرى.",
      qa: "سؤال وجواب", ai_chat: "محادثة ذكية", kpi_questions: "الأسئلة", kpi_views: "المشاهدات", none_yet: "لا توجد بيانات لهذه الفترة بعد.",
      forbidden: "غير مسموح لدورك — غيّر الدور وأدخل رمزًا صحيحًا."
    }
  };
  var PRESETS = {
    ar: ["ما شروط النظام الضريبي المبسط؟", "كيف أنهي نزاعًا ضريبيًا؟", "كيف أستفيد من الإعفاء من غرامات التأخير؟", "كيف أعدّل إقراري الضريبي؟"],
    en: ["Who qualifies for the simplified tax regime?", "How do I settle a tax dispute?", "How do I request late-payment relief?", "How do I amend my tax return?"]
  };

  var UI = {
    en: {
      service_name: "Tax facilitation assistant", skip_main: "Skip to content", language: "Language",
      staff_sign_in: "Staff sign-in", staff_workspace: "Staff workspace", staff_role: "Staff role",
      public_assistant: "Public assistant", sign_out: "Sign out", tab_chat: "Staff assistant",
      tab_admin: "Source Library", staff_tools: "Staff tools", tab_tickets: "Escalations", analytics_title: "Service analytics",
      starter_title: "Suggested questions", conversation: "Conversation", question_label: "Your tax question",
      input_options: "Voice and attachments", attach_document: "Attach a document", attach_audio: "Attach an audio recording",
      dictate: "Dictate a question", call_start: "Start a voice call", privacy_hint: "Avoid sharing personal details or tax registration numbers.",
      public_disclaimer: "General guidance only. Check the official source before you act.",
      answer_heading: "Answer", eligibility_heading: "Who qualifies", next_heading: "What to do next", deadline_heading: "Deadline",
      eligibility_unknown: "Check the cited document for eligibility conditions that apply to your case.",
      next_unknown: "Check the cited document for filing instructions and the appropriate service channel.",
      deadline_unknown: "Check the cited document for any deadline that applies to your case.",
      official_sources: "Official sources", other_sources: "Other references", support_heading: "Get help from the Egyptian Tax Authority",
      support_intro: "Contact the authority for guidance on your situation.", support_site: "Official contact page",
      support_call: "Call 16395", sample_reference: "Illustrative reference", staff_source: "Staff reference",
      ingest_title: "Import a source for review", ingest_hint: "Files and links are saved as drafts for review.",
      up_btn: "Save file as draft", url_btn: "Save link as draft", src_title: "Imported sources",
      hotadd_title: "Add a draft manually", hotadd_hint: "Provide a title and a summary or details in at least one language.",
      hotadd_btn: "Save draft", added: "Draft saved.", ingested: "Draft saved", actions: "Actions",
      status_all: "All statuses", status_draft: "Draft", status_review: "In review", status_published: "Published",
      status_superseded: "Superseded", send_review: "Submit for review", return_draft: "Return to draft", publish_source: "Publish",
      supersede_source: "Mark superseded", preview_source: "Preview", refresh_sources: "Source status updated.",
      status_open: "Open", status_handed_off: "Handed off", status_closed: "Closed", ticket_owner: "Owner",
      unassigned: "Unassigned", ticket_activity: "Activity history", save_ticket: "Save changes",
      ticket_saved: "Ticket updated.", field_title_ar: "Arabic title", field_title_en: "English title",
      field_ref_ar: "Arabic reference", field_ref_en: "English reference", field_source: "Source URL",
      field_summary_ar: "Arabic summary", field_summary_en: "English summary",
      field_details_ar: "Arabic details (one bullet per line)", field_details_en: "English details (one bullet per line)",
      field_keywords_ar: "Arabic keywords (comma-separated)", field_keywords_en: "English keywords (comma-separated)",
      field_follow_ar: "Arabic follow-ups (one per line)", field_follow_en: "English follow-ups (one per line)",
      add_source: "Add source", source_upload_file: "Upload a file", source_import_link: "Import a link", source_enter_manually: "Enter manually",
      source_type: "Source type", source_all_types: "All types", source_file: "File upload", source_link: "Imported link", source_manual: "Manual entry",
      source_search: "Search sources", source_search_hint: "Title, filename, or source URL", source_clear: "Clear filters", review_queue: "Review queue",
      source_results: "Results", source_empty: "No sources to display.", source_no_match: "No sources match your search or filters.",
      source_loading: "Loading sources…", source_load_error: "Could not load sources.", source_retry: "Retry",
      source_dates: "Dates", source_no_dates: "No dates added", source_open: "Open", source_close: "Close", source_cancel: "Cancel",
      source_file_hint: "PDF, document, or image up to 20 MB.", source_link_hint: "Use a direct link to a web page or PDF.",
      source_choose_file: "Choose file", source_no_file: "No file selected",
      source_edit: "Edit draft", source_save: "Save changes", source_saved: "Draft changes saved.", source_busy: "Saving draft…",
      source_importing: "Extracting text and saving draft…", source_extracted: "Extracted text", source_content: "Source content",
      source_reference: "Reference", source_filename: "Filename", source_original_link: "Imported from", source_id: "Source ID", source_advanced: "Keywords and follow-up questions",
      source_date_error: "The expiry date must be on or after the effective date.", source_title_error: "Enter a title in at least one language.",
      source_content_error: "Enter a summary or details in at least one language.", source_edit_conflict: "This source changed or can no longer be edited. Close and reopen it to see its current status.",
      source_method_plain: "Plain text", source_method_pdf: "PDF text layer", source_method_ocr: "Optical character recognition (OCR)",
      search_readiness: "Search readiness", search_ready: "Search ready", search_unverified: "Unverified", search_inactive: "Outside search",
      search_indexed_passages: "Searchable passages", search_provider: "Embedding model", search_publishing: "Verifying the search index…",
      index_title: "Search index", index_sources: "Indexed sources", index_passages: "Embedded passages",
      index_pdfs: "PDF files", index_pdf_pages: "PDF pages", index_forms: "Forms", index_forms_note: "Includes forms in PDFs",
      index_pdf_records: "{n} source records", index_page_coverage: "Page counts for {known} of {total} PDFs",
      index_video_transcripts: "{n} transcripts", index_video_descriptions: "{n} descriptions",
      index_video_metadata: "{n} title only", index_video_unknown: "{n} other",
      format_pdf: "PDF", format_web: "Web pages", format_video: "Videos", format_playlist: "Playlists",
      format_image: "Images", format_spreadsheet: "Spreadsheets", format_document: "Document", format_data: "Data file",
      format_audio: "Audio", format_record: "Record", format_other: "Other formats", resource_format: "Format",
      resource_open: "View source", source_citation_page: "Cited page", source_total_pages: "Pages in PDF",
      coverage_body: "Transcript", coverage_publisher_description: "Publisher description", coverage_metadata_only: "Title only",
      source_pagination: "Pagination", source_previous: "Previous", source_next: "Next",
      source_page: "Page {page} of {total}", source_range: "{first}–{last} of {total} sources",
      passage_all_languages: "All languages", passage_ar: "Arabic", passage_en: "English",
      passage_heading: "Passage {n} · {language}", passage_empty: "No passages in this language.", passage_total: "{n} passages",
      search_publish_failed: "Search verification failed. Check this source’s status and try publishing again.",
      search_published: "Published and verified in search.", replacement_published: "Replacement published and verified in search.",
      source_replace: "Replace source", source_replacement_title: "Add replacement draft", replacement_history: "Replacement history",
      source_replacement_hint: "Yousr keeps using the current version until the replacement is published and verified in search.",
      replacement_created: "Replacement draft created", replacement_completed: "Replacement published", replacement_unlink: "Unlink replacement",
      replacement_unlinked: "Replacement unlinked. Both source records are still in the library.", replacement_publish: "Publish replacement"
    },
    ar: {
      service_name: "مساعد التيسيرات الضريبية", skip_main: "انتقل إلى المحتوى", language: "اللغة",
      staff_sign_in: "دخول الموظفين", staff_workspace: "مساحة عمل الموظفين", staff_role: "الدور",
      public_assistant: "المساعد العام", sign_out: "تسجيل الخروج", tab_chat: "مساعد الموظفين",
      tab_admin: "مكتبة المصادر", staff_tools: "أدوات الموظفين", tab_tickets: "التصعيد", analytics_title: "تحليلات الخدمة",
      starter_title: "أسئلة مقترحة", conversation: "المحادثة", question_label: "سؤالك الضريبي",
      input_options: "الصوت والمرفقات", attach_document: "أرفق مستندًا", attach_audio: "أرفق تسجيلًا صوتيًا",
      dictate: "أملِ سؤالك", call_start: "ابدأ مكالمة صوتية", privacy_hint: "تجنّب مشاركة بياناتك الشخصية أو أرقام التسجيل الضريبي.",
      public_disclaimer: "إجابات استرشادية وليست فتوى ضريبية. تحقّق من المصدر الرسمي قبل اتخاذ إجراء.",
      answer_heading: "الإجابة", eligibility_heading: "من يمكنه الاستفادة؟", next_heading: "ما الخطوة التالية؟", deadline_heading: "الموعد",
      eligibility_unknown: "راجع شروط الاستفادة في المستند المشار إليه لمعرفة ما ينطبق على حالتك.",
      next_unknown: "راجع المستند المشار إليه لمعرفة إجراءات التقديم وقناة الخدمة المناسبة.",
      deadline_unknown: "راجع المستند المشار إليه لمعرفة ما إذا كانت هناك مهلة تنطبق على حالتك.",
      official_sources: "المصادر الرسمية", other_sources: "مراجع أخرى", support_heading: "تواصل مع مصلحة الضرائب المصرية",
      support_intro: "تواصل مع المصلحة للاستفسار عن حالتك.", support_site: "صفحة التواصل الرسمية",
      support_call: "اتصل على ١٦٣٩٥", sample_reference: "مرجع توضيحي", staff_source: "مرجع إداري",
      ingest_title: "استيراد مصدر للمراجعة", ingest_hint: "تُحفظ الملفات والروابط كمسودات للمراجعة.",
      up_btn: "حفظ الملف كمسودة", url_btn: "حفظ الرابط كمسودة", src_title: "المصادر المستوردة",
      hotadd_title: "إضافة مسودة يدويًا", hotadd_hint: "أضف عنوانًا وملخصًا أو تفاصيل بلغة واحدة على الأقل.",
      hotadd_btn: "حفظ المسودة", added: "تم حفظ المسودة.", ingested: "تم حفظ المسودة", actions: "الإجراءات",
      status_all: "كل الحالات", status_draft: "مسودة", status_review: "قيد المراجعة", status_published: "منشور",
      status_superseded: "تم استبداله", send_review: "إرسال للمراجعة", return_draft: "إعادة إلى المسودة", publish_source: "نشر",
      supersede_source: "وضع علامة تم الاستبدال", preview_source: "معاينة", refresh_sources: "تم تحديث حالة المصدر.",
      status_open: "مفتوحة", status_handed_off: "مُحالة", status_closed: "مُغلقة", ticket_owner: "المكلّف",
      unassigned: "غير مُعيّن", ticket_activity: "سجل النشاط", save_ticket: "حفظ التغييرات",
      ticket_saved: "تم تحديث التذكرة.", field_title_ar: "العنوان بالعربية", field_title_en: "العنوان بالإنجليزية",
      field_ref_ar: "المرجع بالعربية", field_ref_en: "المرجع بالإنجليزية", field_source: "رابط المصدر",
      field_summary_ar: "الملخص بالعربية", field_summary_en: "الملخص بالإنجليزية",
      field_details_ar: "التفاصيل بالعربية (نقطة في كل سطر)", field_details_en: "التفاصيل بالإنجليزية (نقطة في كل سطر)",
      field_keywords_ar: "الكلمات المفتاحية بالعربية (مفصولة بفواصل)", field_keywords_en: "الكلمات المفتاحية بالإنجليزية (مفصولة بفواصل)",
      field_follow_ar: "أسئلة المتابعة بالعربية (سؤال في كل سطر)", field_follow_en: "أسئلة المتابعة بالإنجليزية (سؤال في كل سطر)",
      add_source: "إضافة مصدر", source_upload_file: "رفع ملف", source_import_link: "استيراد رابط", source_enter_manually: "إدخال يدوي",
      source_type: "نوع المصدر", source_all_types: "كل الأنواع", source_file: "ملف مرفوع", source_link: "رابط مستورد", source_manual: "مدخل يدوي",
      source_search: "البحث في المصادر", source_search_hint: "العنوان أو اسم الملف أو رابط المصدر", source_clear: "مسح الفلاتر", review_queue: "قائمة المراجعة",
      source_results: "النتائج", source_empty: "لا توجد مصادر لعرضها.", source_no_match: "لا توجد مصادر تطابق البحث أو الفلاتر.",
      source_loading: "جارٍ تحميل المصادر…", source_load_error: "تعذّر تحميل المصادر.", source_retry: "إعادة المحاولة",
      source_dates: "التواريخ", source_no_dates: "لم تُضف تواريخ", source_open: "فتح", source_close: "إغلاق", source_cancel: "إلغاء",
      source_file_hint: "ملف PDF أو مستند أو صورة بحجم يصل إلى 20 ميغابايت.", source_link_hint: "استخدم رابطًا مباشرًا لصفحة أو ملف PDF.",
      source_choose_file: "اختر ملفًا", source_no_file: "لم يُحدد ملف",
      source_edit: "تعديل المسودة", source_save: "حفظ التعديلات", source_saved: "تم حفظ تعديلات المسودة.", source_busy: "جارٍ حفظ المسودة…",
      source_importing: "جارٍ استخراج النص وحفظ المسودة…", source_extracted: "النص المستخرج", source_content: "محتوى المصدر",
      source_reference: "المرجع", source_filename: "اسم الملف", source_original_link: "الرابط المستورد", source_id: "معرّف المصدر", source_advanced: "الكلمات المفتاحية وأسئلة المتابعة",
      source_date_error: "يجب أن يكون تاريخ الانتهاء في تاريخ السريان أو بعده.", source_title_error: "أدخل العنوان بلغة واحدة على الأقل.",
      source_content_error: "أدخل ملخصًا أو تفاصيل بلغة واحدة على الأقل.", source_edit_conflict: "تغيّر هذا المصدر أو لم يعد متاحًا للتعديل. أغلقه ثم أعد فتحه لمعرفة حالته الحالية.",
      source_method_plain: "نص عادي", source_method_pdf: "طبقة النص في ملف PDF", source_method_ocr: "التعرّف الضوئي على الحروف (OCR)",
      search_readiness: "جاهزية البحث", search_ready: "جاهز للبحث", search_unverified: "غير متحقق منه", search_inactive: "خارج البحث",
      search_indexed_passages: "المقاطع المتاحة للبحث", search_provider: "نموذج التضمين", search_publishing: "جارٍ التحقق من فهرس البحث…",
      index_title: "فهرس البحث", index_sources: "المصادر المفهرسة", index_passages: "المقاطع المضمَّنة",
      index_pdfs: "ملفات PDF", index_pdf_pages: "صفحات ملفات PDF", index_forms: "النماذج", index_forms_note: "تشمل النماذج داخل ملفات PDF",
      index_pdf_records: "{n} سجل في المكتبة", index_page_coverage: "عدد الصفحات معروف في {known} من {total} ملف",
      index_video_transcripts: "{n} نص مفرّغ", index_video_descriptions: "{n} وصف", index_video_metadata: "{n} عنوان فقط", index_video_unknown: "{n} أخرى",
      format_pdf: "PDF", format_web: "صفحات ويب", format_video: "فيديوهات", format_playlist: "قوائم تشغيل",
      format_image: "صور", format_spreadsheet: "جداول البيانات", format_document: "مستند", format_data: "ملف بيانات",
      format_audio: "صوت", format_record: "سجل", format_other: "أنواع أخرى", resource_format: "الصيغة",
      resource_open: "عرض المصدر", source_citation_page: "صفحة المرجع", source_total_pages: "عدد صفحات PDF",
      coverage_body: "نص مفرّغ", coverage_publisher_description: "وصف الناشر", coverage_metadata_only: "العنوان فقط",
      source_pagination: "التنقّل بين الصفحات", source_previous: "السابق", source_next: "التالي",
      source_page: "الصفحة {page} من {total}", source_range: "{first}–{last} من {total} مصدر",
      passage_all_languages: "كل اللغات", passage_ar: "العربية", passage_en: "الإنجليزية",
      passage_heading: "المقطع {n} · {language}", passage_empty: "لا توجد مقاطع بهذه اللغة.", passage_total: "{n} مقطع",
      search_publish_failed: "تعذّر التحقق من فهرس البحث. تحقّق من حالة المصدر ثم أعد محاولة النشر.",
      search_published: "تم النشر والتحقق من جاهزية البحث.", replacement_published: "تم نشر المصدر البديل والتحقق من جاهزيته للبحث.",
      source_replace: "استبدال المصدر", source_replacement_title: "إضافة مسودة بديلة", replacement_history: "سجل الاستبدال",
      source_replacement_hint: "يستمر يُسْر في استخدام النسخة الحالية حتى تُنشر النسخة البديلة ويُتحقق من جاهزيتها للبحث.",
      replacement_created: "إنشاء مسودة بديلة", replacement_completed: "نشر المصدر البديل", replacement_unlink: "إلغاء ربط البديل",
      replacement_unlinked: "تم إلغاء الربط. لا يزال المصدران موجودين في المكتبة.", replacement_publish: "نشر المصدر البديل"
    }
  };
  Object.assign(UI.en, {
    call_start: "Talk to Yousr", call_toolbar: "Call", live_call: "Call with Yousr", mute_mic: "Mute", unmute_mic: "Unmute",
    stop_speaking: "Stop speaking", call_settings: "Call settings", call_muted: "Microphone muted",
    call_reconnecting: "Reconnecting", auto_interrupt: "Interrupt by speaking",
    voice_text_only: "Audio playback is unavailable. You can read the reply in the transcript.",
    voice_unclear: "Try moving closer to the microphone or using push-to-talk in call settings.",
    call_turn_lost: "Connection recovered. Repeat your last question if it wasn’t answered."
  });
  Object.assign(UI.ar, {
    call_start: "تحدّث مع يُسْر", call_toolbar: "مكالمة", live_call: "مكالمة مع يُسْر", mute_mic: "كتم الميكروفون", unmute_mic: "تشغيل الميكروفون",
    stop_speaking: "إيقاف الرد الصوتي", call_settings: "إعدادات المكالمة", call_muted: "الميكروفون مكتوم",
    call_reconnecting: "جارٍ إعادة الاتصال", auto_interrupt: "مقاطعة الرد بالكلام",
    voice_text_only: "تعذّر تشغيل الصوت. يمكنك قراءة الرد في المحادثة.",
    voice_unclear: "جرّب تقرّب من الميكروفون أو تستخدم «اضغط للتحدث» في إعدادات المكالمة.",
    call_turn_lost: "عاد الاتصال. أعد طرح سؤالك الأخير إذا لم يصلك الرد."
  });
  Object.assign(UI.en, {
    recap_title: "Call recap", recap_discussed: "What we discussed", recap_next: "Next steps",
    recap_sources: "Deadlines and sources", recap_open: "Open questions", recap_copy: "Copy recap",
    recap_empty: "No completed exchanges in this call.", recap_social: "We exchanged greetings and had a quick chat.", recap_retry: "Retry recap",
    recap_failed: "The recap could not be prepared.", incomplete_speech: "A spoken question ended before it was transcribed."
  });
  Object.assign(UI.ar, {
    recap_title: "ملخص المكالمة", recap_discussed: "ما ناقشناه", recap_next: "الخطوات التالية",
    recap_sources: "المواعيد والمصادر", recap_open: "أسئلة تحتاج إلى متابعة", recap_copy: "نسخ الملخص",
    recap_empty: "انتهت المكالمة قبل اكتمال أي سؤال وجواب.", recap_social: "تبادلنا التحية وتكلمنا شوية.", recap_retry: "إعادة إنشاء الملخص",
    recap_failed: "تعذّر إعداد الملخص.", incomplete_speech: "انتهى سؤال صوتي قبل اكتمال تحويله إلى نص."
  });
  Object.assign(UI.en, {
    duplicate_title: "Matching sources", duplicate_hint: "Open a match to review it, or confirm that you want to save another copy.",
    duplicate_continue: "Save another copy", duplicate_file: "Identical file", duplicate_url: "Same source link", duplicate_text: "Matching extracted text",
    document_type: "Document type", document_type_unset: "Unspecified", document_law: "Law", document_decree: "Decree",
    document_guide: "Guide", document_form: "Form", document_notice: "Notice", document_faq: "FAQ", document_other: "Other",
    metadata_title: "Metadata suggestions", metadata_hint: "Generate suggestions from the saved source text. Review each excerpt before using a value.",
    metadata_generate: "Suggest from source", metadata_loading: "Checking source excerpts…", metadata_empty: "No new suggestions were supported by these excerpts.",
    metadata_ai: "AI suggestion", metadata_extractive: "Extracted from text", metadata_use: "Use suggestion", metadata_applied: "Added to the form. Save changes to update the draft.",
    retrieval_test: "Test retrieval", retrieval_hint: "Test the saved draft alongside published sources in a private preview. Enter one or both questions.",
    retrieval_run: "Test questions", draft_ar_question: "Arabic question", draft_en_question: "English question", retrieval_running: "Testing saved draft…",
    retrieval_needed: "Enter at least one test question.", retrieval_draft: "This draft", retrieval_no_hits: "No sources matched.",
    retrieval_not_found: "The draft did not match this question.", retrieval_rank: "Draft rank", retrieval_score: "Score"
  });
  Object.assign(UI.ar, {
    duplicate_title: "مصادر مطابقة", duplicate_hint: "افتح مصدرًا مطابقًا لمراجعته، أو أكّد رغبتك في حفظ نسخة إضافية.",
    duplicate_continue: "حفظ نسخة إضافية", duplicate_file: "ملف مطابق", duplicate_url: "رابط المصدر نفسه", duplicate_text: "نص مستخرج مطابق",
    document_type: "نوع المستند", document_type_unset: "غير محدد", document_law: "قانون", document_decree: "قرار",
    document_guide: "دليل", document_form: "نموذج", document_notice: "منشور", document_faq: "أسئلة شائعة", document_other: "أخرى",
    metadata_title: "اقتراحات البيانات", metadata_hint: "أنشئ اقتراحات من نص المصدر المحفوظ وراجع كل مقتطف قبل استخدام القيمة.",
    metadata_generate: "اقتراح من نص المصدر", metadata_loading: "جارٍ فحص مقتطفات المصدر…", metadata_empty: "لا تدعم هذه المقتطفات أي اقتراحات جديدة.",
    metadata_ai: "اقتراح بالذكاء الاصطناعي", metadata_extractive: "مستخرج من النص", metadata_use: "استخدام الاقتراح", metadata_applied: "أُضيفت القيمة إلى النموذج. احفظ التعديلات لتحديث المسودة.",
    retrieval_test: "اختبار الاسترجاع", retrieval_hint: "اختبر المسودة المحفوظة بجانب المصادر المنشورة في معاينة خاصة. أدخل سؤالًا واحدًا أو السؤالين.",
    retrieval_run: "اختبار الأسئلة", draft_ar_question: "سؤال بالعربية", draft_en_question: "سؤال بالإنجليزية", retrieval_running: "جارٍ اختبار المسودة المحفوظة…",
    retrieval_needed: "أدخل سؤالًا واحدًا على الأقل للاختبار.", retrieval_draft: "هذه المسودة", retrieval_no_hits: "لا توجد مصادر مطابقة.",
    retrieval_not_found: "لم تطابق المسودة هذا السؤال.", retrieval_rank: "ترتيب المسودة", retrieval_score: "درجة المطابقة"
  });
  Object.keys(UI).forEach(function (lang) { Object.assign(I18N[lang], UI[lang]); });

  var SUPPORT_UI = {
    en: {
      role_support: "Customer Support Agent", support_inbox: "Customer Support inbox", tickets_title: "Escalation queue",
      ticket_queue: "Ticket queue", ticket_views: "Ticket views", queue_all: "All tickets", queue_mine: "My tickets",
      queue_resolved: "Recently resolved", ticket_empty_view: "No tickets in this view.", ticket_loading: "Loading tickets…",
      status_new: "New", status_in_progress: "In progress", status_waiting: "Waiting for taxpayer", status_resolved: "Resolved",
      handoff_title: "Ticket details", ticket_reference: "Reference", ticket_channel: "Channel", ticket_language: "Language",
      ticket_voice: "Voice call", ticket_chat: "Chat", ticket_unknown: "Earlier ticket", ticket_reason: "Reason for escalation",
      ticket_reason_user_requested_human: "Asked for a person", ticket_reason_low_confidence: "Insufficient evidence",
      ticket_reason_out_of_scope: "Outside the assistant’s scope", ticket_legacy_owner: "Previous owner (review needed)",
      ticket_claim: "Claim ticket", ticket_assign: "Assign", ticket_note: "Internal note", ticket_resolve: "Resolve ticket",
      ticket_reopen: "Reopen ticket", ticket_wait: "Mark as waiting", ticket_resume: "Resume work", ticket_flag: "Flag a knowledge gap",
      ticket_add_note: "Save note", ticket_resolution_label: "Resolution note", ticket_resolution_required: "Enter a resolution note.",
      ticket_changed: "This ticket changed. Review the latest details and try again.", ticket_unavailable: "This ticket is no longer in your queue.",
      ticket_created: "Ticket created", ticket_account_disabled: "Owner account disabled", ticket_oldest: "Oldest open ticket",
      ticket_first_action: "Median time to first action", ticket_minutes: "min", ticket_received: "Request received",
      receipt_title: "Track your support request", receipt_link: "Check ticket status", receipt_invalid: "This ticket link is unavailable.",
      receipt_private: "Keep this link private. It opens your ticket status.", receipt_saved: "Your request is in the Customer Support inbox.",
      receipt_channels: "If you need to speak to a specialist, use the official contact options in the assistant.",
      staff_accounts: "Manage staff accounts", staff_name: "Staff name", staff_create: "Create account", staff_active: "Active",
      staff_disabled: "Disabled", staff_disable: "Disable account", staff_disable_confirm: "Disable this account and return its open tickets to the queue?",
      staff_credential: "Staff access token", staff_credential_hint: "Copy the token and share it privately with the employee. It is shown once.",
      knowledge_gaps: "Knowledge gaps flagged by Support", missing_guidance: "Missing guidance", outdated_guidance: "Outdated guidance",
      unclear_guidance: "Unclear guidance", no_knowledge_gaps: "No knowledge gaps have been flagged.",
      dev_note: "Development mode. Local demo roles are available.", dev_banner: "Development mode. Local demo roles are active."
    },
    ar: {
      role_support: "موظف دعم الممولين", support_inbox: "صندوق دعم الممولين", tickets_title: "تذاكر التصعيد",
      ticket_queue: "قائمة التذاكر", ticket_views: "عرض التذاكر", queue_all: "كل التذاكر", queue_mine: "تذاكري",
      queue_resolved: "حُلّت مؤخرًا", ticket_empty_view: "لا توجد تذاكر في هذا العرض.", ticket_loading: "جارٍ تحميل التذاكر…",
      status_new: "جديدة", status_in_progress: "قيد المعالجة", status_waiting: "بانتظار الممول", status_resolved: "تم الحل",
      handoff_title: "تفاصيل الطلب", ticket_reference: "رقم الطلب", ticket_channel: "القناة", ticket_language: "اللغة",
      ticket_voice: "مكالمة صوتية", ticket_chat: "محادثة", ticket_unknown: "تذكرة سابقة", ticket_reason: "سبب التصعيد",
      ticket_reason_user_requested_human: "طلب التحدث مع موظف", ticket_reason_low_confidence: "المصادر المتاحة غير كافية",
      ticket_reason_out_of_scope: "خارج نطاق المساعد", ticket_legacy_owner: "المكلّف السابق (بحاجة إلى مراجعة)",
      ticket_claim: "استلم التذكرة", ticket_assign: "تعيين المسؤول", ticket_note: "ملاحظة داخلية", ticket_resolve: "تسجيل الحل",
      ticket_reopen: "إعادة فتح التذكرة", ticket_wait: "وضع التذكرة في الانتظار", ticket_resume: "استئناف المعالجة", ticket_flag: "الإبلاغ عن فجوة في المحتوى",
      ticket_add_note: "حفظ الملاحظة", ticket_resolution_label: "ملخص الحل", ticket_resolution_required: "اكتب ملخص الحل.",
      ticket_changed: "تغيّرت التذكرة. راجع أحدث التفاصيل وحاول مرة أخرى.", ticket_unavailable: "لم تعد هذه التذكرة في قائمتك.",
      ticket_created: "إنشاء التذكرة", ticket_account_disabled: "إيقاف حساب المسؤول", ticket_oldest: "أقدم تذكرة مفتوحة",
      ticket_first_action: "الوسيط لزمن بدء المعالجة", ticket_minutes: "دقيقة", ticket_received: "استلمنا طلبك",
      receipt_title: "متابعة طلب الدعم", receipt_link: "تابع حالة التذكرة", receipt_invalid: "رابط التذكرة غير متاح.",
      receipt_private: "احتفظ بهذا الرابط لنفسك. يتيح لك عرض حالة التذكرة.", receipt_saved: "طلبك في صندوق دعم الممولين.",
      receipt_channels: "للتحدث مع مختص، استخدم خيارات التواصل الرسمية في المساعد.",
      staff_accounts: "إدارة حسابات الموظفين", staff_name: "اسم الموظف", staff_create: "إنشاء حساب", staff_active: "نشط",
      staff_disabled: "موقوف", staff_disable: "إيقاف الحساب", staff_disable_confirm: "هل تريد إيقاف الحساب وإعادة تذاكره المفتوحة إلى القائمة؟",
      staff_credential: "رمز دخول الموظف", staff_credential_hint: "انسخ الرمز وشاركه مع الموظف عبر قناة آمنة. يُعرض مرة واحدة.",
      knowledge_gaps: "فجوات المحتوى التي أبلغ عنها الدعم", missing_guidance: "إرشادات غير متوفرة", outdated_guidance: "إرشادات قديمة",
      unclear_guidance: "إرشادات غير واضحة", no_knowledge_gaps: "لم يبلّغ فريق الدعم عن فجوات في المحتوى.",
      dev_note: "وضع التطوير. يمكنك تجربة الأدوار محليًا.", dev_banner: "وضع التطوير. أدوار التجربة المحلية متاحة."
    }
  };
  Object.keys(SUPPORT_UI).forEach(function (lang) { Object.assign(I18N[lang], SUPPORT_UI[lang]); });
  Object.assign(I18N.en, { chat_list: "Chats", chat_untitled: "Untitled chat", chat_older: "Load earlier messages",
    chat_loading: "Loading messages…", chat_load_error: "Couldn’t load these messages.", chat_retry: "Try again",
    chat_unavailable: "This conversation is unavailable. Start a new chat to continue.",
    chat_delete: "Delete chat", chat_delete_confirm: "Permanently delete this chat and its messages? Submitted support tickets will be kept.",
    chat_deleted: "Chat deleted.", chat_delete_error: "Couldn’t delete the chat. Try again.",
    call_chat_unready: "Load the conversation or start a new chat before calling.",
    call_chat_busy: "Wait for the current reply before calling.",
    message_edit: "Edit", message_revert: "Revert",
    message_edit_confirm: "Remove this message and everything after it, then edit it in the message box?",
    message_revert_confirm: "Remove this message and everything after it from the chat?",
    message_revert_error: "Couldn’t revert the message. Reload the conversation and try again." });
  Object.assign(I18N.ar, { chat_list: "المحادثات", chat_untitled: "محادثة بلا عنوان", chat_older: "عرض الرسائل السابقة",
    chat_loading: "جارٍ تحميل الرسائل…", chat_load_error: "تعذّر تحميل الرسائل.", chat_retry: "حاول مرة أخرى",
    chat_unavailable: "المحادثة غير متاحة. ابدأ محادثة جديدة للمتابعة.",
    chat_delete: "حذف المحادثة", chat_delete_confirm: "تحذف المحادثة ورسائلها نهائيًا؟ طلبات الدعم اللي أرسلتها هتفضل موجودة.",
    chat_deleted: "تم حذف المحادثة.", chat_delete_error: "تعذّر حذف المحادثة. حاول مرة تانية.",
    call_chat_unready: "حمّل المحادثة أو ابدأ محادثة جديدة قبل المكالمة.",
    call_chat_busy: "انتظر الرد الحالي قبل بدء المكالمة.",
    message_edit: "تعديل", message_revert: "تراجع",
    message_edit_confirm: "تحذف الرسالة وكل اللي بعدها وتعدّلها في خانة الكتابة؟",
    message_revert_confirm: "تحذف الرسالة وكل اللي بعدها من المحادثة؟",
    message_revert_error: "تعذّر التراجع عن الرسالة. أعد تحميل المحادثة وحاول مرة تانية." });

  Object.assign(I18N.en, {
    feedback_heading: "Reply feedback", feedback_helpful: "Helpful", feedback_not_helpful: "Not helpful",
    feedback_saved: "Feedback saved", feedback_error: "Couldn’t save feedback. Try again.",
    feedback_reason: "What went wrong? (optional)", feedback_wrong_answer: "Wrong answer",
    feedback_lost_context: "Lost context", feedback_source_issue: "Source issue", feedback_no_answer: "No useful answer",
    feedback_misheard: "Misheard me", feedback_unclear: "Unclear answer", feedback_call: "Give feedback on this call",
    feedback_queue: "Answer feedback", feedback_open: "Open", feedback_fixed: "Fixed", feedback_dismissed: "Dismissed",
    feedback_empty: "No reports in this view.", feedback_queue_error: "Couldn’t load feedback. Try refreshing.",
    feedback_mark_fixed: "Mark fixed", feedback_dismiss: "Dismiss", feedback_reopen: "Reopen",
    feedback_content: "Data Editor", feedback_engineering: "Engineering", feedback_no_reason: "No reason selected", feedback_chat: "Chat", feedback_voice: "Voice",
    feedback_refresh: "Refresh", feedback_next: "Next", feedback_previous: "Previous"
  });
  Object.assign(I18N.ar, {
    feedback_heading: "تقييم الرد", feedback_helpful: "مفيد", feedback_not_helpful: "غير مفيد",
    feedback_saved: "تم حفظ التقييم", feedback_error: "تعذّر حفظ التقييم. حاول مرة أخرى.",
    feedback_reason: "إيه المشكلة؟ (اختياري)", feedback_wrong_answer: "الإجابة غلط",
    feedback_lost_context: "نسي سياق المحادثة", feedback_source_issue: "مشكلة في المصدر", feedback_no_answer: "مفيش إجابة مفيدة",
    feedback_misheard: "فهم كلامي غلط", feedback_unclear: "الإجابة مش واضحة", feedback_call: "قيّم ردود المكالمة",
    feedback_queue: "تقييمات الإجابات", feedback_open: "مفتوحة", feedback_fixed: "تم الإصلاح", feedback_dismissed: "مستبعدة",
    feedback_empty: "مفيش بلاغات في القائمة دي.", feedback_queue_error: "تعذّر تحميل التقييمات. حاول تحدّث القائمة.",
    feedback_mark_fixed: "تم الإصلاح", feedback_dismiss: "استبعاد", feedback_reopen: "إعادة الفتح",
    feedback_content: "محرّر البيانات", feedback_engineering: "الفريق التقني", feedback_no_reason: "من غير سبب محدد", feedback_chat: "كتابة", feedback_voice: "مكالمة",
    feedback_refresh: "تحديث", feedback_next: "التالي", feedback_previous: "السابق"
  });

  var state = { ui: "ar", mode: "external", tickets: [], health: null,
    sources: [], replacements: [], replacementTarget: null, sourceId: null, sourceLoad: "idle", sourceRequest: 0, statsRequest: 0,
    inventory: null, sourcePage: 1, passagePage: 1, passageRequest: 0, passages: null, passageLoad: "idle",
    role: "customer", token: "", devMode: false, period: "week", embed: false, staff: false, receipt: false,
    activeTab: null, ticketId: null, ticketFilter: "unassigned", ticketRequest: 0 };
  var chats = [], activeChat, chatStorageKey;
  var SS_ROLE = "tax02.staff.role", SS_TOKEN = "tax02.token";
  var STAFF_WORKSPACES = {
    admin: { path: "/data-editor", tab: "admin" },
    support: { path: "/support", tab: "tickets" },
    superadmin: { path: "/superadmin", tab: "stats" }
  };
  function store(k, v, session) { try { var s = session ? sessionStorage : localStorage; if (v == null) s.removeItem(k); else s.setItem(k, v); } catch (e) {} }
  function recall(k, session) { try { return (session ? sessionStorage : localStorage).getItem(k); } catch (e) { return null; } }
  function isAdmin() { return state.role === "admin" || state.role === "superadmin"; }
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var t = function (k) { return (I18N[state.ui] && I18N[state.ui][k]) || I18N.en[k] || k; };

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function inline(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"); }
  function md(text) {
    var out = [], list = false;
    String(text).split(/\r?\n/).forEach(function (line) {
      var m;
      if ((m = /^\s*[-•]\s+(.*)$/.exec(line))) { if (!list) { out.push("<ul>"); list = true; } out.push("<li>" + inline(m[1]) + "</li>"); return; }
      if (list) { out.push("</ul>"); list = false; }
      if ((m = /^>\s?(.*)$/.exec(line))) { out.push("<blockquote>" + inline(m[1]) + "</blockquote>"); return; }
      if (line.trim()) out.push("<p>" + inline(line) + "</p>");
    });
    if (list) out.push("</ul>");
    return out.join("");
  }
  function toast(msg) { var x = $("#toast"); x.textContent = msg; x.hidden = false; clearTimeout(toast._t); toast._t = setTimeout(function () { x.hidden = true; }, 2600); }
  function copy(text) {
    var done = function () { toast(t("copied")); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
    function fallback() { var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch (e) {} ta.remove(); done(); }
  }
  function api(path, opts) {
    opts = opts || {}; opts.headers = opts.headers || {};
    if (state.token) opts.headers["X-Role-Token"] = state.token;  // the server re-checks the role on every protected route
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) { var e = new Error(j.detail || r.statusText); e.data = j; e.status = r.status; throw e; } return j; });
    });
  }
  function post(path, body) { return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
  var reviewedAnswers = window.initReviewedAnswers({ api: api, language: function () { return state.ui; },
    sources: function () { return state.sources || []; }, loadSources: loadKb });

  /* ---------- i18n / layout ---------- */
  function applyUi() {
    document.documentElement.lang = state.ui;
    document.documentElement.dir = state.ui === "ar" ? "rtl" : "ltr";
    var title = { superadmin: "dashboard_title", support: "support_inbox" }[state.role] || "staff_workspace";
    document.title = state.receipt ? t("receipt_title") + " · " + t("app_title")
      : state.staff ? t(title) + " · " + t("app_title") : t("app_title") + " · " + t("service_name");
    $$("[data-i18n]").forEach(function (node) { node.textContent = t(node.dataset.i18n); });
    reviewedAnswers.localize();
    $$("[data-i18n-label]").forEach(function (node) {
      var label = t(node.dataset.i18nLabel);
      node.setAttribute("aria-label", label);
      if (node.closest(".message-actions")) node.title = label;
    });
    $$("[data-i18n-ph]").forEach(function (node) { node.placeholder = t(node.dataset.i18nPh); });
    $$("#langSeg button").forEach(function (button) { button.setAttribute("aria-pressed", button.dataset.ui === state.ui); });
    if (state.receipt) { if (state.receiptInfo) renderReceipt(state.receiptInfo); return; }
    $("#disclaimer").textContent = t("public_disclaimer");
    if (activeChat) { renderChatSwitcher(); refreshChatControls(); }
    $("#callMute").textContent = t(call.muted ? "unmute_mic" : "mute_mic");
    showSourceFileName();
    if (call.on) setPhase(call.phase);
    renderPresets();
    loadDeadlines();
    if (state.staffIdentity) {
      $("#roleName").textContent = t("role_" + state.role);
      if (state.activeTab) showTab(state.activeTab, true);
      if ($("#indexedPassages").open) renderPassages();
    }
  }
  function renderPresets() {
    var box = $("#presets"); box.replaceChildren();
    PRESETS[state.ui].forEach(function (q) {
      var button = el("button", "preset", q);
      button.type = "button";
      button.onclick = function () { ask(q); };
      box.appendChild(button);
    });
  }
  function botMsg(lang) {
    var message = el("article", "msg bot");
    message.dir = lang === "ar" ? "rtl" : "ltr";
    message.lang = lang;
    message.appendChild(el("div", "botname", I18N[lang].bot_name));
    return message;
  }
  function showTab(name, silent) {
    if (call.on && state.activeTab === "chat" && name !== "chat") endCall();
    state.activeTab = name;
    $$("#tabs button").forEach(function (button) {
      button.classList.toggle("active", button.dataset.tab === name);
      if (button.dataset.tab === name) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    $$(".tab").forEach(function (section) { section.classList.toggle("active", section.id === "tab-" + name); });
    $("#staffTools summary").classList.toggle("active", !!$("#staffTools button.active"));
    if (name === "admin") { loadKb(); loadKnowledgeGaps(); }
    if (name === "analytics") { loadAnalytics(); loadHealth(); }
    if (name === "tickets") loadTickets(true);
    if (name === "stats") loadStats();
    if (!silent) track("tab_view", name);
  }

  function track(event, target) {
    try {
      fetch("/api/track", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ event: event, target: target, role: state.role || "customer", session_id: activeChat?.session || null }) }).catch(function () {});
    } catch (e) {}
  }
  function showStaffSignIn() {
    $(".staff-link").hidden = true;
    $(".public-link").hidden = false;
    $("#roleScreen").hidden = false;
    $("#roleDevNote").hidden = !state.devMode;
    $("#staffTokenLabel").hidden = false;
    $("#tokenInput").required = !state.devMode;
    showTab(null, true);
  }
  function submitToken(event) {
    event.preventDefault();
    var role = $("#staffRole").value;
    var token = $("#tokenInput").value.trim() || (state.devMode ? "demo:" + role : "");
    $("#tokenMsg").textContent = "";
    checkStaff(role, token).then(function (staff) {
      if (staff) enterWorkspace(role, token, staff);
      else $("#tokenMsg").textContent = t("token_bad");
    }).catch(function () { $("#tokenMsg").textContent = t("error"); });
  }
  function checkStaff(role, token) {
    return fetch("/api/auth/check?role=" + role, { headers: { "X-Role-Token": token } })
      .then(function (response) { return response.ok ? response.json().then(function (data) { return data.staff; }) : null; });
  }
  function enterWorkspace(role, token, staff) {
    var workspace = STAFF_WORKSPACES[role];
    if (location.pathname !== workspace.path) history.replaceState(null, "", workspace.path + location.search + location.hash);
    state.role = role;
    state.token = token;
    state.staffIdentity = staff;
    state.mode = "internal";
    if (role === "admin" || role === "superadmin") initChats();
    store(SS_ROLE, role, true);
    store(SS_TOKEN, token || null, true);
    $("#tokenInput").value = "";
    $("#roleScreen").hidden = true;
    $("#workspaceHeading").hidden = false;
    $("#tabs").hidden = role === "support";
    $("#signOut").hidden = false;
    $("#devBanner").hidden = !state.devMode;
    $("#roleName").textContent = t("role_" + role);
    document.body.dataset.role = role;
    if (role === "support") {
      $("#workspaceTitle").dataset.i18n = "support_inbox";
      $("#workspaceTitle").textContent = t("support_inbox");
      document.title = t("support_inbox") + " · " + t("app_title");
    }
    if (role === "superadmin") {
      state.ticketFilter = "all";
      $("#ticketAccounts").hidden = false;
      $("#workspaceTitle").dataset.i18n = "dashboard_title";
      $("#workspaceTitle").textContent = t("dashboard_title");
      $("#dashboardIntro").hidden = false;
      $("#devBanner").dataset.i18n = "dashboard_dev";
      $("#devBanner").textContent = t("dashboard_dev");
      $("#tabs").append(...$$("#staffTools button"));
      $("#staffTools").hidden = true;
      document.title = t("dashboard_title") + " · " + t("app_title");
    }
    $$("#tabs button").forEach(function (button) { button.hidden = !button.dataset.roles.split(" ").includes(role); });
    showTab(workspace.tab, true);
    $(role === "admin" ? "#main" : "#workspaceTitle").focus();
    track("role_switch", role);
  }

  /* ---------- chat ---------- */
  function savedChats(value = recall(chatStorageKey, state.staff || state.embed)) {
    try {
      var saved = JSON.parse(value);
      if (Array.isArray(saved?.items)) {
        saved.items = saved.items.filter(function (entry) {
          return /^ses-[0-9a-f]{32}$/.test(entry?.session) && typeof entry.title === "string";
        });
        return saved;
      }
    } catch (e) {}
    return { items: [] };
  }
  function saveChats({ updated, removed } = {}) {
    // Keep only session references and short masked titles in browser storage.
    var entries = new Map(savedChats().items.map(function (item) { return [item.session, item]; }));
    if (removed) entries.delete(removed);
    if (updated?.session) entries.set(updated.session, { session: updated.session, title: updated.title });
    var active = activeChat?.session;
    store(chatStorageKey, JSON.stringify({ items: Array.from(entries.values()), active: entries.has(active) ? active : null }), state.staff || state.embed);
  }
  function makeChat(entry) {
    return { session: entry?.session || null, title: entry?.title || "", messages: document.createDocumentFragment(),
      loaded: !entry, busy: false, loading: false, historyError: false, before: null, draft: "", file: null, privacy: null };
  }
  function initChats() {
    chatStorageKey = "tax02.chats." + (state.staff ? "staff." + state.staffIdentity.id : state.embed ? "embed" : "public");
    var saved = savedChats();
    chats = saved.items.map(makeChat);
    var selected = chats.find(function (chat) { return chat.session === saved.active; });
    if (!selected) { selected = makeChat(); chats.push(selected); }
    switchChat(selected);
  }
  function renderChatSwitcher(reveal) {
    $("#chatContextMenu").hidePopover();
    var group = $("#chatSwitcher"), focused = document.activeElement.dataset.chatIndex;
    group.replaceChildren(...chats.map(function (chat, index) {
      var button = el("button", null, chat.title || t("chat_untitled"));
      button.type = "button";
      button.dir = "auto";
      button.title = button.textContent;
      button.dataset.chatIndex = index;
      button.setAttribute("aria-pressed", chat === activeChat);
      button.disabled = call.on;
      button.onclick = function () { switchChat(chat, true); };
      button.oncontextmenu = function (event) {
        event.preventDefault();
        openChatContextMenu(chat, button, event.clientX, event.clientY);
      };
      button.onkeydown = function (event) {
        if (event.key !== "ContextMenu" && !(event.shiftKey && event.key === "F10")) return;
        event.preventDefault();
        var bounds = button.getBoundingClientRect();
        openChatContextMenu(chat, button, state.ui === "ar" ? bounds.right : bounds.left, bounds.bottom);
      };
      return button;
    }));
    if (focused != null) group.children[focused]?.focus({ preventScroll: true });
    if (reveal) group.querySelector('[aria-pressed="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  function switchChat(chat, reveal, removed) {
    if (call.on || chat === activeChat) return;
    var messages = $("#messages");
    if (activeChat) {
      activeChat.draft = $("#input").value;
      activeChat.scroll = messages.scrollTop;
      activeChat.messages.append(...messages.childNodes);
    }
    activeChat = chat;
    $("#input").value = chat.draft;
    $("#fileInput").value = "";
    showChatFile();
    messages.appendChild(chat.messages);
    messages.scrollTop = chat.scroll ?? messages.scrollHeight;
    renderChatSwitcher(reveal);
    refreshChatControls();
    saveChats({ removed });
    if (!chat.loaded) loadChatHistory(chat);
  }
  function chatBox(chat) { return chat === activeChat ? $("#messages") : chat.messages; }
  function refreshChatControls() {
    $("#newChat").disabled = call.on;
    if (call.on) $("#chatContextMenu").hidePopover();
    $("#input").disabled = call.on || !activeChat.loaded;
    $("#sendBtn").disabled = call.on || activeChat.busy || !activeChat.loaded;
    $$("#messages .message-actions button").forEach(function (button) {
      button.disabled = call.on || activeChat.busy || activeChat.loading;
    });
    $$("#chatSwitcher button").forEach(function (button) { button.disabled = call.on; });
    var messages = $("#messages"), privacy = $("#piiBanner"), pii = activeChat.privacy;
    if (messages.childElementCount) messages.tabIndex = 0;
    else messages.removeAttribute("tabindex");
    privacy.hidden = !pii?.detected;
    if (!privacy.hidden) privacy.textContent = pii[state.ui === "ar" ? "reminder_ar" : "reminder_en"];
    var historyStatus = $("#chatHistoryStatus"), historyButton = $("#chatHistoryButton");
    var unavailable = activeChat.historyError === "unavailable";
    historyStatus.textContent = activeChat.loading ? t("chat_loading") : unavailable ? t("chat_unavailable")
      : activeChat.historyError ? t("chat_load_error") : "";
    historyButton.hidden = activeChat.loading || !(activeChat.historyError || activeChat.before);
    historyButton.textContent = t(unavailable ? "ai_new" : activeChat.historyError ? "chat_retry" : "chat_older");
    $("#chatHistory").hidden = !historyStatus.textContent && historyButton.hidden;
  }
  function showChatFile() {
    var file = activeChat.file, chip = $("#fileChip");
    chip.hidden = !file;
    chip.textContent = file ? "📎 " + t("file_attached") + ": " + file.name : "";
  }
  async function loadChatHistory(chat) {
    if (chat.loading) return;
    chat.loading = true;
    chat.historyError = false;
    refreshChatControls();
    try {
      var params = new URLSearchParams({ mode: state.mode });
      if (chat.before) params.set("before", chat.before);
      var history = await api("/api/chat/history?" + params, { headers: { "X-Chat-Session": chat.session }, cache: "no-store" });
      if (!chats.includes(chat)) return;
      var rendered = renderHistory(history, chat);
      var box = chatBox(chat);
      var previousHeight = box.scrollHeight;
      var previousScroll = box.scrollTop;
      box.prepend(rendered.fragment);
      if (chat === activeChat) {
        if (chat.loaded) box.scrollTop = previousScroll + box.scrollHeight - previousHeight;
        else scrollDown();
      }
      if (!chat.loaded) chat.privacy = rendered.latestReply?.pii;
      chat.before = history.before;
      chat.loaded = true;
    } catch (e) { chat.historyError = e.status === 404 ? "unavailable" : true; }
    finally {
      chat.loading = false;
      if (chat === activeChat) refreshChatControls();
    }
  }
  function renderHistory(history, chat) {
    var fragment = document.createDocumentFragment(), latestReply;
    history.messages.forEach(function (message) {
      if (message.role === "user") {
        var bubble = userMessage(message.text);
        addMessageActions(chat, bubble, message.id);
        fragment.appendChild(bubble);
      } else if (message.role === "assistant") {
        latestReply = Object.assign({ answer: message.text, lang: message.lang, feedback: message.feedback,
          session_id: chat.session }, message.display);
        fragment.appendChild(botMessage(latestReply));
      }
    });
    return { fragment: fragment, latestReply: latestReply };
  }
  function addMessageActions(chat, bubble, turnId) {
    if (!turnId || state.embed) return;
    var actions = el("div", "message-actions");
    var icons = {
      message_edit: '<path d="m14 6 4 4M4 20l4.5-1 11-11a2.8 2.8 0 0 0-4-4l-11 11L4 20Z"/>',
      message_revert: '<path d="M3 11a9 9 0 1 1 2.6 7.4M3 5v6h6m3-4v5l3 2"/>'
    };
    Object.entries(icons).forEach(function ([action, icon]) {
      var button = el("button");
      button.type = "button";
      button.dataset.i18nLabel = action;
      button.setAttribute("aria-label", t(action));
      button.title = t(action);
      button.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">' + icon + '</svg>';
      button.disabled = call.on || chat.busy || chat.loading;
      button.onclick = function () { revertMessage(chat, bubble, turnId, action === "message_edit"); };
      actions.appendChild(button);
    });
    bubble.appendChild(actions);
  }
  async function revertMessage(chat, bubble, turnId, edit) {
    if (chat !== activeChat || chat.busy || chat.loading || call.on) return;
    if (!window.confirm(t(edit ? "message_edit_confirm" : "message_revert_confirm"))) return;
    var text = bubble.firstChild.textContent.split(" [attached:", 1)[0];
    if (text === "(document)") text = "";
    chat.busy = true;
    refreshChatControls();
    try {
      var history = await api("/api/chat/turns/" + encodeURIComponent(turnId) + "?mode=" + encodeURIComponent(state.mode), {
        method: "DELETE", headers: { "X-Chat-Session": chat.session }
      });
      if (!chats.includes(chat)) return;
      var rendered = renderHistory(history, chat);
      chatBox(chat).replaceChildren(rendered.fragment);
      chat.privacy = rendered.latestReply?.pii;
      chat.before = history.before;
      chat.historyError = false;
      if (!history.messages.length) chat.title = "";
      if (edit) chat.draft = text;
      if (chat === activeChat) {
        if (edit) $("#input").value = text;
        $("#input").focus();
        scrollDown();
      }
      saveChats({ updated: chat });
      renderChatSwitcher();
    } catch (error) { toast(t("message_revert_error")); }
    finally {
      chat.busy = false;
      if (chat === activeChat) refreshChatControls();
    }
  }
  function scrollDown() { var m = $("#messages"); m.scrollTop = m.scrollHeight; }
  function userMessage(text) {
    var message = el("div", "msg user");
    message.dir = "auto";
    message.appendChild(el("div", "message-text", text));
    return message;
  }
  function userBubble(text) {
    var message = userMessage(text);
    $("#messages").appendChild(message);
    refreshChatControls();
    scrollDown();
    return message;
  }
  function ask(text) { $("#input").value = text; $("#input").focus(); submit(); }
  function submit(ev) {
    if (ev) ev.preventDefault();
    var chat = activeChat;
    if (!chat?.loaded || chat.busy || call.on) return;
    var text = $("#input").value.trim();
    var file = chat.file;
    if (!text && !file) return;
    chat.busy = true; $("#input").focus({ preventScroll: true });
    var bubble = userBubble(text + (file ? (text ? "  " : "") + "📎 " + file.name : ""));
    $("#input").value = "";
    var wait = el("div", "msg bot"); wait.innerHTML = '<span class="typing">' + esc(t("thinking")) + "</span>"; $("#messages").appendChild(wait); scrollDown();
    var req;
    if (file) {
      var fd = new FormData(); fd.append("file", file); fd.append("question", text); fd.append("mode", state.mode); fd.append("lang", "auto");
      if (chat.session) fd.append("session_id", chat.session);
      if (globalThis.crypto.randomUUID) fd.append("request_id", globalThis.crypto.randomUUID());
      req = api("/api/chat/upload", { method: "POST", body: fd });
    } else req = post("/api/chat", { message: text, mode: state.mode, lang: "auto", session_id: chat.session,
      request_id: globalThis.crypto.randomUUID?.() });
    chat.file = null; showChatFile(); $("#fileInput").value = "";
    req.then(function (r) {
      if (r.masked_message) bubble.firstChild.textContent = r.masked_message;
      addMessageActions(chat, bubble, r.user_turn_id);
      renderBot(r, chat, wait);
    }).catch(function () { wait.replaceWith(el("div", "msg bot", t("error"))); })
      .finally(function () {
        chat.busy = false;
        if (chat === activeChat) refreshChatControls();
      });
  }

  function renderBot(r, chat, pending) {
    chat = chat || activeChat;
    if (!chats.includes(chat)) return;
    if (r.session_id) {
      chat.session = r.session_id;
      if (!chat.title && r.masked_message) {
        var title = r.masked_message.split(" [attached:")[0].replace(/^\(document\)$/, "").replace(/\s+/g, " ").trim();
        var chars = Array.from(title);
        chat.title = chars.slice(0, 48).join("") + (chars.length > 48 ? "…" : "");
      }
      if (r.ticket?.receipt) store("tax02.receipt." + r.ticket.id, r.ticket.receipt, true);
      saveChats({ updated: chat });
      renderChatSwitcher();
    }
    var msg = botMessage(r);
    if (pending?.parentNode) pending.replaceWith(msg);
    else chatBox(chat).appendChild(msg);
    chat.privacy = r.pii;
    if (chat === activeChat) { refreshChatControls(); scrollDown(); }
  }
  function botMessage(r) {
    var locale = r.lang === "en" ? "en" : "ar";
    var copyFor = I18N[locale];
    var msg = botMsg(locale);
    var guidance = r.guidance;
    var body = el("div", "answer-body");
    if (guidance) msg.appendChild(el("h2", "answer-heading", copyFor.answer_heading));
    var answer = r.escalate && !isAdmin() ? r.escalation_message || r.answer || "" : r.answer || "";
    if (r.expiry_warning && answer.startsWith(r.expiry_warning)) answer = answer.slice(r.expiry_warning.length).trimStart();
    body.innerHTML = md(!r.llm_used && guidance && guidance.summary ? [r.greeting_ack, guidance.summary].filter(Boolean).join(" ") : answer);
    msg.appendChild(body);
    if (r.sample_data_note) msg.appendChild(el("p", "answer-note", r.sample_data_note));
    if (guidance) {
      appendGuidance(msg, copyFor.eligibility_heading, guidance.eligibility, copyFor.eligibility_unknown);
      appendGuidance(msg, copyFor.next_heading, guidance.steps, copyFor.next_unknown);
      appendGuidance(msg, copyFor.deadline_heading, [], r.expiry_warning || formatDeadline(guidance.deadline, locale) || copyFor.deadline_unknown);
    } else if (r.expiry_warning) {
      msg.appendChild(el("p", "banner " + (r.is_expired ? "expiry" : "soon"), r.expiry_warning));
    }
    if (r.structured) msg.appendChild(structuredBlock(r.structured));
    var citations = r.citations || [];
    renderSources(msg, citations, copyFor, true);
    renderSources(msg, citations, copyFor, false);
    if (r.ticket) {
      var details = el("section", "ticket-confirmation");
      details.append(el("h3", null, copyFor.ticket_received), el("bdi", null, r.ticket.id));
      var receipt = r.ticket.receipt || recall("tax02.receipt." + r.ticket.id, true);
      if (receipt) {
        var link = el("a", "ghost", copyFor.receipt_link);
        var receiptParams = new URLSearchParams({ id: r.ticket.id, receipt: receipt });
        link.href = "/ticket-status?lang=" + locale + "#" + receiptParams;
        link.rel = "noopener noreferrer";
        link.target = "_blank";
        details.appendChild(link);
      }
      msg.appendChild(details);
    }
    if (r.escalate || r.offer_support) msg.appendChild(supportCard(locale, copyFor));
    if (r.follow_ups && r.follow_ups.length && !r.escalate) {
      var chips = el("div", "chips");
      r.follow_ups.slice(0, r.clarifying_question ? 4 : 3).forEach(function (q) { var button = el("button", "chip", q); button.type = "button"; button.onclick = function () { ask(q); }; chips.appendChild(button); });
      msg.appendChild(chips);
    }
    if (r.attachment && r.attachment.extraction === "ocr") msg.appendChild(el("p", "hint", t("ocr_used") + " · " + r.attachment.filename));
    if (isAdmin() && r.llm_used) msg.appendChild(el("p", "modelnote", t("answered_by") + " " + (r.answered_by || r.model)));
    if (r.feedback && !r.feedback.voice && !state.embed) msg.appendChild(answerFeedbackControls(r, copyFor));
    return msg;
  }
  function answerFeedbackControls(r, labels) {
    var target = r.feedback;
    var panel = el("div", "answer-feedback"), votes = el("div", "feedback-votes");
    votes.setAttribute("role", "group");
    votes.setAttribute("aria-label", labels.feedback_heading);
    var reasons = el("div", "feedback-reasons"), status = el("span", "sr-only");
    status.setAttribute("role", "status");
    reasons.hidden = true;
    reasons.appendChild(el("span", "hint", labels.feedback_reason));
    var thumbs = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M7 10v10H3V10zm0 9h11a2 2 0 0 0 2-1.6l1-5A2 2 0 0 0 19 10h-5l.6-3.8A2.7 2.7 0 0 0 12 3L7 10"/></svg>';
    ["helpful", "not_helpful"].forEach(function (vote) {
      var button = el("button", "feedback-vote" + (vote === "not_helpful" ? " feedback-down" : ""));
      button.type = "button";
      button.dataset.vote = vote;
      button.title = labels["feedback_" + vote];
      button.setAttribute("aria-label", button.title);
      button.innerHTML = thumbs;
      button.onclick = function () {
        if (target.vote === vote && vote === "not_helpful") {
          reasons.hidden = !reasons.hidden;
          updateSelection();
          return;
        }
        save(target.vote === vote ? null : vote, null, vote === "not_helpful");
      };
      votes.appendChild(button);
    });
    var options = ["wrong_answer", "lost_context", "source_issue", "no_answer", "unclear"];
    if (target.voice) options.unshift("misheard");
    options.forEach(function (reason) {
      var button = el("button", "chip", labels["feedback_" + reason]);
      button.type = "button";
      button.dataset.reason = reason;
      button.onclick = function () { save("not_helpful", reason, false); };
      reasons.appendChild(button);
    });
    function updateSelection() {
      votes.querySelectorAll("button").forEach(function (button) {
        button.setAttribute("aria-pressed", String(target.vote === button.dataset.vote));
        if (button.dataset.vote === "not_helpful") button.setAttribute("aria-expanded", String(!reasons.hidden));
      });
      reasons.querySelectorAll("button").forEach(function (button) {
        button.setAttribute("aria-pressed", String(target.reason === button.dataset.reason));
      });
    }
    async function save(vote, reason, reveal) {
      var buttons = panel.querySelectorAll("button");
      buttons.forEach(function (button) { button.disabled = true; });
      status.textContent = "";
      try {
        Object.assign(target, await api("/api/chat/turns/" + encodeURIComponent(target.turn_id) + "/feedback", {
          method: "PUT", headers: { "Content-Type": "application/json", "X-Chat-Session": r.session_id },
          body: JSON.stringify({ vote: vote, reason: reason })
        }));
        reasons.hidden = !reveal;
        status.textContent = labels.feedback_saved;
      } catch (error) {
        toast(labels.feedback_error);
      } finally {
        buttons.forEach(function (button) { button.disabled = false; });
        updateSelection();
      }
    }
    panel.append(votes, reasons, status);
    updateSelection();
    return panel;
  }
  var feedbackOffset = 0;
  async function loadAnswerFeedbackQueue() {
    var details = $("#answerFeedbackQueue");
    if (!details.open || !isAdmin()) return;
    var filter = $("#feedbackQueueFilter"), status = $("#feedbackQueueStatus"), list = $("#feedbackQueueItems");
    var refresh = $("#feedbackQueueRefresh"), next = $("#feedbackQueueNext"), previous = $("#feedbackQueuePrev");
    if (refresh.disabled) return;
    [refresh, filter, next, previous].forEach(function (button) { button.disabled = true; });
    try {
      var result = await api("/api/admin/answer-feedback?status=" + filter.value + "&offset=" + feedbackOffset, { cache: "no-store" });
      var total = vote => result.totals.filter(item => item.vote === vote).reduce((count, item) => count + item.count, 0);
      status.textContent = t("feedback_helpful") + " " + total("helpful") + " · " + t("feedback_not_helpful") + " " + total("not_helpful");
      list.replaceChildren();
      if (!result.items.length) list.appendChild(el("li", "hint", t("feedback_empty")));
      result.items.forEach(function (item) {
        var row = el("li"), controls = el("div", "feedback-queue-toolbar");
        var engineering = ["lost_context", "misheard"].includes(item.reason);
        row.append(el("strong", null, t(item.reason ? "feedback_" + item.reason : "feedback_no_reason")),
          el("p", "hint", t(engineering ? "feedback_engineering" : "feedback_content") + " · " +
             t(item.voice ? "feedback_voice" : "feedback_chat") + " · " + item.lang.toUpperCase()));
        var metadata = [item.topic || item.intent, item.reference, ...item.source_ids].filter(Boolean);
        var identifiers = el("p", "hint", Array.from(new Set(metadata)).join(" · "));
        identifiers.dir = "auto";
        row.appendChild(identifiers);
        var transitions = filter.value === "open" ? [["fixed", "feedback_mark_fixed"], ["dismissed", "feedback_dismiss"]]
          : [["open", "feedback_reopen"]];
        transitions.forEach(function ([statusValue, label]) {
          var button = el("button", "ghost", t(label));
          button.type = "button";
          button.onclick = async function () {
            controls.querySelectorAll("button").forEach(function (control) { control.disabled = true; });
            try {
              await api("/api/admin/answer-feedback/" + encodeURIComponent(item.turn_id), {
                method: "PATCH", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ revision: item.revision, status: statusValue })
              });
              await loadAnswerFeedbackQueue();
            } catch (error) {
              toast(t("feedback_queue_error"));
              controls.querySelectorAll("button").forEach(function (control) { control.disabled = false; });
            }
          };
          controls.appendChild(button);
        });
        row.appendChild(controls);
        list.appendChild(row);
      });
      previous.hidden = feedbackOffset === 0;
      next.hidden = !result.more;
    } catch (error) {
      list.replaceChildren();
      status.textContent = t("feedback_queue_error");
    } finally {
      [refresh, filter, next, previous].forEach(function (button) { button.disabled = false; });
    }
  }
  function appendGuidance(message, heading, items, fallback) {
    var section = el("section", "guidance");
    section.appendChild(el("h3", null, heading));
    if (items.length) {
      var list = el("ul");
      items.forEach(function (item) { list.appendChild(el("li", null, item)); });
      section.appendChild(list);
    } else section.appendChild(el("p", null, fallback));
    message.appendChild(section);
  }
  function formatDeadline(value, locale) {
    if (!value) return "";
    var date = new Date(value + "T00:00:00Z");
    return Number.isNaN(date.getTime()) ? value :
      new Intl.DateTimeFormat(locale === "ar" ? "ar-EG" : "en-GB", { dateStyle: "long", timeZone: "UTC" }).format(date);
  }
  function renderSources(message, citations, copyFor, official) {
    var list = el("ol", "pills");
    citations.forEach(function (citation, index) {
      if ((citation.source === "official") !== official) return;
      var item = el("li");
      var linkable = /^https?:\/\//i.test(citation.source_url || "");
      var title = el(linkable ? "a" : "span", "pill", "[" + (index + 1) + "] " + (citation.title || citation.reference));
      title.dir = "auto";
      if (linkable) { title.href = citation.source_url; title.target = "_blank"; title.rel = "noopener noreferrer"; }
      item.appendChild(title);
      if (citation.reference && citation.reference !== citation.title) item.appendChild(el("p", "hint", citation.reference));
      var details = [];
      if (!official) details.push(citation.source === "builtin" ? copyFor.sample_reference : copyFor.staff_source);
      if (citation.effective_date) details.push(copyFor.effective + " " + formatDeadline(citation.effective_date, message.lang));
      if (citation.expiry_date) details.push(copyFor.expires + " " + formatDeadline(citation.expiry_date, message.lang));
      if (citation.is_expired) details.push(copyFor.expired);
      if (details.length) item.appendChild(el("p", "hint", details.join(" · ")));
      list.appendChild(item);
    });
    if (list.childElementCount) {
      var section = el("section", "source-section");
      section.append(el("h3", null, official ? copyFor.official_sources : copyFor.other_sources), list);
      message.appendChild(section);
    }
  }
  function supportCard(locale, copyFor) {
    var card = el("section", "esc");
    var phone = el("a", "ghost", copyFor.support_call);
    phone.href = "tel:16395";
    var contact = el("a", "ghost", copyFor.support_site);
    contact.href = locale === "ar" ? "https://eta.gov.eg/ar/contact" : "https://www.eta.gov.eg/en/content/call-us";
    var actions = el("div", "actions");
    actions.append(phone, contact);
    card.append(el("h3", null, copyFor.support_heading), el("p", null, copyFor.support_intro), actions);
    return card;
  }
  function structuredBlock(s) {
    var wrap = el("div");
    var d = el("div", "sect"); d.appendChild(el("h4", null, t("decree"))); d.appendChild(el("div", null, s.decree_summary)); wrap.appendChild(d);
    var eb = el("div", "sect"); eb.appendChild(el("h4", null, t("elig"))); var ul = el("ul"); (s.eligibility || []).forEach(function (x) { ul.appendChild(el("li", null, x)); }); eb.appendChild(ul); wrap.appendChild(eb);
    var sc = el("div", "sect"); sc.appendChild(el("h4", null, t("script"))); sc.appendChild(el("div", null, s.suggested_script));
    var act = el("div", "actions"); var cb = el("button", "ghost", "📋 " + t("copy")); cb.type = "button"; cb.onclick = function () { copy(s.suggested_script); }; act.appendChild(cb); sc.appendChild(act); wrap.appendChild(sc);
    return wrap;
  }
  /* Voice calls transcribe the mic, apply the chat answer policy, then play sentences from the completed response. */
  var call = { on: false, ws: null, stream: null, ctx: null, analyser: null, rec: null, vad: null, phase: "idle",
    mode: "ws", opened: false, chunks: [], queue: [], playing: false, turnEnded: true, botMsg: null, botText: "", heard: false, t0: 0, cur: null, lastMs: null };
  window.__voiceEvents = [];  // playback / transcript log (used by the end-to-end browser test)
  function vlog(type, extra) { var e = { type: type, t: Math.round(performance.now()) }; for (var k in extra || {}) e[k] = extra[k]; window.__voiceEvents.push(e); }
  function callLang() { return $("#callLang").value; }
  function setPhase(p) {
    call.phase = p; var panel = $("#callPanel"); panel.dataset.phase = p;
    $("#callStatus").textContent = t("call_" + (call.muted && p === "listening" ? "muted" : p));
    $("#callInterrupt").disabled = !(p === "speaking" || p === "thinking");
  }
  function callNotice(key) {
    var notice = $("#callNotice");
    call.notice = key;
    notice.hidden = !key;
    notice.textContent = key ? t(key) : "";
  }
  function updateTimer() {
    var seconds = Math.floor((Date.now() - call.startedAt) / 1000);
    $("#callTimer").textContent = [Math.floor(seconds / 60), seconds % 60].map(function (part) {
      return String(part).padStart(2, "0");
    }).join(":");
  }
  function discardCallCapture() {
    stopVad();
    if (call.recognition) {
      var recognition = call.recognition;
      call.recognition = null;
      recognition.abort();
    }
    if (call.rec && call.rec.state !== "inactive") {
      call.rec.onstop = null;
      call.rec.ondataavailable = null;
      call.rec.stop();
    }
    call.rec = null;
  }
  function setMicMuted(muted) {
    call.muted = muted;
    $("#callMute").setAttribute("aria-pressed", muted);
    $("#callMute").textContent = t(muted ? "unmute_mic" : "mute_mic");
    if (call.stream) call.stream.getAudioTracks().forEach(function (track) { track.enabled = !muted; });
    if (muted) discardCallCapture();
    if (["listening", "hearing", "ptt", "muted"].includes(call.phase)) {
      if (muted) setPhase("muted");
      else if ($("#pttToggle").checked) setPhase("ptt");
      else listen();
    }
  }
  function pickMime() {
    if (!window.MediaRecorder) return "";
    return ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].filter(function (m) { return MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(m); })[0] || "";
  }
  function startCall() {
    if (call.on || !activeChat) return;
    if (!activeChat.loaded) {
      var message = activeChat.loading ? "chat_loading" : activeChat.historyError === "unavailable"
        ? "chat_unavailable" : "call_chat_unready";
      toast(t(message));
      return;
    }
    if (activeChat.busy) { toast(t("call_chat_busy")); return; }
    var browserInput = !asrReady();
    if (browserInput && !(window.SpeechRecognition || window.webkitSpeechRecognition)) { toast(t("mic_unsupported")); return; }
    if (!browserInput && !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.WebSocket && window.MediaRecorder)) { toast(t("call_unsupported")); return; }
    call.on = true; call.mode = browserInput ? "browser" : "ws"; call.opened = false; call.chunks = [];
    call.id = globalThis.crypto.randomUUID();
    call.turn = null; call.ignored = new Set(); call.muted = false; call.turnEnded = true;
    call.recoveryTurn = null; call.repeatPrompted = false;
    call.startedAt = Date.now();
    call.recap = { id: call.id, language: state.ui, turns: new Map(), card: null };
    var id = call.id;
    document.body.classList.add("call-live");
    refreshChatControls();
    setMicMuted(false);
    updateTimer();
    call.timer = setInterval(updateTimer, 1000);
    callNotice(null);
    if (!browserInput && state.health.voice_call && state.health.voice_call.websocket_supported === false) call.mode = "http";
    $("#callBtn").setAttribute("aria-expanded", "true");
    $("#callAutoInterrupt").disabled = browserInput;
    $("#callLang").options[0].disabled = browserInput;
    if (browserInput && callLang() === "auto") $("#callLang").value = state.ui;
    $("#callPanel").hidden = false; setPhase("connecting"); $("#callStats").textContent = ""; $("#callMute").focus();
    if (browserInput) { track("chat_mode", "voice_call"); listen(); return; }
    var AC = window.AudioContext || window.webkitAudioContext;
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }).then(function (stream) {
      if (!call.on || call.id !== id) { stream.getTracks().forEach(function (tr) { tr.stop(); }); return; }
      call.stream = stream;
      stream.getAudioTracks().forEach(function (track) { track.enabled = !call.muted; });
      if (AC) { call.ctx = new AC(); var src = call.ctx.createMediaStreamSource(stream); call.analyser = call.ctx.createAnalyser(); call.analyser.fftSize = 1024; src.connect(call.analyser); }
      track("chat_mode", "voice_call");
      if (call.mode === "http") { vlog("http_mode"); toast(t("call_ws_failed")); listen(); return; }
      var ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/api/voice/ws");
      call.ws = ws;
      ws.onopen = function () { vlog("ws_open"); };
      ws.onmessage = function (ev) { if (!call.on || call.id !== id || call.ws !== ws) return; var m; try { m = JSON.parse(ev.data); } catch (e) { return; } if (m.type === "ready") { call.opened = true; clearTimeout(call.connectTimer); } onVoiceMsg(m); };
      ws.onclose = function (ev) {
        vlog("ws_close", { code: ev && ev.code, opened: call.opened });
        if (call.ws !== ws || !call.on) return;
        clearTimeout(call.connectTimer);
        // never end the call because the socket dropped: continue turn-by-turn over HTTP and say why
        call.ws = null; call.mode = "http"; vlog("http_mode"); setPhase("reconnecting");
        callNotice("call_turn_lost");
        markIncompleteSpeech();
        if (call.botMsg) { call.botMsg.remove(); call.botMsg = null; }
        discardCallCapture();
        call.turnEnded = true;
        if (!call.playing && !call.queue.length) listen();
      };
      ws.onerror = function () { vlog("ws_error"); };
      call.connectTimer = setTimeout(function () {
        if (call.ws !== ws || call.opened) return;
        ws.onclose({ code: 1006 });
        if (ws.close) ws.close();
      }, 5000);
    }).catch(function () { if (call.on && call.id === id) { endCall(); toast(t("mic_denied")); } });
  }
  function endCall() {
    if (!call.on) return;
    var recap = call.recap;
    var connected = !!call.stream || call.mode === "browser";
    if (connected) markIncompleteSpeech();
    call.on = false; stopBargeIn(); clearInterval(call.timer); clearTimeout(call.connectTimer);
    document.body.classList.remove("call-live");
    refreshChatControls();
    discardCallCapture();
    if (call.stream) call.stream.getTracks().forEach(function (tr) { tr.stop(); });
    call.stream = null;
    try { if (call.ws) call.ws.close(); } catch (e) {}
    call.ws = null;
    try { if (call.ctx) call.ctx.close(); } catch (e) {}
    call.ctx = null;
    cancelPlayback();
    if (call.botMsg) { call.botMsg.remove(); call.botMsg = null; }
    $("#callBtn").setAttribute("aria-expanded", "false");
    $("#callBtn").focus();
    $("#callPanel").hidden = true; setPhase("idle"); toast(t("call_closed")); vlog("call_end");
    if (connected && recap) renderCallRecap(recap);
  }
  function sendJson(o) { if (call.ws && call.ws.readyState === 1) call.ws.send(JSON.stringify(o)); }
  function listen(manual) {
    if (!call.on || call.recognition || call.rec && call.rec.state !== "inactive" || !call.stream && call.mode !== "browser") return;
    if (call.muted) { setPhase("muted"); return; }
    if ($("#pttToggle").checked && !manual) { setPhase("ptt"); return; }
    call.turn = globalThis.crypto.randomUUID();
    if (call.mode === "browser") { listenInBrowser(); return; }
    var turn = call.turn;
    var id = call.id;
    var mime = pickMime();
    var rec = mime ? new MediaRecorder(call.stream, { mimeType: mime }) : new MediaRecorder(call.stream);
    call.rec = rec; call.heard = false;
    call.chunks = [];
    if (call.mode === "ws") sendJson({ type: "start", lang: callLang(), lang_hint: state.ui, mode: state.mode, session_id: activeChat.session, call_id: id, turn_id: turn, mime: rec.mimeType || mime || "audio/webm" });
    rec.ondataavailable = function (e) {
      if (call.id !== id || call.turn !== turn || !(e.data && e.data.size)) return;
      if (call.mode === "ws" && call.ws && call.ws.readyState === 1) call.ws.send(e.data); else call.chunks.push(e.data);
    };
    rec.onstop = function () {
      if (!call.on || call.id !== id || call.turn !== turn) return;
      if (!call.heard && !$("#pttToggle").checked) { listen(); return; }  // silence only: start a fresh utterance
      call.t0 = performance.now(); vlog("utterance_end");
      setPhase("thinking");
      if (call.mode === "ws" && call.ws && call.ws.readyState === 1) setTimeout(function () { if (call.on && call.id === id && call.turn === turn) sendJson({ type: "end", turn_id: turn }); }, 30);  // after the last chunk
      else httpTurn(new Blob(call.chunks, { type: rec.mimeType || mime || "audio/webm" }), rec.mimeType || mime || "audio/webm");
    };
    rec.start(250);  // stream 250 ms chunks while the user speaks
    setPhase("listening"); vlog("listening");
    if (!$("#pttToggle").checked) startVad();
  }
  function listenInBrowser() {
    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    var recognition = new Recognition(), transcript = "";
    call.recognition = recognition;
    call.heard = false;
    recognition.lang = (callLang() === "auto" ? state.ui : callLang()) === "ar" ? "ar-EG" : "en-US";
    recognition.continuous = false;
    recognition.onresult = function (event) {
      transcript = Array.from(event.results).filter(function (result) { return result.isFinal; })
        .map(function (result) { return result[0].transcript; }).join(" ").trim();
    };
    recognition.onerror = function (event) {
      if (call.recognition !== recognition || event.error === "no-speech") return;
      endCall();
      toast(t(event.error === "not-allowed" ? "mic_denied" : "mic_unsupported"));
    };
    recognition.onend = function () {
      if (call.recognition !== recognition) return;
      call.recognition = null;
      if (!transcript) { afterSpeaking(); return; }
      call.turnEnded = false;
      call.t0 = performance.now();
      setPhase("thinking");
      var form = new FormData();
      form.append("text", transcript);
      submitVoiceTurn(form);
    };
    try { recognition.start(); setPhase("listening"); } catch (error) { endCall(); toast(t("mic_unsupported")); }
  }
  function httpTurn(blob, type) {
    var ext = type.indexOf("ogg") >= 0 ? "ogg" : (type.indexOf("mp4") >= 0 ? "m4a" : "webm");
    var fd = new FormData(); fd.append("file", blob, "turn." + ext);
    submitVoiceTurn(fd);
  }
  function submitVoiceTurn(fd) {
    fd.append("lang", callLang()); fd.append("mode", state.mode);
    fd.append("lang_hint", state.ui);
    if (activeChat.session) fd.append("session_id", activeChat.session);
    var id = call.id, turn = call.turn;
    fd.append("call_id", id);
    fd.append("turn_id", turn);
    api("/api/voice/turn", { method: "POST", body: fd }).then(function (r) {
      if (!call.on || call.id !== id || call.turn !== turn || call.ignored.has(turn) ||
          (r.call_id && r.call_id !== id) || (r.turn_id && r.turn_id !== turn)) return;
      if (r.no_speech) {
        onVoiceMsg({ type: "no_speech", prompt: r.prompt });
        onVoiceMsg({ type: "turn_end", timings: r.timings || {} });
        return;
      }
      onVoiceMsg({ type: "transcript", text: r.transcript.text, language: r.transcript.language, model: r.transcript.model, pii: r.transcript.pii });
      onVoiceMsg({ type: "answer", response: r.response });
      (r.items || []).forEach(function (it) { onVoiceMsg(it); });
      onVoiceMsg({ type: "turn_end", timings: r.timings || {} });
    }).catch(function (e) {
      if (!call.on || call.id !== id || call.turn !== turn) return;
      var d = e.data && e.data.detail; var msg = typeof d === "string" ? d : (d && d.message) || e.message;
      vlog("error", { message: msg }); toast(t("call_http_error") + ": " + msg); call.turnEnded = true; afterSpeaking();
    });
  }
  function stopUtterance() { stopVad(); if (call.recognition) call.recognition.stop(); if (call.rec && call.rec.state === "recording") call.rec.stop(); }
  function stopVad() { if (call.vad) clearInterval(call.vad); call.vad = null; }
  function startVad() {
    stopVad();
    if (!call.analyser) return;
    var buf = new Float32Array(call.analyser.fftSize), began = performance.now(), last = 0, floor = 0.004, speechFrames = 0;
    call.vad = setInterval(function () {
      call.analyser.getFloatTimeDomainData(buf);
      var sum = 0; for (var i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      var rms = Math.sqrt(sum / buf.length), now = performance.now();
      var thr = Math.min(0.03, Math.max(0.01, floor * 3));  // adaptive, but never deaf to normal speech
      if (rms > thr) {
        last = now;
        if (!call.heard && ++speechFrames >= 3) {
          call.heard = true; setPhase("hearing"); vlog("speech_start");
        }
      } else {
        floor = floor * 0.95 + rms * 0.05;  // the noise floor learns from quiet frames only
        speechFrames = 0;                    // isolated spikes cannot add up to speech
      }
      if (call.heard && now - last > 1000) stopUtterance();                // ~1 s of silence ends the turn
      else if (call.heard && now - began > 30000) stopUtterance();         // hard cap per utterance
      else if (!call.heard && now - began > 15000) stopUtterance();        // nothing said: restart the recorder
    }, 50);
  }
  function onVoiceMsg(m) {
    if (!call.on || (m.call_id && m.call_id !== call.id) ||
        (m.turn_id && (m.turn_id !== call.turn || call.ignored.has(m.turn_id)))) return;
    if (m.type === "ready") { vlog("ready", { asr: m.asr && m.asr.provider, tts: m.tts && m.tts.engines }); listen(); return; }
    if (m.type === "transcribing") { setPhase("thinking"); return; }
    if (m.type === "transcript") {
      vlog("transcript", { text: m.text, language: m.language, model: m.model });
      if (call.recap.turns.has(call.turn)) return;
      call.repeatPrompted = false;
      if (call.notice === "voice_unclear") callNotice(null);
      stopVad();
      call.recap.turns.set(call.turn, { question: m.text, response: null, bubble: userBubble(m.text) });
      call.turnEnded = false; call.botText = "";
      call.botMsg = el("article", "msg bot");
      call.botMsg.dir = m.language === "ar" ? "rtl" : "ltr";
      call.botMsg.setAttribute("aria-hidden", "true");
      call.botMsg.innerHTML = '<span class="typing">' + esc(t("thinking")) + "</span>";
      $("#messages").appendChild(call.botMsg); scrollDown();
      if (m.pii?.detected) { activeChat.privacy = m.pii; refreshChatControls(); }
      return;
    }
    if (m.type === "delta") { if (call.botMsg) { call.botText += m.text; call.botMsg.innerHTML = md(call.botText); scrollDown(); } return; }
    if (m.type === "audio" || m.type === "speak") { call.queue.push(m); vlog(m.type === "audio" ? "audio_chunk" : "speak_chunk", { seq: m.seq, engine: m.engine, bytes: m.data ? m.data.length : 0 }); playNext(); return; }
    if (m.type === "answer") {
      var r = m.response;
      var entry = call.recap.turns.get(call.turn);
      if (!entry || entry.response) return;
      entry.response = r;
      addMessageActions(activeChat, entry.bubble, r.user_turn_id);
      vlog("answer", { answered_by: r.answered_by, llm_used: r.llm_used, model: r.model });
      var pending = call.botMsg;
      call.botMsg = null;
      renderBot(r, null, pending); return;
    }
    if (m.type === "no_speech") {
      vlog("no_speech");
      if (!m.prompt || call.recoveryTurn === call.turn) return;
      call.recoveryTurn = call.turn;
      if (call.repeatPrompted) { callNotice("voice_unclear"); return; }
      call.repeatPrompted = true;
      call.turnEnded = false;
      renderBot({ lang: m.prompt.lang, answer: m.prompt.text });
      onVoiceMsg({ type: "speak", text: m.prompt.text, lang: m.prompt.lang, seq: 0 });
      return;
    }
    if (m.type === "error") { vlog("error", { message: m.message }); toast(t(m.error === "asr_failed" || m.error === "asr_not_configured" ? "asr_failed" : "call_http_error") + ": " + (m.message || "")); return; }
    if (m.type === "turn_end") { call.turnEnded = true; vlog("turn_end", m.timings || {}); afterSpeaking(); }
  }
  function playNext() {
    if (call.playing || !call.queue.length || !call.on) return;
    var m = call.queue.shift(); call.playing = true; setPhase("speaking"); startBargeIn();
    var playback = call.playback || 0;
    var finished = false;
    var done = function () { if (finished || !call.on || (call.playback || 0) !== playback || !call.playing) return; finished = true; call.playing = false; call.cur = null; vlog("audio_end", { seq: m.seq }); if (call.queue.length) playNext(); else afterSpeaking(); };
    var started = function () {
      if (!call.on || (call.playback || 0) !== playback) return;
      vlog("audio_play", { seq: m.seq, engine: m.engine || "browser" });
      if (m.seq === 0 && call.t0) { call.lastMs = Math.round(performance.now() - call.t0); $("#callStats").textContent = "⏱ " + t("call_first_audio") + " " + call.lastMs + " ms"; }
    };
    if (m.type === "audio") {
      var bin = atob(m.data), bytes = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      var url = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
      var a = new Audio(url); call.cur = a; call.audioUrl = url;
      a.onplaying = started;
      a.onended = function () { URL.revokeObjectURL(url); done(); };
      a.onerror = function () { URL.revokeObjectURL(url); vlog("audio_error", { seq: m.seq }); callNotice("voice_text_only"); done(); };
      var p = a.play(); if (p && p.catch) p.catch(function () { URL.revokeObjectURL(url); vlog("audio_blocked", { seq: m.seq }); callNotice("voice_text_only"); done(); });
      return;
    }
    if (!window.speechSynthesis) { callNotice("voice_text_only"); done(); return; }
    var u = new SpeechSynthesisUtterance(m.text); u.lang = m.lang === "ar" ? "ar-EG" : "en-US";
    var voices = window.speechSynthesis.getVoices() || [], want = m.lang === "ar" ? "ar" : "en";
    var v = voices.filter(function (x) { return (x.lang || "").toLowerCase().indexOf(want) === 0; })[0]; if (v) u.voice = v;
    u.onstart = started; u.onend = done; u.onerror = function () { if ((call.playback || 0) === playback) callNotice("voice_text_only"); done(); };
    window.speechSynthesis.speak(u);
    setTimeout(function () { if (call.playing && call.cur === null && !window.speechSynthesis.speaking && !window.speechSynthesis.pending) done(); }, 4000);
  }
  function cancelPlayback() {
    call.playback = (call.playback || 0) + 1;
    call.queue = [];
    call.playing = false;
    if (call.cur) call.cur.pause();
    call.cur = null;
    if (call.audioUrl) URL.revokeObjectURL(call.audioUrl);
    call.audioUrl = null;
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }
  function interruptCall() {
    if (!call.on || !["thinking", "speaking"].includes(call.phase)) return;
    markIncompleteSpeech();
    if (call.turn) call.ignored.add(call.turn);
    if (call.botMsg) { call.botMsg.remove(); call.botMsg = null; }
    cancelPlayback();
    stopBargeIn();
    discardCallCapture();
    call.turnEnded = true;
    if (call.muted) setPhase("muted");
    else if ($("#pttToggle").checked) setPhase("ptt");
    else listen();
  }
  function stopBargeIn() {
    clearInterval(call.bargeTimer);
    call.bargeTimer = null;
  }
  function startBargeIn() {
    if (call.bargeTimer || !call.analyser || !$("#callAutoInterrupt").checked || call.muted || $("#pttToggle").checked) return;
    var data = new Float32Array(call.analyser.fftSize), frames = 0;
    call.bargeTimer = setInterval(function () {
      if (!call.playing || !$("#callAutoInterrupt").checked || call.muted) { stopBargeIn(); return; }
      call.analyser.getFloatTimeDomainData(data);
      var sum = data.reduce(function (total, sample) { return total + sample * sample; }, 0);
      frames = Math.sqrt(sum / data.length) > .06 ? frames + 1 : 0;
      if (frames >= 5) interruptCall();
    }, 50);
  }
  function afterSpeaking() {
    if (!call.on || call.playing || call.queue.length || !call.turnEnded) return;
    stopBargeIn();
    if (call.muted) { setPhase("muted"); return; }
    if ($("#pttToggle").checked) { setPhase("ptt"); return; }
    setTimeout(function () { if (call.on && !call.playing && call.turnEnded && (!call.rec || call.rec.state === "inactive")) listen(); }, 250);
  }
  function pttDown(e) { if (e) e.preventDefault(); if (call.on && !call.muted && call.phase !== "thinking" && call.phase !== "speaking") { listen(true); call.heard = true; setPhase("hearing"); } }
  function pttUp(e) { if (e) e.preventDefault(); if (call.on) stopUtterance(); }

  function markIncompleteSpeech() {
    if (call.turn && call.heard && call.recap && call.turn !== call.recoveryTurn && !call.recap.turns.has(call.turn)) {
      call.recap.turns.set(call.turn, { question: "", response: null });
    }
  }

  function recapExcerpt(text) {
    var plain = String(text || "").replace(/[*#]/g, "").replace(/\s+/g, " ").trim();
    var first = plain.match(/^.*?[.!؟?](?=\s|$)/);
    var excerpt = first ? first[0] : plain;
    if (excerpt.length <= 300) return excerpt;
    return excerpt.slice(0, 300).replace(/\s+\S*$/, "") + "…";
  }

  function renderCallRecap(recap) {
    if (!recap.card) {
      recap.card = el("article", "call-recap");
      recap.card.dataset.callId = recap.id;
      recap.card.lang = recap.language;
      recap.card.dir = recap.language === "ar" ? "rtl" : "ltr";
      $("#messages").appendChild(recap.card);
      refreshChatControls();
    }
    var card = recap.card, labels = I18N[recap.language];
    try {
      var discussed = [], steps = new Set(), deadlines = new Set(), sources = new Map(), open = new Set(), social = false;
      recap.turns.forEach(function (entry) {
        var r = entry.response;
        if (!r || r.escalate || ["needs_clarification", "unclear_audio", "unsupported_tax", "out_of_scope"].includes(r.intent)) {
          open.add(entry.question || labels.incomplete_speech); return;
        }
        if (r.smalltalk) { social = true; return; }
        var answer = String(r.answer || "");
        if (r.expiry_warning && answer.startsWith(r.expiry_warning)) answer = answer.slice(r.expiry_warning.length).trim();
        discussed.push([entry.question, recapExcerpt(r.guidance && r.guidance.summary || answer)].filter(Boolean).join(" — "));
        if (r.sample_data_note) deadlines.add(r.sample_data_note);
        if (r.expiry_warning) deadlines.add(r.expiry_warning);
        if (r.guidance) {
          (r.guidance.steps || []).forEach(function (step) { steps.add(step); });
          if (r.guidance.deadline && !r.expiry_warning) deadlines.add(formatDeadline(r.guidance.deadline, recap.language));
        }
        (r.citations || []).forEach(function (source) {
          var key = source.id || source.source_url || source.title;
          if (key) sources.set(key, source);
        });
      });
      card.replaceChildren(el("h2", null, labels.recap_title));
      if (!discussed.length && !open.size) card.appendChild(el("p", null, social ? labels.recap_social : labels.recap_empty));
      var exportLines = [labels.recap_title];
      function addSection(title, entries, links) {
        if (!entries.length && !links.length) return;
        card.appendChild(el("h3", null, title));
        exportLines.push("", title);
        var list = el("ul");
        entries.forEach(function (entry) {
          list.appendChild(el("li", null, entry));
          exportLines.push("- " + entry);
        });
        links.forEach(function (source) {
          var item = el("li");
          var label = source.title || source.reference;
          if (/^https?:\/\//i.test(source.source_url || "")) {
            var link = el("a", null, label);
            link.href = source.source_url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            item.appendChild(link);
            exportLines.push("- " + label + " " + source.source_url);
          } else {
            item.textContent = label;
            exportLines.push("- " + label);
          }
          list.appendChild(item);
        });
        card.appendChild(list);
      }
      addSection(labels.recap_discussed, discussed, []);
      addSection(labels.recap_next, Array.from(steps), []);
      addSection(labels.recap_sources, Array.from(deadlines), Array.from(sources.values()));
      addSection(labels.recap_open, Array.from(open), []);
      if (exportLines.length > 1) {
        var button = el("button", "ghost", labels.recap_copy);
        button.type = "button";
        button.onclick = function () { copy(exportLines.join("\n")); };
        card.appendChild(button);
      }
      var ratedTurns = Array.from(recap.turns.values()).filter(function (entry) { return entry.response?.feedback; });
      if (ratedTurns.length && !state.embed) {
        var feedback = el("details", "call-feedback");
        feedback.appendChild(el("summary", null, labels.feedback_call));
        var list = el("ul");
        ratedTurns.forEach(function (entry) {
          var item = el("li"), question = el("span", null, recapExcerpt(entry.question));
          question.dir = "auto";
          item.append(question, answerFeedbackControls(entry.response, labels));
          list.appendChild(item);
        });
        feedback.appendChild(list);
        card.appendChild(feedback);
      }
      scrollDown();
    } catch (error) {
      var retry = el("button", "ghost", labels.recap_retry);
      retry.type = "button";
      retry.onclick = function () { renderCallRecap(recap); };
      card.replaceChildren(el("p", null, labels.recap_failed), retry);
    }
  }

  function removeChat(chat, removed) {
    var index = chats.indexOf(chat);
    if (index < 0) return;
    chats.splice(index, 1);
    if (chat === activeChat) {
      if (call.on) endCall();
      activeChat = null;
      $("#messages").replaceChildren();
      if (!chats.length) chats.push(makeChat());
      switchChat(chats[Math.min(index, chats.length - 1)], true, removed);
    } else {
      if (removed) saveChats({ removed });
      renderChatSwitcher();
    }
  }

  function openChatContextMenu(chat, trigger, x, y) {
    var menu = $("#chatContextMenu"), button = $("#deleteChat");
    menu.hidePopover();
    trigger.focus({ preventScroll: true });
    button.disabled = chat.busy || call.on;
    button.onclick = function () { menu.hidePopover(); deleteChat(chat); };
    menu.showPopover();
    var left = state.ui === "ar" ? x - menu.offsetWidth : x;
    menu.style.left = Math.max(4, Math.min(left, document.documentElement.clientWidth - menu.offsetWidth - 4)) + "px";
    menu.style.top = Math.max(4, Math.min(y, document.documentElement.clientHeight - menu.offsetHeight - 4)) + "px";
    button.focus({ preventScroll: true });
  }

  async function deleteChat(chat) {
    if (!chats.includes(chat) || chat.busy || call.on || !window.confirm(t("chat_delete_confirm"))) return;
    chat.busy = true;
    refreshChatControls();
    try {
      if (chat.session) {
        await api("/api/chat/history?mode=" + state.mode, { method: "DELETE", headers: { "X-Chat-Session": chat.session } });
      }
    } catch (error) {
      if (error.status !== 404) {
        chat.busy = false;
        if (chat === activeChat) refreshChatControls();
        toast(t("chat_delete_error"));
        return;
      }
    }
    var selected = chat === activeChat;
    removeChat(chat, chat.session);
    if (selected) $("#chatSwitcher [aria-pressed=true]")?.focus({ preventScroll: true });
    toast(t("chat_deleted"));
  }

  function newChat() {
    if (call.on) return;
    if (activeChat.session || activeChat.busy || $("#messages").childElementCount || $("#input").value || activeChat.file) {
      var chat = makeChat();
      chats.push(chat);
      switchChat(chat, true);
      track("chat_mode", "new_conversation");
    }
    $("#input").focus();
  }

  /* ---------- voice: MediaRecorder -> POST /api/asr (server Whisper), Web Speech API fallback ---------- */
  var recog = null, recorder = null, chunks = [];
  function asrReady() { return !!(state.health && state.health.asr && state.health.asr.enabled); }
  function mic() {
    if (recorder && recorder.state === "recording") { recorder.stop(); return; }
    if (recog) { recog.stop(); return; }
    if (asrReady() && window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) { record(activeChat); return; }
    if (state.health && !asrReady()) toast(t("asr_fallback"));
    webSpeech(activeChat);
  }
  function record(chat) {
    var btn = $("#micBtn");
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      chunks = [];
      var mime = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].filter(function (m) { return MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(m); })[0];
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      recorder.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
      recorder.onstop = function () {
        btn.classList.remove("rec"); stream.getTracks().forEach(function (tr) { tr.stop(); });
        var type = recorder.mimeType || "audio/webm"; recorder = null;
        var ext = type.indexOf("ogg") >= 0 ? "ogg" : (type.indexOf("mp4") >= 0 ? "m4a" : "webm");
        sendAudio(new Blob(chunks, { type: type }), "recording." + ext, chat);
      };
      recorder.start(); btn.classList.add("rec"); toast(t("recording"));
    }).catch(function () { toast(t("mic_denied")); webSpeech(chat); });
  }
  function sendAudio(blob, name, chat) {
    var fd = new FormData(); fd.append("file", blob, name); fd.append("lang", state.ui);
    toast(t("transcribing")); $("#micBtn").disabled = true;
    api("/api/asr", { method: "POST", body: fd }).then(function (r) {
      setDictation(chat, r.text || "");
      if (r.pii?.detected) chat.privacy = r.pii;
      if (chat === activeChat) { $("#input").focus(); refreshChatControls(); }
    }).catch(function (e) {
      var d = e.data && e.data.detail; toast(t("asr_failed") + ": " + (d && d.message ? d.message : e.message));
      if (e.data && d && d.error === "asr_not_configured") webSpeech(chat);
    }).then(function () { $("#micBtn").disabled = false; });
  }
  function setDictation(chat, text) {
    if (chat === activeChat) $("#input").value = text;
    else chat.draft = text;
  }
  function webSpeech(chat) {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { toast(t("mic_unsupported")); return; }
    var btn = $("#micBtn");
    recog = new SR(); recog.lang = state.ui === "ar" ? "ar-EG" : "en-US"; recog.interimResults = true; recog.continuous = false;
    recog.onstart = function () { btn.classList.add("rec"); toast(t("listening")); };
    recog.onresult = function (e) { var s = ""; for (var i = 0; i < e.results.length; i++) s += e.results[i][0].transcript; setDictation(chat, s); };
    recog.onerror = function () { toast(t("mic_unsupported")); };
    recog.onend = function () { btn.classList.remove("rec"); recog = null; if (chat === activeChat && $("#input").value.trim()) $("#input").focus(); };
    try { recog.start(); } catch (e) { recog = null; toast(t("mic_unsupported")); }
  }
  function loadHealth() {
    return api("/api/health").then(function (h) { state.health = h; renderSys(); return h; }).catch(function () {});
  }
  function renderSys() {
    var h = state.health, box = $("#sysInfo"); if (!h || !box) return; box.innerHTML = "";
    var r = h.retrieval || {};
    [[t("sys_retrieval"), h.retrieval_backend],
     [t("sys_embed"), h.embedding_provider + (r.embedding_dim ? " · dim " + r.embedding_dim : "") + " · " + (r.embedded_chunks || 0) + "/" + (r.total_chunks || 0)],
     [t("sys_asr"), h.asr && h.asr.enabled ? h.asr.provider + (h.asr.model ? " (" + h.asr.model + ")" : "") : t("off")],
     [t("sys_ocr"), h.ocr && h.ocr.available ? "tesseract " + h.ocr.ocr_lang : t("off")],
     ["LLM", h.llm_status && h.llm_status.configured ? h.llm_status.provider + " · " + h.llm_status.model : t("off")],
     [t("sys_docs"), String(h.official_documents || 0)]].forEach(function (x) {
      var li = el("li"); li.appendChild(el("b", null, x[0] + ": ")); li.appendChild(el("span", null, x[1])); box.appendChild(li);
    });
  }

  /* ---------- deadlines widget ---------- */
  function loadDeadlines() {
    api("/api/deadlines").then(function (d) {
      var box = $("#deadlines"); box.innerHTML = "";
      if (!d.items.length) { box.appendChild(el("div", "hint", t("none"))); return; }
      d.items.forEach(function (i) {
        var n = el("div", "dl " + i.status);
        n.appendChild(el("span", "tag", i.status === "expired" ? t("expired") : (i.status === "expiring_soon" ? t("expiring_soon") : t("active"))));
        n.appendChild(el("b", null, state.ui === "ar" ? i.title_ar : i.title_en));
        n.appendChild(el("span", null, formatDeadline(i.expiry_date, state.ui) + (i.days_left >= 0 ? " · " + i.days_left + " " + t("days") : "")));
        box.appendChild(n);
      });
    }).catch(function () { $("#deadlines").textContent = t("error"); });
  }

  /* ---------- admin ---------- */
  function bar(a, b, la, lb) {
    var tot = (a + b) || 1, w = el("div");
    var bb = el("div", "bar"); var i1 = el("i"); i1.style.width = (100 * a / tot) + "%"; var i2 = el("i"); i2.style.width = (100 * b / tot) + "%"; bb.appendChild(i1); bb.appendChild(i2); w.appendChild(bb);
    var l = el("div", "barlbl"); l.appendChild(el("span", null, la + ": " + a)); l.appendChild(el("span", null, lb + ": " + b)); w.appendChild(l); return w;
  }
  function loadAnalytics() {
    api("/api/analytics").then(function (a) {
      var k = $("#kpis"); k.innerHTML = "";
      [["kpi_total", a.total_queries], ["kpi_esc", a.escalation_count], ["kpi_rate", Math.round(a.escalation_rate * 100) + "%"], ["kpi_exp", a.expired_deadline_hits], ["kpi_open", a.open_tickets]].forEach(function (x) {
        var d = el("div", "kpi"); d.appendChild(el("b", null, String(x[1]))); d.appendChild(el("span", null, t(x[0]))); k.appendChild(d);
      });
      var c = $("#charts"); c.innerHTML = ""; c.appendChild(el("h3", null, t("split_lang"))); c.appendChild(bar(a.language_split.ar, a.language_split.en, t("ar"), t("en")));
      c.appendChild(el("h3", null, t("split_mode"))); c.appendChild(bar(a.mode_split.external, a.mode_split.internal, t("external"), t("internal")));
      var tt = $("#topTopics"); tt.innerHTML = ""; a.top_topics.forEach(function (x) { tt.appendChild(el("li", null, (state.ui === "ar" ? x.title_ar : x.title_en) + " — " + x.count)); });
      var tq = $("#topQuestions"); tq.innerHTML = ""; a.top_questions.forEach(function (x) { tq.appendChild(el("li", null, x.question + " — " + x.count)); });
    });
  }
  function errText(e) { var d = e.data && e.data.detail; if (e.message === "Unauthorized" || e.message === "Forbidden" || (d && d.error === "forbidden")) return t("forbidden"); return typeof d === "string" ? d : (d && d.message) || e.message; }

  var sourceKinds = { upload: "source_file", url: "source_link", manual: "source_manual", official: "official", builtin: "builtin" };
  var sourceMethods = { "plain-text": "source_method_plain", "text-layer": "source_method_pdf", ocr: "source_method_ocr" };
  var sourceTransitions = {
    draft: [["review", "send_review"]],
    review: [["published", "publish_source"], ["draft", "return_draft"]],
    published: [["superseded", "supersede_source"]]
  };

  function sourceKind(entry) {
    return entry.import ? entry.import.kind : entry.source === "custom" ? "manual" : entry.source;
  }
  function sourceTitle(entry) {
    return entry["title_" + state.ui] || entry.title_ar || entry.title_en;
  }
  function sourceStatus(entry) {
    return el("span", "state-tag " + entry.status, t("status_" + entry.status));
  }
  function searchStatus(entry) {
    var status = entry.status === "published" ? (entry.search || {}).status || "unverified" : "inactive";
    return el("span", "state-tag search-" + status, t("search_" + status));
  }
  function sourceSearchText(value) {
    return value.normalize("NFKD").replace(/[\p{M}\u0640]/gu, "").replace(/[\u0660-\u0669\u06f0-\u06f9]/g, function (digit) {
      return (digit.charCodeAt(0) & 15).toString();
    }).toLowerCase();
  }
  var sourcePageSize = 20;
  function libraryNumber(value) { return Number(value).toLocaleString(state.ui); }
  function libraryText(key, values) {
    return t(key).replace(/\{(\w+)\}/g, function (_, name) { return values[name]; });
  }
  function renderInventory() {
    var inventory = state.sourceLoad === "ready" ? state.inventory : null;
    var format = inventory ? inventory.formats : {};
    var counts = {
      indexSources: inventory?.sources, indexPassages: inventory?.passages,
      indexPdfs: inventory?.pdf_files, indexPdfPages: inventory && (!inventory.pdf_files || inventory.pdfs_with_page_count) ?
        inventory.pdf_pages : undefined,
      indexWeb: inventory?.web_pages, indexVideos: inventory?.videos,
      indexForms: inventory?.forms
    };
    Object.keys(counts).forEach(function (id) { $("#" + id).textContent = counts[id] == null ? "—" : libraryNumber(counts[id]); });
    var engine = $("#indexEngine");
    var model = inventory && inventory.provider;
    engine.hidden = !model;
    engine.textContent = model ? (model.startsWith("ollama:qwen3-embedding") ? "Qwen3" : model) +
      " · " + (inventory.backend === "postgresql" ? "PostgreSQL" : "SQLite") : "";
    function hint(id, text) {
      var node = $("#" + id);
      node.textContent = text || "";
      node.hidden = !text;
    }
    hint("indexPdfNote", inventory && (format.pdf || 0) > inventory.pdf_files ?
      libraryText("index_pdf_records", { n: libraryNumber(format.pdf) }) : "");
    hint("indexPageNote", inventory && inventory.pdf_files ?
      libraryText("index_page_coverage", { known: libraryNumber(inventory.pdfs_with_page_count), total: libraryNumber(inventory.pdf_files) }) : "");
    var video = inventory ? inventory.video_coverage : {};
    hint("indexVideoNote", [["body", "index_video_transcripts"], ["publisher-description", "index_video_descriptions"],
      ["metadata_only", "index_video_metadata"], ["unknown", "index_video_unknown"]].filter(function (item) {
      return video[item[0]] > 0;
    }).map(function (item) {
      return libraryText(item[1], { n: libraryNumber(video[item[0]]) });
    }).join(" · "));
    var extra = 0;
    $$("[data-format-total]").forEach(function (button) {
      var key = button.dataset.formatTotal;
      var count = key === "other" ? (format.data || 0) + (format.document || 0) + (format.audio || 0) + (format.record || 0) :
        format[key] || 0;
      extra += count;
      button.hidden = !count;
      button.querySelector("strong").textContent = libraryNumber(count);
    });
    $("#indexSecondary").hidden = !extra;
    $$("[data-inventory-filter]").forEach(function (button) {
      var value = button.dataset.inventoryFilter;
      button.disabled = !inventory;
      button.setAttribute("aria-pressed", String($("#kbFilter").value === "indexed" &&
        $("#kbType").value === (value === "indexed" ? "all" : value)));
    });
  }
  function sourceTypeMatches(entry, kind) {
    if (kind === "all") return true;
    if (kind === "form") return entry.document_type === "form";
    if (kind === "other") return ["data", "document", "audio", "record"].includes(entry.resource?.format);
    return kind === entry.resource?.format || kind === sourceKind(entry);
  }
  function renderKb() {
    var list = $("#kbList"), query = $("#kbSearch").value.trim(), status = $("#kbFilter").value, kind = $("#kbType").value;
    var filtersActive = !!query || status !== "all" || kind !== "all";
    renderInventory();
    $("#kbReviewQueue").setAttribute("aria-pressed", String(status === "review"));
    $("#kbClear").hidden = !filtersActive;
    $("#kbRetry").hidden = state.sourceLoad !== "error";
    $("#kbReviewCount").hidden = (state.sourceLoad === "loading" && !state.sources.length) || state.sourceLoad === "error";
    $("#kbReviewCount").textContent = state.sources.filter(function (entry) { return entry.status === "review"; }).length.toLocaleString(state.ui);

    var terms = sourceSearchText(query).split(/\s+/).filter(Boolean);
    var results = state.sources.filter(function (entry) {
      if (status === "indexed" ? entry.search?.status !== "ready" : (status !== "all" && status !== entry.status)) return false;
      if (!sourceTypeMatches(entry, kind)) return false;
      if (!terms.length) return true;
      var text = sourceSearchText([entry.title_ar, entry.title_en, entry.source_reference_ar, entry.source_reference_en,
        entry.source_url, entry.id, entry.import?.filename, entry.resource?.filename, entry.resource?.host].join(" "));
      return terms.every(function (term) { return text.includes(term); });
    });
    results.sort(function (a, b) {
      return Number(b.search?.status === "ready") - Number(a.search?.status === "ready");
    });
    var lastPage = Math.max(1, Math.ceil(results.length / sourcePageSize));
    state.sourcePage = Math.min(state.sourcePage, lastPage);
    var offset = (state.sourcePage - 1) * sourcePageSize;
    $("#kbColumns").hidden = !results.length;
    $("#kbPager").hidden = lastPage === 1;
    $("#kbPrev").disabled = state.sourcePage === 1;
    $("#kbNext").disabled = state.sourcePage === lastPage;
    $("#kbPage").textContent = libraryText("source_page", { page: libraryNumber(state.sourcePage), total: libraryNumber(lastPage) });
    $("#kbMeta").textContent = state.sourceLoad === "loading" ? t("source_loading") :
      state.sourceLoad === "error" ? t("source_load_error") :
      results.length ? libraryText("source_range", { first: libraryNumber(offset + 1),
        last: libraryNumber(Math.min(offset + sourcePageSize, results.length)), total: libraryNumber(results.length) }) :
      t(filtersActive ? "source_no_match" : "source_empty");

    list.replaceChildren();
    results.slice(offset, offset + sourcePageSize).forEach(function (entry) {
      var row = el("li", "source-row");
      row.dataset.id = entry.id;
      var identity = el("div", "source-identity");
      var title = el("strong", "source-name", sourceTitle(entry));
      title.dir = "auto";
      var resource = entry.resource || {};
      var line = el("div", "source-identity-meta");
      var format = el("span", "source-format", t(resource.format ? "format_" + resource.format : sourceKinds[sourceKind(entry)]));
      line.appendChild(format);
      if (entry.document_type === "form") line.appendChild(el("span", "source-form-tag", t("document_form")));
      var provenance = [resource.host, resource.filename].filter(Boolean).join(" / ");
      if (provenance) {
        var location = el("bdi", "source-location", provenance);
        location.title = provenance;
        line.appendChild(location);
      }
      identity.append(title, line);

      var dates = el("div", "source-dates");
      [["th_eff", entry.effective_date], ["th_exp", entry.expiry_date]].forEach(function (pair) {
        if (!pair[1]) return;
        var date = el("time", null, formatDeadline(pair[1], state.ui));
        date.dateTime = pair[1];
        var text = el("span", "source-date");
        text.append(el("span", "source-secondary", t(pair[0])), date);
        dates.appendChild(text);
      });
      if (!dates.childElementCount) dates.appendChild(el("span", "source-secondary", t("source_no_dates")));

      var open = el("button", "ghost source-open", t("source_open"));
      open.type = "button";
      open.setAttribute("aria-label", t("source_open") + " · " + title.textContent);
      open.onclick = function () { openSource(entry.id); };
      var actions = el("div", "source-row-actions");
      actions.appendChild(open);
      var original = sourceLink(entry.source_url, t("resource_open"));
      if (original) {
        original.className = "source-original";
        original.setAttribute("aria-label", t("resource_open") + " · " + title.textContent);
        actions.appendChild(original);
      }
      var statuses = el("div", "source-states");
      statuses.append(sourceStatus(entry), searchStatus(entry));
      var count = el("span", "source-count", entry.search?.indexed_passages ? libraryNumber(entry.search.indexed_passages) : "—");
      count.setAttribute("aria-label", t("index_passages") + " " + count.textContent);
      row.append(identity, statuses, count, dates, actions);
      list.appendChild(row);
    });
  }
  function loadKb() {
    var request = ++state.sourceRequest;
    state.sourceLoad = "loading";
    renderKb();
    return api("/api/knowledge?workflow=true").then(function (result) {
      if (request !== state.sourceRequest) return;
      state.sources = result.entries;
      state.inventory = result.inventory || null;
      state.replacements = result.replacements || [];
      state.sourceLoad = "ready";
    }).catch(function () {
      if (request === state.sourceRequest) state.sourceLoad = "error";
    }).then(function () {
      if (request === state.sourceRequest) renderKb();
    });
  }
  function resetKbFilters() {
    state.sourcePage = 1;
    $("#kbSearch").value = "";
    $("#kbFilter").value = "all";
    $("#kbType").value = "all";
  }

  function sourceLink(url, label) {
    if (!/^https?:\/\//i.test(url || "")) return null;
    var link = el("a", null, label || url);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    if (!label) link.dir = "ltr";
    return link;
  }
  function historySource(id, currentId) {
    var source = state.sources.find(function (entry) { return entry.id === id; });
    var label = source ? sourceTitle(source) : id;
    if (!source || id === currentId) return el("bdi", "history-source-current", label);
    var button = el("button", "text-action history-source-link", label);
    button.type = "button";
    button.dir = "auto";
    button.onclick = function () { openSource(id); };
    return button;
  }
  function renderSourceHistory(id) {
    var previous = new Map(), next = new Map();
    state.replacements.forEach(function (link) { previous.set(link.replacement_id, link); next.set(link.previous_id, link); });
    var first = id;
    while (previous.has(first)) first = previous.get(first).previous_id;
    var list = $("#sourceHistoryList");
    list.replaceChildren();
    $("#sourceHistory").hidden = !next.has(first);
    var incoming = previous.get(id), outgoing = next.get(id);
    $("#replacementPendingHint").hidden = !((incoming && !incoming.published_at) || (outgoing && !outgoing.published_at));
    var format = new Intl.DateTimeFormat(state.ui === "ar" ? "ar-EG" : "en-GB", {
      dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Cairo"
    });
    for (var link = next.get(first); link; link = next.get(link.replacement_id)) {
      var row = el("li"), pair = el("div", "history-sources");
      var arrow = el("span", "history-arrow", state.ui === "ar" ? "←" : "→");
      arrow.setAttribute("aria-hidden", "true");
      pair.append(historySource(link.previous_id, id), arrow, historySource(link.replacement_id, id));
      row.appendChild(pair);
      [["replacement_created", link.created_at], ["replacement_completed", link.published_at]].forEach(function (event) {
        if (!event[1]) return;
        var activity = el("div", "history-event"), time = el("time", null, format.format(new Date(event[1])));
        time.dateTime = event[1];
        activity.append(el("span", null, t(event[0])), time);
        row.appendChild(activity);
      });
      list.appendChild(row);
    }
    return { incoming: incoming, outgoing: outgoing };
  }
  function renderSource(entry) {
    $("#sourceTitle").textContent = sourceTitle(entry);
    var facts = el("dl", "source-facts");
    var details = [
      ["source_type", t(sourceKinds[sourceKind(entry)])], ["th_status", sourceStatus(entry)], ["search_readiness", searchStatus(entry)],
      ["source_reference", entry["source_reference_" + state.ui] || entry.source_reference_ar || entry.source_reference_en],
      ["th_eff", formatDeadline(entry.effective_date, state.ui)], ["th_exp", formatDeadline(entry.expiry_date, state.ui)],
      ["field_source", sourceLink(entry.source_url)]
    ];
    if (entry.document_type) details.push(["document_type", t("document_" + entry.document_type)]);
    var resource = entry.resource || {};
    if (resource.format) details.push(["resource_format", t("format_" + resource.format)]);
    if (resource.pages) details.push(["source_total_pages", libraryNumber(resource.pages)]);
    if (resource.citation_page) details.push(["source_citation_page", libraryNumber(resource.citation_page)]);
    if (resource.coverage && resource.format === "video") details.push(["search_readiness",
      t("coverage_" + resource.coverage.replace("-", "_"))]);
    $("#draftRetrieval").hidden = entry.source !== "custom" || !["draft", "review"].includes(entry.status);
    if (entry.status === "published" && entry.search && entry.search.provider) {
      details.push(["search_indexed_passages", entry.search.indexed_passages.toLocaleString(state.ui)], ["search_provider", entry.search.provider]);
    }
    var info = entry.import;
    if (resource.filename && (!info || !info.filename)) details.push(["source_filename", resource.filename]);
    if (info) {
      details.push(["source_filename", info.filename], ["th_method", sourceMethods[info.method] ? t(sourceMethods[info.method]) : info.method],
        ["th_chunks", info.chunks == null ? "" : info.chunks.toLocaleString(state.ui)]);
      if (entry.source_url !== info.source_url) details.push(["source_original_link", sourceLink(info.source_url)]);
    }
    details.push(["source_id", entry.id]);
    details.forEach(function (pair) {
      if (!pair[1]) return;
      var item = el("div");
      var value = el("dd");
      value.append(pair[1]);
      value.dir = "auto";
      item.append(el("dt", null, t(pair[0])), value);
      facts.appendChild(item);
    });
    $("#sourceFacts").replaceChildren(facts);
    var text = entry["details_" + state.ui] || entry.details_ar || entry.details_en ||
      entry["summary_" + state.ui] || entry.summary_ar || entry.summary_en;
    $("#sourceExcerpt").hidden = !text;
    $("#sourceExcerptTitle").textContent = t(info ? "source_extracted" : "source_content");
    $("#sourceText").textContent = text;
    $("#indexedPassages").hidden = entry.search?.status !== "ready";
    if ($("#indexedPassages").hidden) $("#indexedPassages").open = false;

    var links = renderSourceHistory(entry.id);
    var actions = $("#sourceActions");
    actions.replaceChildren();
    if (entry.source !== "custom") return;
    if (entry.status === "draft") {
      var edit = el("button", "ghost", t("source_edit"));
      edit.type = "button";
      edit.id = "sourceEdit";
      edit.onclick = function () { startSourceEdit(entry); };
      actions.appendChild(edit);
    }
    if (entry.status === "published" && !links.outgoing) {
      var replace = el("button", "send", t("source_replace"));
      replace.type = "button";
      replace.onclick = function () { openAddSource(entry); };
      actions.appendChild(replace);
    }
    var pendingReplacement = links.incoming && !links.incoming.published_at;
    (sourceTransitions[entry.status] || []).forEach(function (transition, index) {
      if (transition[0] === "superseded" && links.outgoing && !links.outgoing.published_at) return;
      var label = transition[0] === "published" && pendingReplacement ? "replacement_publish" : transition[1];
      var button = el("button", index || entry.status === "published" ? "ghost" : "send", t(label));
      button.type = "button";
      button.onclick = function () { changeSourceStatus(entry, transition[0]); };
      actions.appendChild(button);
    });
    if (pendingReplacement) {
      var unlink = el("button", "ghost", t("replacement_unlink"));
      unlink.type = "button";
      unlink.onclick = function () { unlinkSourceReplacement(entry); };
      actions.appendChild(unlink);
    }
  }
  function sourceFeedback(node, message, error) {
    node.textContent = message;
    node.classList.toggle("source-error", !!error);
  }
  function renderPassages() {
    var list = $("#passageList"), data = state.passages, status = state.passageLoad;
    var pages = data ? Math.max(1, Math.ceil(data.count / data.page_size)) : 1;
    list.replaceChildren();
    $("#passagePager").hidden = pages === 1;
    $("#passagePrev").disabled = !data || data.page <= 1;
    $("#passageNext").disabled = !data || data.page >= pages;
    $("#passagePage").textContent = data ? libraryText("source_page", {
      page: libraryNumber(data.page), total: libraryNumber(pages) }) : "";
    $("#passageRetry").hidden = status !== "error";
    $("#passageStatus").textContent = status === "loading" ? t("source_loading") :
      status === "error" ? t("source_load_error") : !data ? "" :
      data.count ? libraryText("passage_total", { n: libraryNumber(data.count) }) : t("passage_empty");
    if (!data) return;
    data.passages.forEach(function (passage) {
      var item = el("li");
      item.append(el("strong", null, libraryText("passage_heading", {
        n: libraryNumber(passage.position + 1), language: t("passage_" + passage.lang)
      })));
      var body = el("p", null, passage.text);
      body.lang = passage.lang;
      body.dir = "auto";
      item.appendChild(body);
      list.appendChild(item);
    });
  }
  function loadPassages() {
    if (!state.sourceId || !$("#indexedPassages").open || $("#indexedPassages").hidden) return;
    var request = ++state.passageRequest;
    var url = new URLSearchParams({ page: state.passagePage });
    var language = $("#passageLanguage").value;
    if (language) url.set("language", language);
    state.passages = null;
    state.passageLoad = "loading";
    renderPassages();
    return api("/api/knowledge/" + encodeURIComponent(state.sourceId) + "/passages?" + url).then(function (data) {
      if (request !== state.passageRequest) return;
      state.passages = data;
      state.passageLoad = "ready";
    }).catch(function () {
      if (request === state.passageRequest) state.passageLoad = "error";
    }).then(function () {
      if (request === state.passageRequest) renderPassages();
    });
  }
  function showSourceOverview(entry) {
    $("#sourceOverview").hidden = false;
    $("#sourceEditForm").hidden = true;
    renderSource(entry);
  }
  function openSource(id) {
    var entry = state.sources.find(function (item) { return item.id === id; });
    if (!entry) return;
    if (state.sourceId !== id) {
      state.passageRequest += 1;
      state.passages = null;
      state.passageLoad = "idle";
      state.passagePage = 1;
      $("#passageLanguage").value = "";
      $("#indexedPassages").open = false;
      renderPassages();
      $("#draftRetrieval").open = false;
      $("#draftRetrievalForm").reset();
      $("#draftRetrievalResults").replaceChildren();
      sourceFeedback($("#draftRetrievalStatus"), "");
    }
    state.sourceId = id;
    sourceFeedback($("#sourceMsg"), "");
    showSourceOverview(entry);
    if (!$("#sourceDialog").open) $("#sourceDialog").showModal();
    $("#sourceTitle").focus();
  }
  function startSourceEdit(entry) {
    var form = $("#sourceEditForm");
    $("#sourceMetadataList").replaceChildren();
    sourceFeedback($("#sourceMetadataStatus"), "");
    form.querySelector(".source-manual-fields").hidden = !!entry.import;
    form.querySelectorAll("[name]").forEach(function (input) {
      var value = entry[input.name] || "";
      if (Array.isArray(value)) value = value.join(input.name.startsWith("follow_ups_") ? "\n" : ", ");
      if (input.name === "source_url" && !sourceLink(value)) value = "";
      input.value = value;
      input.dataset.original = input.value;
    });
    sourceFeedback($("#sourceMsg"), "");
    $("#sourceOverview").hidden = true;
    form.hidden = false;
    form.elements["title_" + state.ui].focus();
  }
  function sourceFormError(form, requireContent) {
    var fields = form.elements;
    if (fields.effective_date.value && fields.expiry_date.value && fields.expiry_date.value < fields.effective_date.value) {
      return "source_date_error";
    }
    if (fields.title_ar && !fields.title_ar.value.trim() && !fields.title_en.value.trim()) return "source_title_error";
    if (requireContent && !["summary_ar", "summary_en", "details_ar", "details_en"].some(function (field) { return fields[field].value.trim(); })) {
      return "source_content_error";
    }
    return "";
  }
  function setSourceBusy(dialog, busy) {
    dialog.dataset.busy = busy ? "true" : "false";
    dialog.querySelectorAll("button, input, textarea, select").forEach(function (control) { control.disabled = busy; });
  }
  function refreshOpenSource(updated) {
    var link = updated.replacement;
    if (link) state.replacements = state.replacements.map(function (item) { return item.replacement_id === updated.id ? link : item; });
    state.sources = state.sources.map(function (entry) {
      if (entry.id === updated.id) return { ...entry, ...updated };
      if (link && entry.id === link.previous_id) return { ...entry, status: "superseded", search: { status: "inactive" } };
      return entry;
    });
    var entry = state.sources.find(function (item) { return item.id === updated.id; });
    renderKb();
    showSourceOverview(entry);
    $("#sourceTitle").focus();
  }
  async function changeSourceStatus(entry, status) {
    var dialog = $("#sourceDialog"), message = $("#sourceMsg");
    setSourceBusy(dialog, true);
    sourceFeedback(message, status === "published" ? t("search_publishing") : "");
    try {
      var updated = await api("/api/knowledge/" + encodeURIComponent(entry.id) + "/status", {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: status })
      });
      if (status === "published" || status === "superseded") await loadKb();
      refreshOpenSource(updated);
      sourceFeedback(message, t(updated.replacement ? "replacement_published" : updated.search ? "search_published" : "refresh_sources"));
    } catch (error) {
      var detail = error.data && error.data.detail;
      sourceFeedback(message, detail && detail.error === "search_verification_failed" ? t("search_publish_failed") : errText(error), true);
      if (error.status === 404 || error.status === 409) loadKb();
    } finally {
      setSourceBusy(dialog, false);
    }
  }
  async function unlinkSourceReplacement(entry) {
    var dialog = $("#sourceDialog"), message = $("#sourceMsg");
    setSourceBusy(dialog, true);
    try {
      await api("/api/knowledge/" + encodeURIComponent(entry.id) + "/replacement", { method: "DELETE" });
      state.replacements = state.replacements.filter(function (link) { return link.replacement_id !== entry.id; });
      showSourceOverview(entry);
      $("#sourceTitle").focus();
      sourceFeedback(message, t("replacement_unlinked"));
    } catch (error) {
      sourceFeedback(message, errText(error), true);
      if (error.status === 409) loadKb();
    } finally {
      setSourceBusy(dialog, false);
    }
  }
  async function submitSourceEdit(event) {
    event.preventDefault();
    var form = event.currentTarget, dialog = $("#sourceDialog"), message = $("#sourceMsg");
    var errorKey = sourceFormError(form, !form.querySelector(".source-manual-fields").hidden);
    if (errorKey) { sourceFeedback(message, t(errorKey), true); return; }
    var changes = {};
    form.querySelectorAll("[name]").forEach(function (field) {
      if (!field.closest("[hidden]") && field.value !== field.dataset.original) changes[field.name] = field.value.trim();
    });
    if (!Object.keys(changes).length) {
      var entry = state.sources.find(function (item) { return item.id === state.sourceId; });
      if (!entry) { dialog.close(); return; }
      showSourceOverview(entry);
      ($("#sourceEdit") || $("#sourceTitle")).focus();
      return;
    }

    setSourceBusy(dialog, true);
    sourceFeedback(message, t("source_busy"));
    try {
      var updated = await api("/api/knowledge/" + encodeURIComponent(state.sourceId), {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changes)
      });
      refreshOpenSource(updated);
      sourceFeedback(message, t("source_saved"));
    } catch (error) {
      var conflict = error.status === 404 || error.status === 409;
      sourceFeedback(message, conflict ? t("source_edit_conflict") : errText(error), true);
      if (conflict) loadKb();
    } finally {
      setSourceBusy(dialog, false);
    }
  }
  function selectSourceMode(id) {
    clearSourceDuplicates();
    $$("[data-source-mode]").forEach(function (button) {
      var selected = button.dataset.sourceMode === id;
      button.setAttribute("aria-pressed", String(selected));
      document.getElementById(button.dataset.sourceMode).hidden = !selected;
    });
  }
  function showSourceFileName() {
    var file = $("#upFile").files[0];
    $("#sourceFileName").textContent = file ? file.name : t("source_no_file");
  }
  function openAddSource(previous) {
    var target = previous ? previous.id : null;
    if (target !== state.replacementTarget) {
      $$("#addSourceDialog form").forEach(function (form) { form.reset(); sourceFeedback(form.querySelector(".source-feedback"), ""); });
      showSourceFileName();
      selectSourceMode("upForm");
    }
    state.replacementTarget = target;
    $("#addSourceTitle").dataset.i18n = previous ? "source_replacement_title" : "add_source";
    $("#addSourceTitle").textContent = t($("#addSourceTitle").dataset.i18n);
    $("#replacementContext").hidden = !previous;
    $("#replacementTarget").textContent = previous ? sourceTitle(previous) : "";
    $("#addSourceDialog").showModal();
  }
  function clearSourceDuplicates() {
    $("#sourceDuplicates").hidden = true;
    $("#sourceDuplicateList").replaceChildren();
    $("#sourceDuplicateContinue").onclick = null;
  }
  function showSourceDuplicates(form, matches) {
    var list = $("#sourceDuplicateList");
    list.replaceChildren();
    matches.forEach(function (match) {
      var row = el("li"), button = el("button", "text-action quality-link", sourceTitle(match));
      button.type = "button";
      button.dir = "auto";
      button.onclick = async function () {
        setSourceBusy($("#addSourceDialog"), true);
        try {
          await loadKb();
          if (!state.sources.some(function (source) { return source.id === match.id; })) {
            sourceFeedback(form.querySelector(".source-feedback"), t("source_load_error"), true);
            return;
          }
          $("#addSourceDialog").close();
          openSource(match.id);
        } finally {
          setSourceBusy($("#addSourceDialog"), false);
        }
      };
      row.append(button, el("p", "hint", t("duplicate_" + match.kind) + " · " + t("status_" + match.status)));
      list.appendChild(row);
    });
    $("#sourceDuplicateContinue").onclick = function () {
      if (form.reportValidity()) saveNewSource(form, matches.map(function (match) { return match.id; }));
    };
    $("#sourceDuplicates").hidden = false;
    list.querySelector("button").focus();
  }
  function submitNewSource(event) {
    event.preventDefault();
    saveNewSource(event.currentTarget, []);
  }
  async function saveNewSource(form, acknowledged) {
    var dialog = $("#addSourceDialog"), message = form.querySelector(".source-feedback");
    var manual = form.id === "kbForm", file = form.id === "upForm";
    var errorKey = sourceFormError(form, manual);
    if (errorKey) { sourceFeedback(message, t(errorKey), true); return; }

    var fields = new FormData(form);
    var body = Object.fromEntries(fields);
    body.draft = true;
    fields.set("draft", "true");
    if (acknowledged.length) {
      body.acknowledged_duplicates = acknowledged;
      acknowledged.forEach(function (id) { fields.append("acknowledged_duplicates", id); });
    }
    if (state.replacementTarget) {
      body.replaces = state.replacementTarget;
      fields.set("replaces", state.replacementTarget);
    }
    setSourceBusy(dialog, true);
    sourceFeedback(message, t(manual ? "source_busy" : "source_importing"));
    try {
      var result = file ? await api("/api/admin/upload", { method: "POST", body: fields }) :
        await post(manual ? "/api/knowledge" : "/api/admin/url", body);
      form.reset();
      if (file) showSourceFileName();
      clearSourceDuplicates();
      sourceFeedback(message, t("added"));
      resetKbFilters();
      await loadKb();
      dialog.close();
      sourceFeedback(message, "");
      if (state.sourceLoad === "ready") {
        openSource(result.id || result.package_id);
        sourceFeedback($("#sourceMsg"), t("added"));
      } else toast(t("added"));
    } catch (error) {
      var detail = error.data && error.data.detail;
      if (detail && detail.error === "duplicate_source" && detail.matches.length) {
        setSourceBusy(dialog, false);
        sourceFeedback(message, "");
        showSourceDuplicates(form, detail.matches);
      } else {
        clearSourceDuplicates();
        sourceFeedback(message, errText(error), true);
      }
    } finally {
      setSourceBusy(dialog, false);
      if (!dialog.open && !$("#sourceDialog").open) $("#addSource").focus();
    }
  }

  async function suggestSourceMetadata() {
    var form = $("#sourceEditForm"), button = $("#suggestSourceMetadata"), list = $("#sourceMetadataList"), message = $("#sourceMetadataStatus");
    var id = state.sourceId;
    button.disabled = true;
    list.replaceChildren();
    sourceFeedback(message, t("metadata_loading"));
    try {
      var response = await post("/api/knowledge/" + encodeURIComponent(id) + "/metadata-suggestions", {});
      if (state.sourceId !== id || form.hidden || !$("#sourceDialog").open) return;
      response.suggestions.forEach(function (item) {
        var input = form.elements[item.field];
        if (!input) return;
        var row = el("li"), label = input.closest("label").querySelector("span").textContent;
        var value = item.field === "document_type" ? t("document_" + item.value) : item.value;
        var name = el("strong", null, value);
        name.dir = "auto";
        var excerpt = el("blockquote", null, item.excerpt);
        excerpt.dir = "auto";
        var apply = el("button", "ghost", t("metadata_use"));
        apply.type = "button";
        apply.setAttribute("aria-label", t("metadata_use") + " · " + label);
        apply.onclick = function () {
          input.value = item.value;
          input.focus();
          sourceFeedback(message, t("metadata_applied"));
        };
        var method = t(item.method === "ai" ? "metadata_ai" : "metadata_extractive");
        if (item.method === "ai" && response.model) method += " · " + response.model;
        row.append(el("span", "source-secondary", label + " · " + method), name, excerpt, apply);
        list.appendChild(row);
      });
      sourceFeedback(message, list.childElementCount ? "" : t("metadata_empty"));
    } catch (error) {
      if (state.sourceId === id && !form.hidden) sourceFeedback(message, errText(error), true);
    } finally {
      button.disabled = false;
    }
  }

  async function testDraftRetrieval(event) {
    event.preventDefault();
    var form = event.currentTarget, id = state.sourceId, results = $("#draftRetrievalResults"), message = $("#draftRetrievalStatus");
    var button = form.querySelector("button[type=submit]");
    var questions = ["ar", "en"].filter(function (lang) { return form.elements[lang].value.trim(); });
    results.replaceChildren();
    if (!questions.length) { sourceFeedback(message, t("retrieval_needed"), true); return; }
    button.disabled = true;
    sourceFeedback(message, t("retrieval_running"));
    var responses = await Promise.allSettled(questions.map(function (lang) {
      return post("/api/knowledge/" + encodeURIComponent(id) + "/retrieval-preview", { query: form.elements[lang].value.trim(), language: lang });
    }));
    button.disabled = false;
    if (id !== state.sourceId || !$("#sourceDialog").open) return;
    sourceFeedback(message, "");
    responses.forEach(function (response, index) {
      var section = el("section", "retrieval-result"), lang = questions[index];
      section.appendChild(el("h4", null, t(lang === "ar" ? "draft_ar_question" : "draft_en_question")));
      if (response.status === "rejected") {
        section.appendChild(el("p", "source-error", errText(response.reason)));
      } else {
        var preview = response.value, matches = el("ol", "quality-results");
        section.appendChild(el("p", "hint", preview.draft_rank ? t("retrieval_rank") + " " + preview.draft_rank.toLocaleString(state.ui) : t("retrieval_not_found")));
        if (!preview.matches.length) section.appendChild(el("p", "hint", t("retrieval_no_hits")));
        preview.matches.forEach(function (match) {
          var item = el("li"), title = el("strong", null, match.rank.toLocaleString(state.ui) + ". " + match.title), passages = el("ul", "retrieval-passages");
          title.dir = "auto";
          item.append(title, el("span", "source-secondary", (match.draft ? t("retrieval_draft") + " · " : "") + t("retrieval_score") + " " + match.score.toLocaleString(state.ui)));
          match.passages.forEach(function (text) { var passage = el("li", null, text); passage.dir = "auto"; passages.appendChild(passage); });
          item.appendChild(passages);
          matches.appendChild(item);
        });
        section.appendChild(matches);
      }
      results.appendChild(section);
    });
  }

  /* ---------- super admin: statistics (inline SVG charts, no dependencies) ---------- */
  function svgEl(tag, attrs) { var e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (var k in attrs) e.setAttribute(k, attrs[k]); return e; }
  function statsBucketDate(bucket) {
    return new Date(bucket.includes("T") ? bucket + "Z" : bucket + (bucket.length === 7 ? "-01" : "") + "T00:00:00Z");
  }
  function seriesChart(series, axisDate, numbers) {
    var width = 720, height = 244, start = 56, end = width - 16, top = 16, baseline = height - 35;
    var peak = Math.max(1, ...series.map(function (s) { return Math.max(s.questions, s.views, s.escalations); }));
    var max = Math.ceil(peak / 2) * 2, step = (end - start) / series.length;
    var svg = svgEl("svg", { viewBox: "0 0 " + width + " " + height, role: "img", "aria-label": t("st_series"), class: "chart" });
    var yAt = function (value) { return baseline - value / max * (baseline - top); };
    [0, max / 2, max].forEach(function (value) {
      var y = yAt(value);
      svg.appendChild(svgEl("line", { x1: start, x2: end, y1: y, y2: y, class: "grid" }));
      var tick = svgEl("text", { x: start - 8, y: y + 4, class: "axis", "text-anchor": "end" });
      tick.textContent = numbers.format(value);
      svg.appendChild(tick);
    });
    var pts = [];
    var tickStep = Math.ceil((series.length - 1) / 5) || 1;
    var barWidth = Math.min(step * 0.27, 28);
    series.forEach(function (point, index) {
      var center = start + (index + 0.5) * step;
      var questions = yAt(point.questions), escalations = yAt(point.escalations);
      svg.appendChild(svgEl("rect", { x: center - barWidth - 1, y: questions, width: barWidth, height: baseline - questions, rx: 2, class: "bq" }));
      svg.appendChild(svgEl("rect", { x: center + 1, y: escalations, width: barWidth, height: baseline - escalations, rx: 2, class: "be" }));
      pts.push(center + "," + yAt(point.views));
      if (index === series.length - 1 || (index % tickStep === 0 && index < series.length - tickStep)) {
        var label = svgEl("text", { x: center, y: height - 12, class: "axis", "text-anchor": "middle" });
        label.textContent = axisDate.format(statsBucketDate(point.bucket));
        svg.appendChild(label);
      }
    });
    svg.appendChild(svgEl("polyline", { points: pts.join(" "), class: "lv" }));
    return svg;
  }
  function hbars(box, items, label, numbers) {
    box.replaceChildren();
    if (!items.length) { box.appendChild(el("p", "hint dashboard-empty", t("none_yet"))); return; }
    var max = Math.max(1, ...items.map(function (x) { return x.count; }));
    items.forEach(function (item) {
      var row = el("div", "hbar"), track = el("span", "ht"), fill = el("i");
      track.setAttribute("aria-hidden", "true");
      fill.style.width = (100 * item.count / max) + "%";
      track.appendChild(fill);
      row.append(el("bdi", "hl", label(item)), el("bdi", "dashboard-count", numbers.format(item.count)), track);
      box.appendChild(row);
    });
  }

  function renderStats(stats) {
    var locale = state.ui === "ar" ? "ar-EG" : "en-GB";
    var numbers = new Intl.NumberFormat(locale);
    var percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 });
    var dateOptions = stats.period === "year" ? { month: "short", year: "numeric" }
      : stats.period === "day" ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }
      : { month: "short", day: "numeric" };
    var axisDate = new Intl.DateTimeFormat(locale, { ...dateOptions, timeZone: "UTC" });
    var reportDate = new Intl.DateTimeFormat(locale, { year: "numeric", month: "short", day: "numeric", timeZone: "UTC",
      ...(stats.period === "day" ? dateOptions : {}) });
    var first = stats.series[0], start = first ? statsBucketDate(first.bucket) : new Date(stats.since);
    var end = new Date(stats.until);
    $("#statsDates").textContent = reportDate.formatRange(start, end);

    var views = stats.series.reduce(function (total, point) { return total + point.views; }, 0);
    var metrics = [
      ["kpi_questions", numbers.format(stats.total_questions), "st_question_detail"],
      ["st_escalations", numbers.format(stats.escalations)],
      ["kpi_rate", stats.total_questions ? percent.format(stats.escalation_rate) : "—", "st_rate_detail"],
      ["kpi_views", numbers.format(views), "st_views_detail"]
    ];
    $("#stKpis").replaceChildren(...metrics.map(function ([key, value, detail]) {
      var card = el("div", "kpi dashboard-metric");
      card.append(el("span", "dashboard-metric-label", t(key)), el("bdi", "dashboard-value", value));
      if (detail) card.appendChild(el("small", null, t(detail)));
      return card;
    }));

    var hasActivity = stats.total_questions > 0 || views > 0;
    $("#stSeries").replaceChildren(hasActivity ? seriesChart(stats.series, axisDate, numbers)
      : el("p", "dashboard-empty", t("none_yet")));
    $(".dashboard-legend").hidden = !hasActivity;
    $(".dashboard-data").hidden = !hasActivity;
    var bucketDate = stats.period === "day"
      ? new Intl.DateTimeFormat(locale, { ...dateOptions, month: "short", day: "numeric", timeZone: "UTC" }) : axisDate;
    $("#stSeriesRows").replaceChildren(...stats.series.map(function (point) {
      var row = el("tr"), heading = el("th", null, bucketDate.format(statsBucketDate(point.bucket)));
      heading.scope = "row";
      row.append(heading, ...[point.questions, point.escalations, point.views].map(function (value) {
        return el("td", null, numbers.format(value));
      }));
      return row;
    }));

    var audience = [["#stLang", stats.language_split, ["ar", "en"]], ["#stChannel", stats.channel_split, ["qa", "ai_chat"]]];
    audience.forEach(function ([selector, counts, keys]) {
      var [firstKey, secondKey] = keys;
      var [a, b] = [counts[firstKey], counts[secondKey]];
      $(selector).replaceChildren(a || b ? bar(a, b, t(firstKey), t(secondKey)) : el("p", "hint dashboard-empty", t("none_yet")));
    });
    hbars($("#stTopics"), stats.top_topics, function (item) { return state.ui === "ar" ? item.title_ar : item.title_en; }, numbers);
    hbars($("#stNav"), stats.navigation.views, function (item) {
      if (item.target === "home" || item.target === "embed") return t("st_" + item.target);
      if (item.target === "analytics") return t("analytics_title");
      return I18N[state.ui]["tab_" + item.target] || item.target;
    }, numbers);
    hbars($("#stRoles"), stats.navigation.role_switches, function (item) { return t("role_" + item.role); }, numbers);
    var questions = $("#stQuestions");
    questions.replaceChildren(...stats.top_questions.map(function (item) {
      var row = el("li");
      row.append(el("bdi", null, item.question), el("bdi", "dashboard-count", numbers.format(item.count)));
      return row;
    }));
    if (!stats.top_questions.length) questions.appendChild(el("li", "hint dashboard-empty", t("none_yet")));
  }

  async function loadStats() {
    if (state.role !== "superadmin") return;
    var request = ++state.statsRequest;
    var results = $$("#statsRange, #stKpis, #statsTrend, #statsBreakdowns"), status = $("#statsStatus");
    $$("#periodSeg button").forEach(function (button) { button.setAttribute("aria-pressed", button.dataset.period === state.period); });
    results.forEach(function (node) { node.hidden = true; });
    status.classList.remove("dashboard-error");
    status.hidden = false;
    status.textContent = t("st_loading");
    try {
      var stats = await api("/api/stats?period=" + state.period);
      if (request !== state.statsRequest) return;
      renderStats(stats);
      results.forEach(function (node) { node.hidden = false; });
      status.hidden = true;
    } catch (error) {
      if (request !== state.statsRequest) return;
      status.classList.add("dashboard-error");
      status.textContent = error.status === 401 || error.status === 403 ? errText(error) : t("st_error");
    }
  }

  /* ---------- tickets ---------- */
  var GAP_CATEGORIES = ["missing_guidance", "outdated_guidance", "unclear_guidance"];
  function ticketPath(id) { return "/api/escalations/" + encodeURIComponent(id); }

  function ticketTime(value) {
    var time = el("time", null, new Intl.DateTimeFormat(state.ui === "ar" ? "ar-EG" : "en-GB",
      { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Cairo" }).format(new Date(value)));
    time.dateTime = value;
    return time;
  }

  function renderQueueMetrics(metrics) {
    var panel = $("#queueMetrics");
    panel.hidden = !metrics;
    if (!metrics) return;
    var numbers = new Intl.NumberFormat(state.ui === "ar" ? "ar-EG" : "en-GB");
    var duration = function (minutes) { return minutes == null ? "—" : numbers.format(minutes) + " " + t("ticket_minutes"); };
    panel.replaceChildren(...[["kpi_open", numbers.format(metrics.open)], ["unassigned", numbers.format(metrics.unassigned)],
      ["ticket_oldest", duration(metrics.oldest_minutes)], ["ticket_first_action", duration(metrics.median_first_action_minutes)]]
      .map(function ([label, value]) {
        var card = el("div", "kpi dashboard-metric");
        card.append(el("span", "dashboard-metric-label", t(label)), el("bdi", "dashboard-value", value));
        return card;
      }));
  }

  async function loadTickets(refreshDetail) {
    if (state.role !== "support" && state.role !== "superadmin") return;
    var request = ++state.ticketRequest, status = $("#ticketQueueStatus");
    if (refreshDetail && !state.ticketQueue) status.textContent = t("ticket_loading");
    try {
      var queue = await api("/api/escalations");
      if (request !== state.ticketRequest) return;
      state.ticketQueue = queue;
      state.tickets = queue.tickets;
      status.textContent = "";
      $("#ticketAgent").textContent = state.staffIdentity.name;
      renderQueueMetrics(queue.metrics);
      if (state.ticketId && !state.tickets.some(function (ticket) { return ticket.id === state.ticketId; })) {
        state.ticketId = null;
        $("#ticketDetail").textContent = t("ticket_unavailable");
      }
      renderTickets();
      if (refreshDetail && state.ticketId) openTicket(state.ticketId);
    } catch (error) {
      if (request !== state.ticketRequest) return;
      if (error.status === 401 || error.status === 403) {
        state.tickets = [];
        state.ticketId = null;
        $("#ticketDetail").replaceChildren();
        renderQueueMetrics(null);
        renderTickets();
      }
      status.textContent = errText(error);
    }
  }

  function renderTickets() {
    var list = $("#ticketList"), focused = document.activeElement.dataset.ticketId, supervisor = state.role === "superadmin";
    $$("#ticketFilters button").forEach(function (button) {
      button.hidden = (button.dataset.queue === "all" && !supervisor) || (button.dataset.queue === "mine" && supervisor);
      button.setAttribute("aria-pressed", button.dataset.queue === state.ticketFilter);
    });
    var recent = Date.now() - 7 * 86400000;
    var tickets = state.tickets.filter(function (item) {
      if (state.ticketFilter === "unassigned") return item.status === "new" && !item.owner_id;
      if (state.ticketFilter === "mine") return item.owner_id === state.staffIdentity.id && item.status !== "resolved" && item.status !== "closed";
      if (state.ticketFilter === "resolved") return item.status === "resolved" && Date.parse(item.updated_at) >= recent;
      return true;
    });
    if (state.ticketFilter === "unassigned") tickets.reverse();
    var buttons = tickets.map(function (ticket) {
      var button = el("button", "ticket");
      button.type = "button";
      button.dataset.ticketId = ticket.id;
      button.setAttribute("aria-pressed", ticket.id === state.ticketId);
      var headline = el("bdi", "ticket-question", ticket.question.slice(0, 120));
      var meta = el("span", "ticket-meta");
      meta.append(el("span", "state-tag " + ticket.status, t("status_" + ticket.status)), el("span", null, t("ticket_" + ticket.channel)),
        ticketTime(ticket.created_at));
      button.append(headline, meta, el("bdi", "hint", ticket.owner || t("unassigned")));
      button.onclick = function () { openTicket(ticket.id, true); };
      return button;
    });
    list.replaceChildren(...(buttons.length ? buttons : [el("p", "hint", t("ticket_empty_view"))]));
    var previousFocus = buttons.find(function (button) { return button.dataset.ticketId === focused; });
    if (previousFocus) previousFocus.focus({ preventScroll: true });
  }

  async function openTicket(id, moveFocus) {
    state.ticketId = id;
    $$("#ticketList [data-ticket-id]").forEach(function (button) { button.setAttribute("aria-pressed", button.dataset.ticketId === id); });
    var request = state.ticketDetailRequest = (state.ticketDetailRequest || 0) + 1;
    try {
      var result = await api(ticketPath(id) + "/workspace");
      if (state.ticketId === id && request === state.ticketDetailRequest) renderTicketDetail(result, moveFocus);
    } catch (error) {
      if (state.ticketId === id && request === state.ticketDetailRequest) {
        $("#ticketDetail").textContent = error.status === 404 ? t("ticket_unavailable") : errText(error);
      }
    }
  }

  function renderTicketDetail(result, moveFocus) {
    var ticket = result.ticket, box = $("#ticketDetail"), supervisor = state.role === "superadmin";
    var active = ["in_progress", "waiting"].includes(ticket.status);
    var canUpdate = active && (supervisor || ticket.owner_id === state.staffIdentity.id);
    var heading = el("h4", "ticket-id", ticket.id);
    heading.dir = "ltr";
    heading.tabIndex = -1;
    var summary = el("p", "ticket-summary", ticket.summary);
    summary.dir = "auto";
    var facts = el("dl", "ticket-facts");
    [["th_status", t("status_" + ticket.status)], ["ticket_channel", t("ticket_" + ticket.channel)],
     ["ticket_language", t(ticket.lang)], ["ticket_reason", t("ticket_reason_" + ticket.reason)],
     [ticket.owner_id || !ticket.owner ? "ticket_owner" : "ticket_legacy_owner", ticket.owner || t("unassigned")]]
      .forEach(function ([label, value]) {
        var fact = el("div");
        fact.append(el("dt", null, t(label)), el("dd", null, value));
        facts.appendChild(fact);
      });
    var actions = el("div", "actions ticket-actions"), workflow = el("div", "ticket-workflow"), feedback = el("p", "hint");
    feedback.setAttribute("role", "status");
    function button(label, handler, primary) {
      var control = el("button", primary ? "send" : "ghost", t(label));
      control.type = "button";
      control.onclick = function () { handler(control); };
      return control;
    }
    async function edit(change) {
      if (workflow.inert) return;
      workflow.inert = true;
      feedback.textContent = "";
      try {
        var revised = await api(ticketPath(ticket.id) + "/workspace", { method: "PATCH",
          headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...change, version: ticket.version }) });
        if (change.action === "claim") state.ticketFilter = "mine";
        if (!supervisor && change.action === "resolve") state.ticketFilter = "resolved";
        if (state.ticketId === ticket.id) { renderTicketDetail(revised, true); toast(t("ticket_saved")); }
        loadTickets(false);
      } catch (error) {
        if (error.status === 409 || error.status === 404) {
          toast(t(error.status === 409 ? "ticket_changed" : "ticket_unavailable"));
          loadTickets(true);
        } else if (error.data?.detail?.error === "ticket_note_required") {
          feedback.textContent = t("ticket_resolution_required");
        } else feedback.textContent = errText(error);
      } finally { workflow.inert = false; }
    }
    actions.append(button("copy", function () { copy(ticket.summary); }), button("download", async function () {
      try {
        var response = await fetch(ticketPath(ticket.id) + "/download", { headers: { "X-Role-Token": state.token } });
        if (!response.ok) throw new Error();
        var url = URL.createObjectURL(await response.blob()), link = el("a");
        link.href = url;
        link.download = ticket.id + ".txt";
        link.click();
        setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
      } catch (error) { feedback.textContent = t("error"); }
    }));
    if (!supervisor && ticket.status === "new") workflow.appendChild(button("ticket_claim", function () { edit({ action: "claim" }); }, true));
    if (supervisor && (active || ticket.status === "new")) {
      var assignee = el("select"), ownerLabel = el("label", null, t("ticket_owner"));
      assignee.name = "assignee";
      assignee.add(new Option(t("unassigned"), ""));
      (state.ticketQueue.agents || []).forEach(function (agent) { assignee.add(new Option(agent.name, agent.id)); });
      assignee.value = ticket.owner_id || "";
      ownerLabel.appendChild(assignee);
      var assignment = el("div", "ticket-control-row");
      assignment.append(ownerLabel, button("ticket_assign", function () { edit({ action: "assign", assignee: assignee.value || null }); }, true));
      workflow.appendChild(assignment);
    }
    if (supervisor && ["resolved", "closed"].includes(ticket.status)) workflow.appendChild(button("ticket_reopen", function () { edit({ action: "reopen" }); }));
    if (canUpdate) {
      var note = el("textarea"), label = el("label", null, t("ticket_note")), controls = el("div", "actions");
      note.name = "note";
      note.maxLength = 2000;
      note.rows = 3;
      note.dir = "auto";
      label.appendChild(note);
      function noteAction(action) {
        if (!note.value.trim()) { feedback.textContent = t(action === "resolve" ? "ticket_resolution_required" : "ticket_note"); note.focus(); return; }
        edit({ action: action, note: note.value.trim() });
      }
      controls.append(button("ticket_add_note", function () { noteAction("note"); }), button("ticket_resolve", function () { noteAction("resolve"); }, true));
      if (ticket.status === "waiting") controls.appendChild(button("ticket_resume", function () { edit({ action: "resume" }); }));
      else if (state.ticketQueue.followup_available) controls.appendChild(button("ticket_wait", function () { edit({ action: "wait" }); }));
      var gap = el("select"), gapLabel = el("label", null, t("ticket_flag")), gapRow = el("div", "ticket-control-row");
      GAP_CATEGORIES.forEach(function (category) { gap.add(new Option(t(category), category)); });
      gapLabel.appendChild(gap);
      gapRow.append(gapLabel, button("ticket_flag", function () { edit({ action: "flag", category: gap.value }); }));
      workflow.append(label, controls, gapRow);
    }
    var events = el("ol", "activity ticket-history");
    [...result.activity].reverse().forEach(function (event) {
      var item = el("li"), action = event.action === "created" ? "ticket_created" : "ticket_" + event.action;
      item.append(el("strong", null, I18N[state.ui][action] || t("status_" + event.status)), ticketTime(event.changed_at));
      if (event.actor || event.owner) item.appendChild(el("bdi", null, [event.actor, event.owner].filter(Boolean).join(" · ")));
      if (event.note) item.appendChild(el("p", "ticket-summary", event.action === "flag" ? t(event.note) : event.note));
      events.appendChild(item);
    });
    box.replaceChildren(heading, facts, summary, actions, workflow, feedback, el("h3", null, t("ticket_activity")), events);
    if (moveFocus) heading.focus();
  }

  async function loadKnowledgeGaps() {
    try {
      var result = await api("/api/support/knowledge-gaps"), list = $("#knowledgeGapCounts");
      list.replaceChildren(...result.categories.map(function (item) { return el("li", null, t(item.category) + " · " + item.count); }));
      if (!result.categories.length) list.appendChild(el("li", null, t("no_knowledge_gaps")));
      $("#knowledgeGaps").hidden = false;
    } catch (error) { $("#knowledgeGaps").hidden = true; }
  }

  async function loadStaffAccounts() {
    var status = $("#accountStatus");
    try {
      var result = await api("/api/support/accounts"), list = $("#accountList");
      list.replaceChildren(...result.accounts.map(function (account) {
        var row = el("li"), disable = el("button", "ghost", t("staff_disable"));
        row.append(el("bdi", null, account.name), el("span", "hint", t("role_" + account.role)),
          el("span", "hint", t(account.active ? "staff_active" : "staff_disabled")));
        if (account.active && account.id !== state.staffIdentity.id) {
          disable.type = "button";
          disable.onclick = async function () {
            if (!window.confirm(t("staff_disable_confirm"))) return;
            disable.disabled = true;
            try { await post("/api/support/accounts/" + encodeURIComponent(account.id) + "/disable", {}); await loadStaffAccounts(); loadTickets(true); }
            catch (error) { status.textContent = errText(error); disable.disabled = false; }
          };
          row.appendChild(disable);
        }
        return row;
      }));
      status.textContent = "";
    } catch (error) { status.textContent = errText(error); }
  }

  async function createStaffAccount(event) {
    event.preventDefault();
    var form = event.currentTarget, submit = form.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
      var result = await post("/api/support/accounts", { name: form.elements.name.value.trim(), role: form.elements.role.value });
      form.reset();
      $("#staffCredentialValue").textContent = result.access_token;
      $("#staffCredential").showModal();
      loadStaffAccounts();
      loadTickets(true);
    } catch (error) { $("#accountStatus").textContent = errText(error); }
    finally { submit.disabled = false; }
  }

  function renderReceipt(receipt) {
    var status = $("#receiptDetails");
    if (!receipt.id) { status.textContent = t("receipt_invalid"); return; }
    status.replaceChildren(el("bdi", "receipt-reference", receipt.id), el("span", "state-tag " + receipt.status, t("status_" + receipt.status)),
      ticketTime(receipt.updated_at || receipt.created_at), el("p", null, t("receipt_private")), el("p", "hint", t("receipt_channels")));
  }

  async function loadReceipt() {
    var params = new URLSearchParams(location.hash.slice(1));
    var id = params.get("id"), receipt = params.get("receipt");
    if (!id || !receipt) { state.receiptInfo = {}; renderReceipt(state.receiptInfo); return; }
    $("#receiptDetails").textContent = t("ticket_loading");
    try { state.receiptInfo = await api(ticketPath(id) + "/receipt", { headers: { "X-Ticket-Receipt": receipt }, cache: "no-store" }); }
    catch (error) { state.receiptInfo = {}; }
    renderReceipt(state.receiptInfo);
  }

  /* ---------- init ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    var staffPath = $(".staff-link").pathname;
    $$(".source-fields").forEach(function (fields) { fields.append($("#sourceFields").content.cloneNode(true)); });
    $("#kbForm").elements.effective_date.required = true;
    state.embed = /[?&]embed=1/.test(location.search);
    if (state.embed) document.body.classList.add("embed");
    $("#composer").addEventListener("submit", submit);
    $$("#langSeg button").forEach(function (b) { b.onclick = function () { state.ui = b.dataset.ui; store("tax02.lang", state.ui); applyUi(); track("lang_switch", state.ui); }; });
    $$("#tabs button").forEach(function (b) {
      b.onclick = function () {
        showTab(b.dataset.tab);
        if (state.role === "superadmin") return;
        if (b.closest("#staffTools")) {
          $("#staffTools").open = false;
          $("#staffTools summary").focus();
        } else $("#staffTools").open = false;
      };
    });
    $("#tokenForm").addEventListener("submit", submitToken);
    $("#signOut").onclick = function () { store(SS_ROLE, null, true); store(SS_TOKEN, null, true); location.replace(staffPath + location.search); };
    $("#attachBtn").onclick = function () { $("#fileInput").click(); };
    $("#audioBtn").onclick = function () {
      if (!asrReady()) { toast(t("audio_upload_disabled")); return; }
      $("#audioInput").click();
    };
    function resetSourcePage() { state.sourcePage = 1; renderKb(); }
    $("#kbFilter").onchange = resetSourcePage;
    $("#kbType").onchange = resetSourcePage;
    $("#kbSearch").addEventListener("input", resetSourcePage);
    function changeSourcePage(delta) {
      state.sourcePage += delta;
      renderKb();
      $(".source-list-toolbar").scrollIntoView({ block: "nearest" });
    }
    $("#kbPrev").onclick = function () { changeSourcePage(-1); };
    $("#kbNext").onclick = function () { changeSourcePage(1); };
    $$("[data-inventory-filter]").forEach(function (button) {
      button.onclick = function () {
        var active = button.getAttribute("aria-pressed") === "true";
        var filter = button.dataset.inventoryFilter;
        resetKbFilters();
        if (!active) {
          $("#kbFilter").value = "indexed";
          $("#kbType").value = filter === "indexed" ? "all" : filter;
        }
        renderKb();
      };
    });
    $("#kbReviewQueue").onclick = function () {
      var filter = $("#kbFilter");
      var openQueue = filter.value !== "review";
      resetKbFilters();
      if (openQueue) filter.value = "review";
      renderKb();
    };
    $("#kbClear").onclick = function () { resetKbFilters(); renderKb(); $("#kbSearch").focus(); };
    $("#kbRetry").onclick = loadKb;
    $("#addSource").onclick = function () { openAddSource(null); };
    $$("[data-source-mode]").forEach(function (button) { button.onclick = function () { selectSourceMode(button.dataset.sourceMode); }; });
    $$("#addSourceDialog, #sourceDialog").forEach(function (dialog) {
      dialog.querySelector(".source-close").onclick = function () { dialog.close(); };
      dialog.addEventListener("cancel", function (event) { if (dialog.dataset.busy === "true") event.preventDefault(); });
    });
    $("#sourceDialog").addEventListener("close", function () {
      var row = $$("#kbList li").find(function (item) { return item.dataset.id === state.sourceId; });
      (row ? row.querySelector(".source-open") : $("#kbReviewQueue")).focus({ preventScroll: true });
      state.sourceId = null;
      state.passageRequest += 1;
    });
    $("#indexedPassages").addEventListener("toggle", function () {
      if (state.passageLoad === "idle" || state.passageLoad === "error") loadPassages();
    });
    $("#passageLanguage").onchange = function () { state.passagePage = 1; loadPassages(); };
    $("#passagePrev").onclick = function () { state.passagePage -= 1; loadPassages(); };
    $("#passageNext").onclick = function () { state.passagePage += 1; loadPassages(); };
    $("#passageRetry").onclick = loadPassages;
    $("#sourceEditForm").addEventListener("submit", submitSourceEdit);
    $("#suggestSourceMetadata").onclick = suggestSourceMetadata;
    $("#draftRetrievalForm").addEventListener("submit", testDraftRetrieval);
    $("#addSourceDialog").addEventListener("input", function (event) {
      if (["file", "url"].includes(event.target.name)) clearSourceDuplicates();
    });
    $("#sourceEditCancel").onclick = function () {
      var entry = state.sources.find(function (item) { return item.id === state.sourceId; });
      if (!entry) { $("#sourceDialog").close(); return; }
      sourceFeedback($("#sourceMsg"), "");
      showSourceOverview(entry);
      ($("#sourceEdit") || $("#sourceTitle")).focus();
    };
    $("#newChat").onclick = newChat;
    window.addEventListener("storage", function (event) {
      if (!activeChat || event.key !== chatStorageKey || !event.newValue) return;
      var available = new Set(savedChats(event.newValue).items.map(function (item) { return item.session; }));
      var removed = new Set(savedChats(event.oldValue).items.filter(function (item) {
        return !available.has(item.session);
      }).map(function (item) { return item.session; }));
      chats.slice().forEach(function (chat) { if (removed.has(chat.session)) removeChat(chat, chat.session); });
    });
    $("#chatHistoryButton").onclick = function () {
      if (activeChat.historyError === "unavailable") newChat();
      else loadChatHistory(activeChat);
    };
    $("#answerFeedbackQueue").ontoggle = loadAnswerFeedbackQueue;
    $("#feedbackQueueFilter").onchange = function () { feedbackOffset = 0; loadAnswerFeedbackQueue(); };
    $("#feedbackQueueRefresh").onclick = loadAnswerFeedbackQueue;
    $("#feedbackQueuePrev").onclick = function () { feedbackOffset = Math.max(0, feedbackOffset - 25); loadAnswerFeedbackQueue(); };
    $("#feedbackQueueNext").onclick = function () { feedbackOffset += 25; loadAnswerFeedbackQueue(); };
    $("#callBtn").onclick = function () {
      if (call.on) { $("#callMute").focus(); return; }
      $("#inputOptions").open = false;
      var chat = activeChat;
      if (state.health) startCall();
      else loadHealth().then(function () { if (chat === activeChat) startCall(); });
    };
    $("#endCallBtn").onclick = endCall;
    window.addEventListener("pagehide", endCall);
    $("#callMute").onclick = function () { setMicMuted(!call.muted); };
    $("#callInterrupt").onclick = interruptCall;
    $("#callAutoInterrupt").onchange = function () { if (call.playing) startBargeIn(); };
    $("#callLang").onchange = function () {
      if (!call.recognition) return;
      discardCallCapture();
      afterSpeaking();
    };
    $("#pttToggle").onchange = function () {
      var on = $("#pttToggle").checked;
      $("#pttBtn").hidden = !on;
      if (!call.on) return;
      if (call.mode === "browser") { discardCallCapture(); afterSpeaking(); return; }
      stopUtterance();
      if (!on) afterSpeaking(); else setPhase("ptt");
    };
    ["pointerdown"].forEach(function (ev) { $("#pttBtn").addEventListener(ev, pttDown); });
    ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) { $("#pttBtn").addEventListener(ev, pttUp); });
    $("#pttBtn").addEventListener("keydown", function (event) { if (!event.repeat && [" ", "Enter"].includes(event.key)) pttDown(event); });
    $("#pttBtn").addEventListener("keyup", function (event) { if ([" ", "Enter"].includes(event.key)) pttUp(event); });
    $("#upForm").addEventListener("submit", submitNewSource);
    $("#upFile").addEventListener("change", showSourceFileName);
    $("#urlForm").addEventListener("submit", submitNewSource);
    $$("#periodSeg button").forEach(function (b) { b.onclick = function () { state.period = b.dataset.period; loadStats(); }; });
    $("#refreshStats").onclick = loadStats;
    $("#refreshTickets").onclick = function () { loadTickets(true); };
    $("#refreshReceipt").onclick = loadReceipt;
    $("#ticketAccounts").ontoggle = function () { if (this.open) loadStaffAccounts(); };
    $("#staffAccountForm").onsubmit = createStaffAccount;
    $("#copyStaffCredential").onclick = function () { copy($("#staffCredentialValue").textContent); };
    $("#staffCredential").onclose = function () { $("#staffCredentialValue").textContent = ""; };
    $$("#ticketFilters button").forEach(function (button) {
      button.onclick = function () { state.ticketFilter = button.dataset.queue; renderTickets(); };
    });
    setInterval(function () { if (state.activeTab === "tickets" && !document.hidden) loadTickets(false); }, 15000);
    $$("[data-workspace-tab]").forEach(function (button) {
      button.onclick = function () {
        showTab(button.dataset.workspaceTab);
        $("#tabs button.active").focus();
      };
    });
    $("#micBtn").onclick = mic;
    $("#audioInput").onchange = function (e) { var f = e.target.files[0]; if (f) sendAudio(f, f.name, activeChat); e.target.value = ""; };
    $("#fileInput").onchange = function (e) { var f = e.target.files[0]; if (f) { activeChat.file = f; showChatFile(); } };
    $("#refreshAnalytics").onclick = loadAnalytics;
    $("#kbForm").addEventListener("submit", submitNewSource);
    $("#embedSnippet").textContent = '<script src="' + location.origin + '/embed.js" defer></' + 'script>';
    var requestedRole = Object.keys(STAFF_WORKSPACES).find(function (role) {
      return STAFF_WORKSPACES[role].path === location.pathname;
    });
    state.receipt = location.pathname === "/ticket-status";
    state.staff = !state.embed && (location.pathname === staffPath || !!requestedRole);
    var storedLanguage = recall("tax02.lang");
    var queryLanguage = new URLSearchParams(location.search).get("lang");
    state.ui = ["ar", "en"].includes(queryLanguage) ? queryLanguage : storedLanguage === "en" ? "en" : "ar";
    if (state.receipt) {
      $("#ticketReceipt").hidden = false;
      $("#callBtn").hidden = true;
      showTab(null, true);
    } else if (state.staff) {
      if (requestedRole) $("#staffRole").value = requestedRole;
      showStaffSignIn();
    }
    if (state.embed) $(".staff-link").hidden = true;
    applyUi();
    if (state.receipt) { loadReceipt(); return; }
    if (!state.staff) {
      initChats();
      loadHealth();
      track("page_view", state.embed ? "embed" : "home");
      return;
    }
    fetch("/api/roles").then(function (response) { return response.json(); }).then(function (roles) {
      state.devMode = !!roles.dev_mode;
      showStaffSignIn();
      var role = recall(SS_ROLE, true), token = recall(SS_TOKEN, true) || (state.devMode ? "demo:" + role : "");
      if (!["admin", "superadmin", "support"].includes(role)) return;
      if (requestedRole && requestedRole !== role) return;
      if (token) return checkStaff(role, token).then(function (staff) { if (staff) enterWorkspace(role, token, staff); });
    }).catch(function () { $("#tokenMsg").textContent = t("error"); });
  });
})();
