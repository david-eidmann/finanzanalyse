"""VersionMatcher: LINK only for the certainly same paper, possible pairs, and the look-alikes of the
review that must never be linked (each one a case below)."""
import datetime as dt
from collections import Counter

from finanzanalyse.documents.archive.reference import Reference
from finanzanalyse.documents.versions.pair_verdict import PairVerdict
from finanzanalyse.documents.versions.paper_text import PaperText
from finanzanalyse.documents.versions.sender_key import SenderKey
from finanzanalyse.documents.versions.text_similarity import TextSimilarity
from finanzanalyse.documents.versions.word_difference import WordDifference
from documents.versions.versions_case import VersionsCase, insurer, invoice, telco


class MatcherTest(VersionsCase):
    def verdicts(self):
        report = self.linker().listing()
        return report.pending, report.possible

    def test_scan_and_digital_original_are_certain(self):
        digital, scan = self.digital_and_scan()
        pending, possible = self.verdicts()
        self.assertEqual([set(v.shas) for v in pending], [{digital.sha256, scan.sha256}])
        self.assertEqual(possible, [])
        self.assertGreaterEqual(pending[0].words, 0.95)
        self.assertIn("Absender, Datum 01.10.2026", pending[0].reason)

    def test_monthly_invoices_are_never_linked_nor_possible(self):
        for month, number in ((9, "1001"), (10, "1002"), (11, "1003")):
            self.store_invoice(f"%PDF {month}".encode(), f"R-2026-{number}", dt.date(2026, month, 1),
                               invoice(f"R-2026-{number}", f"01.{month:02d}.2026", f"01.{month - 1:02d}.2026 - "
                                       f"30.{month - 1:02d}.2026"))
        undated = self.store_invoice(b"%PDF undated", "R-2026-1004", None,
                                     invoice("R-2026-1004", "", "01.11.2026 - 30.11.2026"))
        pending, possible = self.verdicts()
        self.assertEqual((pending, possible), ([], []), "a monthly invoice is no version of another")
        self.assertIsNotNone(undated)

    def test_two_invoices_of_one_sender_on_the_same_day_are_not_linked(self):
        day = dt.date(2026, 10, 1)
        self.store_invoice(b"%PDF a", "R-2026-1001", day, invoice("R-2026-1001", "01.10.2026", "September"))
        self.store_invoice(b"%PDF b", "R-2026-1005", day, invoice("R-2026-1005", "01.10.2026", "September"))
        pending, possible = self.verdicts()
        self.assertEqual((pending, possible), ([], []))

    def test_same_text_fingerprint_alone_is_not_enough(self):
        fp = "a" * 64
        self.put(b"one", text="Ganz anderer Text eins.", absender="Erster Absender", datum=dt.date(2026, 1, 2),
                 textabdruck=fp)
        self.put(b"two", text="Zweiter Text.", absender="Zweiter Absender", datum=dt.date(2025, 5, 6),
                 textabdruck=fp, name="Scan_0002.pdf")
        self.assertEqual(self.verdicts(), ([], []), "other date: a filled form and the blank one are two papers")

    def test_same_text_fingerprint_and_same_text_is_certain_without_a_date(self):
        fp = "a" * 64
        text = invoice("R-2026-1001", "01.10.2026", "September")
        a = self.put(b"one", text=text, textabdruck=fp)
        b = self.put(b"two", text=text, textabdruck=fp, name="Scan_0002.pdf")
        pending, possible = self.verdicts()
        self.assertEqual([(set(v.shas), v.reason.split(",")[0]) for v in pending],
                         [({a.sha256, b.sha256}, "gleicher Textabdruck")])
        self.assertEqual(possible, [])

    def test_missing_date_is_only_possible(self):
        digital, scan = self.digital_and_scan(datum=None)
        pending, possible = self.verdicts()
        self.assertEqual(pending, [])
        self.assertEqual([set(v.shas) for v in possible], [{digital.sha256, scan.sha256}])
        self.assertEqual(possible[0].kind, PairVerdict.POSSIBLE)
        self.assertIn("Datum fehlt", possible[0].reason)

    def assert_only_possible(self, reason: str, digital_kw: dict, scan_kw: dict):
        self.digital_and_scan(digital_kw, **scan_kw)
        pending, possible = self.verdicts()
        self.assertEqual(pending, [])
        self.assertIn(reason, possible[0].reason)

    def test_other_frist_is_only_possible(self):
        self.assert_only_possible("andere Frist", dict(frist=dt.date(2026, 12, 20)), dict(frist=dt.date(2026, 12, 5)))

    def test_other_faellig_is_only_possible(self):
        self.assert_only_possible("anderes Fälligkeitsdatum", dict(faellig=dt.date(2026, 12, 20)),
                                  dict(faellig=dt.date(2026, 12, 5)))

    def test_other_page_count_is_only_possible(self):
        self.assert_only_possible("1 gegen 2 Seiten", dict(seiten=1), dict(seiten=2))

    def test_other_amount_or_conflicting_reference_is_nothing(self):
        self.digital_and_scan(betrag_cent=9999)
        self.assertEqual(self.verdicts(), ([], []))

    def test_conflicting_reference_is_nothing(self):
        self.digital_and_scan(referenzen=(Reference("Vertragsnummer", "V-777888"),))
        self.assertEqual(self.verdicts(), ([], []))


