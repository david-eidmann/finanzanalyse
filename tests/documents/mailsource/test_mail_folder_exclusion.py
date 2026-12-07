"""Folders without post ([mail] ohne_ordner of regeln/archivquellen.toml, FolderExclusion): the matcher, the
strict rules key and 'dokumente mails' - a mail whose every copy lies in a drafts folder gives no attachment
(also not with --ids) and leaves nothing on the list 'nicht aufgenommen'; the sent mail with the same subject
and the incoming mail are taken as before. Invented mails and data only; no network."""
import unittest

from documents.mailsource.mails_case import MailsCase
from documents.mailtext.catalog_samples import CatalogSamples
from papierkram.documents.intake.intake_error import IntakeError
from papierkram.documents.intake.source_rules import SourceRules
from papierkram.documents.mailsource.folder_exclusion import FolderExclusion
from papierkram.mail.finance_filter import FinanceFilter
from papierkram.mail.finance_rule_set import FinanceRuleSet
from papierkram.mail.mail_index import MailIndex
from papierkram.mail.mail_indexer import MailIndexer
from papierkram.mail.thunderbird_profile import ThunderbirdProfile

GEN = "Beispiel Versicherung <service@versicherung-beispiel.example>"
GUNNAR = "Gunnar <gunnar@example.de>"


class FolderExclusionTest(unittest.TestCase):
    def setUp(self):
        self.folders = CatalogSamples.folders()        # the shipped list

    def test_every_live_copy_must_lie_in_such_a_folder(self):
        self.assertEqual(self.folders.match([("imap.web.de", "DRAFTS")]), "drafts")
        self.assertEqual(self.folders.match([("a", "Drafts"), ("b", "INBOX/Entwürfe")]), "drafts")
        self.assertIsNone(self.folders.match([("imap.web.de", "DRAFTS"), ("imap.web.de", "Sent-2")]))
        self.assertIsNone(self.folders.match([("imap.web.de", "INBOX")]))
        self.assertIsNone(self.folders.match([]), "a mail without a live copy is the 'deleted' rule's")

    def test_folder_names_whole_any_case_nfc_every_level(self):
        for folder in ("Entwürfe", "ENTWÜRFE", "Entwürfe", "INBOX/Drafts", "Drafts/Alt", "Vorlagen",
                       "Templates", "Unsent Messages", "Postausgang", "Outbox"):
            with self.subTest(folder):
                self.assertIsNotNone(self.folders.folder_hit(folder))
        for folder in ("INBOX", "Sent", "Gesendet", "Trash", "Papierkorb", "Spam", "Junk", "Drafts-Alt",
                       "INBOX/Entwurfsplanung", "Archives/2026"):
            with self.subTest(folder):
                self.assertIsNone(self.folders.folder_hit(folder))

    def test_without_patterns_nothing_is_excluded(self):
        self.assertIsNone(FolderExclusion(()).match([("a", "Drafts")]))

    def test_the_key_is_required_and_strict(self):
        data = {"mail": {"ohne_absender": [], "ohne_adresse": []},
                "ordner": {"bankunterlagen": ["b"], "bankunterlagen_gemischt": [], "ausschluss": []},
                "freigabe": {"bankunterlagen_sha256": []}}
        with self.assertRaisesRegex(IntakeError, r"\[mail\] ohne_ordner fehlt"):
            SourceRules.from_data(data)
        with self.assertRaisesRegex(IntakeError, r"\[mail\] ohne_ordner: Liste von Texten"):
            SourceRules.from_data({**data, "mail": {**data["mail"], "ohne_ordner": "drafts"}})
        rules = SourceRules.from_data({**data, "mail": {**data["mail"], "ohne_ordner": [" Entwürfe "]}})
        self.assertEqual(rules.excluded_mail_folders, ("Entwürfe",))


class DraftAttachmentsTest(MailsCase):
    SUBJECT = "Ihre Police zum Vertrag 4711"

    def setUp(self):
        super().setUp()
        account = self.profile.account_dir
        draft = self.mail("d1@example.de", self.SUBJECT, GUNNAR, [self.attachment("entwurf.pdf", self.pdf_bytes("d.pdf"))],
                          to=GEN)
        both = self.mail("d2@example.de", "Ihre Rechnung", GEN, [self.attachment("doppelt.pdf", self.pdf_bytes("b.pdf"))])
        self.profile.write(account / "DRAFTS", draft, both)
        self.profile.write(account / "Entwürfe", self.mail(
            "d3@example.de", self.SUBJECT, GUNNAR, [self.attachment("entwurf2.pdf", self.pdf_bytes("e.pdf"))], to=GEN))
        self.profile.write(self.profile.sent, self.mail(
            "s1@example.de", self.SUBJECT, GUNNAR, [self.attachment("gesendet.pdf", self.pdf_bytes("s.pdf"))], to=GEN))
        self.profile.write(self.profile.inbox, both, self.mail(
            "i1@example.de", "Ihre Police", GEN, [self.attachment("eingang.pdf", self.pdf_bytes("i.pdf"))]))
        with MailIndex(self.index_path) as index:
            MailIndexer(index, FinanceFilter(FinanceRuleSet.load())).run(
                ThunderbirdProfile(self.profile.path).mailbox_files())

    def test_drafts_give_no_attachment_sent_and_incoming_do(self):
        data = self.mails_json("--alle-mails")
        self.assertEqual(self.names(data, "gespeichert"), ["doppelt.pdf", "eingang.pdf", "gesendet.pdf"])
        self.assertEqual(data["mails"]["mails_ordner_ausgeschlossen"], 2)
        self.assertNotIn("entwurf.pdf", self.api_names())
        self.assertEqual(self.rows("SELECT name FROM document_not_filed"), [], "a draft is no post: not listed")
        _, out, _ = self.mails("--alle-mails", "--dry-run")
        self.assertIn("2 Mail(s) nur in Ordnern ohne Post", out)

    def test_also_with_ids(self):
        data = self.mails_json("--ids", str(self.mail_id("d1@example.de")), str(self.mail_id("d3@example.de")))
        self.assertEqual(self.names(data), [])
        self.assertEqual(data["mails"]["mails_ordner_ausgeschlossen"], 2)
        self.assertEqual(self.api.requests, [])
        self.assert_no_staging()


if __name__ == "__main__":
    unittest.main()
