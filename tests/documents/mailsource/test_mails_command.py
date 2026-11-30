"""'papierkram dokumente mails' end to end (design 'Quellen' 3): selection and filters, --ids, images
with a size threshold, excluded senders (flag and rules file), provenance of every mail, the preview,
the staging folder, budget stop and continuation, unreadable mails, --json. Invented mails and data
only; no network (TranscriberFactory patched)."""
import datetime as dt
import json
import socket
from unittest import mock

from documents.intake.scripted_transcriber import ScriptedTranscriber
from documents.mailsource.mails_case import MailsCase
from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
from papierkram.documents.intake.intake import Intake
from papierkram.documents.intake.source_rules import SourceRules
from papierkram.documents.mailsource.mail_staging import MailStaging
from papierkram.documents.transcription.errors import TranscriptionRefusedError
from papierkram.mail.mail_extractor import MailExtractor
from support.foreign_process import ForeignProcess

GEN = "Beispiel Versicherung <service@versicherung-beispiel.example>"
SHOP = "Beispiel Shop <rechnung@shop.beispiel.example>"
FRIEND = "Erika Muster <erika@privat.example>"
RTF = "application/rtf"           # a type nothing reads: 'anderer Typ' (dateityp)


class SelectionCase(MailsCase):
    """four mails: two finance mails of two senders, one private, one finance mail deleted"""
    def setUp(self):
        super().setUp()
        self.index(
            self.mail("a1@example.de", "Ihre Rechnung 2026", GEN,
                      [self.attachment("Rechnung_A.pdf", self.pdf_bytes("a.pdf")),
                       self.attachment("vertrag.rtf", b"{\\rtf1 invented}", RTF),
                       self.attachment("logo.png", self.image(5), "image/png"),
                       self.attachment("scan.png", self.image(40), "image/png")]),
            self.mail("b2@example.de", "Ihre Rechnung zur Bestellung", SHOP,
                      [self.attachment("Rechnung_B.pdf", self.pdf_bytes("b.pdf"))],
                      date="Sat, 01 Mar 2025 12:00:00 +0000"),
            self.mail("c3@example.de", "Urlaubsfotos", FRIEND,
                      [self.attachment("Fotos.pdf", self.pdf_bytes("c.pdf"))], body="Schöne Grüße vom See"),
            self.mail("d4@example.de", "Ihre Rechnung alt", GEN,
                      [self.attachment("Rechnung_D.pdf", self.pdf_bytes("d.pdf"))], status="0009"))

    def selected(self, *argv, code: int = 0) -> list[str]:
        return self.names(self.mails_json("--dry-run", *argv, code=code))


