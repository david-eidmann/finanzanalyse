"""ScanBatch on its own (documents/scan/scan_batch.py): when it is active, which stages submit (one switch:
lesen, ordnen, kopf), attach, submit with the wait text and committed (also when a later part fails), full,
the ledger line written once when an answer is fetched, settle, discard (preview and on Gunnar's word), the
continue command, wait() with a fake sleep, the report and status sections; ScanRunOptions (--batch, --warten)
and ScanRunContext.budget_left. FakeBatchSdk, temporary folders, no network."""
import argparse
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import anthropic

from documents.batch.batch_case import page_params, page_slot
from documents.transcription.fake_batch_sdk import FakeBatchSdk
from documents.transcription.fake_sdk_client import message, status_error
from papierkram.documents.batch.message_batch_api import MessageBatchApi
from papierkram.documents.scan.scan_batch import ScanBatch
from papierkram.documents.scan.scan_error import ScanError
from papierkram.documents.scan.scan_ledger import ScanLedger
from papierkram.documents.scan.scan_paths import ScanPaths
from papierkram.documents.scan.scan_run_context import ScanRunContext
from papierkram.documents.scan.scan_run_options import ScanRunOptions
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.errors import ApiCallError, BatchPendingError
from papierkram.documents.transcription.model_catalog import ModelCatalog
from support.scratch_dirs import TempDirTestCase

MODEL = "claude-sonnet-5-5"


class ScanBatchCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.sdk = FakeBatchSdk(lambda params: message("{}", input_tokens=1000, output_tokens=100))
        self.transcriber = ClaudeTranscriber(self.sdk, MODEL)
        self.paths = ScanPaths(self.tmp)
        self.said: list[str] = []
        self.sleeps: list[float] = []

    def batch(self, **options) -> ScanBatch:
        return ScanBatch(None, self.paths, ScanRunOptions(**options), say=self.said.append,
                         api_factory=self.transcriber.batch_api, sleep=self.sleep)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if len(self.sleeps) == 2:
            self.sdk.finish()

    def call(self, n: int):
        return self.transcriber.structured_call(f"Seite {n}", page_params(n), 500, "", slot=page_slot(n))

    def queue(self, *pages) -> None:
        for n in pages:
            with self.assertRaises(BatchPendingError):
                self.call(n)


