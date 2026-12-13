/* TAX-02 assistant UI — vanilla JS, no build step. */
(function () {
  "use strict";
  var I18N = {
    en: {
      app_title: "Smart Tax Facilitation Assistant", app_sub: "ITIDA Impact Hackathon 2026 · Track TAX-02 · Starter sample data",
      mode_external: "Taxpayer / Investor", mode_internal: "ETA Staff Copilot", tab_chat: "Assistant", tab_admin: "Admin Console",
      tab_tickets: "Escalation Tickets ", starter_title: "Quick-start questions", send: "Send", ph_input: "Ask about a tax facilitation…",
      deadlines_title: "Facilitation deadlines", embed_title: "Embed this assistant", analytics_title: "FAQ Analytics Dashboard",
      top_topics: "Top topics", top_questions: "Top questions", refresh: "Refresh", hotadd_title: "Add a decree / guide (live, no rebuild)",
      hotadd_hint: "New entries are searchable immediately. Provide a title and a summary or details in at least one language.",
      hotadd_btn: "Add to knowledge base", kb_title: "Knowledge base", th_title: "Title", th_cat: "Category", th_eff: "Effective", th_exp: "Expiry",
      tickets_title: "Escalation tickets", handoff_title: "Handoff summary", pick_ticket: "Select a ticket.",
      hint_external: "External mode: friendly 24/7 answers for taxpayers and investors.",
      hint_internal: "Internal mode: structured decree summary, eligibility bullets and a suggested script for ETA Investor Services staff.",
      welcome: "Hello! Ask me about Egyptian tax facilitation packages in Arabic (including Egyptian colloquial) or English. I answer only from the knowledge base and cite the source.",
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
      mic_denied: "Microphone permission denied.", ocr_used: "Text extracted with OCR"
    },
    ar: {
      app_title: "مساعد التيسيرات الضريبية الذكي", app_sub: "هاكاثون إيمباكت ITIDA 2026 · المسار TAX-02 · بيانات نموذجية للتجربة",
      mode_external: "ممول / مستثمر", mode_internal: "مساعد موظفي المصلحة", tab_chat: "المساعد", tab_admin: "لوحة الإدارة",
      tab_tickets: "تذاكر التحويل ", starter_title: "أسئلة للبدء", send: "إرسال", ph_input: "اسأل عن أي تيسير ضريبي…",
      deadlines_title: "مواعيد انتهاء التيسيرات", embed_title: "تضمين المساعد في موقعك", analytics_title: "لوحة تحليلات الأسئلة الشائعة",
      top_topics: "أكثر المواضيع", top_questions: "أكثر الأسئلة", refresh: "تحديث", hotadd_title: "إضافة قرار / دليل جديد (فورًا دون إعادة بناء)",
      hotadd_hint: "تصبح الإضافة قابلة للبحث فورًا. أدخل العنوان وملخصًا أو تفاصيل بلغة واحدة على الأقل.",
      hotadd_btn: "إضافة إلى قاعدة المعرفة", kb_title: "قاعدة المعرفة", th_title: "العنوان", th_cat: "التصنيف", th_eff: "السريان", th_exp: "الانتهاء",
      tickets_title: "تذاكر التحويل لموظف", handoff_title: "ملخص التحويل", pick_ticket: "اختر تذكرة.",
      hint_external: "الوضع الخارجي: إجابات ودية على مدار الساعة للممولين والمستثمرين.",
      hint_internal: "الوضع الداخلي: ملخص منظم للقرار وبنود الأهلية ونص مقترح لموظفي خدمات المستثمرين.",
      welcome: "مرحبًا! اسألني عن حزم التيسيرات الضريبية المصرية بالعربية (حتى بالعامية) أو بالإنجليزية. أجيب فقط من قاعدة المعرفة مع ذكر المصدر.",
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
      mic_denied: "تم رفض إذن الميكروفون.", ocr_used: "تم استخراج النص بالتعرف الضوئي (OCR)"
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
  var state = { ui: "ar", mode: "external", session: null, file: null, busy: false, lastDisclaimer: null, tickets: [], health: null };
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
    renderTickets();
  }
  function renderPresets() {
    var box = $("#presets"); box.innerHTML = "";
    PRESETS[state.ui].forEach(function (q) { var b = el("button", "preset", q); b.type = "button"; b.onclick = function () { ask(q); }; box.appendChild(b); });
  }
  function welcome() { var m = el("div", "msg bot"); m.innerHTML = md(t("welcome")); $("#messages").appendChild(m); }
  function setMode(mode) {
    state.mode = mode; $$("#modeSeg button").forEach(function (b) { b.classList.toggle("active", b.dataset.mode === mode); });
    $("#modeHint").textContent = mode === "internal" ? t("hint_internal") : t("hint_external");
  }
  function showTab(name) {
    $$("#tabs button").forEach(function (b) { b.classList.toggle("active", b.dataset.tab === name); });
    $$(".tab").forEach(function (s) { s.classList.toggle("active", s.id === "tab-" + name); });
    if (name === "admin") { loadAnalytics(); loadKb(); loadHealth(); }
    if (name === "tickets") loadTickets();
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
      .then(function () { state.busy = false; $("#sendBtn").disabled = false; loadTickets(true); });
  }
  function renderBot(r) {
    state.session = r.session_id || state.session;
    var msg = el("div", "msg bot");
    if (r.expiry_warning) { var b = el("div", "banner " + (r.is_expired ? "expiry" : "soon")); b.textContent = (r.is_expired ? "⚠ " : "⏳ ") + r.expiry_warning; msg.appendChild(b); }
    var body = el("div"); body.innerHTML = md(stripWarning(r)); msg.appendChild(body);
    if (r.structured) msg.appendChild(structuredBlock(r.structured));
    if (r.citations && r.citations.length) {
      msg.appendChild(el("div", "hint", t("sources")));
      var pills = el("div", "pills");
      r.citations.forEach(function (c) {
        var a = el("a", "pill" + (c.is_expired ? " expired" : ""), "📄 " + shortRef(c.reference) + " · " + t("effective") + " " + (c.effective_date || t("see_official")) + (c.expiry_date ? " · " + t("expires") + " " + c.expiry_date : "") + (c.is_expired ? " · " + t("expired") : ""));
        a.href = c.source_url; a.target = "_blank"; a.rel = "noopener"; a.title = c.title; pills.appendChild(a);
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
    $("#messages").appendChild(msg); scrollDown();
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
    var c = el("div", "esc"); c.appendChild(el("b", null, "🧑‍💼 " + t("esc_title") + (r.ticket ? " — " + t("ticket") + " " + r.ticket.id : "")));
    c.appendChild(el("pre", null, r.escalation_summary || ""));
    var act = el("div", "actions");
    var cp = el("button", "ghost", "📋 " + t("copy")); cp.type = "button"; cp.onclick = function () { copy(r.escalation_summary); }; act.appendChild(cp);
    if (r.ticket) {
      var dl = el("a", "ghost", "⬇ " + t("download")); dl.href = "/api/escalations/" + r.ticket.id + "/download"; dl.style.textDecoration = "none"; act.appendChild(dl);
      var crm = el("button", "ghost", "🔗 " + t("crm")); crm.type = "button";
      crm.onclick = function () { api("/api/escalations/" + r.ticket.id + "/handoff", { method: "POST" }).then(function (x) { toast(x.crm.crm_reference); crm.disabled = true; loadTickets(true); }); };
      act.appendChild(crm);
    }
    c.appendChild(act); return c;
  }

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
    return api("/api/health").then(function (h) { state.health = h; renderSys(); return h; }).catch(function () {});
  }
  function renderSys() {
    var h = state.health, box = $("#sysInfo"); if (!h || !box) return; box.innerHTML = "";
    var r = h.retrieval || {};
    [[t("sys_retrieval"), h.retrieval_backend],
     [t("sys_embed"), h.embedding_provider + (r.embedding_dim ? " · dim " + r.embedding_dim : "") + " · " + (r.embedded_chunks || 0) + "/" + (r.total_chunks || 0)],
     [t("sys_asr"), h.asr && h.asr.enabled ? h.asr.provider + (h.asr.model ? " (" + h.asr.model + ")" : "") : t("off")],
     [t("sys_ocr"), h.ocr && h.ocr.available ? "tesseract " + h.ocr.ocr_lang : t("off")],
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

  /* ---------- tickets ---------- */
  function loadTickets(silent) {
    api("/api/escalations").then(function (r) { state.tickets = r.tickets; $("#ticketBadge").textContent = r.tickets.filter(function (x) { return x.status === "open"; }).length; if (!silent || $("#tab-tickets").classList.contains("active")) renderTickets(); });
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
    if (/[?&]embed=1/.test(location.search)) document.body.classList.add("embed");
    $("#composer").addEventListener("submit", submit);
    $$("#modeSeg button").forEach(function (b) { b.onclick = function () { setMode(b.dataset.mode); }; });
    $$("#langSeg button").forEach(function (b) { b.onclick = function () { state.ui = b.dataset.ui; $("#messages").innerHTML = ""; applyUi(); }; });
    $$("#tabs button").forEach(function (b) { b.onclick = function () { showTab(b.dataset.tab); }; });
    $("#micBtn").onclick = mic;
    $("#audioInput").onchange = function (e) { var f = e.target.files[0]; if (f) sendAudio(f, f.name); e.target.value = ""; };
    $("#fileInput").onchange = function (e) { var f = e.target.files[0]; if (f) { state.file = f; var c = $("#fileChip"); c.textContent = "📎 " + t("file_attached") + ": " + f.name; c.hidden = false; } };
    $("#refreshAnalytics").onclick = loadAnalytics;
    $("#kbForm").addEventListener("submit", submitKb);
    $("#embedSnippet").textContent = '<script src="' + location.origin + '/embed.js" defer></' + 'script>';
    var qs = /[?&]lang=(ar|en)/.exec(location.search); state.ui = qs ? qs[1] : "ar";  // Arabic-first UI
    applyUi(); loadTickets(true); loadHealth();
  });
})();
