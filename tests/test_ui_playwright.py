"""Real headless-browser end-to-end tests of the bilingual web UI (Playwright + Chromium/Chrome).

Boots the FastAPI app with uvicorn on a free local port and drives it like a user.
Skipped automatically when Playwright or a Chromium-based browser is not available.
Install: pip install playwright && python -m playwright install chromium
(or set PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome to reuse a system browser).
"""
import os
import shutil
import socket
import threading
import time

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


def _new_page(browser, server_url, role="customer"):
    ctx = browser.new_context(locale="ar-EG", viewport={"width": 1366, "height": 900})
    if role:  # a returning user: the role choice is remembered in localStorage
        ctx.add_init_script("try { localStorage.setItem('tax02.role', '%s'); } catch (e) {}" % role)
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=server_url)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("console", lambda m: pg.errors.append("console: " + m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: pg.errors.append("pageerror: %s" % e))
    pg.goto(server_url + "/")
    pg.wait_for_selector("#messages .msg.bot")
    return ctx, pg


@pytest.fixture()
def page(browser, server_url):
    ctx, pg = _new_page(browser, server_url)
    yield pg
    ctx.close()


def switch_role(page, role):
    page.click("#switchRole")
    page.wait_for_selector("#roleScreen:not([hidden])")
    page.click("#roleCards .rolecard[data-role=%s]" % role)
    page.wait_for_selector("#roleScreen", state="hidden")


def ask(page, text):
    before = page.locator("#messages .msg.bot").count()
    page.fill("#input", text)
    page.click("#sendBtn")
    page.wait_for_function("n => document.querySelectorAll('#messages .msg.bot').length > n && !document.querySelector('.typing')", arg=before)
    return page.locator("#messages .msg.bot").last


def test_initial_load_is_arabic_rtl_without_errors(page):
    assert page.get_attribute("html", "dir") == "rtl" and page.get_attribute("html", "lang") == "ar"
    assert page.inner_text("h1") == "مساعد التيسيرات الضريبية الذكي"
    assert page.locator("#presets .preset").count() == 8
    assert "فتوى" in page.inner_text("#disclaimer")
    page.wait_for_selector("#deadlines .dl")
    page.wait_for_timeout(300)
    assert page.errors == [], page.errors


def test_language_toggle_ltr_and_back(page):
    page.click("#langSeg button[data-ui=en]")
    assert page.get_attribute("html", "dir") == "ltr"
    assert page.inner_text("h1") == "Smart Tax Facilitation Assistant"
    assert page.get_attribute("#input", "placeholder").startswith("Ask about")
    page.click("#langSeg button[data-ui=ar]")
    assert page.get_attribute("html", "dir") == "rtl"
    assert page.inner_text("h1") == "مساعد التيسيرات الضريبية الذكي"
    assert page.errors == [], page.errors


def test_arabic_query_shows_answer_citation_disclaimer_and_followups(page):
    msg = ask(page, "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟")
    assert "20 مليون" in msg.inner_text()
    pill = msg.locator(".pills .pill").first
    assert "السريان 2025-01-01" in pill.inner_text()
    assert pill.get_attribute("href").startswith("https://")
    assert "فتوى" in page.inner_text("#disclaimer")
    chips = msg.locator(".chips .chip")
    assert chips.count() == 3
    first_chip = chips.first.inner_text()
    n = page.locator("#messages .msg.bot").count()
    chips.first.click()
    page.wait_for_function("n => document.querySelectorAll('#messages .msg.bot').length > n && !document.querySelector('.typing')", arg=n)
    assert page.locator("#messages .msg.user").last.inner_text() == first_chip
    assert page.errors == [], page.errors


def test_internal_staff_mode_structured_output(page):
    page.click("#modeSeg button[data-mode=internal]")
    assert "موظفي خدمات المستثمرين" in page.inner_text("#modeHint")
    msg = ask(page, "كيف أنهي نزاعًا ضريبيًا عن سنوات سابقة؟")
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


def test_admin_console_analytics_and_live_hot_add(page):
    ask(page, "ازاي أتعفى من غرامات التأخير؟")
    assert page.locator("#tabs button[data-tab=admin]").is_hidden()  # customers never see the admin console
    switch_role(page, "admin")
    page.click("#tabs button[data-tab=admin]")
    page.wait_for_selector("#kpis .kpi")
    assert page.locator("#kpis .kpi").count() == 5
    assert int(page.locator("#kpis .kpi b").first.inner_text()) >= 1
    page.wait_for_selector("#topTopics li")
    page.wait_for_selector("#sysInfo li")
    sys_text = page.inner_text("#sysInfo")
    assert "hashing" in sys_text and "dense-vector" in sys_text
    form = page.locator("#kbForm")
    form.locator("input[name=title_ar]").fill("حافز الطاقة الخضراء التجريبي")
    form.locator("input[name=title_en]").fill("Pilot green energy tax incentive")
    form.locator("input[name=effective_date]").fill("2026-01-01")
    form.locator("textarea[name=summary_en]").fill("Pilot incentive for solar rooftop projects registered in 2026.")
    form.locator("input[name=keywords_en]").fill("green energy, solar rooftop")
    form.locator("button[type=submit]").click()
    page.wait_for_function("() => document.querySelector('#kbMsg').textContent.length > 0")
    assert "تمت الإضافة" in page.inner_text("#kbMsg")
    page.wait_for_selector("#kbTable tbody tr:has-text('custom-pilot-green-energy-tax-incentive')")
    page.click("#tabs button[data-tab=chat]")
    msg = ask(page, "Is there a solar rooftop green energy incentive?")
    assert "Pilot green energy tax incentive" in msg.inner_text()
    page.request.delete(page.url.rstrip("/") + "/api/knowledge/custom-pilot-green-energy-tax-incentive")
    assert page.errors == [], page.errors


def test_upload_and_audio_controls_present(page):
    accept = page.get_attribute("#fileInput", "accept")
    for ext in (".txt", ".pdf", ".png", ".jpg", ".jpeg", ".webp"):
        assert ext in accept
    assert ".wav" in page.get_attribute("#audioInput", "accept")
    assert page.locator("#micBtn").is_visible()


def test_role_screen_on_first_open_then_remembered(browser, server_url):
    ctx, pg = _new_page(browser, server_url, role=None)
    try:
        pg.wait_for_selector("#roleScreen:not([hidden])")
        assert pg.locator("#roleCards .rolecard").count() == 3
        assert "عميل" in pg.inner_text("#roleCards") and "مسؤول أعلى" in pg.inner_text("#roleCards")
        assert pg.locator("#roleDevNote").is_visible()  # tests run without ADMIN_TOKEN / SUPERADMIN_TOKEN
        pg.click("#roleLangSeg button[data-ui=en]")
        assert pg.get_attribute("html", "dir") == "ltr" and "Super Admin" in pg.inner_text("#roleCards")
        pg.click("#roleCards .rolecard[data-role=customer]")
        pg.wait_for_selector("#roleScreen", state="hidden")
        assert pg.evaluate("localStorage.getItem('tax02.role')") == "customer"
        assert pg.locator("#tabs button[data-tab=aichat]").count() == 0  # merged into the Assistant tab
        assert pg.locator("#callBtn").is_visible() and pg.locator("#newChat").is_visible()
        assert pg.locator("#tabs button[data-tab=stats]").is_hidden() and pg.locator("#devBanner").is_hidden()
        pg.reload()
        pg.wait_for_selector("#messages .msg.bot")
        pg.wait_for_timeout(300)
        assert pg.locator("#roleScreen").is_hidden()
        assert pg.errors == [], pg.errors
    finally:
        ctx.close()


def test_single_assistant_tab_multi_turn_and_new_conversation(page):
    assert page.locator("#tabs button[data-tab=aichat]").count() == 0 and page.locator("#tab-aichat").count() == 0
    first = ask(page, "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟")
    assert "20 مليون" in first.inner_text() and first.locator(".pills .pill").count() >= 1
    assert first.locator(".pills .pill").first.inner_text().startswith("[1]")
    second = ask(page, "وما هي نسب الضريبة؟")
    assert second.locator(".pills .pill").count() >= 1  # follow-up re-ran retrieval with the conversation context
    greet = ask(page, "مرحبا")
    assert "لم أستلم سؤالًا واضحًا" not in greet.inner_text()  # greetings are answered, not rejected
    assert page.locator("#messages .msg.user").count() == 3
    page.click("#newChat")
    assert page.locator("#messages .msg.user").count() == 0
    assert page.errors == [], page.errors


def test_admin_upload_and_superadmin_dashboard(page, tmp_path):
    switch_role(page, "admin")
    assert page.locator("#devBanner").is_visible()
    page.click("#tabs button[data-tab=admin]")
    f = tmp_path / "ui-upload.txt"
    f.write_text("Pilot hydrogen workshop incentive: registered hydrogen workshops pay a reduced fee during the pilot year.", encoding="utf-8")
    page.set_input_files("#upFile", str(f))
    page.fill("#upForm input[name=title]", "Pilot hydrogen workshop incentive")
    page.click("#upBtn")
    page.wait_for_function("() => /✓|✗/.test(document.querySelector('#upMsg').textContent)")
    assert "✓" in page.inner_text("#upMsg")
    row = page.locator("#srcTable tbody tr:has-text('Pilot hydrogen workshop incentive')")
    row.wait_for()
    pid = row.get_attribute("data-id")
    assert pid.startswith("admin-") and "plain-text" in row.inner_text()
    switch_role(page, "superadmin")
    page.click("#tabs button[data-tab=stats]")
    page.wait_for_selector("#stKpis .kpi")
    assert page.locator("#stSeries svg rect").count() >= 7
    page.click("#periodSeg button[data-period=year]")
    page.wait_for_function("() => document.querySelectorAll('#stSeries svg rect.bq').length === 12")
    page.wait_for_selector("#stRoles .hbar")
    assert "admin" in page.inner_text("#stRoles").lower() or "مسؤول" in page.inner_text("#stRoles")
    page.request.delete(page.url.rstrip("/") + "/api/admin/sources/" + pid)
    assert page.errors == [], page.errors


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


def test_voice_call_with_fake_microphone_end_to_end(browser, server_url, tmp_path, monkeypatch):
    """Chromium's fake mic plays a WAV -> VAD ends the utterance -> WebSocket -> (mocked) Whisper -> RAG + streamed
    (mocked) LLM -> sentence audio -> the page plays it, renders the cited answer with the model name, and listens again."""
    import app.main as main
    from app import asr, tts
    from tests.test_llm_voice import StreamLLM, wav_bytes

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
        pg.goto(server_url + "/?lang=en")
        pg.wait_for_selector("#messages .msg.bot")
        assert pg.locator("#callPanel").is_hidden() and pg.locator("#pttBtn").is_hidden()
        pg.click("#callBtn")
        pg.wait_for_selector("#callPanel:not([hidden])")
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'turn_end').length >= 2", timeout=60000)
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'audio_end').length >= 2", timeout=30000)
        ev = pg.evaluate("window.__voiceEvents")
        types = [e["type"] for e in ev]
        assert "speech_start" in types and "utterance_end" in types and "transcript" in types
        assert types.index("transcript") < types.index("audio_play") < types.index("audio_end")
        answer = next(e for e in ev if e["type"] == "answer")
        assert answer["answered_by"] == "openai/gpt-oss-120b via Groq"
        bot = pg.locator("#messages .msg.bot").last
        assert "Answered by openai/gpt-oss-120b via Groq" in bot.inner_text() and bot.locator(".pills .pill").count() >= 1
        assert "small businesses" in pg.locator("#messages .msg.user").last.inner_text()
        assert "first audio" in pg.inner_text("#callStats")
        pg.click("#endCallBtn")
        pg.wait_for_selector("#callPanel", state="hidden")
        assert errors == [], errors
        ctx.close()
        b.close()



