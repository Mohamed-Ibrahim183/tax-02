"""Optional LLM adapter (stub).

The assistant is 100% deterministic and offline by default (NullAdapter).
Set OPENAI_API_KEY (and optionally OPENAI_BASE_URL for a sovereign / in-country
OpenAI-compatible endpoint, and OPENAI_MODEL) to let an LLM *rephrase* the grounded
answer. The LLM only ever receives the retrieved entries and is instructed to answer
strictly from them; any failure falls back to the deterministic answer.
"""
from __future__ import annotations

import json
import os
import urllib.request

SYSTEM_PROMPT = {
    "ar": ("أنت مساعد لمصلحة الضرائب المصرية. أجب فقط من النصوص المرفقة، بالفصحى المبسطة، دون اختلاق أي معلومة أو رقم. "
           "اذكر المرجع وتاريخ السريان، وإذا لم تكفِ النصوص فاعتذر. الإجابة استرشادية وليست فتوى ضريبية."),
    "en": ("You assist the Egyptian Tax Authority. Answer ONLY from the supplied passages, in clear simple English, "
           "never inventing facts or figures. Cite the reference and effective date; if the passages are insufficient, "
           "apologise. The answer is advisory only, not a binding tax ruling."),
}


class LLMAdapter:
    name = "none"

    def synthesize(self, *, question: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        return None


class NullAdapter(LLMAdapter):
    name = "deterministic"


class OpenAIAdapter(LLMAdapter):
    name = "openai-compatible"

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key, self.base_url, self.model = api_key, base_url.rstrip("/"), model

    def synthesize(self, *, question: str, lang: str, mode: str, contexts: list[str]) -> str | None:
        style = "concise internal reference notes for ETA staff" if mode == "internal" else "friendly taxpayer-facing wording"
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT.get(lang, SYSTEM_PROMPT["en"]) + " Style: " + style + "."},
                {"role": "user", "content": "Question: " + question + "\n\nPassages:\n" + "\n---\n".join(contexts)},
            ],
        }
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (configured endpoint)
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip() or None
        except Exception:  # network/format errors must never break the assistant
            return None


def get_adapter() -> LLMAdapter:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return NullAdapter()
    return OpenAIAdapter(key, os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                         os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))
