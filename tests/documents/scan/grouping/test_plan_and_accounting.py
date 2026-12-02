import tempfile
import unittest
from pathlib import Path

from papierkram.documents.scan.grouping.filing_state import FilingState
from papierkram.documents.scan.grouping.page_accounting import PageAccounting
from papierkram.documents.scan.grouping.page_disposition import PageDisposition
from papierkram.documents.scan.grouping.plan_document import PlanDocument
from papierkram.documents.scan.grouping.plan_editor import PlanEditor
from papierkram.documents.scan.grouping.plan_separator import PlanSeparator
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.scan_error import ScanError

from .fake_places import letter, page_hash, stack

A = letter("Muster AG", "Rechnung")


class ScanPlanTest(unittest.TestCase):
    def test_roundtrip_is_canonical_and_strict(self):
        plan = ScanPlan(documents=[PlanDocument(1, ("a", "b"), title="T", missing=("2",), expected=3,
                                                filing=FilingState("s" * 64, "dokumente/2026/x.pdf", ("a", "b")))],
                        separators=[PlanSeparator("c", "V1", "Ordner")],
                        dispositions=[PageDisposition("d", "dublette", duplicate_of="a"),
                                      PageDisposition("e", rotation=90, by_hand=True)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan" / "stapel.json"
            plan.save(path)
            again = ScanPlan.load(path)
            self.assertEqual(again.to_json(), plan.to_json())
            self.assertEqual(again.document(1).filing.path, "dokumente/2026/x.pdf")
            path.write_text(path.read_text(encoding="utf-8").replace('"hinweis"', '"notiz"'), encoding="utf-8")
            with self.assertRaises(ScanError):
                ScanPlan.load(path)
            self.assertEqual(ScanPlan.load(Path(tmp) / "fehlt.json").documents, [])

    def test_page_in_two_documents_is_refused(self):
        with self.assertRaises(ScanError):
            ScanPlan(documents=[PlanDocument(1, ("a",)), PlanDocument(2, ("a",))])

    def test_numbers_are_never_reused(self):
        plan = ScanPlan(documents=[PlanDocument(1, ("a",)), PlanDocument(2, ("b",))])
        plan.remove_document(2)
        self.assertEqual(plan.new_nr(), 3)
        self.assertEqual(ScanPlan.from_dict(plan.to_dict()).next_nr, 4)


class PageAccountingTest(unittest.TestCase):
    def setUp(self):
        self.places = stack([A, "leer", A, "sichtschutz", A], [A, "leer_sicher", "leer_unsicher"],
                            ["trenner:V1:Vogler Ordner", "trenner"], [A])
        self.h = {p.ref: p.record.hash for p in self.places}

    def test_every_page_one_status_and_content_never_dropped(self):
        plan = ScanPlan(documents=[PlanDocument(1, (self.h["1.3"], self.h["1.1"]))])
        acc = PageAccounting(self.places, plan)
        by_ref = {s.ref: s for s in acc.statuses()}
        self.assertEqual(by_ref["1.3"].label, "Seite 1 von D1")
        self.assertEqual(by_ref["1.1"].index, 2)
        self.assertEqual(by_ref["1.5"].status, "unklar")          # content in no document
        self.assertEqual(by_ref["2.3"].status, "unklar")          # not checked -> never empty
        self.assertEqual(by_ref["2.2"].status, "leer")
        self.assertEqual(by_ref["1.4"].status, "sichtschutz")
        summary = acc.summary()
        self.assertTrue(summary.balanced)
        self.assertEqual((summary.pages, summary.documents, summary.separators, summary.open_documents),
                         (11, 1, 2, 0))

    def test_manual_decision_wins_and_conflicts_become_unklar(self):
        plan = ScanPlan(documents=[PlanDocument(1, (self.h["1.1"],)), PlanDocument(2, (self.h["1.3"],))],
                        dispositions=[PageDisposition(self.h["1.2"], "inhalt", by_hand=True),
                                      PageDisposition(self.h["1.5"], "dublette", duplicate_of=self.h["1.1"]),
                                      PageDisposition(self.h["2.1"], "leer", by_hand=True, rotation=90)])
        plan.documents[1] = PlanDocument(2, (self.h["1.3"], self.h["1.1"]))   # bypasses put: a broken plan
        acc = PageAccounting(self.places, plan)
        by_ref = {s.ref: s for s in acc.statuses()}
        self.assertEqual(by_ref["1.1"].status, "unklar")
        self.assertEqual(by_ref["1.2"].status, "unklar")           # 'inhalt' by hand, in no document
        self.assertEqual(by_ref["1.5"].status, "dublette")
        self.assertEqual((by_ref["2.1"].status, by_ref["2.1"].rotation), ("leer", 90))
        self.assertTrue(acc.problems)
        self.assertTrue(acc.summary().balanced)

    def test_byte_identical_page_twice_is_a_duplicate(self):
        places = stack([A, A])
        places[1].record.hash = places[0].record.hash
        acc = PageAccounting(places, ScanPlan())
        self.assertEqual([s.status for s in acc.statuses()], ["unklar", "dublette"])


class ChunkLabelsTest(unittest.TestCase):
    def test_after_before_open_and_hindsight(self):
        places = stack([A, A], ["trenner:V1:Vogler Ordner", "trenner"], [A], ["trenner:B2:Bank"])
        h = {p.ref: p.record.hash for p in places}
        plan = ScanPlan(documents=[PlanDocument(1, (h["1.1"], h["1.2"])), PlanDocument(2, (h["3.1"],))])
        after = PageAccounting(places, plan).chunks
        self.assertEqual((after.label(1).code, after.label(1).text), ("V1", "Vogler Ordner"))
        self.assertEqual(after.label(2).code, "B2")
        before = PageAccounting(places, plan, separator_mode="davor").chunks
        self.assertTrue(before.label(1).open)
        self.assertEqual(before.label(2).code, "V1")
        # the separator of D2 is not scanned yet: open; a later feed brings it
        early = PageAccounting(places[:5], plan).chunks
        self.assertTrue(early.label(2).open)
        self.assertEqual(PageAccounting(places[:5], plan).summary().open_documents, 1)
        plan.put_separator(PlanSeparator(h["4.1"], "B3", "Bank neu"))
        self.assertEqual(PageAccounting(places, plan).chunks.label(2).code, "B3")


class PlanEditorTest(unittest.TestCase):
    def setUp(self):
        self.places = stack([A, A, A, A], [A, "leer", "trenner"])
        self.h = {p.ref: p.record.hash for p in self.places}
        self.plan = ScanPlan(documents=[PlanDocument(1, (self.h["1.1"], self.h["1.2"], self.h["1.3"]),
                                                     header_key="k1"),
                                        PlanDocument(2, (self.h["1.4"],), header_key="k2",
                                                     filing=FilingState("f" * 64, "x.pdf", (self.h["1.4"],)))])
        self.editor = PlanEditor(self.plan, self.places)

    def test_split(self):
        new = self.editor.split("D1", "1.2")
        self.assertEqual(new.pages, (self.h["1.2"], self.h["1.3"]))
        self.assertEqual(new.nr, 3)
        d1 = self.plan.document(1)
        self.assertEqual((d1.pages, d1.by_hand, d1.header_key), ((self.h["1.1"],), True, ""))
        with self.assertRaises(ScanError):
            self.editor.split("D1", "1.1")
        with self.assertRaises(ScanError):
            self.editor.split("D9", "1.1")

    def test_merge_keeps_given_order_and_marks_filed_outdated(self):
        merged = self.editor.merge(["D2", "D1"])
        self.assertEqual(merged.nr, 2)
        self.assertEqual(merged.pages[0], self.h["1.4"])
        self.assertFalse(merged.filing.current)
        self.assertIsNone(self.plan.document(1))
        self.assertEqual(self.plan.new_nr(), 3)

    def test_move_page_position_and_new(self):
        self.editor.move_page("2.1", "D1", position=1)
        self.assertEqual(self.plan.document(1).pages[0], self.h["2.1"])
        moved = self.editor.move_page("1.4", new=True)
        self.assertIsNone(self.plan.document(2))                  # emptied document is gone
        self.assertEqual(moved.pages, (self.h["1.4"],))
        with self.assertRaises(ScanError):
            self.editor.move_page("1.1", "D1", position=9)
        with self.assertRaises(ScanError):
            self.editor.move_page("7.7", new=True)

    def test_mark_rotate_and_separator(self):
        self.editor.mark("1.2", "leer")
        self.assertNotIn(self.h["1.2"], self.plan.document(1).pages)
        self.editor.mark("2.2", "inhalt")
        self.editor.rotate("1.1", 180)
        acc = {s.ref: s for s in PageAccounting(self.places, self.plan).statuses()}
        self.assertEqual(acc["1.2"].status, "leer")
        self.assertEqual(acc["2.2"].status, "unklar")
        self.assertEqual(acc["1.1"].rotation, 180)
        with self.assertRaises(ScanError):
            self.editor.rotate("1.1", 45)
        self.editor.label_separator("2.3", "V2", "Versicherung")
        self.assertEqual(PageAccounting(self.places, self.plan).chunks.label(1).code, "V2")
        with self.assertRaises(ScanError):
            self.editor.mark("1.1", "weg")


if __name__ == "__main__":
    unittest.main()
