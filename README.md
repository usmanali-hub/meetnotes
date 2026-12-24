# meetnotes

Transcripts to actions, owners, deadlines — a rule-based meeting-note
extractor in pure Python 3.12 (standard library only, no dependencies).

It parses speaker turns and timestamps, then extracts action items with an
owner, a resolved deadline, a confidence score, and the exact evidence
sentence each item came from. It also records decisions and open questions,
and emits a Markdown report or JSON.

## Results

Measured on the labelled set in [`data/labelled.json`](data/labelled.json):
14 short transcripts, 52 gold action items. **This is an author-written
labelled set, not a public benchmark** — the transcripts were written by hand
for this repo, so the numbers show the rules work on clean, explicit meeting
language; they will not transfer unchanged to messy real transcripts.

A prediction matches a gold item when every gold keyword appears in the
predicted task text (greedy one-to-one matching per transcript). Owner
accuracy is over matched items; deadline accuracy is over matched items
whose gold deadline is not null. The baseline is naive keyword search: every
sentence containing "will", with no owner or deadline.

| System | Predicted | Matched | Precision | Recall | F1 | Owner acc. | Deadline acc. |
|---|---|---|---|---|---|---|---|
| meetnotes | 51 | 49 | 0.961 | 0.942 | 0.951 | 0.980 (48/49) | 0.979 (46/47) |
| Baseline ("will" lines) | 19 | 12 | 0.632 | 0.231 | 0.338 | 0.000 (0/12) | 0.000 (0/11) |

Reproduce with:

```bash
python3 -m meetnotes evaluate data/labelled.json
```

## How to run

No installation or dependencies needed (Python 3.12+):

```bash
python3 -m meetnotes examples/sample_transcript.txt          # Markdown report
python3 -m meetnotes examples/sample_transcript.txt --format json
python3 -m meetnotes transcript.txt --date 2026-12-21 -o notes.md
cat transcript.txt | python3 -m meetnotes -                  # stdin
python3 -m unittest discover -s tests                        # 80 tests
```

Input format — optional `Title:`/`Date:` headers, then one speaker turn per
line (timestamps optional, in any of the forms shown); other lines continue
the previous turn:

```text
Title: Weekly product sync
Date: 2026-12-21
[00:00:12] Alice Chen: I will send the budget draft by Friday.
Priya Sharma: I'll review the vendor quotes by tomorrow.
Marco Ruiz (00:01:05): Priya, can you book the venue by Dec 28?
```

Output for the sample (abridged):

| Owner | Task | Deadline | Confidence | Evidence |
|---|---|---|---|---|
| Alice Chen | Send the budget draft | 2026-12-25 | 0.90 | I will send the budget draft by Friday. |
| Priya Sharma | Review the vendor quotes | 2026-12-22 | 0.90 | I'll review the vendor quotes by tomorrow. |
| Priya Sharma | Book the venue | 2026-12-28 | 0.80 | Priya, can you book the venue by Dec 28? |

Decisions ("We decided to…", "Decision: …", "Let's go with…") and open
questions (questions that are not requests, "Open question: …", "We still
need to decide…") are reported in their own sections.

## What it recognises

Commitment patterns, in the order they are tried: `Action:`/`TODO:` markers
(with optional `Name to …`), `Assigned to Name: …`, `Let's have Name …`,
requests (`Name, can/could/would you …?`), `I need you to …`,
`Name, please …`, bare `Please …`, `I will / I'll / I shall / I'm going to /
I agreed to / I promise to …`, `Name will / is going to / agreed to / needs
to …`, assignment shorthand (`Name to …` for known speakers), and
`We need to …` (low confidence, unassigned). Negated ("I will not…") and
conditional ("If it works, I will…") sentences are skipped, as are state
statements ("I will be travelling").

Deadlines resolve against the meeting date: weekdays (`by Friday`), `next
Friday`, `tomorrow`, `today`, `by EOD tomorrow`, `end of week` (Friday),
`end of next week`, `in 3 days`, `in a week`, `next week`, and explicit
dates (`2027-01-08`, `Dec 28`, `28 December`, `January 15, 2027`,
`01/15/2027`). A yearless explicit date that is already well past rolls to
the next year. Repeated commitments (same owner, near-identical task) are
deduplicated, with the merged count kept on the surviving item.

## Failure modes

These are real misses/false alarms from the labelled set and known limits of
the approach, named plainly:

- **Implicit actions are missed.** "The room booking still needs sorting
  out", "Someone should check the backup restores", and "The board pack
  still needs a finance appendix" are gold items the system does not extract
  (3 of the 52). There is no commitment pattern to match.
- **Vague commitments become false positives.** "I will think about the
  hiring plan" and "I will join the client call tomorrow" are extracted as
  actions although the gold set treats them as non-tasks (2 false positives).
- **Ambiguous owners stay unassigned.** A request with no vocative in a
  meeting of three or more ("Can you share the checklist?") gets owner
  `null` even when context implies a person; that is the one owner error in
  the labelled set. "We need to…" and bare "Please…" items are likewise
  unassigned rather than guessed.
- **"Next Friday" is genuinely ambiguous.** The system resolves it to the
  Friday after the coming Friday; the gold annotation in one transcript
  meant the coming Friday. That is the one deadline error in the set. The
  convention is documented in `meetnotes/deadlines.py` so it can be flipped
  in one place.
- **Times of day are not deadlines.** "I will send the agenda tonight"
  extracts the action with no deadline; "by 3pm" is not parsed.
- **Only known speakers can be named owners.** `Name will…` and `Name to…`
  only fire for people who speak in the transcript, so actions assigned to
  absent people are missed unless an `Action:`/`Assigned to` marker is used.
- **English, one sentence at a time.** Commitments split across sentences
  ("I'll handle that. The report, I mean.") are not joined, and non-English
  transcripts are out of scope.
- **The evaluation set is small and author-written** (14 transcripts,
  52 items, clean grammar). Precision/recall on real meeting transcripts
  with interruptions and filler would be lower; treat the table above as a
  regression check, not a field result.

## Design decisions

- **Rules over a model, on purpose.** Every extraction can be traced to a
  named pattern in `meetnotes/extract.py` and an evidence sentence in the
  output. For a tool whose output people act on, an auditable miss beats an
  unexplained guess. The cost is the implicit-action recall gap above.
- **Confidence reflects explicitness, not a probability.** `Action:` markers
  score 0.95, `I will` 0.90, requests 0.80, `We need to` 0.55, minus 0.05
  when no deadline is present. It is a sorting/filtering signal, not a
  calibrated probability.
- **Never guess an owner.** Unassigned is a first-class result (`null` in
  JSON, "unassigned" in Markdown). Owner resolution uses, in order: explicit
  name, vocative, and — only in two-person meetings — "you" means the other
  participant.
- **Deadline conventions are written down** in `meetnotes/deadlines.py`
  (see the "next Friday" note above) and locked in by tests.
- **Standard library only.** Nothing to install, nothing to break; the whole
  system is five small modules (`parser`, `deadlines`, `extract`,
  `baseline`/`evaluate`, `report`/`cli`).

## Layout

```text
meetnotes/    parser, deadlines, extract, baseline, evaluate, report, cli
data/         labelled.json — 14 transcripts, 52 gold action items
examples/     sample_transcript.txt
tests/        80 unittest tests
```

## License

MIT — see [LICENSE](LICENSE).
