"""A run over an unchanged stack pays nothing - also not for the clarification of unclear pages: a page the
grouping left 'unklar' stays so until something new could change the verdict (Grouper, VerdictBasis)."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from papierkram.documents.scan.grouping.filing_state import FilingState
from papierkram.documents.scan.grouping.grouper import Grouper
from papierkram.documents.scan.grouping.page_disposition import PageDisposition
from papierkram.documents.scan.grouping.plan_editor import PlanEditor
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.grouping.window_cache import WindowCache

from .fake_grouping_model import FakeGroupingModel, answer, by_letter
from .fake_places import letter, stack


def pages(sender, n):
    return [letter(sender, f"Brief {sender}", seite=i, total=n) for i in range(1, n + 1)]


UNCLEAR = letter("?", "Zettel", text="ein Zettel ohne Zusammenhang")


class SettledVerdictTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = WindowCache(Path(self.tmp.name))
        # pile 1: A (separator after it); pile 2: an unclear page and B, open at the end of the scans
        self.places = self.stack()
        self.unclear = self.places[3].record.hash        # 3.1

    @staticmethod
    def stack(unclear=UNCLEAR, *more):
        return stack(pages("A", 2), ["trenner:V1:Ordner"], [unclear] + pages("B", 2), *more)

    def tearDown(self):
        self.tmp.cleanup()

    def model(self, places=None):
        sender = {p.ref: p.record.reading.answer["absender"] for p in (places or self.places) if p.record.reading}

        def decide(offered, images):
            return answer(by_letter([r for r in offered if sender[r] != "?"], sender.get),
                          unplaced=[r for r in offered if sender[r] == "?"])
        return FakeGroupingModel(decide)

    def grouper(self, client, **kw):
        return Grouper(client, self.cache, image_source=lambda view: b"jpeg", **kw)

    @staticmethod
    def filed(plan: ScanPlan) -> ScanPlan:
        """what the filing step does after the grouping: every document gets its archive copy (frozen)"""
        for document in plan.documents:
            if document.filing is None:
                plan.put_document(replace(document, filing=FilingState("f" * 64, f"2026/d{document.nr}.pdf",
                                                                       document.pages)))
        return plan

    def first_run(self):
        model = self.model()
        plan, report = self.grouper(model).run(self.places, ScanPlan())
        self.assertIn("ordnen_klaeren", {c["stufe"] for c in report.calls})
        self.assertEqual(plan.disposition(self.unclear).kind, "unklar")
        return self.filed(plan)

    def offered(self, model) -> set[str]:
        return {r for c in model.calls for r in c["offered"]}

    def test_second_run_over_the_unchanged_stack_pays_nothing_incl_clarification(self):
        plan = self.first_run()
        for _ in range(2):
            model = self.model()
            plan, report = self.grouper(model).run(self.places, plan)
            self.assertEqual(model.calls, [])
            self.assertEqual((report.paid_calls, report.settled_pages), (0, 1))
            unclear = plan.disposition(self.unclear)
            self.assertEqual((unclear.kind, unclear.by_hand), ("unklar", False))
            self.assertTrue(unclear.basis)
            plan = self.filed(plan)

    def test_a_hand_merge_of_filed_documents_asks_nothing(self):
        plan = self.first_run()
        editor = PlanEditor(plan, self.places)
        a, b = (next(d for d in plan.documents if self.places[i].record.hash in d.pages) for i in (0, 4))
        editor.merge([b.ref, a.ref])
        model = self.model()
        again, report = self.grouper(model).run(self.places, plan)
        self.assertEqual((model.calls, report.paid_calls), ([], 0))
        self.assertEqual(again.disposition(self.unclear).kind, "unklar")

    def test_a_new_page_in_the_pile_reopens_it(self):
        plan = self.first_run()
        places = self.stack(UNCLEAR, pages("E", 1))
        model = self.model(places)
        self.grouper(model).run(places, plan)
        self.assertEqual(self.offered(model), {"3.1", "4.1"}, "the unclear page is asked again with the new one")

    def test_a_changed_reading_another_model_or_an_old_plan_reopen_the_page(self):
        plan = self.first_run()
        changed = self.stack(dict(UNCLEAR, transkript="neu gelesen"))
        model = self.model(changed)
        self.grouper(model).run(changed, plan)
        self.assertIn("3.1", self.offered(model))

        model = self.model()
        self.grouper(model, model="claude-sonnet-5-5").run(self.places, plan)
        self.assertIn("3.1", self.offered(model))

        old = ScanPlan(documents=plan.documents, separators=plan.separators.values(),
                       dispositions=[replace(d, basis="") for d in plan.dispositions.values()], next_nr=plan.next_nr)
        model = self.model()
        again, report = self.grouper(model).run(self.places, old)
        self.assertIn("3.1", self.offered(model))
        self.assertTrue(again.disposition(self.unclear).basis, "the basis is written now")

    def test_basis_is_an_optional_key_of_the_plan(self):
        plain = PageDisposition("p" * 64, "unklar", reason="r")
        self.assertNotIn("grundlage", plain.to_dict())
        self.assertEqual(PageDisposition.from_dict(plain.to_dict()), plain)
        based = replace(plain, basis="b" * 64)
        self.assertEqual(PageDisposition.from_dict(based.to_dict()), based)


if __name__ == "__main__":
    unittest.main()
