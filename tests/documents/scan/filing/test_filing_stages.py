"""The stages 'kopf', 'ablegen', 'bereich' of 'scan lauf' end to end into a temp archive: invented feeds read by
AI's fake client, a plan written by hand (the grouping is GROUP's), the header call through the intake's fake
transcriber seam. Header cache (second run no call, changed order one call), budget stop, filing with markers,
scan provenance, cost and label, rerun files nothing twice, a blocked feed filed locally with no call, the label
in hindsight and a hand-set label left alone. Invented data only."""
import io
from dataclasses import replace
from decimal import Decimal
from unittest import mock

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from papierkram.app_context import AppContext
from papierkram.cli.output import Output
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.archive_session import ArchiveSession
from papierkram.documents.archive.chunk_service import ChunkService
from papierkram.documents.archive.document_store import DocumentStore
from papierkram.documents.intake.bank_rule import BankRule
from papierkram.documents.scan.ai.scan_client_factory import ScanClientFactory
from papierkram.documents.scan.grouping.plan_document import PlanDocument
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.scan_run import ScanRun
from papierkram.documents.transcription.local_transcriber import LocalTranscriber
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory
from support.fake_transcriber import FakeTranscriber

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)
P = ScanRun.PACKAGE + "."
STAGES = (("aufnehmen", P + "ingest_stage:IngestStage"), ("lesen", P + "reading_stage:ReadingStage"),
          ("kopf", P + "filing.header_stage:HeaderStage"), ("ablegen", P + "filing.filing_stage:FilingStage"),
          ("bereich", P + "filing.chunk_stage:ChunkStage"))
SEPARATOR = FakeScanClient.page(art="trenner", kuerzel="V1", bereich_text="Beispiel Ordner", transkript="V1")


