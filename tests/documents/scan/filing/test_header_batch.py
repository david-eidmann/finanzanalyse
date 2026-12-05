"""The header stage 'kopf' over the Message Batches API ('scan lauf --batch'): the headers of all documents go in one
batch and nothing direct; a run while the batch runs submits nothing again (no paying twice); after the batch ended
the answers land in scan/koepfe/, the plan and the ledger (usage marked batch, batch price). The gates in front stay:
a bank paper and a document naming someone of the private name list never land in a batch. --budget caps what is
queued (at the batch price); an immediate run while the batch is open does not send the waiting documents.
The pages are read through the pipeline's fakes, the stage is built directly with a ScanRunContext; FakeBatchSdk
behind a real ClaudeTranscriber (seam TranscriberFactory.create). Invented data, no network, no key.
The identity of a header call is its document (BatchSlot), not its parameters: a header submitted on one day waits and
is taken on a later day (B1: today's date is in the prompt), also with another --modell or tag catalogue (B3); another
term list makes the fetched answer stale (asked again). The ledger line of a fetched answer is written when it is
fetched, the stage writes none (W1); a fetched header nobody takes is settled away with a note. Immediately and over
a batch the stage sends the same header requests, masked the same way."""
import datetime as dt
import io
import json
from dataclasses import replace
from types import SimpleNamespace
from decimal import Decimal
from unittest import mock

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from documents.transcription.fake_batch_sdk import FakeBatchSdk
from documents.transcription.fake_sdk_client import answer, message
from papierkram.app_context import AppContext
from papierkram.cli.output import Output
from papierkram.documents.archive.tag_catalog import TagCatalog
from papierkram.documents.batch.request_key import RequestKey
from papierkram.core.data_dir import DataDir
from papierkram.documents.intake.cost_estimate import CostEstimate
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.scan.ai.scan_client_factory import ScanClientFactory
from papierkram.documents.scan.filing.header_cache import HeaderCache
from papierkram.documents.scan.filing import header_stage
from papierkram.documents.scan.filing.header_stage import HeaderStage
from papierkram.documents.scan.filing.plan_view import PlanView
from papierkram.documents.scan.grouping.plan_document import PlanDocument
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.scan_report import ScanReport
from papierkram.documents.scan.scan_run import ScanRun
from papierkram.documents.scan.scan_run_context import ScanRunContext
from papierkram.documents.scan.scan_run_options import ScanRunOptions
from papierkram.documents.scan.scan_settings import ScanSettings
from papierkram.documents.scan.scan_store import ScanStore
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.local_transcriber import LocalTranscriber
from papierkram.documents.transcription.model_catalog import ModelCatalog
from papierkram.documents.transcription.model_pricing import ModelPricing
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory
from support.fake_transcriber import FakeTranscriber

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)
P = ScanRun.PACKAGE + "."
READ_ONLY = (("aufnehmen", P + "ingest_stage:IngestStage"), ("lesen", P + "reading_stage:ReadingStage"))
MODEL = "claude-opus-5-5"
OTHER_MODEL = "claude-sonnet-5-5"
STATEMENT = "Kontoauszug Nr. 3 Konto-Nr. 4711 Endsaldo 5,00 EUR"
FAMILY = "Anmeldung für Beispielkind Muster, Kita Sonnenschein"


def on_day(day: dt.date):
    """header_stage's clock on that day (the date goes into the header prompt)"""
    class Day(dt.date):
        @classmethod
        def today(cls):
            return cls(day.year, day.month, day.day)

    return mock.patch.object(header_stage, "dt", SimpleNamespace(date=Day, datetime=dt.datetime))


def header_message(params):
    data = answer(titel="Beispielrechnung März")
    del data["transkript"]
    return message(data, model=MODEL, input_tokens=4000, output_tokens=300)


