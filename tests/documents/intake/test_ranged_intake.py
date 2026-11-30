"""The intake with long PDFs in page ranges and PDFs the local reader cannot open (design
'Vollständigkeit' 4, 5): one sidecar from several calls with the cost of all of them, nothing stored
and every paid call remembered when a part fails, the budget asked between calls, the preview naming
calls and estimate; password-protected and broken PDFs never sent, a locally unreadable PDF sent but
still refused below a bank folder, its 400 not aborting the run. The real ClaudeTranscriber on a fake
SDK client where calls matter. Invented data only."""
import json
import threading
from decimal import Decimal
from unittest import mock

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.intake.intake_case import IntakeCase
from documents.intake.scripted_transcriber import ScriptedTranscriber
from documents.transcription.fake_sdk_client import FakeSdkClient, message
from documents.transcription.test_pdf_probe import BAD_MEDIABOX, ENCRYPTED
from documents.transcription.test_ranged_transcription import pages_answer, part_message
from finanzanalyse.db.database import Database
from finanzanalyse.documents.intake.archive_cost import ArchiveCost
from finanzanalyse.documents.intake.cost_estimate import CostEstimate
from finanzanalyse.documents.intake.intake_scheduler import IntakeScheduler
from finanzanalyse.documents.notfiled.paid_failures import PaidFailures
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.errors import ApiCallError
from finanzanalyse.documents.transcription.page_markers import PageMarkers
from finanzanalyse.documents.transcription.secret_scrubber import SecretScrubber

SONNET = "claude-sonnet-5-5"


class RangedIntakeTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.zone.mkdir(parents=True, exist_ok=True)
        self.long = StatementPdfWriter().write(self.zone / "Vertrag_lang.pdf",
                                               [[(50, 50, f"Erfundene Seite {n}")] for n in range(1, 45)])
        self.sha_long = self.sha(self.long)

    def claude(self, outcomes):
        self.client = FakeSdkClient(outcomes)
        self.api = ClaudeTranscriber(self.client, SONNET, max_tokens=64_000,
                                     scrubber=SecretScrubber("sk-ant-api03-ERFUNDEN-intake-range"))

    def intake_json(self, *args, ok=True) -> dict:
        code, out, err = self.finanz("dokumente", "intake", "--json", *args)
        self.assertEqual(code, 0 if ok else 1, out + err)
        return json.loads(out)

    def with_db(self, fn):
        db = Database(self.data / "finanz.db")
        try:
            return fn(db)
        finally:
            db.close()

    def test_a_44_page_pdf_is_archived_in_two_calls_into_one_sidecar_with_the_cost_of_both(self):
        self.claude([part_message(1, 22, first_call=True), part_message(23, 44)])
        data = self.intake_json()
        self.assertEqual(len(self.client.calls), 2)
        sidecar = self.sidecar(self.sha_long)
        self.assertEqual(PageMarkers.missing(sidecar.text, 44), [])
        self.assertEqual(sidecar.header.seiten, 44)
        cost = sidecar.header.transkription.kosten_usd
        file = data["dateien"][0]
        self.assertEqual((file["status"], file["aufrufe"]), ("gespeichert", 2))
        self.assertEqual(Decimal(file["kosten_usd"]).quantize(Decimal("0.000001")), cost)
        self.assertEqual(self.with_db(lambda db: ArchiveCost(db).total()), cost, "measured, not from the tokens")

    def test_a_failing_second_range_stores_nothing_and_remembers_both_calls(self):
        self.claude([part_message(1, 22, first_call=True),
                     message(pages_answer(23, 44), stop_reason="max_tokens", output_tokens=64_000),
                     part_message(1, 22, first_call=True), part_message(23, 44)])
        data = self.intake_json(ok=False)
        self.assertEqual((len(self.client.calls), self.store_files(), self.indexed()), (2, [], []))
        self.assertTrue(self.long.is_file())
        failure = self.with_db(lambda db: PaidFailures(db).find(self.sha_long))
        self.assertEqual((failure.reason, failure.calls), ("abgeschnitten", 2))
        self.assertEqual(failure.cost_usd, Decimal(data["dateien"][0]["kosten_usd"]))
        self.intake_json(ok=False)                               # the next run does not send it again
        self.assertEqual(len(self.client.calls), 2)
        self.intake_json("--nochmal")                            # on purpose: sent and stored
        self.assertEqual(len(self.client.calls), 4)
        self.assertEqual(PageMarkers.missing(self.sidecar(self.sha_long).text, 44), [])

    def test_the_budget_stops_between_the_calls_and_says_so(self):
        budget = CostEstimate(SONNET).of(44, 2) + Decimal("0.05")
        dear = message(pages_answer(1, 22), input_tokens=300, output_tokens=200_000, cache_write=30_000,
                       cache_write_1h=30_000)                    # 2 USD for the first part alone
        self.claude([dear])
        data = self.intake_json("--budget", str(budget), ok=False)
        self.assertEqual((len(self.client.calls), self.store_files()), (1, []))
        self.assertIn("angehalten", data["budget_stopp"])
        failure = self.with_db(lambda db: PaidFailures(db).find(self.sha_long))
        self.assertEqual((failure.reason, failure.calls), ("budget", 1))

    def test_the_preview_of_a_long_document_names_calls_and_estimate_and_sends_nothing(self):
        self.claude([])
        data = self.intake_json("--dry-run")
        file = data["dateien"][0]
        self.assertEqual((file["vorschau"], file["aufrufe"], file["zu_lang"]), ("neu", 2, False))
        self.assertEqual(Decimal(file["geschaetzt_usd"]), CostEstimate(SONNET).of(44, 2).quantize(Decimal("0.0001")))
        out = self.run_ok("dokumente", "intake", "--dry-run")
        self.assertIn("in 2 Aufrufen (Seitenbereiche)", out)
        self.assertEqual(self.client.calls, [])


