"""'scan lauf --batch --bis seiten' end to end on the real path: ScanRun -> ReadingStage -> ReadingRun -> ScanModelClient ->
ClaudeTranscriber (gated) -> BatchDesk -> MessageBatchApi on FakeBatchSdk (TranscriberFactory.create is the seam).
Round 1 submits and sends nothing directly; fetching books page records and ledger lines (batch mark, half price);
a second run while the batch runs submits nothing again; an unclear submit is resolved without a second batch;
errored/expired requests are asked again and go direct after two failures; a refusal in a batch is a paid failure
and the next attempt goes direct; an immediate run never sends what waits in a batch; --budget caps the batch
estimate and fetched answers do not count; --warten with a fake sleep; blocked feeds never reach a batch.
Every CLI call builds new objects on the same data dir (a new process). Invented data, no network, no key."""
from decimal import Decimal
from unittest import mock

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from documents.transcription.fake_batch_sdk import FakeBatchSdk
from documents.transcription.fake_sdk_client import connection_error, message
from papierkram.documents.batch.batch_book import BatchBook
from papierkram.documents.scan.ai.check_prompt import CheckPrompt
from papierkram.documents.scan.ai.tie_break_prompt import TieBreakPrompt
from papierkram.documents.scan.scan_batch import ScanBatch
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.model_catalog import ModelCatalog
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)
BATCH_INIT = ScanBatch.__init__
TOKENS_IN, TOKENS_OUT = 8_000, 1_500


class ScanBatchCase(ScanSpineCase):
    """the fake account (self.sdk) answering every scan call, the CLI run with the seams patched"""

    def setUp(self):
        super().setUp()
        self.refusals = 0           # the next answers that refuse
        self.sdk = FakeBatchSdk(self.respond)
        self.sleeps: list[float] = []
        self.on_sleep = None

    def respond(self, params: dict):
        if self.refusals:
            self.refusals -= 1
            return message("", stop_reason="refusal", model=params["model"], input_tokens=TOKENS_IN,
                           output_tokens=10)
        system = params["system"][0]["text"]
        data = (FakeScanClient.check() if system == CheckPrompt.SYSTEM else
                FakeScanClient.tie_break() if system == TieBreakPrompt.system_text() else FakeScanClient.page())
        return message(data, model=params["model"], input_tokens=TOKENS_IN, output_tokens=TOKENS_OUT)

    def transcriber(self, ctx, model=None, local=False):
        return ClaudeTranscriber(self.sdk, "claude-opus-5-5")

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if self.on_sleep is not None:
            self.on_sleep(len(self.sleeps))

    def patched(self):
        case = self

        def init(batch, *args, **kwargs):
            kwargs["sleep"] = case.sleep
            BATCH_INIT(batch, *args, **kwargs)

        return [FAKE_LOCAL, mock.patch.object(TranscriberFactory, "create", side_effect=self.transcriber),
                mock.patch.object(ScanBatch, "__init__", init)]

    def run_lauf(self, *argv, code: int = 0, until: tuple = ("--bis", "seiten")) -> dict:
        patches = self.patched()
        for p in patches:
            p.start()
        try:
            return self.lauf(*until, *argv, code=code)
        finally:
            for p in reversed(patches):
                p.stop()

    def book(self) -> BatchBook:
        return BatchBook(self.store().paths.batch_file)

    def requests_in(self, n: int = -1) -> dict:
        """custom_id -> params of the n-th created batch"""
        return self.sdk.created[n][1]

    def ledger(self) -> list[dict]:
        return self.store().ledger.entries()

    def read_pages(self) -> int:
        store = self.store()
        return sum(1 for f in store.feeds() for h in f.pages if store.page(h).read)


