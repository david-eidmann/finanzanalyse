"""Bank statements never reach the API (design 'Quellen' 2.2): a statement the banking module
recognises, one in a bank folder of regeln/archivquellen.toml (any case, umlaut and ß spellings) and
one that only looks like a statement are refused in the first pass and again at the last gate, fail
closed; a normal invoice or a bank letter that only mentions the word passes. Invented data only."""
import json
from unittest import mock

from PIL import Image

from banking.bank_files import CAMT_HEADER, LEGACY_HEADER, camt_row, write_sparkasse
from banking.pdf.invented_statement import InventedStatement
from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.intake.intake_case import IntakeCase
from documents.intake.scan_pdf_writer import ScanPdfWriter
from documents.mailsource.mails_case import MailsCase
from finanzanalyse.banking.pdf.layout_detector import LayoutDetector
from finanzanalyse.documents.intake.bank_statement_error import BankStatementError
from finanzanalyse.documents.intake.bank_statement_guard import BankStatementGuard
from finanzanalyse.documents.intake.scan_page_probe import ScanPageProbe
from finanzanalyse.documents.intake.source_rules import SourceRules
from finanzanalyse.documents.intake.statement_suspicion import StatementSuspicion

LOOKS_LIKE = ("Beispielbank eG\nKontoauszug Nr. 7 vom 30.06.2026\nIBAN DE12 3456 7890 0000 1111 22\n"
              "Alter Kontostand 1.000,00 EUR\n01.06. Erfundene Buchung -10,00\nNeuer Kontostand 990,00 EUR\n")


# a bank letter with a real text layer: well above PaperShape.MIN_WORDS_PER_PAGE words on its page
LETTER = ("Erfundene Beispielbank eG, Musterstrasse 1, 12345 Musterstadt",
          "Sehr geehrter Herr Muster, vielen Dank fuer Ihre Anfrage zur Finanzierung Ihres Bauvorhabens.",
          "Gerne unterbreiten wir Ihnen hiermit unser unverbindliches Finanzierungsangebot ueber ein Darlehen.",
          "Der Sollzins ist fuer zehn Jahre fest vereinbart, die Tilgung betraegt zwei Prozent im Jahr.",
          "Bitte senden Sie uns die unterschriebenen Unterlagen bis Ende des Monats zurueck. Mit freundlichen Gruessen")
FOOTER_ONLY = "<!-- Seite 1 -->\n\nGescannt mit ErfundenScan\n"     # a scan whose text layer is the app's footer


def statement(path):
    s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "100,00+", 7)
    s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Laden Muster//Musterstadt/DE")
    path.parent.mkdir(parents=True, exist_ok=True)
    return s.closing("31.08.2020", "87,50+").write(path)


def image_pdf(path):
    """a scan: a PDF with only an image, no text layer"""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (300, 400), "white").save(path, "PDF")
    return path


