import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from papierkram.documents.scan.grouping.filing_state import FilingState
from papierkram.documents.scan.grouping.grouper import Grouper
from papierkram.documents.scan.grouping.page_accounting import PageAccounting
from papierkram.documents.scan.grouping.plan_document import PlanDocument
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.grouping.window_answer import WindowAnswer
from papierkram.documents.scan.grouping.window_cache import WindowCache
from papierkram.documents.scan.grouping.grouping_answer_error import GroupingAnswerError

from .fake_grouping_model import FakeGroupingModel, answer, by_letter, doc
from .fake_places import letter, stack


def pages(sender, n):
    return [letter(sender, f"Brief {sender}", seite=i, total=n) for i in range(1, n + 1)]


class GrouperTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = WindowCache(Path(self.tmp.name) / "fenster")
        # A: 3 pages, B: 2 pages whose last page slipped into the next feed, C after a separator
        self.places = stack(pages("A", 3) + ["leer"], pages("B", 2)[:1] + ["sichtschutz"],
                            pages("B", 2)[1:] + pages("D", 2), ["trenner:V1:Ordner", "trenner"], pages("C", 2))
        self.sender = {p.ref: p.record.reading.answer["absender"] for p in self.places if p.record.reading}

    def tearDown(self):
        self.tmp.cleanup()

    def grouper(self, model, **kw):
        kw.setdefault("size", 4)
        kw.setdefault("overlap", 1)
        return Grouper(model, self.cache, **kw)

    def letters(self, offered, images):
        return answer(by_letter(offered, self.sender.get))

    def test_windows_cross_feeds_carry_over_and_stop_at_separators(self):
        model = FakeGroupingModel(self.letters)
        plan, report = self.grouper(model).run(self.places, ScanPlan())
        refs = [c["offered"] for c in model.calls]
        self.assertTrue(any({r.split(".")[0] for r in offered} >= {"2", "3"} for offered in refs))
        for offered in refs:      # never a window over the separator (feed 4)
            self.assertFalse({r.split(".")[0] for r in offered} >= {"3", "5"})
        acc = PageAccounting(self.places, plan)
        docs = {d.title: [s.ref for s in acc.document_pages(d.nr)] for d in plan.documents}
        self.assertEqual(docs["A"], ["1.1", "1.2", "1.3"])
        self.assertEqual(docs["B"], ["2.1", "3.1"])        # slipped page found across the window cut
        self.assertEqual(docs["C"], ["5.1", "5.2"])
        summary = acc.summary()
        self.assertTrue(summary.balanced)
        self.assertEqual((summary.documents, summary.unclear, summary.separators), (4, 0, 2))
        self.assertEqual(acc.chunks.label(plan.documents[0].nr).code, "V1")
        self.assertTrue(acc.chunks.label(next(d.nr for d in plan.documents if d.title == "C")).open)

    def test_cache_hit_means_zero_calls_and_same_plan(self):
        first, _ = self.grouper(FakeGroupingModel(self.letters)).run(self.places, ScanPlan())
        model = FakeGroupingModel(self.letters)
        again, report = self.grouper(model).run(self.places, first)
        self.assertEqual(model.calls, [])
        self.assertEqual(report.paid_calls, 0)
        self.assertEqual([(d.nr, d.pages) for d in again.documents], [(d.nr, d.pages) for d in first.documents])

    def test_frozen_documents_are_not_offered_and_kept(self):
        h = {p.ref: p.record.hash for p in self.places}
        old = ScanPlan(documents=[PlanDocument(7, (h["1.2"], h["1.1"]), title="von Hand", by_hand=True)])
        model = FakeGroupingModel(self.letters)
        plan, report = self.grouper(model).run(self.places, old)
        offered = {r for c in model.calls for r in c["offered"]}
        self.assertNotIn("1.1", offered)
        self.assertEqual(plan.document(7).pages, (h["1.2"], h["1.1"]))
        self.assertGreater(plan.next_nr, 7)
        self.assertEqual(report.frozen_documents, 1)

    def test_bad_answer_keeps_every_page_as_local_proposal(self):
        def lose_one(offered, images):
            return answer([doc(offered[1:])])               # loses the first page
        plan, report = self.grouper(FakeGroupingModel(lose_one), clarify=False).run(self.places, ScanPlan())
        acc = PageAccounting(self.places, plan)
        self.assertTrue(report.failures)
        self.assertTrue(acc.summary().balanced)
        self.assertEqual(acc.summary().unclear, 0)
        self.assertTrue(all(d.confidence == "niedrig" for d in plan.documents))
        # the local proposal still joins the printed page numbers
        self.assertIn(("1.1", "1.2", "1.3"), {tuple(s.ref for s in acc.document_pages(d.nr)) for d in plan.documents})

    def test_duplicates_unplaced_and_clarification_with_images(self):
        def first(offered, images):
            if images:          # the clarification places the page
                return answer([doc([r for r in offered if r != "1.3"]), doc(["1.3"], title="geklärt")]
                              if "1.3" in offered else [doc(offered)])
            docs = [doc([r for r in offered if r not in ("1.3", "1.2")], confidence="niedrig")]
            return answer(docs if docs[0]["seiten"] else [], duplicates=[("1.2", "1.1")] if "1.2" in offered else [],
                          unplaced=["1.3"] if "1.3" in offered else [])
        model = FakeGroupingModel(first)
        plan, report = self.grouper(model, size=10, overlap=0, image_source=lambda v: b"jpeg").run(
            self.places[:4], ScanPlan())
        clarify = [c for c in model.calls if c["images"]]
        self.assertTrue(clarify)
        self.assertEqual((clarify[0]["model"], clarify[0]["effort"]), ("claude-opus-5-5", "xhigh"))
        self.assertIn("PRÜFAUFTRAG", clarify[0]["system"])
        acc = {s.ref: s for s in PageAccounting(self.places[:4], plan).statuses()}
        self.assertEqual(acc["1.2"].status, "dublette")
        self.assertEqual(acc["1.3"].status, "dokument")
        self.assertIn("ordnen_klaeren", {c["stufe"] for c in report.calls})


    def test_a_duplicate_of_a_filed_page_stays_a_duplicate_and_is_not_offered_again(self):
        def dup(offered, images):
            rest = [r for r in offered if r != "1.2"]
            return answer([doc(rest)] if rest else [], duplicates=[("1.2", "1.1")] if "1.2" in offered else [])
        plan, _ = self.grouper(FakeGroupingModel(dup), size=10, overlap=0, clarify=False).run(self.places[:4],
                                                                                            ScanPlan())
        h = {p.ref: p.record.hash for p in self.places[:4]}
        original = next(d for d in plan.documents if h["1.1"] in d.pages)
        plan.put_document(replace(original, filing=FilingState("f" * 64, "2026/x.pdf", original.pages)))
        model = FakeGroupingModel(lambda offered, images: answer([doc(offered)]))
        again, _ = self.grouper(model, size=10, overlap=0, clarify=False).run(self.places[:4], plan)
        self.assertNotIn("1.2", {r for c in model.calls for r in c["offered"]})
        self.assertEqual(("dublette", h["1.1"]), (again.disposition(h["1.2"]).kind,
                                                  again.disposition(h["1.2"]).duplicate_of))
        self.assertEqual(len(plan.documents), len(again.documents), "no new document from the duplicate")