class BatchReadingTest(ScanBatchCase):
    def test_round_one_submits_and_sends_nothing_direct(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=3)
        data = self.run_lauf("--batch")
        self.assertEqual([], self.sdk.direct)
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(3, len(self.requests_in()))
        self.assertEqual(3, data["lesen"]["anzahl"]["eingereicht"])
        self.assertIn("wartet auf Batch: 3 Anfrage(n) der Stufe 'lesen'", data["angehalten"])
        self.assertIn(self.sdk.last_batch_id(), data["angehalten"])
        self.assertEqual([], self.ledger(), "nothing paid yet")
        self.assertEqual(0, self.read_pages())
        self.assertEqual(3, data["batch"]["wartend"])
        self.assertGreater(Decimal(data["batch"]["zugesagt_usd"]), 0)
        for params in self.requests_in().values():
            self.assertNotIn("fallbacks", params)
            self.assertEqual("image", params["messages"][0]["content"][0]["type"])

    def test_fetch_books_records_and_ledger_at_half_price(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.run_lauf("--batch")
        batch_id = self.sdk.last_batch_id()
        self.sdk.finish()
        data = self.run_lauf("--batch")
        self.assertEqual([], self.sdk.direct)
        self.assertEqual(1, len(self.sdk.created), "nothing new to submit")
        self.assertEqual(2, data["lesen"]["anzahl"]["aus_batch"])
        self.assertEqual(2, data["lesen"]["anzahl"]["gelesen"])
        self.assertIsNone(data["angehalten"])
        self.assertEqual(2, self.read_pages())
        lines = self.ledger()
        self.assertEqual(2, len(lines))
        full = ModelCatalog.cost("claude-opus-5-5", TOKENS_IN, TOKENS_OUT)
        for line in lines:
            self.assertTrue(line["batch"])
            self.assertTrue(line["usage"]["batch"])
            self.assertEqual(Decimal(line["usd"]), (full / 2).quantize(Decimal("0.000001")))
        self.assertEqual(Decimal(data["kosten_batch_usd"]), Decimal(data["kosten_usd"]))
        self.assertIn(batch_id, self.sdk.deleted)
        self.assertEqual([], self.book().entries())
        self.assertEqual([], list(self.store().paths.batch_inbox.glob("*.json")), "inbox flushed")
        again = self.run_lauf("--batch")
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(2, len(self.ledger()), "nothing booked twice")
        self.assertIsNone(again["angehalten"])

    def test_second_run_while_running_submits_nothing(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.run_lauf("--batch")
        data = self.run_lauf("--batch")
        self.assertEqual(1, len(self.sdk.created), "no second batch for the same pages")
        self.assertEqual([], self.sdk.direct)
        self.assertEqual(2, data["lesen"]["anzahl"]["wartet_auf_batch"])
        self.assertNotIn("eingereicht", data["lesen"]["anzahl"])
        self.assertIn("wartet auf Batch", data["angehalten"])
        self.assertEqual(Decimal(0), Decimal(data["batch"]["zugesagt_usd"]))

    def test_unclear_submit_created_is_adopted(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.sdk.fail_create(connection_error(), created=True)
        data = self.run_lauf("--batch", code=1)
        self.assertIn("Einreichen unklar", data["angehalten"])
        self.assertEqual(1, len(self.sdk.created))
        data = self.run_lauf("--batch")          # the batch still runs: the requests wait
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(2, data["lesen"]["anzahl"]["wartet_auf_batch"])
        self.sdk.finish()
        data = self.run_lauf("--batch")
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(2, data["lesen"]["anzahl"]["aus_batch"])
        self.assertEqual([], self.sdk.direct)
        self.assertEqual(2, self.read_pages())

    def test_unclear_submit_not_created_is_dropped_and_asked_again(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.sdk.fail_create(connection_error(), created=False)
        self.run_lauf("--batch", code=1)
        self.assertEqual([], self.sdk.created)
        data = self.run_lauf("--batch")
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(2, data["lesen"]["anzahl"]["eingereicht"])

    def test_errored_and_expired_are_asked_again_then_direct(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.run_lauf("--batch")
        first = self.sdk.last_batch_id()
        lost = sorted(self.requests_in())[0]
        self.sdk.fail(first, [lost])
        self.sdk.finish(first)
        data = self.run_lauf("--batch")
        self.assertEqual(1, data["lesen"]["anzahl"]["aus_batch"])
        self.assertEqual(2, len(self.sdk.created), "the lost request is submitted again")
        self.assertEqual(FakeBatchSdk.requests([lost]), FakeBatchSdk.requests(self.requests_in()))
        self.assertEqual(1, len(self.ledger()), "an errored request is not billed")
        self.sdk.expire(self.sdk.last_batch_id())
        data = self.run_lauf("--batch")
        self.assertEqual(2, len(self.sdk.created), "after two failures no batch")
        self.assertEqual(1, len(self.sdk.direct), "the request goes direct")
        self.assertEqual(2, self.read_pages())
        self.assertEqual([True, False], [bool(e.get("batch")) for e in self.ledger()])
        self.assertIsNone(data["angehalten"])

    def test_refusal_in_batch_is_paid_and_next_attempt_goes_direct(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        self.refusals = 1
        self.sdk.finish()
        data = self.run_lauf("--batch")
        self.assertEqual(1, data["lesen"]["anzahl"]["bezahlt_gescheitert"])
        self.assertEqual(1, len(self.sdk.direct), "the second attempt goes direct, with the fallback")
        self.assertIn("fallbacks", self.sdk.direct[0])
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual([True, False], [bool(e.get("batch")) for e in self.ledger()])
        self.assertEqual(1, self.read_pages())

    def test_immediate_run_never_sends_what_waits(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2, seed=0)
        self.run_lauf("--batch")
        self.feed(self.quick, "Scan2026-01-06_101500.pdf", pages=1, seed=1)
        data = self.run_lauf()
        self.assertEqual(1, len(self.sdk.direct), "only the new page goes direct")
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(2, data["lesen"]["anzahl"]["wartet_auf_batch"])
        self.assertIn("'papierkram scan lauf --bis seiten' holt ab", data["angehalten"])
        self.assertEqual([False], [bool(e.get("batch")) for e in self.ledger()])
        self.sdk.finish()
        data = self.run_lauf()
        self.assertEqual(2, data["lesen"]["anzahl"]["aus_batch"], "an immediate run books fetched answers")
        self.assertEqual(1, len(self.sdk.direct))
        self.assertEqual(3, self.read_pages())

    def test_budget_caps_the_batch_estimate_and_fetched_answers_do_not_count(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=4)
        data = self.run_lauf("--batch", "--budget", "0.1", "--parallel", "1")
        self.assertIn("Budget", data["angehalten"])
        self.assertEqual(2, len(self.requests_in()), "2 x 0.047 USD (worst case) fit in 0.10 USD")
        self.assertLessEqual(Decimal(data["batch"]["zugesagt_usd"]), Decimal("0.1"))
        self.sdk.finish()
        data = self.run_lauf("--batch", "--budget", "0.01", "--parallel", "1")
        self.assertEqual(2, data["lesen"]["anzahl"]["aus_batch"], "fetched answers are booked beyond the budget")
        self.assertIn("Budget", data["angehalten"])
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual(2, len(self.ledger()))

    def test_warten_polls_and_goes_on(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.on_sleep = lambda n: self.sdk.finish() if n == 2 else None
        data = self.run_lauf("--batch", "--warten")
        self.assertEqual([ScanBatch.POLL_SECONDS] * 2, self.sleeps)
        self.assertIsNone(data["angehalten"])
        self.assertEqual(2, data["lesen"]["anzahl"]["aus_batch"])
        self.assertEqual(["aufnehmen", "lesen"], data["schritte"])
        self.assertEqual(2, self.read_pages())
        self.assertEqual([], self.sdk.direct)
        # K4: the counts of the first round are not lost in the final report
        self.assertEqual(1, len(data["runden_vorher"]))
        self.assertEqual(2, data["runden_vorher"][0]["lesen"]["anzahl"]["eingereicht"])

    def test_blocked_feeds_never_reach_a_batch(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b'\n[privat]\nnur_lokal = ["Tom"]\n')
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2, seed=0)
        self.feed(self.quick / "lokal", "Scan2026-01-05_111500.pdf", pages=2, seed=1)
        self.feed(self.quick, "Scan2026-01-05_Tom.pdf", pages=1, seed=2)
        data = self.run_lauf("--batch")
        self.assertEqual(3, data["lesen"]["anzahl"]["gesperrt"])
        self.assertEqual(2, len(self.requests_in()))
        store = self.store()
        names = {r.name for r in self.book().entries()[0].requests.values()}
        open_feed = next(f for f in store.feeds() if not f.blocked)
        self.assertEqual({f"Seite {open_feed.nr}.1", f"Seite {open_feed.nr}.2"}, names)
        self.assertEqual([], self.sdk.direct)