class RecognisedStatementTest(IntakeCase):
    def test_a_recognised_statement_is_refused_named_and_kept(self):
        auszug = statement(self.zone / "auszug.pdf")
        self.drop("brief.txt", "Erfundener Brief.\n")
        out, err = self.run_fails("dokumente", "intake")
        self.assertIn("auszug.pdf: ist ein Kontoauszug (vom Bankimport erkannt) - geht nie an die API", out)
        self.assertEqual(self.api_names(), ["brief.txt"])
        self.assertTrue(auszug.is_file(), "a refused file stays where it is")
        self.assertEqual(len(self.indexed()), 1)

    def test_preview_counts_it_and_lokal_stores_it_without_the_api(self):
        statement(self.zone / "auszug.pdf")
        out, err = self.run_fails("dokumente", "intake", "--dry-run")       # a preview with a refusal is no success
        self.assertIn("im echten Lauf würden 1 Datei(en) scheitern", err)
        self.assertIn("als Kontoauszug abgelehnt (nie an die API): 1", out)
        self.assertIn("würde scheitern: auszug.pdf: ist ein Kontoauszug", out)
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        self.assertEqual((code, json.loads(out)["wuerde_scheitern"]), (1, 1))
        self.assertTrue(json.loads(out)["dateien"][0]["kontoauszug_abgelehnt"])
        self.run_ok("dokumente", "intake", "--lokal")
        self.assertEqual(self.api_names(), [])
        self.assertTrue(self.sidecar(self.indexed()[0]).header.nur_lokal)

    def test_a_statement_in_an_unknown_layout_is_refused(self):
        self.pdf(self.outside / "neu.pdf", "Kontoauszug 3/2026 Seite 1 von 1", "Ganz andere Spalten")
        out, _ = self.run_fails("dokumente", "intake", str(self.outside / "neu.pdf"))
        self.assertIn("neu.pdf: ist ein Kontoauszug in unbekanntem Layout", out)
        self.assertEqual(self.api_names(), [])

    def test_bank_exports_as_txt_are_refused(self):
        camt = write_sparkasse(self.outside / "umsaetze.txt", CAMT_HEADER, [camt_row("01.08.2026", "-1,00")])
        legacy = write_sparkasse(self.outside / "alt.txt", LEGACY_HEADER, [])
        out, _ = self.run_fails("dokumente", "intake", str(camt), str(legacy))
        self.assertIn("umsaetze.txt: ist ein Bankexport", out)
        self.assertIn("alt.txt: ist ein Bankexport (altes Sparkasse-CSV)", out)
        self.assertEqual(self.api_names(), [])

    def test_fail_closed_when_banking_cannot_tell(self):
        self.pdf(self.outside / "rechnung.pdf", "Erfundene Rechnung Nr. 1")
        with mock.patch.object(LayoutDetector, "parser_for", side_effect=RuntimeError("kaputt")):
            out, _ = self.run_fails("dokumente", "intake", str(self.outside / "rechnung.pdf"))
        self.assertIn("rechnung.pdf: lässt sich nicht als Kontoauszug ausschließen (RuntimeError: kaputt)", out)
        self.assertEqual(self.api_names(), [])

    def test_the_last_gate_checks_again(self):
        """a caller that skipped the first pass (here: the first check passes by mistake) is still stopped"""
        auszug = statement(self.outside / "auszug.pdf")
        real = BankStatementGuard.check
        calls = []

        def first_passes(guard, path, text, original_name="", locally_unreadable=False):
            calls.append(path.name)
            if len(calls) > 1:
                real(guard, path, text, original_name, locally_unreadable)

        with mock.patch.object(BankStatementGuard, "check", autospec=True, side_effect=first_passes):
            out, _ = self.run_fails("dokumente", "intake", str(auszug))
        self.assertEqual(calls, ["auszug.pdf", "auszug.pdf"])
        self.assertIn("auszug.pdf: ist ein Kontoauszug", out)
        self.assertEqual((self.api_names(), self.store_files()), ([], []))

    def test_retranscription_of_an_archived_statement_is_refused(self):
        statement(self.zone / "auszug.pdf")
        self.run_ok("dokumente", "intake", "--lokal")
        sha = self.indexed()[0]
        code, out, err = self.finanz("dokumente", "transkribieren", sha[:8], "--api-erlauben")
        self.assertNotEqual(code, 0)
        self.assertIn("ist ein Kontoauszug", out + err)
        self.assertEqual(self.api_names(), [])


