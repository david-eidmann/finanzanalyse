"""DraftDiff: only the changed sentences, capped; DraftReport shows the cap as '… und N weitere'."""
import unittest

from papierkram.mail.drafts.draft_check import DraftCheck
from papierkram.mail.drafts.draft_diff import DraftDiff
from papierkram.mail.drafts.draft_entry import DraftEntry
from papierkram.mail.drafts.draft_report import DraftReport
from papierkram.mail.drafts.draft_status import DraftStatus

BEFORE = "Guten Tag,\n\nich kündige den Vertrag. Bitte bestätigen Sie das. Danke.\n\nGrüße Erika\n"


class DraftDiffTest(unittest.TestCase):
    def test_replaced_sentence(self):
        after = BEFORE.replace("Bitte bestätigen Sie das.", "Bitte bestätigen Sie das schriftlich.")
        self.assertEqual(DraftDiff(BEFORE, after).changes(),
                         ["- Bitte bestätigen Sie das.", "+ Bitte bestätigen Sie das schriftlich."])

    def test_insert_and_delete(self):
        after = BEFORE.replace(" Danke.", "") + "\nPS: Die Nummer ist 4711.\n"
        self.assertEqual(DraftDiff(BEFORE, after).changes(), ["- Danke.", "+ PS: Die Nummer ist 4711."])

    def test_rewrapping_is_no_change(self):
        self.assertEqual(DraftDiff(BEFORE, BEFORE.replace("den Vertrag.", "den\nVertrag.")).changes(), [])

    def test_long_sentence_is_cut(self):
        long = "Wort " * 100 + "Ende."
        line = DraftDiff(BEFORE, BEFORE + "\n" + long).changes()[0]
        self.assertEqual(len(line), 2 + DraftDiff.MAX_SENTENCE)
        self.assertTrue(line.endswith("…"))

    def test_capped(self):
        changes = [f"+ Satz {i}." for i in range(15)]
        self.assertEqual(DraftDiff.capped(changes), (changes[:12], 3))
        self.assertEqual(DraftDiff.capped(changes[:2]), (changes[:2], 0))

    def test_report_shows_at_most_the_cap_and_the_rest_as_a_count(self):
        entry = DraftEntry(nr=3, created="2026-12-01T10:00:00", account="imap.example.de", sender="erika@example.de",
                           to=("service@example.de",), subject="Kündigung", attachments=(), input_sha256="a" * 64,
                           text_sha256="a" * 64, mail_id=7, message_key="d1@example.de", drafts_folder="Drafts",
                           sent_folder="Sent")
        status = DraftStatus(DraftStatus.EDITED, "2026-12-02T09:00:00", mail_id=8, message_key="d2@example.de",
                             folder="Drafts", copies=1, text_sha256="b" * 64, text_differs=True)
        check = DraftCheck(entry, status, [f"+ Satz {i}." for i in range(15)])
        lines = DraftReport().lines(check)
        self.assertIn("von Gunnar bearbeitet", lines[0])
        self.assertIn("    + Satz 11.", lines)
        self.assertNotIn("    + Satz 12.", lines)
        self.assertEqual(lines[-1], "    … und 3 weitere")
        data = DraftReport().to_dict(check)
        self.assertEqual((len(data["aenderungen"]), data["weitere_aenderungen"]), (12, 3))


if __name__ == "__main__":
    unittest.main()
