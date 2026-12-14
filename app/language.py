"""Shared script detection for queries and source passages."""
import re

ARABIC_LETTER = re.compile(r"[\u0621-\u064A]")
LATIN_LETTER = re.compile(r"[A-Za-z]")


def detect_lang(text: str) -> str:
    ar = len(ARABIC_LETTER.findall(text or ""))
    en = len(LATIN_LETTER.findall(text or ""))
    return "ar" if ar > 0 and ar >= en * 0.5 else "en"


def group_passages(passages: list[str]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {"ar": [], "en": []}
    for passage in passages:
        groups[detect_lang(passage)].append(passage)
    return groups