class BankFolderTest(IntakeCase):
    def test_bank_folders_in_any_spelling_never_reach_the_api(self):
        whole = ["bankenscheiße", "BANKENSCHEISSE"]
        names = [*whole, "Kontoauszüge matchen",
                 "Kontoauszüge matchen",          # ü decomposed (NFD)
                 "kontoauszügge matchen", "KONTOAUSZUEGE 2019", "alte Kontoauszüge"]   # other spellings
        # a .txt in a mixed folder cannot be checked as a statement: refused like one in a whole bank folder
        files = [(self.put(self.outside / "haus" / name / "unter" / f"r{i}.txt", f"Erfundene Rechnung {i}.\n"),
                  "liegt unter dem Bankordner" if name in whole else "liegt im gemischten Bankordner")
                 for i, name in enumerate(names)]
        ok = [self.put(self.outside / folder / f"ok{i}.txt", f"Erfundene Rechnung ok {i}.\n")
              for i, folder in enumerate(("bankenscheiße_alt", "konto", "auszug", "Konto Auszug", "4_SPAKA"))]
        out, _ = self.run_fails("dokumente", "intake", str(self.outside))
        self.assertEqual(sorted(self.api_names()), sorted(p.name for p in ok))
        for path, said in files:
            self.assertIn(f"{path.name}: {said}", out)
            self.assertTrue(path.is_file())
        self.assertTrue(all(p.is_file() for p in ok))

    def test_rules_match_given_and_resolved_paths(self):
        rules = SourceRules(bank_folders=("4_Spaka",))
        self.assertEqual(rules.is_bank_path(self.outside / "4_spaka" / "a.pdf"), "4_Spaka")
        self.assertEqual(rules.is_bank_path(self.outside / "4_spaka" / ".." / "x" / "a.pdf"), "4_Spaka",
                         "the path as given counts, too")
        self.assertIsNone(rules.is_bank_path(self.outside / "x" / "4_spaka.pdf"), "the file name is no folder")
        wide = SourceRules(bank_folders=("*kontoausz*",))
        self.assertEqual(wide.is_bank_path(self.outside / "Haus" / "kontoauszügge matchen" / "x" / "a.pdf"),
                         "*kontoausz*", "every folder of the path, not only the parent")
        self.assertIsNone(wide.is_bank_path(self.outside / "konto" / "auszug" / "kontoauszug.pdf"))


