"""FAQ analytics computed from persisted FaqAnalyticsEvent rows."""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from .privacy import mask_pii
from .store import Store


def canon_question(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower()).strip(" ?؟!.")[:200]


def snapshot(store: Store, limit: int = 5) -> dict:
    events = store.list_events()
    total = len(events)
    langs = Counter(e.lang for e in events)
    modes = Counter(e.mode for e in events)
    channels = Counter((e.channel or "qa") for e in events)
    escalations = sum(1 for e in events if e.escalated)
    expired_hits = sum(1 for e in events if e.expired_hit)
    topics = Counter(e.topic_id for e in events if e.topic_id)
    questions = Counter(canon_question(e.question) for e in events if e.question.strip() and not e.escalated)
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
        "channel_split": {"qa": channels.get("qa", 0), "ai_chat": channels.get("ai_chat", 0)},
        "escalation_count": escalations,
        "escalation_rate": round(escalations / total, 3) if total else 0.0,
        "expired_deadline_hits": expired_hits,
        "top_topics": top_topics,
        "top_questions": [{"question": q, "count": n} for q, n in questions.most_common(limit)],
        "open_tickets": sum(1 for t in store.list_tickets() if t.status in {"new", "in_progress", "waiting"}),
    }


# ---------------------------------------------------------------- super-admin period statistics
PERIODS = {"day": 1, "week": 7, "month": 30, "year": 365}


def _bucket_key(ts: datetime, period: str) -> str:
    if period == "day":
        return ts.strftime("%Y-%m-%dT%H:00")
    if period == "year":
        return ts.strftime("%Y-%m")
    return ts.strftime("%Y-%m-%d")


def _buckets(now: datetime, period: str) -> list[str]:
    if period == "day":
        start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
        return [_bucket_key(start + timedelta(hours=i), "day") for i in range(24)]
    if period == "year":
        keys, y, m = [], now.year, now.month
        for _ in range(12):
            keys.append("%04d-%02d" % (y, m))
            m -= 1
            if m == 0:
                y, m = y - 1, 12
        return keys[::-1]
    n = PERIODS[period]
    return [_bucket_key(now - timedelta(days=n - 1 - i), period) for i in range(n)]


def _parse(ts: str) -> datetime | None:
    try:
        d = datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def period_stats(store: Store, period: str = "week", now: datetime | None = None, limit: int = 8) -> dict:
    """Statistics for the super-admin dashboard over the last day (hourly buckets), week / month (daily) or
    year (monthly): questions, top topics and questions (PII-masked), escalation rate, language split,
    customer Q&A vs AI-chat usage, and navigation trends (page/tab views, role switches)."""
    if period not in PERIODS:
        raise ValueError("period must be one of: " + ", ".join(PERIODS))
    now = now or datetime.now(timezone.utc)
    if period == "year":
        since = now - timedelta(days=366)
    elif period == "day":
        since = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
    else:
        since = (now - timedelta(days=PERIODS[period] - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    keys = _buckets(now, period)
    keyset = set(keys)

    events = []
    for e in store.list_events():
        ts = _parse(e.created_at)
        if ts and since <= ts <= now + timedelta(minutes=1) and _bucket_key(ts, period) in keyset:
            events.append((ts, e))
    total = len(events)
    series = Counter(_bucket_key(ts, period) for ts, _ in events)
    esc_series = Counter(_bucket_key(ts, period) for ts, e in events if e.escalated)
    langs = Counter(e.lang for _, e in events)
    channels = Counter((e.channel or "qa") for _, e in events)
    modes = Counter(e.mode for _, e in events)
    escalations = sum(1 for _, e in events if e.escalated)
    topics = Counter(e.topic_id for _, e in events if e.topic_id)
    questions = Counter(canon_question(mask_pii(e.question).text) for _, e in events if e.question.strip())
    pkgs = {p.id: p for p in store.list_packages()}

    nav = []
    for n in store.list_nav_events():
        ts = _parse(n["created_at"])
        if ts and since <= ts <= now + timedelta(minutes=1) and _bucket_key(ts, period) in keyset:
            nav.append((ts, n))
    views = Counter(n["target"] for _, n in nav if n["event"] in ("page_view", "tab_view"))
    role_switches = Counter(n["target"] for _, n in nav if n["event"] == "role_switch")
    nav_series = Counter(_bucket_key(ts, period) for ts, n in nav if n["event"] in ("page_view", "tab_view"))
    by_event = Counter(n["event"] for _, n in nav)

    return {
        "period": period, "since": since.isoformat(timespec="seconds"), "until": now.isoformat(timespec="seconds"),
        "total_questions": total,
        "escalations": escalations,
        "escalation_rate": round(escalations / total, 3) if total else 0.0,
        "language_split": {"ar": langs.get("ar", 0), "en": langs.get("en", 0)},
        "channel_split": {"qa": channels.get("qa", 0), "ai_chat": channels.get("ai_chat", 0)},
        "mode_split": {"external": modes.get("external", 0), "internal": modes.get("internal", 0)},
        "series": [{"bucket": k, "questions": series.get(k, 0), "escalations": esc_series.get(k, 0),
                    "views": nav_series.get(k, 0)} for k in keys],
        "top_topics": [{"id": t, "count": c, "title_ar": pkgs[t].title_ar if t in pkgs else t,
                        "title_en": pkgs[t].title_en if t in pkgs else t} for t, c in topics.most_common(limit)],
        "top_questions": [{"question": q, "count": c} for q, c in questions.most_common(limit)],
        "navigation": {"views": [{"target": t, "count": c} for t, c in views.most_common(limit)],
                       "role_switches": [{"role": t, "count": c} for t, c in role_switches.most_common()],
                       "events": dict(by_event), "total_events": len(nav)},
    }
