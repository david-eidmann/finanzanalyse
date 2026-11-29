"""ArchiveSearch (the widening steps) and DeadlineList (open/closed, overdue)."""
import datetime as dt

from documents.archive.archive_case import ArchiveCase
from documents.archive.test_tag_service import CATALOG, content
from finanzanalyse.documents.akte_documents import AkteDocuments
from finanzanalyse.documents.archive.archive_search import ArchiveSearch
from finanzanalyse.documents.archive.deadline_list import DeadlineList
from finanzanalyse.documents.documents_error import DocumentsError


class ArchiveSearchTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.put(content(1), slug="pflanzen", titel="Lieferschein Stauden", absender="Beispiel Baumschule",
                 tags=("Pflanzen",), text="Lieferung von Stauden und Gräsern, Kundennummer K-000777.")
        self.put(content(2), slug="firma", titel="Gehaltsabrechnung", absender="Beispiel GmbH",
                 tags=("firma",), text="Abrechnung Oktober.")
        self.put(content(3), slug="mahnung", titel="Zahlungserinnerung", absender="Beispielwerke",
                 tags=("mahnung",), text="Bitte zahlen Sie die offene Rechnung über Strom.")
        self.put(content(4), slug="steuer", titel="Bescheid", absender="Finanzamt Beispielstadt",
                 tags=("amtliches",), text="Bescheid über Rechnung und Gebühren für Grundbesitz.")
        self.index().refresh(quiet=True)
        self.search = ArchiveSearch(self.repo, CATALOG)

    def found(self, text, tags=()):
        result = self.search.search(text, tags)
        return result.step, sorted(h.document.title for h in result.hits)

    def test_step_1_all_words_within_umfasst(self):
        result = self.search.search("Stauden Gräser*", ["arbeit"])
        self.assertEqual((result.step, [h.document.title for h in result.hits]), (1, ["Lieferschein Stauden"]))
        self.assertEqual(result.filter_notes, ["arbeit (mit gärtnerei, pflanzen, firma)"])
        self.assertIn("[", result.hits[0].snippet)
        self.assertEqual(self.found("Stauden"), (1, ["Lieferschein Stauden"]))

    def test_step_1_tags_only_lists_newest_first(self):
        self.assertEqual(self.found("", ["arbeit"]), (1, ["Gehaltsabrechnung", "Lieferschein Stauden"]))

    def test_step_2_any_word_as_prefix(self):
        self.assertEqual(self.found("Staud Oktober"), (2, ["Gehaltsabrechnung", "Lieferschein Stauden"]))
        self.assertEqual(self.found("Gehalt Strom", ["arbeit"]), (2, ["Gehaltsabrechnung"]))

    def test_step_3_related_tags(self):
        # 'Strom' is only in the mahnung, which is verwandt with rechnung
        result = self.search.search("Strom", ["rechnung"])
        self.assertEqual((result.step, result.tried), (3, [1, 2, 3]))
        self.assertEqual([h.document.title for h in result.hits], ["Zahlungserinnerung"])

    def test_step_4_tag_words_as_full_text(self):
        # nothing tagged rechnung/mahnung contains 'Gebühren'; the Bescheid mentions Rechnung in its text
        result = self.search.search("Gebühren", ["rechnung"])
        self.assertEqual((result.step, result.tried), (4, [1, 2, 3, 4]))
        self.assertIn("Bescheid", [h.document.title for h in result.hits])
        self.assertEqual(result.to_dict()["stufe_text"], "Schlagwörter als Volltext")

    def test_step_2_keeps_the_given_tag_filter(self):
        # 'Strom' is only in the untagged-for-arbeit mahnung: step 2 must not return it
        result = self.search.search("Gehalt Strom", ["arbeit"])
        self.assertEqual((result.step, [h.document.title for h in result.hits]), (2, ["Gehaltsabrechnung"]))

    def test_step_4_needs_the_tag_word_and_all_text_words(self):
        # nothing tagged firma mentions Strom, and no text contains both 'firma' and 'Strom'
        result = self.search.search("Strom", ["firma"])
        self.assertEqual((result.step, result.hits, result.tried), (None, [], [1, 2, 3, 4]))
        # with two text words, both must be there besides the tag word
        self.assertEqual(self.found("Gebühren Grundbesitz", ["rechnung"]), (4, ["Bescheid"]))
        self.assertEqual(self.found("Gebühren Stauden", ["rechnung"]), (None, []))

    def test_step_4_without_text_is_the_tag_word_alone(self):
        self.put(content(5), slug="notiz", titel="Notiz", tags=("haus",), text="Alles erledigt am Telefon.")
        self.put(content(6), slug="andere", titel="Andere Notiz", tags=("haus",), text="Noch offen.")
        self.index().refresh(quiet=True)
        result = self.search.search("", ["erledigt"])
        self.assertEqual((result.step, [h.document.title for h in result.hits]), (4, ["Notiz"]))

    def test_nothing_found(self):
        result = self.search.search("Raumschiff")
        self.assertEqual((result.step, result.hits, result.tried, result.step_label), (None, [], [1, 2], "nichts gefunden"))

    def test_umlauts_and_diacritics(self):
        self.assertEqual(self.found("graser"), (2, ["Lieferschein Stauden"]))
        self.assertEqual(self.found("GEBÜHREN"), (1, ["Bescheid"]))

    def test_odd_input_does_not_crash(self):
        for text in ('"', '"Stauden', 'Stauden"', "AND", "OR NOT", "NEAR(", "K-000777", "*", "-", "a:b",
                     "(Stauden)", "^Stauden", "Stauden*", "'", "{x}", "x OR", "ÄÖÜß", "€ 12,50"):
            with self.subTest(text=text):
                try:
                    self.search.search(text)
                except DocumentsError as e:
                    self.assertIn("Suchwörter", str(e))
        self.assertEqual(self.found("K-000777"), (1, ["Lieferschein Stauden"]))

    def test_no_words_and_no_tags_is_an_error(self):
        with self.assertRaises(DocumentsError):
            self.search.search("  ")