class SelectionTest(SelectionCase):
    def test_default_pdfs_of_finance_mails_not_deleted(self):
        data = self.mails_json("--dry-run")
        self.assertEqual(self.names(data), ["Rechnung_A.pdf", "Rechnung_B.pdf"])
        mails = data["mails"]
        self.assertEqual((mails["mails_gefunden"], mails["mails_gelesen"], mails["anhaenge_ausgewaehlt"]), (2, 2, 2))
        self.assertEqual(mails["anhaenge_ausgelassen"], {"anderer Typ": 1, "Bild (nur mit --bilder)": 2})
        self.assertEqual(self.api.requests, [])
        self.assert_no_staging()

    def test_each_filter(self):
        self.assertEqual(self.selected("--alle-mails"), ["Fotos.pdf", "Rechnung_A.pdf", "Rechnung_B.pdf"])
        self.assertEqual(self.selected("--from", "shop.beispiel"), ["Rechnung_B.pdf"])
        self.assertEqual(self.selected("--subject", "Bestellung"), ["Rechnung_B.pdf"])
        self.assertEqual(self.selected("--since", "2026-01-01"), ["Rechnung_A.pdf"])
        self.assertEqual(self.selected("--until", "2025-12-31"), ["Rechnung_B.pdf"])
        self.assertEqual(self.selected("Bestellung"), ["Rechnung_B.pdf"])
        self.assertEqual(self.selected("--account", "imap.example"), ["Rechnung_A.pdf", "Rechnung_B.pdf"])
        self.assertEqual(self.selected("--folder", "Sent"), [])
        self.assertEqual(self.selected("--alle-mails", "--from", "privat.example"), ["Fotos.pdf"])

    def test_ids_take_exactly_these_mails(self):
        ids = [str(self.mail_id("c3@example.de")), str(self.mail_id("d4@example.de"))]
        self.assertEqual(self.selected("--ids", *ids), ["Fotos.pdf", "Rechnung_D.pdf"],
                         "--ids: also a private and a deleted mail")
        code, out, err = self.mails("--ids", ids[0], "--from", "x")
        self.assertEqual(code, 1)
        self.assertIn("--ids nimmt genau diese Mails", err)
        code, _, err = self.mails("--ids", "99999", "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("99999", err)
        self.assert_no_staging()

    def test_images_only_with_flag_and_threshold(self):
        # the invented images are no real PNGs: they would fail, so the preview exits 1
        self.assertEqual(self.selected("--bilder", code=1), ["Rechnung_A.pdf", "Rechnung_B.pdf", "scan.png"])
        data = self.mails_json("--dry-run", "--bilder", code=1)
        self.assertEqual(data["mails"]["anhaenge_ausgelassen"], {"anderer Typ": 1, "kleines Bild": 1})
        self.assertEqual(self.selected("--bilder", "--bild-min-kb", "1", code=1),
                         ["Rechnung_A.pdf", "Rechnung_B.pdf", "logo.png", "scan.png"])

    def test_excluded_sender_by_flag(self):
        data = self.mails_json("--dry-run", "--ohne-absender", "SHOP.Beispiel.example")
        self.assertEqual(self.names(data), ["Rechnung_A.pdf"])
        self.assertEqual(data["mails"]["mails_absender_ausgeschlossen"], 1)
        self.assertEqual(data["mails"]["anhaenge_ausgelassen"]["Absender ausgeschlossen"], 1)

    def test_excluded_sender_by_rules_file(self):
        rules = SourceRules(excluded_senders=("versicherung-beispiel.example",))
        with mock.patch.object(SourceRules, "load", return_value=rules):
            self.assertEqual(self.selected(), ["Rechnung_B.pdf"])

    def test_preview_text_shows_counts_and_domains(self):
        code, out, err = self.mails("--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Mails: finanzrelevante Mails - 2 mit Dokument-Anhang gefunden, 2 gelesen, 2 Anhänge ausgewählt.", out)
        self.assertIn("Ausgelassen: 2 Bild (nur mit --bilder), 1 anderer Typ.", out)
        self.assertIn("neu: 2, davon an die API 2 mit 2 Seite(n)", out)
        self.assertIn("Absender-Domains", out)
        self.assertRegex(out, r"shop\.beispiel\.example\s+1\s+1\s+1 S\.")


class DryRunTest(SelectionCase):
    def test_dry_run_leaves_no_trace(self):
        before = self.tree()
        self.mails("--dry-run", "--bilder")
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.indexed(), [])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM document_origin"), [(0,)])
        self.assertEqual(self.api.requests, [])
        self.assertFalse((self.data / "inbox" / "mail").exists(), "inbox/mail created by the dry run")

    def test_left_over_of_a_crashed_run_is_removed_other_extracts_stay(self):
        crashed = f"lauf-{MailStaging._host()}-{ForeignProcess.ended_pid()}-20261129100000-0123abcd"
        leftover = self.put(self.staging / crashed / "17" / "alt.pdf", self.pdf_bytes("alt.pdf"))
        extract = self.put(self.data / "inbox" / "mail" / "42" / "eigen.pdf", b"%PDF invented")
        self.assertEqual(self.selected(), ["Rechnung_A.pdf", "Rechnung_B.pdf"], "the left-over is not a source")
        self.assertFalse(leftover.exists())
        self.assert_no_staging()
        self.assertEqual(extract.read_bytes(), b"%PDF invented")

    def test_a_preview_during_a_real_run_leaves_its_staging_alone(self):
        """review M8 (proof_crash TwoProcessesMails): a 'dokumente mails --dry-run' started while a real
        run is in its first call emptied the real run's staging - its other attachments failed"""
        nested = []
        transcribe = self.api.transcribe

        def with_a_preview(request):
            if not nested:
                nested.append(None)
                nested[0] = self.mails("--dry-run")
            return transcribe(request)
        self.api.transcribe = with_a_preview
        data = self.mails_json("--parallel", "1")
        self.assertEqual(nested[0][0], 0, nested[0])
        self.assertEqual(self.names(data, "gespeichert"), ["Rechnung_A.pdf", "Rechnung_B.pdf"])
        self.assertEqual(len(self.api.requests), 2)
        self.assert_no_staging()

    def test_a_held_run_lock_stops_a_real_run_before_staging(self):
        living = ForeignProcess()
        self.addCleanup(living.stop)
        lock = self.data / ArchiveRunLock.NAME
        lock.write_text(json.dumps({"pid": living.pid, "host": socket.gethostname(),
                                    "command": "papierkram dokumente intake", "since": "2026-11-29T10:00:00"}),
                        encoding="utf-8")
        code, out, err = self.mails()
        self.assertEqual(code, 1, out + err)
        self.assertIn("es läuft schon ein Archivlauf: 'papierkram dokumente intake'", out + err)
        self.assertFalse((self.data / "inbox" / "mail").exists(), "nothing staged under a foreign lock")
        self.assertEqual(self.api.requests, [])
        self.assertEqual(self.selected(), ["Rechnung_A.pdf", "Rechnung_B.pdf"], "the preview still works")
        self.assertTrue(lock.exists())


