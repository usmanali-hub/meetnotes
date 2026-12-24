import unittest
from datetime import date

from meetnotes.deadlines import find_deadline, parse_deadline
from meetnotes.parser import parse_transcript, split_sentences, timestamp_seconds

MON = date(2026, 12, 21)  # a Monday


class TestParser(unittest.TestCase):
    def test_plain_turns(self):
        t = parse_transcript("Alice Chen: Hello.\nBob Ray: Hi there.")
        self.assertEqual([x.speaker for x in t.turns], ["Alice Chen", "Bob Ray"])
        self.assertEqual(t.turns[0].text, "Hello.")

    def test_bracket_timestamp(self):
        t = parse_transcript("[00:01:23] Alice Chen: Hello.")
        self.assertEqual(t.turns[0].timestamp, "00:01:23")
        self.assertEqual(t.turns[0].seconds, 83)

    def test_leading_timestamp(self):
        t = parse_transcript("01:30 Alice Chen: Hello.")
        self.assertEqual(t.turns[0].seconds, 90)

    def test_parenthesised_timestamp(self):
        t = parse_transcript("Alice Chen (00:02:00): Hello.")
        self.assertEqual(t.turns[0].speaker, "Alice Chen")
        self.assertEqual(t.turns[0].seconds, 120)

    def test_header_title_and_date(self):
        t = parse_transcript("Title: Weekly sync\nDate: 2026-12-21\nAlice: Hi.")
        self.assertEqual(t.title, "Weekly sync")
        self.assertEqual(t.meeting_date, MON)

    def test_explicit_date_overrides_header(self):
        t = parse_transcript("Date: 2026-12-21\nAlice: Hi.",
                             meeting_date=date(2027, 1, 4))
        self.assertEqual(t.meeting_date, date(2027, 1, 4))

    def test_continuation_line(self):
        t = parse_transcript("Alice Chen: First part\nand the rest.")
        self.assertEqual(len(t.turns), 1)
        self.assertEqual(t.turns[0].text, "First part and the rest.")

    def test_speakers_unique_in_order(self):
        t = parse_transcript("Bob Ray: a\nAlice Chen: b\nBob Ray: c")
        self.assertEqual(t.speakers, ["Bob Ray", "Alice Chen"])

    def test_empty_transcript(self):
        t = parse_transcript("")
        self.assertEqual(t.turns, [])
        self.assertEqual(t.speakers, [])

    def test_timestamp_seconds(self):
        self.assertEqual(timestamp_seconds("02:03"), 123)
        self.assertEqual(timestamp_seconds("1:02:03"), 3723)

    def test_split_sentences(self):
        self.assertEqual(split_sentences("One. Two? Three!"),
                         ["One.", "Two?", "Three!"])

    def test_split_sentences_keeps_abbreviation_like_text(self):
        self.assertEqual(split_sentences("Send it to legal."),
                         ["Send it to legal."])


class TestDeadlines(unittest.TestCase):
    def iso(self, text, anchor=MON):
        d = parse_deadline(text, anchor)
        return d.iso if d else None

    def test_by_weekday_same_week(self):
        self.assertEqual(self.iso("send it by Friday"), "2026-12-25")

    def test_by_weekday_wraps_to_next_week(self):
        self.assertEqual(self.iso("send it by Monday", date(2026, 12, 24)),
                         "2026-12-28")

    def test_by_same_weekday_is_today(self):
        self.assertEqual(self.iso("send it by Monday"), "2026-12-21")

    def test_next_weekday_is_a_week_later(self):
        self.assertEqual(self.iso("send it by next Friday"), "2027-01-01")

    def test_tomorrow_and_today(self):
        self.assertEqual(self.iso("send it by tomorrow"), "2026-12-22")
        self.assertEqual(self.iso("send it by today"), "2026-12-21")

    def test_eod_tomorrow(self):
        self.assertEqual(self.iso("send it by EOD tomorrow"), "2026-12-22")

    def test_eod_today(self):
        self.assertEqual(self.iso("send it by EOD today"), "2026-12-21")
        self.assertEqual(self.iso("send it by end of day"), "2026-12-21")

    def test_end_of_week_is_friday(self):
        self.assertEqual(self.iso("send it by end of week"), "2026-12-25")

    def test_end_of_next_week(self):
        self.assertEqual(self.iso("send it by end of next week"), "2027-01-01")

    def test_in_n_days(self):
        self.assertEqual(self.iso("send it in 3 days"), "2026-12-24")

    def test_in_a_week_and_next_week(self):
        self.assertEqual(self.iso("send it in a week"), "2026-12-28")
        self.assertEqual(self.iso("send it by next week"), "2026-12-28")

    def test_explicit_iso_date(self):
        self.assertEqual(self.iso("send it by 2027-01-08"), "2027-01-08")

    def test_explicit_month_day(self):
        self.assertEqual(self.iso("send it by Dec 28"), "2026-12-28")

    def test_explicit_day_month(self):
        self.assertEqual(self.iso("send it by 28 December"), "2026-12-28")

    def test_explicit_month_day_year(self):
        self.assertEqual(self.iso("send it on January 15, 2027"), "2027-01-15")

    def test_explicit_us_slash_date(self):
        self.assertEqual(self.iso("send it by 01/15/2027"), "2027-01-15")

    def test_year_rolls_forward_for_past_month(self):
        self.assertEqual(self.iso("send it on Jan 5", date(2026, 12, 24)),
                         "2027-01-05")

    def test_no_deadline(self):
        self.assertIsNone(parse_deadline("send the report", MON))

    def test_no_anchor_keeps_raw_phrase(self):
        d = parse_deadline("send it by Friday", None)
        self.assertIsNotNone(d)
        self.assertIsNone(d.date)
        self.assertEqual(d.raw, "by Friday")

    def test_phrase_removed_from_task(self):
        deadline, cleaned = find_deadline("send the report by Friday", MON)
        self.assertEqual(cleaned, "send the report")
        self.assertEqual(deadline.iso, "2026-12-25")

    def test_bare_trailing_weekday(self):
        self.assertEqual(self.iso("send the report Friday"), "2026-12-25")


if __name__ == "__main__":
    unittest.main()
