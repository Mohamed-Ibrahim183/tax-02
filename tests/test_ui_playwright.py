"""Real headless-browser end-to-end tests of the bilingual web UI (Playwright + Chromium/Chrome).

Boots the FastAPI app with uvicorn on a free local port and drives it like a user.
Skipped automatically when Playwright or a Chromium-based browser is not available.
Install: pip install playwright && python -m playwright install chromium
(or set PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome to reuse a system browser).
"""
import json
import os
import shutil
import socket
import threading
import time
from pathlib import Path

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api")

ID = "29001011234567"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server_url():
    import uvicorn

    from app.main import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield "http://127.0.0.1:%d" % port
    server.should_exit = True
    th.join(timeout=5)


def _launch(p, extra_args=()):
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
    attempts = [dict(executable_path=exe)] if exe else []
    attempts += [dict()]  # Playwright-managed Chromium
    for name in ("google-chrome", "chromium", "chromium-browser"):
        path = shutil.which(name)
        if path:
            attempts.append(dict(executable_path=path))
    last = None
    for kw in attempts:
        try:
            return p.chromium.launch(headless=True, args=["--no-sandbox", *extra_args], **kw)
        except Exception as exc:  # try the next browser
            last = exc
    pytest.skip("No Chromium-based browser available for Playwright: %s" % last)


@pytest.fixture(scope="module")
def browser():
    with playwright_sync.sync_playwright() as p:
        b = _launch(p)
        yield b
        b.close()


