/* Data Editor workflow for bilingual, source-backed answers. */
window.initReviewedAnswers = function ({ api, language, sources, loadSources }) {
  const find = (id) => document.getElementById(id);
  const dialog = find("reviewDialog"), form = find("reviewForm"), evidence = find("reviewEvidence");
  const path = "/api/reviewed-answers";
  const labels = {
    title: ["الإجابات المراجَعة", "Reviewed answers"], close: ["إغلاق", "Close"],
    new_answer: ["مسودة إجابة جديدة", "New answer draft"], back: ["كل الإجابات", "All answers"],
    questions_ar: ["الأسئلة بالعربية", "Arabic questions"], questions_en: ["الأسئلة بالإنجليزية", "English questions"],
    answer_ar: ["الإجابة بالعربية", "Arabic answer"], answer_en: ["الإجابة بالإنجليزية", "English answer"],
    effective: ["تاريخ السريان", "Effective date"], expiry: ["تاريخ الانتهاء (اختياري)", "Expiry date (optional)"],
    instructions: ["اكتب كل صياغة في سطر منفصل واستخدم [1] و[2] حسب ترتيب الاستشهادات في اللغتين.",
      "Put each question on its own line. Reference the citations in order with [1], [2], and so on in both answers."],
    evidence: ["الأدلة الرسمية", "Official evidence"], add_evidence: ["إضافة استشهاد", "Add citation"],
    save: ["حفظ المسودة", "Save draft"], note: ["ملاحظة للسجل (اختياري)", "History note (optional)"],
    history: ["سجل الاعتماد", "Approval history"], source: ["المصدر الرسمي", "Official source"],
    source_search: ["ابحث باسم المصدر أو الرابط", "Search by source title or URL"],
    choose_source: ["اختر مصدرًا", "Choose a source"], choose_passage: ["اختر مقطعًا", "Choose a passage"],
    passage: ["المقطع المفهرس", "Indexed passage"], excerpt: ["مقتطف مطابق من المقطع", "Exact excerpt from the passage"],
    next: ["التالي", "Next"], previous: ["السابق", "Previous"], remove: ["إزالة الاستشهاد", "Remove citation"],
    open_source: ["فتح المصدر الرسمي", "Open official source"], loading: ["جارٍ التحميل…", "Loading…"],
    empty: ["لا توجد إجابات بعد.", "No reviewed answers yet."], draft: ["مسودة", "Draft"],
    review: ["قيد المراجعة", "In review"], approved: ["منشورة", "Approved"], withdrawn: ["مسحوبة", "Withdrawn"],
    scheduled: ["مجدولة", "Scheduled"], expired: ["منتهية", "Expired"],
    submit: ["إرسال للمراجعة", "Submit for review"], return: ["إعادة إلى المسودة", "Return to draft"],
    approve: ["اعتماد ونشر", "Approve and publish"], withdraw: ["سحب الإجابة", "Withdraw answer"],
    reopen: ["إعادة فتح المسودة", "Reopen as draft"], imported: ["استيراد إجابة مراجَعة", "Imported reviewed answer"],
    unknown_date: ["تاريخ السريان غير مسجّل", "Effective date unavailable"],
    citation_language: ["لغة الاستشهاد", "Citation language"], both: ["اللغتان", "Both"],
    citation_number: ["رقم الاستشهاد", "Citation number"], citation_page: ["صفحة الملف (اختياري)", "PDF page (optional)"],
    created: ["إنشاء مسودة", "Draft created"], edited: ["تعديل مسودة", "Draft edited"],
    saved: ["تم الحفظ.", "Saved."], error: ["تعذّر إكمال العملية.", "Could not complete the action."],
    unsaved: ["احفظ تعديلات المسودة قبل إرسالها للمراجعة.", "Save the draft changes before submitting for review."],
    confirmation: ["هل راجعت أن المقاطع الرسمية تدعم الإجابتين؟", "Do the official excerpts support both answers?"],
    withdraw_confirm: ["سحب الإجابة من الدردشة والصوت؟", "Withdraw this answer from chat and voice?"],
  };
  let record, currentList = [], localDay = "", view = 0, busy = false;
  const label = (key) => (labels[key] || [key, key])[language() === "ar" ? 0 : 1];
  const node = (name, text, cls) => {
    const element = document.createElement(name);
    if (text != null) element.textContent = text;
    if (cls) element.className = cls;
    return element;
  };
  const status = (text) => { find("reviewStatus").textContent = text; };
  function localize() {
    document.querySelectorAll("[data-review-label]").forEach((element) => {
      element.textContent = label(element.dataset.reviewLabel);
    });
    if (dialog.open && !find("reviewListPanel").hidden) renderList();
  }
  function button(key, listener, cls = "ghost") {
    const element = node("button", label(key), cls);
    element.type = "button";
    element.dataset.reviewLabel = key;
    element.addEventListener("click", listener);
    return element;
  }
  function errorText(error) {
    const detail = error?.data?.detail;
    if (typeof detail === "string") return detail;
    return Array.isArray(detail) ? detail.map((item) => item.loc.slice(1).join(" ") + " • " + item.msg).join(" / ") : label("error");
  }
  function sourceTitle(source) {
    return (language() === "ar" ? source.title_ar : source.title_en) || source.title_ar || source.id;
  }
  function stage(item) {
    if (item.status === "approved" && localDay) {
      if (item.content.effective_date > localDay) return label("scheduled");
      if (item.content.expiry_date && item.content.expiry_date < localDay) return label("expired");
    }
    return label(item.status);
  }
  function renderList() {
    find("reviewList").replaceChildren(...(currentList.length ? currentList.map((item) => {
      const row = node("li"), question = (language() === "ar" ? item.content.questions_ar : item.content.questions_en)[0];
      const open = node("button", question, "ghost");
      open.type = "button";
      open.dir = "auto";
      open.addEventListener("click", () => goDetail(item.id));
      row.append(open, node("small", stage(item) + " · " + (item.content.effective_date || label("unknown_date"))));
      return row;
    }) : [node("li", label("empty"))]));
  }
  async function goList() {
    const request = ++view;
    find("reviewListPanel").hidden = false;
    find("reviewDetailPanel").hidden = true;
    find("reviewList").replaceChildren();
    status(label("loading"));
    try {
      const result = await api(path);
      if (request !== view) return;
      currentList = result.answers;
      localDay = result.today;
      renderList();
      status("");
    } catch (error) {
      if (request === view) status(errorText(error));
    }
  }
  async function goDetail(id) {
    const request = ++view;
    status(label("loading"));
    try {
      const value = id ? await api(path + "/" + encodeURIComponent(id)) : null;
      if (request !== view) return;
      renderDetail(value);
      status("");
    } catch (error) {
      if (request === view) status(errorText(error));
    }
  }
  function addEvidence(data = {}, editable = true) {
    const row = node("div", null, "source-quality review-evidence");
    const search = node("input"), picker = node("select"), passages = node("select");
    const excerpt = node("textarea"), preview = node("blockquote"), citation = node("a", label("open_source"));
    const audience = node("select"), number = node("input"), pageControl = node("input");
    const pager = node("div", null, "source-actions"), pageLabel = node("span");
    let selection = data.source_id || "", chunkId = data.passage_id || "", page = 1, count = 0, request = 0;
    let reference = data;
    search.type = "search";
    search.placeholder = label("source_search");
    search.setAttribute("aria-label", label("source_search"));
    excerpt.required = editable;
    excerpt.rows = 3;
    excerpt.maxLength = 1600;
    excerpt.dir = "auto";
    excerpt.value = data.excerpt || "";
    preview.dir = "auto";
    preview.hidden = true;
    citation.target = "_blank";
    citation.rel = "noopener noreferrer";
    citation.dataset.reviewLabel = "open_source";

    function field(key, control) {
      const wrapper = node("label"), caption = node("span", label(key));
      caption.dataset.reviewLabel = key;
      wrapper.append(caption, control);
      return wrapper;
    }
    function option(value, text) {
      const element = node("option", text);
      element.value = value;
      return element;
    }
    audience.append(option("", label("both")), option("ar", "العربية"), option("en", "English"));
    audience.value = data.language || "";
    number.type = pageControl.type = "number";
    number.min = pageControl.min = "1";
    number.max = "8";
    number.value = data.citation_number || "";
    pageControl.value = data.page || "";
    function displaySource() {
      const url = reference.approved_url || sources().find((source) => source.id === selection)?.source_url || "";
      citation.hidden = !/^https:\/\//i.test(url);
      if (!citation.hidden) citation.href = pageControl.value ? url.split("#")[0] + "#page=" + pageControl.value : url;
      else citation.removeAttribute("href");
    }
    function populate() {
      const term = search.value.trim().toLowerCase();
      const official = sources().filter((source) => source.source === "official" && source.search?.status === "ready");
      const shortlist = official.filter((source) => source.id !== selection &&
        [source.title_ar, source.title_en, source.source_url, source.id].join(" ").toLowerCase().includes(term)).slice(0, 80);
      const selected = official.find((source) => source.id === selection);
      const items = selection ? [option(selection, selected ? sourceTitle(selected) : selection)] : [];
      picker.replaceChildren(option("", label("choose_source")), ...items,
        ...shortlist.map((source) => option(source.id, sourceTitle(source))));
      picker.value = selection;
      displaySource();
    }
    const previous = button("previous", () => { page -= 1; loadPassages(); });
    const next = button("next", () => { page += 1; loadPassages(); });
    pager.append(previous, pageLabel, next);
    function renderPaging() {
      previous.disabled = page <= 1;
      next.disabled = page >= count;
      pageLabel.textContent = count ? page + " / " + count : "";
    }
    async function loadPassages() {
      const id = ++request;
      passages.replaceChildren(option(chunkId, chunkId || label("choose_passage")));
      preview.hidden = true;
      count = 0;
      renderPaging();
      if (!selection) return;
      try {
        const result = await api("/api/knowledge/" + encodeURIComponent(selection) + "/passages?page=" + page);
        if (id !== request) return;
        const items = result.passages;
        const saved = items.find((item) => item.id === chunkId);
        passages.replaceChildren(option("", label("choose_passage")));
        if (chunkId && !saved) passages.append(option(chunkId, chunkId));
        for (const item of items) passages.append(option(item.id, item.lang.toUpperCase() + " · " + item.text.slice(0, 140)));
        passages.value = chunkId;
        count = Math.ceil(result.count / result.page_size);
        renderPaging();
        function show(item) {
          preview.textContent = item?.text || "";
          preview.hidden = !item;
        }
        show(saved);
        passages.onchange = () => {
          chunkId = passages.value;
          const item = items.find((value) => value.id === chunkId);
          show(item);
          excerpt.value = item?.text.slice(0, 1600) || "";
        };
      } catch (error) {
        if (id === request) status(errorText(error));
      }
    }
    picker.required = editable;
    passages.required = editable;
    search.addEventListener("input", populate);
    picker.addEventListener("change", () => {
      selection = picker.value;
      reference = {};
      pageControl.value = "";
      chunkId = "";
      excerpt.value = "";
      page = 1;
      displaySource();
      loadPassages();
    });
    pageControl.addEventListener("input", () => { reference = {}; displaySource(); });
    number.addEventListener("input", numberCitations);
    audience.addEventListener("change", numberCitations);
    row.readEvidence = () => {
      const item = { source_id: selection, passage_id: chunkId, excerpt: excerpt.value.trim() };
      if (audience.value) item.language = audience.value;
      if (number.value) item.citation_number = Number(number.value);
      if (pageControl.value) item.page = Number(pageControl.value);
      for (const key of ["reference_ar", "reference_en", "citation_effective_date", "citation_expiry_date", "citation_own_dates"]) {
        if (reference[key]) item[key] = reference[key];
      }
      return item;
    };
    row.append(node("strong", null, "review-citation-number"));
    if (editable) {
      const citationFields = node("div", null, "review-columns");
      citationFields.append(field("citation_language", audience), field("citation_number", number), field("citation_page", pageControl));
      row.append(search, field("source", picker), citation, field("passage", passages), pager, preview, citationFields,
        field("excerpt", excerpt), button("remove", () => { row.remove(); numberCitations(); }));
      populate();
      loadPassages();
    } else {
      row.append(citation, field("excerpt", excerpt));
      displaySource();
    }
    evidence.append(row);
    numberCitations();
  }
  function numberCitations() {
    [...evidence.children].forEach((row, index) => {
      const item = row.readEvidence();
      row.querySelector(".review-citation-number").textContent =
        "[" + (item.citation_number || index + 1) + "]" + (item.language ? " · " + item.language.toUpperCase() : "");
    });
    find("reviewAddEvidence").disabled = evidence.childElementCount >= 8;
  }
  function renderDetail(result) {
    record = result;
    find("reviewListPanel").hidden = true;
    find("reviewDetailPanel").hidden = false;
    const editable = !record || record.status === "draft";
    const content = record?.content || {};
    form.reset();
    find("reviewNote").value = "";
    for (const key of ["questions_ar", "questions_en", "answer_ar", "answer_en", "effective_date", "expiry_date"]) {
      form.elements[key].value = Array.isArray(content[key]) ? content[key].join("\n") : (content[key] || "");
    }
    find("reviewFields").disabled = !editable;
    form.elements.effective_date.required = !record || !/^reviewed-(property|eta)-/.test(record.id);
    find("reviewAddEvidence").hidden = !editable;
    find("reviewSave").hidden = !editable;
    find("reviewState").textContent = record ? stage(record) : label("draft");
    evidence.replaceChildren();
    (content.evidence || [{}]).forEach((value) => addEvidence(value, editable));
    const controls = { draft: ["submit"], review: ["return", "approve"], approved: ["withdraw"], withdrawn: ["reopen"] };
    const actions = record ? controls[record.status] : [];
    find("reviewWorkflow").hidden = !actions.length;
    find("reviewActions").replaceChildren(...actions.map((key) => button(key, () => transition(key),
      key === "approve" || key === "submit" ? "send" : "ghost")));
    find("reviewHistoryPanel").hidden = !record;
    find("reviewHistory").replaceChildren(...(record?.history || []).map((event) => {
      const item = node("li");
      item.append(node("strong", label(event.action) + " · " + event.actor_name),
        node("small", new Date(event.at).toLocaleString(language()) + " · #" + event.revision));
      if (event.note) item.append(node("p", event.note));
      return item;
    }));
  }
  function payload() {
    const values = Object.fromEntries(new FormData(form));
    for (const key of ["questions_ar", "questions_en"]) values[key] = values[key].split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
    for (const key of ["answer_ar", "answer_en"]) values[key] = values[key].trim();
    values.expiry_date ||= null;
    values.effective_date ||= null;
    values.evidence = [...evidence.children].map((row) => row.readEvidence());
    return values;
  }
  async function mutate(endpoint, method, body) {
    if (busy) return;
    busy = true;
    status(label("loading"));
    try {
      const result = await api(endpoint, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (dialog.open) { await goDetail(result.id); status(label("saved")); }
    } catch (error) {
      status(errorText(error));
    } finally {
      busy = false;
    }
  }
  function transition(action) {
    if (action === "submit") {
      if (!form.reportValidity()) return;
      const saved = record.content, pending = payload();
      if (Object.keys(pending).some((key) => JSON.stringify(pending[key]) !== JSON.stringify(saved[key]))) {
        status(label("unsaved"));
        return;
      }
    }
    if (action === "approve" && !window.confirm(label("confirmation"))) return;
    if (action === "withdraw" && !window.confirm(label("withdraw_confirm"))) return;
    mutate(path + "/" + encodeURIComponent(record.id) + "/transition", "POST",
      { revision: record.revision, action, note: find("reviewNote").value });
  }

  find("reviewAnswers").addEventListener("click", () => { dialog.showModal(); goList(); });
  find("reviewClose").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => { view += 1; });
  find("reviewBack").addEventListener("click", goList);
  find("reviewNew").addEventListener("click", async () => { if (!sources().length) await loadSources(); goDetail(); });
  find("reviewAddEvidence").addEventListener("click", () => { if (evidence.childElementCount < 8) addEvidence(); });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const values = payload();
    if (record) values.revision = record.revision;
    mutate(record ? path + "/" + encodeURIComponent(record.id) : path, record ? "PUT" : "POST", values);
  });
  return { localize };
};
