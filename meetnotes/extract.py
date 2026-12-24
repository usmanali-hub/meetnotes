"""Rule-based extraction of action items, decisions, and open questions.

Every extracted item carries the evidence sentence it came from and a
confidence score that reflects how explicit the commitment language was
(explicit ``Action:`` marker > ``I will`` > a request > ``we need to``).
No model, no network: plain patterns over sentences, so every decision the
system makes can be pointed at in this file.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .deadlines import Deadline, find_deadline
from .parser import Transcript, Turn, split_sentences

# Verbs that make "I will ___" a statement of state, not a task.
_NON_TASK = {"be", "see", "hope", "wish", "guess", "suppose", "imagine"}
# Idioms that are not commitments even though they match the patterns.
_IDIOMS = ("see you", "let's see", "we'll see", "i'll see", "time will tell")


@dataclass
class ActionItem:
    task: str
    owner: str | None
    deadline: Deadline | None
    confidence: float
    evidence: str
    speaker: str
    timestamp: str | None = None
    duplicates: int = 0

    def to_dict(self) -> dict:
        return {
            "task": self.task,
            "owner": self.owner,
            "deadline": self.deadline.iso if self.deadline else None,
            "deadline_raw": self.deadline.raw if self.deadline else None,
            "confidence": round(self.confidence, 2),
            "evidence": self.evidence,
            "speaker": self.speaker,
            "timestamp": self.timestamp,
            "duplicates": self.duplicates,
        }


@dataclass
class Note:
    text: str
    evidence: str
    speaker: str
    timestamp: str | None = None

    def to_dict(self) -> dict:
        return {"text": self.text, "evidence": self.evidence,
                "speaker": self.speaker, "timestamp": self.timestamp}


@dataclass
class MeetingNotes:
    title: str | None
    meeting_date: str | None
    speakers: list[str]
    actions: list[ActionItem] = field(default_factory=list)
    decisions: list[Note] = field(default_factory=list)
    open_questions: list[Note] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "meeting_date": self.meeting_date,
            "speakers": self.speakers,
            "actions": [a.to_dict() for a in self.actions],
            "decisions": [d.to_dict() for d in self.decisions],
            "open_questions": [q.to_dict() for q in self.open_questions],
        }


class _Names:
    """Resolve first-name mentions to the full speaker name when known."""

    def __init__(self, speakers: list[str]):
        self.speakers = speakers
        self.by_first: dict[str, str] = {}
        for name in speakers:
            self.by_first.setdefault(name.split()[0].lower(), name)

    def resolve(self, name: str | None) -> str | None:
        if not name:
            return None
        name = name.strip()
        if name in self.speakers:
            return name
        return self.by_first.get(name.split()[0].lower(), name)

    def mentioned(self, text: str) -> str | None:
        """First known speaker named in text (vocative or otherwise)."""
        for first, full in self.by_first.items():
            if re.search(rf"\b{re.escape(first)}\b", text, re.I):
                return full
        return None


def _clean_task(task: str) -> str:
    task = task.strip(" .;:!?\"“”")
    task = re.sub(r"^(?:please|kindly)\s+", "", task, flags=re.I)
    task = re.sub(r"\s+", " ", task)
    if task:
        task = task[0].upper() + task[1:]
    return task


def _is_non_task(task: str) -> bool:
    words = task.lower().split()
    if not words:
        return True
    if words[0] in _NON_TASK:
        return True
    return any(idiom in task.lower() for idiom in _IDIOMS)


# --- sentence-level patterns -------------------------------------------------
# Each handler returns (owner, task_text, confidence) or None.

def _patterns(names: _Names):
    first_names = "|".join(re.escape(s.split()[0]) for s in names.speakers) or r"(?!x)x"
    return [
        # Action: Priya to send the report / TODO: send the report
        ("marker", re.compile(
            r"^(?:action(?:\s+item)?|todo|to-do)\s*[:\-]\s*(.+)$", re.I)),
        # Assigned to Priya: send the report
        ("assigned", re.compile(
            r"^assigned to ([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*[:\-]\s*(.+)$", re.I)),
        # Let's have Priya send ... / Have Priya send ...
        ("have", re.compile(
            rf"^(?:let'?s have|have) ({first_names})\s+(.+)$", re.I)),
        # Priya, can you send ...? / Can you send ...? / Could you ...?
        ("request", re.compile(
            r"^(?:([A-Z][a-z]+)\s*,\s*)?(?:can|could|would|will) you\s+(.+?)\??$", re.I)),
        # I need you to ... / I want you to ...
        ("need_you", re.compile(
            r"^i (?:need|want) you to\s+(.+)$", re.I)),
        # Priya, please send ... / Priya please send ...
        ("vocative_please", re.compile(
            rf"^({first_names})\s*,?\s+please\s+(.+)$", re.I)),
        # Please send ... (owner from vocative elsewhere / other participant)
        ("please", re.compile(r"^please\s+(.+)$", re.I)),
        # I will / I'll / I shall / I'm going to / I agreed to ...
        ("self", re.compile(
            r"^i(?:\s+will|'ll|\s+shall|\s+am going to|'m going to|\s+agreed to|"
            r"\s+promise to)\s+(.+)$", re.I)),
        # Priya will / Priya is going to / Priya agreed to ...
        ("named_will", re.compile(
            rf"^({first_names})(?:\s+will|'ll|\s+is going to|'s going to|"
            r"\s+agreed to|\s+needs to|\s+has to)\s+(.+)$", re.I)),
        # Priya to send the report (assignment shorthand, known speakers only)
        ("named_to", re.compile(
            rf"^({first_names})\s+to\s+([a-z].+)$", re.I)),
        # We need to ... (owner unknown, low confidence)
        ("we_need", re.compile(r"^we (?:need|have) to\s+(.+)$", re.I)),
    ]


_DECISION = re.compile(
    r"^(?:decision\s*[:\-]\s*(.+)|we (?:decided|agreed) (?:to|that|on)\s+(.+)|"
    r"let'?s go with\s+(.+)|we(?:'ll| will) go with\s+(.+)|"
    r"it(?:'s| is) decided(?: that)?\s+(.+))$", re.I)
_QUESTION_MARKER = re.compile(
    r"^(?:open question|question)\s*[:\-]\s*(.+)$", re.I)
_UNRESOLVED = re.compile(
    r"^we (?:still )?(?:need to (?:figure out|decide|determine)|"
    r"haven'?t decided|don'?t know)\s+(.+)$", re.I)
_NEGATED = re.compile(r"\b(?:will not|won'?t|shall not|not going to)\b", re.I)
_CONDITIONAL = re.compile(r"^(?:if|when|unless)\b", re.I)


def _other_participant(names: _Names, speaker: str) -> str | None:
    """In a two-person meeting, 'you' unambiguously means the other person."""
    if len(names.speakers) == 2:
        return next(s for s in names.speakers if s != speaker)
    return None


def _match_sentence(sentence: str, turn: Turn, names: _Names):
    """Return (owner, task, confidence) for an action sentence, else None."""
    s = sentence.strip()
    if _NEGATED.search(s) or _CONDITIONAL.match(s):
        return None
    for kind, pattern in _patterns(names):
        m = pattern.match(s)
        if not m:
            continue
        if kind == "marker":
            body = m.group(1)
            inner = re.match(
                r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+to\s+(.+)$", body)
            if inner and names.resolve(inner.group(1)):
                return names.resolve(inner.group(1)), inner.group(2), 0.95
            return turn.speaker, body, 0.95
        if kind == "assigned":
            return names.resolve(m.group(1)), m.group(2), 0.95
        if kind == "have":
            return names.resolve(m.group(1)), m.group(2), 0.85
        if kind == "request":
            owner = (names.resolve(m.group(1)) if m.group(1)
                     else names.mentioned(s) or _other_participant(names, turn.speaker))
            # "Will you be ..." is a state question, not a task.
            if m.group(2).lower().startswith(("be ", "have ")):
                return None
            return owner, m.group(2), 0.80
        if kind == "need_you":
            owner = names.mentioned(s) or _other_participant(names, turn.speaker)
            return owner, m.group(1), 0.85
        if kind == "vocative_please":
            return names.resolve(m.group(1)), m.group(2), 0.85
        if kind == "please":
            owner = names.mentioned(s) or _other_participant(names, turn.speaker)
            return owner, m.group(1), 0.75
        if kind == "self":
            return turn.speaker, m.group(1), 0.90
        if kind == "named_will":
            return names.resolve(m.group(1)), m.group(2), 0.88
        if kind == "named_to":
            return names.resolve(m.group(1)), m.group(2), 0.85
        if kind == "we_need":
            return None, m.group(1), 0.55
    return None


def _tokens(task: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", task.lower()))


def deduplicate(actions: list[ActionItem]) -> list[ActionItem]:
    """Merge near-identical actions (same owner, token Jaccard >= 0.8).

    The higher-confidence copy survives; merged copies are counted in
    ``duplicates`` so nothing silently disappears.
    """
    kept: list[ActionItem] = []
    for action in actions:
        merged = False
        for existing in kept:
            if existing.owner != action.owner:
                continue
            a, b = _tokens(existing.task), _tokens(action.task)
            jaccard = len(a & b) / len(a | b) if a | b else 1.0
            if jaccard >= 0.8:
                if action.confidence > existing.confidence:
                    action.duplicates = existing.duplicates + 1
                    kept[kept.index(existing)] = action
                else:
                    existing.duplicates += 1
                merged = True
                break
        if not merged:
            kept.append(action)
    return kept


def extract(transcript: Transcript) -> MeetingNotes:
    names = _Names(transcript.speakers)
    notes = MeetingNotes(
        title=transcript.title,
        meeting_date=(transcript.meeting_date.isoformat()
                      if transcript.meeting_date else None),
        speakers=transcript.speakers,
    )
    for turn in transcript.turns:
        for sentence in split_sentences(turn.text):
            s = sentence.strip()
            decision = _DECISION.match(s.rstrip("."))
            if decision:
                text = next(g for g in decision.groups() if g)
                notes.decisions.append(Note(
                    text=_clean_task(text), evidence=s,
                    speaker=turn.speaker, timestamp=turn.timestamp))
                continue
            q_marker = _QUESTION_MARKER.match(s)
            unresolved = _UNRESOLVED.match(s.rstrip("."))
            if q_marker or unresolved:
                marker = q_marker or unresolved
                notes.open_questions.append(Note(
                    text=_clean_task(marker.group(1)), evidence=s,
                    speaker=turn.speaker, timestamp=turn.timestamp))
                continue
            matched = _match_sentence(s, turn, names)
            if matched is None:
                if s.endswith("?"):
                    notes.open_questions.append(Note(
                        text=_clean_task(s), evidence=s,
                        speaker=turn.speaker, timestamp=turn.timestamp))
                continue
            owner, raw_task, confidence = matched
            deadline, cleaned = find_deadline(
                raw_task.rstrip(".!?"), transcript.meeting_date)
            task = _clean_task(cleaned)
            if _is_non_task(task) or len(task.split()) < 2:
                continue
            if deadline is None:
                confidence = round(confidence - 0.05, 2)
            notes.actions.append(ActionItem(
                task=task, owner=owner, deadline=deadline,
                confidence=confidence, evidence=s, speaker=turn.speaker,
                timestamp=turn.timestamp))
    notes.actions = deduplicate(notes.actions)
    return notes