class MixedBankFolderTest(IntakeCase):
    """[ordner] bankunterlagen_gemischt ('*kontoausz*'): each file judged by content - statements and
    whatever cannot be checked are refused (with their copies elsewhere), a checked text PDF goes on"""

    def test_statements_and_uncheckable_files_are_refused_papers_released(self):
        mixed = self.outside / "kontoauszuege erfunden"
        statement(mixed / "auszug.pdf")
        scan = image_pdf(mixed / "scan.pdf")
        Image.new("RGB", (60, 80), "white").save(mixed / "foto.jpg", "JPEG")
        brief = self.pdf(mixed / "angebot.pdf", *LETTER)
        # 'a_haus' is walked before the mixed folder: the copy of the refused scan comes first
        self.put(self.outside / "a_haus" / "scan_kopie.pdf", scan.read_bytes())
        self.put(self.outside / "z_haus" / "angebot_kopie.pdf", brief.read_bytes())
        code, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--dry-run", "--json")
        data = json.loads(out)
        files = {f["quelle"].replace("\\", "/").rsplit("/", 1)[-1]: f for f in data["dateien"]}
        refused = {name for name, f in files.items() if f["kontoauszug_abgelehnt"]}
        self.assertEqual(refused, {"auszug.pdf", "scan.pdf", "foto.jpg", "scan_kopie.pdf"})
        self.assertIn("ist ein Kontoauszug (vom Bankimport erkannt)", files["auszug.pdf"]["grund"])
        self.assertIn("liegt im gemischten Bankordner '*kontoausz*'", files["scan.pdf"]["grund"])
        self.assertIn("Seite 1 ohne Textschicht", files["scan.pdf"]["grund"])
        self.assertIn("Dateityp '.jpg'", files["foto.jpg"]["grund"])
        self.assertIn("Kopie einer Bankunterlage", files["scan_kopie.pdf"]["grund"])
        self.assertEqual(files["angebot.pdf"]["gemischter_bankordner"], "*kontoausz*")
        self.assertEqual([p.replace("\\", "/").rsplit("/", 1)[-1] for p in data["aus_gemischtem_bankordner"]],
                         ["angebot.pdf"], "the copy of a released paper is no bank file, and no release of its own")
        code, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--dry-run", "--ausfuehrlich")
        group = out.splitlines().index(next(line for line in out.splitlines() if "aus gemischten Bankordnern" in line))
        self.assertIn("für die API freigegeben", out.splitlines()[group])
        self.assertTrue(out.splitlines()[group + 1].strip().endswith("angebot.pdf"), "named one by one")
        self.run_fails("dokumente", "intake", str(self.outside))
        self.assertEqual(self.api_names(), ["angebot.pdf"], "only the checked paper, once (its copy is a twin)")
        reasons = dict(self.rows("SELECT name, reason FROM document_not_filed"))
        self.assertEqual({n: r for n, r in reasons.items() if r == "bankunterlage"},
                         dict.fromkeys(("auszug.pdf", "scan.pdf", "foto.jpg", "scan_kopie.pdf"), "bankunterlage"))

    def test_a_locally_unreadable_or_password_pdf_in_a_mixed_folder_is_refused_with_its_copies(self):
        guard = BankStatementGuard(SourceRules(mixed_bank_folders=("*kontoausz*",)))
        path = self.outside / "Kontoauszüge" / "x.pdf"
        with self.assertRaisesRegex(BankStatementError, "PDF lässt sich lokal nicht lesen"):
            guard.check(path, None, locally_unreadable=True)
        (self.outside / "Kontoauszüge").mkdir()
        half = ScanPdfWriter().write(self.outside / "Kontoauszüge" / "halb.pdf",
                                     [(LETTER, 0), ((), 1.0)])        # page 2: an image only
        self.assertTrue(guard.is_refused_bank_file(half), "a page without text layer: not checkable")
        with self.assertRaisesRegex(BankStatementError, "Seite 2 ohne Textschicht"):
            guard.check(half, "<!-- Seite 1 -->\n\n" + " ".join(LETTER) + "\n\n<!-- Seite 2 -->\n\n"
                        "[kein Text auf dieser Seite]\n")
        blank = StatementPdfWriter().write(self.outside / "Kontoauszüge" / "leer.pdf",
                                           [[(50, 50 + 20 * i, t) for i, t in enumerate(LETTER)], []])
        self.assertFalse(guard.is_refused_bank_file(blank), "a truly empty page is no reason to refuse")
        broken = self.put(self.outside / "Kontoauszüge" / "kaputt.pdf", b"%PDF-1.4 kein echtes pdf")
        self.assertTrue(guard.is_refused_bank_file(broken), "what cannot be read cannot be released")
        self.assertFalse(guard.is_refused_bank_file(self.outside / "anderswo" / "kaputt.pdf"),
                         "outside bank folders the normal guard decides in its own turn")

    def test_a_scan_whose_text_layer_is_only_a_footer_is_not_checkable_there(self):
        guard = BankStatementGuard(SourceRules(mixed_bank_folders=("*kontoausz*",)))
        footer = ScanPdfWriter().write(self.outside / "Kontoauszuege" / "scan.pdf",
                                       [(("Gescannt mit ErfundenScan",), 0.95)])    # page image + footer
        short = self.pdf(self.outside / "Kontoauszuege" / "anschreiben.pdf", "Erfundene Beispielbank eG",
                         "Anbei erhalten Sie die gewuenschten Unterlagen.")            # born digital, 9 words
        self.assertTrue(guard.is_refused_bank_file(footer))
        self.assertFalse(guard.is_refused_bank_file(short), "a short born-digital letter is checkable: released")
        with self.assertRaisesRegex(BankStatementError, "Seite 1 ist ein Scan mit zu wenig Text zum Prüfen: "
                                                        "3 Wörter, mindestens 40"):
            guard.check(footer, FOOTER_ONLY)
        outside = ScanPdfWriter().write(self.outside / "anderswo" / "scan.pdf",
                                        [(("Gescannt mit ErfundenScan",), 0.95)])
        guard.check(outside, FOOTER_ONLY)       # outside mixed folders: as before, not refused
        with mock.patch.object(ScanPageProbe, "pages", side_effect=RuntimeError("kaputt")):
            self.assertTrue(guard.is_refused_bank_file(short), "page images not readable: refused")


