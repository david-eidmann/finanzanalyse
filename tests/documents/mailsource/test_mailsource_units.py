"""The small rules of 'dokumente mails': which attachment is wanted, which sender is excluded, the
selection's own checks and the staging folder. Invented data only."""
import unittest
from pathlib import Path

from papierkram.core.data_dir import DataDir
from papierkram.documents.intake.source_rules import SourceRules
from papierkram.documents.mailsource.attachment_filter import AttachmentFilter
from papierkram.documents.mailsource.mail_selection import MailSelection
from papierkram.documents.mailsource.mail_source_error import MailSourceError
from papierkram.documents.mailsource.mail_staging import MailStaging
from papierkram.documents.mailsource.sender_exclusion import SenderExclusion
from support.foreign_process import ForeignProcess
from support.scratch_dirs import TempDirTestCase

REPO = Path(__file__).resolve().parents[3]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class AttachmentFilterTest(unittest.TestCase):
    def test_reasons(self):
        f = AttachmentFilter()
        self.assertIsNone(f.reason("Rechnung.PDF", "application/octet-stream", 10))
        self.assertIsNone(f.reason("Rechnung", "application/pdf; name=x", 10))
        self.assertEqual(f.reason("a.png", "image/png", 99_000), AttachmentFilter.IMAGE_NOT_ASKED)
        images = AttachmentFilter(images=True, image_min_kb=30)
        self.assertEqual(images.reason("a.jpg", "image/jpeg", 29_999), AttachmentFilter.SMALL_IMAGE)
        self.assertIsNone(images.reason("a.jpg", "image/jpeg", 30_000))
        self.assertIsNone(images.reason("", "image/jpeg", 30_000))
        with self.assertRaises(MailSourceError):
            AttachmentFilter(image_min_kb=-1)

    def test_every_category_of_the_type_table(self):
        """documents and archives wanted (also by content type alone), left-out types with the
        table's reason, unreadable types as 'dateityp' with the table's hint"""
        f = AttachmentFilter()
        for name, ctype in (("a.docx", "application/msword"), ("Abrechnung.xlsx", XLSX), ("Abrechnung", XLSX),
                            ("alt.xls", "application/octet-stream"), ("termin.ics", "text/calendar"),
                            ("notiz.txt", "text/plain"), ("pakete.zip", "application/zip"),
                            ("", "application/x-zip-compressed")):
            with self.subTest(name=name):
                self.assertIsNone(f.reason(name, ctype, 10))
        for name, ctype, group, code in (
                ("logo.gif", "image/gif", AttachmentFilter.DECORATION, "bild"),
                ("smime.p7s", "application/pkcs7-signature", AttachmentFilter.NOT_PAPERWORK, "keine_unterlage"),
                ("kontakt.vcf", "text/vcard", AttachmentFilter.NOT_PAPERWORK, "keine_unterlage"),
                ("scan.tiff", "image/tiff", AttachmentFilter.OTHER_TYPE, "dateityp"),
                ("Rechnung", "application/octet-stream", AttachmentFilter.OTHER_TYPE, "dateityp")):
            with self.subTest(name=name):
                self.assertEqual(f.reason(name, ctype, 10), group)
                reason, text = f.not_filed(name, ctype, group)
                self.assertEqual(reason.code, code)
                self.assertTrue(text.startswith(f"{name}: "), text)
        self.assertIn("als PDF, JPG oder PNG speichern", f.not_filed("scan.tiff", "image/tiff", "anderer Typ")[1])
        self.assertEqual(f.not_filed("a.png", "image/png", AttachmentFilter.SMALL_IMAGE)[1], "kleines Bild")

    def test_boilerplate_for_every_wanted_type(self):
        f = AttachmentFilter(boilerplate=SourceRules.from_file(REPO / "regeln" / SourceRules.FILE_NAME).boilerplate)
        self.assertEqual(f.reason("Terms_of_Service_de_de.html", "text/html", 10), AttachmentFilter.BOILERPLATE)
        self.assertEqual(f.reason("AGB.docx", "application/msword", 10), AttachmentFilter.BOILERPLATE)
        self.assertEqual(f.reason("AGB.gif", "image/gif", 10), AttachmentFilter.DECORATION, "the type first")
        self.assertIsNone(AttachmentFilter().reason("Terms_of_Service_de_de.html", "text/html", 10))

    def test_a_mail_is_selected_by_one_wanted_attachment(self):
        f = AttachmentFilter(boilerplate=SourceRules.from_file(REPO / "regeln" / SourceRules.FILE_NAME).boilerplate)

        def att(name, ctype, size=10):
            return {"filename": name, "content_type": ctype, "size": size}
        self.assertTrue(f.selects([att("logo.gif", "image/gif"), att("Abrechnung.xlsx", XLSX)]))
        self.assertTrue(f.selects([att("AGB.pdf", "application/pdf")]), "boilerplate: listed as 'beipack'")
        self.assertFalse(f.selects([att("logo.gif", "image/gif"), att("smime.p7s", "application/pkcs7-signature"),
                                    att("logo.png", "image/png", 5_000)]))
        self.assertTrue(f.selects([att("foto.png", "image/png", 99_000)]), "listed as 'bild', taken with --bilder")
        self.assertTrue(AttachmentFilter(images=True).selects([att("foto.png", "image/png", 99_000)]))
        self.assertFalse(AttachmentFilter(images=True).selects([att("logo.png", "image/png", 5_000)]), "too small")
        for name, ctype in (("winmail.dat", "application/ms-tnef"), ("scan.tif", "image/tiff"),
                            ("smime.p7m", "application/pkcs7-mime"), ("brief.rtf", "application/rtf")):
            with self.subTest(name=name):
                self.assertTrue(f.selects([att("logo.gif", "image/gif"), att(name, ctype)]),
                                "an unreadable type is a possible paper: listed as 'dateityp'")
        self.assertFalse(f.selects([]))

    def test_staged_name_gets_the_extension(self):
        self.assertEqual(AttachmentFilter.staged_name("Rechnung", "application/pdf"), "Rechnung.pdf")
        self.assertEqual(AttachmentFilter.staged_name("scan.xyz", "image/jpeg"), "scan.xyz.jpg")
        self.assertEqual(AttachmentFilter.staged_name("a.Pdf", "application/octet-stream"), "a.Pdf")
        self.assertEqual(AttachmentFilter.staged_name("Abrechnung", XLSX), "Abrechnung.xlsx")
        self.assertEqual(AttachmentFilter.staged_name("anhang_1.zip", "application/zip"), "anhang_1.zip")


