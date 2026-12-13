"""LLM adapter: optional grounded answer writer on top of retrieval.

The assistant is 100% deterministic and offline by default (NullAdapter). An LLM is only ever
given the passages retrieved from the corpus (sample packages + official ETA documents + admin
uploads), numbered [1]..[n], and is instructed to answer strictly from them, cite them, and say so
when they do not cover the question. Any failure (network, HTTP error, timeout, empty output)
returns None and the caller falls back to the deterministic template answer.

Provider selection (LLM_PROVIDER):
  groq    -> Groq OpenAI-compatible endpoint (GROQ_API_KEY, GROQ_MODEL, GROQ_BASE_URL)
  openai  -> any OpenAI-compatible endpoint (OPENAI_API_KEY, OPENAI_MODEL, OPENAI_BASE_URL)
  none    -> deterministic only
  auto    -> (default) groq if GROQ_API_KEY is set, else openai if OPENAI_API_KEY is set, else none
GROQ_FALLBACK_MODEL (default openai/gpt-oss-20b, empty = off) answers when GROQ_MODEL is rate-limited (429) or down;
every reply is an LLMReply that records which model actually wrote it (shown in the API and the UI).
Groq has no embeddings endpoint, so GROQ_API_KEY never changes the embedding provider
(app/embeddings.py keeps using sentence-transformers / hashing / OPENAI_API_KEY).
API keys are read from the environment only and are never logged or returned by the API.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Callable, Iterator

import httpx

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
GROQ_DEFAULT_FALLBACK_MODEL = "openai/gpt-oss-20b"  # used when the main model is rate-limited (HTTP 429) or down
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = {
    "ar": ("أنت مساعد لمصلحة الضرائب المصرية في التيسيرات والحوافز الضريبية. أجب فقط من المصادر المرقمة المرفقة، "
           "بالعربية الفصحى المبسطة، دون اختلاق أي معلومة أو رقم أو نسبة أو تاريخ غير موجود في المصادر. "
           "ضع رقم المصدر بين قوسين مربعين بعد كل معلومة مثل [1]. اذكر المرجع وتاريخ السريان عند توفرهما. "
           "إذا لم تغطِّ المصادر السؤال أو جزءًا منه فقل صراحة إن قاعدة المعرفة الرسمية المتاحة لا تغطي ذلك واقترح التواصل مع مصلحة الضرائب، "
           "ولا تضف توقعات أو معلومات من خارج المصادر. سمِّ المصادر «المصادر الرسمية» وليس «المصادر التي أرسلتها». "
           "الإجابة استرشادية وليست فتوى ضريبية."),
    "en": ("You assist the Egyptian Tax Authority on tax facilitations and incentives. Answer ONLY from the numbered "
           "sources supplied, in clear simple English (translate Arabic source text faithfully), never inventing facts, "
           "figures, rates or dates that are not in the sources. Put the source number in square brackets after each "
           "fact, e.g. [1]. Mention the reference and effective date when available. If the sources do not cover the "
           "question (or part of it), say explicitly that the official knowledge base does not cover it and suggest contacting "
           "the Tax Authority; do not add speculation or outside facts. Refer to them as 'the official sources', never as "
           "'the sources you provided'. The answer is "
           "advisory only, not a binding tax ruling."),
}
CHAT_PROMPT = {
    "ar": (" أنت الآن في محادثة متعددة الأدوار: استخدم سجل المحادثة لفهم السؤال الحالي (مثل الإحالات «وماذا عن…»)، "
           "لكن المعلومات الضريبية يجب أن تأتي فقط من المصادر المرقمة المرفقة بهذه الرسالة. يمكنك الرد على التحية باختصار."),
    "en": (" You are in a multi-turn conversation: use the history to understand the current question (follow-ups such as "
           "'and what about…'), but tax facts must come only from the numbered sources attached to this turn. You may "
           "answer greetings briefly."),
}
SMALLTALK_PROMPT = {
    "ar": (" الرسالة الحالية تحية أو كلام عام بلا سؤال ضريبي: رد بإيجاز وود (جملة أو جملتان)، عرّف بنفسك كمساعد التيسيرات الضريبية، "
           "واقترح نوع الأسئلة التي يمكنك الإجابة عنها. لا تذكر أي معلومة ضريبية أو رقم."),
    "en": (" The current message is a greeting or small talk without a tax question: reply briefly and warmly (one or two "
           "sentences), introduce yourself as the tax-facilitation assistant and suggest what you can help with. Do not state "
           "any tax fact or figure."),
}
VOICE_PROMPT = {
    "ar": " هذه محادثة صوتية: اكتب جملًا قصيرة طبيعية تصلح للنطق، بدون جداول أو رموز تنسيق، مع إبقاء أرقام المصادر مثل [1].",
    "en": " This is a voice conversation: use short natural spoken sentences, no tables or markdown, but keep source numbers like [1].",
}
STYLE = {"internal": "concise internal reference notes for ETA Investor Services staff",
         "external": "friendly, short taxpayer-facing wording (bullets are fine)"}
LANG_RULE = {"ar": "اكتب الإجابة بالعربية.", "en": "Write the answer in English."}

_DOUBLE_CITE = re.compile(r"\[\[(\d+)\]\]")
_WIDE_CITE = re.compile(r"[【〔［]\s*(\d+)\s*(?:†[^】〕］]*)?[】〕］]")  # gpt-oss sometimes cites as 【1】 or 【1†L3】
_THINK = re.compile(r"<think>.*?</think>", re.S)


def format_sources(contexts: list[str]) -> str:
    return "\n\n".join("[%d] %s" % (i, c.strip()) for i, c in enumerate(contexts, 1))


def clean_output(text: str) -> str:
    text = _THINK.sub("", text or "")
    text = _WIDE_CITE.sub(r"[\1]", text)
    return _DOUBLE_CITE.sub(r"[\1]", text).strip()


class LLMReply(str):
    """The LLM's answer text, tagged with the provider and the model that actually produced it
    (it can differ from the configured model when the fallback model answered after a 429)."""

    provider: str = "none"
    model: str | None = None

    @classmethod
    def of(cls, text: str, provider: str, model: str | None) -> "LLMReply":
        r = cls(text)
        r.provider, r.model = provider, model
        return r


def model_of(reply, adapter: "LLMAdapter") -> str | None:
    return getattr(reply, "model", None) or adapter.model


class LLMAdapter:
    name = "none"
    provider = "none"
    model = None

    def synthesize(self, *, question: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        return None

    def chat(self, *, history: list[dict], message: str, lang: str, mode: str, contexts: list[str],
             smalltalk: bool = False, voice: bool = False, on_delta: Callable[[str], None] | None = None) -> str | None:
        return None

    def status(self) -> dict:
        return {"provider": self.provider, "model": self.model, "configured": False}


class NullAdapter(LLMAdapter):
    name = "deterministic"


class OpenAIAdapter(LLMAdapter):
    """Any OpenAI-compatible /chat/completions endpoint (OpenAI, Groq, an in-country deployment...)."""

    name = "openai-compatible"
    provider = "openai"

    def __init__(self, api_key: str, base_url: str, model: str, *, timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None, fallback_model: str | None = None) -> None:
        self._api_key, self.base_url, self.model = api_key, base_url.rstrip("/"), model
        self.timeout, self._transport = timeout, transport
        self.fallback_model = fallback_model if fallback_model and fallback_model != model else None
        self.last_error: str | None = None
        self.last_model: str | None = None

    def status(self) -> dict:  # never includes the key
        return {"provider": self.provider, "model": self.model, "fallback_model": self.fallback_model,
                "base_url": self.base_url, "configured": True, "last_error": self.last_error, "last_model": self.last_model}

    def _models(self) -> list[str]:
        return [self.model] + ([self.fallback_model] if self.fallback_model else [])

    def _payload(self, model: str, messages: list[dict], max_tokens: int, stream: bool = False) -> dict:
        extra = self._extra() if model == self.model else self._extra_for(model)
        p = {"model": model, "temperature": 0.1, "max_completion_tokens": max_tokens, "messages": messages, **extra}
        if stream:
            p["stream"] = True
        return p

    def _extra_for(self, model: str) -> dict:
        return {}

    def _extra(self) -> dict:
        return {}

    def _headers(self) -> dict:
        return {"Authorization": "Bearer " + self._api_key}

    def complete(self, messages: list[dict], max_tokens: int = 900) -> LLMReply | None:
        """One completion. On HTTP 429 / 5xx it retries once (honouring a short Retry-After) and then
        tries the fallback model. Returns None when everything failed (caller uses the template answer)."""
        for model in self._models():
            for attempt in range(2):
                try:
                    with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                        r = client.post(self.base_url + "/chat/completions", headers=self._headers(),
                                        json=self._payload(model, messages, max_tokens))
                except Exception as exc:  # network/format errors must never break the assistant
                    self.last_error = type(exc).__name__
                    break
                if r.status_code == 200:
                    try:
                        out = clean_output(r.json()["choices"][0]["message"].get("content") or "")
                    except Exception as exc:
                        self.last_error = type(exc).__name__
                        break
                    if out:
                        self.last_error, self.last_model = None, model
                        return LLMReply.of(out, self.provider, model)
                    self.last_error = "empty completion"
                    break
                self.last_error = "HTTP %d" % r.status_code
                if r.status_code in (429, 500, 502, 503) and attempt == 0:
                    time.sleep(_retry_after(r))
                    continue
                break
        return None

    def stream(self, messages: list[dict], on_delta: Callable[[str], None], max_tokens: int = 900) -> LLMReply | None:
        """Streamed completion (SSE). on_delta(text) is called for every token chunk as it arrives.
        Falls back to the next model only when nothing has been streamed yet."""
        for model in self._models():
            parts: list[str] = []
            try:
                with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                    with client.stream("POST", self.base_url + "/chat/completions", headers=self._headers(),
                                       json=self._payload(model, messages, max_tokens, stream=True)) as r:
                        if r.status_code != 200:
                            self.last_error = "HTTP %d" % r.status_code
                            continue
                        for delta in _sse_deltas(r.iter_lines()):
                            parts.append(delta)
                            on_delta(delta)
            except Exception as exc:
                self.last_error = type(exc).__name__
                if parts:
                    break
                continue
            out = clean_output("".join(parts))
            if out:
                self.last_error, self.last_model = None, model
                return LLMReply.of(out, self.provider, model)
            self.last_error = "empty completion"
        if parts:  # stream broke mid-way: keep what the user already heard
            out = clean_output("".join(parts))
            return LLMReply.of(out, self.provider, model) if out else None
        return None

    def synthesize(self, *, question: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        if not contexts:
            return None
        system = SYSTEM_PROMPT.get(lang, SYSTEM_PROMPT["en"]) + " Style: " + STYLE.get(mode, STYLE["external"]) + ". " + LANG_RULE.get(lang, "")
        user = "Sources:\n" + format_sources(contexts) + "\n\nQuestion: " + question
        return self.complete([{"role": "system", "content": system}, {"role": "user", "content": user}])

    def chat(self, *, history: list[dict], message: str, lang: str, mode: str, contexts: list[str],
             smalltalk: bool = False, voice: bool = False, on_delta: Callable[[str], None] | None = None) -> str | None:
        system = (SYSTEM_PROMPT.get(lang, SYSTEM_PROMPT["en"]) + CHAT_PROMPT.get(lang, CHAT_PROMPT["en"])
                  + (SMALLTALK_PROMPT.get(lang, SMALLTALK_PROMPT["en"]) if smalltalk else "")
                  + (VOICE_PROMPT.get(lang, VOICE_PROMPT["en"]) if voice else "")
                  + " Style: " + STYLE.get(mode, STYLE["external"]) + ". " + LANG_RULE.get(lang, ""))
        msgs = [{"role": "system", "content": system}]
        for h in history[-10:]:
            if h.get("role") in ("user", "assistant") and h.get("content"):
                msgs.append({"role": h["role"], "content": str(h["content"])[:2000]})
        if smalltalk and not contexts:
            src = "(greeting / small talk: no tax sources are needed for this turn)"
        else:
            src = format_sources(contexts) if contexts else "(no matching passages were found in the corpus for this turn)"
        msgs.append({"role": "user", "content": "Sources retrieved for this turn:\n" + src + "\n\nMessage: " + message})
        if on_delta is not None:
            return self.stream(msgs, on_delta)
        return self.complete(msgs)


class GroqAdapter(OpenAIAdapter):
    name = "groq"
    provider = "groq"

    def _extra(self) -> dict:
        return self._extra_for(self.model)

    def _extra_for(self, model: str) -> dict:
        # gpt-oss models reason before answering: keep it short and hide the reasoning from the output
        if "gpt-oss" in (model or ""):
            return {"include_reasoning": False, "reasoning_effort": os.environ.get("GROQ_REASONING_EFFORT", "low")}
        return {}


def _retry_after(r: httpx.Response) -> float:
    try:
        return max(0.2, min(float(r.headers.get("retry-after", "1")), 3.0))
    except ValueError:
        return 1.0


def _sse_deltas(lines: Iterator[str]) -> Iterator[str]:
    """Content deltas from an OpenAI-compatible chat-completions SSE stream."""
    for line in lines:
        if not line or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            delta = json.loads(data)["choices"][0].get("delta") or {}
        except (ValueError, KeyError, IndexError, TypeError):
            continue
        text = delta.get("content")
        if text:
            yield text


def get_adapter() -> LLMAdapter:
    provider = os.environ.get("LLM_PROVIDER", "auto").strip().lower()
    groq_key, openai_key = os.environ.get("GROQ_API_KEY", "").strip(), os.environ.get("OPENAI_API_KEY", "").strip()
    if provider == "auto":
        provider = "groq" if groq_key else ("openai" if openai_key else "none")
    if provider == "groq" and groq_key:
        return GroqAdapter(groq_key, os.environ.get("GROQ_BASE_URL") or GROQ_BASE_URL,
                           os.environ.get("GROQ_MODEL") or GROQ_DEFAULT_MODEL,
                           fallback_model=os.environ.get("GROQ_FALLBACK_MODEL", GROQ_DEFAULT_FALLBACK_MODEL).strip() or None)
    if provider == "openai" and openai_key:
        return OpenAIAdapter(openai_key, os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
                             os.environ.get("OPENAI_MODEL") or OPENAI_DEFAULT_MODEL)
    return NullAdapter()