class DeadlineListTest(ArchiveCase):
    TODAY = dt.date(2026, 12, 10)

    def docs(self):
        self.index().refresh(quiet=True)
        return self.repo.all()

    def test_open_closed_and_overdue(self):
        d = dt.date
        self.put(content(1), slug="frist-offen", frist=d(2026, 12, 15), frist_text="Widerspruch",
                 handlungsbedarf="prüfen")
        self.put(content(2), slug="frist-erledigt", frist=d(2026, 12, 1), tags=("erledigt",))
        self.put(content(3), slug="faellig-ueber", faellig=d(2026, 12, 1), betrag_cent=12345)
        self.put(content(4), slug="faellig-bezahlt", faellig=d(2026, 12, 1), tags=("Bezahlt",))
        self.put(content(5), slug="faellig-erledigt", faellig=d(2026, 12, 1), tags=("erledigt",))
        self.put(content(6), slug="nur-tun", handlungsbedarf="anrufen")
        self.put(content(7), slug="nur-tun-erledigt", handlungsbedarf="anrufen", tags=("erledigt",))
        self.put(content(8), slug="nichts")
        docs = self.docs()
        open_ = DeadlineList.of(docs, self.TODAY)
        self.assertEqual([(e.document.file_name.split("_")[1], e.kind, e.overdue) for e in open_],
                         [("faellig-ueber", "faellig", True), ("frist-offen", "frist", False),
                          ("nur-tun", "handlungsbedarf", False)])
        self.assertEqual(open_[0].text, "zahlen: 123,45 €")
        self.assertEqual(open_[1].text, "Widerspruch - prüfen")
        every = DeadlineList.of(docs, self.TODAY, include_closed=True)
        self.assertEqual(len(every), 7)
        self.assertEqual(sum(e.closed for e in every), 4)
        self.assertEqual({e.state for e in every if e.closed}, {"erledigt"})
        self.assertFalse(any(e.overdue for e in every if e.closed), "closed entries are never overdue")
        self.assertEqual(DeadlineList.of(docs, dt.date(2026, 11, 1))[0].overdue, False)
        self.assertEqual(self.repo.open_deadlines(self.TODAY), open_)

    def test_dates_long_before_intake_are_lapsed_recent_ones_stay_open(self):
        d = dt.date
        intake = d(2026, 11, 20)
        grace = DeadlineList.INTAKE_GRACE_DAYS
        # a 2024 invoice filed in 2026: lapsed at intake - not open, not overdue, never 'erledigt'
        self.put(content(1), slug="alte-rechnung", eingang=intake, faellig=d(2024, 3, 1), betrag_cent=5000,
                 frist=d(2024, 4, 1), frist_text="Widerspruch")
        # due on the intake day and after it: open (overdue measured against today)
        self.put(content(2), slug="am-eingang", eingang=intake, faellig=intake)
        self.put(content(3), slug="danach", eingang=intake, frist=d(2026, 12, 20), frist_text="Antwort")
        # a reminder that arrived after its due date: open and overdue - it must not vanish
        self.put(content(4), slug="mahnung", eingang=intake, faellig=d(2026, 11, 1), frist=d(2026, 11, 5),
                 handlungsbedarf="sofort zahlen")
        # the edge of the grace period: exactly grace days before eingang is open, one more is lapsed
        self.put(content(5), slug="grenze", eingang=intake, frist=intake - dt.timedelta(days=grace))
        self.put(content(6), slug="jenseits", eingang=intake, frist=intake - dt.timedelta(days=grace + 1),
                 handlungsbedarf="nachfragen")
        docs = self.docs()
        open_ = DeadlineList.of(docs, self.TODAY)
        self.assertEqual([(e.document.file_name.split("_")[1], e.kind, e.date, e.overdue, e.text) for e in open_],
                         [("grenze", "frist", intake - dt.timedelta(days=grace), True, "Frist"),
                          ("mahnung", "faellig", d(2026, 11, 1), True, "zahlen"),
                          ("mahnung", "frist", d(2026, 11, 5), True, "sofort zahlen"),
                          ("am-eingang", "faellig", intake, True, "zahlen"),
                          ("danach", "frist", d(2026, 12, 20), False, "Antwort"),
                          ("jenseits", "handlungsbedarf", None, False, "nachfragen")])
        every = DeadlineList.of(docs, self.TODAY, include_closed=True)
        lapsed = [e for e in every if e.lapsed]
        self.assertEqual(sorted((e.document.file_name.split("_")[1], e.kind) for e in lapsed),
                         [("alte-rechnung", "faellig"), ("alte-rechnung", "frist"), ("jenseits", "frist")])
        self.assertTrue(all(e.closed and not e.overdue and not e.done for e in lapsed))
        self.assertEqual({e.state for e in lapsed}, {"bei Eingang verstrichen"})
        self.assertEqual(lapsed[0].to_dict()["status"], "bei Eingang verstrichen")
        self.assertFalse(lapsed[0].to_dict()["erledigt"])
        self.assertEqual(len(every), 9)
        # the intake report names the lapsed ones as well
        self.assertEqual(len(DeadlineList.for_intake(docs, self.TODAY)), 9)
        # the Akte view (frist entries only) follows the same rule
        self.assertEqual([e.document.file_name.split("_")[1] for e in AkteDocuments("x", docs).open_deadlines(self.TODAY)],
                         ["grenze", "mahnung", "danach"])
