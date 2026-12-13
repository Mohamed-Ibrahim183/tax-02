"""FAQ analytics computed from persisted FaqAnalyticsEvent rows."""
from __future__ import annotations

import re
from collections import Counter

from .store import Store


def canon_question(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower()).strip(" ?؟!.")[:200]


def snapshot(store: Store, limit: int = 5) -> dict:
    events = store.list_events()
    total = len(events)
    langs = Counter(e.lang for e in events)
    modes = Counter(e.mode for e in events)
    escalations = sum(1 for e in events if e.escalated)
    expired_hits = sum(1 for e in events if e.expired_hit)
    topics = Counter(e.topic_id for e in events if e.topic_id)
    questions = Counter(canon_question(e.question) for e in events if e.question.strip())
    pkgs = {p.id: p for p in store.list_packages()}
    top_topics = []
    for tid, n in topics.most_common(limit):
        p = pkgs.get(tid)
        top_topics.append({"id": tid, "count": n,
                           "title_ar": p.title_ar if p else tid, "title_en": p.title_en if p else tid})
    return {
        "total_queries": total,
        "language_split": {"ar": langs.get("ar", 0), "en": langs.get("en", 0)},
        "mode_split": {"external": modes.get("external", 0), "internal": modes.get("internal", 0)},
        "escalation_count": escalations,
        "escalation_rate": round(escalations / total, 3) if total else 0.0,
        "expired_deadline_hits": expired_hits,
        "top_topics": top_topics,
        "top_questions": [{"question": q, "count": n} for q, n in questions.most_common(limit)],
        "open_tickets": sum(1 for t in store.list_tickets() if t.status == "open"),
    }
