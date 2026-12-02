"""'papierkram scan lauf' through ALL stages with invented pages (SyntheticScan, AI's fake client, GROUP's fake
grouping model, the intake's fake transcriber for the header): two feeds and a blocked one (lokal/) are read,
grouped, headed, filed and left 'offen'; a separator feed in a second run labels them in hindsight with no paid
call for the filed documents; a rerun makes no call at all; the page balance adds up; the blocked feed is filed
locally with no call; the PDF page takes the rotation of the reading of record (not the verification's), and a
manual rotation ('scan seite --drehen') wins and replaces the filed document (header from the cache). A family
scan gets no header call; with [pseudonym] familiengespraeche_zur_api on it gets a pseudonymised one, and the
document filed before with a local header is updated in place (hand changes kept). A document Gunnar removed
from the archive is accounted as 'entfernt' (no fault) and comes back without a call once re-admitted. Invented
data only."""
import json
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
from documents.transcription.fake_sdk_client import FakeSdkClient, answer as header_answer, message
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.scan.filing.filing_stage import FilingStage
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.header_prompt import HeaderPrompt
from support.fake_transcriber import FakeTranscriber

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)
SEPARATOR = FakeScanClient.page(art="trenner", kuerzel="V1", bereich_text="Beispiel Ordner", transkript="V1",
                                beschreibung="Trennzettel")


def per_feed(offered, images):
    """one document per feed number"""
    return answer(by_letter(offered, lambda ref: ref.split(".")[0]))


