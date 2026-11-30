"""'Nicht aufgenommen' on a real server: what a run wrote to the list (NotFiledList.record) comes back with
place, reason, paid amount and the one certain hint; what is in the archive is not shown; the nav badge counts
failed sources only; a database without the list says so instead of failing. Invented data only."""
import datetime as dt
import json
import sqlite3
import unittest

from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.notfiled.not_filed_entry import NotFiledEntry
from finanzanalyse.documents.notfiled.not_filed_list import NotFiledList
from finanzanalyse.documents.notfiled.not_filed_reason import NotFiledReason
from finanzanalyse.documents.notfiled.paid_failures import PaidFailures
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage
from finanzanalyse.ui.not_filed_sources import NotFiledSources
from ui.ui_case import TODAY, UiCase

SHEET_SHA = "a" * 64


class NotFiledRouteTest(UiCase):
    def json(self, path: str):
        status, _, body = self.request(path)
        self.assertEqual(status, 200, body[:300])
        return json.loads(body.decode("utf-8"))

    def record(self, entries):
        NotFiledList(self.ctx.database).record(entries, [], real_run=True, today=TODAY)

    def test_the_list_comes_back_without_what_is_archived(self):
        archived = self.put(b"erfunden, liegt schon im Archiv", name="Brief.pdf")
        self.index().refresh()
        mail = Provenance.mail(datum=dt.date(2026, 11, 2), absender="Beispiel <info@example.invalid>",
                               betreff="Unterlagen <b>", anhang="tabelle.xlsx", message_id="erfunden-1@example.invalid",
                               mail_id=3)
        sheet = NotFiledEntry.of(mail, NotFiledReason.API_FAILURE, "Antwort abgeschnitten", sha256=SHEET_SHA,
                                 size_bytes=2048)
        locked = NotFiledEntry.of(Provenance(Provenance.FILE, pfad=str(self.tmp / "Ablage" / "geheim.pdf")),
                                  NotFiledReason.PASSWORD, "PDF mit Passwort")
        photo = NotFiledEntry.of(Provenance.mail(datum=mail.datum, absender=mail.absender, betreff=mail.betreff,
                                                 anhang="foto.jpg", message_id=mail.message_id, mail_id=3),
                                 NotFiledReason.IMAGE, "Bild (nur mit --bilder)", size_bytes=900)
        got_in = NotFiledEntry.of(Provenance(Provenance.INBOX, pfad="Brief.pdf"), NotFiledReason.NOT_TRIED,
                                  "Budget erreicht", sha256=archived.sha256)
        PaidFailures(self.ctx.database).record(SHEET_SHA, "abgeschnitten", "abgeschnitten", 64000,
                                               TranscriptionUsage("claude-sonnet-5-5", 30000, 2000), TODAY)
        self.record([sheet, locked, photo, got_in])
        self.start_server()

        q = self.json("/api/nicht_aufgenommen")["quellen"]
        self.assertTrue(q["verfuegbar"])
        self.assertEqual(q["anzahl"], {"gescheitert": {"api_fehler": 1, "passwort": 1}, "ausgelassen": {"bild": 1}})
        by_name = {e["name"]: e for e in q["eintraege"]}
        self.assertEqual(set(by_name), {"tabelle.xlsx", "geheim.pdf", "foto.jpg"}, "the archived file is not shown")
        e = by_name["tabelle.xlsx"]
        self.assertEqual((e["art"], e["grund"], e["grund_text"], e["text"]),
                         ("gescheitert", "api_fehler", NotFiledReason.API_FAILURE.label, "Antwort abgeschnitten"))
        self.assertEqual((e["id_kurz"], e["typ"], e["groesse"], e["versuche"], e["bezahlt_aufrufe"]),
                         ("aaaaaaaa", ".xlsx", 2048, 1, 1))
        self.assertTrue(e["bezahlt_usd"] and e["bezahlt_text"].endswith("USD"))
        self.assertEqual(e["herkunft"]["anhang"], "tabelle.xlsx")
        self.assertEqual(e["fundort"], mail.line())
        self.assertIn("--nochmal", e["hilfe"])
        self.assertIn("inbox/dokumente", by_name["geheim.pdf"]["hilfe"])
        self.assertIsNone(by_name["foto.jpg"]["hilfe"])
        self.assertIsNone(by_name["geheim.pdf"]["bezahlt_text"])
        self.assertEqual([r["grund"] for r in q["gruende"]], NotFiledReason.codes())
        self.assertEqual(self.json("/api/app")["nicht_aufgenommen"], {"gescheitert": 2}, "left-out ones do not count")

    def test_a_database_without_the_list_says_what_to_do(self):
        self.ctx.close()
        with sqlite3.connect(self.ctx.data_dir.db_path) as db:      # an older, not yet migrated database
            db.execute("DROP TABLE document_not_filed")
        db.close()
        self.start_server()
        q = self.json("/api/nicht_aufgenommen")["quellen"]
        self.assertEqual((q["verfuegbar"], q["eintraege"], q["hinweis"]), (False, [], NotFiledSources.MISSING))
        self.assertIsNone(self.json("/api/app")["nicht_aufgenommen"]["gescheitert"])


if __name__ == "__main__":
    unittest.main()
