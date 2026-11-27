"""AnalysisService on a temporary database: run() reads without writing, refresh() categorises and
stores the automatic Akte links."""
import datetime as dt

from analysis.category_fixture import CategoryFixture
from finanzanalyse.analysis.analysis_service import AnalysisService
from finanzanalyse.contracts.akte_record import AkteRecord
from finanzanalyse.contracts.payee import Payee
from finanzanalyse.contracts.repository import ContractRepository
from support.scratch_dirs import TempDirTestCase

AKTE = AkteRecord("versicherung/kfz_muster", "Kfz Muster", payees=(Payee(name_pattern="musterversicherung"),))


class AnalysisServiceTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.f = CategoryFixture(self.tmp)
        self.addCleanup(self.f.db.close)
        self.kfz = [self.f.booking(-30000, "Musterversicherung AG", day=f"{year}-01-03") for year in (2024, 2025, 2026)]
        self.bread = self.f.booking(-450, "Backstube Muster", day="2026-03-02")
        self.rate = self.f.booking(-80000, "", transfer_to=self.f.loan, day="2026-03-30")
        ContractRepository(self.f.db).insert(AKTE)
        self.service = AnalysisService(self.f.db, dt.date(2026, 3, 31))

    def test_run_before_categorize_is_all_unclear_and_writes_nothing(self):
        before = self.f.changes()
        run = self.service.run()
        self.assertEqual(self.f.changes(), before)
        self.assertEqual(len(run.bookings), 5)
        self.assertEqual({a.category.role for a in run.assignments.values()}, {"unklar"})
        self.assertEqual({a.assigned_by for a in run.assignments.values()}, {"none"})
        self.assertEqual(run.akte_links, {})
        self.assertEqual(run.today, dt.date(2026, 3, 31))

    def test_run_with_akten_links_in_memory(self):
        before = self.f.changes()
        run = self.service.run(akten=[AKTE])
        self.assertEqual(self.f.changes(), before)
        self.assertEqual(run.akte_links, {b: AKTE.akte_key for b in self.kfz})

    def test_refresh_then_run(self):
        result = self.service.refresh(self.f.root)
        self.assertEqual(result.bookings, 5)
        self.assertEqual(self.service.links_inserted, 3)
        run = AnalysisService(self.f.db, dt.date(2026, 3, 31)).run()
        by_id = run.bookings_by_id()
        self.assertEqual(run.category(by_id[self.kfz[0]]).path, "Versicherung/Kfz")
        self.assertEqual(run.category(by_id[self.rate]).role, "darlehen_rate")
        self.assertEqual(run.assignments[self.bread].assigned_by, "rule")
        self.assertEqual(run.akte_links, {b: AKTE.akte_key for b in self.kfz})
        yearly = [s for s in run.series if s.counterparty.name.startswith("Musterversicherung")]
        self.assertEqual(len(yearly), 1)
        self.assertEqual(run.series_akte(yearly[0]), AKTE.akte_key)
        self.assertEqual({c.kind for c in run.coverage}, {"giro", "loan"})

    def test_refresh_twice_writes_no_links_again(self):
        self.service.refresh(self.f.root)
        again = AnalysisService(self.f.db)
        again.refresh(self.f.root)
        self.assertEqual((again.links_inserted, again.links_deleted), (0, 0))
