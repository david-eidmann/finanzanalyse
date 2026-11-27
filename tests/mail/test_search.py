import unittest

from finanzanalyse.mail.mail_error import MailError
from finanzanalyse.mail.mail_search import MailSearch
from finanzanalyse.mail.search_query import SearchQuery
from mail.indexed_mail_case import IndexedMailCase

M1, M2, M3, M4, M5 = ("Beitragsanpassung Kfz DA-X 1818", "Urlaubsplanung", "Your weekly digest",
                      "Antwort an Hausverwaltung", "Jahresabrechnung Strom 2026")


class MailSearchTest(IndexedMailCase):
    def setUp(self):
        super().setUp()
        self.run_index()
        self.search = MailSearch(self.open_index())

    def subjects(self, **kw) -> list[str]:
        return [h.subject for h in self.search.search(SearchQuery(**kw))]

    def test_everything_newest_first(self):
        self.assertEqual(self.subjects(), [M1, M5, M4, M2, M3])
        self.assertEqual(self.subjects(limit=2), [M1, M5])

    def test_full_text(self):
        self.assertEqual(self.subjects(text="Italien"), [M2])
        self.assertEqual(self.subjects(text="sommer italien"), [M2], "all words must occur")
        self.assertEqual(self.subjects(text="Sommer Spanien"), [])
        self.assertEqual(self.subjects(text="Beitrag*"), [M1], "trailing * = prefix")
        self.assertEqual(self.subjects(text="Beitragsrechnung_2027"), [M1], "attachment names are searched")
        self.assertEqual(self.subjects(text="DA-X"), [M1], "hyphen must not break the FTS expression")

    def test_fts_phrase(self):
        self.assertEqual(self.subjects(fts='"DA-X 1818"'), [M1])
        self.assertEqual(self.subjects(fts='"DA-X 9999"'), [])
        self.assertEqual(self.subjects(fts='Italien OR "DA-X 1818"'), [M1, M2])

    def test_bad_fts_and_bad_input_raise_mail_error(self):
        with self.assertRaises(MailError):
            self.search.search(SearchQuery(fts='"unclosed'))
        with self.assertRaises(MailError):
            self.search.search(SearchQuery(text="  "))
        with self.assertRaises(MailError):
            self.search.search(SearchQuery(since="26.11.2026"))

    def test_sender_and_subject(self):
        self.assertEqual(self.subjects(sender="generali"), [M1])
        self.assertEqual(self.subjects(sender="Stadtwerke Beispiel"), [M5])
        self.assertEqual(self.subjects(sender="noreply@github.com"), [M3])
        self.assertEqual(self.subjects(subject="urlaub"), [M2])
        self.assertEqual(self.subjects(subject="gibt es nicht"), [])

    def test_date_range_is_inclusive(self):
        self.assertEqual(self.subjects(since="2026-11-01"), [M1, M5, M4])
        self.assertEqual(self.subjects(until="2026-10-15"), [M2, M3])
        self.assertEqual(self.subjects(since="2026-10-15", until="2026-11-01"), [M4, M2])
        self.assertEqual(self.subjects(since="2027-01-01"), [])

    def test_account_and_folder(self):
        self.assertEqual(len(self.subjects(account="example.de")), 5)
        self.assertEqual(self.subjects(account="web.de"), [])
        self.assertEqual(self.subjects(folder="Rechnungen"), [M5])
        self.assertEqual(self.subjects(folder="Sent"), [M4, M2])

    def test_attachments(self):
        self.assertEqual(self.subjects(has_attachment=True), [M1, M5])
        self.assertEqual(self.subjects(attachment_type="pdf"), [M1, M5])
        self.assertEqual(self.subjects(attachment_type=".PDF"), [M1, M5])
        self.assertEqual(self.subjects(attachment_type="docx"), [])

    def test_finance_filters(self):
        finance = self.subjects(finance=True)
        self.assertIn(M1, finance)
        self.assertNotIn(M2, finance)
        self.assertNotIn(M3, finance)
        self.assertEqual(self.subjects(finance_class="versicherung"), [M1])
        self.assertEqual(self.subjects(finance_level="hoch", finance_class="versicherung"), [M1])
        self.assertEqual(self.subjects(finance_class="gibtsnicht"), [])

    def test_hit_details(self):
        hit = self.search.search(SearchQuery(text="DA-X"), with_attachments=True)[0]
        self.assertEqual((hit.from_addr, hit.account, hit.folder), ("service@generali.de", "imap.example.de", "INBOX"))
        self.assertEqual(hit.message_id, "gen1@example.de")
        self.assertEqual(hit.finance_class, "versicherung")
        self.assertEqual([(a["filename"], a["content_type"]) for a in hit.attachments],
                         [("Beitragsrechnung_2027.pdf", "application/pdf")])
        self.assertEqual(self.search.hit(hit.id).to_dict(), hit.to_dict())
        with self.assertRaises(MailError):
            self.search.hit(9999)


if __name__ == "__main__":
    unittest.main()