class FarPartnerTest(unittest.TestCase):
    def test_document_with_missing_pages_is_clarified_with_a_far_partner_of_the_same_sender(self):
        places = stack([letter("Vertrag GmbH", "Vertrag", seite=1)] + [letter(f"Lohn {i}", "Abrechnung") for i in range(5)]
                       + [letter("Vertrag GmbH", "Vertrag", seite=2)])

        def decide(offered, images):
            if images:
                return answer([doc(["1.1", "1.7"], title="ganz")] + [doc([r]) for r in offered if r not in ("1.1", "1.7")])
            return answer([doc(["1.1"], confidence="mittel", missing=["2"])]
                          + [doc([r]) for r in offered if r not in ("1.1", "1.7")]
                          + [doc(["1.7"], confidence="mittel")])
        model = FakeGroupingModel(decide)
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = Grouper(model, WindowCache(Path(tmp)), image_source=lambda v: b"jpg").run(places, ScanPlan())
        self.assertEqual(sorted(model.calls[-1]["images"]), ["1.1", "1.7"])
        whole = next(d for d in plan.documents if d.title == "ganz")
        self.assertEqual(len(whole.pages), 2)
        self.assertEqual(len(plan.documents), 6)


class SlipSideTest(unittest.TestCase):
    def test_contentless_other_side_of_a_slip_is_a_separator_not_offered(self):
        places = stack(pages("A", 2), [{"art": "unklar", "transkript": "", "dokumentart": "Trennzettel"},
                                       "trenner:V1:Ordner"])
        model = FakeGroupingModel(lambda offered, images: answer([doc(offered)]))
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = Grouper(model, WindowCache(Path(tmp))).run(places, ScanPlan())
        self.assertNotIn("2.1", {r for c in model.calls for r in c["offered"]})
        acc = PageAccounting(places, plan)
        self.assertEqual({s.ref: s.status for s in acc.statuses()}["2.1"], "trenner")
        self.assertEqual(len(acc.chunks.separators()), 1)
        self.assertEqual(acc.chunks.label(plan.documents[0].nr).code, "V1")


class WindowAnswerTest(unittest.TestCase):
    def test_invented_repeated_and_lost_pages_are_refused(self):
        offered = ["1.1", "1.2"]
        WindowAnswer.parse(answer([doc(["1.2", "1.1"])]), offered)
        for bad in (answer([doc(["1.1"])]), answer([doc(["1.1", "1.2", "9.9"])]),
                    answer([doc(["1.1", "1.2"])], unplaced=["1.1"]), answer([doc(["1.1"])], duplicates=[("1.2", "7.7")]),
                    {"dokumente": "x"}):
            with self.assertRaises(GroupingAnswerError):
                WindowAnswer.parse(bad, offered)


if __name__ == "__main__":
    unittest.main()
