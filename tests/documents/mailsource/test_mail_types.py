"""'dokumente mails' and the table of file types (FileTypes): a mail is read when one attachment is
wanted (not only PDFs), mails with only logos or signatures are not looked at, left-out attachments
of a read mail are listed with the table's reason, and every wanted type is staged as a file with
the extension of its content type. Invented mails and data only; no network."""
import datetime as dt
import io
import json
import zipfile
from unittest import mock

from documents.mailsource.mails_case import MailsCase
from papierkram.db.database import Database
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.intake.intake import Intake
from papierkram.documents.notfiled.not_filed_entry import NotFiledEntry
from papierkram.documents.notfiled.not_filed_list import NotFiledList
from papierkram.documents.notfiled.not_filed_reason import NotFiledReason

GEN = "Beispiel Versicherung <service@versicherung-beispiel.example>"
SHOP = "Beispiel Shop <rechnung@shop.beispiel.example>"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def xlsx_bytes(*rows: tuple[str, ...]) -> bytes:
    """a minimal real .xlsx with one sheet of inline strings"""
    cells = "".join(f'<row r="{n}">' + "".join(f'<c t="inlineStr"><is><t>{v}</t></is></c>' for v in row) + "</row>"
                    for n, row in enumerate(rows, 1))
    files = {
        "[Content_Types].xml": '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships'
        '+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override '
        'PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        'spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
        '2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet '
        'name="Abrechnung" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/'
        'package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/'
        f'spreadsheetml/2006/main"><sheetData>{cells}</sheetData></worksheet>',
    }
    return zip_bytes(files)


