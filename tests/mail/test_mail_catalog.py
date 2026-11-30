"""MailCatalog: the whole index as entries with their live places in one query."""
from finanzanalyse.mail.mail_catalog import MailCatalog
from finanzanalyse.mail.mail_error import MailError
from mail.indexed_mail_case import IndexedMailCase
from mail.mail_fixtures import make_message


class MailCatalogTest(IndexedMailCase):
    def test_entries_and_places(self):
        self.profile.append(self.profile.inbox, make_message("gone6@example.de", "Alte Rechnung", status="0009"))
        self.run_index()
        index = self.open_index()
        catalog = MailCatalog(index)
        entries = {e.message_key: e for e in catalog.entries()}
        self.assertEqual(6, len(entries))
        account = "imap.example.de"
        self.assertEqual(((account, "INBOX"), (account, "Sent")), entries["plain2@example.de"].places)
        self.assertEqual(((account, "INBOX/Rechnungen"),), entries["re5@example.de"].places)
        sent = entries["sent4@example.de"]
        self.assertEqual(("gunnar@example.de", "hv@example.com", "Antwort an Hausverwaltung", False),
                         (sent.from_addr, sent.to_addrs, sent.subject, sent.deleted))
        gone = entries["gone6@example.de"]
        self.assertEqual(((), True), (gone.places, gone.deleted))
        self.assertEqual(1, entries["gen1@example.de"].attachment_count)
        self.assertEqual(gone, catalog.entry(gone.id))
        with self.assertRaises(MailError):
            catalog.entry(99999)
