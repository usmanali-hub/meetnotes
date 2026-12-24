import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from meetnotes.baseline import baseline_actions
from meetnotes.cli import main
from meetnotes.evaluate import evaluate, score
from meetnotes.extract import extract
from meetnotes.parser import parse_transcript
from meetnotes.report import to_markdown

ROOT = Path(__file__).resolve().parent.parent
LABELLED = ROOT / "data" / "labelled.json"
SAMPLE = ("Title: Sync\nDate: 2026-12-21\n"
          "Alice Chen: I will send the draft by Friday.\n"
          "Priya Sharma: What is the headcount?\n"
          "Alice Chen: We decided to launch in January.")


class TestBaselineAndScoring(unittest.TestCase):
    def test_baseline_only_will_lines(self):
        t = parse_transcript("Alice Chen: I will send it.\n"
                             "Bob Ray: I'll review it.")
        preds = baseline_actions(t)
        self.assertEqual(len(preds), 1)
        self.assertIsNone(preds[0]["owner"])
        self.assertIsNone(preds[0]["deadline"])

    def test_score_perfect(self):
        gold = [{"owner": "Alice Chen", "keywords": ["send", "draft"],
                 "deadline": "2026-12-25"}]
        pred = [{"task": "Send the draft", "owner": "Alice Chen",
                 "deadline": "2026-12-25"}]
        r = score(pred, gold)
        self.assertEqual((r["precision"], r["recall"], r["f1"]), (1.0, 1.0, 1.0))
        self.assertEqual(r["owner_accuracy"], 1.0)
        self.assertEqual(r["deadline_accuracy"], 1.0)

    def test_score_no_match(self):
        gold = [{"owner": "Alice Chen", "keywords": ["send"],
                 "deadline": None}]
        r = score([{"task": "Book venue", "owner": None, "deadline": None}],
                  gold)
        self.assertEqual(r["matched"], 0)
        self.assertEqual(r["f1"], 0.0)

    def test_score_one_to_one_matching(self):
        gold = [{"owner": "A", "keywords": ["send"], "deadline": None}]
        pred = [{"task": "Send a", "owner": "A", "deadline": None},
                {"task": "Send b", "owner": "A", "deadline": None}]
        r = score(pred, gold)
        self.assertEqual(r["matched"], 1)
        self.assertEqual(r["precision"], 0.5)

    def test_labelled_set_size(self):
        data = json.loads(LABELLED.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["transcripts"]), 12)

    def test_system_beats_baseline_on_labelled_set(self):
        result = evaluate(LABELLED)
        self.assertGreater(result["system"]["f1"], result["baseline"]["f1"])
        self.assertGreater(result["system"]["owner_accuracy"],
                           result["baseline"]["owner_accuracy"])
        self.assertGreater(result["system"]["deadline_accuracy"],
                           result["baseline"]["deadline_accuracy"])


class TestReportAndCli(unittest.TestCase):
    def test_markdown_report_sections(self):
        md = to_markdown(extract(parse_transcript(SAMPLE)))
        self.assertIn("# Sync", md)
        self.assertIn("## Action items", md)
        self.assertIn("Alice Chen", md)
        self.assertIn("2026-12-25", md)
        self.assertIn("## Decisions", md)
        self.assertIn("## Open questions", md)

    def test_markdown_empty_sections(self):
        md = to_markdown(extract(parse_transcript("Alice Chen: Hello.")))
        self.assertIn("No action items found.", md)

    def test_json_dict_shape(self):
        d = extract(parse_transcript(SAMPLE)).to_dict()
        self.assertEqual(d["meeting_date"], "2026-12-21")
        self.assertEqual(d["actions"][0]["owner"], "Alice Chen")
        self.assertEqual(d["actions"][0]["deadline"], "2026-12-25")
        self.assertEqual(len(d["decisions"]), 1)
        self.assertEqual(len(d["open_questions"]), 1)

    def test_cli_markdown_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.txt"
            path.write_text(SAMPLE, encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main([str(path)]), 0)
            self.assertIn("Send the draft", out.getvalue())

    def test_cli_json_and_date_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.txt"
            path.write_text("Alice Chen: I will send the draft by Friday.",
                            encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(
                    main([str(path), "--format", "json",
                          "--date", "2026-12-21"]), 0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["actions"][0]["deadline"], "2026-12-25")

    def test_cli_evaluate(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["evaluate", str(LABELLED)]), 0)
        self.assertIn("system", out.getvalue())
        self.assertIn("baseline", out.getvalue())

    def test_cli_no_args_returns_2(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([]), 2)


if __name__ == "__main__":
    unittest.main()