class ArchiveTest(SelectionCase):
    def test_provenance_in_the_new_sidecar(self):
        data = self.mails_json()
        self.assertEqual(self.names(data, "gespeichert"), ["Rechnung_A.pdf", "Rechnung_B.pdf"])
        sha = self.sha(self.pdf_bytes("b.pdf"))
        [origin] = self.sidecar(sha).header.herkunft
        self.assertEqual((origin.art, origin.datum, origin.absender, origin.betreff, origin.anhang,
                          origin.message_id, origin.mail_id),
                         ("mail", dt.date(2025, 3, 1), SHOP, "Ihre Rechnung zur Bestellung", "Rechnung_B.pdf",
                          "b2@example.de", self.mail_id("b2@example.de")))
        self.assertEqual(self.rows("SELECT kind, message_key FROM document_origin WHERE sha256 = ?", (sha,)),
                         [("mail", "b2@example.de")])
        self.assert_no_staging()
        self.assertEqual(len(self.api.requests), 2)

    def test_provenance_added_to_a_known_document(self):
        self.drop("schon_da.pdf", self.pdf_bytes("a.pdf"))
        self.run_ok("dokumente", "intake")
        data = self.mails_json()
        known = [f for f in data["dateien"] if f["status"] == "schon im Archiv"]
        self.assertEqual([f["ergaenzt"] for f in known], [["Herkunft"]])
        origins = self.sidecar(self.sha(self.pdf_bytes("a.pdf"))).header.herkunft
        self.assertEqual([o.art for o in origins], ["eingang", "mail"])
        self.assertEqual(origins[1].message_id, "a1@example.de")
        self.assertEqual(len(self.api.requests), 2, "one for the drop zone, one for Rechnung_B")
        again = self.mails_json()
        self.assertEqual(self.names(again, "schon im Archiv"), ["Rechnung_A.pdf", "Rechnung_B.pdf"])
        self.assertEqual(len(self.sidecar(self.sha(self.pdf_bytes("a.pdf"))).header.herkunft), 2,
                         "the same mail is recorded once")

    def test_presets_and_local(self):
        self.run_ok("dokumente", "mails", "--from", "shop.beispiel", "--tag", "einkauf", "--lokal")
        header = self.sidecar(self.sha(self.pdf_bytes("b.pdf"))).header
        self.assertIn("einkauf", header.tags)
        self.assertTrue(header.nur_lokal)
        self.assertEqual(self.api.requests, [])

    def test_staging_removed_after_a_failure(self):
        self.api.results["Rechnung_A.pdf"] = TranscriptionRefusedError("Rechnung_A.pdf: abgelehnt (erfunden)")
        data = self.mails_json(code=1)
        self.assertEqual(self.names(data, "fehlgeschlagen"), ["Rechnung_A.pdf"])
        self.assertEqual(self.names(data, "gespeichert"), ["Rechnung_B.pdf"])
        self.assert_no_staging()

    def test_staging_removed_after_an_exception(self):
        with mock.patch.object(Intake, "run", side_effect=RuntimeError("erfundener Absturz")):
            with self.assertRaises(RuntimeError):
                self.mails()
        self.assert_no_staging()
        self.assertFalse((self.data / "inbox" / "mail").exists())