def _new_page(browser, server_url, *, viewport=None):
    ctx = browser.new_context(locale="ar-EG", viewport=viewport or {"width": 1366, "height": 900})
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=server_url)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("console", lambda m: pg.errors.append("console: " + m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: pg.errors.append("pageerror: %s" % e))
    pg.goto(server_url + "/")
    pg.wait_for_selector("#input")
    return ctx, pg


@pytest.fixture()
def page(browser, server_url):
    ctx, pg = _new_page(browser, server_url)
    yield pg
    ctx.close()


def switch_role(page, role):
    if page.locator("#signOut").is_visible():
        page.click("#signOut")
    else:
        page.click(".staff-link")
    page.wait_for_selector("#roleScreen:not([hidden])")
    assert page.url.endswith("/staff")
    page.wait_for_selector("#roleDevNote:not([hidden])")
    page.select_option("#staffRole", role)
    page.click("#tokenForm button")
    page.wait_for_selector("#workspaceHeading:not([hidden])")
    assert page.url.endswith({"superadmin": "/superadmin", "support": "/support", "admin": "/data-editor"}[role])


def open_staff_tool(page, tab):
    page.locator("#staffTools summary").click()
    page.locator(f"#staffTools button[data-tab={tab}]").click()


def ask(page, text):
    before = page.locator("#messages .msg.bot").count()
    page.fill("#input", text)
    page.click("#sendBtn")
    page.wait_for_function("n => document.querySelectorAll('#messages .msg.bot').length > n && !document.querySelector('.typing')", arg=before)
    return page.locator("#messages .msg.bot").last


def test_initial_load_is_arabic_rtl_without_errors(page):
    assert page.get_attribute("html", "dir") == "rtl" and page.get_attribute("html", "lang") == "ar"
    assert page.inner_text("#assistantTitle") == "يُسْر"
    launch = page.get_by_role("button", name="تحدّث مع يُسْر")
    assert launch.is_visible()
    assert page.locator("header #callBtn").is_visible()
    assert launch.get_attribute("aria-expanded") == "false"
    assert page.locator("#presets .preset").count() == 4
    assert "فتوى" in page.inner_text("#disclaimer")
    page.click(".deadline-panel summary")
    page.wait_for_selector("#deadlines .dl")
    page.wait_for_timeout(300)
    assert page.errors == [], page.errors


def test_language_toggle_ltr_and_back(page):
    page.click("#langSeg button[data-ui=en]")
    assert page.get_attribute("html", "dir") == "ltr"
    assert page.inner_text("#assistantTitle") == "Yousr"
    assert page.get_by_role("button", name="Talk to Yousr").is_visible()
    assert page.get_attribute("#input", "placeholder").startswith("Ask about")
    page.click("#langSeg button[data-ui=ar]")
    assert page.get_attribute("html", "dir") == "rtl"
    assert page.inner_text("#assistantTitle") == "يُسْر"
    assert page.errors == [], page.errors


def test_edit_and_revert_sent_message(page):
    ask(page, "What is property tax?")
    ask(page, "Property transfer tax")
    previous = page.locator("#messages .msg.user").last
    page.once("dialog", lambda dialog: dialog.accept())
    previous.locator('[data-i18n-label="message_edit"]').click()
    page.wait_for_function("document.querySelector('#input').value === 'Property transfer tax'")
    assert page.locator("#messages .msg.user").count() == 1
    ask(page, "Annual tax on buildings")
    page.reload()
    page.locator("#messages .msg.user").last.locator('[data-i18n-label="message_revert"]').wait_for()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(lambda response: response.request.method == "DELETE" and response.ok):
        page.locator("#messages .msg.user").last.locator('[data-i18n-label="message_revert"]').click()
    page.wait_for_function("document.querySelectorAll('#messages .msg.user').length === 1")
    assert "What is property tax?" in page.locator("#messages .msg.user").inner_text()


def test_delete_chat_removes_it_from_open_tabs_and_after_reload(page):
    page.click('#langSeg button[data-ui="en"]')
    ask(page, "Hello")
    page.click("#newChat")
    ask(page, "What is property tax?")
    deleted = page.get_by_role("button", name="What is property tax?", exact=True)
    hello = page.get_by_role("button", name="Hello", exact=True)
    delete_button = page.get_by_role("button", name="Delete chat")
    mirror = page.context.new_page()
    mirror.goto(page.url)
    mirror.get_by_role("button", name="What is property tax?", exact=True).wait_for()
    hello.click()
    assert delete_button.is_hidden()
    deleted.click(button="right")
    assert hello.get_attribute("aria-pressed") == "true"
    assert delete_button.is_visible()
    page.keyboard.press("Escape")
    assert delete_button.is_hidden()
    deleted.press("Shift+F10")
    page.once("dialog", lambda dialog: dialog.dismiss())
    delete_button.click()
    assert deleted.is_visible()

    def unavailable(route):
        if route.request.method == "DELETE":
            route.fulfill(status=503, json={"detail": "Temporarily unavailable"})
        else:
            route.continue_()

    page.route("**/api/chat/history?*", unavailable)
    deleted.click(button="right")
    page.once("dialog", lambda dialog: dialog.accept())
    delete_button.click()
    page.get_by_text("Couldn’t delete the chat. Try again.").wait_for()
    assert deleted.is_visible()
    page.unroute("**/api/chat/history?*", unavailable)

    deleted.click(button="right")
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(lambda response: response.request.method == "DELETE" and response.status == 204):
        delete_button.click()
    deleted.wait_for(state="detached")
    mirror.get_by_role("button", name="What is property tax?", exact=True).wait_for(state="detached")
    assert page.locator("#messages .message-text").all_inner_texts() == ["Hello"]
    page.reload()
    page.locator("#messages .message-text").wait_for()
    assert deleted.count() == 0

    hello.click(button="right")
    page.once("dialog", lambda dialog: dialog.accept())
    delete_button.click()
    page.get_by_role("button", name="Untitled chat").wait_for()
    assert page.locator("#messages .msg").count() == 0
    assert page.locator("#input").is_enabled()
    assert all("503" in error for error in page.errors), page.errors


def test_answer_feedback_from_reply_to_review_queue(page, server_url, monkeypatch):
    monkeypatch.setenv("TAX_AI_FEEDBACK_ENABLED", "1")
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100")
    reply = ask(page, "What is property tax?")
    vote = reply.get_by_role("button", name="Not helpful", exact=True)
    assert reply.locator(".feedback-reasons").is_hidden()
    vote.click()
    reply.get_by_role("button", name="Lost context").click()
    reply.locator(".feedback-reasons").wait_for(state="hidden")
    page.reload()
    page.locator('.feedback-vote[data-vote="not_helpful"][aria-pressed="true"]').wait_for()

    page.goto(server_url + "/data-editor?lang=en")
    page.locator("#roleDevNote:not([hidden])").wait_for()
    page.locator("#tokenForm button").click()
    page.locator("#answerFeedbackQueue summary").click()
    panel = page.locator("#feedbackQueueItems")
    report = panel.get_by_role("listitem").filter(has_text="Lost context").first
    report.get_by_role("button", name="Mark fixed").click()
    page.locator("#feedbackQueueFilter").select_option("fixed")
    panel.get_by_role("listitem").filter(has_text="Lost context").first.wait_for()


def test_voice_feedback_only_appears_in_call_recap(browser, server_url, monkeypatch):
    monkeypatch.setenv("TAX_AI_FEEDBACK_ENABLED", "1")
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100")
    context = browser.new_context()
    context.add_init_script("""window.SpeechRecognition = class {
      start() { window.activeRecognition = this; }
      abort() {}
    };""")
    try:
        page = context.new_page()
        page.goto(server_url + "/?lang=ar")
        page.click("#callBtn")
        page.wait_for_function("() => Boolean(window.activeRecognition)")
        page.evaluate("""() => {
            const result = [{transcript: 'ما هي الضريبة العقارية؟'}]; result.isFinal = true;
            window.activeRecognition.onresult({results: [result]}); window.activeRecognition.onend();
        }""")
        page.locator("#messages .msg.bot .answer-body").wait_for()
        assert page.locator(".answer-feedback").count() == 0
        page.click("#endCallBtn")
        widget = page.locator(".call-feedback")
        assert not widget.get_attribute("open")
        widget.locator("summary").click()
        widget.get_by_role("button", name="غير مفيد", exact=True).click()
        with page.expect_response(lambda response: response.url.endswith("/feedback") and response.ok):
            widget.get_by_role("button", name="فهم كلامي غلط").click()
    finally:
        context.close()


def test_chat_switching_keeps_pending_replies_and_context_separate_after_reload(page):
    page.click('#langSeg button[data-ui="en"]')
    held = []

    def hold_first_question(route):
        if route.request.post_data_json["message"] == "What is property tax?":
            held.append(route)
        else:
            route.continue_()

    page.route("**/api/chat", hold_first_question)
    page.fill("#input", "What is property tax?")
    page.click("#sendBtn")
    page.locator("#messages .typing").wait_for()
    page.click("#newChat")
    assert page.locator("#messages .msg").count() == 0
    ask(page, "Hello")
    page.fill("#input", "A draft for the second chat")
    with page.expect_response(lambda response: response.url.endswith("/api/chat")):
        held[0].continue_()
    chats = page.get_by_role("group", name="Chats")
    property_chat = chats.get_by_role("button", name="What is property tax?")
    property_chat.wait_for()
    assert page.locator("#messages .msg.user .message-text").all_inner_texts() == ["Hello"]

    property_chat.click()
    assert page.locator("#messages .msg.user .message-text").all_inner_texts() == ["What is property tax?"]
    assert page.locator("#messages .chip").count() == 2
    chats.get_by_role("button", name="Hello", exact=True).click()
    assert page.locator("#input").input_value() == "A draft for the second chat"

    page.reload()
    page.get_by_text("Hello", exact=True).and_(page.locator("#messages .msg.user .message-text")).wait_for()
    assert ask(page, "The second one").locator(".pills").count() == 0
    property_chat.click()
    page.locator("#messages .chip").first.wait_for()
    assert ask(page, "The second one").locator(".pills a").count() > 0
    page.reload()
    page.locator("#messages .pills a").first.wait_for()
    assert page.locator("#messages .msg.user .message-text").all_inner_texts() == ["What is property tax?", "The second one"]
    assert page.errors == [], page.errors


def test_staff_sign_in_opens_at_shared_entry_point(page, server_url):
    page.goto(server_url + "/staff?lang=en")
    page.wait_for_selector("#roleScreen:not([hidden])")
    assert page.url == server_url + "/staff?lang=en"
    assert page.locator('#staffRole option[value="admin"]').text_content() == "Data Editor"


def test_superadmin_route_checks_role_and_restores_dashboard_on_reload(page, server_url, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "data-editor-test")
    monkeypatch.setenv("SUPERADMIN_TOKEN", "superadmin-test")
    page.goto(server_url + "/staff?lang=en")
    page.fill("#tokenInput", "data-editor-test")
    page.click("#tokenForm button")
    page.wait_for_url(server_url + "/data-editor?lang=en")
    page.locator("#tab-admin.active").wait_for()

    page.goto(server_url + "/superadmin?lang=en")
    assert page.locator("#staffRole").input_value() == "superadmin"
    assert page.locator("#workspaceHeading").is_hidden()
    page.fill("#tokenInput", "data-editor-test")
    with page.expect_response("**/api/auth/check?role=superadmin") as denied:
        page.click("#tokenForm button")
    assert denied.value.status == 403
    assert page.locator("#workspaceHeading").is_hidden()

    page.fill("#tokenInput", "superadmin-test")
    page.click("#tokenForm button")
    page.locator("#tab-stats.active #stKpis .kpi").first.wait_for()
    assert page.url == server_url + "/superadmin?lang=en"
    assert page.locator("#roleName").inner_text() == "Super Admin"
    page.reload()
    page.locator("#tab-stats.active #stKpis .kpi").first.wait_for()
    page.click("#signOut")
    page.wait_for_url(server_url + "/staff?lang=en")
    assert page.locator("#roleScreen").is_visible()


@pytest.mark.parametrize(("language", "direction", "width", "heading"), [
    ("ar", "rtl", 320, "لوحة متابعة الخدمة"),
    ("en", "ltr", 1440, "Service dashboard"),
])
def test_superadmin_dashboard_navigation_and_readable_statistics(browser, server_url, language, direction, width, heading):
    context, page = _new_page(browser, server_url, viewport={"width": width, "height": 900})
    try:
        if language == "en":
            page.click("#langSeg button[data-ui=en]")
        switch_role(page, "superadmin")
        page.locator("#stKpis .kpi").first.wait_for()
        assert page.locator("html").get_attribute("dir") == direction
        assert page.get_by_role("heading", name=heading).is_visible()
        assert page.locator("#tabs button:visible").count() == 5
        assert page.locator("#statsRange").is_visible()
        assert page.locator("#periodSeg [data-period=week]").get_attribute("aria-pressed") == "true"
        assert page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth")

        page.locator("#periodSeg [data-period=year]").click()
        page.locator("#stKpis .kpi").first.wait_for()
        assert page.locator("#periodSeg [data-period=year]").get_attribute("aria-pressed") == "true"
        page.locator(".dashboard-data summary").press("Enter")
        assert page.locator("#stSeriesRows tr:visible").count() == 12
        assert page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth")

        for tab in ("admin", "tickets", "analytics"):
            shortcut = page.locator(f"[data-workspace-tab={tab}]")
            assert shortcut.locator("small").is_visible()
            shortcut.press("Enter")
            page.locator(f"#tab-{tab}.active").wait_for()
            assert page.locator(f"#tabs button[data-tab={tab}]").get_attribute("aria-current") == "page"
            page.locator("#tabs button[data-tab=stats]").click()
        assert page.errors == [], page.errors
    finally:
        context.close()


def test_superadmin_dashboard_refresh_recovers_from_a_stats_error(page):
    page.route("**/api/stats?period=*", lambda route: route.fulfill(status=503))
    switch_role(page, "superadmin")
    page.locator("#statsStatus.dashboard-error").wait_for()
    assert page.locator("#stKpis").is_hidden()
    assert page.locator("[data-workspace-tab=admin]").is_visible()
    page.unroute("**/api/stats?period=*")
    page.locator("#refreshStats").click()
    page.locator("#stKpis .kpi").first.wait_for()
    assert page.locator("#stKpis .kpi").count() == 4
    assert page.locator("#statsStatus").is_hidden()


def test_source_library_on_arabic_mobile(browser, server_url):
    context, page = _new_page(browser, server_url, viewport={"width": 390, "height": 844})
    try:
        switch_role(page, "admin")
        row = page.locator('#kbList li[data-id="simplified-regime-sme"]')
        row.wait_for()
        add_button = page.locator("#addSource")
        bounds = add_button.bounding_box()
        assert 0 <= bounds["y"] and bounds["y"] + bounds["height"] <= 844
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert row.locator(".source-name").bounding_box()["width"] > 150
        page.fill("#kbSearch", "Simplified Tax Regime")
        assert row.is_visible()
        page.select_option("#kbType", "upload")
        assert row.is_hidden()
        page.locator("#kbClear").click()
        assert row.is_visible()
        add_button.click()
        assert page.locator("#upFile").is_visible()
        page.locator('[data-source-mode="urlForm"]').click()
        url = page.locator("#urlInput")
        url.fill("https://example.org/public-tax-guide")
        page.locator("#urlForm input[name=title]").fill("Test guide")
        page.route("**/api/admin/url", lambda route: route.fulfill(status=422, json={"detail": "No readable text was extracted"}))
        page.locator("#urlBtn").click()
        page.locator("#urlMsg.source-error").wait_for()
        assert url.input_value() == "https://example.org/public-tax-guide"
        assert page.locator("#urlForm input[name=title]").input_value() == "Test guide"
        assert page.locator("#urlBtn").is_enabled()
    finally:
        context.close()


@pytest.mark.parametrize(("phrase", "lang", "expected"), [
    ("HI", "en", "Hey! How can I help?"),
    ("سلامو عليكو", "ar", "وعليكم السلام! أهلًا بيك. أقدر أساعدك في إيه؟"),
])
def test_greeting_in_chat_is_friendly_without_support_card_or_ticket(page, phrase, lang, expected):
    endpoint = page.url.rstrip("/") + "/api/escalations"
    staff_headers = {"X-Role-Token": "demo:support"}
    before = page.request.get(endpoint, headers=staff_headers).json()["count"]
    reply = ask(page, phrase)
    assert reply.get_attribute("lang") == lang and expected in reply.inner_text()
    assert reply.locator(".esc").count() == 0
    assert page.request.get(endpoint, headers=staff_headers).json()["count"] == before


def test_arabic_query_shows_answer_citation_disclaimer_and_followups(page):
    msg = ask(page, "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟")
    assert "20 مليون" in msg.inner_text()
    pill = msg.locator(".pills .pill").first
    assert "القانون رقم 6 لسنة 2025، المادة 1" in pill.inner_text()
    assert pill.get_attribute("href").startswith("https://")
    assert "فتوى" in page.inner_text("#disclaimer")
    chips = msg.locator(".chips .chip")
    assert chips.count() == 1
    first_chip = chips.first.inner_text()
    n = page.locator("#messages .msg.bot").count()
    chips.first.click()
    page.wait_for_function("n => document.querySelectorAll('#messages .msg.bot').length > n && !document.querySelector('.typing')", arg=n)
    assert page.locator("#messages .msg.user .message-text").last.inner_text() == first_chip
    assert page.errors == [], page.errors


def test_internal_staff_mode_structured_output(page):
    switch_role(page, "admin")
    open_staff_tool(page, "chat")
    msg = ask(page, "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟")
    heads = msg.locator(".sect h4").all_inner_texts()
    assert heads == ["ملخص القرار", "الأهلية والنطاق", "نص مقترح للرد"]
    assert msg.locator(".sect ul li").count() >= 1
    copy_btn = msg.locator(".sect .actions button")
    assert "نسخ" in copy_btn.inner_text()
    copy_btn.click()
    page.wait_for_selector("#toast:not([hidden])")
    assert page.inner_text("#toast") == "تم النسخ"
    assert page.errors == [], page.errors


def test_pii_national_id_is_masked_and_warned(page):
    ask(page, "رقمي القومي %s وعايز أعرف غرامات التأخير" % ID)
    banner = page.locator("#piiBanner")
    assert banner.is_visible() and "151" in banner.inner_text()
    assert ID not in page.inner_text("#messages")
    assert "REDACTED" in page.locator("#messages .msg.user").last.inner_text()
    assert page.errors == [], page.errors


def test_knowledge_workflow_and_service_analytics(page):
    ask(page, "كام ضريبة التصرفات العقارية؟")
    assert page.locator("#tabs").is_hidden()
    switch_role(page, "admin")
    open_staff_tool(page, "analytics")
    page.wait_for_selector("#kpis .kpi")
    assert page.locator("#kpis .kpi").count() == 5
    assert int(page.locator("#kpis .kpi b").first.inner_text()) >= 1
    page.wait_for_selector("#topTopics li")
    page.wait_for_selector("#sysInfo li")
    assert "hashing" in page.inner_text("#sysInfo")
    page.click("#tabs button[data-tab=admin]")
    page.click("#addSource")
    page.click('[data-source-mode="kbForm"]')
    form = page.locator("#kbForm")
    form.locator("input[name=title_ar]").fill("حافز الطاقة الخضراء التجريبي")
    form.locator("input[name=title_en]").fill("Pilot green energy tax incentive")
    form.locator("input[name=effective_date]").fill("2026-01-01")
    form.locator("textarea[name=summary_en]").fill("Pilot incentive for solar rooftop projects registered in 2026.")
    form.locator(".source-advanced summary").click()
    form.locator("input[name=keywords_en]").fill("green energy, solar rooftop")
    form.locator("button[type=submit]").click()
    pid = "custom-pilot-green-energy-tax-incentive"
    row = page.locator(f'#kbList [data-id="{pid}"]')
    detail = page.locator("#sourceDialog")
    row.locator(".state-tag.draft").wait_for()
    detail.locator("#sourceEdit").click()
    edit = detail.locator("#sourceEditForm")
    edit.locator('[name="title_en"]').fill("Revised solar rooftop tax incentive")
    edit.locator('[name="source_reference_ar"]').fill("القرار ١٢٣")
    edit.locator('[name="expiry_date"]').fill("2025-01-01")
    edit.locator("button[type=submit]").click()
    detail.locator("#sourceMsg.source-error").wait_for()
    edit.locator('[name="expiry_date"]').fill("2030-01-01")
    edit.locator("button[type=submit]").click()
    detail.locator("#sourceEdit").wait_for()
    base_url = page.url.removesuffix("/data-editor")
    query = {"message": "Is there a solar rooftop green energy incentive?", "lang": "en"}
    assert page.request.post(base_url + "/api/chat", data=query).json()["topic_id"] != pid
    detail.get_by_role("button", name="إرسال للمراجعة").click()
    row.locator(".state-tag.review").wait_for()
    detail.locator(".source-close").click()
    page.fill("#kbSearch", "revised solar rooftop")
    assert page.locator("#kbList > li").count() == 1
    page.fill("#kbSearch", "القرار 123")
    assert page.locator("#kbList > li").count() == 1
    page.click("#kbReviewQueue")
    assert page.locator("#kbReviewQueue").get_attribute("aria-pressed") == "true"
    row.locator(".source-open").click()
    detail.get_by_role("button", name="نشر", exact=True).click()
    detail.locator(".state-tag.published").wait_for()
    detail.locator(".source-close").click()
    page.click("#kbClear")
    row.locator(".state-tag.published").wait_for()
    public_answer = page.request.post(base_url + "/api/chat", data=query).json()
    assert public_answer["topic_id"] is None and not public_answer["citations"]
    hits = page.request.get(base_url + "/api/search", params={"q": query["message"]}).json()["hits"]
    assert any(hit["id"] == pid and hit["title_en"] == "Revised solar rooftop tax incentive" for hit in hits)
    row.locator(".source-open").click()
    detail.get_by_role("button", name="وضع علامة تم الاستبدال").click()
    row.locator(".state-tag.superseded").wait_for()
    hits = page.request.get(base_url + "/api/search", params={"q": query["message"]}).json()["hits"]
    assert all(hit["id"] != pid for hit in hits)
    assert page.errors == [], page.errors


def test_upload_and_audio_controls_present(page):
    accept = page.get_attribute("#fileInput", "accept")
    for ext in (".txt", ".pdf", ".png", ".jpg", ".jpeg", ".webp"):
        assert ext in accept
    assert ".wav" in page.get_attribute("#audioInput", "accept")
    assert page.locator("#micBtn").is_hidden()
    page.click("#inputOptions summary")
    assert page.locator("#micBtn").is_visible()


def test_public_opens_directly_even_after_staff_sign_in(page):
    assert page.locator("#roleScreen").is_hidden()
    assert page.locator("#tabs").is_hidden()
    assert page.get_by_role("textbox", name="سؤالك الضريبي").is_visible()
    switch_role(page, "admin")
    open_staff_tool(page, "chat")
    ask(page, "What is stamp duty?")
    page.click(".public-link")
    assert page.locator("#roleScreen").is_hidden()
    assert page.locator("#tabs").is_hidden()
    assert page.locator("#embedSnippet").is_hidden()
    assert page.locator("#newChat").is_visible()
    assert page.locator("#chatSwitcher button").all_inner_texts() == ["محادثة بلا عنوان"]
    assert page.locator("#messages .msg").count() == 0


@pytest.mark.parametrize("width", [320, 390, 430])
@pytest.mark.parametrize("language", ["ar", "en"])
def test_mobile_reflow_and_accessible_composer(browser, server_url, width, language):
    ctx, page = _new_page(browser, server_url, viewport={"width": width, "height": 780})
    try:
        page.click(f"#langSeg button[data-ui={language}]")
        assert page.get_attribute("html", "dir") == ("rtl" if language == "ar" else "ltr")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        name = "سؤالك الضريبي" if language == "ar" else "Your tax question"
        assert page.get_by_role("textbox", name=name).is_visible()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement !== document.body")
        page.locator("#input").focus()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") == "sendBtn"
        page.locator("#input").fill("What are the conditions of the simplified tax regime?")
        page.locator("#input").press("Enter")
        page.locator("#messages .bot .source-section").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        page.set_viewport_size({"width": width, "height": 360})
        page.locator("#input").focus()
        page.locator("#sendBtn").scroll_into_view_if_needed()
        bounds = page.locator("#sendBtn").bounding_box()
        assert 0 <= bounds["y"] and bounds["y"] + bounds["height"] <= 360
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert not page.errors
    finally:
        ctx.close()


def test_zoomed_layout_and_accessibility_tree(page):
    session = page.context.new_cdp_session(page)
    session.send("Accessibility.enable")
    nodes = session.send("Accessibility.getFullAXTree")["nodes"]
    assert any(node.get("role", {}).get("value") == "textbox" and node.get("name", {}).get("value") == "سؤالك الضريبي"
               for node in nodes if not node["ignored"])
    page.set_viewport_size({"width": 640, "height": 450})
    page.evaluate("document.body.style.zoom = '2'")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert page.locator("#sendBtn").is_visible()


def test_public_support_and_staff_ticket_activity(page, server_url):
    question = "أريد التحدث مع موظف من فضلك لمتابعة طلبي"
    msg = ask(page, question)
    assert msg.get_by_role("link", name="اتصل على ١٦٣٩٥").get_attribute("href") == "tel:16395"
    assert msg.get_by_role("link", name="صفحة التواصل الرسمية").get_attribute("href").startswith("https://eta.gov.eg/")
    assert msg.locator(".esc pre").count() == 0
    link = msg.get_by_role("link", name="تابع حالة التذكرة")
    with page.expect_popup() as receipt_page:
        link.click()
    receipt = receipt_page.value
    receipt.locator("#receiptDetails .state-tag.new").wait_for()
    assert receipt.locator("#receiptDetails").get_by_text(question).count() == 0
    switch_role(page, "support")
    assert page.get_by_role("heading", name="صندوق دعم الممولين").is_visible()
    page.locator("#ticketList button", has_text=question).first.click()
    ticket = page.locator("#ticketDetail")
    ticket.get_by_role("button", name="استلم التذكرة").click()
    ticket.get_by_label("ملاحظة داخلية").fill("تم توضيح الإجراء للممول")
    ticket.get_by_role("button", name="تسجيل الحل").click()
    ticket.locator(".activity li", has_text="تم توضيح الإجراء للممول").wait_for()
    assert "تم الحل" in ticket.inner_text()
    receipt.locator("#refreshReceipt").click()
    receipt.locator("#receiptDetails .state-tag.resolved").wait_for()
    receipt.close()
    switch_role(page, "admin")
    assert page.locator("#tabs button[data-tab=tickets]").is_hidden()
    assert page.request.get(server_url + "/api/escalations", headers={"X-Role-Token": "demo:admin"}).status == 403
    assert page.errors == [], page.errors


def test_single_assistant_tab_multi_turn_and_new_conversation(page):
    from app.main import store
    from app.official import document_to_package

    corpus = Path(__file__).resolve().parents[1] / "data" / "official_corpus.json"
    stamp_source = next(doc for doc in json.loads(corpus.read_text(encoding="utf-8"))["documents"]
                        if doc["id"] == "eta-law-no-111-of-1980")
    store.upsert_package(document_to_package(stamp_source))
    assert page.locator("#tabs button[data-tab=aichat]").count() == 0 and page.locator("#tab-aichat").count() == 0
    first = ask(page, "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟")
    assert "20 مليون" in first.inner_text() and first.locator(".pills .pill").count() >= 1
    assert first.locator(".pills .pill").first.inner_text().startswith("[1]")
    second = ask(page, "الضريبة العقارية")
    assert "تقصد الضريبة السنوية على العقارات المبنية" in second.inner_text()
    assert second.locator(".pills .pill").count() == 0 and "2.5%" not in second.inner_text()
    transfer = ask(page, "التانية")
    assert "2.5%" in transfer.inner_text()
    links = transfer.locator(".pills a.pill").evaluate_all("links => links.map(link => link.href)")
    assert links == [
        "https://eta.gov.eg/sites/default/files/2026-08/law.no_.151.of_.2026.pdf#page=2",
        "https://eta.gov.eg/sites/default/files/2026-08/law.no_.149.150.151.of_.2026.retractation.pdf#page=2",
    ]
    assert page.locator("#messages .msg.user").count() == 3
    page.click("#newChat")
    assert page.locator("#messages .msg.user").count() == 0
    stamp = ask(page, "ايه تفاصيل قانون ضريبة الدمغة ؟")
    source_url = stamp.locator(".pills a.pill").first.get_attribute("href")
    simplified = ask(page, "اشرحلي بطريقة أسهل")
    assert "ببساطة" in simplified.inner_text()
    assert simplified.locator(".pills a.pill").first.get_attribute("href") == source_url
    page.click("#newChat")
    assert "تحب أبسّط لك إيه" in ask(page, "اشرحلي بطريقة مبسطة أكتر").inner_text()
    assert page.errors == [], page.errors


def test_admin_upload_and_superadmin_dashboard(page, tmp_path):
    switch_role(page, "admin")
    assert page.inner_text("#roleName") == "محرّر البيانات"
    page.click("#langSeg button[data-ui=en]")
    assert page.inner_text("#roleName") == "Data Editor"
    page.click("#langSeg button[data-ui=ar]")
    assert page.locator("#devBanner").is_visible()
    f = tmp_path / "ui-upload.pdf"
    pdf = page.context.new_page()
    pdf.set_content("<p>Pilot hydrogen workshop incentive. Registered hydrogen workshops pay a reduced fee during the pilot year.</p>")
    pdf.pdf(path=str(f))
    pdf.close()
    page.click("#addSource")
    page.set_input_files("#upFile", str(f))
    page.fill("#upForm input[name=title]", "Pilot hydrogen workshop incentive")
    page.click("#upBtn")
    row = page.locator("#kbList li", has_text="Pilot hydrogen workshop incentive")
    row.locator(".state-tag.draft").wait_for()
    pid = row.get_attribute("data-id")
    detail = page.locator("#sourceDialog")
    detail.locator("#sourceText").wait_for()
    assert pid.startswith("admin-") and "hydrogen workshops pay" in detail.locator("#sourceText").inner_text()
    assert "ui-upload.pdf" in detail.locator("#sourceFacts").inner_text()
    detail.locator("#sourceEdit").click()
    edit = detail.locator("#sourceEditForm")
    assert edit.locator('[name="details_en"]').is_hidden()
    edit.locator('[name="effective_date"]').fill("2026-03-01")
    edit.locator('[name="source_reference_en"]').fill("Pilot notice 27")
    edit.locator("button[type=submit]").click()
    detail.locator("#sourceEdit").wait_for()
    detail.get_by_role("button", name="إرسال للمراجعة").click()
    detail.get_by_role("button", name="نشر", exact=True).click()
    detail.locator(".state-tag.published").wait_for()
    base_url = page.url.removesuffix("/data-editor")
    answer = page.request.post(base_url + "/api/chat", data={"message": "Is there a hydrogen workshop incentive?", "lang": "en"}).json()
    assert answer["topic_id"] is None and not answer["citations"]
    hits = page.request.get(base_url + "/api/search", params={"q": "hydrogen workshop incentive"}).json()["hits"]
    assert any(hit["id"] == pid for hit in hits)
    detail.locator(".source-close").click()
    switch_role(page, "superadmin")
    page.wait_for_selector("#tab-stats.active #stKpis .kpi", state="visible")
    assert page.locator("#tab-admin").is_hidden()
    assert page.locator("#stSeries svg rect").count() >= 7
    page.click("#periodSeg button[data-period=year]")
    page.wait_for_function("() => document.querySelectorAll('#stSeries svg rect.bq').length === 12")
    page.wait_for_selector("#stRoles .hbar")
    assert "محرّر البيانات" in page.inner_text("#stRoles")
    assert page.errors == [], page.errors


def test_data_editor_replacement_history_and_search_readiness(page, server_url):
    api = server_url + "/api/knowledge"
    original = page.request.post(api, data={"title_en": "Amber relay filing guide", "summary_en": "Amber relay import filing guidance.",
                                           "effective_date": "2026-08-01", "draft": True}).json()["id"]
    for status in ("review", "published"):
        assert page.request.patch(f"{api}/{original}/status", data={"status": status}).ok

    switch_role(page, "admin")
    page.click("#langSeg button[data-ui=en]")
    old_row = page.locator(f'#kbList li[data-id="{original}"]')
    old_row.locator(".search-ready").wait_for()
    old_row.locator(".source-open").click()
    detail = page.locator("#sourceDialog")
    detail.get_by_role("button", name="Replace source").click()
    add = page.locator("#addSourceDialog")
    assert "Amber relay filing guide" in add.locator("#replacementTarget").inner_text()
    add.get_by_role("button", name="Enter manually").click()
    form = add.locator("#kbForm")
    form.locator('[name="title_en"]').fill("Revised amber relay guide")
    form.locator('[name="effective_date"]').fill("2026-09-01")
    form.locator('[name="summary_en"]').fill("Revised filing instructions for amber relays.")
    form.locator("button[type=submit]").click()
    history = detail.locator("#sourceHistory")
    history.get_by_text("Replacement draft created").wait_for()
    detail.locator(".search-inactive").wait_for()
    history.get_by_role("button", name="Amber relay filing guide").click()
    detail.locator(".search-ready").wait_for()
    history.get_by_role("button", name="Revised amber relay guide").click()
    detail.get_by_role("button", name="Submit for review").click()
    detail.get_by_role("button", name="Publish replacement").click()
    history.get_by_text("Replacement published", exact=True).wait_for()
    detail.locator(".search-ready").wait_for()
    history.get_by_role("button", name="Amber relay filing guide").click()
    detail.locator(".state-tag.superseded").wait_for()
    detail.locator(".search-inactive").wait_for()
    page.reload()
    old_row.locator(".search-inactive").wait_for()
    old_row.locator(".source-open").click()
    history.get_by_text("Replacement published", exact=True).wait_for()
    assert page.errors == [], page.errors


def test_data_editor_duplicate_notice_metadata_and_bilingual_preview(page, server_url):
    switch_role(page, "admin")
    page.click('#langSeg button[data-ui="en"]')
    page.set_viewport_size({"width": 390, "height": 844})
    add = page.locator("#addSourceDialog")
    source = page.locator("#sourceDialog")
    text = ("Ministerial Decree No. 992 of 2026\nEffective date: 18 April 2026\n"
            "Cobalt distillery levy discount applies to registered exporters.\n"
            "خصم رسوم معمل الكوبالت للمصدرين المسجلين.").encode()

    def import_file(name):
        page.click("#addSource")
        add.locator("#upFile").set_input_files({"name": name, "mimeType": "text/plain", "buffer": text})
        add.locator("#upBtn").click()

    import_file("workshop-draft.txt")
    source.locator("#sourceEdit").click()
    source.locator("#suggestSourceMetadata").click()
    suggestion = source.locator("#sourceMetadataList li").filter(has_text="18 April 2026").filter(has_text="2026-04-18")
    suggestion.get_by_role("button", name="Use suggestion · Effective").click()
    assert source.locator('#sourceEditForm [name="effective_date"]').input_value() == "2026-04-18"
    source.locator('#sourceEditForm button[type="submit"]').click()
    source.locator("#draftRetrieval summary").click()
    source.locator('#draftRetrievalForm [name="ar"]').fill("خصم رسوم معمل الكوبالت")
    source.locator('#draftRetrievalForm [name="en"]').fill("Cobalt distillery levy discount")
    source.get_by_role("button", name="Test questions").click()
    results = source.locator("#draftRetrievalResults")
    results.get_by_text("Draft rank 1", exact=True).first.wait_for()
    assert results.get_by_text("Draft rank 1", exact=True).count() == 2
    assert results.get_by_text("This draft", exact=False).count() == 2
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    source.locator(".source-close").click()
    with page.expect_response(lambda response: response.url.endswith("/api/admin/upload") and response.status == 409) as duplicate:
        import_file("renamed-workshop-draft.txt")
    assert duplicate.value.json()["detail"]["error"] == "duplicate_source"
    add.get_by_role("heading", name="Matching sources").wait_for()
    add.get_by_role("button", name="workshop-draft", exact=True).click()
    source.get_by_role("heading", name="workshop-draft", exact=True).wait_for()
    assert add.is_hidden()
    assert all(error == "console: Failed to load resource: the server responded with a status of 409 (Conflict)" for error in page.errors), page.errors


def _speech_like_wav(path, seconds_on=1.2, seconds_off=2.5, rate=48000):
    import math
    import struct
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        on = b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 220 * i / rate) * (0.6 + 0.4 * math.sin(2 * math.pi * 3 * i / rate))))
                      for i in range(int(rate * seconds_on)))
        w.writeframes(on + b"\x00\x00" * int(rate * seconds_off))