class LookAlikeTest(VersionsCase):
    """the review's counter-examples (B1): each pair is two papers - never linked, at most listed"""
    DAY = dt.date(2026, 10, 1)
    K = Reference("Kundennummer", "5550001234")

    def doc(self, text, date=DAY, sender="Beispielfunk GmbH", amount=3999, refs=(), title="Rechnung", **kw):
        n = len(self.repo.all())
        stored = self.put(f"%PDF look-alike {n} {text[-40:]}".encode(), slug="x", text=text, name=f"f{n}.pdf",
                          datum=date, absender=sender, titel=title, betrag_cent=amount, referenzen=tuple(refs), **kw)
        self.session()
        return stored

    def assert_not_linked(self):
        report = self.linker().listing()
        self.assertEqual(report.pending, [], [v.reason for v in report.pending])
        searched = self.linker().search()
        self.assertEqual(searched.pending, [])
        return report.possible

    def test_two_orders_of_one_shop_on_one_day(self):
        self.doc(telco("B-302-1234567", "01.10.2026", "Bestellung 1"), refs=(self.K,))
        self.doc(telco("B-302-7654321", "01.10.2026", "Bestellung 2"), refs=(self.K,))
        possible = self.assert_not_linked()
        self.assertIn("andere Zahlen", possible[0].reason)

    def test_monthly_invoices_with_the_same_extracted_date(self):
        refs = (self.K, Reference("Vertragsnummer", "9876543210"))
        self.doc(telco("R-2024-0011", "01.02.2024", "01.01.2024 - 31.01.2024"), refs=refs)
        self.doc(telco("R-2024-0012", "01.03.2024", "01.02.2024 - 29.02.2024"), refs=refs)
        self.assert_not_linked()

    def test_reminder_repeating_the_invoice(self):
        refs = (self.K, Reference("Rechnungsnummer", "R-2024-0011"))
        self.doc(telco("R-2024-0011", "01.02.2024", "Jan"), refs=refs)
        self.doc(telco("R-2024-0011", "01.02.2024", "Jan", title="Zahlungserinnerung",
                       extra="Leider konnten wir keinen Zahlungseingang feststellen. Bitte zahlen Sie bis 20.03.2024."),
                 refs=refs, title="Zahlungserinnerung")
        possible = self.assert_not_linked()
        self.assertIn("nur eines ist erinnerung", possible[0].reason)

    def test_credit_note_and_correction(self):
        inv = Reference("Rechnungsnummer", "R-2026-0815")
        self.doc(telco("R-2026-0815", "01.10.2026", "Bestellung"), refs=(inv,))
        self.doc(telco("G-2026-0815", "01.10.2026", "Bestellung", title="Gutschrift zur Rechnung R-2026-0815"),
                 refs=(Reference("Gutschriftnummer", "G-2026-0815"), inv), title="Gutschrift")
        self.doc(telco("R-2026-0815", "01.10.2026", "Bestellung", title="Rechnungskorrektur", amount="34,99"),
                 amount=None, refs=(inv,), title="Rechnungskorrektur")
        self.assert_not_linked()

    def test_yearly_invoices_with_one_datum(self):
        refs = (Reference("Versicherungsschein", "KV-100200300"),)
        self.doc(insurer("KV-100200300", "01.12.2025"), sender="Beispiel Versicherung", amount=31240, refs=refs)
        self.doc(insurer("KV-100200300", "01.12.2026"), sender="Beispiel Versicherung", amount=31240, refs=refs)
        self.assert_not_linked()

    def test_two_policies_reference_on_one_side_only(self):
        self.doc(insurer("KV-100200300", "01.12.2026"), sender="Beispiel Versicherung AG", amount=31240,
                 refs=(Reference("Versicherungsschein", "KV-100200300"),))
        self.doc(insurer("KV-100200399", "01.12.2026", plate="MU-CD 456"), sender="Beispiel Versicherung",
                 amount=31240)
        self.assert_not_linked()

    def test_one_letter_to_two_persons(self):
        self.doc(telco("R-2026-0815", "01.10.2026", "x", addressee="Erika Beispiel"))
        self.doc(telco("R-2026-0815", "01.10.2026", "x", addressee="Otto Beispiel"))
        possible = self.assert_not_linked()
        self.assertRegex(possible[0].reason, r"andere Wörter \((erika / otto|otto / erika)\)")

    def test_two_tickets_and_two_receipts(self):
        ticket = lambda time: (f"<!-- Seite 1 -->\nBeispielbus Verkehrsbetriebe\nEinzelfahrschein Erwachsener "
                               f"Preisstufe A\ngültig am 01.10.2026 ab {time} Uhr für eine Fahrt\nPreis 3,20 EUR\n")
        self.doc(ticket("08:15"), sender="Beispielbus", amount=320)
        self.doc(ticket("17:40"), sender="Beispielbus", amount=320)
        receipt = "Bäckerei Beispiel\nKaffee 2,40\nSumme 2,40 EUR\nDanke für Ihren Einkauf"
        self.doc(receipt, sender="Bäckerei Beispiel", amount=240)
        self.doc(receipt, sender="Bäckerei Beispiel", amount=240)
        possible = self.assert_not_linked()
        self.assertTrue(any("zu kurz" in v.reason for v in possible))

    def test_an_annotated_scan_is_still_the_same_paper(self):
        """words and numbers only on one side (a stamp, a note) are no contradiction"""
        self.doc(telco("R-2026-0815", "01.10.2026", "x"), refs=(self.K,))
        self.doc(telco("R-2026-0815", "01.10.2026", "x", extra="[handschriftlich: bezahlt am 12.10.2026]"),
                 refs=(self.K,))
        self.assertEqual(len(self.linker().listing().pending), 1)


