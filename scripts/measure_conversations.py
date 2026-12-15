"""Run scripted, bilingual conversations with real ASR and Chromium audio playback."""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import socket
import statistics
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
import psycopg
import uvicorn
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.store import Store
from app.tax_answers import question_key
from scripts.staging_catalogue import CATALOGUE, ROOT, local_settings, staging_url, verify_snapshot

GROQ_URL = "https://api.groq.com/openai/v1"
RATES = {"openai/gpt-oss-120b": (.33, .17, .71), "openai/gpt-oss-20b": (.17, .09, .36)}
ASR_RATE = {"whisper-large-v3-turbo": .04, "whisper-large-v3": .111}
CASES = ROOT / "tests" / "fixtures" / "staging_conversations.json"
TRANSPORTS = ("chat", "http_voice", "websocket_voice")


class LocalSpeech:
    def __enter__(self):
        helper = Path(__file__).with_name("benchmark_speech.ps1").read_text(encoding="utf-8")
        program = base64.b64encode(helper.encode("utf-16-le")).decode("ascii")
        self.process = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", program],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.lock = threading.Lock()
        return self

    def wave(self, text: str, lang: str) -> bytes:
        with self.lock:
            self.process.stdin.write(json.dumps({"text": text, "lang": lang}) + "\n")
            self.process.stdin.flush()
            wave = base64.b64decode(self.process.stdout.readline().strip(), validate=True)
        if not wave.startswith(b"RIFF"):
            raise RuntimeError(f"Windows speech synthesis produced no WAV for {lang}.")
        return wave

    def __exit__(self, *_):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


@contextmanager
def scratch_catalogue(manifest: dict):
    base = staging_url(manifest["database"])
    name = f"speech_evaluation_{uuid.uuid4().hex}"
    schema = sql.Identifier(name)
    scoped = make_conninfo(base, options=f"-csearch_path={name},public")
    with psycopg.connect(base, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            store = Store(database_url=scoped)
            store._db.close()
            with connection.transaction():
                connection.execute(sql.SQL("DELETE FROM {}.knowledge_revision").format(schema))
                for table, _, _ in CATALOGUE:
                    identifier = sql.Identifier(table)
                    connection.execute(sql.SQL("INSERT INTO {}.{} SELECT * FROM public.{}").format(
                        schema, identifier, identifier,
                    ))
            yield scoped
        finally:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def meter_provider(events: list, send):
    def measured(client, request, **kwargs):
        route = request.url.path.rsplit("/", 1)[-1]
        tracked = request.url.host == "api.groq.com" and route in {"transcriptions", "completions"}
        started = time.perf_counter()
        event = {"route": route, "cost_usd": None}
        if tracked and route == "transcriptions":
            request.read()  # Keep the multipart model field available for retry pricing.
        try:
            response = send(client, request, **kwargs)
            if not tracked:
                return response
            event["status"] = response.status_code
            if response.is_success:
                try:
                    payload = response.json()
                except ValueError:
                    return response
                if route == "transcriptions":
                    model = next((name for name in ASR_RATE if
                                  f"\r\n\r\n{name}\r\n".encode() in request.content), None)
                    seconds = payload.get("duration")
                    if model and isinstance(seconds, (int, float)):
                        event.update(model=model, seconds=seconds, cost_usd=max(10, seconds) * ASR_RATE[model] / 3600)
                else:
                    model, usage = payload.get("model"), payload.get("usage", {})
                    if model in RATES and {"prompt_tokens", "completion_tokens"} <= usage.keys():
                        normal, discounted, output_rate = RATES[model]
                        prompt, completion = usage["prompt_tokens"], usage["completion_tokens"]
                        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
                        event.update(model=model, input_tokens=prompt, output_tokens=completion,
                                     cost_usd=((prompt - cached) * normal + cached * discounted + completion * output_rate) / 1e6)
            return response
        except httpx.HTTPError as exc:
            event["error"] = type(exc).__name__
            raise
        finally:
            if tracked:
                event["provider_ms"] = round((time.perf_counter() - started) * 1000, 1)
                events.append(event)
    return measured


@contextmanager
def local_server(app):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("Benchmark server failed to start.")
            yield url
        finally:
            server.should_exit = True
            worker.join(timeout=10)


def score(reply: dict, expected: dict, store: Store, passages: dict) -> dict:
    actual = [cite["id"] for cite in reply.get("citations", [])]
    sources = expected.get("sources", [])
    evidence = reply.get("evidence", [])
    groups = []
    for source in actual:
        if source not in passages:
            passages[source] = [" ".join(row["text"].split()) for row in store.source_passages(source)[1]]
        groups.append(passages[source])
    bound = [" ".join(quote.split()) for quote in evidence]
    support = bool(bound and all(bound) and groups
                   and all(any(quote in text for group in groups for text in group) for quote in bound)
                   and all(any(quote in text for quote in bound for text in group) for group in groups))
    correctly_routed = (reply.get("intent") == expected.get("intent", "tax_query")
                        and reply.get("topic_id") == expected.get("topic"))
    return {"route_pass": correctly_routed,
            "passed": correctly_routed and actual == sources and (support if sources else not evidence),
            "indexed_excerpt_support": support if actual else None, "actual_sources": actual, "expected_sources": sources}


def word_edits(expected: str, actual: str) -> tuple[int, int]:
    reference = question_key(expected).split()
    observed = question_key(actual).split()
    previous = list(range(len(observed) + 1))
    for i, wanted in enumerate(reference, 1):
        current = [i]
        for j, word in enumerate(observed, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j-1] + (wanted != word)))
        previous = current
    return previous[-1], len(reference)


