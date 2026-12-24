"""Naive baseline: every sentence containing the keyword "will".

No owner resolution, no deadline parsing, no filtering. It exists so the
evaluation can show what the rule system adds over keyword search alone.
"""
from __future__ import annotations

import re

from .parser import Transcript, split_sentences


def baseline_actions(transcript: Transcript) -> list[dict]:
    predictions = []
    for turn in transcript.turns:
        for sentence in split_sentences(turn.text):
            if re.search(r"\bwill\b", sentence, re.I):
                predictions.append({
                    "task": sentence.strip(" ."),
                    "owner": None,
                    "deadline": None,
                })
    return predictions
