"""Markdown report rendering."""
from __future__ import annotations

from .extract import MeetingNotes


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(notes: MeetingNotes) -> str:
    lines = [f"# {notes.title or 'Meeting notes'}", ""]
    meta = []
    if notes.meeting_date:
        meta.append(f"Date: {notes.meeting_date}")
    if notes.speakers:
        meta.append("Speakers: " + ", ".join(notes.speakers))
    if meta:
        lines += ["  \n".join(meta), ""]
    lines += ["## Action items", ""]
    if notes.actions:
        lines += ["| Owner | Task | Deadline | Confidence | Evidence |",
                  "|---|---|---|---|---|"]
        for a in notes.actions:
            deadline = (a.deadline.iso or a.deadline.raw) if a.deadline else "—"
            lines.append(
                f"| {_cell(a.owner or 'unassigned')} | {_cell(a.task)} "
                f"| {deadline} | {a.confidence:.2f} | {_cell(a.evidence)} |")
    else:
        lines.append("No action items found.")
    lines += ["", "## Decisions", ""]
    lines += ([f"- {d.text} _(said by {d.speaker})_" for d in notes.decisions]
              or ["No decisions recorded."])
    lines += ["", "## Open questions", ""]
    lines += ([f"- {q.text} _(asked by {q.speaker})_"
               for q in notes.open_questions]
              or ["No open questions."])
    return "\n".join(lines) + "\n"