@pytest.fixture
def server_recognition(monkeypatch):
    from app import asr

    monkeypatch.setattr(asr, "status", lambda: {"enabled": True, "provider": "test"})


@pytest.mark.parametrize(("lang", "unavailable"), [
    ("en", "This conversation is unavailable."),
    ("ar", "المحادثة غير متاحة."),
])
def test_call_recovers_from_unavailable_saved_chat(browser, server_url, lang, unavailable):
    context = browser.new_context()
    context.add_init_script("""if (!localStorage.getItem('tax02.chats.public')) {
      const session = 'ses-' + 'a'.repeat(32);
      localStorage.setItem('tax02.chats.public', JSON.stringify({active: session,
        items: [{session, title: 'Saved conversation'}]}));
    }
    window.SpeechRecognition = class {
      start() { window.activeRecognition = this; }
      abort() {}
    };""")
    try:
        page = context.new_page()
        page.goto(server_url + "/?lang=" + lang)
        page.locator("#chatHistoryStatus").filter(has_text=unavailable).wait_for()
        page.click("#callBtn")
        page.locator("#toast").filter(has_text=unavailable).wait_for()
        assert page.locator("#callPanel").is_hidden()
        page.click("#chatHistoryButton")
        assert page.locator("#input").is_enabled()
        assert page.get_by_role("button", name="Saved conversation").count() == 1
        page.click("#callBtn")
        page.wait_for_function("() => Boolean(window.activeRecognition)")
        assert page.locator("#callPanel").is_visible()
    finally:
        context.close()


