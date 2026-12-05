import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from papierkram.core.config import Config
from papierkram.documents.intake.run_budget import RunBudget
from papierkram.documents.scan.grouping.grouper import Grouper
from papierkram.documents.scan.grouping.grouping_budget_stop import GroupingBudgetStop
from papierkram.documents.scan.grouping.grouping_cost_estimate import GroupingCostEstimate
from papierkram.documents.scan.grouping.grouping_stage import GroupingStage
from papierkram.documents.scan.grouping.grouping_status import GroupingStatus
from papierkram.documents.scan.grouping.page_accounting import PageAccounting
from papierkram.documents.scan.grouping.page_disposition import PageDisposition
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.grouping.window_cache import WindowCache
from papierkram.documents.scan.scan_run_context import ScanRunContext

from .fake_grouping_model import FakeGroupingModel, answer, by_letter
from .fake_places import letter, stack


def pages(sender, n):
    return [letter(sender, f"Brief {sender}", seite=i, total=n) for i in range(1, n + 1)]


def letters(places):
    sender = {p.ref: p.record.reading.answer["absender"] for p in places if p.record.reading}
    return FakeGroupingModel(lambda offered, images: answer(by_letter(offered, sender.get)))


class FakeLedger:
    def __init__(self):
        self.rows = []

    def append(self, stage, model, key, usd, usage=None):
        self.rows.append((stage, model, key, usd))


class LaterScanDayTest(unittest.TestCase):
    def test_new_feeds_cost_only_new_windows_plus_the_open_last_one(self):
        day1 = stack(pages("A", 2), pages("B", 2), pages("C", 2), pages("D", 2))
        day2 = stack(pages("A", 2), pages("B", 2), pages("C", 2), pages("D", 2), pages("E", 2), pages("F", 2))
        with tempfile.TemporaryDirectory() as tmp:
            cache = WindowCache(Path(tmp))
            first = letters(day1)
            plan, r1 = Grouper(first, cache, size=3, overlap=1).run(day1, ScanPlan())
            second = letters(day2)
            plan2, r2 = Grouper(second, cache, size=3, overlap=1).run(day2, plan)
        windows1 = len(first.calls)
        self.assertGreaterEqual(windows1, 3)
        self.assertEqual(r2.cache_hits, windows1 - 1)          # only the formerly last window is asked again
        self.assertEqual(len(second.calls), len(r2.calls) - r2.cache_hits)
        self.assertEqual({d.title for d in plan2.documents}, {"A", "B", "C", "D", "E", "F"})
        kept = {d.title: d.nr for d in plan.documents}
        self.assertTrue(all(kept[d.title] == d.nr for d in plan2.documents if d.title in kept))


class ManualRotationTest(unittest.TestCase):
    def test_manual_rotation_survives_regrouping_also_on_a_grouping_disposition(self):
        places = stack(pages("A", 2) + [letter("X", "weg")])
        h = {p.ref: p.record.hash for p in places}
        old = ScanPlan(dispositions=[PageDisposition(h["1.1"], rotation=90, by_hand=True),
                                     PageDisposition(h["1.3"], "unklar", rotation=180)])
        model = FakeGroupingModel(lambda offered, images: answer(
            [{"seiten": ["1.1", "1.2"], "titel": "A", "absender": "", "datum": "", "seiten_erwartet": None,
              "fehlende_seiten": [], "sicherheit": "hoch", "begruendung": ""}], unplaced=["1.3"]))
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = Grouper(model, WindowCache(Path(tmp)), clarify=False).run(places, old)
            again, _ = Grouper(model, WindowCache(Path(tmp)), clarify=False).run(places, plan)
        acc = {s.ref: s for s in PageAccounting(places, again).statuses()}
        self.assertEqual((acc["1.1"].status, acc["1.1"].rotation), ("dokument", 90))
        self.assertEqual((acc["1.3"].status, acc["1.3"].rotation), ("unklar", 180))