class AbortDuringLongDocumentTest(IntakeCase):
    """Ctrl+C while a document in 3 page ranges makes its first call (held in the fake SDK until the
    test has pressed it): the next calls are never made, and money spent is never without a trace -
    also after a second Ctrl+C, also for a single-call document."""

    def setUp(self):
        super().setUp()
        self.zone.mkdir(parents=True, exist_ok=True)
        self.release = threading.Event()        # the held API call answers only once it is set

    def long_document(self):
        self.long = StatementPdfWriter().write(self.zone / "Vertrag_lang.pdf",
                                               [[(50, 50, f"Erfundene Seite {n}")] for n in range(1, 84)])
        self.client = FakeSdkClient([part_message(1, 28, first_call=True), part_message(29, 56),
                                     part_message(57, 83)])
        stream, release = self.client.messages.stream, self.release

        def held(**params):
            outcome = stream(**params)
            if not release.wait(ScriptedTranscriber.WAIT):
                raise AssertionError("the test never pressed Ctrl+C")
            return outcome
        self.client.messages.stream = held
        self.api = ClaudeTranscriber(self.client, SONNET, max_tokens=64_000,
                                     scrubber=SecretScrubber("sk-ant-api03-ERFUNDEN-intake-abort"))

    def ctrl_c(self, times: int):
        """IntakeScheduler._collect where Gunnar presses Ctrl+C on its first `times` calls (what a
        KeyboardInterrupt in wait() does); the held call answers after the last press"""
        real, seen, release = IntakeScheduler._collect, [0], self.release

        def collect(scheduler):
            seen[0] += 1
            if seen[0] > times:
                return real(scheduler)
            try:
                scheduler._interrupt()
            finally:
                if seen[0] == times:
                    release.set()
        return mock.patch.object(IntakeScheduler, "_collect", collect)

    def paid(self, sha: str):
        db = Database(self.data / "finanz.db")
        try:
            return PaidFailures(db).find(sha)
        finally:
            db.close()

    def test_ctrl_c_stops_the_remaining_range_calls_and_remembers_the_paid_one(self):
        self.long_document()
        with self.ctrl_c(1):
            code, out, _ = self.finanz("dokumente", "intake", "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertIn("Strg+C", data["abgebrochen"])
        self.assertEqual((len(self.client.calls), self.store_files()), (1, []), "nothing sent after Ctrl+C")
        self.assertTrue(self.long.is_file())
        file = data["dateien"][0]
        self.assertEqual(file["status"], "fehlgeschlagen")
        self.assertIn("weil der Lauf abgebrochen wurde", file["grund"])
        failure = self.paid(self.sha(self.long))
        self.assertEqual((failure.reason, failure.calls), ("abbruch", 1))
        self.assertEqual(failure.cost_usd, Decimal(file["kosten_usd"]))
        self.assertGreater(failure.cost_usd, 0)

    def test_a_second_ctrl_c_still_remembers_the_paid_range_call(self):
        self.long_document()
        with self.ctrl_c(2), self.assertRaises(KeyboardInterrupt):
            self.finanz("dokumente", "intake", "--json")
        self.assertEqual((len(self.client.calls), self.store_files()), (1, []))
        failure = self.paid(self.sha(self.long))
        self.assertEqual((failure.reason, failure.calls), ("abbruch", 1), "paid: never sent again by itself")
        self.assertGreater(failure.cost_usd, 0)

    def test_a_second_ctrl_c_still_stores_a_paid_single_call(self):
        letter = self.drop("brief.txt", "Erfundener Brief.\n")
        self.api = ScriptedTranscriber()
        self.api.hooks["brief.txt"] = lambda: self.release.wait(ScriptedTranscriber.WAIT)
        with self.ctrl_c(2), self.assertRaises(KeyboardInterrupt):
            self.finanz("dokumente", "intake", "--json")
        self.assertEqual(self.api.calls, ["brief.txt"])
        self.assertEqual(self.indexed(), [self.sha(b"Erfundener Brief.\n")], "the paid answer is in the archive")
        self.assertFalse(letter.exists(), "stored and released by the normal path")


class UnreadablePdfIntakeTest(IntakeCase):
    def reasons(self) -> dict:
        return dict(self.rows("SELECT name, reason FROM document_not_filed"))

    def test_password_and_broken_pdfs_are_never_sent_and_listed(self):
        self.drop("geschuetzt.pdf", ENCRYPTED)
        self.drop("kaputt.pdf", b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog")
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), [])
        self.assertEqual(self.reasons(), {"geschuetzt.pdf": "passwort", "kaputt.pdf": "nicht_lesbar"})

    def test_a_locally_unreadable_pdf_is_sent_unchecked_by_content_but_not_from_a_bank_folder(self):
        self.drop("scan.pdf", BAD_MEDIABOX)
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        data = json.loads(out)
        self.assertEqual(data["dateien"][0]["vorschau"], "neu")
        self.assertEqual(data["ohne_textschicht"], ["inbox/dokumente/scan.pdf"])
        self.run_ok("dokumente", "intake")
        self.assertEqual(self.api_names(), ["scan.pdf"])
        self.assertTrue(self.api.requests[0].local_unreadable)
        bank = self.put(self.outside / "Kontoauszuege erfunden" / "beleg.pdf", BAD_MEDIABOX + b"% anders\n")
        out, _ = self.run_fails("dokumente", "intake", str(bank))
        self.assertIn("liegt im gemischten Bankordner '*kontoausz*'", out)    # not checkable there
        self.assertEqual(self.api_names(), ["scan.pdf"])

    def test_a_400_for_unreadable_pdfs_does_not_abort_the_run(self):
        for n in range(6):
            name = f"scan_{n}.pdf"
            self.drop(name, BAD_MEDIABOX + f"% {n}\n".encode())
            self.api.results[name] = ApiCallError(f"{name}: API-Fehler 400 (ungültige Anfrage)", status=400)
        self.drop("brief.txt", "Erfundener Brief.\n")
        code, out, _ = self.finanz("dokumente", "intake", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["abgebrochen"]), (1, None))
        reasons_text = [f["grund"] for f in data["dateien"] if f["quelle"].endswith(".pdf")]
        self.assertEqual(len(reasons_text), 6)
        self.assertTrue(all("auch die API konnte es nicht lesen" in t for t in reasons_text), reasons_text)
        self.assertIn("brief.txt", self.api_names())
        reasons = self.reasons()
        self.assertEqual({reasons[f"scan_{n}.pdf"] for n in range(6)}, {"nicht_lesbar"})
        self.assertEqual(self.rows("SELECT count(*) FROM document_paid_failure"), [(0,)])


if __name__ == "__main__":
    import unittest
    unittest.main()
