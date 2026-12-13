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
Groq has no embeddings endpoint, so GROQ_API_KEY never changes the embedding provider
(app/embeddings.py keeps using sentence-transformers / hashing / OPENAI_API_KEY).
API keys are read from the environment only and are never logged or returned by the API.
"""
from __future__ import annotations

import os
import re

import httpx

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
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
STYLE = {"internal": "concise internal reference notes for ETA Investor Services staff",
         "external": "friendly, short taxpayer-facing wording (bullets are fine)"}
LANG_RULE = {"ar": "اكتب الإجابة بالعربية.", "en": "Write the answer in English."}

_DOUBLE_CITE = re.compile(r"\[\[(\d+)\]\]")
_THINK = re.compile(r"<think>.*?</think>", re.S)


def format_sources(contexts: list[str]) -> str:
    return "\n\n".join("[%d] %s" % (i, c.strip()) for i, c in enumerate(contexts, 1))


def clean_output(text: str) -> str:
    text = _THINK.sub("", text or "")
    return _DOUBLE_CITE.sub(r"[\1]", text).strip()


class LLMAdapter:
    name = "none"
    provider = "none"
    model = None

    def synthesize(self, *, question: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        return None

    def chat(self, *, history: list[dict], message: str, lang: str, mode: str, contexts: list[str]) -> str | None:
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
                 transport: httpx.BaseTransport | None = None) -> None:
        self._api_key, self.base_url, self.model = api_key, base_url.rstrip("/"), model
        self.timeout, self._transport = timeout, transport
        self.last_error: str | None = None

    def status(self) -> dict:  # never includes the key
        return {"provider": self.provider, "model": self.model, "base_url": self.base_url, "configured": True,
                "last_error": self.last_error}

    def _extra(self) -> dict:
        return {}

    def complete(self, messages: list[dict], max_tokens: int = 900) -> str | None:
        payload = {"model": self.model, "temperature": 0.1, "max_completion_tokens": max_tokens,
                   "messages": messages, **self._extra()}
        try:
            with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                r = client.post(self.base_url + "/chat/completions", json=payload,
                                headers={"Authorization": "Bearer " + self._api_key})
            if r.status_code != 200:
                self.last_error = "HTTP %d" % r.status_code
                return None
            out = clean_output(r.json()["choices"][0]["message"].get("content") or "")
            self.last_error = None if out else "empty completion"
            return out or None
        except Exception as exc:  # network/format errors must never break the assistant
            self.last_error = type(exc).__name__
            return None

    def synthesize(self, *, question: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        if not contexts:
            return None
        system = SYSTEM_PROMPT.get(lang, SYSTEM_PROMPT["en"]) + " Style: " + STYLE.get(mode, STYLE["external"]) + ". " + LANG_RULE.get(lang, "")
        user = "Sources:\n" + format_sources(contexts) + "\n\nQuestion: " + question
        return self.complete([{"role": "system", "content": system}, {"role": "user", "content": user}])

    def chat(self, *, history: list[dict], message: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        system = (SYSTEM_PROMPT.get(lang, SYSTEM_PROMPT["en"]) + CHAT_PROMPT.get(lang, CHAT_PROMPT["en"])
                  + " Style: " + STYLE.get(mode, STYLE["external"]) + ". " + LANG_RULE.get(lang, ""))
        msgs = [{"role": "system", "content": system}]
        for h in history[-10:]:
            if h.get("role") in ("user", "assistant") and h.get("content"):
                msgs.append({"role": h["role"], "content": str(h["content"])[:2000]})
        src = format_sources(contexts) if contexts else "(no matching passages were found in the corpus for this turn)"
        msgs.append({"role": "user", "content": "Sources retrieved for this turn:\n" + src + "\n\nMessage: " + message})
        return self.complete(msgs)


class GroqAdapter(OpenAIAdapter):
    name = "groq"
    provider = "groq"

    def _extra(self) -> dict:
        # gpt-oss models reason before answering: keep it short and hide the reasoning from the output
        if "gpt-oss" in (self.model or ""):
            return {"include_reasoning": False, "reasoning_effort": os.environ.get("GROQ_REASONING_EFFORT", "low")}
        return {}


def get_adapter() -> LLMAdapter:
    provider = os.environ.get("LLM_PROVIDER", "auto").strip().lower()
    groq_key, openai_key = os.environ.get("GROQ_API_KEY", "").strip(), os.environ.get("OPENAI_API_KEY", "").strip()
    if provider == "auto":
        provider = "groq" if groq_key else ("openai" if openai_key else "none")
    if provider == "groq" and groq_key:
        return GroqAdapter(groq_key, os.environ.get("GROQ_BASE_URL") or GROQ_BASE_URL,
                           os.environ.get("GROQ_MODEL") or GROQ_DEFAULT_MODEL)
    if provider == "openai" and openai_key:
        return OpenAIAdapter(openai_key, os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
                             os.environ.get("OPENAI_MODEL") or OPENAI_DEFAULT_MODEL)
    return NullAdapter()