class HeaderBatchTest(ScanSpineCase):
    def setUp(self):
        super().setUp()
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes()
                             + '\n[privat]\nnur_lokal = ["Beispielkind"]\nfamilienname = "Muster"\n'.encode())
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=6, seed=0)
        texts = {"1.3": STATEMENT, "1.4": FAMILY}
        reading = FakeScanClient({f"1.{n}": FakeScanClient.page(transkript=texts.get(f"1.{n}", f"Rechnung {n} 1{n},00"))
                                  for n in range(1, 7)})
        with FAKE_LOCAL, mock.patch.object(ScanRun, "STAGES", READ_ONLY), \
                mock.patch.object(ScanClientFactory, "create", return_value=reading), \
                mock.patch.object(TranscriberFactory, "create",
                                  side_effect=lambda ctx, model, local: LocalTranscriber() if local
                                  else FakeTranscriber(model=MODEL)):
            self.lauf("--bis", "seiten")
        self.plan_documents(["1.1"], ["1.2"], ["1.3"], ["1.4"], ["1.5"])  # D3 bank paper, D4 family, 1.6 later
        self.sdk = FakeBatchSdk(header_message)
        self.ctx = AppContext(DataDir(self.data), Output(io.StringIO(), io.StringIO()), key_backend=self.keyring)
        self.addCleanup(self.ctx.close)
        patch = mock.patch.object(TranscriberFactory, "create", side_effect=self.transcriber)
        patch.start()
        self.addCleanup(patch.stop)

    def transcriber(self, ctx, model, local):
        if local:
            return LocalTranscriber()
        return ClaudeTranscriber(self.sdk, model or MODEL, pseudonymiser=Pseudonymiser.from_config(ctx.config))

    def plan_documents(self, *groups: list[str]) -> None:
        store = self.store()
        plan = ScanPlan.load(store.paths.plan_file)
        for refs in groups:
            plan.put_document(PlanDocument(nr=plan.new_nr(), pages=tuple(store.place(r).record.hash for r in refs),
                                           title="Beispielrechnung", sender="Beispiel GmbH", confidence="hoch"))
        plan.save(store.paths.plan_file)

    def run_stage(self, batch: bool = True, budget: str = "10",
                  model: str = MODEL) -> tuple[ScanReport, ScanRunContext]:
        store = self.store()
        rc = ScanRunContext(self.ctx, store, ScanSettings.from_config(self.ctx.config),
                            ScanRunOptions(budget=Decimal(budget), model=model, batch=batch))
        rc.batch.refresh()                  # what ScanRun does before the stages
        report = ScanReport(store, False, rc.settings.separator_side)
        HeaderStage(rc).run(report)
        return report, rc

    def counts(self, report: ScanReport) -> dict:
        return report.stage_reports["kopf"].to_dict()["zahlen"]

    def header_rows(self) -> list[dict]:
        return [e for e in self.store().ledger.entries() if e["stufe"] == "kopf"]

    def test_one_batch_fetched_later_without_paying_twice_and_the_gates_in_front(self):
        report, rc = self.run_stage()
        counts = self.counts(report)
        self.assertEqual(self.sdk.direct, [], "nothing goes direct")
        [(_, body)] = self.sdk.created
        self.assertEqual(len(body), 3, "D1, D2 and D5 in one batch")
        self.assertEqual(counts[HeaderStage.QUEUED], 3)
        self.assertEqual(counts["Bankunterlage: Kopf ohne API"], 1)
        self.assertEqual(counts["privat: Kopf ohne API"], 1)
        sent = json.dumps(body, ensure_ascii=False)
        for secret in ("Kontoauszug", "Endsaldo", "Beispielkind", "Sonnenschein"):
            self.assertNotIn(secret, sent)
        self.assertTrue(report.stopped.startswith("wartet auf Batch"), report.stopped)
        self.assertFalse(report.failed)
        self.assertEqual(self.header_rows(), [])
        self.assertGreater(rc.batch.committed, 0)

        again, _ = self.run_stage()                               # the batch still runs
        self.assertEqual(len(self.sdk.created), 1, "nothing submitted twice")
        self.assertEqual(self.counts(again)[HeaderStage.WAITING], 3)
        self.assertEqual(self.sdk.direct, [])

        self.sdk.finish()
        third, _ = self.run_stage(budget="0")                     # fetched answers are not against the budget
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(self.counts(third)["Kopf erstellt"], 3)
        self.assertIsNone(third.stopped)
        rows = self.header_rows()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(e["usage"].get("batch") for e in rows))
        self.assertEqual(Decimal(rows[0]["usd"]), ModelCatalog.cost(MODEL, 4000, 300, batch=True), "batch price")
        store = self.store()
        plan = ScanPlan.load(store.paths.plan_file)
        cache = HeaderCache(store.paths)
        for nr in (1, 2, 5):
            entry = cache.get(plan.document(nr).header_key)
            self.assertIsNotNone(entry, nr)
            self.assertEqual(entry.header["titel"], "Beispielrechnung März")
        self.assertEqual(list(store.paths.batch_inbox.glob("*.json")), [], "booked answers leave the inbox")
        fourth, _ = self.run_stage()
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(self.counts(fourth)["schon im Cache"], 3)

    def test_the_budget_caps_what_is_queued(self):
        store = self.store()
        view = PlanView(store, ScanSettings.from_config(self.ctx.config).separator_side)
        one = CostEstimate(MODEL).header(len(view.pages(view.plan.document(1)).transcript()))
        budget = one * ModelPricing.BATCH_FACTOR * Decimal("1.5")      # one header at the batch price, not two
        self.assertLess(budget, one, "direct, not even one would fit")
        report, rc = self.run_stage(budget=str(budget))
        [(_, body)] = self.sdk.created
        self.assertEqual(len(body), 1)
        counts = self.counts(report)
        self.assertEqual(counts[HeaderStage.QUEUED], 1)
        self.assertEqual(counts["wartet (Budget)"], 2)
        self.assertLessEqual(rc.batch.committed, budget)
        self.assertIn("Budget", report.stopped)

    def test_an_immediate_run_does_not_send_what_waits_in_a_batch(self):
        self.run_stage()
        self.plan_documents(["1.6"])                               # D6: new, not in the batch
        report, _ = self.run_stage(batch=False)
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(len(self.sdk.direct), 1, "only the new document goes direct")
        counts = self.counts(report)
        self.assertEqual(counts[HeaderStage.WAITING], 3)
        self.assertEqual(counts["Kopf erstellt"], 1)
        self.assertTrue(report.stopped.startswith("wartet auf Batch"))
        self.assertFalse(any(e["usage"].get("batch") for e in self.header_rows()))


    def inbox(self) -> list:
        return list(self.store().paths.batch_inbox.glob("*.json"))

    def test_b1_the_header_waits_at_the_document_whatever_the_day(self):
        with on_day(dt.date(2026, 12, 5)):
            self.run_stage()
        [(_, body)] = self.sdk.created
        self.assertIn("Heute ist der 2026-12-05", json.dumps(body, ensure_ascii=False))
        with on_day(dt.date(2026, 12, 6)):                         # the next day, the batch still runs
            waiting, _ = self.run_stage()
            immediate, _ = self.run_stage(batch=False)
        self.assertEqual(len(self.sdk.created), 1, "not submitted a second time")
        self.assertEqual(self.sdk.direct, [], "not sent direct either")
        self.assertEqual(self.counts(waiting)[HeaderStage.WAITING], 3)
        self.assertEqual(self.counts(immediate)[HeaderStage.WAITING], 3)
        self.sdk.finish()
        with on_day(dt.date(2026, 12, 7)):                         # fetched and taken two days later
            taken, _ = self.run_stage()
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(self.counts(taken)["Kopf erstellt"], 3)
        self.assertIsNone(taken.stopped)
        self.assertEqual(len(self.header_rows()), 3, "one line per fetched answer, none from the stage")
        self.assertEqual(self.inbox(), [])

    def test_b1_fetched_on_one_day_taken_on_the_next(self):
        with on_day(dt.date(2026, 12, 5)):
            self.run_stage()
            self.sdk.finish()
            store = self.store()
            ScanRunContext(self.ctx, store, ScanSettings.from_config(self.ctx.config),
                           ScanRunOptions(budget=Decimal("10"), model=MODEL)).batch.refresh()   # 'scan stand'
        self.assertEqual(len(self.inbox()), 3)
        with on_day(dt.date(2026, 12, 6)):
            taken, _ = self.run_stage()
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(self.counts(taken)["Kopf erstellt"], 3)
        self.assertEqual(len(self.header_rows()), 3)
        self.assertEqual(self.inbox(), [])

    def test_b3_another_model_and_tag_catalogue_take_the_fetched_answer(self):
        self.run_stage()
        other = SimpleNamespace(descriptions=lambda: (("neu", "ein neues Schlagwort"),))
        with mock.patch.object(TagCatalog, "load", return_value=other):
            waiting, _ = self.run_stage(model=OTHER_MODEL)
            self.assertEqual(self.counts(waiting)[HeaderStage.WAITING], 3)
            self.sdk.finish()
            taken, _ = self.run_stage(batch=False, model=OTHER_MODEL)
            self.assertEqual(len(self.sdk.created), 1)
            self.assertEqual(self.sdk.direct, [], "--modell / the catalogue changed: still nothing paid twice")
            self.assertEqual(self.counts(taken)["Kopf erstellt"], 3)
            self.assertEqual(len(self.header_rows()), 3)
            again, _ = self.run_stage(batch=False, model=OTHER_MODEL)   # cached for the run's model now
        self.assertEqual(self.counts(again)["schon im Cache"], 3)
        self.assertEqual(self.sdk.direct, [])

    def test_b3_another_term_list_makes_the_fetched_header_stale(self):
        self.run_stage()
        self.sdk.finish()
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + '\n[pseudonym]\npersonen = ["Rechnung"]\n'.encode())
        self.ctx.close()
        self.ctx = AppContext(DataDir(self.data), Output(io.StringIO(), io.StringIO()), key_backend=self.keyring)
        self.addCleanup(self.ctx.close)
        report, rc = self.run_stage()
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.sdk.created), 2)
        self.assertEqual(len(self.sdk.created[1][1]), 3, "masked differently now: asked again")
        self.assertTrue(any("passt nicht mehr" in n for n in rc.batch.desk.notes), rc.batch.desk.notes)
        self.assertEqual(len(self.header_rows()), 3, "the stale answers were paid and booked once")
        self.assertEqual(self.inbox(), [])
        self.assertEqual(self.counts(report)[HeaderStage.QUEUED], 3)

    def test_w1_a_fetched_header_nobody_takes_is_settled(self):
        self.run_stage()
        self.sdk.finish()
        store = self.store()
        plan = ScanPlan.load(store.paths.plan_file)
        five = plan.document(5)
        plan.put_document(replace(five, pages=five.pages + (store.place("1.6").record.hash,)))   # regrouped
        plan.save(store.paths.plan_file)
        report, rc = self.run_stage()
        counts = self.counts(report)
        self.assertEqual(counts["Kopf erstellt"], 2)
        self.assertEqual(counts[HeaderStage.QUEUED], 1, "the regrouped document is asked anew")
        self.assertEqual(self.inbox(), [], "D5's old answer is settled")
        self.assertTrue(any("nicht mehr gebraucht" in n for n in rc.batch.desk.notes), rc.batch.desk.notes)
        self.assertEqual(len(self.header_rows()), 3)

    def test_a_refusal_in_the_batch_is_booked_once_and_the_next_try_goes_direct(self):
        self.run_stage()
        refuse = True

        def respond(params):
            if refuse:
                return message("", stop_reason="refusal", model=MODEL, input_tokens=4000, output_tokens=10)
            return header_message(params)

        self.sdk.respond = respond
        self.sdk.finish()
        report, _ = self.run_stage()
        self.assertEqual(self.counts(report)["fehlgeschlagen"], 3)
        self.assertEqual(len(self.header_rows()), 3, "the refusals were booked when fetched - the stage adds none")
        self.assertEqual(self.inbox(), [], "a stored failure leaves the inbox")
        refuse = False
        again, _ = self.run_stage()
        self.assertEqual(len(self.sdk.created), 1, "a refused subject is not put in a batch again")
        self.assertEqual(len(self.sdk.direct), 3, "it goes direct")
        self.assertEqual(self.counts(again)["Kopf erstellt"], 3)
        third, _ = self.run_stage()
        self.assertEqual(self.counts(third)["schon im Cache"], 3)

    def test_immediately_and_over_a_batch_the_same_header_requests(self):
        with on_day(dt.date(2026, 12, 5)):
            self.run_stage(batch=False)
        now = list(self.sdk.direct)
        self.assertEqual(len(now), 3)
        for path in self.store().paths.headers.glob("*.json"):     # the same archive without its headers
            path.unlink()
        self.sdk = FakeBatchSdk(header_message)
        with on_day(dt.date(2026, 12, 5)):
            self.run_stage()
            self.sdk.finish()
            done, _ = self.run_stage()
        self.assertIsNone(done.stopped)
        self.assertEqual(self.sdk.direct, [])
        batched = [params for _, body in self.sdk.created for params in body.values()]
        self.assertEqual(sorted(RequestKey.of(p) for p in now), sorted(RequestKey.of(p) for p in batched))


if __name__ == "__main__":
    import unittest
    unittest.main()