class PiecesTest(VersionsCase):
    def test_sender_key(self):
        self.assertEqual(SenderKey.of("Beispiel-Versicherung AG"), "beispiel versicherung")
        self.assertTrue(SenderKey.matches(SenderKey.of("Müller & Co. KG"), SenderKey.of("Mueller")))
        self.assertTrue(SenderKey.matches(SenderKey.of("Beispiel"), SenderKey.of("Beispiel Service GmbH")))
        self.assertFalse(SenderKey.matches(SenderKey.of("Beispielwerke"), SenderKey.of("Beispiel")))
        self.assertFalse(SenderKey.matches("", ""))

    def test_similarity_ignores_line_breaks_and_markers(self):
        a = PaperText.of("<!-- Seite 1 -->\nEin Text mit 12345 und\nZeilen.")
        b = PaperText.of("Ein Text mit 12345 und Zeilen.")
        self.assertEqual(TextSimilarity.words(a, b), 1.0)
        self.assertEqual(TextSimilarity.numbers(a, b), 1.0)
        self.assertTrue(a.contains("12345und"))

    def test_numbers_are_full_dates_and_small_amounts(self):
        text = PaperText.of("<!-- Seite 1 -->\nam 01.10.2026 um 08:15 für 3,20 EUR, Nr. 7\n<!-- Seite 2 -->\nx")
        self.assertEqual(text.numbers, frozenset({"01.10.2026", "08:15", "3,20"}))
        self.assertEqual(text.pages, 2)

    def test_word_difference_pairs_misreads_but_not_numbers_or_names(self):
        diff = WordDifference.of(Counter(["kundenservice", "erika", "1001"]), Counter(["kundenserv1ce", "otto", "1005"]))
        self.assertEqual((diff.only_first, diff.only_second), (("1001", "erika"), ("1005", "otto")))
        self.assertTrue(diff.replaced)
        stamp = WordDifference.of(Counter(["rechnung"]), Counter(["rechnung", "eingegangen"]))
        self.assertFalse(stamp.replaced)