def latency(values) -> dict:
    ordered = sorted(value for value in values if value is not None)
    return {"n": len(ordered), "p50_ms": round(statistics.median(ordered), 1),
            "p95_ms": round(ordered[math.ceil(.95 * len(ordered)) - 1], 1)} if ordered else {"n": 0}


def summarize(rows: list) -> dict:
    groups = {}
    for lang in ("ar", "en"):
        for transport in TRANSPORTS:
            subset = [row for row in rows if row["lang"] == lang and row["transport"] == transport]
            if not subset:
                continue
            metrics = {name: latency(row.get(name) for row in subset)
                       for name in ("first_text_ms", "first_audio_ms", "first_playback_ms", "total_ms")}
            calls = [event for row in subset for event in row["provider"]]
            transcribed = [row for row in subset if row.get("transcript")]
            expected_words = sum(row.get("asr_words", 0) for row in transcribed)
            cases = {row["scenario"] for row in subset}
            priced_cost = sum(event["cost_usd"] or 0 for event in calls)
            supported = [row["indexed_excerpt_support"] for row in subset if row["indexed_excerpt_support"] is not None]
            groups[f"{lang}/{transport}"] = {
                "turns": len(subset), "passed": sum(row["passed"] for row in subset),
                "route_passed": sum(row["route_pass"] for row in subset),
                "conversations_passed": sum(all(row["passed"] for row in subset if row["scenario"] == scenario)
                                             for scenario in cases),
                "conversations": len(cases),
                "cited_turns": len(supported), "excerpt_supported_turns": sum(supported),
                "provider_cost_usd": round(priced_cost, 6),
                "mean_provider_cost_per_conversation_usd": round(priced_cost / len(cases), 6),
                "unpriced_successes": sum(200 <= event.get("status", 0) < 300 and event["cost_usd"] is None for event in calls),
                "provider_errors": sum(not 200 <= event.get("status", 0) < 300 for event in calls),
                "rate_limited_calls": sum(event.get("status") == 429 for event in calls),
                "asr_ms": latency((row.get("server_timings") or {}).get("asr_ms") for row in subset),
                "transcribed_turns": len(transcribed),
                "asr_word_error_rate": round(sum(row.get("asr_edits", 0) for row in transcribed) / expected_words, 3)
                if expected_words else None,
                "total_answered_ms": latency(row.get("total_ms") for row in subset if row.get("first_text_ms") is not None),
                **metrics,
            }
    return groups