class SenderExclusionTest(unittest.TestCase):
    def test_part_of_the_address_casefold(self):
        exclusion = SenderExclusion(["Shop.Example", " ", "shop.example"])
        self.assertEqual(exclusion.patterns, ("shop.example",))
        self.assertEqual(exclusion.match("Rechnung@Marketplace.SHOP.example"), "shop.example")
        self.assertIsNone(exclusion.match("info@other.example"))
        self.assertIsNone(exclusion.match(""))

    def test_domain(self):
        self.assertEqual(SenderExclusion.domain("A@Mail.Example"), "mail.example")
        self.assertEqual(SenderExclusion.domain("kein-at"), "(ohne Adresse)")


class MailSelectionTest(unittest.TestCase):
    def test_query_defaults(self):
        q = MailSelection().query()
        self.assertTrue(q.finance and q.has_attachment and not q.include_deleted)
        self.assertIsNone(q.attachment_type, "the attachment list decides (AttachmentFilter.selects)")
        self.assertGreaterEqual(q.limit, 1_000_000)
        self.assertFalse(MailSelection(all_mails=True).query().finance)

    def test_ids_without_filters(self):
        with self.assertRaises(MailSourceError):
            MailSelection(ids=(3,), all_mails=True)
        with self.assertRaises(MailSourceError):
            MailSelection(ids=(0,))
        self.assertEqual(MailSelection(ids=(3, 4)).describe(), "die Mails 3, 4")


class MailStagingTest(TempDirTestCase):
    def test_removed_after_an_exception_and_first_error_wins(self):
        data_dir = DataDir(self.tmp / "daten")
        staging = MailStaging(data_dir)
        with self.assertRaises(KeyboardInterrupt):
            with staging:
                (staging.folder_of(5)).mkdir()
                (staging.folder_of(5) / "a.pdf").write_bytes(b"x")
                raise KeyboardInterrupt
        self.assertFalse(staging.path.exists())
        self.assertFalse(staging.mail_inbox.exists())

    def test_keeps_an_existing_mail_inbox(self):
        data_dir = DataDir(self.tmp / "daten")
        (data_dir.inbox / "mail" / "7").mkdir(parents=True)
        with MailStaging(data_dir) as staging:
            staging.discard(99)                     # nothing there: no error
        self.assertTrue((data_dir.inbox / "mail" / "7").is_dir())
        self.assertFalse(staging.path.exists())

    def test_refuses_a_file_in_its_place(self):
        data_dir = DataDir(self.tmp / "daten")
        (data_dir.inbox / "mail").mkdir(parents=True)
        (data_dir.inbox / "mail" / MailStaging.NAME).write_bytes(b"x")
        with self.assertRaises(MailSourceError):
            with MailStaging(data_dir):
                pass
        self.assertTrue((data_dir.inbox / "mail" / MailStaging.NAME).is_file())

    def test_a_second_run_never_touches_the_first_ones_folder(self):
        """review M8 (proof_crash TwoProcessesMails.test_staging_units): entering and leaving a second
        staging - a dry run started meanwhile - emptied the first run's folder"""
        data_dir = DataDir(self.tmp / "daten")
        with MailStaging(data_dir) as first:
            staged = first.folder_of(1) / "Rechnung.pdf"
            staged.parent.mkdir()
            staged.write_bytes(b"%PDF invented")
            with MailStaging(data_dir) as second:
                self.assertNotEqual(second.path, first.path)
            self.assertFalse(second.path.exists())
            self.assertEqual(staged.read_bytes(), b"%PDF invented")
        self.assertFalse(first.runs.exists())

    def test_only_left_overs_of_ended_runs_of_this_machine_are_removed(self):
        data_dir = DataDir(self.tmp / "daten")
        living = ForeignProcess()
        self.addCleanup(living.stop)
        host = MailStaging._host()
        runs = data_dir.inbox / "mail" / MailStaging.NAME
        crashed = runs / f"lauf-{host}-{ForeignProcess.ended_pid()}-20261129100000-0123abcd"
        running = runs / f"lauf-{host}-{living.pid}-20261129100000-4567abcd"
        elsewhere = runs / f"lauf-anderer_rechner-{ForeignProcess.ended_pid()}-20261129100000-89abcdef"
        unknown = runs / "17"
        for folder in (crashed, running, elsewhere, unknown):
            (folder / "7").mkdir(parents=True)
            (folder / "7" / "a.pdf").write_bytes(b"%PDF invented")
        with MailStaging(data_dir) as staging:
            self.assertEqual(sorted(p.name for p in runs.iterdir()),
                             sorted([running.name, elsewhere.name, unknown.name, staging.path.name]))
        self.assertEqual(sorted(p.name for p in runs.iterdir()), sorted([running.name, elsewhere.name, unknown.name]))
        self.assertTrue(living.running())
