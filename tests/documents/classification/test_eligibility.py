"""ClassificationEligibility: which archived documents may get the pseudonymised classification call."""
import dataclasses
import datetime as dt
import unittest

from papierkram.documents.archive.archived_document import ArchivedDocument
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.classification.classification_eligibility import ClassificationEligibility as E

SHARED = "info@gemeinsam.example"


def doc(path="dokumente/2026/a.pdf", source="api", local=False, origins=()) -> ArchivedDocument:
    return ArchivedDocument(
        sha256="ab" * 32, path=path, original_name="a.pdf", received_on=dt.date(2026, 12, 1), document_date=None,
        sender="Beispiel AG", title="Brief", summary="", amount_cents=None, due_date=None, deadline=None,
        deadline_text="", action="", pages=1, size_bytes=10, local_only=local, transcription_source=source,
        transcription_model="m", tags=(), tag_keys=(), akten=(), references=(), origins=tuple(origins))


def mail_from(sender: str) -> Provenance:
    return Provenance.mail(datum=dt.date(2026, 12, 1), absender=sender, betreff="Betreff", anhang="a.pdf",
                           message_id="m1@example")


class EligibilityTest(unittest.TestCase):
    def test_api_document_not_local_gets_a_call(self):
        self.assertEqual(E(False).reason(doc()), E.OK)

    def test_local_source_gets_no_call(self):
        self.assertEqual(E(True).reason(doc(source="lokal")), E.NO_API_HEADER)

    def test_local_only_non_mail_gets_no_call_even_with_switch(self):
        for switch in (True, False):
            self.assertEqual(E(switch).reason(doc(local=True)), E.LOCAL)
        self.assertEqual(E(True).reason(doc(path="dokumente/2026/a.txt", local=True)), E.LOCAL)

    def test_mail_conversation_follows_the_switch(self):
        conversation = doc(path="dokumente/2026/Schriftwechsel Vertrag.mailtext", local=True)
        self.assertEqual(E(True).reason(conversation), E.OK)
        self.assertEqual(E(False).reason(conversation), E.LOCAL_CONVERSATION)
        upper = doc(path="dokumente/2026/Schriftwechsel.MAILTEXT", local=True)
        self.assertEqual(E(True).reason(upper), E.OK)

    def test_conversation_without_api_header_gets_no_call(self):
        conversation = doc(path="dokumente/2026/x.mailtext", local=True, source="lokal")
        self.assertEqual(E(True).reason(conversation), E.NO_API_HEADER)

    def test_shared_mailbox_origin_gets_no_call(self):
        shared = doc(origins=[mail_from(f"Team <{SHARED.upper()}>")])
        self.assertEqual(E(True, (SHARED,)).reason(shared), E.SHARED_MAILBOX)
        conversation = doc(path="dokumente/2026/x.mailtext", local=True, origins=[mail_from(SHARED)])
        self.assertEqual(E(True, (SHARED,)).reason(conversation), E.SHARED_MAILBOX)

    def test_other_mail_origin_or_no_shared_list_is_fine(self):
        other = doc(origins=[mail_from("service@versicherung.example")])
        self.assertEqual(E(True, (SHARED,)).reason(other), E.OK)
        self.assertEqual(E(True).reason(doc(origins=[mail_from(SHARED)])), E.OK)
        self.assertEqual(E(True, ("  ",)).reason(doc(origins=[mail_from(SHARED)])), E.OK)

    def test_file_origin_never_counts_as_shared_mailbox(self):
        origin = Provenance(art=Provenance.FILE, pfad=f"C:/x/{SHARED}.pdf")
        self.assertEqual(E(True, (SHARED,)).reason(doc(origins=[origin])), E.OK)

    def test_document_is_frozen_input(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            doc().path = "x"