class PipelineTest(ScanSpineCase):
    def run_all(self, *argv, reading: FakeScanClient | None = None, code: int = 0, api=None):
        """api(ctx, model): the API transcriber of the header stage (default: a FakeTranscriber)"""
        reading = reading or FakeScanClient()
        grouping = FakeGroupingModel(per_feed)
        header = FakeTranscriber(model="claude-opus-5-5")
        api = api or (lambda ctx, model: header)
        with FAKE_LOCAL, mock.patch.object(ScanClientFactory, "create", return_value=reading), \
                mock.patch.object(GroupingStage, "make_client", return_value=grouping), \
                mock.patch.object(TranscriberFactory, "create",
                                  side_effect=lambda ctx, model, local: LocalTranscriber() if local else api(ctx, model)):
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

    def test_switch_on_family_scan_gets_a_pseudonymised_header_and_the_filed_one_is_updated(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes()
                             + '\n[privat]\nnur_lokal = ["Beispielkind"]\nfamilienname = "Muster"\n'.encode())
        self.feed(self.quick, "Scan2026-01-05_100000.pdf", pages=1, seed=0)
        family = FakeScanClient.page(transkript="Anmeldung für Beispielkind Muster, Kita Sonnenschein")
        data, _, _, header = self.run_all(reading=FakeScanClient({"1.1": family}))
        self.assertEqual([], header.requests, "switch off: no header call")
        [before] = self.archived()
        self.assertIn(FilingStage.PRIVATE_NOTE, before.header.scan_hinweis)
        code, out, err = self.cli("dokumente", "tag", "add", before.sha256[:8], "haus")
        self.assertEqual(0, code, out + err)
        settings.write_bytes(settings.read_bytes() + b'\n[pseudonym]\nfamiliengespraeche_zur_api = true\n')

        preview, _, _, header = self.run_all("--dry-run")
        self.assertEqual(1, preview["vorschau_daten"]["koepfe_nachholen"], preview["vorschau_daten"])
        self.assertEqual([], header.requests)

        body = header_answer(titel="Anmeldung Kita für [VORNAME-1] [NACHNAME-1]", absender="Kita Sonnenschein",
                      zusammenfassung="[VORNAME-1] ist angemeldet.", tags=["rechnung"], referenzen=[])
        del body["transkript"]
        client = FakeSdkClient(message(body))
        data, _, _, _ = self.run_all(api=lambda ctx, model: ClaudeTranscriber(
            client, model, pseudonymiser=Pseudonymiser.from_config(ctx.config)))
        self.assertEqual(1, len(client.calls), "one header call for the filed family scan")
        sent = str(client.calls[0]).casefold()
        self.assertNotIn("beispielkind", sent)
        self.assertNotIn("muster,", sent)
        self.assertIn("[vorname-1]", sent)
        self.assertEqual(1, data["kopf"]["zahlen"]["davon statt lokalem Kopf (Namensliste, pseudonymisiert)"])
        [after] = self.archived()
        self.assertEqual(before.sha256, after.sha256, "the same document, nothing filed twice")
        self.assertEqual("Anmeldung Kita für Beispielkind Muster", after.header.titel)
        self.assertEqual("Beispielkind ist angemeldet.", after.header.zusammenfassung)
        self.assertIn("haus", after.header.tags, "the tag Gunnar added by hand stays")
        self.assertNotIn("rechnung", after.header.tags, "tags changed by hand are not model-owned any more")
        self.assertNotIn(FilingStage.PRIVATE_NOTE, after.header.scan_hinweis or "")
        self.assertEqual(HeaderPrompt.VERSION, after.header.transkription.prompt_version)
        self.assertTrue(any("Pseudonymisiert" in c for c in after.header.kommentare), after.header.kommentare)
        self.assertEqual(1, data["ablegen"]["zahlen"]["Kopf ersetzt (statt lokalem Kopf wegen Namensliste)"])

        data, _, _, header = self.run_all()
        self.assertEqual([], header.requests, "a rerun: nothing to do")
        self.assertNotIn("Kopf ersetzt (statt lokalem Kopf wegen Namensliste)", data["ablegen"]["zahlen"])

    def test_a_settled_tie_break_renews_the_transcript_and_header_of_the_filed_document(self):
        from papierkram.documents.transcription.errors import ApiCallError
        self.feed(self.quick, "Scan2026-01-05_100000.pdf", pages=1, seed=0)
        self.feed(self.quick, "Scan2026-01-05_101000.pdf", pages=1, seed=1)
        first = FakeScanClient.page(handschrift=True, transkript="Rechnung vom 30.11.199\nKundennummer 4711 Betrag 12,50 EUR")
        second = FakeScanClient.page(handschrift=True, transkript="Rechnung vom 30.11.1993\nKundennummer 4711 Betrag 12,50 EUR")
        down = ApiCallError("erfunden: Server nicht erreichbar")
        data, reading, _, header = self.run_all(reading=FakeScanClient({"1.1": [first, second, down, down]}))
        self.assertEqual(2, len(header.requests))
        docs = self.archived()
        disputed = next(d for d in docs if "30.11.199\n" in d.text)
        other = next(d for d in docs if d.sha256 != disputed.sha256)
        other_bytes = other.sidecar_path.read_bytes()
        code, out, err = self.cli("dokumente", "tag", "add", disputed.sha256[:8], "haus")
        self.assertEqual(0, code, out + err)

        settle = FakeScanClient.tie_break((1, "gelesen", "30.11.1993"))
        preview, _, _, _ = self.run_all("--dry-run")
        self.assertEqual(0, preview["vorschau_daten"]["koepfe_erneuern"], "the tie-break is not made yet")
        data, reading, _, header = self.run_all(reading=FakeScanClient({"1.1": [settle]}))
        self.assertEqual(["drittlesen"], [r["stage"] for r in reading.requests])
        self.assertEqual(1, len(header.requests), "one new header for the filed document whose text changed")
        self.assertIn("30.11.1993", header.requests[0].extracted.text)
        self.assertEqual(1, data["ablegen"]["zahlen"]["Abschrift und Kopf erneuert (Abschrift geändert)"])
        docs = self.archived()
        self.assertEqual(2, len(docs), "nothing filed twice")
        renewed = next(d for d in docs if d.sha256 == disputed.sha256)
        self.assertIn("Rechnung vom 30.11.1993", renewed.text)
        self.assertIn("haus", renewed.header.tags, "Gunnar's tag stays")
        self.assertIn("per Drittlesung geklärt", renewed.header.scan_hinweis)
        self.assertNotIn("Lesung unsicher", renewed.header.scan_hinweis)
        self.assertEqual(other_bytes, other.sidecar_path.read_bytes(), "the unchanged document is untouched")

        renewed_bytes = renewed.sidecar_path.read_bytes()
        data, reading, _, header = self.run_all()
        self.assertEqual(([], []), (reading.requests, header.requests), "a rerun: no call")
        self.assertNotIn("Abschrift und Kopf erneuert (Abschrift geändert)", data["ablegen"]["zahlen"])
        self.assertEqual(renewed_bytes, renewed.sidecar_path.read_bytes(), "and no rewrite")

    def test_a_document_gunnar_removed_is_accounted_as_removed_and_comes_back_when_readmitted(self):
        self.feed(self.quick, "Scan2026-01-05_100000.pdf", pages=1, seed=0)
        self.feed(self.quick, "Scan2026-01-05_101000.pdf", pages=2, seed=1)
        self.run_all()
        docs = self.archived()
        self.assertEqual(2, len(docs))
        gone = docs[0]
        code, out, err = self.cli("dokumente", "entfernen", gone.sha256[:8], "--ja", "--grund", "Kopie eines anderen")
        self.assertEqual(0, code, out + err)
        plan = ScanPlan.load(self.store().paths.plan_file)
        removed = next(d for d in plan.documents if d.filing is not None and d.filing.sha256 == gone.sha256)
        pages = len(removed.pages)

        data, reading, grouping, header = self.run_all()        # exit code 0: no fault
        self.assertEqual(([], [], []), (reading.requests, grouping.calls, header.requests))
        balance = data["bilanz"]
        self.assertTrue(balance["ausgeglichen"], balance)
        self.assertEqual((1, 1, pages), (balance["documents"], balance["removed_documents"], balance["removed_pages"]))
        self.assertEqual(3, balance["document_pages"] + balance["removed_pages"])
        self.assertEqual(1, data["abgelegt"])
        self.assertEqual([{"dokument": removed.ref, "grund": "Kopie eines anderen"}], data["von_gunnar_entfernt"])
        self.assertNotIn("nicht im Archiv", data["bereich"]["zahlen"])
        self.assertEqual(1, data["bereich"]["zahlen"]["von Gunnar entfernt"])
        self.assertEqual(1, data["ablegen"]["zahlen"]["von Gunnar entfernt"])
        self.assertEqual([], [i for i in data["bereich"]["dokumente"] if i["dokument"] == removed.ref])
        code, out, err = self.cli("scan", "stand", "--json")
        self.assertEqual(0, code, out + err)
        stand = json.loads(out)["ordnung"]
        self.assertEqual((1, pages, []), (stand["removed_documents"], stand["removed_pages"], stand["probleme"]))
        review = self.store().paths.review_file.read_text(encoding="utf-8")
        self.assertIn("Von Gunnar entfernt (1)", review)
        self.assertIn("Kopie eines anderen", review)
        self.assertIn(f"--wiederzulassen {gone.sha256[:8]}", review)
        code, out, err = self.cli("scan", "stand")
        self.assertIn(f"+ {pages} von Gunnar entfernt", out)

        code, out, err = self.cli("dokumente", "entfernen", "--wiederzulassen", gone.sha256[:8])
        self.assertEqual(0, code, out + err)
        self.assertIn("der nächste 'papierkram scan lauf' legt es wieder ab", out + err)
        data, reading, grouping, header = self.run_all()
        self.assertEqual(([], [], []), (reading.requests, grouping.calls, header.requests), "back without a call")
        self.assertEqual(1, data["ablegen"]["zahlen"]["wieder zugelassen"])
        self.assertEqual(2, len(self.archived()))
        self.assertIn(gone.sha256, {d.sha256 for d in self.archived()})
        self.assertEqual((2, 0), (data["bilanz"]["documents"], data["bilanz"]["removed_documents"]))
        self.assertEqual(2, data["abgelegt"])

        data, _, _, header = self.run_all()
        self.assertEqual([], header.requests)
        self.assertNotIn("wieder zugelassen", data["ablegen"]["zahlen"])
        self.assertEqual(2, data["ablegen"]["zahlen"]["schon abgelegt"])