def run(manifest_path: Path, *, scenario: str | None = None, transports: tuple[str, ...] = TRANSPORTS,
        pace: float = 0, asr_model: str = "whisper-large-v3-turbo") -> Path:
    from playwright.sync_api import sync_playwright

    source = verify_snapshot(manifest_path)
    _, embedding = local_settings()
    secret = dotenv_values(ROOT / ".env").get("GROQ_API_KEY")
    if not secret:
        raise ValueError("GROQ_API_KEY is required for the real-provider benchmark.")
    scenarios = json.loads(CASES.read_text(encoding="utf-8"))
    if scenario:
        scenarios = [case for case in scenarios if case["name"] == scenario]
        if not scenarios:
            raise ValueError(f"Unknown scenario: {scenario}")
    browser_code = Path(__file__).with_name("benchmark_browser.js").read_text(encoding="utf-8")
    rows = []
    calls = []
    with scratch_catalogue(source) as scoped, LocalSpeech() as speech:
        os.environ.update(TAX_AI_DOTENV="0", TAX_AI_DATABASE_URL=scoped, EMBEDDING_PROVIDER="qwen3",
                          QWEN_EMBEDDING_URL=embedding, LLM_PROVIDER="groq", GROQ_API_KEY=secret, GROQ_BASE_URL=GROQ_URL,
                          GROQ_MODEL="openai/gpt-oss-120b", GROQ_FALLBACK_MODEL="openai/gpt-oss-20b",
                          ASR_PROVIDER="groq", ASR_ENABLED="1", ASR_GROQ_MODEL=asr_model,
                          TTS_PROVIDER="browser", TAX_AI_CONVERSATION_PILOT_PERCENT="100",
                          TAX_AI_CONVERSATION_SHADOW="0")
        for key in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
            os.environ.pop(key, None)
        from app import main, tts

        def measured_tts(text, lang):
            return {"audio": speech.wave(tts.speakable(text), lang), "engine": "windows-winrt-benchmark",
                    "model": "Hoda" if lang == "ar" else "David", "format": "wav"}

        waves = {(case["lang"], turn["input"]): base64.b64encode(
            speech.wave(turn.get("spoken", turn["input"]), case["lang"])
        ).decode("ascii") for case in scenarios for turn in case["turns"]}
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        passages = {}
        try:
            with patch.object(tts, "synthesize", measured_tts), patch.object(
                httpx.Client, "send", meter_provider(calls, httpx.Client.send),
            ), local_server(main.app) as base, sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=True, executable_path=str(chrome) if chrome.exists() else None,
                    args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"],
                )
                try:
                    page = browser.new_page()
                    health = page.request.get(base + "/api/health")
                    if not health.ok or health.json().get("conversation_pilot_percent") != 100:
                        raise RuntimeError("Typed conversation state must be enabled in the isolated benchmark server.")
                    page.goto(base, wait_until="domcontentloaded")
                    next_turn_at = 0.0
                    for transport in transports:
                        for case in scenarios:
                            lang, session = case["lang"], None
                            for index, turn in enumerate(case["turns"], 1):
                                time.sleep(max(0, next_turn_at - time.monotonic()))
                                next_turn_at = time.monotonic() + (pace if transport != "chat" else 0)
                                offset = len(calls)
                                result = page.evaluate(browser_code, {
                                    "transport": transport, "lang": lang, "session": session, "input": turn["input"],
                                    "wav": waves[(lang, turn["input"])] if transport != "chat" else None,
                                })
                                reply = result.pop("reply", None) or {}
                                session = reply.get("session_id") or session
                                row = {**result, **score(reply, turn, main.store, passages),
                                       "scenario": case["name"], "turn": index, "input": turn["input"], "lang": lang,
                                       "transport": transport, "actual_intent": reply.get("intent"),
                                       "actual_topic": reply.get("topic_id"), "answer": reply.get("answer"),
                                       "expected_intent": turn.get("intent", "tax_query"),
                                       "expected_topic": turn.get("topic"), "provider": calls[offset:]}
                                if transport != "chat":
                                    row["asr_edits"], row["asr_words"] = word_edits(turn["input"], row.get("transcript") or "")
                                rows.append(row)
                            print(f"{transport} {lang} {case['name']}: {sum(r['passed'] for r in rows[-index:])}/{index}", flush=True)
                finally:
                    browser.close()
        finally:
            main.store._db.close()
    out = manifest_path.parent / f"speech-{datetime.now(timezone.utc):%Y%m%dt%H%M%Sz}.json"
    out.write_text(json.dumps({"catalogue_revision": source["source_catalogue_revision"],
                               "inputs": "scripted public scenarios; Windows synthesized audio",
                               "recognition": f"Groq {asr_model}", "playback": "Chromium with Windows WinRT audio",
                               "minimum_seconds_between_voice_turns": pace,
                               "summary": summarize(rows), "turns": rows},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--scenario", help="Run only the named scenario in both languages.")
    transport_options = parser.add_mutually_exclusive_group()
    transport_options.add_argument("--voice-only", action="store_true", help="Skip the chat transport.")
    transport_options.add_argument("--transport", choices=TRANSPORTS, help="Run only this transport.")
    parser.add_argument("--asr-model", choices=ASR_RATE, default="whisper-large-v3-turbo", help="Groq speech recognition model.")
    parser.add_argument("--pace", type=float, default=0, help="Minimum seconds between voice turn starts, outside measured latency.")
    args = parser.parse_args()
    if not math.isfinite(args.pace) or args.pace < 0:
        parser.error("--pace must be a finite, non-negative number")
    transports = (args.transport,) if args.transport else TRANSPORTS[1:] if args.voice_only else TRANSPORTS
    print(run(args.manifest, scenario=args.scenario, transports=transports, pace=args.pace, asr_model=args.asr_model))