class BlockedAndBudgetTest(unittest.TestCase):
    def test_blocked_feed_pages_are_never_offered(self):
        places = stack(pages("A", 2), pages("B", 2))
        for p in places[2:]:
            p.feed.blocked = "lokal"
        model = letters(places)
        with tempfile.TemporaryDirectory() as tmp:
            plan, _ = Grouper(model, WindowCache(Path(tmp))).run(places, ScanPlan())
        self.assertEqual({r for c in model.calls for r in c["offered"]}, {"1.1", "1.2"})
        self.assertEqual({s.ref: s.status for s in PageAccounting(places, plan).statuses()}["2.1"], "unklar")

    def test_budget_stops_before_the_call_and_cache_hits_need_no_budget(self):
        places = stack(pages("A", 2))
        with tempfile.TemporaryDirectory() as tmp:
            model = letters(places)
            with self.assertRaises(GroupingBudgetStop) as stop:
                Grouper(model, WindowCache(Path(tmp)), budget=RunBudget(Decimal("0.001"), GroupingCostEstimate())
                        ).run(places, ScanPlan())
            self.assertEqual(model.calls, [])
            self.assertIn("Budget", str(stop.exception))
            Grouper(model, WindowCache(Path(tmp))).run(places, ScanPlan())
            again = letters(places)
            Grouper(again, WindowCache(Path(tmp)), budget=RunBudget(Decimal(0), GroupingCostEstimate())
                    ).run(places, ScanPlan())
            self.assertEqual(again.calls, [])


class GroupingStageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.places = stack(pages("A", 2), ["trenner:V1:Ordner"], pages("B", 1) + ["leer_unsicher"])
        self.places[-2].record.reading = None          # 3.1: content, not read yet
        self.places[-2].record.kind = "inhalt"
        self.ledger = FakeLedger()
        paths = SimpleNamespace(root=root / "scan", windows=root / "fenster", plan_file=root / "stapel.json",
                                batch_file=root / "batch.json", batch_inbox=root / "batch")
        self.store = SimpleNamespace(places=lambda: self.places, paths=paths, ledger=self.ledger,
                                     raw_path=lambda feed: root / "x.pdf")
        settings = SimpleNamespace(group_model="claude-opus-5-5", clarify_model="claude-opus-5-5",
                                   separator_side="danach")
        self.options = SimpleNamespace(local=False, budget=Decimal(10), batch=False, batch_group=False)
        self.rc = ScanRunContext(SimpleNamespace(config=Config.from_dict({})), self.store, settings, self.options)

    def tearDown(self):
        self.tmp.cleanup()

    def report(self, spent="0"):
        return SimpleNamespace(cost=Decimal(spent), stage_reports={}, stopped=None, failed=False, notes=[])

    def test_stage_writes_plan_reports_and_rerun_makes_no_call(self):
        model = letters(self.places)
        with mock.patch.object(GroupingStage, "make_client", return_value=model):
            report = self.report()
            GroupingStage(self.rc).run(report)
            stage = report.stage_reports["ordnen"]
            self.assertEqual((stage.summary.documents, stage.unread), (1, 2))   # 3.1 unread, 3.2 not checked
            self.assertTrue(any("noch nicht gelesen" in line for line in stage.lines()))
            self.assertEqual(self.ledger.rows[0][0], "ordnen")
            self.assertEqual(len(ScanPlan.load(self.store.paths.plan_file).documents), 1)
            calls = len(model.calls)
            GroupingStage(self.rc).run(self.report())
            self.assertEqual(len(model.calls), calls)
        status = GroupingStatus(self.store)
        self.assertEqual(status.summary.documents, 1)
        self.assertTrue(status.lines()[0].startswith("Ordnung: 1 Dokumente"))
        self.assertIn("probleme", status.to_dict())

    def test_budget_already_spent_by_reading_stops_without_writing(self):
        with mock.patch.object(GroupingStage, "make_client", side_effect=AssertionError("no client")):
            report = self.report(spent="10")
            GroupingStage(self.rc).run(report)
        self.assertIn("Budget", report.stopped)
        self.assertFalse(report.failed)
        self.assertFalse(self.store.paths.plan_file.exists())

    def test_local_run_groups_nothing(self):
        self.options.local = True
        report = self.report()
        GroupingStage(self.rc).run(report)
        self.assertNotIn("ordnen", report.stage_reports)


if __name__ == "__main__":
    unittest.main()
