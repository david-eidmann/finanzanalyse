"""'papierkram dokumente ausschliessen': an entry of the list 'nicht aufgenommen' Gunnar never wants -
preview first, --ja only with a reason, the exclusion record daten/dokumente/ausgeschlossen.toml, every
intake path leaves the source out without opening it ('ausgeschlossen', ausgelassen), the way back.
Invented mails, files and data only; fake transcriber, temp data dir."""
import datetime as dt
import io
import json
import zipfile

from documents.mailsource.mails_case import MailsCase
from papierkram.backup.mirrored_tree import MirroredTree
from papierkram.core.data_dir import DataDir
from papierkram.db.database import Database
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.notfiled.exclusion_record import ExclusionRecord
from papierkram.documents.notfiled.not_filed_entry import NotFiledEntry
from papierkram.documents.notfiled.not_filed_key import NotFiledKey
from papierkram.documents.notfiled.not_filed_list import NotFiledList
from papierkram.documents.notfiled.not_filed_reason import NotFiledReason

SENDER = "Beispiel Paketdienst <versand@paket-beispiel.example>"


def zip_bytes(files: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class ExclusionCase(MailsCase):
    def ok(self, *argv) -> str:
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, out + err)
        return out + err

    def listed(self) -> dict[str, tuple]:
        return {r[0]: tuple(r[1:]) for r in self.rows("SELECT name, kind, reason FROM document_not_filed")}

    def handle(self, name: str) -> str:
        _, out, err = self.cli("dokumente", "nicht-aufgenommen", "--json")
        [entry] = [e for e in json.loads(out)["eintraege"] if e["name"] == name]
        self.assertEqual(entry["eintrag"], NotFiledKey.handle(entry["schluessel"]))
        return entry["eintrag"][:8]

    @property
    def record(self) -> ExclusionRecord:
        return ExclusionRecord(DataDir(self.data))


