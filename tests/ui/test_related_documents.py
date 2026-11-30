"""'Gehört zusammen': two documents of one mail name each other in the document JSON; the page shows the list and
keeps the line breaks of the mail conversation transcript."""
import datetime as dt
import json

from finanzanalyse.documents.archive.provenance import Provenance
from ui.data_case import DataCase
from ui.test_page import real_page


class RelatedDocumentsTest(DataCase):
    def setUp(self):
        super().setUp()
        self.build()
        self.conversation = self.put(
            b"mailtext erfunden", slug="schriftwechsel", name="Schriftwechsel.mailtext", datum=dt.date(2025, 3, 11),
            eingang=dt.date(2025, 3, 12), absender="shop@gaertnerbedarf.example", titel="Schriftwechsel Pflanzen",
            herkunft=(Provenance.mail(datum=dt.date(2025, 3, 11), absender="shop@gaertnerbedarf.example",
                                      betreff="Ihre Rechnung", anhang="", message_id="m1@example"),),
            text="## Mail 1 von 1 - 11.03.2025 09:30\n\nVon: a\nAn: b")
        self.index().refresh()
        self.start_server()

    def related(self, sha):
        _, data = self.get(f"/api/dokument/{sha}")
        return [r["id"] for r in data["zugehoerig"]]

    def test_both_directions_in_the_document_json(self):
        self.assertEqual(self.related(self.plants.sha256), [self.conversation.sha256])
        self.assertEqual(self.related(self.conversation.sha256), [self.plants.sha256])
        self.assertEqual(self.related(self.strom.sha256), [])

    def test_row_shape_equals_the_fassungen_rows(self):
        _, data = self.get(f"/api/dokument/{self.strom.sha256}")
        _, mail = self.get(f"/api/dokument/{self.plants.sha256}")
        self.assertEqual(set(mail["zugehoerig"][0]), set(data["papier"]["fassungen"][0]))
        self.assertEqual(self.get(f"/api/dokument/{self.conversation.sha256}")[1]["dokument"]["endung"], "mailtext")

    def test_page_shows_the_list_and_keeps_mail_line_breaks_only_for_mailtext(self):
        page = real_page()
        self.assertIn("Gehört zusammen (dieselbe Mail)", page)
        self.assertIn("data.zugehoerig", page)
        self.assertIn("d.endung === 'mailtext'", page)
        self.assertIn(".mail-lines .transcript p { white-space: pre-line; }", page)