class SameAttachmentTest(MailsCase):
    def test_same_file_in_two_mails_is_stored_once_with_both_mails(self):
        pdf = self.pdf_bytes("gleich.pdf")
        self.index(self.mail("x1@example.de", "Ihre Rechnung", GEN, [self.attachment("Rechnung.pdf", pdf)]),
                   self.mail("x2@example.de", "WG: Ihre Rechnung", GEN,
                             [self.attachment("Rechnung_Kopie.pdf", pdf)], date="Fri, 27 Nov 2026 12:00:00 +0000"))
        data = self.mails_json()
        self.assertEqual(sorted(f["status"] for f in data["dateien"]), ["gespeichert", "schon im Archiv"])
        self.assertEqual(len(self.api.requests), 1)
        origins = self.sidecar(self.sha(pdf)).header.herkunft
        self.assertEqual(sorted((o.message_id, o.anhang) for o in origins),
                         [("x1@example.de", "Rechnung.pdf"), ("x2@example.de", "Rechnung_Kopie.pdf")])


class OddAttachmentTest(MailsCase):
    def test_attachment_without_extension_but_pdf_type(self):
        pdf = self.pdf_bytes("ohne.pdf")
        self.index(self.mail("o1@example.de", "Ihre Rechnung", GEN, [self.attachment("Rechnung", pdf)]))
        data = self.mails_json()
        self.assertEqual(self.names(data, "gespeichert"), ["Rechnung.pdf"])
        [origin] = self.sidecar(self.sha(pdf)).header.herkunft
        self.assertEqual(origin.anhang, "Rechnung", "the name as in the mail")
        self.assert_no_staging()


class BudgetTest(MailsCase):
    def setUp(self):
        super().setUp()
        self.api = ScriptedTranscriber()          # one page at exactly the estimate: 0.0219 USD
        self.index(*(self.mail(f"m{n}@example.de", f"Ihre Rechnung {n}", GEN,
                               [self.attachment(f"Rechnung_{n}.pdf", self.pdf_bytes(f"{n}.pdf"))],
                               date=f"Thu, {10 + n} Nov 2026 12:00:00 +0000") for n in range(3)))

    def test_budget_stop_cleans_staging_and_the_next_run_continues(self):
        data = self.mails_json("--budget", "0.05", "--parallel", "1")
        self.assertEqual(len(self.names(data, "gespeichert")), 2)
        self.assertEqual(len(self.names(data, "wartet")), 1)
        self.assertTrue(data["budget_stopp"])
        self.assert_no_staging()
        again = self.mails_json()
        self.assertEqual(len(self.names(again, "schon im Archiv")), 2)
        self.assertEqual(len(self.names(again, "gespeichert")), 1)
        self.assertEqual(sorted(self.api.calls), ["Rechnung_0.pdf", "Rechnung_1.pdf", "Rechnung_2.pdf"],
                         "nothing transcribed twice")
        self.assert_no_staging()