class MailAttachmentExclusionTest(ExclusionCase):
    """two phishing mails with a ZIP attachment, listed as 'dateityp' by an earlier rule (as on Gunnar's
    list); one of them has a real invoice as well, so that mail is read"""
    def setUp(self):
        super().setUp()
        self.zip = zip_bytes({"rechnung.pdf": self.pdf_bytes("phish.pdf", "Erfundene Paketrechnung")})
        self.invoice = self.pdf_bytes("echt.pdf", "Erfundene echte Rechnung")
        self.index(self.mail("p1@example.de", "Ihre Rechnung Paket", SENDER,
                             [self.attachment("Sendung.zip", self.zip, "application/zip")]),
                   self.mail("p2@example.de", "Ihre Rechnung Lieferung", SENDER,
                             [self.attachment("Lieferung.zip", self.zip, "application/zip"),
                              self.attachment("Rechnung.pdf", self.invoice)]))
        self.ids = [str(self.mail_id(k)) for k in ("p1@example.de", "p2@example.de")]
        entries = [NotFiledEntry.of(Provenance.mail(datum=None, absender=SENDER, betreff="", anhang=name,
                                                    message_id=key), NotFiledReason.FILE_TYPE, "anderer Typ", name=name)
                   for key, name in (("p1@example.de", "Sendung.zip"), ("p2@example.de", "Lieferung.zip"))]
        db = Database(self.data / "finanz.db")
        try:
            NotFiledList(db).record(entries, [], True, dt.date(2026, 11, 30))
        finally:
            db.close()

    def test_preview_changes_nothing_and_ja_needs_a_reason(self):
        first, second = self.handle("Sendung.zip"), self.handle("Lieferung.zip")
        out = self.ok("dokumente", "ausschliessen", first, second)
        self.assertIn("Sendung.zip", out)
        self.assertIn("Lieferung.zip", out)
        self.assertIn("Dateityp wird hier nicht gelesen", out, "the current reason is shown")
        self.assertIn("nichts geändert", out)
        self.assertFalse(self.record.path.exists())
        self.assertEqual(self.listed()["Sendung.zip"], ("gescheitert", "dateityp"))

        code, out, err = self.cli("dokumente", "ausschliessen", first, "--ja")
        self.assertNotEqual(code, 0)
        self.assertIn("ohne Grund", out + err)
        self.assertFalse(self.record.path.exists())
        self.assertEqual(self.listed()["Sendung.zip"], ("gescheitert", "dateityp"))

    def test_unknown_entry_is_an_error_naming_it(self):
        code, out, err = self.cli("dokumente", "ausschliessen", self.handle("Sendung.zip"), "deadbeef00",
                                  "--ja", "--grund", "Phishing")
        self.assertNotEqual(code, 0)
        self.assertIn("deadbeef00", out + err)
        self.assertFalse(self.record.path.exists(), "nothing excluded when one entry is unknown")

    def test_excluded_attachments_stay_out_and_the_way_back_works(self):
        first, second = self.handle("Sendung.zip"), self.handle("Lieferung.zip")
        self.ok("dokumente", "ausschliessen", first, second, "--ja", "--grund", "Phishing, keine Unterlage")
        self.assertEqual(self.listed()["Sendung.zip"], ("ausgelassen", "ausgeschlossen"))
        [text] = self.rows("SELECT reason_text FROM document_not_filed WHERE name = 'Sendung.zip'")[0]
        self.assertIn("von Gunnar ausgeschlossen am", text)
        self.assertIn("Phishing, keine Unterlage", text)
        self.assertEqual(len(self.record.entries()), 2)
        self.assertEqual(self.store_files(), [ExclusionRecord.FILE_NAME], "the record lives in the archive folder")
        [tree] = [t for t in MirroredTree.for_data_dir(DataDir(self.data)) if t.name == "dokumente"]
        self.assertIn(ExclusionRecord.FILE_NAME, tree.files(), "backed up with the archive")

        data = self.mails_json("--ids", *self.ids)
        self.assertEqual(data["mails"]["anhaenge_ausgelassen"].get("von Gunnar ausgeschlossen"), 2)
        self.assertEqual(data["mails"]["mails_gelesen"], 1, "the mail with only the excluded zip is not read")
        self.assertEqual(self.api_names(), ["Rechnung.pdf"], "the zip is never unpacked, the invoice is taken")
        listed = self.listed()
        self.assertEqual(listed["Sendung.zip"], ("ausgelassen", "ausgeschlossen"))
        self.assertEqual(listed["Lieferung.zip"], ("ausgelassen", "ausgeschlossen"))
        self.assertNotIn("rechnung.pdf", listed)
        self.assertEqual(self.rows("SELECT count(*) FROM document_not_filed WHERE kind = 'gescheitert'"), [(0,)])
        self.assert_no_staging()
        self.assertIn("Phishing", self.ok("dokumente", "ausschliessen", "--liste"))

        self.ok("dokumente", "ausschliessen", "--wiederzulassen", first)
        self.assertEqual(self.listed()["Sendung.zip"], ("gescheitert", "dateityp"), "the old reason is back")
        self.assertEqual(len([e for e in self.record.entries() if e.blocks]), 1)
        self.assertIn("wieder zugelassen", self.ok("dokumente", "ausschliessen", "--liste"))
        self.mails_json("--ids", self.ids[0])
        self.assertIn("rechnung.pdf", self.api_names(), "after the way back the zip is unpacked and taken")
        self.assertNotIn("Sendung.zip", self.listed())


class FileExclusionTest(ExclusionCase):
    def test_drop_zone_file_its_copies_and_zip_members_stay_out(self):
        rtf = "{\\rtf1 Erfundene Notiz}"
        source = self.drop("notiz.rtf", rtf)
        self.drop("pack.zip", zip_bytes({"innen.rtf": "{\\rtf1 Andere erfundene Notiz}"}))
        self.cli("dokumente", "intake")
        listed = self.listed()
        self.assertEqual(listed["notiz.rtf"], ("gescheitert", "dateityp"))
        self.assertEqual(listed["innen.rtf"], ("gescheitert", "dateityp"))
        self.ok("dokumente", "ausschliessen", self.handle("notiz.rtf"), self.handle("innen.rtf"), "--ja",
                "--grund", "keine Unterlage")

        copy = self.drop("kopie.rtf", rtf)
        out = self.ok("dokumente", "intake", "--nochmal")
        self.assertIn("von Gunnar ausgeschlossen", out)
        listed = self.listed()
        for name in ("notiz.rtf", "kopie.rtf", "innen.rtf"):
            self.assertEqual(listed[name], ("ausgelassen", "ausgeschlossen"), name)
        self.assertTrue(source.exists() and copy.exists(), "excluded sources stay where they are")
        self.assertEqual(self.rows("SELECT count(*) FROM document_not_filed WHERE kind = 'gescheitert'"), [(0,)])

    def test_an_unreadable_record_stops_the_run(self):
        self.drop("brief.txt", "Erfundener Brief.\n")
        self.put(self.data / "dokumente" / ExclusionRecord.FILE_NAME, "version = [kaputt")
        code, out, err = self.cli("dokumente", "intake")
        self.assertNotEqual(code, 0)
        self.assertIn("nicht lesbar", out + err)
        self.assertEqual(self.indexed(), [])