class ScanBatchTest(ScanBatchCase):
    def test_inactive_without_batch_and_book(self):
        batch = self.batch()
        self.assertFalse(batch.active)
        self.assertIsNone(batch.gate("lesen"))
        self.assertIsNone(batch.attach(self.transcriber, "kopf"))
        self.assertIsNone(batch.refresh())
        self.assertFalse(batch.wait())
        self.assertEqual(batch.lines(), [])
        self.assertEqual(batch.status_lines(), ["Batch: nichts offen"])
        self.assertEqual(batch.committed, Decimal(0))
        self.assertFalse(self.paths.batch_file.exists())

    def test_one_switch_for_every_paid_stage(self):
        self.assertEqual(ScanBatch.STAGES, ("lesen", "ordnen", "kopf"))
        self.assertEqual([self.batch(batch=True).submits(s) for s in ("lesen", "ordnen", "kopf", "pruefseite")],
                         [True, True, True, False])
        self.assertIsNone(self.batch(batch=True).attach(object(), "lesen"), "a fake without defer_to runs as before")

    def test_command_names_the_options_that_shape_the_requests(self):
        self.assertEqual(self.batch(batch=True).command, "papierkram scan lauf --batch")
        self.assertEqual(self.batch(batch=True, thorough=True, model="claude-opus-5-5", wait=True).command,
                         "papierkram scan lauf --batch --gruendlich --modell claude-opus-5-5")
        self.assertEqual(self.batch().command, "papierkram scan lauf")
        self.assertEqual(self.batch(batch=True, until="seiten", paths=("a.pdf", "Neuer Ordner")).command,
                         'papierkram scan lauf a.pdf "Neuer Ordner" --bis seiten --batch', "the scope stays")

    def test_submit_wait_fetch_report(self):
        batch = self.batch(batch=True)
        gate = batch.attach(self.transcriber, "lesen")
        self.assertTrue(gate.submit)
        self.assertIsNone(batch.submit("lesen", Decimal("1")), "nothing queued")
        self.queue(1)
        text = batch.submit("lesen", Decimal("0.25"))
        batch_id = self.sdk.last_batch_id()
        self.assertIn("wartet auf Batch: 1 Anfrage(n) der Stufe 'lesen' eingereicht (B1", text)
        self.assertIn(batch_id, text)
        self.assertIn("'papierkram scan lauf --batch'", text)
        self.assertEqual(batch.committed, Decimal("0.25"))
        self.assertEqual(batch.waiting("lesen"), 1)
        self.assertTrue(any("B1" in line and "'lesen'" in line for line in batch.status_lines()))
        self.assertEqual(batch.status_dict()["offen"][0]["nr"], 1)
        self.assertTrue(batch.wait())
        self.assertEqual(self.sleeps, [ScanBatch.POLL_SECONDS] * 2)
        self.assertEqual(len(self.said), 2, "one progress line per poll")
        self.assertEqual((batch.fetched, batch.waiting()), (1, 0))
        _, _, usage = self.call(1)
        self.assertTrue(usage.batch)
        gate.done(page_slot(1))
        batch.flush()
        self.assertEqual(batch.status_dict()["im_eingang"], 0)
        self.assertIn("abgeholt 1", batch.lines()[0])
        self.assertEqual(batch.to_dict()["eingereicht"][0]["batches"], [f"B1 ({batch_id})"])

    def test_w1_ledger_line_when_fetched_once(self):
        batch = self.batch(batch=True)
        batch.attach(self.transcriber, "lesen")
        self.queue(1, 2)
        batch.submit("lesen", Decimal("0.10"))
        batch_id = self.sdk.last_batch_id()
        self.sdk.finish()
        self.sdk.break_results(batch_id, after=1)
        batch.refresh()                                     # breaks off after one line
        batch.refresh()                                     # fetched again, completely
        ledger = ScanLedger(self.paths)
        lines = ledger.entries()
        self.assertEqual(sorted(e["schluessel"] for e in lines), ["page1", "page2"], "one line per answer")
        line = lines[0]
        self.assertEqual((line["stufe"], line["batch_id"], line["batch"]), ("lesen", batch_id, True))
        self.assertEqual(ScanLedger.usd_of(line), ModelCatalog.cost(MODEL, 1000, 100, batch=True).quantize(
            Decimal("0.000001")))
        self.assertIn(page_slot(1).key, ledger.booked(batch_id))
        self.assertEqual(ScanLedger.direct_total(lines), Decimal(0), "batch lines never count as direct")
        self.call(1)                                        # the stage takes page 1 and writes no line itself
        batch.desk.done(page_slot(1))
        batch.flush()
        self.assertEqual(batch.settle("lesen", ("lesen",)), 1, "page 2 was never needed")
        self.assertTrue(any("nicht mehr gebraucht" in line for line in batch.lines()))
        self.assertEqual(len(ScanLedger(self.paths).entries()), 2)
        self.assertFalse(self.batch().active, "nothing left: an immediate run has no gate")

    def test_w6_committed_counts_the_created_part(self):
        batch = self.batch(batch=True)
        batch.attach(self.transcriber, "lesen")
        self.queue(1, 2)
        create = self.sdk.messages.batches.create
        calls = []

        def second_fails(requests):
            calls.append(1)
            if len(calls) == 2:
                raise status_error(anthropic.BadRequestError, 400, "erfunden ungültig")
            return create(requests)

        self.sdk.messages.batches.create = second_fails
        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 1), self.assertRaises(ApiCallError):
            batch.submit("lesen", Decimal("1.00"))
        self.assertEqual(batch.committed, Decimal("0.50"))

    def test_full_from_a_part_of_requests(self):
        batch = self.batch(batch=True)
        batch.attach(self.transcriber, "lesen")
        self.queue(1)
        self.assertFalse(batch.full)
        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 2):
            self.queue(2)
            self.assertTrue(batch.full)
        with mock.patch.object(MessageBatchApi, "CHUNK_BYTES", 10):
            self.assertTrue(batch.full)

    def test_discard_preview_then_on_gunnars_word(self):
        batch = self.batch(batch=True)
        batch.attach(self.transcriber, "kopf")
        self.queue(1)
        batch.submit("kopf", Decimal("0.02"))
        self.assertIn("nicht offen", batch.discard("B7", confirmed=False)[0])
        preview = batch.discard("B1", confirmed=False)
        self.assertIn("Vorschau", preview[0])
        self.assertTrue(any("--ja" in line for line in preview))
        self.assertEqual(len(batch.book.entries()), 1, "the preview changes nothing")
        done = batch.discard("B1", confirmed=True)
        self.assertIn("Verworfen", done[0])
        self.assertEqual(batch.book.entries(), [])

    def test_open_book_makes_an_immediate_run_active(self):
        first = self.batch(batch=True)
        first.attach(self.transcriber, "kopf")
        self.queue(1)
        first.submit("kopf", Decimal("0.01"))
        immediate = self.batch()
        self.assertTrue(immediate.active)
        gate = immediate.attach(self.transcriber, "kopf")
        self.assertFalse(gate.submit)
        with self.assertRaises(BatchPendingError) as caught:
            self.call(1)
        self.assertFalse(caught.exception.queued, "waits for the batch, sends nothing")
        self.call(2)
        self.assertEqual(len(self.sdk.direct), 1, "everything else goes direct")
        self.assertIn("'papierkram scan lauf'", immediate.wait_text("kopf"))


class ScanBatchOptionsTest(TempDirTestCase):
    def parse(self, *argv) -> ScanRunOptions:
        parser = argparse.ArgumentParser()
        ScanRunOptions.add(parser)
        return ScanRunOptions.of(parser.parse_args(list(argv)))

    def test_options(self):
        self.assertFalse(self.parse().batch)
        both = self.parse("--batch", "--warten")
        self.assertEqual((both.batch, both.wait), (True, True))
        with self.assertRaises(ScanError):
            self.parse("--warten")
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            self.parse("--batch-ordnen")
        self.assertFalse(hasattr(ScanRunOptions(), "batch_group"))

    def test_budget_left(self):
        options = ScanRunOptions(budget=Decimal("10"), batch=True)
        rc = ScanRunContext(None, SimpleNamespace(paths=ScanPaths(self.tmp)), None, options)
        self.assertEqual(rc.budget_left(SimpleNamespace(cost=Decimal("3"))), Decimal("7"))
        self.assertIs(rc.batch, rc.batch)
        rc.batch.desk.submitted.append(SimpleNamespace(estimate_usd=Decimal("2")))
        self.assertEqual(rc.budget_left(SimpleNamespace(cost=Decimal("3"), direct_cost=Decimal("1"))),
                         Decimal("7"))
