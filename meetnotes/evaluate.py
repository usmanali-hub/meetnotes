"""Score predictions against the labelled set in data/labelled.json.

Matching rule: a prediction matches a gold action when every gold keyword
appears (case-insensitive substring) in the predicted task text. Matching is
greedy, one-to-one, in gold order. Owner accuracy is measured over matched
pairs; deadline accuracy over matched pairs whose gold deadline is not null.
"""
from __future__ import annotations

import json
from pathlib import Path

from .baseline import baseline_actions
from .extract import extract
from .parser import parse_transcript


def _matches(task: str, keywords: list[str]) -> bool:
    lowered = task.lower()
    return all(k.lower() in lowered for k in keywords)


def score(predictions: list[dict], gold: list[dict]) -> dict:
    used: set[int] = set()
    matched = owner_ok = deadline_total = deadline_ok = 0
    for item in gold:
        for i, pred in enumerate(predictions):
            if i in used or not _matches(pred["task"], item["keywords"]):
                continue
            used.add(i)
            matched += 1
            if pred.get("owner") == item.get("owner"):
                owner_ok += 1
            if item.get("deadline"):
                deadline_total += 1
                if pred.get("deadline") == item["deadline"]:
                    deadline_ok += 1
            break
    precision = matched / len(predictions) if predictions else 0.0
    recall = matched / len(gold) if gold else 0.0
    f1 = (2 * precision * recall / (precision + recall)
          if precision + recall else 0.0)
    return {
        "predicted": len(predictions), "gold": len(gold), "matched": matched,
        "precision": precision, "recall": recall, "f1": f1,
        "owner_correct": owner_ok,
        "owner_accuracy": owner_ok / matched if matched else 0.0,
        "deadline_correct": deadline_ok, "deadline_total": deadline_total,
        "deadline_accuracy": (deadline_ok / deadline_total
                              if deadline_total else 0.0),
    }


def evaluate(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    system_pred: list[dict] = []
    baseline_pred: list[dict] = []
    gold_all: list[dict] = []
    # Score per transcript, then aggregate counts (matching must not cross
    # transcript boundaries).
    totals = {"system": None, "baseline": None}
    for entry in data["transcripts"]:
        transcript = parse_transcript(entry["transcript"])
        notes = extract(transcript)
        system = [{"task": a.task, "owner": a.owner,
                   "deadline": a.deadline.iso if a.deadline else None}
                  for a in notes.actions]
        base = baseline_actions(transcript)
        for name, preds in (("system", system), ("baseline", base)):
            result = score(preds, entry["gold_actions"])
            if totals[name] is None:
                totals[name] = dict(result)
            else:
                for key in ("predicted", "gold", "matched", "owner_correct",
                            "deadline_correct", "deadline_total"):
                    totals[name][key] += result[key]
        system_pred += system
        baseline_pred += base
        gold_all += entry["gold_actions"]
    for name in totals:
        t = totals[name]
        t["precision"] = t["matched"] / t["predicted"] if t["predicted"] else 0.0
        t["recall"] = t["matched"] / t["gold"] if t["gold"] else 0.0
        p, r = t["precision"], t["recall"]
        t["f1"] = 2 * p * r / (p + r) if p + r else 0.0
        t["owner_accuracy"] = (t["owner_correct"] / t["matched"]
                               if t["matched"] else 0.0)
        t["deadline_accuracy"] = (t["deadline_correct"] / t["deadline_total"]
                                  if t["deadline_total"] else 0.0)
    return {"transcripts": len(data["transcripts"]),
            "gold_actions": len(gold_all), **totals}


def format_report(result: dict) -> str:
    lines = [
        f"Transcripts: {result['transcripts']}  "
        f"Gold actions: {result['gold_actions']}",
        f"{'':<10}{'pred':>6}{'match':>7}{'P':>8}{'R':>8}{'F1':>8}"
        f"{'owner':>9}{'deadline':>10}",
    ]
    for name in ("system", "baseline"):
        t = result[name]
        lines.append(
            f"{name:<10}{t['predicted']:>6}{t['matched']:>7}"
            f"{t['precision']:>8.3f}{t['recall']:>8.3f}{t['f1']:>8.3f}"
            f"{t['owner_accuracy']:>9.3f}{t['deadline_accuracy']:>10.3f}")
    return "\n".join(lines)
