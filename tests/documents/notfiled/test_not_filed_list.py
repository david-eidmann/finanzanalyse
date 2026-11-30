"""Lost documents: the list 'nicht aufgenommen' keeps every source a run did not archive (first seen
kept, tries only for real runs), forgets what the run saw archived, never shows a file whose content or
place is in the archive, and the command reaches every entry by name. Invented data only."""
import datetime as dt
import json

from documents.intake.intake_case import IntakeCase
from papierkram.db.database import Database
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.notfiled.not_filed_entry import NotFiledEntry
from papierkram.documents.notfiled.not_filed_list import NotFiledList
from papierkram.documents.notfiled.not_filed_listing import NotFiledListing
from papierkram.documents.notfiled.not_filed_reason import NotFiledReason
from papierkram.documents.notfiled.not_filed_table_error import NotFiledTableError
from papierkram.documents.notfiled.paid_failures import PaidFailures
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage

D1, D2, D3 = dt.date(2026, 11, 1), dt.date(2026, 11, 2), dt.date(2026, 11, 3)


class NotFiledListTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.data / "finanz.db")
        self.addCleanup(self.db.close)
        self.writer, self.listing = NotFiledList(self.db), NotFiledListing(self.db)
        self.xlsx = self.put(self.outside / "konten.xlsx", b"erfundene Tabelle")
        self.sheet = NotFiledEntry.of_path(Provenance.file(self.xlsx), self.xlsx, NotFiledReason.FILE_TYPE,
                                           "Dateityp '.xlsx' wird nicht transkribiert", sha256=self.sha(self.xlsx))
        self.photo = NotFiledEntry.of(
            Provenance.mail(datum=D1, absender="Beispiel <info@example.invalid>", betreff="Fotos", anhang="foto.jpg",
                            message_id="erfunden-1@example.invalid", mail_id=7),
            NotFiledReason.IMAGE, "Bild (nur mit --bilder)", size_bytes=1234)
        venv = self.outside / ".venv"
        venv.mkdir()
        self.folder = NotFiledEntry.folder(venv, NotFiledReason.FOLDER_PATTERN, "Ordner .venv ausgeschlossen: 12 Dateien")

    def by_key(self) -> dict:
        return {e.source_key: e for e in self.listing.entries()}

    def test_record_keeps_first_seen_counts_real_runs_and_forgets_archived_places(self):
        self.writer.record([self.sheet, self.photo, self.folder], [], real_run=False, today=D1)
        self.assertEqual({e.tries for e in self.by_key().values()}, {0}, "a preview is no try")
        self.writer.record([self.sheet, self.sheet], [], real_run=True, today=D2)
        sheet = self.by_key()[self.sheet.source_key]
        self.assertEqual((sheet.first_seen, sheet.last_seen, sheet.tries), (D1, D2, 1))
        self.assertEqual((sheet.size_bytes, sheet.file_type, sheet.provenance), (17, ".xlsx", self.sheet.provenance))
        self.writer.record([], [self.photo.source_key], real_run=True, today=D3)
        self.assertEqual(set(self.by_key()), {self.sheet.source_key, self.folder.source_key})
        self.assertEqual([e.name for e in self.listing.entries(kind="ausgelassen")], [".venv"])
        self.assertEqual([e.name for e in self.listing.entries(reason="dateityp", origin="datei")], ["konten.xlsx"])
        self.assertEqual(self.listing.entries(origin="mail"), [])
        self.assertEqual(self.listing.counts(), {"gescheitert": {"dateityp": 1}, "ausgelassen": {"ordnermuster": 1}})

    def test_what_got_into_the_archive_by_another_way_is_never_shown(self):
        letter = self.put(self.outside / "brief.txt", "Erfundener Brief.\n")
        same_content = NotFiledEntry.of(Provenance.inbox(letter), NotFiledReason.NOT_TRIED, "Budget",
                                        name="kopie.txt", sha256=self.sha(letter))
        same_place = NotFiledEntry.of(Provenance.file(letter), NotFiledReason.ERROR, "Dateifehler")   # not read
        self.writer.record([same_content, same_place, self.sheet], [], real_run=True, today=D1)
        self.run_ok("dokumente", "intake", str(letter))
        self.assertEqual(set(self.by_key()), {self.sheet.source_key})
        # the run's own write at its end: its place archived (archived_keys), the content row by its sha256
        keys = {r[0] for r in self.rows("SELECT source_key FROM document_not_filed")}
        self.assertEqual(keys, {self.sheet.source_key})

    def test_a_same_named_attachment_of_the_mail_stays_visible_whichever_of_them_got_in(self):
        letter = self.put(self.outside / "brief.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake", str(letter))
        sha, size = self.db.query_one("SELECT sha256, size_bytes FROM document")
        with self.db.transaction():         # the archived document came from two mails as 'bild.png'
            self.db.execute("UPDATE document_origin SET kind = 'mail', message_key = 'm-1@example.invalid', "
                            "attachment = 'bild.png', path = '', mail_id = 7 WHERE sha256 = ?", (sha,))
            self.db.execute("INSERT INTO document_origin (sha256, position, kind, attachment, message_key, mail_id) "
                            "VALUES (?, 2, 'mail', 'bild.png', 'm-2@example.invalid', 8)", (sha,))

        def image(message_id: str, mail_id: int, index: int, size_bytes: int) -> NotFiledEntry:
            place = Provenance.mail(datum=D1, absender="a@example.invalid", betreff="Erfunden", anhang="bild.png",
                                    message_id=message_id, mail_id=mail_id)
            return NotFiledEntry.of(place, NotFiledReason.IMAGE, "kleines Bild", name="bild.png",
                                    size_bytes=size_bytes, same_name_index=index)
        got_in = image("m-1@example.invalid", 7, 1, size)          # the first one is the archived one
        second = image("m-1@example.invalid", 7, 2, size)          # ... the second was left out (same size!)
        first = image("m-2@example.invalid", 8, 1, 900)            # mirror: the first left out, the second got in
        self.writer.record([got_in, second, first], [], real_run=True, today=D2)
        self.assertEqual(set(self.by_key()), {second.source_key, first.source_key})

    def test_an_unread_file_at_an_archived_place_is_hidden_only_when_it_is_surely_that_one(self):
        letter = self.put(self.outside / "export.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake", str(letter))
        size = self.db.query_one("SELECT size_bytes FROM document")[0]
        place = Provenance.file(letter)         # later another content lay there and was left out unread

        def row(size_bytes: int | None, index: int = 1) -> NotFiledEntry:
            return NotFiledEntry.of(place, NotFiledReason.FOLDER_PATTERN, "ausgelassen", size_bytes=size_bytes,
                                    same_name_index=index)
        other, namesake = row(size + 5), row(size, 2)       # other size; a same-named ZIP member ('#2')
        self.writer.record([other, namesake], [], real_run=True, today=D2)
        self.assertEqual(set(self.by_key()), {other.source_key, namesake.source_key})
        self.writer.record([row(None)], [], real_run=True, today=D2)       # size unknown: never hidden by place
        self.assertEqual(set(self.by_key()), {other.source_key, namesake.source_key})
        self.writer.record([row(size)], [], real_run=True, today=D2)       # surely the archived one
        self.assertEqual(set(self.by_key()), {namesake.source_key})

    def test_the_command_names_every_entry_with_reason_place_and_cost(self):
        PaidFailures(self.db).record(self.sheet.sha256, "abgelehnt", "abgelehnt",
                                     64000, TranscriptionUsage("claude-sonnet-5-5", 30000, 2000), D1)
        self.writer.record([self.sheet, self.photo, self.folder], [], real_run=True, today=D1)
        out = self.run_ok("dokumente", "nicht-aufgenommen")
        self.assertIn("1 gescheitert, 2 ausgelassen", out)
        self.assertIn("(--grund dateityp)", out)
        self.assertIn("konten.xlsx - Dateityp wird hier nicht gelesen", out)
        self.assertIn(f"Datei {self.xlsx}", out)
        self.assertIn("bezahlt: 1 Aufruf,", out)
        self.assertIn("foto.jpg", out)
        self.assertIn(".venv (ordner)", out)
        data = json.loads(self.run_ok("dokumente", "nicht-aufgenommen", "--art", "ausgelassen", "--quelle", "mail",
                                      "--json"))
        self.assertEqual([e["name"] for e in data["eintraege"]], ["foto.jpg"])
        entry = data["eintraege"][0]
        self.assertEqual((entry["grund"], entry["art"], entry["groesse"], entry["herkunft"]["message_id"]),
                         ("bild", "ausgelassen", 1234, "erfunden-1@example.invalid"))
        out = self.run_ok("dokumente", "nicht-aufgenommen", "--grund", "passwort")
        self.assertIn("steht für diese Auswahl nichts", out)

    def test_a_database_without_the_table_says_so(self):
        self.db.execute("DROP TABLE document_not_filed")
        with self.assertRaises(NotFiledTableError):
            self.listing.entries()


if __name__ == "__main__":
    import unittest
    unittest.main()
