"""BatchBook (version 3: round trip, nr and tag, saved at once, missing = empty and not created, version 1/2 or broken =
BatchError naming the file) and BatchInbox (one file per request, temp_ files ignored, broken = BatchError).
Temporary folders only."""
import json
from decimal import Decimal

from documents.batch.batch_case import page_slot
from papierkram.documents.batch.batch_book import BatchBook
from papierkram.documents.batch.batch_entry import BatchEntry
from papierkram.documents.batch.batch_error import BatchError
from papierkram.documents.batch.batch_inbox import BatchInbox
from papierkram.documents.batch.batch_outcome import BatchOutcome
from papierkram.documents.batch.batch_request import BatchRequest
from papierkram.documents.batch.batch_snapshot import BatchSnapshot
from support.scratch_dirs import TempDirTestCase

R1, R2 = BatchRequest(page_slot(1), "Seite 1.1", {"model": "m"}), BatchRequest(page_slot(2), "Seite 1.2")
S1, S2 = page_slot(1).subject, page_slot(2).subject


class BatchBookTest(TempDirTestCase):
    def test_missing_file_is_an_empty_book_and_not_created(self):
        book = BatchBook(self.tmp / "batch.json")
        self.assertEqual(book.entries(), [])
        self.assertTrue(book.empty)
        self.assertIsNone(book.pending(page_slot(1)))
        self.assertFalse((self.tmp / "batch.json").exists())

    def test_round_trip_saved_at_once(self):
        path = self.tmp / "scan" / "batch.json"
        book = BatchBook(path)
        entry = book.add_intent("lesen", [R1, R2], Decimal("0.40"))
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((saved["version"], saved["naechste_nr"]), (3, 2))
        self.assertEqual(saved["batches"][0]["status"], "unklar")
        self.assertNotIn("params", json.dumps(saved))
        self.assertNotIn('"m"', json.dumps(saved), "no parameters in the book")
        book.confirm(entry, BatchSnapshot("msgbatch_1", "in_progress", expires_at="2026-12-06T10:00:00+00:00",
                                          counts={"processing": 2}))
        book.mark_direct(S1)
        self.assertEqual(book.fail(S2), 1)
        again = BatchBook(path)
        [e] = again.entries()
        self.assertEqual((e.nr, e.id, e.status, e.stage, e.estimate_usd, e.label),
                         (1, "msgbatch_1", BatchEntry.RUNNING, "lesen", Decimal("0.40"), "B1 (msgbatch_1)"))
        self.assertEqual(e.requests[R1.key], BatchRequest(page_slot(1), "Seite 1.1"))
        self.assertEqual(e.tag, entry.tag, "the tag is kept: the custom_ids stay findable")
        self.assertEqual(e.wire_id(R1.key), entry.wire_id(R1.key))
        self.assertIs(again.pending(page_slot(2, "v2")), e, "the subject, not the compat")
        self.assertIs(again.find("B1"), e)
        self.assertIs(again.find("msgbatch_1"), e)
        self.assertIsNone(again.find("B2"))
        self.assertTrue(again.is_direct(S1))
        self.assertEqual(again.failures(S2), 1)
        again.close(e)
        again.clear(S1)
        again.clear(S2)
        third = BatchBook(path)
        self.assertEqual(third.entries(), [])
        self.assertIn("msgbatch_1", third.known_ids())
        self.assertTrue(third.empty)
        self.assertEqual(third.add_intent("kopf", [R1], Decimal(0)).nr, 2, "numbers are never reused")
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), ["batch.json"], "no temp_ file left")

    def test_foreign_and_drop(self):
        book = BatchBook(self.tmp / "batch.json")
        entry = book.add_intent("kopf", [R1], Decimal("0.01"))
        book.foreign("msgbatch_x")
        book.drop(entry)
        again = BatchBook(self.tmp / "batch.json")
        self.assertEqual(again.entries(), [])
        self.assertEqual(again.known_ids(), {"msgbatch_x"})

    def test_kept_ids_are_limited(self):
        book = BatchBook(self.tmp / "batch.json")
        for n in range(BatchBook.LIMIT + 5):
            book.foreign(f"msgbatch_{n}")
        self.assertEqual(len(BatchBook(self.tmp / "batch.json").known_ids()), BatchBook.LIMIT)

    def test_n1_custom_ids_are_unique_per_entry_and_fit_the_api(self):
        book = BatchBook(self.tmp / "batch.json")
        first, second = (book.add_intent("lesen", [R1], Decimal("0.10")) for _ in range(2))
        self.assertNotEqual(first.tag, second.tag)
        for entry in (first, second):
            self.assertRegex(entry.wire_id(R1.key), r"^[a-zA-Z0-9_-]{1,64}$")
            self.assertEqual(len(entry.wire_id(R1.key)), 64)
        self.assertNotEqual(first.wire_id(R1.key), second.wire_id(R1.key), "the same subject, another entry")

    def test_old_and_broken_files_name_the_file(self):
        path = self.tmp / "batch.json"
        empty = {"version": 3, "naechste_nr": 1, "batches": [], "direkt": [], "fehlschlaege": {}, "erledigt": [],
                 "fremd": []}
        for text in ("{kaputt", "[]", json.dumps({"version": 1, "batches": [], "direkt": [], "fehlschlaege": {},
                                                  "erledigt": [], "fremd": []}),
                     json.dumps({**empty, "version": 2}),
                     json.dumps({**empty, "batches": [{"id": ""}]}), json.dumps({**empty, "naechste_nr": "x"})):
            path.write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.assertRaises(BatchError) as caught:
                BatchBook(path).entries()
            self.assertIn(str(path), str(caught.exception))


class BatchInboxTest(TempDirTestCase):
    def test_put_get_remove_keys(self):
        inbox = BatchInbox(self.tmp / "batch")
        self.assertEqual(inbox.keys(), [])
        self.assertIsNone(inbox.get(R1.key))
        inbox.put(R1, BatchOutcome(R1.key, "succeeded", {"content": []}), "msgbatch_1", "lesen")
        inbox.put(R2, BatchOutcome(R2.key, "errored", None, "invalid_request_error: x"), "msgbatch_1", "lesen")
        (self.tmp / "batch" / ("temp_" + R1.key + ".json")).write_text("{", encoding="utf-8")
        self.assertEqual(inbox.keys(), sorted([R1.key, R2.key]))
        data = inbox.get(R1.key)
        self.assertEqual((data["art"], data["batch"], data["name"], data["gegenstand"], data["passt"],
                          data["stufe"], data["schluessel"], data["lauf_stufe"]),
                         ("succeeded", "msgbatch_1", "Seite 1.1", S1, page_slot(1).compat, "lesen", "page1", "lesen"))
        self.assertEqual(inbox.get(R2.key)["fehler"], "invalid_request_error: x")
        inbox.remove(R1.key)
        inbox.remove(R1.key)
        self.assertEqual(inbox.keys(), [R2.key])

    def test_broken_file_and_bad_key(self):
        inbox = BatchInbox(self.tmp / "batch")
        inbox.put(R1, BatchOutcome(R1.key, "succeeded", {"content": []}), "b", "lesen")
        file = self.tmp / "batch" / (R1.key + ".json")
        file.write_text(json.dumps({"anfrage": R1.key}), encoding="utf-8")
        with self.assertRaises(BatchError):
            inbox.get(R1.key)
        with self.assertRaises(BatchError):
            inbox.get("../batch")
