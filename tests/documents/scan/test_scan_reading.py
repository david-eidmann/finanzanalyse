"""'scan lauf --bis seiten' with the paid stages (AI's fake client, no network): a blocked feed never reaches the
client, every answer is cached and in the ledger, a run stopped by the budget is continued by the next one and
nothing is paid twice, a third run makes no call. Invented data only."""
from decimal import Decimal
from unittest import mock

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from papierkram.documents.scan.ai.scan_client_factory import ScanClientFactory

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)


class ReadingTest(ScanSpineCase):
    def run_with(self, fake: FakeScanClient, *argv, code: int = 0) -> dict:
        with FAKE_LOCAL, mock.patch.object(ScanClientFactory, "create", return_value=fake):
            return self.lauf("--bis", "seiten", *argv, code=code)

    def test_blocked_feeds_never_reach_the_client(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b'\n[privat]\nnur_lokal = ["Tom"]\n')
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2, seed=0)
        self.feed(self.quick / "lokal", "Scan2026-01-05_111500.pdf", pages=2, seed=1)
        self.feed(self.quick, "Scan2026-01-05_Tom.pdf", pages=1, seed=2)
        fake = FakeScanClient()
        data = self.run_with(fake)
        store = self.store()
        open_feed = next(f for f in store.feeds() if not f.blocked)
        self.assertEqual({f"{open_feed.nr}.1", f"{open_feed.nr}.2"}, {r["ref"] for r in fake.requests})
        self.assertEqual(2, data["lesen"]["anzahl"]["gelesen"])
        self.assertEqual(3, data["lesen"]["anzahl"]["gesperrt"])
        for feed in store.feeds():
            for page_hash in feed.pages:
                self.assertEqual(not feed.blocked, store.page(page_hash).read)
        self.assertEqual(2, len(store.ledger.entries()))
        self.assertEqual(Decimal(data["kosten_usd"]), store.ledger.total())

    def test_budget_stop_and_resume_pay_nothing_twice(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=4, seed=0)
        first = FakeScanClient()
        data = self.run_with(first, "--budget", "0.1", "--parallel", "1")
        self.assertIn("Budget", data["angehalten"] or "")
        paid = len(first.requests)
        self.assertGreater(paid, 0)
        self.assertLess(paid, 4)
        second = FakeScanClient()
        self.run_with(second, "--budget", "5")
        self.assertEqual(4 - paid, len(second.requests), "the second run reads only what was left")
        self.assertFalse({r["ref"] for r in first.requests} & {r["ref"] for r in second.requests})
        third = FakeScanClient()
        data = self.run_with(third)
        self.assertEqual([], third.requests, "everything is in the cache: no call")
        self.assertEqual(4, data["gelesen"])
        self.assertEqual(4, len(self.store().ledger.entries()))