@pytest.mark.parametrize(("lang", "locale", "question"), [
    ("en", "en-US", "What is the property transfer tax rate?"),
    ("ar", "ar-EG", "نسبة ضريبة التصرفات العقارية كام؟"),
])
def test_browser_voice_submits_transcript_and_displays_official_citations(browser, server_url, lang, locale, question):
    context = browser.new_context()
    context.add_init_script("""window.SpeechRecognition = class {
      start() { window.activeRecognition = this; }
      abort() {}
    };""")
    try:
        page = context.new_page()
        with page.expect_response(lambda response: response.url.endswith("/api/health")):
            page.goto(server_url + "/?lang=" + lang)
        typed = ask(page, question)
        expected_links = typed.locator(".pills a").evaluate_all("links => links.map(link => link.href)")
        assert expected_links
        expected_answer = typed.locator(".answer-body").inner_text()
        page.click("#newChat")
        page.click("#inputOptions summary")
        page.click("#callBtn")
        page.wait_for_function("() => Boolean(window.activeRecognition)")
        assert page.evaluate("window.activeRecognition.lang") == locale
        with page.expect_request(lambda request: request.url.endswith("/api/voice/turn")) as turn:
            page.evaluate("""text => {
                const result = [{transcript: text}]; result.isFinal = true;
                const recognition = window.activeRecognition;
                recognition.onresult({results: [result]}); recognition.onend();
            }""", question)
        body = turn.value.post_data or ""
        assert 'name="text"' in body and 'name="file"' not in body
        answer = page.locator("#messages .msg.bot .answer-body").last
        answer.wait_for()
        assert answer.inner_text() == expected_answer
        assert page.locator("#messages .msg.bot").last.locator(".pills a").evaluate_all(
            "links => links.map(link => link.href)") == expected_links
        page.click("#endCallBtn")
    finally:
        context.close()