class UnreadableMailTest(MailsCase):
    def test_unreadable_mail_is_named_and_the_run_goes_on(self):
        self.profile.write(self.profile.rechnungen, self.mail("u1@example.de", "Ihre Rechnung", GEN,
                                                              [self.attachment("weg.pdf", self.pdf_bytes("u.pdf"))]))
        self.index(self.mail("g1@example.de", "Ihre Rechnung", SHOP,
                             [self.attachment("gut.pdf", self.pdf_bytes("g.pdf"))]))
        self.profile.write(self.profile.rechnungen, b"")             # compacted since the last 'mail index'
        code, out, err = self.mails()
        self.assertEqual(code, 1, out + err)
        self.assertIn("Nicht lesbare Mails", out)
        self.assertIn(f"Mail {self.mail_id('u1@example.de')} vom 2026-11-26", out)
        self.assertIn("papierkram mail index", err)
        self.assertEqual(len(self.indexed()), 1, "the readable mail was archived")
        self.assert_no_staging()

    def test_an_indexed_attachment_the_mail_no_longer_delivers_is_listed(self):
        """the mbox changed in place since the index (same length, same Message-ID): the index names
        weg.pdf, reading the mail yields no such attachment - it is listed, never dropped"""
        self.index(self.mail("v1@example.de", "Ihre Rechnung", GEN,
                             [self.attachment("gut.pdf", self.pdf_bytes("g.pdf")),
                              self.attachment("weg.pdf", self.pdf_bytes("w.pdf"))]))
        mbox = self.profile.inbox.read_bytes()
        changed = mbox.replace(b'attachment; filename="weg.pdf"', b'inlinexxxx; fxlename="weg.pdf"')
        self.assertEqual(len(changed), len(mbox))
        self.profile.write(self.profile.inbox, changed)
        data = self.mails_json("--dry-run")
        self.assertEqual(self.names(data), ["gut.pdf"])
        self.assertEqual(self.rows("SELECT name, reason FROM document_not_filed"), [("weg.pdf", "nicht_lesbar")])
        self.assert_no_staging()

    def test_a_file_error_while_staging_one_mail_lists_it_and_the_run_goes_on(self):
        self.index(self.mail("f1@example.de", "Ihre Rechnung", GEN,
                             [self.attachment("gesperrt.pdf", self.pdf_bytes("f.pdf"))]),
                   self.mail("g1@example.de", "Ihre Rechnung", SHOP,
                             [self.attachment("gut.pdf", self.pdf_bytes("g.pdf"))]))
        locked, extract = self.mail_id("f1@example.de"), MailExtractor.extract

        def extracting(extractor, message_id, *args, **kwargs):
            if message_id == locked:
                raise PermissionError(13, "Zugriff verweigert (erfunden)")
            return extract(extractor, message_id, *args, **kwargs)
        with mock.patch.object(MailExtractor, "extract", autospec=True, side_effect=extracting):
            code, out, err = self.mails()
        self.assertEqual(code, 1, out + err)
        self.assertIn(f"Mail {locked} vom 2026-11-26", out)
        self.assertEqual(len(self.indexed()), 1, "the other mail was archived")
        [(name, reason, text)] = self.rows("SELECT name, reason, reason_text FROM document_not_filed")
        self.assertEqual((name, reason), ("gesperrt.pdf", "fehler"))
        self.assertIn("Zugriff verweigert", text)
        self.assert_no_staging()

    def test_no_mail_index_is_the_mail_modules_error(self):
        code, _, err = self.mails("--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("Noch kein Mail-Index", err)
        self.assertFalse((self.data / "inbox" / "mail").exists())


class JsonTest(SelectionCase):
    def test_json_has_the_mail_part_and_nothing_else_on_stdout(self):
        data = self.mails_json("--dry-run")
        self.assertTrue(data["probelauf"])
        mails = data["mails"]
        self.assertEqual(mails["auswahl"], "finanzrelevante Mails")
        self.assertEqual([d["domain"] for d in mails["absender_domains"]],
                         ["shop.beispiel.example", "versicherung-beispiel.example"])
        self.assertEqual(mails["absender_domains"][0]["seiten"], 1)
        self.assertEqual(mails["mails_nicht_lesbar"], [])
