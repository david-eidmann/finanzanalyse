"""ClaudeTranscriber with a BatchGate in front: a header-only call is queued (nothing sent), submitted masked and
without transport options, fetched and mapped back (placeholders revealed, usage at the batch price); another
term list makes a fetched answer stale, the next day still takes it; DIRECT and no gate send exactly today's
request; batch_api translates SDK errors.
FakeBatchSdk, invented names, no network."""
import json
from datetime import date
from decimal import Decimal

from documents.transcription.fake_batch_sdk import FakeBatchSdk
from documents.transcription.fake_sdk_client import FakeSdkClient, answer, message
from papierkram.documents.batch.batch_book import BatchBook
from papierkram.documents.batch.batch_desk import BatchDesk
from papierkram.documents.batch.batch_gate import BatchGate
from papierkram.documents.batch.batch_inbox import BatchInbox
from papierkram.documents.batch.batch_slot import BatchSlot
from papierkram.documents.batch.message_batch_api import MessageBatchApi
from papierkram.documents.localtext.extracted_text import ExtractedText
from papierkram.documents.pseudonym.placeholder import Placeholder as P
from papierkram.documents.pseudonym.pseudonym_terms import PseudonymTerms
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.document_media_type import DocumentMediaType
from papierkram.documents.transcription.errors import ApiCallError, BatchPendingError
from papierkram.documents.transcription.model_catalog import ModelCatalog
from papierkram.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase

MODEL = "claude-sonnet-5-5"
TERMS = PseudonymTerms({P.FIRST_NAME: ("Tilda",), P.FAMILY_NAME: ("Beispielmann",)})
SLOT = BatchSlot("kopf:dokument-1", BatchSlot.digest("kopf-v1", "abschrift-1"), "kopf", "kopf-1")
TEXT = "Sehr geehrter Herr Beispielmann,\nmitversichert ist Tilda ab 01.12.2026, Beitrag 12,34 Euro.\n"


def header_answer() -> dict:
    data = answer(titel="[VORNAME-1] mitversichert", zusammenfassung="Herr [NACHNAME-1] ist informiert.")
    del data["transkript"]
    return data


class GatedTranscriberTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.sdk = FakeBatchSdk(lambda params: message(header_answer(), input_tokens=4000, output_tokens=300))
        self.transcriber = self.make(self.sdk, TERMS)
        self.desk = BatchDesk(BatchBook(self.tmp / "batch.json"), BatchInbox(self.tmp / "batch"),
                              self.transcriber.batch_api)

    @staticmethod
    def make(client, terms) -> ClaudeTranscriber:
        return ClaudeTranscriber(client, MODEL, pseudonymiser=Pseudonymiser(terms))

    def request(self, today: date = date(2026, 12, 2), slot: bool = True) -> TranscriptionRequest:
        path = self.tmp / "Schreiben.mailtext"
        path.write_text(TEXT, encoding="utf-8")
        return TranscriptionRequest(path, DocumentMediaType.of(path), today, extracted=ExtractedText(TEXT),
                                    known_tags=(("versicherung", ""),), batch_slot=SLOT if slot else None)

    def queued_and_fetched(self, request) -> str:
        """the header call queued, submitted and fetched; the batch id"""
        with self.assertRaises(BatchPendingError) as caught:
            self.transcriber.transcribe(request)
        self.assertTrue(caught.exception.queued)
        self.desk.submit("kopf", Decimal("0.01"))
        batch_id = self.sdk.last_batch_id()
        self.sdk.finish()
        self.desk.refresh()
        return batch_id

    def test_header_call_queued_submitted_fetched_and_mapped_back(self):
        self.transcriber.defer_to(BatchGate(self.desk, submit=True))
        request = self.request()
        slot = self.transcriber.batch_slot(request)
        self.assertEqual(slot.key, SLOT.key)
        self.assertNotEqual(slot.compat, SLOT.compat, "guarded by the fingerprint of the masking")
        with self.assertRaises(BatchPendingError) as caught:
            self.transcriber.transcribe(request)
        self.assertTrue(caught.exception.queued)
        self.assertIsNone(caught.exception.usage)
        self.assertEqual(self.sdk.direct, [])
        [entry] = self.desk.submit("kopf", Decimal("0.01"))
        [(batch_id, body)] = self.sdk.created
        self.assertEqual(list(body), [entry.wire_id(slot.key)], "the slot's key names the call (with the entry's tag)")
        sent = json.dumps(body, ensure_ascii=False).casefold()
        for secret in ("tilda", "beispielmann"):
            self.assertNotIn(secret, sent)
        self.assertNotIn("betas", body[entry.wire_id(slot.key)])
        self.assertNotIn("fallbacks", body[entry.wire_id(slot.key)])
        with self.assertRaises(BatchPendingError):
            self.transcriber.transcribe(request)             # still running
        self.sdk.finish()
        self.desk.refresh()
        self.assertEqual(self.desk.state(slot), "da")
        result = self.transcriber.transcribe(request)
        self.assertEqual(result.titel, "Tilda mitversichert")
        self.assertEqual(result.zusammenfassung, "Herr Beispielmann ist informiert.")
        self.assertTrue(result.usage_detail.batch)
        self.assertEqual(result.usage_detail.cost(), ModelCatalog.cost(MODEL, 4000, 300) / 2)
        self.assertEqual(self.sdk.direct, [], "nothing ever sent direct")
        self.assertEqual(self.sdk.deleted, [batch_id])

    def test_b1_next_day_waits_and_takes_the_answer(self):
        self.transcriber.defer_to(BatchGate(self.desk, submit=True))
        with self.assertRaises(BatchPendingError):
            self.transcriber.transcribe(self.request())
        self.desk.submit("kopf", Decimal("0.01"))
        tomorrow = self.request(today=date(2026, 12, 3))
        with self.assertRaises(BatchPendingError) as caught:
            self.transcriber.transcribe(tomorrow)
        self.assertFalse(caught.exception.queued, "the date is no part of the identity: it waits")
        self.sdk.finish()
        self.desk.refresh()
        self.assertEqual(self.transcriber.transcribe(tomorrow).titel, "Tilda mitversichert")
        self.assertEqual(len(self.sdk.created), 1)

    def test_other_term_list_makes_the_answer_stale(self):
        self.transcriber.defer_to(BatchGate(self.desk, submit=True))
        self.queued_and_fetched(self.request())
        other = self.make(self.sdk, PseudonymTerms({P.FIRST_NAME: ("Tilda",)}))
        mine, theirs = self.transcriber.batch_slot(self.request()), other.batch_slot(self.request())
        self.assertEqual(theirs.key, mine.key)
        self.assertNotEqual(theirs.compat, mine.compat)
        other.defer_to(BatchGate(self.desk, submit=True))
        with self.assertRaises(BatchPendingError) as caught:
            other.transcribe(self.request())
        self.assertTrue(caught.exception.queued, "never mapped back with another placeholder table")
        self.assertTrue(any("passt nicht mehr" in n for n in self.desk.notes))

    def test_without_slot_the_parameters_are_the_identity(self):
        slot = self.transcriber.batch_slot(self.request(slot=False))
        self.assertEqual(slot.subject, slot.compat)
        self.assertNotEqual(slot.subject, self.transcriber.batch_slot(self.request(date(2026, 12, 3), False)).subject)

    def test_batch_slot_only_for_header_calls(self):
        pdf = self.tmp / "brief.pdf"
        pdf.write_bytes(b"%PDF-1.4 erfunden")
        with self.assertRaises(ValueError):
            self.transcriber.batch_slot(TranscriptionRequest(pdf, DocumentMediaType.PDF, date(2026, 12, 2)))

    def test_direct_and_no_gate_send_exactly_todays_request(self):
        plain = FakeSdkClient(message(header_answer()))
        self.make(plain, TERMS).transcribe(self.request())
        self.transcriber.defer_to(BatchGate(self.desk, submit=False))
        self.transcriber.transcribe(self.request())
        self.assertEqual(self.sdk.direct, plain.calls)
        self.assertIn("fallbacks", self.sdk.direct[0])
        self.transcriber.defer_to(None)
        self.transcriber.transcribe(self.request())
        self.assertEqual(self.sdk.direct[1], plain.calls[0])
        self.assertEqual(self.sdk.created, [])

    def test_batch_api_translates_sdk_errors(self):
        api = self.transcriber.batch_api()
        self.assertIsInstance(api, MessageBatchApi)
        with self.assertRaises(ApiCallError) as caught:
            api.retrieve("msgbatch_unbekannt")
        self.assertEqual(caught.exception.status, 404)
        self.assertIn("Batch oder Endpunkt unbekannt", str(caught.exception))
        self.assertIsNone(caught.exception.__context__)
