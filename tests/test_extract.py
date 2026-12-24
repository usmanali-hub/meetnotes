import unittest

from meetnotes.extract import deduplicate, extract, ActionItem
from meetnotes.parser import parse_transcript


def notes(text):
    return extract(parse_transcript(text))


BASE = "Date: 2026-12-21\n"  # Monday


class TestActions(unittest.TestCase):
    def test_i_will(self):
        n = notes(BASE + "Alice Chen: I will send the draft by Friday.")
        self.assertEqual(len(n.actions), 1)
        a = n.actions[0]
        self.assertEqual(a.owner, "Alice Chen")
        self.assertEqual(a.task, "Send the draft")
        self.assertEqual(a.deadline.iso, "2026-12-25")
        self.assertIn("I will send", a.evidence)

    def test_ill_contraction(self):
        n = notes(BASE + "Alice Chen: I'll review the quotes by tomorrow.")
        self.assertEqual(n.actions[0].owner, "Alice Chen")
        self.assertEqual(n.actions[0].deadline.iso, "2026-12-22")

    def test_action_marker_with_owner(self):
        n = notes(BASE + "Alice Chen: Action: Priya to send the report by Friday.\n"
                         "Priya Sharma: Okay.")
        self.assertEqual(n.actions[0].owner, "Priya Sharma")
        self.assertEqual(n.actions[0].confidence, 0.95)

    def test_todo_marker_owner_is_speaker(self):
        n = notes(BASE + "Ella Dunn: TODO: add regression tests by Friday.")
        self.assertEqual(n.actions[0].owner, "Ella Dunn")

    def test_assigned_to(self):
        n = notes(BASE + "Karl Jensen: Assigned to Nina: prepare the evidence.\n"
                         "Nina Petrova: Okay.")
        self.assertEqual(n.actions[0].owner, "Nina Petrova")

    def test_named_will(self):
        n = notes(BASE + "Omar Farouk: June will check the backups by Friday.\n"
                         "June Park: Okay.")
        self.assertEqual(n.actions[0].owner, "June Park")

    def test_named_to_shorthand(self):
        n = notes(BASE + "Lena Hoffmann: Omar to draft the plan by Monday.\n"
                         "Omar Farouk: Okay.")
        self.assertEqual(n.actions[0].owner, "Omar Farouk")
        self.assertEqual(n.actions[0].deadline.iso, "2026-12-21")

    def test_request_with_vocative(self):
        n = notes(BASE + "Sara Kim: Tom, can you update the doc by Thursday?\n"
                         "Tom Becker: Sure.")
        self.assertEqual(n.actions[0].owner, "Tom Becker")

    def test_request_two_person_resolves_you(self):
        n = notes(BASE + "David Osei: Can you notify support by Friday?\n"
                         "Mia Novak: Sure.")
        self.assertEqual(n.actions[0].owner, "Mia Novak")

    def test_request_three_person_no_vocative_unassigned(self):
        n = notes(BASE + "Rosa Diaz: Can you share the checklist by Friday?\n"
                         "Ken Watanabe: Hmm.\nOlga Ivanova: Hmm.")
        self.assertIsNone(n.actions[0].owner)

    def test_please_with_vocative(self):
        n = notes(BASE + "David Osei: Mia, please prepare the notes by Friday.\n"
                         "Mia Novak: Sure.")
        self.assertEqual(n.actions[0].owner, "Mia Novak")

    def test_please_without_owner(self):
        n = notes(BASE + "Lena Hoffmann: Please circulate the agenda.\n"
                         "Omar Farouk: Hmm.\nJune Park: Hmm.")
        self.assertIsNone(n.actions[0].owner)
        self.assertIsNone(n.actions[0].deadline)

    def test_lets_have(self):
        n = notes(BASE + "Anna Lind: Let's have Chris audit the logs by Friday.\n"
                         "Chris Doyle: Okay.")
        self.assertEqual(n.actions[0].owner, "Chris Doyle")

    def test_i_need_you_to(self):
        n = notes(BASE + "Ben Carter: I need you to confirm the terms by Friday.\n"
                         "Zoe Laurent: Okay.")
        self.assertEqual(n.actions[0].owner, "Zoe Laurent")

    def test_we_need_to_low_confidence_unassigned(self):
        n = notes(BASE + "Ivy Chen: We need to archive the reports by Friday.")
        self.assertIsNone(n.actions[0].owner)
        self.assertLess(n.actions[0].confidence, 0.6)

    def test_negated_commitment_skipped(self):
        n = notes(BASE + "Omar Farouk: I will not change the schema.")
        self.assertEqual(n.actions, [])

    def test_conditional_skipped(self):
        n = notes(BASE + "Leo Fischer: If it works, I will demo it.")
        self.assertEqual(n.actions, [])

    def test_state_statement_skipped(self):
        n = notes(BASE + "David Osei: I will be travelling next week.")
        self.assertEqual(n.actions, [])

    def test_system_will_not_an_action(self):
        n = notes(BASE + "Noah Brooks: The dashboard will refresh every hour.")
        self.assertEqual(n.actions, [])

    def test_no_deadline_lowers_confidence(self):
        with_dl = notes(BASE + "Alice Chen: I will send the draft by Friday.")
        without = notes(BASE + "Alice Chen: I will send the draft.")
        self.assertLess(without.actions[0].confidence,
                        with_dl.actions[0].confidence)

    def test_multiple_sentences_one_turn(self):
        n = notes(BASE + "Tom Becker: Sure. I will schedule the interviews "
                         "by Friday. I will email the candidates by Monday.")
        self.assertEqual(len(n.actions), 2)

    def test_timestamp_carried_to_action(self):
        n = notes(BASE + "[00:03:10] Alice Chen: I will send the draft by Friday.")
        self.assertEqual(n.actions[0].timestamp, "00:03:10")


