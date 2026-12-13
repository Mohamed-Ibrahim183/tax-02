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
      asr_fallback: "Server Whisper unavailable — using the browser's speech recognition.", asr_failed: "Could not transcribe the audio",
      mic_denied: "Microphone permission denied.", ocr_used: "Text extracted with OCR",
      role_title: "Choose how you want to use the assistant", role_sub: "You can switch role at any time from the top bar.",
      role_customer: "Customer", role_customer_d: "Ask questions and chat with the AI assistant", role_default: "Default",
      role_admin: "Admin", role_admin_d: "Upload files and links into the knowledge base",
      role_superadmin: "Super Admin", role_superadmin_d: "Usage statistics and navigation trends",
      token_label: "Access token", continue: "Continue", token_bad: "Invalid token for this role.", switch_role: "Switch role",
      dev_note: "Dev mode: ADMIN_TOKEN / SUPERADMIN_TOKEN are not set, so every role is open.",
      dev_banner: "⚠ Dev mode — admin and super-admin areas are open because ADMIN_TOKEN / SUPERADMIN_TOKEN are not set.",
      tab_stats: "Statistics", ai_new: "New conversation",
      llm_on: "LLM", llm_off: "Deterministic (no LLM)", answered_by: "Answered by", llm_fallback: "Fallback: template answer from the sources — the LLM was unavailable",
      call_start: "📞 Start voice call", call_end: "End call", call_idle: "", call_connecting: "Connecting…", call_listening: "Listening… speak now",
      call_hearing: "Hearing you…", call_thinking: "Thinking…", call_speaking: "Speaking…", call_ptt: "Push-to-talk", call_hold: "Hold to talk",
      call_lang: "Speech language", call_lang_ui: "Interface language", call_lang_auto: "Auto-detect", call_first_audio: "first audio after",
      call_ws_failed: "Live streaming is unavailable on this server (WebSocket) — using turn-by-turn voice mode instead.", call_http_error: "Voice call error",
      call_unsupported: "Voice calls need a browser with microphone, MediaRecorder and WebSocket support, on localhost or https.", call_closed: "Voice call ended.",
      ingest_title: "Upload files & links to the knowledge base", ingest_hint: "PDF (text or scanned), images, .txt, .docx or a web page / PDF link. Text is extracted (OCR when needed), split into passages and embedded into the vector index immediately.",
      up_file: "File", up_title: "Title (optional)", up_btn: "Upload & ingest", url_label: "Link (http/https)", url_btn: "Fetch & ingest",
      src_title: "Admin-added sources", th_kind: "Type", th_method: "Extraction", th_chars: "Chars", th_chunks: "Passages", th_status: "Status",
      ingesting: "Extracting and indexing…", ingested: "Indexed ✓", k_upload: "file", k_url: "link", no_sources: "No admin-added sources yet.",
      stats_title: "Usage statistics", p_day: "Day", p_week: "Week", p_month: "Month", p_year: "Year", st_series: "Questions over time",
      st_channel: "Customer Q&A vs Chat with AI", st_nav: "Navigation trends (page / tab views)", st_roles: "Role switches",
      qa: "Q&A", ai_chat: "AI chat", kpi_questions: "Questions", kpi_views: "Page / tab views", none_yet: "No data for this period yet.",
      forbidden: "Not allowed for your role — switch role and enter a valid token."
    },
    ar: {
      app_title: "يوسر", logo_text: "يوسر", bot_name: "يوسر", slogan: "الضرائب أصبحت أسهل", app_sub: "الضرائب أصبحت أسهل · هاكاثون إيمباكت ITIDA 2026 · المسار TAX-02 · بيانات نموذجية للتجربة",
      mode_external: "ممول / مستثمر", mode_internal: "مساعد موظفي المصلحة", tab_chat: "المساعد", tab_admin: "لوحة الإدارة",
      tab_tickets: "تذاكر التحويل ", starter_title: "أسئلة للبدء", send: "إرسال", ph_input: "اسأل عن أي تيسير ضريبي…",
      deadlines_title: "مواعيد انتهاء التيسيرات", embed_title: "تضمين المساعد في موقعك", analytics_title: "لوحة تحليلات الأسئلة الشائعة",
      top_topics: "أكثر المواضيع", top_questions: "أكثر الأسئلة", refresh: "تحديث", hotadd_title: "إضافة قرار / دليل جديد (فورًا دون إعادة بناء)",
      hotadd_hint: "تصبح الإضافة قابلة للبحث فورًا. أدخل العنوان وملخصًا أو تفاصيل بلغة واحدة على الأقل.",
      hotadd_btn: "إضافة إلى قاعدة المعرفة", kb_title: "قاعدة المعرفة", th_title: "العنوان", th_cat: "التصنيف", th_eff: "السريان", th_exp: "الانتهاء",
      tickets_title: "تذاكر التحويل لموظف", handoff_title: "ملخص التحويل", pick_ticket: "اختر تذكرة.",
      hint_external: "الوضع الخارجي: إجابات ودية على مدار الساعة للممولين والمستثمرين.",
      hint_internal: "الوضع الداخلي: ملخص منظم للقرار وبنود الأهلية ونص مقترح لموظفي خدمات المستثمرين.",
      welcome: "مرحبًا، أنا **يوسر** — الضرائب أصبحت أسهل! اسألني عن حزم التيسيرات الضريبية المصرية بالعربية (حتى بالعامية) أو بالإنجليزية. أجيب فقط من قاعدة المعرفة مع ذكر المصدر.",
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
      asr_fallback: "خدمة Whisper على الخادم غير متاحة — سيتم استخدام التعرف الصوتي في المتصفح.", asr_failed: "تعذر تحويل الصوت إلى نص",
      mic_denied: "تم رفض إذن الميكروفون.", ocr_used: "تم استخراج النص بالتعرف الضوئي (OCR)",
      role_title: "اختر طريقة استخدام المساعد", role_sub: "يمكنك تغيير الدور في أي وقت من الشريط العلوي.",
      role_customer: "عميل", role_customer_d: "اطرح أسئلتك وتحدث مع المساعد الذكي", role_default: "افتراضي",
      role_admin: "مسؤول", role_admin_d: "رفع الملفات وإضافة الروابط إلى قاعدة المعرفة",
      role_superadmin: "مسؤول أعلى", role_superadmin_d: "إحصاءات الاستخدام واتجاهات التصفح",
      token_label: "رمز الدخول", continue: "متابعة", token_bad: "رمز غير صحيح لهذا الدور.", switch_role: "تغيير الدور",
      dev_note: "وضع التطوير: لم يتم ضبط ADMIN_TOKEN / SUPERADMIN_TOKEN، لذا كل الأدوار مفتوحة.",
      dev_banner: "⚠ وضع التطوير — لوحات المسؤول والمسؤول الأعلى مفتوحة لعدم ضبط ADMIN_TOKEN / SUPERADMIN_TOKEN.",
      tab_stats: "الإحصاءات", ai_new: "محادثة جديدة",
      llm_on: "نموذج لغوي", llm_off: "إجابات ثابتة (بدون نموذج لغوي)", answered_by: "أجاب النموذج", llm_fallback: "إجابة احتياطية ثابتة من المصادر — النموذج اللغوي غير متاح",
      call_start: "📞 بدء مكالمة صوتية", call_end: "إنهاء المكالمة", call_idle: "", call_connecting: "جارٍ الاتصال…", call_listening: "أستمع… تحدث الآن",
      call_hearing: "أسمعك…", call_thinking: "أفكر…", call_speaking: "أتحدث…", call_ptt: "اضغط للتحدث", call_hold: "اضغط مطولًا للتحدث",
      call_lang: "لغة الكلام", call_lang_ui: "لغة الواجهة", call_lang_auto: "اكتشاف تلقائي", call_first_audio: "أول صوت بعد",
      call_ws_failed: "البث المباشر غير متاح على الخادم (WebSocket) — تم التحويل إلى وضع الأدوار المتتابعة.", call_http_error: "خطأ في المكالمة الصوتية",
      call_unsupported: "المكالمات الصوتية تحتاج متصفحًا يدعم الميكروفون وMediaRecorder وWebSocket، على localhost أو https.", call_closed: "انتهت المكالمة الصوتية.",
      ingest_title: "رفع ملفات وروابط إلى قاعدة المعرفة", ingest_hint: "ملفات PDF (نصية أو ممسوحة) أو صور أو ‎.txt‎ أو ‎.docx‎ أو رابط صفحة / ملف PDF. يُستخرج النص (بالتعرف الضوئي عند الحاجة) ويُقسَّم إلى فقرات ويُضاف إلى الفهرس المتجهي فورًا.",
      up_file: "الملف", up_title: "العنوان (اختياري)", up_btn: "رفع وفهرسة", url_label: "الرابط (http/https)", url_btn: "جلب وفهرسة",
      src_title: "المصادر المضافة من المسؤول", th_kind: "النوع", th_method: "الاستخراج", th_chars: "الأحرف", th_chunks: "الفقرات", th_status: "الحالة",
      ingesting: "جارٍ الاستخراج والفهرسة…", ingested: "تمت الفهرسة ✓", k_upload: "ملف", k_url: "رابط", no_sources: "لا توجد مصادر مضافة بعد.",
      stats_title: "إحصاءات الاستخدام", p_day: "يوم", p_week: "أسبوع", p_month: "شهر", p_year: "سنة", st_series: "الأسئلة عبر الزمن",
      st_channel: "أسئلة العملاء مقابل المحادثة مع الذكاء الاصطناعي", st_nav: "اتجاهات التصفح (مشاهدات الصفحات والتبويبات)", st_roles: "تغيير الأدوار",
      qa: "سؤال وجواب", ai_chat: "محادثة ذكية", kpi_questions: "الأسئلة", kpi_views: "مشاهدات الصفحات", none_yet: "لا توجد بيانات لهذه الفترة بعد.",
      forbidden: "غير مسموح لدورك — غيّر الدور وأدخل رمزًا صحيحًا."
    }
  };
  var PRESETS = {
    en: ["What are the conditions of the simplified tax regime for small businesses under EGP 20 million?", "How can I settle a tax dispute for previous years?",
         "How do I get late-payment penalties waived?", "Can I amend my tax return without penalties?", "How does the clearing and offsetting system work?",
         "I just registered my informal business — what incentives apply?", "Is the early settlement window still open?", "What does Investor Services offer?"],
    ar: ["ما شروط النظام الضريبي المبسط للمشروعات الصغيرة التي يقل حجم أعمالها عن 20 مليون جنيه؟", "كيف أنهي نزاعًا ضريبيًا عن سنوات سابقة؟",
         "ازاي أتعفى من غرامات التأخير؟", "هل يمكنني تعديل الإقرار الضريبي دون غرامات؟", "إزاي أعمل مقاصة للرصيد الدائن؟",
         "سجلت نشاطي غير الرسمي حديثًا، ما المزايا المتاحة؟", "هل نافذة التسوية المبكرة ما زالت متاحة؟", "ما الخدمات التي تقدمها خدمات المستثمرين؟"]
  };
  var state = { ui: "ar", mode: "external", session: null, file: null, busy: false, lastDisclaimer: null, tickets: [], health: null,
    role: null, token: "", devMode: false, pendingRole: null, period: "week", embed: false };
  var LS_ROLE = "tax02.role", SS_TOKEN = "tax02.token";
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
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) { var e = new Error(j.detail || r.statusText); e.data = j; throw e; } return j; });
    });
  }
  function post(path, body) { return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }

  /* ---------- i18n / layout ---------- */
  function applyUi() {
    document.documentElement.lang = state.ui; document.documentElement.dir = state.ui === "ar" ? "rtl" : "ltr";
    $$("[data-i18n]").forEach(function (n) { var k = n.getAttribute("data-i18n"); var badge = n.querySelector(".badge"); if (badge) { n.firstChild.nodeValue = t(k); } else n.textContent = t(k); });
    $$("[data-i18n-ph]").forEach(function (n) { n.placeholder = t(n.getAttribute("data-i18n-ph")); });
    $$("#langSeg button").forEach(function (b) { b.classList.toggle("active", b.dataset.ui === state.ui); });
    $("#disclaimer").textContent = t("disclaimer");
    $("#modeHint").textContent = state.mode === "internal" ? t("hint_internal") : t("hint_external");
    renderPresets(); loadDeadlines(); if (!$("#messages").children.length) welcome();
    if ($("#tab-admin").classList.contains("active")) { loadAnalytics(); loadKb(); }
    renderTickets(); renderRoleChip(); renderLlmTag();
    if ($("#tab-stats").classList.contains("active")) loadStats();
  }
  function renderPresets() {
    var box = $("#presets"); box.innerHTML = "";
    PRESETS[state.ui].forEach(function (q) { var b = el("button", "preset", q); b.type = "button"; b.onclick = function () { ask(q); }; box.appendChild(b); });
  }
  function botMsg() { var m = el("div", "msg bot"); m.appendChild(el("div", "botname", "🟢 " + t("bot_name"))); return m; }
  function welcome() { var m = botMsg(); var b = el("div"); b.innerHTML = md(t("welcome")); m.appendChild(b); $("#messages").appendChild(m); }
  function setMode(mode) {
    state.mode = mode; $$("#modeSeg button").forEach(function (b) { b.classList.toggle("active", b.dataset.mode === mode); });
    $("#modeHint").textContent = mode === "internal" ? t("hint_internal") : t("hint_external");
  }
  function showTab(name, silent) {
    $$("#tabs button").forEach(function (b) { b.classList.toggle("active", b.dataset.tab === name); });
    $$(".tab").forEach(function (s) { s.classList.toggle("active", s.id === "tab-" + name); });
    if (name === "admin") { loadAnalytics(); loadKb(); loadHealth(); loadSources(); }
    if (name === "tickets") loadTickets();
    if (name === "stats") loadStats();
    if (!silent) track("tab_view", name);
  }

  /* ---------- roles (customer default · admin · superadmin) ---------- */
  function track(event, target) {
    try {
      fetch("/api/track", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ event: event, target: target, role: state.role || "customer", session_id: state.session || null }) }).catch(function () {});
    } catch (e) {}
  }
  function openRoleScreen() {
    var rs = $("#roleScreen"); rs.hidden = false; $("#tokenForm").hidden = true; $("#tokenMsg").textContent = ""; state.pendingRole = null;
    $$("#roleCards .rolecard").forEach(function (c) { c.classList.toggle("sel", c.dataset.role === (state.role || "customer")); });
    $$("#roleLangSeg button").forEach(function (b) { b.classList.toggle("active", b.dataset.ui === state.ui); });
    $("#roleDevNote").hidden = !state.devMode;
  }
  function pickRole(role) {
    $$("#roleCards .rolecard").forEach(function (c) { c.classList.toggle("sel", c.dataset.role === role); });
    if (role === "customer") { setRole("customer", ""); return; }
    if (state.devMode) { setRole(role, ""); return; }
    state.pendingRole = role; $("#tokenForm").hidden = false; $("#tokenMsg").textContent = ""; $("#tokenInput").value = ""; $("#tokenInput").focus();
  }
  function submitToken(ev) {
    ev.preventDefault();
    var role = state.pendingRole, tok = $("#tokenInput").value.trim(); if (!role) return;
    fetch("/api/auth/check?role=" + role, { headers: { "X-Role-Token": tok } }).then(function (r) {
      if (r.ok) setRole(role, tok); else $("#tokenMsg").textContent = "✗ " + t("token_bad");
    }).catch(function () { $("#tokenMsg").textContent = "✗ " + t("error"); });
  }
  function setRole(role, token) {
    var prev = state.role;
    state.role = role; state.token = token || "";
    store(LS_ROLE, role); store(SS_TOKEN, state.token || null, true);
    $("#roleScreen").hidden = true;
    applyRole(prev !== role);
    if (prev !== role) track("role_switch", role);
  }
  function applyRole(goHome) {
    var role = state.role || "customer";
    $$("#tabs button").forEach(function (b) { var ok = (b.dataset.roles || "").split(" ").indexOf(role) >= 0; b.hidden = !ok; });
    var active = $("#tabs button.active");
    if (goHome || !active || active.hidden) showTab(role === "superadmin" ? "stats" : (role === "admin" ? "admin" : "chat"), true);
    $("#devBanner").hidden = !(state.devMode && role !== "customer");
    document.body.dataset.role = role;
    renderRoleChip();
    if (isAdmin()) loadTickets(true);
  }
  function renderRoleChip() { var n = $("#roleName"); if (n) n.textContent = "👤 " + t("role_" + (state.role || "customer")); }
  function renderLlmTag() {
    var tag = $("#llmTag"); if (!tag) return; var h = state.health;
    var st = h && h.llm_status; var on = st && st.configured;
    tag.textContent = on ? "✨ " + t("llm_on") + ": " + st.provider + " · " + st.model : t("llm_off");
    tag.classList.toggle("on", !!on);
  }

  /* ---------- chat ---------- */
  function scrollDown() { var m = $("#messages"); m.scrollTop = m.scrollHeight; }
  function userBubble(text) { var m = el("div", "msg user", text); $("#messages").appendChild(m); scrollDown(); return m; }
  function ask(text) { $("#input").value = text; submit(); }
  function submit(ev) {
    if (ev) ev.preventDefault();
    if (state.busy) return;
    var text = $("#input").value.trim();
    if (!text && !state.file) return;
    state.busy = true; $("#sendBtn").disabled = true;
    var bubble = userBubble((text || "") + (state.file ? (text ? "  " : "") + "📎 " + state.file.name : ""));
    $("#input").value = "";
    var wait = el("div", "msg bot"); wait.innerHTML = '<span class="typing">' + esc(t("thinking")) + "</span>"; $("#messages").appendChild(wait); scrollDown();
    var req;
    if (state.file) {
      var fd = new FormData(); fd.append("file", state.file); fd.append("question", text); fd.append("mode", state.mode); fd.append("lang", "auto");
      if (state.session) fd.append("session_id", state.session);
      req = api("/api/chat/upload", { method: "POST", body: fd });
    } else req = post("/api/chat", { message: text, mode: state.mode, lang: "auto", session_id: state.session });
    state.file = null; $("#fileChip").hidden = true; $("#fileInput").value = "";
    req.then(function (r) {
      wait.remove();
      if (r.pii && r.pii.detected && r.masked_message) bubble.textContent = r.masked_message;  // never keep raw IDs on screen
      renderBot(r);
    }).catch(function (e) { wait.remove(); var m = el("div", "msg bot", t("error") + " (" + e.message + ")"); $("#messages").appendChild(m); })
      .then(function () { state.busy = false; $("#sendBtn").disabled = false; if (isAdmin()) loadTickets(true); });
  }

  function renderBot(r, box) {
    box = box || $("#messages");
    if (box.id === "messages") state.session = r.session_id || state.session;
    var msg = botMsg();
    if (r.expiry_warning) { var b = el("div", "banner " + (r.is_expired ? "expiry" : "soon")); b.textContent = (r.is_expired ? "⚠ " : "⏳ ") + r.expiry_warning; msg.appendChild(b); }
    var body = el("div"); body.innerHTML = md(stripWarning(r)); msg.appendChild(body);
    if (r.structured) msg.appendChild(structuredBlock(r.structured));
    if (r.citations && r.citations.length) {
      msg.appendChild(el("div", "hint", t("sources")));
      var pills = el("div", "pills");
      r.citations.forEach(function (c, i) {
        var linkable = /^https?:\/\//.test(c.source_url || "");
        var a = el(linkable ? "a" : "span", "pill" + (c.is_expired ? " expired" : ""), "[" + (i + 1) + "] 📄 " + shortRef(c.reference) + " · " + t("effective") + " " + (c.effective_date || t("see_official")) + (c.expiry_date ? " · " + t("expires") + " " + c.expiry_date : "") + (c.is_expired ? " · " + t("expired") : ""));
        if (linkable) { a.href = c.source_url; a.target = "_blank"; a.rel = "noopener"; } a.title = c.title; pills.appendChild(a);
      });
      msg.appendChild(pills);
    }
    if (r.escalate) msg.appendChild(escCard(r));
    if (r.follow_ups && r.follow_ups.length) {
      msg.appendChild(el("div", "hint", t("followups")));
      var chips = el("div", "chips");
      r.follow_ups.slice(0, 3).forEach(function (q) { var c = el("button", "chip", q); c.type = "button"; c.onclick = function () { ask(q); }; chips.appendChild(c); });
      msg.appendChild(chips);
    }
    if (r.attachment && r.attachment.extraction === "ocr") msg.appendChild(el("div", "hint", "🔍 " + t("ocr_used") + " — " + r.attachment.filename));
    if (r.llm_used) msg.appendChild(el("div", "modelnote", "✨ " + t("answered_by") + " " + (r.answered_by || r.model) + (r.llm_notice ? " — " + r.llm_notice : "")));
    else if (r.answered_by === "template-fallback") msg.appendChild(el("div", "modelnote fallback", "⚠ " + t("llm_fallback") + (r.llm_fallback_reason ? " (" + r.llm_fallback_reason + ")" : "")));
    box.appendChild(msg); box.scrollTop = box.scrollHeight;
    if (r.disclaimer) $("#disclaimer").textContent = r.disclaimer + "  ·  " + (r.sample_data_note || "");
    var pb = $("#piiBanner");
    if (r.pii && r.pii.detected) { pb.textContent = "🔒 " + (r.lang === "ar" ? r.pii.reminder_ar : r.pii.reminder_en); pb.hidden = false; } else pb.hidden = true;
    loadDeadlines();
  }
  function stripWarning(r) { var a = r.answer; if (r.expiry_warning && a.indexOf(r.expiry_warning) === 0) a = a.slice(r.expiry_warning.length).replace(/^\s+/, ""); return a; }
  function shortRef(s) { s = String(s || ""); var i = s.indexOf("—"); i = i < 0 ? s.indexOf(":") : i; s = i > 0 && s.length > 60 ? s.slice(i + 1).trim() : s; return s.length > 70 ? s.slice(0, 68) + "…" : s; }
  function structuredBlock(s) {
    var wrap = el("div");
    var d = el("div", "sect"); d.appendChild(el("h4", null, t("decree"))); d.appendChild(el("div", null, s.decree_summary)); wrap.appendChild(d);
    var eb = el("div", "sect"); eb.appendChild(el("h4", null, t("elig"))); var ul = el("ul"); (s.eligibility || []).forEach(function (x) { ul.appendChild(el("li", null, x)); }); eb.appendChild(ul); wrap.appendChild(eb);
    var sc = el("div", "sect"); sc.appendChild(el("h4", null, t("script"))); sc.appendChild(el("div", null, s.suggested_script));
    var act = el("div", "actions"); var cb = el("button", "ghost", "📋 " + t("copy")); cb.type = "button"; cb.onclick = function () { copy(s.suggested_script); }; act.appendChild(cb); sc.appendChild(act); wrap.appendChild(sc);
    return wrap;
  }
  function escCard(r) {
    if (r.ticket && !isAdmin()) {
      var c0 = el("div", "esc"); c0.appendChild(el("b", null, "🧑‍💼 " + t("esc_title") + " — " + t("ticket") + " " + r.ticket.id));
      c0.appendChild(el("pre", null, r.escalation_summary || ""));
      var a0 = el("div", "actions"); var cp0 = el("button", "ghost", "📋 " + t("copy")); cp0.type = "button"; cp0.onclick = function () { copy(r.escalation_summary); }; a0.appendChild(cp0);
      var dl0 = el("a", "ghost", "⬇ " + t("download")); dl0.href = "/api/escalations/" + r.ticket.id + "/download"; dl0.style.textDecoration = "none"; a0.appendChild(dl0);
      c0.appendChild(a0); return c0;
    }
    var c = el("div", "esc"); c.appendChild(el("b", null, "🧑‍💼 " + t("esc_title") + (r.ticket ? " — " + t("ticket") + " " + r.ticket.id : "")));
    c.appendChild(el("pre", null, r.escalation_summary || ""));
    var act = el("div", "actions");
    var cp = el("button", "ghost", "📋 " + t("copy")); cp.type = "button"; cp.onclick = function () { copy(r.escalation_summary); }; act.appendChild(cp);
    if (r.ticket && isAdmin()) {
      var dl = el("a", "ghost", "⬇ " + t("download")); dl.href = "/api/escalations/" + r.ticket.id + "/download"; dl.style.textDecoration = "none"; act.appendChild(dl);
      var crm = el("button", "ghost", "🔗 " + t("crm")); crm.type = "button";
      crm.onclick = function () { api("/api/escalations/" + r.ticket.id + "/handoff", { method: "POST" }).then(function (x) { toast(x.crm.crm_reference); crm.disabled = true; loadTickets(true); }); };
      act.appendChild(crm);
    }
    c.appendChild(act); return c;
  }


  /* ---------- real-time voice call: mic -> WebSocket /api/voice/ws (streamed audio) -> Groq Whisper -> RAG + LLM
     (streamed tokens) -> sentence-by-sentence TTS (server WAV, or browser speechSynthesis) -> next turn ---------- */
  var call = { on: false, ws: null, stream: null, ctx: null, analyser: null, rec: null, vad: null, phase: "idle",
    mode: "ws", opened: false, chunks: [], queue: [], playing: false, turnEnded: true, botMsg: null, botText: "", heard: false, t0: 0, cur: null, lastMs: null };
  window.__voiceEvents = [];  // playback / transcript log (used by the end-to-end browser test)
  function vlog(type, extra) { var e = { type: type, t: Math.round(performance.now()) }; for (var k in extra || {}) e[k] = extra[k]; window.__voiceEvents.push(e); }
  function callLang() { var v = $("#callLang").value; return v === "ui" ? state.ui : v; }
  function setPhase(p) {
    call.phase = p; var panel = $("#callPanel"); panel.dataset.phase = p;
    $("#callStatus").textContent = t("call_" + p);
  }
  function pickMime() {
    if (!window.MediaRecorder) return "";
    return ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].filter(function (m) { return MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(m); })[0] || "";
  }
  function startCall() {
    if (call.on) return;
    if (!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.WebSocket && window.MediaRecorder)) { toast(t("call_unsupported")); return; }
    call.on = true; call.mode = "ws"; call.opened = false; call.chunks = [];
    if (state.health && state.health.voice_call && state.health.voice_call.websocket_supported === false) call.mode = "http";
    $("#callBtn").classList.add("on"); $("#callBtn").textContent = t("call_end");
    $("#callPanel").hidden = false; setPhase("connecting"); $("#callStats").textContent = "";
    var AC = window.AudioContext || window.webkitAudioContext;
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }).then(function (stream) {
      if (!call.on) { stream.getTracks().forEach(function (tr) { tr.stop(); }); return; }
      call.stream = stream;
      if (AC) { call.ctx = new AC(); var src = call.ctx.createMediaStreamSource(stream); call.analyser = call.ctx.createAnalyser(); call.analyser.fftSize = 1024; src.connect(call.analyser); }
      track("chat_mode", "voice_call");
      if (call.mode === "http") { vlog("http_mode"); toast(t("call_ws_failed")); listen(); return; }
      var ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/api/voice/ws");
      call.ws = ws;
      ws.onopen = function () { vlog("ws_open"); };
      ws.onmessage = function (ev) { var m; try { m = JSON.parse(ev.data); } catch (e) { return; } if (m.type === "ready") call.opened = true; onVoiceMsg(m); };
      ws.onclose = function (ev) {
        vlog("ws_close", { code: ev && ev.code, opened: call.opened });
        if (call.ws !== ws || !call.on) return;
        // never end the call because the socket dropped: continue turn-by-turn over HTTP and say why
        call.ws = null; call.mode = "http"; vlog("http_mode"); toast(t("call_ws_failed"));
        stopVad();
        try { if (call.rec && call.rec.state !== "inactive") { call.rec.onstop = null; call.rec.stop(); } } catch (e) {}
        call.rec = null; call.playing = call.playing && !!call.cur; call.turnEnded = true;
        if (!call.playing && !call.queue.length) listen();
      };
      ws.onerror = function () { vlog("ws_error"); };
    }).catch(function () { toast(t("mic_denied")); endCall(); });
  }
  function endCall() {
    if (!call.on) return;
    call.on = false; stopVad();
    try { if (call.rec && call.rec.state !== "inactive") { call.rec.onstop = null; call.rec.stop(); } } catch (e) {}
    call.rec = null;
    if (call.stream) call.stream.getTracks().forEach(function (tr) { tr.stop(); });
    call.stream = null;
    try { if (call.ws) call.ws.close(); } catch (e) {}
    call.ws = null;
    try { if (call.ctx) call.ctx.close(); } catch (e) {}
    call.ctx = null; call.queue = []; call.playing = false;
    if (call.cur && call.cur.pause) call.cur.pause();
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    $("#callBtn").classList.remove("on"); $("#callBtn").textContent = t("call_start");
    $("#callPanel").hidden = true; setPhase("idle"); toast(t("call_closed")); vlog("call_end");
  }
  function sendJson(o) { if (call.ws && call.ws.readyState === 1) call.ws.send(JSON.stringify(o)); }
  function listen() {
    if (!call.on || !call.stream) return;
    var mime = pickMime();
    var rec = mime ? new MediaRecorder(call.stream, { mimeType: mime }) : new MediaRecorder(call.stream);
    call.rec = rec; call.heard = false;
    call.chunks = [];
    if (call.mode === "ws") sendJson({ type: "start", lang: callLang(), mode: state.mode, session_id: state.session, mime: rec.mimeType || mime || "audio/webm" });
    rec.ondataavailable = function (e) {
      if (!(e.data && e.data.size)) return;
      if (call.mode === "ws" && call.ws && call.ws.readyState === 1) call.ws.send(e.data); else call.chunks.push(e.data);
    };
    rec.onstop = function () {
      if (!call.on) return;
      if (!call.heard && !$("#pttToggle").checked) { listen(); return; }  // silence only: start a fresh utterance
      call.t0 = performance.now(); vlog("utterance_end");
      setPhase("thinking");
      if (call.mode === "ws" && call.ws && call.ws.readyState === 1) setTimeout(function () { sendJson({ type: "end" }); }, 30);  // after the last chunk
      else httpTurn(new Blob(call.chunks, { type: rec.mimeType || mime || "audio/webm" }), rec.mimeType || mime || "audio/webm");
    };
    rec.start(250);  // stream 250 ms chunks while the user speaks
    setPhase("listening"); vlog("listening");
    if (!$("#pttToggle").checked) startVad();
  }
  function httpTurn(blob, type) {
    var ext = type.indexOf("ogg") >= 0 ? "ogg" : (type.indexOf("mp4") >= 0 ? "m4a" : "webm");
    var fd = new FormData(); fd.append("file", blob, "turn." + ext); fd.append("lang", callLang()); fd.append("mode", state.mode);
    if (state.session) fd.append("session_id", state.session);
    api("/api/voice/turn", { method: "POST", body: fd }).then(function (r) {
      if (!call.on) return;
      if (r.no_speech) { vlog("no_speech"); call.turnEnded = true; afterSpeaking(); return; }
      onVoiceMsg({ type: "transcript", text: r.transcript.text, language: r.transcript.language, model: r.transcript.model, pii: r.transcript.pii });
      onVoiceMsg({ type: "answer", response: r.response });
      (r.items || []).forEach(function (it) { onVoiceMsg(it); });
      onVoiceMsg({ type: "turn_end", timings: {} });
    }).catch(function (e) {
      var d = e.data && e.data.detail; var msg = typeof d === "string" ? d : (d && d.message) || e.message;
      vlog("error", { message: msg }); toast(t("call_http_error") + ": " + msg); call.turnEnded = true; afterSpeaking();
    });
  }
  function stopUtterance() { stopVad(); if (call.rec && call.rec.state === "recording") call.rec.stop(); }
  function stopVad() { if (call.vad) clearInterval(call.vad); call.vad = null; }
  function startVad() {
    stopVad();
    if (!call.analyser) return;
    var buf = new Float32Array(call.analyser.fftSize), began = performance.now(), last = 0, floor = 0.004, speechMs = 0;
    call.vad = setInterval(function () {
      call.analyser.getFloatTimeDomainData(buf);
      var sum = 0; for (var i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
      var rms = Math.sqrt(sum / buf.length), now = performance.now();
      var thr = Math.min(0.03, Math.max(0.01, floor * 3));  // adaptive, but never deaf to normal speech
      if (rms < thr) floor = floor * 0.95 + rms * 0.05;        // the noise floor learns from quiet frames only
      if (rms > thr) { speechMs += 50; last = now; if (speechMs >= 150 && !call.heard) { call.heard = true; setPhase("hearing"); vlog("speech_start"); } }
      if (call.heard && now - last > 1000) stopUtterance();                // ~1 s of silence ends the turn
      else if (call.heard && now - began > 30000) stopUtterance();         // hard cap per utterance
      else if (!call.heard && now - began > 15000) stopUtterance();        // nothing said: restart the recorder
    }, 50);
  }
  function onVoiceMsg(m) {
    if (m.type === "ready") { vlog("ready", { asr: m.asr && m.asr.provider, tts: m.tts && m.tts.engines }); listen(); return; }
    if (m.type === "transcribing") { setPhase("thinking"); return; }
    if (m.type === "transcript") {
      vlog("transcript", { text: m.text, language: m.language, model: m.model });
      userBubble(m.text);
      call.turnEnded = false; call.botText = "";
      call.botMsg = el("div", "msg bot"); call.botMsg.innerHTML = '<span class="typing">' + esc(t("thinking")) + "</span>";
      $("#messages").appendChild(call.botMsg); scrollDown();
      if (m.pii && m.pii.detected) { var pb = $("#piiBanner"); pb.textContent = "🔒 " + (state.ui === "ar" ? m.pii.reminder_ar : m.pii.reminder_en); pb.hidden = false; }
      return;
    }
    if (m.type === "delta") { if (call.botMsg) { call.botText += m.text; call.botMsg.innerHTML = md(call.botText); scrollDown(); } return; }
    if (m.type === "audio" || m.type === "speak") { call.queue.push(m); vlog(m.type === "audio" ? "audio_chunk" : "speak_chunk", { seq: m.seq, engine: m.engine, bytes: m.data ? m.data.length : 0 }); playNext(); return; }
    if (m.type === "answer") {
      var r = m.response; vlog("answer", { answered_by: r.answered_by, llm_used: r.llm_used, model: r.model });
      if (call.botMsg) call.botMsg.remove(); call.botMsg = null;
      renderBot(r); return;
    }
    if (m.type === "no_speech") { vlog("no_speech"); return; }
    if (m.type === "error") { vlog("error", { message: m.message }); toast(t(m.error === "asr_failed" || m.error === "asr_not_configured" ? "asr_failed" : "call_http_error") + ": " + (m.message || "")); return; }
    if (m.type === "turn_end") { call.turnEnded = true; vlog("turn_end", m.timings || {}); afterSpeaking(); }
  }
  function playNext() {
    if (call.playing || !call.queue.length || !call.on) return;
    var m = call.queue.shift(); call.playing = true; setPhase("speaking");
    var done = function () { call.playing = false; call.cur = null; vlog("audio_end", { seq: m.seq }); if (call.queue.length) playNext(); else afterSpeaking(); };
    var started = function () {
      vlog("audio_play", { seq: m.seq, engine: m.engine || "browser" });
      if (m.seq === 0 && call.t0) { call.lastMs = Math.round(performance.now() - call.t0); $("#callStats").textContent = "⏱ " + t("call_first_audio") + " " + call.lastMs + " ms"; }
    };
    if (m.type === "audio") {
      var bin = atob(m.data), bytes = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      var url = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
      var a = new Audio(url); call.cur = a;
      a.onplaying = started;
      a.onended = function () { URL.revokeObjectURL(url); done(); };
      a.onerror = function () { URL.revokeObjectURL(url); vlog("audio_error", { seq: m.seq }); done(); };
      var p = a.play(); if (p && p.catch) p.catch(function () { vlog("audio_blocked", { seq: m.seq }); done(); });
      return;
    }
    if (!window.speechSynthesis) { done(); return; }
    var u = new SpeechSynthesisUtterance(m.text); u.lang = m.lang === "ar" ? "ar-EG" : "en-US";
    var voices = window.speechSynthesis.getVoices() || [], want = m.lang === "ar" ? "ar" : "en";
    var v = voices.filter(function (x) { return (x.lang || "").toLowerCase().indexOf(want) === 0; })[0]; if (v) u.voice = v;
    u.onstart = started; u.onend = done; u.onerror = done;
    window.speechSynthesis.speak(u);
    setTimeout(function () { if (call.playing && call.cur === null && !window.speechSynthesis.speaking && !window.speechSynthesis.pending) done(); }, 4000);
  }
  function afterSpeaking() {
    if (!call.on || call.playing || call.queue.length || !call.turnEnded) return;
    if ($("#pttToggle").checked) { setPhase("ptt"); return; }
    setTimeout(function () { if (call.on && !call.playing && call.turnEnded && (!call.rec || call.rec.state === "inactive")) listen(); }, 250);
  }
  function pttDown(e) { if (e) e.preventDefault(); if (call.on && call.phase !== "thinking" && call.phase !== "speaking") { listen(); call.heard = true; setPhase("hearing"); } }
  function pttUp(e) { if (e) e.preventDefault(); if (call.on && call.rec && call.rec.state === "recording") stopUtterance(); }

  function newChat() { state.session = null; $("#messages").innerHTML = ""; welcome(); track("chat_mode", "new_conversation"); }

  /* ---------- voice: MediaRecorder -> POST /api/asr (server Whisper), Web Speech API fallback ---------- */
  var recog = null, recorder = null, chunks = [];
  function asrReady() { return !!(state.health && state.health.asr && state.health.asr.enabled); }
  function mic() {
    if (recorder && recorder.state === "recording") { recorder.stop(); return; }
    if (recog) { recog.stop(); return; }
    if (asrReady() && window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) { record(); return; }
    if (state.health && !asrReady()) toast(t("asr_fallback"));
    webSpeech();
  }
  function record() {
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
        sendAudio(new Blob(chunks, { type: type }), "recording." + ext);
      };
      recorder.start(); btn.classList.add("rec"); toast(t("recording"));
    }).catch(function () { toast(t("mic_denied")); webSpeech(); });
  }
  function sendAudio(blob, name) {
    var fd = new FormData(); fd.append("file", blob, name); fd.append("lang", state.ui);
    toast(t("transcribing")); $("#micBtn").disabled = true;
    api("/api/asr", { method: "POST", body: fd }).then(function (r) {
      $("#input").value = r.text || ""; $("#input").focus();
      if (r.pii && r.pii.detected) { var pb = $("#piiBanner"); pb.textContent = "🔒 " + (state.ui === "ar" ? r.pii.reminder_ar : r.pii.reminder_en); pb.hidden = false; }
    }).catch(function (e) {
      var d = e.data && e.data.detail; toast(t("asr_failed") + ": " + (d && d.message ? d.message : e.message));
      if (e.data && d && d.error === "asr_not_configured") webSpeech();
    }).then(function () { $("#micBtn").disabled = false; });
  }
  function webSpeech() {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { toast(t("mic_unsupported")); return; }
    var btn = $("#micBtn");
    recog = new SR(); recog.lang = state.ui === "ar" ? "ar-EG" : "en-US"; recog.interimResults = true; recog.continuous = false;
    recog.onstart = function () { btn.classList.add("rec"); toast(t("listening")); };
    recog.onresult = function (e) { var s = ""; for (var i = 0; i < e.results.length; i++) s += e.results[i][0].transcript; $("#input").value = s; };
    recog.onerror = function () { toast(t("mic_unsupported")); };
    recog.onend = function () { btn.classList.remove("rec"); recog = null; if ($("#input").value.trim()) $("#input").focus(); };
    try { recog.start(); } catch (e) { recog = null; toast(t("mic_unsupported")); }
  }
  function loadHealth() {
    return api("/api/health").then(function (h) { state.health = h; renderSys(); renderLlmTag(); return h; }).catch(function () {});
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
        n.appendChild(el("span", null, i.expiry_date + (i.days_left >= 0 ? " · " + i.days_left + " " + t("days") : "")));
        box.appendChild(n);
      });
    }).catch(function () {});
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
  function loadKb() {
    api("/api/knowledge").then(function (k) {
      $("#kbMeta").textContent = (k.meta && (state.ui === "ar" ? k.meta.label_ar : k.meta.label_en)) || "";
      var tb = $("#kbTable tbody"); tb.innerHTML = "";
      k.entries.forEach(function (e) {
        var tr = el("tr"); tr.appendChild(el("td", null, e.id)); tr.appendChild(el("td", null, state.ui === "ar" ? e.title_ar : e.title_en));
        tr.appendChild(el("td", null, e.category + " · " + (e.source === "custom" ? t("custom") : (e.source === "official" ? t("official") : t("builtin"))))); tr.appendChild(el("td", null, e.effective_date || "—"));
        tr.appendChild(el("td", null, (e.expiry_date || "—") + (e.is_expired ? " ⚠" : "")));
        var td = el("td");
        if (e.source === "custom") { var d = el("button", "ghost", t("delete")); d.onclick = function () { api("/api/knowledge/" + e.id, { method: "DELETE" }).then(loadKb); }; td.appendChild(d); }
        tr.appendChild(td); tb.appendChild(tr);
      });
    });
  }
  function submitKb(ev) {
    ev.preventDefault();
    var f = ev.target, body = {};
    ["title_ar", "title_en", "source_reference_ar", "source_reference_en", "source_url", "effective_date", "summary_ar", "summary_en", "details_ar", "details_en", "keywords_ar", "keywords_en", "follow_ups_ar", "follow_ups_en"].forEach(function (n) { body[n] = f.elements[n].value; });
    body.expiry_date = f.elements.expiry_date.value || null; body.category = "custom";
    post("/api/knowledge", body).then(function () { $("#kbMsg").textContent = t("added"); f.reset(); loadKb(); })
      .catch(function (e) { var d = e.data && e.data.detail; $("#kbMsg").textContent = "✗ " + (typeof d === "string" ? d : JSON.stringify(d || e.message)); });
  }

  /* ---------- admin: upload files / links -> OCR -> vector index ---------- */
  function errText(e) { var d = e.data && e.data.detail; if (e.message === "Unauthorized" || e.message === "Forbidden" || (d && d.error === "forbidden")) return t("forbidden"); return typeof d === "string" ? d : (d && d.message) || e.message; }
  function ingestDone(msgEl, r) { msgEl.textContent = t("ingested") + " — " + r.chars + " " + t("th_chars") + " · " + r.chunks + " " + t("th_chunks") + (r.ocr_used ? " · OCR" : "") ; loadSources(); loadKb(); }
  function submitUpload(ev) {
    ev.preventDefault(); var f = ev.target, file = f.elements.file.files[0]; if (!file) return;
    var fd = new FormData(); fd.append("file", file); ["title", "effective_date", "expiry_date"].forEach(function (n) { fd.append(n, f.elements[n].value || ""); });
    var m = $("#upMsg"); m.textContent = t("ingesting"); $("#upBtn").disabled = true;
    api("/api/admin/upload", { method: "POST", body: fd }).then(function (r) { ingestDone(m, r); f.reset(); })
      .catch(function (e) { m.textContent = "✗ " + errText(e); }).then(function () { $("#upBtn").disabled = false; });
  }
  function submitUrl(ev) {
    ev.preventDefault(); var f = ev.target, body = {};
    ["url", "title", "effective_date", "expiry_date"].forEach(function (n) { body[n] = f.elements[n].value || null; }); body.title = body.title || "";
    var m = $("#urlMsg"); m.textContent = t("ingesting"); $("#urlBtn").disabled = true;
    post("/api/admin/url", body).then(function (r) { ingestDone(m, r); f.reset(); })
      .catch(function (e) { m.textContent = "✗ " + errText(e); }).then(function () { $("#urlBtn").disabled = false; });
  }
  function loadSources() {
    if (!isAdmin()) return;
    api("/api/admin/sources").then(function (r) {
      var tb = $("#srcTable tbody"); tb.innerHTML = "";
      if (!r.sources.length) { var tr0 = el("tr"); var td0 = el("td", "hint", t("no_sources")); td0.colSpan = 7; tr0.appendChild(td0); tb.appendChild(tr0); return; }
      r.sources.forEach(function (s) {
        var tr = el("tr"); tr.dataset.id = s.package_id;
        var tdT = el("td"); if (/^https?:/.test(s.source_url || "")) { var a = el("a", null, s.title); a.href = s.source_url; a.target = "_blank"; a.rel = "noopener"; tdT.appendChild(a); } else tdT.textContent = s.title + (s.filename ? " (" + s.filename + ")" : "");
        tr.appendChild(tdT); tr.appendChild(el("td", null, t(s.kind === "url" ? "k_url" : "k_upload")));
        tr.appendChild(el("td", null, s.method + (s.ocr_used ? " · OCR" : ""))); tr.appendChild(el("td", null, String(s.chars)));
        tr.appendChild(el("td", null, String(s.chunks))); tr.appendChild(el("td", null, s.status + " · " + s.indexed_vectors + " vec"));
        var td = el("td"); var d = el("button", "ghost", t("delete")); d.type = "button";
        d.onclick = function () { api("/api/admin/sources/" + s.package_id, { method: "DELETE" }).then(function () { loadSources(); loadKb(); }); };
        td.appendChild(d); tr.appendChild(td); tb.appendChild(tr);
      });
    }).catch(function () {});
  }

  /* ---------- super admin: statistics (inline SVG charts, no dependencies) ---------- */
  function svgEl(tag, attrs) { var e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (var k in attrs) e.setAttribute(k, attrs[k]); return e; }
  function seriesChart(series) {
    var W = 720, H = 200, P = 28, n = series.length, max = 1;
    series.forEach(function (s) { max = Math.max(max, s.questions, s.views); });
    var svg = svgEl("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": t("st_series"), class: "chart" });
    var bw = (W - 2 * P) / Math.max(n, 1);
    [0, 0.5, 1].forEach(function (f) { var y = H - P - f * (H - 2 * P); svg.appendChild(svgEl("line", { x1: P, x2: W - P, y1: y, y2: y, class: "grid" })); var tx = svgEl("text", { x: 2, y: y + 4, class: "axis" }); tx.textContent = Math.round(f * max); svg.appendChild(tx); });
    var pts = [];
    series.forEach(function (s, i) {
      var h = (H - 2 * P) * s.questions / max, x = P + i * bw;
      var r = svgEl("rect", { x: x + bw * 0.15, y: H - P - h, width: Math.max(bw * 0.7, 1), height: h, class: "bq" }); var ti = svgEl("title", {}); ti.textContent = s.bucket + ": " + s.questions + " / " + s.escalations; r.appendChild(ti); svg.appendChild(r);
      if (s.escalations) { var he = (H - 2 * P) * s.escalations / max; svg.appendChild(svgEl("rect", { x: x + bw * 0.15, y: H - P - he, width: Math.max(bw * 0.7, 1), height: he, class: "be" })); }
      pts.push((x + bw / 2) + "," + (H - P - (H - 2 * P) * s.views / max));
      if (i === 0 || i === n - 1 || (n > 12 && i % Math.ceil(n / 6) === 0)) { var lb = svgEl("text", { x: x + bw / 2, y: H - 8, class: "axis", "text-anchor": "middle" }); lb.textContent = s.bucket.slice(5); svg.appendChild(lb); }
    });
    svg.appendChild(svgEl("polyline", { points: pts.join(" "), class: "lv" }));
    return svg;
  }
  function hbars(box, items, label) {
    box.innerHTML = ""; if (!items.length) { box.appendChild(el("div", "hint", t("none_yet"))); return; }
    var max = Math.max.apply(null, items.map(function (x) { return x.count; })) || 1;
    items.forEach(function (x) { var row = el("div", "hbar"); row.appendChild(el("span", "hl", label(x))); var tr = el("span", "ht"); var fill = el("i"); fill.style.width = (100 * x.count / max) + "%"; tr.appendChild(fill); row.appendChild(tr); row.appendChild(el("b", null, String(x.count))); box.appendChild(row); });
  }
  function loadStats() {
    if (state.role !== "superadmin") return;
    $$("#periodSeg button").forEach(function (b) { b.classList.toggle("active", b.dataset.period === state.period); });
    api("/api/stats?period=" + state.period).then(function (s) {
      var k = $("#stKpis"); k.innerHTML = "";
      var views = s.series.reduce(function (a, x) { return a + x.views; }, 0);
      [["kpi_questions", s.total_questions], ["kpi_esc", s.escalations], ["kpi_rate", Math.round(s.escalation_rate * 100) + "%"], ["ai_chat", s.channel_split.ai_chat], ["kpi_views", views]].forEach(function (x) {
        var d = el("div", "kpi"); d.appendChild(el("b", null, String(x[1]))); d.appendChild(el("span", null, t(x[0]))); k.appendChild(d);
      });
      var sc = $("#stSeries"); sc.innerHTML = ""; sc.appendChild(seriesChart(s.series));
      $("#stLang").innerHTML = ""; $("#stLang").appendChild(bar(s.language_split.ar, s.language_split.en, t("ar"), t("en")));
      $("#stChannel").innerHTML = ""; $("#stChannel").appendChild(bar(s.channel_split.qa, s.channel_split.ai_chat, t("qa"), t("ai_chat")));
      hbars($("#stTopics"), s.top_topics, function (x) { return state.ui === "ar" ? x.title_ar : x.title_en; });
      hbars($("#stNav"), s.navigation.views, function (x) { return t("tab_" + x.target) !== "tab_" + x.target ? t("tab_" + x.target) : x.target; });
      hbars($("#stRoles"), s.navigation.role_switches.map(function (x) { return { count: x.count, role: x.role }; }), function (x) { return t("role_" + x.role); });
      var q = $("#stQuestions"); q.innerHTML = ""; s.top_questions.forEach(function (x) { q.appendChild(el("li", null, x.question + " — " + x.count)); });
      if (!s.top_questions.length) q.appendChild(el("li", "hint", t("none_yet")));
    }).catch(function (e) { $("#stKpis").textContent = "✗ " + errText(e); });
  }

  /* ---------- tickets ---------- */
  function loadTickets(silent) {
    if (!isAdmin()) return;
    api("/api/escalations").then(function (r) { state.tickets = r.tickets; $("#ticketBadge").textContent = r.tickets.filter(function (x) { return x.status === "open"; }).length; if (!silent || $("#tab-tickets").classList.contains("active")) renderTickets(); }).catch(function () {});
  }
  function renderTickets() {
    var box = $("#ticketList"); box.innerHTML = "";
    if (!state.tickets.length) { box.appendChild(el("div", "hint", t("no_tickets"))); return; }
    state.tickets.forEach(function (x) {
      var d = el("div", "ticket"); d.appendChild(el("b", null, x.id)); d.appendChild(el("span", "st " + x.status, x.status === "handed_off" ? t("handed") : x.status));
      d.appendChild(el("div", null, x.question.slice(0, 90))); d.appendChild(el("small", null, x.created_at + " · " + x.reason + (x.crm_reference ? " · " + x.crm_reference : "")));
      d.onclick = function () { showTicket(x); }; box.appendChild(d);
    });
  }
  function showTicket(x) {
    var box = $("#ticketDetail"); box.innerHTML = ""; box.appendChild(el("pre", "code", x.summary)); box.firstChild.style.whiteSpace = "pre-wrap";
    var act = el("div", "actions"); var cp = el("button", "ghost", "📋 " + t("copy")); cp.onclick = function () { copy(x.summary); }; act.appendChild(cp);
    var dl = el("a", "ghost", "⬇ " + t("download")); dl.href = "/api/escalations/" + x.id + "/download"; dl.style.textDecoration = "none"; act.appendChild(dl);
    var crm = el("button", "ghost", "🔗 " + t("crm")); crm.onclick = function () { api("/api/escalations/" + x.id + "/handoff", { method: "POST" }).then(function (r) { toast(r.crm.crm_reference); loadTickets(); showTicket(r.ticket); }); };
    if (x.status === "handed_off") crm.disabled = true; act.appendChild(crm); box.appendChild(act);
  }

  /* ---------- init ---------- */
  document.addEventListener("DOMContentLoaded", function () {
    state.embed = /[?&]embed=1/.test(location.search);
    if (state.embed) document.body.classList.add("embed");
    $("#composer").addEventListener("submit", submit);
    $$("#modeSeg button").forEach(function (b) { b.onclick = function () { setMode(b.dataset.mode); }; });
    $$("#langSeg button").forEach(function (b) { b.onclick = function () { state.ui = b.dataset.ui; $("#messages").innerHTML = ""; applyUi(); track("lang_switch", state.ui); }; });
    $$("#tabs button").forEach(function (b) { b.onclick = function () { showTab(b.dataset.tab); }; });
    $$("#roleCards .rolecard").forEach(function (c) { c.onclick = function () { pickRole(c.dataset.role); }; });
    $$("#roleLangSeg button").forEach(function (b) { b.onclick = function () { state.ui = b.dataset.ui; $("#messages").innerHTML = ""; applyUi(); openRoleScreen(); }; });
    $("#tokenForm").addEventListener("submit", submitToken);
    $("#switchRole").onclick = openRoleScreen;
    $("#newChat").onclick = newChat;
    $("#callBtn").onclick = function () { if (call.on) endCall(); else startCall(); };
    $("#endCallBtn").onclick = endCall;
    $("#pttToggle").onchange = function () { var on = $("#pttToggle").checked; $("#pttBtn").hidden = !on; if (call.on) { stopUtterance(); if (!on) afterSpeaking(); else setPhase("ptt"); } };
    ["mousedown", "touchstart"].forEach(function (ev) { $("#pttBtn").addEventListener(ev, pttDown); });
    ["mouseup", "mouseleave", "touchend"].forEach(function (ev) { $("#pttBtn").addEventListener(ev, pttUp); });
    $("#upForm").addEventListener("submit", submitUpload);
    $("#urlForm").addEventListener("submit", submitUrl);
    $$("#periodSeg button").forEach(function (b) { b.onclick = function () { state.period = b.dataset.period; loadStats(); }; });
    $("#micBtn").onclick = mic;
    $("#audioInput").onchange = function (e) { var f = e.target.files[0]; if (f) sendAudio(f, f.name); e.target.value = ""; };
    $("#fileInput").onchange = function (e) { var f = e.target.files[0]; if (f) { state.file = f; var c = $("#fileChip"); c.textContent = "📎 " + t("file_attached") + ": " + f.name; c.hidden = false; } };
    $("#refreshAnalytics").onclick = loadAnalytics;
    $("#kbForm").addEventListener("submit", submitKb);
    $("#embedSnippet").textContent = '<script src="' + location.origin + '/embed.js" defer></' + 'script>';
    var qs = /[?&]lang=(ar|en)/.exec(location.search); state.ui = qs ? qs[1] : "ar";  // Arabic-first UI
    state.role = recall(LS_ROLE); state.token = recall(SS_TOKEN, true) || "";
    if (["customer", "admin", "superadmin"].indexOf(state.role) < 0) state.role = null;
    if (state.embed) state.role = "customer";  // the embedded widget is always the customer experience
    applyUi(); applyRole(); loadHealth(); track("page_view", state.embed ? "embed" : "home");
    fetch("/api/roles").then(function (r) { return r.json(); }).then(function (a) {
      state.devMode = !!a.dev_mode; applyRole();
      if (!state.embed && (!state.role || (isAdmin() && !state.devMode && !state.token))) openRoleScreen();
    }).catch(function () { if (!state.role && !state.embed) openRoleScreen(); });
  });
})();
