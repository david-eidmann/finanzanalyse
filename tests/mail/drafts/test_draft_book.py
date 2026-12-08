"""DraftBook: JSON round trip, strict reading, numbering and the successor rule."""
import json
import unittest

from papierkram.mail.drafts.draft_book import DraftBook
from papierkram.mail.drafts.draft_entry import DraftEntry
from papierkram.mail.drafts.draft_error import DraftError
from papierkram.mail.drafts.draft_status import DraftStatus
from support.scratch_dirs import TempDirTestCase


def entry(nr: int, subject: str = "Vertrag 4711", account: str = "imap.example.de", **changes) -> DraftEntry:
    values = dict(nr=nr, created=f"2026-12-0{nr}T10:00:00", account=account, sender="erika@example.de",
                  to=("service@example.de",), subject=subject, attachments=(("police, neu.pdf", "c" * 64),),
                  input_sha256="a" * 64, text_sha256="b" * 64, mail_id=10 + nr, message_key=f"d{nr}@example.de",
                  drafts_folder="Drafts", sent_folder="Sent")
    values.update(changes)
    return DraftEntry(**values)


class DraftBookTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.path = self.tmp / "mail_entwuerfe" / "buch.json"

    def test_missing_file_is_an_empty_book(self):
        book = DraftBook(self.path)
        self.assertEqual((book.entries(), book.next_nr), ([], 1))
        self.assertFalse(self.path.exists())
        with self.assertRaisesRegex(DraftError, "Noch kein Entwurf im Buch"):
            book.get()

    def test_round_trip_with_status(self):
        book = DraftBook(self.path)
        book.add(entry(1, copies=2))
        status = DraftStatus(DraftStatus.EDITED, "2026-12-02T09:00:00", mail_id=12, message_key="x@example.de",
                             folder="Drafts", copies=2, text_sha256="e" * 64, text_differs=True)
        book.set_status(1, status)
        again = DraftBook(self.path)
        self.assertEqual(again.entries(), [entry(1, copies=2, status=status)])
        self.assertEqual(again.next_nr, 2)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual((data["version"], data["naechste_nr"]), (1, 2))
        self.assertEqual(data["entwuerfe"][0]["anhaenge"], [{"name": "police, neu.pdf", "sha256": "c" * 64}])
        self.assertEqual(data["entwuerfe"][0]["stand"]["zustand"], "bearbeitet")

    def test_get_by_number_and_last(self):
        book = DraftBook(self.path)
        book.add(entry(1))
        book.add(entry(2))
        self.assertEqual(book.get().nr, 2)
        self.assertEqual(book.get(1).nr, 1)
        with self.assertRaisesRegex(DraftError, "Nr. 5 gibt es im Buch nicht"):
            book.get(5)
        with self.assertRaisesRegex(DraftError, "Nr. 5 gibt es im Buch nicht"):
            book.set_status(5, DraftStatus(DraftStatus.MISSING, "2026-12-02T09:00:00"))

    def test_wrong_number_is_refused(self):
        book = DraftBook(self.path)
        book.add(entry(1))
        with self.assertRaisesRegex(DraftError, "passt nicht zum Buch"):
            book.add(entry(3))

    def test_broken_files_are_refused_with_the_file_named(self):
        cases = ["{kein json", '{"version": 2, "naechste_nr": 1, "entwuerfe": []}',
                 '{"version": 1, "entwuerfe": []}', '{"version": 1, "naechste_nr": 2, "entwuerfe": [{"nr": 1}]}',
                 '[]']
        self.path.parent.mkdir(parents=True)
        for text in cases:
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(DraftError) as caught:
                    DraftBook(self.path).entries()
                self.assertIn(str(self.path), str(caught.exception))

    def test_unknown_state_is_refused(self):
        self.path.parent.mkdir(parents=True)
        data = {"version": 1, "naechste_nr": 2,
                "entwuerfe": [{**entry(1).to_dict(), "stand": {"zustand": "verloren", "zeit": "2026-12-02T09:00:00"}}]}
        self.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(DraftError, "Zustand 'verloren' gibt es nicht"):
            DraftBook(self.path).entries()

    def test_successor_and_latest_with_subject(self):
        book = DraftBook(self.path)
        book.add(entry(1, "Vertrag 4711"))
        book.add(entry(2, "Anderes Thema"))
        book.add(entry(3, "vertrag  4711", account="pop.example.de"))
        book.add(entry(4, "VERTRAG 4711"))
        book.add(entry(5, "Vertrag 4711"))
        first = book.get(1)
        self.assertEqual(book.successor(first).nr, 4)          # same account and subject, the next one
        self.assertIsNone(book.successor(book.get(5)))
        self.assertIsNone(book.successor(book.get(3)))
        self.assertEqual(book.latest_with_subject("imap.example.de", "vertrag 4711").nr, 5)
        self.assertIsNone(book.latest_with_subject("imap.example.de", "Neu"))
        self.assertEqual(book.message_keys(), {f"d{n}@example.de" for n in range(1, 6)})


if __name__ == "__main__":
    unittest.main()
