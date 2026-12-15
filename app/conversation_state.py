"""Typed topic state shared by the conversation pilot and shadow replay."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .models import ChatTurn
from .session_context import (ASSESSMENT_FIELDS, CHOICES, Fact, FactObservation, SessionMemory, observe_user_facts,
                              subject_for, subject_for_answer, topic_request)
from .tax_answers import question_key
from .tax_dialogue import tax_actions

SHADOW_TURNS = 64
MAX_FRAMES = 8
STATE_VERSION = 1
STATE_KEY = "typed_conversation"
log = logging.getLogger("uvicorn.error.conversation_shadow")

Transition = Literal["continue", "start", "switch", "resume", "clarify"]


@dataclass(frozen=True)
class ConversationFact:
    observation: FactObservation
    turn_id: str
    supersedes: str | None = None


@dataclass(frozen=True)
class PendingQuestion:
    kind: str
    turn_id: str


@dataclass(frozen=True)
class ReviewedReply:
    topic_id: str
    turn_id: str


@dataclass(frozen=True)
class TopicFrame:
    subject: str
    anchor: str
    actions: frozenset[str] = frozenset()
    facts: dict[str, ConversationFact] = field(default_factory=dict)
    pending: PendingQuestion | None = None
    last_review: ReviewedReply | None = None


@dataclass(frozen=True)
class ConversationState:
    # Most recently active first. A new scenario can share an older frame's subject.
    frames: tuple[TopicFrame, ...] = ()
    active: TopicFrame | None = None
    needs_resume_clarification: bool = False

    def activate(self, frame: TopicFrame) -> ConversationState:
        older = tuple(item for item in self.frames if item.anchor != frame.anchor)
        return ConversationState((frame, *older)[:MAX_FRAMES], frame)


class StateSnapshot(BaseModel):
    version: Literal[1]
    frames: tuple[TopicFrame, ...] = Field(max_length=MAX_FRAMES)
    active_anchor: str | None
    needs_resume_clarification: bool = False


def load_snapshot(payload: dict) -> ConversationState:
    snapshot = StateSnapshot.model_validate(payload)
    active = next((frame for frame in snapshot.frames if frame.anchor == snapshot.active_anchor), None)
    if snapshot.active_anchor and not active:
        raise ValueError("Typed state has an unknown active frame")
    return ConversationState(snapshot.frames, active, snapshot.needs_resume_clarification)


def dump_snapshot(state: ConversationState) -> dict:
    return StateSnapshot(version=STATE_VERSION, frames=state.frames,
                         active_anchor=state.active.anchor if state.active else None,
                         needs_resume_clarification=state.needs_resume_clarification).model_dump(mode="json")


def pilot_admits(session_id: str, percent: int) -> bool:
    """Server-issued random IDs give each conversation a stable percentile."""
    return int(session_id[-8:], 16) * 100 < percent * 2**32


def serving_memory(state: ConversationState, legacy: SessionMemory, *, resumed: bool) -> SessionMemory:
    """Pass typed facts through the existing applicability and reviewed-answer checks."""
    frame = state.active
    if not frame or frame.subject != legacy.subject:
        return legacy
    facts = {name: Fact(fact.observation.value, fact.turn_id) for name, fact in frame.facts.items()}
    if resumed:
        previous = {name: fact for name, fact in legacy.facts.items() if name not in ASSESSMENT_FIELDS}
        return replace(legacy, anchor=frame.anchor, facts={**previous, **facts}, pending=(), last_answer=None)
    return replace(legacy, facts={**legacy.facts, **facts})


@dataclass(frozen=True)
class ShadowComparison:
    state: ConversationState
    transition: Transition
    differences: tuple[str, ...]
    fact_updates: tuple[str, ...]


def apply_message(
    state: ConversationState, user: ChatTurn, question: str, today: date,
) -> tuple[ConversationState, Transition]:
    key = question_key(question)
    request = topic_request(key)
    frame = state.active
    if frame and frame.pending and request == "ordinary":
        choices = CHOICES.get(frame.pending.kind, ())
        choice = SessionMemory(pending=choices).choice(key)
        if choice and choice.question:
            key = question_key(choice.question)
    subject = subject_for(key)
    transition: Transition = "continue"
    if request == "resume":
        candidates = [item for item in state.frames if item.subject == subject]
        if len(candidates) != 1:
            return replace(state, active=None, needs_resume_clarification=True), "clarify"
        frame = candidates[0]
        transition = "resume"
    elif request == "new" or (subject and (not frame or subject != frame.subject)):
        transition = "switch" if state.frames else "start"
        frame = TopicFrame(subject, user.id) if subject else None
    if not frame:
        if state.needs_resume_clarification and request != "new":
            return state, "clarify"
        return replace(state, active=None, needs_resume_clarification=False), transition

    observations, _ = observe_user_facts(key, frame.subject, today)
    if state.needs_resume_clarification and request == "ordinary" and not any(
        fact.status == "confirmed" for fact in observations.values()
    ):
        return state, "clarify"
    facts = {name: fact for name, fact in frame.facts.items()
             if transition != "resume" or name not in {"assessment_expected", "assessment_unlabeled"}}
    reviewed = frame.last_review
    pending = frame.pending
    for name, observation in observations.items():
        previous = facts.get(name)
        if previous and previous.observation == observation:
            continue
        facts[name] = ConversationFact(observation, user.id, previous.turn_id if previous else None)
        reviewed = None
        pending = None
    actions = frozenset(tax_actions(key)) or frame.actions
    return state.activate(replace(frame, actions=actions, facts=facts, last_review=reviewed,
                                  pending=pending)), transition


def observe_reply(state: ConversationState, user: ChatTurn, reply: ChatTurn, display: dict, *,
                  assessment_updates: dict[str, str] | None = None) -> ConversationState:
    """Use emitted review IDs and fixed choice metadata as inputs for later turns."""
    frame = state.active
    if assessment_updates and frame and frame.subject == "built":
        facts = {name: fact for name, fact in frame.facts.items() if name not in assessment_updates}
        for name, value in assessment_updates.items():
            if value:
                prior = frame.facts.get(name)
                facts[name] = ConversationFact(FactObservation(value, "confirmed"), user.id, prior.turn_id if prior else None)
        return state.activate(replace(frame, facts=facts))
    if display.get("answered_by") == "verified-source" and len(reply.matched_ids) == 1:
        topic = reply.matched_ids[0]
        subject = subject_for_answer(topic)
        if subject and (not frame or subject != frame.subject):
            frame = TopicFrame(subject, user.id)
        if frame:
            return state.activate(replace(frame, pending=None, last_review=ReviewedReply(topic, reply.id)))
    if frame and display.get("clarifying_question"):
        follow_ups = display.get("follow_ups")
        kind = next((name for name, choices in CHOICES.items()
                     if [choice.label(reply.lang) for choice in choices] == follow_ups), "other")
        return state.activate(replace(frame, pending=PendingQuestion(kind, reply.id)))
    return state


def compare_turn(
    turns: list[tuple[ChatTurn, dict]], question: str, today: date, legacy: SessionMemory,
) -> ShadowComparison:
    """Replay existing turns and compare the latest decision before its reply is observed."""
    state = ConversationState()
    user = None
    transition: Transition = "continue"
    for index, (turn, display) in enumerate(turns):
        if turn.role == "user":
            user = turn
        elif user:
            latest = index == len(turns) - 1
            if latest or " [attached:" not in user.content:
                state, transition = apply_message(state, user, question if latest else user.content, today)
                if latest:
                    break
                if transition != "clarify":
                    state = observe_reply(state, user, turn, display)
            user = None
    frame = state.active
    facts = {name: fact.observation.value for name, fact in frame.facts.items()} if frame else {}
    differences = tuple(
        field_name for field_name, differs in (
            ("subject", (frame.subject if frame else None) != legacy.subject),
            ("facts", facts != {name: fact.value for name, fact in legacy.facts.items()}),
        ) if differs
    )
    updates = tuple(f"{name}:{fact.observation.status}" for name, fact in frame.facts.items()
                    if user and fact.turn_id == user.id) if frame else ()
    return ShadowComparison(state, transition, differences, updates)


def log_comparison(result: ShadowComparison, *, transport: str, lang: str, elapsed_ms: float, bounded: bool) -> None:
    # Log only bounded categories and timing. Frame identities, values, and provenance stay in memory.
    log.info("conversation_shadow version=%d transport=%s lang=%s transition=%s differences=%s "
             "fact_updates=%s bounded=%s elapsed_ms=%.2f",
             STATE_VERSION, transport, lang, result.transition, ",".join(result.differences) or "none",
             ",".join(result.fact_updates) or "none", bounded, elapsed_ms)
