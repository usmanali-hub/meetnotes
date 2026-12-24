"""Deadline phrase parsing and resolution against a meeting date.

All rules are deterministic and documented here because weekday phrases are
genuinely ambiguous in English:

* ``by Friday``  -> the first Friday on or after the meeting date.
* ``next Friday`` -> the Friday after that first Friday (first Friday + 7d).
* ``end of week`` / ``EOW`` -> the Friday of the meeting week (the meeting
  date itself if the meeting is on/after Friday).
* ``next week`` -> meeting date + 7 days.
* ``end of next week`` -> Friday of the following week.
* ``in N days`` / ``in a week`` -> meeting date + N / + 7 days.
* Explicit dates without a year take the meeting year, rolling to the next
  year if that date is already well in the past (> 180 days before).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7,
    "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_MO = "|".join(sorted(MONTHS, key=len, reverse=True))


@dataclass(frozen=True)
class Deadline:
    raw: str          # phrase as it appeared, e.g. "by Friday"
    date: date | None  # resolved date, None if no meeting date to anchor to
    kind: str         # weekday | relative | explicit | eod | ...

    @property
    def iso(self) -> str | None:
        return self.date.isoformat() if self.date else None


def _next_weekday(anchor: date, weekday: int) -> date:
    """First date with `weekday` on or after anchor."""
    return anchor + timedelta(days=(weekday - anchor.weekday()) % 7)


def _explicit(month: int, day: int, year: int | None, anchor: date | None) -> date | None:
    if year is not None:
        try:
            return date(year, month, day)
        except ValueError:
            return None
    if anchor is None:
        return None
    try:
        candidate = date(anchor.year, month, day)
    except ValueError:
        return None
    if (anchor - candidate).days > 180:
        candidate = date(anchor.year + 1, month, day)
    return candidate


# Ordered patterns: (regex, kind, resolver(match, anchor) -> date|None)
# Each regex must capture the whole phrase in group 0 so it can be stripped
# from the task text.
_PATTERNS: list[tuple[re.Pattern, str, object]] = []


def _add(pattern: str, kind: str, resolver) -> None:
    _PATTERNS.append((re.compile(pattern, re.I), kind, resolver))


# --- explicit dates first (most specific) -----------------------------------
_add(r"\b(?:by|on|before|due)\s+(\d{4})-(\d{1,2})-(\d{1,2})\b", "explicit",
     lambda m, a: _explicit(int(m.group(2)), int(m.group(3)), int(m.group(1)), a))
_add(rf"\b(?:by|on|before|due)\s+({_MO})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b",
     "explicit",
     lambda m, a: _explicit(MONTHS[m.group(1).lower()], int(m.group(2)),
                             int(m.group(3)) if m.group(3) else None, a))
_add(rf"\b(?:by|on|before|due)\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MO})\.?(?:,?\s+(\d{{4}}))?\b",
     "explicit",
     lambda m, a: _explicit(MONTHS[m.group(2).lower()], int(m.group(1)),
                             int(m.group(3)) if m.group(3) else None, a))
# US-style MM/DD/YYYY
_add(r"\b(?:by|on|before|due)\s+(\d{1,2})/(\d{1,2})/(\d{4})\b", "explicit",
     lambda m, a: _explicit(int(m.group(1)), int(m.group(2)), int(m.group(3)), a))

# --- end-of-period phrases ----------------------------------------------------
_add(r"\b(?:by\s+)?(?:eod|end of (?:the )?day)\s+tomorrow\b", "eod",
     lambda m, a: a + timedelta(days=1) if a else None)
_add(r"\b(?:by\s+)?tomorrow\s+(?:eod|end of (?:the )?day)\b", "eod",
     lambda m, a: a + timedelta(days=1) if a else None)
_add(r"\b(?:by\s+)?(?:eod|end of (?:the )?day)(?:\s+today)?\b", "eod",
     lambda m, a: a)
_add(r"\b(?:by\s+)?end of next week\b", "relative",
     lambda m, a: _next_weekday(a, 4) + timedelta(days=7) if a else None)
_add(r"\b(?:by\s+)?(?:eow|end of (?:the )?week)\b", "relative",
     lambda m, a: _next_weekday(a, 4) if a else None)

# --- relative -----------------------------------------------------------------
_add(r"\b(?:by\s+)?tomorrow\b", "relative",
     lambda m, a: a + timedelta(days=1) if a else None)
_add(r"\b(?:by\s+)?today\b", "relative", lambda m, a: a)
_add(r"\bin\s+(\d+)\s+days?\b", "relative",
     lambda m, a: a + timedelta(days=int(m.group(1))) if a else None)
_add(r"\bin\s+(?:a|one)\s+week\b", "relative",
     lambda m, a: a + timedelta(days=7) if a else None)
_add(r"\b(?:by\s+)?next week\b", "relative",
     lambda m, a: a + timedelta(days=7) if a else None)

# --- weekdays -------------------------------------------------------------------
_add(rf"\b(?:by|on|before)\s+next\s+({_WD})\b", "weekday",
     lambda m, a: _next_weekday(a, WEEKDAYS[m.group(1).lower()]) + timedelta(days=7) if a else None)
_add(rf"\b(?:by|on|before|due)\s+({_WD})\b", "weekday",
     lambda m, a: _next_weekday(a, WEEKDAYS[m.group(1).lower()]) if a else None)
# Bare trailing weekday: "... send the report Friday."
_add(rf"\s+({_WD})\.?$", "weekday",
     lambda m, a: _next_weekday(a, WEEKDAYS[m.group(1).lower()]) if a else None)


def find_deadline(text: str, anchor: date | None) -> tuple[Deadline | None, str]:
    """Return (deadline, text-with-deadline-phrase-removed).

    If no phrase matches, returns (None, text unchanged). The first matching
    pattern in specificity order wins; within a pattern, the earliest match.
    """
    for pattern, kind, resolver in _PATTERNS:
        match = pattern.search(text)
        if match:
            resolved = resolver(match, anchor)  # type: ignore[operator]
            cleaned = (text[:match.start()] + " " + text[match.end():])
            cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;")
            return Deadline(raw=match.group(0).strip(), date=resolved, kind=kind), cleaned
    return None, text


def parse_deadline(text: str, anchor: date | None) -> Deadline | None:
    """Convenience wrapper when the cleaned text is not needed."""
    return find_deadline(text, anchor)[0]
