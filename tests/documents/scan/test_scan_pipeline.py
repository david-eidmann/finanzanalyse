"""'papierkram scan lauf' through ALL stages with invented pages (SyntheticScan, AI's fake client, GROUP's fake
grouping model, the intake's fake transcriber for the header): two feeds and a blocked one (lokal/) are read,
grouped, headed, filed and left 'offen'; a separator feed in a second run labels them in hindsight with no paid
call for the filed documents; a rerun makes no call at all; the page balance adds up; the blocked feed is filed
locally with no call; the PDF page takes the rotation of the reading of record (not the verification's), and a
manual rotation ('scan seite --drehen') wins and replaces the filed document (header from the cache). Invented
data only."""
from unittest import mock

import pypdfium2 as pdfium

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.grouping.fake_grouping_model import FakeGroupingModel, answer, by_letter
from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from papierkram.documents.archive.document_store import DocumentStore
from papierkram.core.data_dir import DataDir
from papierkram.documents.scan.ai.scan_client_factory import ScanClientFactory
from papierkram.documents.scan.grouping.grouping_stage import GroupingStage
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.transcription.local_transcriber import LocalTranscriber
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory
from support.fake_transcriber import FakeTranscriber

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)
SEPARATOR = FakeScanClient.page(art="trenner", kuerzel="V1", bereich_text="Beispiel Ordner", transkript="V1",
                                beschreibung="Trennzettel")


def per_feed(offered, images):
    """one document per feed number"""
    return answer(by_letter(offered, lambda ref: ref.split(".")[0]))


