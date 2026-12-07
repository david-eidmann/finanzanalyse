"""Folders without post for 'dokumente mailtexte' ([mail] ohne_ordner of regeln/archivquellen.toml, FolderExclusion):
a draft the web mailer saved while Gunnar wrote is neither selected nor a companion; the sent mail with the same
subject is selected as before, incoming mail is untouched. Invented mails only."""
import unittest

from documents.mailtext.catalog_samples import GUNNAR, CatalogSamples as S
from papierkram.documents.mailsource.address_exclusion import AddressExclusion
from papierkram.documents.mailtext.mail_text_selection import MailTextSelection

SUBJECT = "Fragen zu meinen Verträgen 123-K-4567"
INSURER = "Service <service@versicherer.example>"


def draft(folder: str = "DRAFTS", **kw):
    return S.mail(SUBJECT, sender=GUNNAR, to=INSURER, date="2026-12-07T09:00:00", folder=folder, **kw)


class DraftSelectionTest(unittest.TestCase):
    def setUp(self):
        self.rules = S.rules()
        self.selection = MailTextSelection(self.rules, AddressExclusion(()), S.folders(), frozenset())

    def judge(self, entry):
        return self.selection.judge(entry, self.rules.is_own(entry))

    def test_draft_is_not_selected_the_sent_mail_is(self):
        sent = S.own(SUBJECT, to=INSURER, date="2026-12-07T09:30:00")
        self.assertEqual(("ordner_ausgeschlossen", ""), self.judge(draft()))
        self.assertEqual((None, "vertrag"), self.judge(sent))

    def test_folder_names_any_case_german_and_nested(self):
        for folder in ("DRAFTS", "Drafts", "drafts", "Entwürfe", "ENTWÜRFE", "Entwürfe", "INBOX/Drafts",
                       "Entwurf", "Templates", "Vorlagen", "Unsent Messages", "Postausgang", "Outbox"):
            with self.subTest(folder):
                self.assertEqual("ordner_ausgeschlossen", self.judge(draft(folder))[0])

    def test_other_folders_keep_the_mail(self):
        for folder in ("INBOX", "Sent-2", "Gesendet", "Archives/2026", "Trash-2", "TRASH", "Spam", "Drafts-Alt",
                       "INBOX/Entwurfsplanung"):
            with self.subTest(folder):
                self.assertNotEqual("ordner_ausgeschlossen", self.judge(draft(folder))[0])

    def test_a_copy_outside_the_drafts_keeps_the_mail(self):
        both = draft(places=(("imap.example.de", "DRAFTS"), ("imap.example.de", "Sent")))
        self.assertEqual((None, "vertrag"), self.judge(both))

    def test_incoming_mail_is_untouched(self):
        incoming = S.mail(SUBJECT, sender="service@versicherer.example")
        self.assertEqual((None, "vertrag"), self.judge(incoming))

    def test_drafts_are_no_companions_and_are_counted(self):
        sent = S.own(SUBJECT, to=INSURER, date="2026-12-07T09:30:00")
        reply = S.mail("AW: " + SUBJECT, sender="service@versicherer.example", date="2026-12-08T10:00:00")
        drafts = [draft(), draft(), draft("Entwürfe")]
        plan = S.plan([*drafts, sent, reply])
        [conversation] = plan.conversations
        self.assertEqual(sorted(conversation.mail_ids), sorted([sent.id, reply.id]))
        self.assertEqual(plan.counts.by_reason.get("ordner_ausgeschlossen"), 3)
        self.assertEqual(plan.counts.seeds, 2)


if __name__ == "__main__":
    unittest.main()