class TestDecisionsAndQuestions(unittest.TestCase):
    def test_we_decided(self):
        n = notes(BASE + "Alice Chen: We decided to launch in January.")
        self.assertEqual(len(n.decisions), 1)
        self.assertEqual(n.actions, [])

    def test_decision_marker(self):
        n = notes(BASE + "Chris Doyle: Decision: We keep the current vendor.")
        self.assertEqual(n.decisions[0].text, "We keep the current vendor")

    def test_lets_go_with(self):
        n = notes(BASE + "Hana Sato: Let's go with the simpler model.")
        self.assertEqual(len(n.decisions), 1)

    def test_plain_question_is_open(self):
        n = notes(BASE + "Priya Sharma: What is the final headcount?")
        self.assertEqual(len(n.open_questions), 1)
        self.assertEqual(n.actions, [])

    def test_open_question_marker(self):
        n = notes(BASE + "Paul Reed: Open question: who owns the renewal?")
        self.assertEqual(len(n.open_questions), 1)

    def test_unresolved_need_to_decide(self):
        n = notes(BASE + "Grace Lee: We still need to decide the launch date.")
        self.assertEqual(len(n.open_questions), 1)
        self.assertEqual(n.actions, [])

    def test_request_question_is_action_not_open(self):
        n = notes(BASE + "Sara Kim: Tom, can you update the doc by Friday?\n"
                         "Tom Becker: Sure.")
        self.assertEqual(n.open_questions, [])
        self.assertEqual(len(n.actions), 1)


class TestDeduplication(unittest.TestCase):
    def _action(self, task, owner="Alice Chen", confidence=0.9):
        return ActionItem(task=task, owner=owner, deadline=None,
                          confidence=confidence, evidence=task,
                          speaker=owner)

    def test_exact_duplicate_merged(self):
        kept = deduplicate([self._action("Send the draft"),
                            self._action("Send the draft")])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].duplicates, 1)

    def test_near_duplicate_merged(self):
        kept = deduplicate([self._action("Send the budget draft to finance"),
                            self._action("Send the budget draft to finance team")])
        self.assertEqual(len(kept), 1)

    def test_different_owner_not_merged(self):
        kept = deduplicate([self._action("Send the draft"),
                            self._action("Send the draft", owner="Bob Ray")])
        self.assertEqual(len(kept), 2)

    def test_different_task_not_merged(self):
        kept = deduplicate([self._action("Send the draft"),
                            self._action("Book the venue")])
        self.assertEqual(len(kept), 2)

    def test_repeated_commitment_in_transcript(self):
        n = notes(BASE + "Alice Chen: I will send the budget draft by Friday.\n"
                         "Alice Chen: I will send the budget draft by Friday.")
        self.assertEqual(len(n.actions), 1)
        self.assertEqual(n.actions[0].duplicates, 1)


if __name__ == "__main__":
    unittest.main()