class SuspicionTest(IntakeCase):
    def test_a_statement_of_an_unknown_bank_is_refused(self):
        path = self.put(self.outside / "brief.txt", LOOKS_LIKE)
        out, _ = self.run_fails("dokumente", "intake", str(path))
        self.assertIn("brief.txt: sieht nach einem Kontoauszug aus (Textebene: 'kontoauszug' mit Konto und "
                      "Kontostand/Saldo) - geht nie an die API; nur mit --lokal ablegen", out)
        self.assertEqual(self.api_names(), [])

    def test_positive_and_negative(self):
        self.assertIsNotNone(StatementSuspicion.reason(LOOKS_LIKE))
        self.assertIsNotNone(StatementSuspicion.reason("ACCOUNT STATEMENT\nKonto-Nr. 4711\nEndsaldo 5,00"))
        invoice = ("Beispielwerke GmbH\nRechnung Nr. R-0001\nBitte überweisen Sie auf IBAN DE12 3456 7890 0000 "
                   "1111 22.\nDie Abbuchung sehen Sie auf Ihrem Kontoauszug.\nBetrag 12,34 EUR\n")
        letter = ("Beispielbank eG\nSehr geehrter Kunde,\nab Juli erhalten Sie Ihre Kontoauszüge elektronisch.\n"
                  "Ihr Saldo bleibt davon unberührt.\n")
        self.assertIsNone(StatementSuspicion.reason(invoice), "no balance word")
        self.assertIsNone(StatementSuspicion.reason(letter), "no account")
        second_page_only = "<!-- Seite 1 -->\n\nAnschreiben\n\n<!-- Seite 2 -->\n\n" + LOOKS_LIKE
        self.assertIsNotNone(StatementSuspicion.reason(second_page_only), "every page counts (review M5)")
        self.assertIsNone(StatementSuspicion.reason(None))

    def test_statement_types_beyond_the_kontoauszug(self):
        """review M5: Umsatzübersicht, Kreditkartenabrechnung, loan statement without IBAN, Depotauszug,
        English statement and the other usual German titles"""
        texts = {
            "umsatz": "Umsatzübersicht 01.06.-30.06.2026\nIBAN DE12 3456 7890 0000 1111 22\nSaldo 5,00 EUR",
            "karte": "Kreditkartenabrechnung Juni 2026\nKartennummer 4111 XXXX XXXX 0001\nNeuer Saldo 12,00",
            "darlehen": "Darlehenskontoauszug 2026\nDarlehensnummer 0815-4711\nRestschuld 10.000,00 EUR",
            "depot": "Depotauszug zum 30.06.2026\nDepotnummer 123 456 789\nKurswert gesamt 1.234,00 EUR",
            "english": "Bank Statement June 2026\nAccount number 12345678\nClosing balance 99.00 GBP",
            "finanzstatus": "Finanzstatus per 30.06.2026\nKonto-Nr. 4711\nKontostand 1,00 EUR",
            "abschluss": "Rechnungsabschluss 2. Quartal\nDE12 3456 7890 0000 1111 22\nSaldo der Abschlussposten",
            "kontoabschluss": "Kontoabschluss\nKontonummer 4711\nSaldo 0,00",
        }
        for kind, text in texts.items():
            self.assertIsNotNone(StatementSuspicion.reason(text), kind)

    def test_file_names_of_statements(self):
        """review M5: a scan without a text layer is only recognisable by its name"""
        for name in ("Kontoauszug_2023_03.pdf", "KONTOAUSZÜGE 2019.pdf", "kontoauszuege.png", "Konto-Auszug.pdf",
                     "2020-08-31_sonstiges_kontoauszug.pdf", "Umsätze_Juni.pdf", "umsaetze.csv",
                     "Depot_Auszug_2023.pdf", "Finanzstatus.pdf", "Rechnungsabschluss_Q2.pdf",
                     "Kreditkarten-Abrechnung 06.pdf", "Account_Statement_June.pdf", "kontoabschluss.txt"):
            self.assertIsNotNone(StatementSuspicion.reason(None, (name,)), name)
        for name in ("Rechnung_2023.pdf", "Grundbuchauszug.pdf", "Umsatzsteuer_2023.pdf", "Steuerbescheid.pdf",
                     "auszug_rentenversicherung.pdf", "Tankkartenabrechnung.pdf", "Konto.pdf"):
            self.assertIsNone(StatementSuspicion.reason(None, (name,)), name)

    def test_an_error_while_checking_refuses(self):
        with mock.patch.object(StatementSuspicion, "_text_title", side_effect=RuntimeError("kaputt")):
            reason = StatementSuspicion.reason("Erfundene Rechnung", ("rechnung.pdf",))
        self.assertIn("nicht prüfbar (RuntimeError: kaputt)", reason)
        guard = BankStatementGuard(SourceRules())
        path = self.put(self.outside / "rechnung.txt", "Erfundene Rechnung.\n")
        with mock.patch.object(StatementSuspicion, "_name_word", side_effect=RuntimeError("kaputt")):
            with self.assertRaises(BankStatementError) as caught:
                guard.check(path, "Erfundene Rechnung.\n")
        self.assertIn("nur mit --lokal ablegen", str(caught.exception))

    def test_a_normal_invoice_and_a_bank_letter_pass(self):
        self.pdf(self.outside / "rechnung.pdf", "Beispielwerke GmbH", "Rechnung Nr. R-0001",
                 "Die Abbuchung sehen Sie auf Ihrem Kontoauszug.", "IBAN DE12 3456 7890 0000 1111 22")
        self.pdf(self.outside / "brief.pdf", "Beispielbank eG", "Ihre Kontoauszuege kommen kuenftig online.",
                 "Ihr Saldo bleibt.")
        self.run_ok("dokumente", "intake", str(self.outside / "rechnung.pdf"), str(self.outside / "brief.pdf"))
        self.assertEqual(sorted(self.api_names()), ["brief.pdf", "rechnung.pdf"])

    def test_a_multi_page_invoice_with_the_iban_in_every_footer_passes(self):
        """false refusals: all pages are read now - an invoice whose footer prints the sender's IBAN (and a
        Kontonummer) on every page, with a Gesamtbetrag, is no statement"""
        footer = [(50, 700, "Beispielwerke GmbH, Kontonummer 4711, IBAN DE12 3456 7890 0000 1111 22")]
        pages = [[(50, 50, "Rechnung Nr. R-0002"), (50, 70, "Position 1 Erfundene Ware 10,00 EUR")] + footer,
                 [(50, 50, "Position 2 Erfundene Ware 5,00 EUR"), (50, 70, "Gesamtbetrag 15,00 EUR"),
                  (50, 90, "Wir buchen den Betrag von Ihrem Konto ab.")] + footer]
        path = StatementPdfWriter().write(self.outside / "Rechnung_R-0002.pdf", pages)
        self.run_ok("dokumente", "intake", str(path))
        self.assertEqual(self.api_names(), ["Rechnung_R-0002.pdf"])

    def test_a2_a_scan_named_like_a_statement_outside_the_bank_folders_is_refused(self):
        """review M5 proof A2: an image-only PDF and a PNG named Kontoauszug - refused, --lokal stores them"""
        pdf = image_pdf(self.outside / "Steuer 2023" / "Kontoauszug_2023_03.pdf")
        png = self.outside / "Steuer 2023" / "Kontoauszug_2023_04.png"
        Image.new("RGB", (40, 30), "white").save(png)
        out, _ = self.run_fails("dokumente", "intake", str(self.outside))
        self.assertEqual(self.api_names(), [])
        self.assertIn("Kontoauszug_2023_03.pdf: sieht nach einem Kontoauszug aus (Dateiname "
                      "'Kontoauszug_2023_03.pdf' enthält 'kontoauszug') - geht nie an die API; nur mit --lokal "
                      "ablegen", out)
        self.assertIn("Kontoauszug_2023_04.png: sieht nach einem Kontoauszug aus", out)
        self.assertTrue(pdf.is_file() and png.is_file())
        self.run_ok("dokumente", "intake", "--lokal", str(self.outside))
        self.assertEqual((self.api_names(), len(self.indexed())), ([], 2))

    def test_a6_a_statement_behind_a_blank_or_a_cover_page_is_refused(self):
        """review M5 proof A6: banking reads page 1 only - the suspicion reads every page"""
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "100,00+", 7)
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Laden Muster//Musterstadt/DE")
        pages = s.closing("31.08.2020", "87,50+").pages()
        blank = StatementPdfWriter().write(self.outside / "unterlagen_a.pdf", [[]] + pages)
        cover = StatementPdfWriter().write(self.outside / "unterlagen_b.pdf",
                                           [[(50, 50, "Beispielbank eG"),
                                             (50, 70, "Sehr geehrter Herr Muster, anbei Ihre Unterlagen.")]] + pages)
        out, _ = self.run_fails("dokumente", "intake", str(blank), str(cover))
        self.assertEqual(self.api_names(), [])
        for name in ("unterlagen_a.pdf", "unterlagen_b.pdf"):
            self.assertIn(f"{name}: sieht nach einem Kontoauszug aus (Textebene: 'kontoauszug'", out)

    def test_a8_uebernehmen_refuses_a_scan_named_kontoauszug(self):
        """review M5 proof A8: a scan in an Akte taken over by 'dokumente uebernehmen'"""
        self.akte("haus/bank")
        scan = image_pdf(self.akten / "haus" / "bank" / "dokumente" / "2020-08-31_sonstiges_kontoauszug.pdf")
        code, out, err = self.finanz("dokumente", "uebernehmen")
        self.assertEqual(self.api_names(), [])
        self.assertIn("2020-08-31_sonstiges_kontoauszug.pdf: sieht nach einem Kontoauszug aus", out + err)
        self.assertTrue(scan.is_file())

    def test_the_name_a_file_came_with_counts_too(self):
        """a mail attachment is staged under another name: the attachment name is checked as well"""
        guard = BankStatementGuard(SourceRules())
        path = self.put(self.outside / "anhang_1.txt", "Erfundener Text.\n")
        guard.check(path, "Erfundener Text.\n", "anhang_1.txt")
        with self.assertRaises(BankStatementError) as caught:
            guard.check(path, "Erfundener Text.\n", "Kontoauszug Juni.pdf")
        self.assertIn("Dateiname 'Kontoauszug Juni.pdf' enthält 'kontoauszug'", str(caught.exception))

    def test_guard_refuses_directly(self):
        guard = BankStatementGuard(SourceRules())
        with self.assertRaises(BankStatementError):
            guard.check(self.put(self.outside / "a.txt", LOOKS_LIKE), LOOKS_LIKE)


class MailAttachmentNameTest(MailsCase):
    def test_m3_a_statement_photo_attached_to_a_mail_is_refused_by_its_name(self):
        """review M5 (proof M3): an image attachment named Kontoauszug with --bilder never reaches the API"""
        self.index(self.mail("k3@example.de", "Ihre Rechnung 2026",
                             "Beispiel Versicherung <service@versicherung-beispiel.example>",
                             [self.attachment("Kontoauszug_Maerz.png", self.image(40), "image/png")]))
        code, out, err = self.mails("--bilder")
        self.assertEqual(self.api_names(), [])
        self.assertIn("Kontoauszug_Maerz.png: sieht nach einem Kontoauszug aus", out + err)
        self.assert_no_staging()
