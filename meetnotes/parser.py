"""Transcript parsing: speaker turns, timestamps, and meeting metadata.

Accepted turn formats (one per line; other lines continue the last turn)::

    [00:01:23] Alice Chen: text
    00:01 Alice: text
    Alice Chen (00:01:23): text
    Alice: text

Optional header lines before the first turn::

    Title: Weekly sync
    Date: 2026-12-21
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

# Speaker names: 1-4 capitalised words (allow hyphens/apostrophes).
_NAME = r"[A-Z][A-Za-z'’.-]*(?:\s+[A-Z][A-Za-z'’.-]*){0,3}"
_TS = r"\d{1,2}:\d{2}(?::\d{2})?"

_TURN_PATTERNS = [
    re.compile(rf"^\[({_TS})\]\s*({_NAME})\s*:\s*(.*)$"),
    re.compile(rf"^({_TS})\s+({_NAME})\s*:\s*(.*)$"),
    re.compile(rf"^({_NAME})\s*\(\s*({_TS})\s*\)\s*:\s*(.*)$"),  # groups swapped
    re.compile(rf"^({_NAME})\s*:\s*(.*)$"),
]
_HEADER = re.compile(r"^(title|date|meeting)\s*:\s*(.+)$", re.I)


def timestamp_seconds(ts: str) -> int:
    parts = [int(p) for p in ts.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


@dataclass
class Turn:
    speaker: str
    text: str
    timestamp: str | None = None
    line_no: int = 0

    @property
    def seconds(self) -> int | None:
        return timestamp_seconds(self.timestamp) if self.timestamp else None


@dataclass
class Transcript:
    turns: list[Turn] = field(default_factory=list)
    title: str | None = None
    meeting_date: date | None = None

    @property
    def speakers(self) -> list[str]:
        """Unique speakers in first-appearance order."""
        seen: list[str] = []
        for turn in self.turns:
            if turn.speaker not in seen:
                seen.append(turn.speaker)
        return seen


def _parse_date(value: str) -> date | None:
    value = value.strip()
    for fmt_len in (10,):
        try:
            return date.fromisoformat(value[:fmt_len])
        except ValueError:
            pass
    return None


def parse_transcript(text: str, meeting_date: date | None = None) -> Transcript:
    transcript = Transcript(meeting_date=meeting_date)
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if not transcript.turns:
            header = _HEADER.match(line)
            if header:
                key, value = header.group(1).lower(), header.group(2).strip()
                if key in ("title", "meeting"):
                    transcript.title = value
                elif key == "date" and transcript.meeting_date is None:
                    transcript.meeting_date = _parse_date(value)
                continue
        matched = False
        for i, pattern in enumerate(_TURN_PATTERNS):
            m = pattern.match(line)
            if not m:
                continue
            if i == 0 or i == 1:
                ts, speaker, body = m.group(1), m.group(2), m.group(3)
            elif i == 2:
                speaker, ts, body = m.group(1), m.group(2), m.group(3)
            else:
                speaker, ts, body = m.group(1), None, m.group(2)
            # Guard: a header-like "Note: ..." line is not a speaker turn
            # unless the name is a single capitalised word followed by a
            # sentence; common labels are excluded explicitly.
            if speaker.lower() in {"note", "notes", "action", "todo", "decision",
                                   "question", "date", "title", "agenda"}:
                break
            transcript.turns.append(
                Turn(speaker=speaker.strip(), text=body.strip(),
                     timestamp=ts, line_no=line_no))
            matched = True
            break
        if not matched and transcript.turns:
            # Continuation of the previous turn.
            transcript.turns[-1].text = (
                transcript.turns[-1].text + " " + line).strip()
    return transcript


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“'(])")


def split_sentences(text: str) -> list[str]:
    """Split a turn into sentences, keeping terminal punctuation."""
    text = text.strip()
    if not text:
        return []
    parts = _SENTENCE_SPLIT.split(text)
    return [p.strip() for p in parts if p.strip()]