def zip_bytes(files: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class TypesCase(MailsCase):
    def setUp(self):
        super().setUp()
        self.xlsx = xlsx_bytes(("Leistung", "Betrag"), ("Strom Abschlag", "42,00"))
        self.zip = zip_bytes({"rechnung.pdf": self.pdf_bytes("z.pdf"), "skript.py": "print('erfunden')\n"})
        self.index(
            self.mail("t1@example.de", "Ihre Rechnung Strom", GEN, [self.attachment("Abrechnung", self.xlsx, XLSX)]),
            self.mail("t2@example.de", "Ihre Rechnung Gruss", GEN,
                      [self.attachment("logo.gif", b"GIF89a erfunden", "image/gif"),
                       self.attachment("smime.p7s", b"erfundene Signatur", "application/pkcs7-signature")]),
            self.mail("t3@example.de", "Ihre Rechnung Versand", SHOP,
                      [self.attachment("Rechnung_T.pdf", self.pdf_bytes("t.pdf")),
                       self.attachment("banner.gif", b"GIF89a erfunden", "image/gif"),
                       self.attachment("Terms_of_Service_de_de.html", b"<html>erfunden</html>", "text/html")]),
            self.mail("t4@example.de", "Ihre Rechnung Archiv", SHOP,
                      [self.attachment("pakete.zip", self.zip, "application/zip")]))

    def preview(self) -> dict:
        """the preview's JSON whatever its exit code (the intake's verdict on the new types is not
        the mail side's business here)"""
        _, out, err = self.mails("--dry-run", "--json")
        return json.loads(out)

    def listed(self) -> dict[str, tuple]:
        return {r[0]: tuple(r[1:]) for r in self.rows("SELECT name, kind, reason FROM document_not_filed")}


class SelectionByTypeTest(TypesCase):
    def test_a_mail_is_read_for_one_wanted_attachment_and_only_then(self):
        data = self.preview()
        mails = data["mails"]
        self.assertEqual((mails["mails_gefunden"], mails["mails_gelesen"]), (3, 3), "t2 has only a logo and a signature")
        self.assertEqual(mails["anhaenge_ausgelassen"], {"Grafik (Logo, Dekoration)": 1})
        self.assertEqual(data["beipack_ausgelassen"], [f"Terms_of_Service_de_de.html (Mail {self.mail_id('t3@example.de')})"])
        listed = self.listed()
        self.assertEqual(listed["banner.gif"], ("ausgelassen", "bild"))
        self.assertEqual(listed["Terms_of_Service_de_de.html"], ("ausgelassen", "beipack"))
        self.assertNotIn("logo.gif", listed, "a mail without a wanted attachment leaves no entry")
        self.assertNotIn("smime.p7s", listed)
        self.assert_no_staging()

    def test_preview_text_names_document_attachments(self):
        _, out, _ = self.mails("--dry-run")
        self.assertIn("Mails: finanzrelevante Mails - 3 mit Dokument-Anhang gefunden, 3 gelesen, 3 Anhänge ausgewählt.",
                      out)
        self.assertIn("Ausgelassen: 1 Grafik (Logo, Dekoration).", out)


class StagingByTypeTest(TypesCase):
    def test_every_wanted_type_is_staged_as_a_file(self):
        staged = []
        run = Intake.run

        def recording(intake, sources, *args, **kwargs):
            staged.extend((s.path.name, s.path.read_bytes(), s.provenance.anhang) for s in sources)
            return run(intake, sources, *args, **kwargs)
        with mock.patch.object(Intake, "run", autospec=True, side_effect=recording):
            self.mails("--dry-run")
        self.assertEqual(sorted((name, anhang) for name, _, anhang in staged),
                         [("Abrechnung.xlsx", "Abrechnung"), ("Rechnung_T.pdf", "Rechnung_T.pdf"),
                          ("pakete.zip", "pakete.zip")], "extension from the content type; provenance: the mail's name")
        self.assertEqual({name: data for name, data, _ in staged}["Abrechnung.xlsx"], self.xlsx)
        self.assertEqual({name: data for name, data, _ in staged}["pakete.zip"], self.zip)
        self.assert_no_staging()


class UnsupportedOnlyTest(MailsCase):
    """review M5: a mail whose only attachment is of a type nothing reads is looked at and its
    attachment listed ('dateityp' with the hint) - a possible paper never vanishes without a trace;
    so is a mail with only images not asked for, from the minimum size on ('bild', without reading it)"""
    def setUp(self):
        super().setUp()
        self.index(self.mail("u5@example.de", "Ihre Rechnung Outlook", GEN,
                             [self.attachment("winmail.dat", b"erfundenes TNEF", "application/ms-tnef")]),
                   self.mail("u6@example.de", "Ihre Rechnung Bilder", GEN,
                             [self.attachment("foto.png", MailsCase.image(40), "image/png"),
                              self.attachment("logo.png", MailsCase.image(5), "image/png")]))

    def test_listed_without_reading_also_images_not_asked_for_small_ones_stay_unlisted(self):
        for argv in (("--bilder", "--bild-min-kb", "100"), ("--ids", "u5")):
            with self.subTest(argv=argv):
                argv = tuple(str(self.mail_id("u5@example.de")) if a == "u5" else a for a in argv)
                data = self.mails_json("--dry-run", *argv)
                self.assertEqual((data["mails"]["mails_gefunden"], data["mails"]["mails_gelesen"]), (1, 0),
                                 "images all below the minimum size: the mail is not looked at")
                self.assertEqual(data["mails"]["anhaenge_ausgelassen"], {"anderer Typ": 1})
                [(name, kind, reason, text)] = self.rows("SELECT name, kind, reason, reason_text FROM document_not_filed")
                self.assertEqual((name, kind, reason), ("winmail.dat", "gescheitert", "dateityp"))
                self.assertIn("Anhänge als normale Dateien", text)
                self.assert_no_staging()
        data = self.mails_json("--dry-run")
        self.assertEqual((data["mails"]["mails_gefunden"], data["mails"]["mails_gelesen"]), (2, 0))
        self.assertEqual(data["mails"]["anhaenge_ausgelassen"], {"anderer Typ": 1, "Bild (nur mit --bilder)": 2})
        self.assertEqual(sorted(self.rows("SELECT name, kind, reason FROM document_not_filed")),
                         [("foto.png", "ausgelassen", "bild"), ("logo.png", "ausgelassen", "bild"),
                          ("winmail.dat", "gescheitert", "dateityp")], "the logo with the photo of its mail")
        self.assert_no_staging()


class ArchiveByTypeTest(TypesCase):
    def test_xlsx_and_zip_members_are_archived_with_their_mail(self):
        data = self.mails_json()
        domains = {d["domain"]: d for d in data["mails"]["absender_domains"]}
        self.assertEqual(domains["shop.beispiel.example"]["anhaenge"], 3, "Rechnung_T.pdf and the zip's two members")
        [origin] = self.sidecar(self.sha(self.xlsx)).header.herkunft
        self.assertEqual((origin.art, origin.message_id, origin.anhang), ("mail", "t1@example.de", "Abrechnung"))
        [member] = self.sidecar(self.sha(self.pdf_bytes("z.pdf"))).header.herkunft
        self.assertEqual((member.art, member.message_id, member.anhang),
                         ("mail", "t4@example.de", "pakete.zip!/rechnung.pdf"))
        listed = self.listed()
        self.assertEqual(listed["skript.py"], ("ausgelassen", "keine_unterlage"))
        self.assertEqual(self.rows("SELECT attachment FROM document_not_filed WHERE name = 'skript.py'"),
                         [("pakete.zip!/skript.py",)])
        self.assertNotIn("pakete.zip", listed, "an unpacked archive gets no entry of its own")
        self.assert_no_staging()


class StaleTypeEntriesTest(MailsCase):
    """entries an earlier rule wrote ('dateityp', text 'anderer Typ': the PDF-only filter before the table
    of file types) are refreshed by a run over the mails named with --ids: types read today are archived
    (their entries go), signatures, contact cards and GIFs become 'ausgelassen' - also in a mail whose
    attachments are all left out, which a search would no longer select"""
    def setUp(self):
        super().setUp()
        self.xlsx = xlsx_bytes(("Leistung", "Betrag"), ("Wartung", "17,00"))
        self.zip = zip_bytes({"rechnung.pdf": self.pdf_bytes("s.pdf"), "Rechnung.pdf.exe": b"MZ erfunden",
                              "hilfe.vbs": "' erfunden\n"})
        self.index(
            self.mail("s1@example.de", "Ihre Rechnung Wartung", GEN,
                      [self.attachment("Abrechnung.xlsx", self.xlsx, XLSX),
                       self.attachment("smime.p7s", b"erfundene Signatur", "application/pkcs7-signature")]),
            self.mail("s2@example.de", "Ihre Rechnung Gruss", GEN,
                      [self.attachment("logo.gif", b"GIF89a erfunden", "image/gif"),
                       self.attachment("karte.vcf", b"BEGIN:VCARD\r\nEND:VCARD\r\n", "text/vcard")]),
            self.mail("s3@example.de", "Ihre Rechnung Paket", SHOP,
                      [self.attachment("Rechnungen.zip", self.zip, "application/zip")]))
        self.ids = [str(self.mail_id(k)) for k in ("s1@example.de", "s2@example.de", "s3@example.de")]
        self._stale(("s1@example.de", "Abrechnung.xlsx"), ("s1@example.de", "smime.p7s"),
                    ("s2@example.de", "logo.gif"), ("s2@example.de", "karte.vcf"), ("s3@example.de", "Rechnungen.zip"))

    def _stale(self, *places: tuple[str, str]) -> None:
        """the rows as the PDF-only filter wrote them"""
        entries = [NotFiledEntry.of(Provenance.mail(datum=None, absender=GEN, betreff="", anhang=name, message_id=key),
                                    NotFiledReason.FILE_TYPE, "anderer Typ", name=name) for key, name in places]
        db = Database(self.data / "finanz.db")
        try:
            NotFiledList(db).record(entries, [], True, dt.date(2026, 11, 30))
        finally:
            db.close()

    def listed(self) -> dict[str, tuple]:
        return {r[0]: tuple(r[1:]) for r in self.rows("SELECT name, kind, reason FROM document_not_filed")}

    def test_preview_refreshes_the_left_out_and_a_run_archives_the_rest(self):
        data = self.mails_json("--dry-run", "--ids", *self.ids, code=0)
        self.assertEqual(data["mails"]["mails_gefunden"], 3, "a named mail is looked at even with only a logo")
        listed = self.listed()
        self.assertEqual(listed["smime.p7s"], ("ausgelassen", "keine_unterlage"))
        self.assertEqual(listed["logo.gif"], ("ausgelassen", "bild"))
        self.assertEqual(listed["karte.vcf"], ("ausgelassen", "keine_unterlage"))
        self.assertEqual(listed["Abrechnung.xlsx"], ("gescheitert", "dateityp"), "a preview never clears 'would be new'")
        self.assertEqual(self.api_names(), [])

        self.mails_json("--ids", *self.ids)
        listed = self.listed()
        for gone in ("Abrechnung.xlsx", "Rechnungen.zip", "rechnung.pdf"):
            self.assertNotIn(gone, listed)
        self.assertEqual(listed["Rechnung.pdf.exe"], ("ausgelassen", "keine_unterlage"))
        self.assertEqual(listed["hilfe.vbs"], ("ausgelassen", "keine_unterlage"))
        self.assertIn("ausführbare Datei", self.rows("SELECT reason_text FROM document_not_filed WHERE name = 'hilfe.vbs'")[0][0])
        self.assertEqual(self.rows("SELECT count(*) FROM document_not_filed WHERE kind = 'gescheitert'"), [(0,)])
        self.assertEqual(sorted(self.api_names()), ["Abrechnung.xlsx", "rechnung.pdf"])
        self.sidecar(self.sha(self.xlsx))
        self.assert_no_staging()

    def test_a_search_still_skips_a_mail_with_only_left_out_attachments(self):
        data = self.mails_json("--dry-run")
        self.assertEqual(data["mails"]["mails_gefunden"], 2)
        self.assertEqual(self.listed()["logo.gif"], ("gescheitert", "dateityp"), "only --ids refreshes it")