class FilingStagesTest(ScanSpineCase):
    def run_all(self, *argv, reading=None, code: int = 0) -> tuple[dict, FakeTranscriber]:
        fake = FakeTranscriber(model="claude-opus-5-5")
        with FAKE_LOCAL, mock.patch.object(ScanRun, "STAGES", STAGES), \
                mock.patch.object(ScanClientFactory, "create", return_value=reading or FakeScanClient()), \
                mock.patch.object(TranscriberFactory, "create",
                                  side_effect=lambda ctx, model, local: LocalTranscriber() if local else fake):
            return self.lauf(*argv, code=code), fake

    def plan_documents(self, *groups: list[str]) -> ScanPlan:
        store = self.store()
        plan = ScanPlan.load(store.paths.plan_file)
        for refs in groups:
            plan.put_document(PlanDocument(nr=plan.new_nr(), pages=tuple(store.place(r).record.hash for r in refs),
                                           title="Beispielrechnung", sender="Beispiel GmbH", confidence="hoch"))
        plan.save(store.paths.plan_file)
        return plan

    def plan(self) -> ScanPlan:
        return ScanPlan.load(self.store().paths.plan_file)

    def archived(self) -> list:
        return sorted(DocumentStore(self.data_dir()).documents(), key=lambda d: d.index_path)

    def data_dir(self):
        return DataDir(self.data)

    def two_documents(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=3, seed=0)
        self.run_all("--bis", "seiten")
        self.plan_documents(["1.3", "1.1"], ["1.2"])

    # --- header ----------------------------------------------------------------------------------------
    def test_header_cache_and_changed_order(self):
        self.two_documents()
        data, fake = self.run_all("--bis", "gruppen")
        self.assertEqual(2, len(fake.requests))
        text = fake.requests[0].extracted.text
        self.assertTrue(text.startswith("<!-- Seite 1 -->"))
        self.assertIn("<!-- Seite 2 -->", text)
        self.assertEqual("Beispielrechnung", fake.requests[0].hints.title)
        self.assertEqual(2, data["kopf"]["zahlen"]["Kopf erstellt"])
        self.assertEqual(2, len([e for e in self.store().ledger.entries() if e["stufe"] == "kopf"]))
        _, again = self.run_all("--bis", "gruppen")
        self.assertEqual([], again.requests, "cached: no second call")
        store = self.store()
        plan = self.plan()
        d1 = plan.document(1)
        plan.put_document(d1.changed(pages=tuple(reversed(d1.pages))))
        plan.save(store.paths.plan_file)
        _, third = self.run_all("--bis", "gruppen")
        self.assertEqual(1, len(third.requests), "a regrouped document costs exactly one call")

    def test_budget_stop(self):
        self.two_documents()
        data, fake = self.run_all("--bis", "gruppen", "--budget", "0")
        self.assertEqual([], fake.requests)
        self.assertIn("Budget", data["angehalten"])
        self.assertEqual(2, data["kopf"]["zahlen"]["wartet (Budget)"])
        _, fake = self.run_all("--bis", "gruppen")
        self.assertEqual(2, len(fake.requests), "the next run continues")

    # --- filing ----------------------------------------------------------------------------------------
    def test_file_end_to_end_rerun_and_hindsight_label(self):
        self.two_documents()
        data, fake = self.run_all()
        self.assertEqual(2, data["ablegen"]["zahlen"]["abgelegt"], data["ablegen"])
        docs = self.archived()
        self.assertEqual(2, len(docs))
        plan = self.plan()
        d1 = plan.document(1)
        self.assertIsNotNone(d1.filing)
        stored = next(d for d in docs if d.sha256 == d1.filing.sha256)
        header = stored.header
        self.assertEqual(2, header.seiten)
        self.assertIn("<!-- Seite 2 -->", stored.text)
        self.assertTrue(header.bereich_offen, "no separator scanned yet")
        scan = [p for p in header.herkunft if p.art == "scan"]
        self.assertEqual("3,1", scan[0].seiten)
        sidecar = stored.sidecar_path.read_text(encoding="utf-8")
        self.assertIn("kosten_usd", sidecar)
        cost = Decimal(sidecar.split("kosten_usd = ")[1].split("\n")[0].strip('"'))
        keys = set(d1.pages) | {d1.header_key}
        paid = sum(Decimal(e["usd"]) for e in self.store().ledger.entries() if e["schluessel"] in keys)
        self.assertEqual(paid.quantize(Decimal("0.000001")), cost, "page readings plus the header call")
        self.assertFalse(list(self.store().paths.staging.glob("*.pdf")), "staging cleaned")
        # rerun: nothing twice, no call
        data, fake = self.run_all()
        self.assertEqual([], fake.requests)
        self.assertEqual(2, len(self.archived()))
        self.assertEqual(2, data["ablegen"]["zahlen"]["schon abgelegt"])
        # hindsight: the separator arrives in a later feed
        self.feed(self.quick, "Scan2026-01-05_111500.pdf", pages=1, seed=3)
        data, fake = self.run_all(reading=FakeScanClient({"2.1": SEPARATOR}))
        self.assertEqual([], fake.requests, "labels need no call")
        self.assertEqual(2, data["bereich"]["zahlen"]["Bereich gesetzt"], data["bereich"])
        for doc in self.archived():
            self.assertEqual("V1", doc.header.bereich)
            self.assertEqual("Beispiel Ordner", doc.header.bereich_text)
        # a label set by hand stays
        session = ArchiveSession(self.cli_context())
        target = session.store.find(d1.filing.sha256)
        ChunkService(session).set_chunk(target, "X9", "von Hand")
        data, _ = self.run_all()
        self.assertEqual(1, data["bereich"]["zahlen"]["von Hand gesetzt"])
        self.assertEqual("X9", next(d for d in self.archived() if d.sha256 == d1.filing.sha256).header.bereich)

    def test_document_changed_by_hand_replaces_the_filed_one(self):
        self.two_documents()
        self.run_all()
        store = self.store()
        plan = self.plan()
        d1 = plan.document(1)
        old = d1.filing
        plan.put_document(d1.changed(pages=tuple(reversed(d1.pages))))
        plan.save(store.paths.plan_file)
        data, fake = self.run_all()
        self.assertEqual(1, len(fake.requests), "one header call for the regrouped document")
        self.assertEqual(1, data["ablegen"]["zahlen"]["ersetzt"], data["ablegen"])
        shas = {d.sha256 for d in self.archived()}
        self.assertNotIn(old.sha256, shas)
        self.assertEqual(2, len(shas))
        new = self.plan().document(1).filing
        self.assertTrue(new.current)
        self.assertEqual(tuple(reversed(old.pages)), new.pages)
        removed = (self.data / "dokumente" / "entfernt.toml").read_text(encoding="utf-8")
        self.assertIn("Scan-Stapel neu gruppiert", removed)
        _, fake = self.run_all()
        self.assertEqual([], fake.requests)
        self.assertEqual(2, len(self.archived()))

    def test_statement_like_transcript_gets_no_header_call(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2, seed=0)
        statement = FakeScanClient.page(transkript="Kontoauszug Nr. 3 Konto-Nr. 4711 Endsaldo 5,00 EUR")
        self.run_all("--bis", "seiten", reading=FakeScanClient({"1.1": statement}))
        self.plan_documents(["1.1"], ["1.2"])
        data, fake = self.run_all()
        self.assertEqual(1, len(fake.requests), "only the normal document gets a header call")
        self.assertNotIn("Kontoauszug", fake.requests[0].extracted.text)
        self.assertEqual(1, data["kopf"]["zahlen"]["Bankunterlage: Kopf ohne API"])
        self.assertEqual(2, data["ablegen"]["zahlen"]["abgelegt"], data["ablegen"])
        d1 = self.plan().document(1)
        doc = next(d for d in self.archived() if d.sha256 == d1.filing.sha256)
        self.assertIn("Kopf ohne API", doc.header.scan_hinweis)
        self.assertIn("Endsaldo", doc.text)
        self.assertEqual("Beispielrechnung", doc.header.titel)
        normal = next(d for d in self.archived() if d.sha256 != d1.filing.sha256)
        self.assertNotIn("Bankunterlage", normal.header.scan_hinweis)
        _, fake = self.run_all()
        self.assertEqual([], fake.requests)

    def test_released_statement_gets_its_header_call(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1, seed=0)
        statement = FakeScanClient.page(transkript="Kontoauszug Nr. 3 Konto-Nr. 4711 Endsaldo 5,00 EUR")
        self.run_all("--bis", "seiten", reading=FakeScanClient({"1.1": statement}))
        self.plan_documents(["1.1"])
        asked = []

        def released(rule, sha256):
            asked.append(sha256)
            return True
        with mock.patch.object(BankRule, "is_released", released):
            data, fake = self.run_all()
        self.assertEqual(1, len(fake.requests), "released by Gunnar: the header call is made")
        self.assertEqual([self.plan().document(1).filing.sha256], asked, "asked for the archived PDF's sha256")

    def test_reread_page_gets_a_new_header(self):
        self.two_documents()
        self.run_all("--bis", "gruppen")
        store = self.store()
        record = store.place("1.2").record
        reading = record.readings[-1]
        answer = dict(reading.answer, transkript="neu gelesen 99,00 EUR")
        store.save_page(record.with_reading(replace(reading, answer=answer)))
        _, fake = self.run_all("--bis", "gruppen")
        self.assertEqual(1, len(fake.requests), "only the document of the re-read page")
        self.assertIn("neu gelesen", fake.requests[0].extracted.text)

    def test_blocked_feed_filed_locally_without_any_call(self):
        self.feed(self.quick / "lokal", "Scan2026-01-05_121500.pdf", pages=2, seed=5)
        reading = FakeScanClient()
        data, fake = self.run_all(reading=reading)
        self.assertEqual([], reading.requests)
        self.assertEqual([], fake.requests)
        docs = self.archived()
        self.assertEqual(1, len(docs), data["ablegen"])
        header = docs[0].header
        self.assertTrue(header.nur_lokal)
        self.assertIn("gesperrter Stapel", header.scan_hinweis)
        plan = self.plan()
        self.assertEqual(1, len(plan.documents))
        self.assertIsNotNone(plan.documents[0].filing)
        data, _ = self.run_all()
        self.assertEqual(1, len(self.archived()), "filed once")

    def cli_context(self):
        ctx = AppContext(DataDir(self.data), Output(io.StringIO(), io.StringIO()), key_backend=self.keyring)
        self.addCleanup(ctx.close)
        return ctx