class PipelineTest(ScanSpineCase):
    def run_all(self, *argv, reading: FakeScanClient | None = None, code: int = 0):
        reading = reading or FakeScanClient()
        grouping = FakeGroupingModel(per_feed)
        header = FakeTranscriber(model="claude-opus-5-5")
        with FAKE_LOCAL, mock.patch.object(ScanClientFactory, "create", return_value=reading), \
                mock.patch.object(GroupingStage, "make_client", return_value=grouping), \
                mock.patch.object(TranscriberFactory, "create",
                                  side_effect=lambda ctx, model, local: LocalTranscriber() if local else header):
            data = self.lauf("--gruendlich", *argv, code=code)
        return data, reading, grouping, header

    def archived(self) -> list:
        return sorted(DocumentStore(DataDir(self.data)).documents(), key=lambda d: d.index_path)

    @staticmethod
    def rotations(pdf_path) -> list[int]:
        pdf = pdfium.PdfDocument(str(pdf_path))
        try:
            return [pdf[i].get_rotation() for i in range(len(pdf))]
        finally:
            pdf.close()

    def test_all_stages_hindsight_label_rerun_and_rotation(self):
        self.feed(self.quick, "Scan2026-01-05_100000.pdf", pages=2, seed=0)
        self.feed(self.quick, "Scan2026-01-05_101000.pdf", pages=2, seed=1)
        self.feed(self.quick / "lokal", "Scan2026-01-05_102000.pdf", pages=1, seed=2)
        # 1.1: the reader says upright as sent, the verification (lesbarkeit not 'gut' asks for one) says 90
        doubtful = [FakeScanClient.page(drehung=0, lesbarkeit="mittel"), FakeScanClient.page(drehung=90)]
        data, reading, grouping, header = self.run_all(reading=FakeScanClient({"1.1": doubtful}))
        self.assertEqual(["aufnehmen", "lesen", "ordnen", "kopf", "ablegen", "bereich", "pruefseite"], data["schritte"])
        self.assertFalse({r["ref"] for r in reading.requests} & {"3.1"}, "the blocked feed is never sent")
        self.assertEqual(["lesen", "klaeren"], [r["stage"] for r in reading.calls_for("1.1")])
        self.assertTrue(grouping.calls)
        self.assertEqual(2, len(header.requests), "one header call per document of the open feeds")
        balance = data["bilanz"]
        self.assertTrue(balance["ausgeglichen"], balance)
        self.assertEqual((5, 3, 5, 3), (balance["pages"], balance["documents"], balance["document_pages"],
                                       balance["open_documents"]))
        self.assertEqual(3, data["abgelegt"])
        docs = self.archived()
        self.assertEqual(3, len(docs))
        self.assertTrue(all(d.header.bereich_offen for d in docs), "no separator scanned yet")
        self.assertEqual(1, sum(1 for d in docs if d.header.nur_lokal))
        plan = ScanPlan.load(self.store().paths.plan_file)
        first = next(d for d in plan.documents if self.store().place("1.1").record.hash in d.pages)
        pdf = next(d for d in docs if d.sha256 == first.filing.sha256).original_path
        sent = self.store().place("1.1").record.reading.sent_rotation
        self.assertEqual([sent, 0][:1], self.rotations(pdf)[:1], "rotation of the reading of record, not 90")
        self.assertTrue(self.store().paths.review_file.exists())

        # run 2: the separator feed - labels in hindsight, no paid call for the filed documents
        self.feed(self.quick, "Scan2026-01-05_103000.pdf", pages=1, seed=3)
        data, reading, grouping, header = self.run_all(reading=FakeScanClient({"4.1": SEPARATOR}))
        self.assertEqual({"4.1"}, {r["ref"] for r in reading.requests})
        self.assertEqual([], header.requests)
        self.assertEqual([], [c for c in grouping.calls if set(c["offered"]) - {"4.1"}],
                         "filed documents are never offered again")
        for doc in self.archived():
            if not doc.header.nur_lokal:
                self.assertEqual("V1", doc.header.bereich, doc.header)
        self.assertTrue(data["bilanz"]["ausgeglichen"])
        self.assertEqual(1, data["bilanz"]["separators"])

        # run 3: nothing new - no call of any kind
        data, reading, grouping, header = self.run_all()
        self.assertEqual(([], [], []), (reading.requests, grouping.calls, header.requests))
        self.assertEqual("0", data["kosten_usd"].rstrip("0").rstrip(".") or "0")

        # a manual rotation wins and replaces the filed document (same text: header from the cache)
        code, out, err = self.cli("scan", "seite", "1.1", "--drehen", "270")
        self.assertEqual(0, code, out + err)
        data, reading, grouping, header = self.run_all()
        self.assertEqual([], header.requests, "a rotation changes no text: the cached header is used")
        self.assertEqual([], reading.requests)
        plan = ScanPlan.load(self.store().paths.plan_file)
        first = next(d for d in plan.documents if self.store().place("1.1").record.hash in d.pages)
        docs = self.archived()
        self.assertEqual(3, len(docs), "the old one removed, the new one filed")
        pdf = next(d for d in docs if d.sha256 == first.filing.sha256).original_path
        self.assertEqual(270, self.rotations(pdf)[0])
        self.assertTrue(data["bilanz"]["ausgeglichen"])

    def test_transcript_naming_the_family_gets_no_header_call(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes()
                             + '\n[privat]\nnur_lokal = ["Beispielkind"]\nfamilienname = "Muster"\n'.encode())
        self.feed(self.quick, "Scan2026-01-05_100000.pdf", pages=1, seed=0)
        self.feed(self.quick, "Scan2026-01-05_101000.pdf", pages=1, seed=1)
        family = FakeScanClient.page(transkript="Anmeldung für Beispielkind Muster, Kita Sonnenschein")
        data, reading, grouping, header = self.run_all(reading=FakeScanClient({"1.1": family}))
        self.assertEqual(1, len(header.requests), "only the document without a family name gets a header call")
        self.assertEqual(1, data["kopf"]["zahlen"]["privat: Kopf ohne API"], data["kopf"])
        docs = self.archived()
        self.assertEqual(2, len(docs))
        private = [d for d in docs if "privaten Namensliste" in (d.header.scan_hinweis or "")]
        self.assertEqual(1, len(private))