@pytest.mark.usefixtures("server_recognition")
def test_browser_voice_escalation_reaches_support_inbox(browser, server_url, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app import asr, tts
    from test_llm_voice import wav_bytes

    phrase = "I want to talk to a human agent about this test voice call"
    monkeypatch.setattr(asr, "transcribe_detailed", lambda *args: {
        "text": phrase, "language": "en", "provider": "test", "model": "fixture",
    })
    monkeypatch.setattr(tts, "synthesize", lambda *args: {
        "engine": "test", "model": "fixture", "format": "wav", "audio": wav_bytes(),
    })
    mic = tmp_path / "support-mic.wav"
    _speech_like_wav(mic)
    voice_browser = _launch(SimpleNamespace(chromium=browser.browser_type),
                            ("--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                             f"--use-file-for-fake-audio-capture={mic}"))
    try:
        context = voice_browser.new_context(permissions=["microphone"])
        caller = context.new_page()
        caller.goto(server_url + "/?lang=en")
        caller.locator("#callBtn").click()
        caller.locator("#messages .ticket-confirmation").first.wait_for(timeout=30000)
        caller.locator("#endCallBtn").click()
        inbox = context.new_page()
        inbox.goto(server_url + "/support?lang=en")
        inbox.locator("#roleDevNote:not([hidden])").wait_for()
        inbox.locator("#tokenForm button").click()
        inbox.locator("#ticketList button", has_text=phrase).first.click()
        inbox.locator("#ticketDetail").get_by_text("Voice call", exact=True).wait_for()
    finally:
        voice_browser.close()


@pytest.mark.usefixtures("server_recognition")
def test_call_waits_for_sustained_voice_after_isolated_mic_spikes(browser, server_url):
    from types import SimpleNamespace

    call_browser = _launch(SimpleNamespace(chromium=browser.browser_type),
                           ("--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"))
    try:
        page = call_browser.new_page(permissions=["microphone"])
        page.add_init_script("""window.micFrames = 0;
            AnalyserNode.prototype.getFloatTimeDomainData = function (buffer) {
                const spike = ++window.micFrames % 5 === 0;
                buffer.fill(spike || window.testSpeaking ? 0.2 : 0);
            };""")
        page.goto(server_url)
        page.click("#callBtn")
        page.wait_for_function("window.micFrames >= 20")
        assert page.locator("#callPanel").get_attribute("data-phase") == "listening"
        assert page.evaluate("!window.__voiceEvents.some(e => e.type === 'speech_start')")
        page.evaluate("window.testSpeaking = true")
        page.wait_for_function("window.__voiceEvents.some(e => e.type === 'speech_start')")
        assert page.locator("#callPanel").get_attribute("data-phase") == "hearing"
        page.click("#endCallBtn")
    finally:
        call_browser.close()


@pytest.mark.parametrize(("lang", "question", "reply", "match", "recap_heading", "greeting"), [
    ("en", "What are the conditions of the simplified tax regime for small businesses?",
     "The simplified regime covers turnover up to EGP 20 million [1]. Rates are tiered by turnover [1].",
     "turnover", "What we discussed", False),
    ("ar", "إيه شروط النظام الضريبي المبسط للمشروعات الصغيرة؟",
     "النظام المبسط يشمل المشروعات الصغيرة وفق حدود حجم الأعمال [1]. راجع الشروط في المصدر [1].",
     "النظام الضريبي المبسط", "ما ناقشناه", False),
    ("en", "HI", "", "Hey! How can I help?", "ملخص المكالمة", True),
    ("ar", "سلامو عليكو", "", "وعليكم السلام! أهلًا بيك. أقدر أساعدك في إيه؟", "ملخص المكالمة", True),
])
@pytest.mark.usefixtures("server_recognition")
def test_voice_call_with_fake_microphone_end_to_end(browser, server_url, tmp_path, monkeypatch,
                                                    lang, question, reply, match, recap_heading, greeting):
    """Play fake microphone input through ASR, the reviewed answer policy, and browser playback."""
    import app.main as main
    from app import asr, tts
    from test_llm_voice import StreamLLM, wav_bytes

    ticket_count = len(main.store.list_tickets())
    monkeypatch.setattr(main.assistant, "adapter", StreamLLM(reply))
    monkeypatch.setattr(asr, "transcribe_detailed", lambda d, f, l: {"text": question,
                                                                    "language": lang, "provider": "groq", "model": "whisper-large-v3-turbo", "duration": 1.2})
    monkeypatch.setattr(tts, "synthesize", lambda text, lang: {"engine": "groq", "model": "m", "format": "wav", "audio": wav_bytes(0.3)})
    wav = tmp_path / "mic.wav"
    _speech_like_wav(wav)
    from types import SimpleNamespace
    b = _launch(SimpleNamespace(chromium=browser.browser_type),
                ("--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                 "--use-file-for-fake-audio-capture=%s" % wav, "--autoplay-policy=no-user-gesture-required"))
    if True:
        ctx = b.new_context(locale="en-US")
        ctx.add_init_script("try { localStorage.setItem('tax02.role', 'customer'); } catch (e) {}")
        ctx.grant_permissions(["microphone"], origin=server_url)
        ctx.add_init_script("""const captureCallMic = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
            navigator.mediaDevices.getUserMedia = async (constraints) => {
                const stream = await captureCallMic(constraints);
                window.testCallTrack = stream.getAudioTracks()[0];
                return stream;
            };""")
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(server_url + f"/?lang={'ar' if greeting else lang}")
        pg.wait_for_selector("#input")
        assert pg.locator("#callPanel").is_hidden() and pg.locator("#pttBtn").is_hidden()
        pg.click("#inputOptions summary")
        pg.click("#callBtn")
        pg.wait_for_selector("#callPanel:not([hidden])")
        assert pg.get_attribute("#callBtn", "aria-expanded") == "true"
        assert pg.locator("header #callPanel").is_visible()
        assert pg.locator("#messages").is_visible()
        pg.wait_for_function("""text => document.querySelector('#callPanel').dataset.phase === 'speaking'
            && [...document.querySelectorAll('#messages .bot')].some(node => node.textContent.includes(text))""", arg=match, timeout=40000)
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'turn_end').length >= 2", timeout=60000)
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'audio_end').length >= 2", timeout=30000)
        ev = pg.evaluate("window.__voiceEvents")
        types = [e["type"] for e in ev]
        assert "speech_start" in types and "utterance_end" in types and "transcript" in types
        assert types.index("transcript") < types.index("audio_play") < types.index("audio_end")
        answer = next(e for e in ev if e["type"] == "answer")
        assert answer["answered_by"] == ("conversation" if greeting else "verified-source")
        bot = pg.locator("#messages .msg.bot").last
        assert "openai/gpt-oss-120b" not in bot.inner_text()
        if greeting:
            assert bot.get_attribute("lang") == lang and match in bot.inner_text()
            assert bot.locator(".esc, .pills").count() == 0
            assert len(main.store.list_tickets()) == ticket_count
        else:
            assert bot.locator(".pills .pill").count() >= 1
        assert question in pg.locator("#messages .msg.user").last.inner_text()
        assert pg.locator("#callStatus").is_visible()
        pg.click("#callMute")
        assert pg.get_attribute("#callMute", "aria-pressed") == "true"
        assert pg.evaluate("window.testCallTrack.enabled") is False
        pg.click("#callMute")
        assert pg.evaluate("window.testCallTrack.enabled") is True
        pg.click("#endCallBtn")
        pg.wait_for_selector("#callPanel", state="hidden")
        assert pg.get_attribute("#callBtn", "aria-expanded") == "false"
        assert pg.evaluate("window.testCallTrack.readyState") == "ended"
        recap = pg.locator("#messages .call-recap")
        assert recap.count() == 1
        assert recap_heading in recap.inner_text()
        if not greeting:
            assert recap.locator("a[href^='https://']").count() >= 1
        assert errors == [], errors
        ctx.close()
        b.close()



@pytest.mark.usefixtures("server_recognition")
def test_voice_call_stays_open_for_two_turns_even_when_websocket_is_unavailable(browser, server_url, tmp_path, monkeypatch):
    """The browser plays the reviewed answer over HTTP when WebSocket is unavailable."""
    import app.main as main
    from app import asr, tts
    from test_llm_voice import StreamLLM, wav_bytes

    monkeypatch.setattr(main.assistant, "adapter", StreamLLM("The simplified regime covers turnover up to EGP 20 million [1]. Rates are tiered by turnover [1]."))
    monkeypatch.setattr(asr, "transcribe_detailed", lambda d, f, l: {"text": "What are the conditions of the simplified tax regime for small businesses?",
                                                                    "language": "en", "provider": "groq", "model": "whisper-large-v3-turbo", "duration": 1.2})
    monkeypatch.setattr(tts, "synthesize", lambda text, lang: {"engine": "groq", "model": "m", "format": "wav", "audio": wav_bytes(0.3)})
    wav = tmp_path / "mic.wav"
    _speech_like_wav(wav)
    from types import SimpleNamespace
    b = _launch(SimpleNamespace(chromium=browser.browser_type),
                ("--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                 "--use-file-for-fake-audio-capture=%s" % wav, "--autoplay-policy=no-user-gesture-required"))
    if True:
        ctx = b.new_context(locale="en-US")
        ctx.add_init_script("try { localStorage.setItem('tax02.role', 'customer'); } catch (e) {}")
        ctx.grant_permissions(["microphone"], origin=server_url)
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        # simulate a server / network without WebSocket support: the socket closes right after it is created
        ctx.add_init_script("window.WebSocket = function () { var o = {}; setTimeout(function () { o.onclose && o.onclose({ code: 1006 }); }, 30); return o; };")
        pg.set_viewport_size({"width": 390, "height": 844})
        pg.goto(server_url + "/?lang=en")
        pg.wait_for_selector("#input")
        assert pg.locator("#callPanel").is_hidden() and pg.locator("#pttBtn").is_hidden()
        pg.click("#inputOptions summary")
        pg.click("#callBtn")
        pg.wait_for_selector("#callPanel:not([hidden])")
        assert pg.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        assert pg.locator("#callPanel").bounding_box()["y"] < pg.locator("#messages").bounding_box()["y"]
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'turn_end').length >= 2", timeout=60000)
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'audio_end').length >= 2", timeout=30000)
        ev = pg.evaluate("window.__voiceEvents")
        types = [e["type"] for e in ev]
        assert "http_mode" in types and "ws_open" not in types  # fell back to turn-by-turn HTTP instead of ending the call
        assert pg.locator("#callPanel").is_visible() and "call_end" not in types  # still open after 2 turns
        assert types.count("transcript") >= 2 and types.count("audio_play") >= 2
        assert types.index("transcript") < types.index("audio_play") < types.index("audio_end")
        answer = next(e for e in ev if e["type"] == "answer")
        assert answer["answered_by"] == "verified-source"
        bot = pg.locator("#messages .msg.bot").last
        assert "openai/gpt-oss-120b" not in bot.inner_text() and bot.locator(".pills .pill").count() >= 1
        assert "small businesses" in pg.locator("#messages .msg.user").last.inner_text()
        assert pg.locator("#callStatus").is_visible()
        pg.click("#endCallBtn")
        pg.wait_for_selector("#callPanel", state="hidden")
        assert pg.locator("#messages .call-recap").count() == 1
        assert errors == [], errors
        ctx.close()
        b.close()


@pytest.mark.usefixtures("server_recognition")
def test_arabic_call_permission_denied_restores_chat(browser, server_url):
    ctx = browser.new_context(viewport={"width": 320, "height": 700})
    try:
        ctx.add_init_script("navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('Denied', 'NotAllowedError'); };")
        pg = ctx.new_page()
        pg.goto(server_url + "/?lang=ar")
        pg.get_by_role("button", name="تحدّث مع يُسْر").click()
        pg.wait_for_selector("#toast:not([hidden])")
        assert pg.locator("#callPanel").is_hidden()
        assert pg.locator("#input").is_enabled()
        assert pg.locator("#messages .call-recap").count() == 0
        assert pg.evaluate("document.documentElement.scrollWidth === innerWidth")
    finally:
        ctx.close()


@pytest.mark.usefixtures("server_recognition")
def test_voice_interruption_discards_late_reply_and_preserves_open_question(browser, server_url):
    ctx = browser.new_context()
    try:
        ctx.add_init_script("""window.interruptLevel = 0;
            navigator.mediaDevices.getUserMedia = async () => new MediaStream();
            window.AudioContext = class {
                createMediaStreamSource() { return {connect() {}}; }
                createAnalyser() { return {getFloatTimeDomainData(data) { data.fill(window.interruptLevel); }}; }
                close() { return Promise.resolve(); }
            };
            window.MediaRecorder = class {
                start() { this.state = 'recording'; }
                stop() { this.state = 'inactive'; }
            };
            window.Audio = class {
                play() { this.onplaying(); return Promise.resolve(); }
                pause() { window.callAudioPaused = true; }
            };
            window.WebSocket = class {
                constructor() {
                    this.readyState = 1;
                    window.fakeVoice = this;
                    setTimeout(() => this.emit({type: 'ready'}), 0);
                }
                send(message) {
                    const packet = JSON.parse(message);
                    if (packet.type === 'start') window.testTurn = packet;
                }
                close() {}
                emit(packet) { this.onmessage({data: JSON.stringify(packet)}); }
            };""")
        pg = ctx.new_page()
        pg.goto(server_url + "/?lang=en")
        pg.click("#callBtn")
        pg.wait_for_function("window.testTurn")
        pg.click(".call-preferences summary")
        pg.check("#callAutoInterrupt")
        original = pg.evaluate("window.testTurn")
        pg.evaluate("""(turn) => {
            const emit = (packet) => window.fakeVoice.emit({...packet, call_id: turn.call_id, turn_id: turn.turn_id});
            emit({type: 'transcript', text: 'How do I file an amendment?', language: 'en'});
            emit({type: 'delta', text: 'Here is the current guidance.'});
            emit({type: 'audio', seq: 0, data: 'AA=='});
            window.interruptLevel = .2;
        }""", original)
        pg.wait_for_function("old => window.callAudioPaused && window.testTurn.turn_id !== old", arg=original["turn_id"])
        pg.evaluate("""(turn) => window.fakeVoice.emit({type: 'answer', call_id: turn.call_id, turn_id: turn.turn_id,
            response: {answer: 'This reply was interrupted.', lang: 'en'}})""", original)
        assert "This reply was interrupted." not in pg.inner_text("#messages")
        pg.click("#endCallBtn")
        recap = pg.locator(".call-recap")
        assert recap.count() == 1
        assert "Open questions" in recap.inner_text()
        assert "How do I file an amendment?" in recap.inner_text()
    finally:
        ctx.close()

