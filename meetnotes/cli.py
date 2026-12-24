"""Command line interface.

    python -m meetnotes transcript.txt [--format md|json] [--date YYYY-MM-DD]
    python -m meetnotes evaluate data/labelled.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .evaluate import evaluate, format_report
from .extract import extract
from .parser import parse_transcript
from .report import to_markdown


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "evaluate":
        parser = argparse.ArgumentParser(
            prog="meetnotes evaluate",
            description="Score against a labelled set.")
        parser.add_argument("labelled", help="path to labelled JSON file")
        args = parser.parse_args(argv[1:])
        print(format_report(evaluate(args.labelled)))
        return 0

    parser = argparse.ArgumentParser(
        prog="meetnotes",
        description="Turn a meeting transcript into actions, owners, "
                    "deadlines, decisions, and open questions. "
                    "Use 'meetnotes evaluate <labelled.json>' to score "
                    "against a labelled set.")
    parser.add_argument("transcript", nargs="?",
                        help="transcript text file, or - for stdin")
    parser.add_argument("--format", choices=("md", "json"), default="md")
    parser.add_argument("--date", help="meeting date YYYY-MM-DD "
                                       "(overrides the Date: header)")
    parser.add_argument("--output", "-o", help="write here instead of stdout")
    args = parser.parse_args(argv)

    if not args.transcript:
        parser.print_help()
        return 2
    text = (sys.stdin.read() if args.transcript == "-"
            else Path(args.transcript).read_text(encoding="utf-8"))
    meeting_date = date.fromisoformat(args.date) if args.date else None
    notes = extract(parse_transcript(text, meeting_date=meeting_date))
    output = (json.dumps(notes.to_dict(), indent=2) + "\n"
              if args.format == "json" else to_markdown(notes))
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