def test_voice_call_stays_open_for_two_turns_even_when_websocket_is_unavailable(browser, server_url, tmp_path, monkeypatch):
    """Chromium's fake mic plays a WAV -> VAD ends the utterance -> WebSocket -> (mocked) Whisper -> RAG + streamed
    (mocked) LLM -> sentence audio -> the page plays it, renders the cited answer with the model name, and listens again."""
    import app.main as main
    from app import asr, tts
    from tests.test_llm_voice import StreamLLM, wav_bytes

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
        pg.goto(server_url + "/?lang=en")
        pg.wait_for_selector("#messages .msg.bot")
        assert pg.locator("#callPanel").is_hidden() and pg.locator("#pttBtn").is_hidden()
        pg.click("#callBtn")
        pg.wait_for_selector("#callPanel:not([hidden])")
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'turn_end').length >= 2", timeout=60000)
        pg.wait_for_function("() => window.__voiceEvents.filter(e => e.type === 'audio_end').length >= 2", timeout=30000)
        ev = pg.evaluate("window.__voiceEvents")
        types = [e["type"] for e in ev]
        assert "http_mode" in types and "ws_open" not in types  # fell back to turn-by-turn HTTP instead of ending the call
        assert pg.locator("#callPanel").is_visible() and "call_end" not in types  # still open after 2 turns
        assert types.count("transcript") >= 2 and types.count("audio_play") >= 2
        assert types.index("transcript") < types.index("audio_play") < types.index("audio_end")
        answer = next(e for e in ev if e["type"] == "answer")
        assert answer["answered_by"] == "openai/gpt-oss-120b via Groq"
        bot = pg.locator("#messages .msg.bot").last
        assert "Answered by openai/gpt-oss-120b via Groq" in bot.inner_text() and bot.locator(".pills .pill").count() >= 1
        assert "small businesses" in pg.locator("#messages .msg.user").last.inner_text()
        assert "first audio" in pg.inner_text("#callStats")
        pg.click("#endCallBtn")
        pg.wait_for_selector("#callPanel", state="hidden")
        assert errors == [], errors
        ctx.close()
        b.close()

