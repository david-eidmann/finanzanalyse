"""The pseudonymiser on its own (documents/pseudonym): round trip (mask -> answer -> reveal), the spelling
variants of a listed term, the patterns against dates, amounts and years, unknown placeholders and guessed
terms in an answer, a broken term list and an internal error (fail closed). Invented names only."""
import json
import unittest
from unittest import mock

from papierkram.core.config import Config
from papierkram.documents.pseudonym.placeholder import Placeholder as P
from papierkram.documents.pseudonym.pseudonym_answer_error import PseudonymAnswerError
from papierkram.documents.pseudonym.pseudonym_error import PseudonymError
from papierkram.documents.pseudonym.pseudonym_session import PseudonymSession
from papierkram.documents.pseudonym.pseudonym_terms import PseudonymTerms
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser

TERMS = {P.FIRST_NAME: ("Tilda",), P.FAMILY_NAME: ("Beispielmann",), P.PERSON: ("Konrad", "Jörg-Ölmann"),
         P.PLACE: ("Musterstraße", "64999", "Beispielstadt", "Am Weinberg"), P.COMPANY: ("Fabelwerk GmbH",),
         P.TERM: ("fabel-domain.example",)}


def session():
    return Pseudonymiser(PseudonymTerms(TERMS)).session("Test")


class RoundTripTest(unittest.TestCase):
    TEXT = ("Von: Konrad Beispielmann <konrad.beispielmann@web.example>\n"
            "Betreff: Rechnung Nr. RE-2026-004711 für Tilda\n"
            "Beispielmann, Konrad - Musterstraße 12, 64999 Beispielstadt\n"
            "IBAN DE89 3704 0044 0532 0130 00, Tel. 06151 123456\n")

    def test_masked_text_holds_no_term_and_maps_back_exactly(self):
        s = session()
        masked = s.mask(self.TEXT)
        for term in ("Konrad", "Beispielmann", "Tilda", "Musterstraße", "64999", "Beispielstadt", "konrad.",
                     "RE-2026-004711", "DE89", "123456"):
            self.assertNotIn(term.casefold(), masked.casefold(), term)
        self.assertIn("[PERSON-1] [NACHNAME-1]", masked)
        self.assertIn("[NACHNAME-1], [PERSON-1]", masked, "the same name, the same placeholder")
        self.assertIn("@web.example", masked, "the domain stays readable")
        self.assertEqual(s.reveal(masked), self.TEXT)
        self.assertEqual(s.replacements, 12)

    def test_answer_fields_are_revealed(self):
        s = session()
        s.mask(self.TEXT)
        answer = {"titel": "Rechnung Nr. [NUMMER-1] für [VORNAME-1]", "absender": "PERSON-1",
                  "referenzen": [{"art": "Rechnungsnummer", "wert": "<NUMMER-1>"}], "tags": ["rechnung"],
                  "betrag_cent": 1234}
        revealed = json.loads(s.reveal_json(json.dumps(answer)))
        self.assertEqual(revealed["titel"], "Rechnung Nr. RE-2026-004711 für Tilda")
        self.assertEqual(revealed["absender"], "Konrad", "a placeholder without brackets is still found")
        self.assertEqual(revealed["referenzen"][0]["wert"], "RE-2026-004711", "the brackets the model wrote go")
        self.assertEqual((revealed["tags"], revealed["betrag_cent"]), (["rechnung"], 1234))

    def test_numbering_is_per_call(self):
        first, second = session(), session()
        self.assertEqual(first.mask("Konrad"), second.mask("Konrad"))
        self.assertEqual(second.mask("Tilda und Konrad"), "[VORNAME-1] und [PERSON-1]")

    def test_a_literal_placeholder_in_the_text_comes_back_unchanged(self):
        s = session()
        text = "Vorlage: [PERSON-1] einsetzen, Konrad"
        masked = s.mask(text)
        self.assertNotIn("[PERSON-1] einsetzen", masked)
        self.assertEqual(s.reveal(masked), text)


class VariantTest(unittest.TestCase):
    def test_variants_of_a_listed_term(self):
        cases = {"KONRAD": True, "Beispielmanns Haus": True, "Tilda's Zeugnis": True, "Tilda’s": True,
                 "Joerg-Oelmann": True, "Jörg Ölmann": True, "Musterstr. 3": True, "Musterstrasse 3": True,
                 "Muster-Straße 3": True, "Am\nWeinberg 4": True, "Fabelwerk  GmbH": True, "Atomkonradstrom": False,
                 "Tildas": True, "mail@fabel-domain.example": True, "Kondrad": False}
        for text, hit in cases.items():
            with self.subTest(text):
                s = session()
                masked = s.mask(text)
                self.assertEqual(masked != text, hit, masked)
                self.assertEqual(s.reveal(masked), text)

    def test_every_spelling_of_a_term_gets_one_placeholder_a_wildcard_term_one_per_word(self):
        s = session()
        self.assertEqual(s.mask("Konrad BEISPIELMANN, Musterstr. 3 / beispielmann, KONRAD, Musterstrasse 3"),
                         "[PERSON-1] [NACHNAME-1], [ORT-1] 3 / [NACHNAME-1], [PERSON-1], [ORT-1] 3")
        self.assertEqual(s.reveal("[NACHNAME-1]"), "BEISPIELMANN", "the spelling seen first")
        wild = Pseudonymiser.from_config(Config.from_dict({"privat": {"nur_lokal": ["Tom*"]}})).session("Test")
        self.assertEqual(wild.mask("Tomas, Tomke, TOMAS"), "[VORNAME-1], [VORNAME-2], [VORNAME-3]")

    def test_lenient_reveal_keeps_an_unknown_placeholder_and_lists_it(self):
        s = session()
        s.mask("Konrad")
        data = s.reveal_data({"a": ["[PERSON-1] und [PERSON-4]", "NUMMER-2"]}, strict=False)
        self.assertEqual(data, {"a": ["Konrad und [PERSON-4]", "NUMMER-2"]})
        self.assertEqual(s.unknown, ["PERSON-4", "NUMMER-2"])
        with self.assertRaises(PseudonymAnswerError):
            s.reveal_data({"a": "[PERSON-4]"})

    def test_genitive_s_stays_outside(self):
        self.assertEqual(session().mask("Beispielmanns Auto"), "[NACHNAME-1]s Auto")

    def test_private_names_count_as_terms(self):
        config = Config.from_dict({"privat": {"nur_lokal": ["Tilda", "Tom*"], "familienname": "Beispielmann"},
                                   "pseudonym": {"personen": ["Konrad"]}})
        s = Pseudonymiser.from_config(config).session("Test")
        self.assertEqual(s.mask("Tomas, Tilda Beispielmann, Konrad"),
                         "[VORNAME-1], [VORNAME-2] [NACHNAME-1], [PERSON-1]")


class PatternTest(unittest.TestCase):
    def masked(self, text: str) -> str:
        return Pseudonymiser().session("Test").mask(text)

    def test_readable_stays(self):
        for text in ("Frist 31.12.2026", "am 2026-12-02 um 14:30", "Betrag 1.234,56 EUR", "12,34 €", "19 %",
                     "Jahr 2025/2026", "Zeile 1234.5", "20.000 Euro", "Vertrag 4711", "im Jahr 2026", "03/2027",
                     "Seite 3 von 12", "PLZ fehlt", "ab 01.01.2027 gilt 7,5 %", "Kapitel 2.3.1"):
            with self.subTest(text):
                self.assertEqual(self.masked(text), text)

    def test_identifiers_are_masked(self):
        cases = {"IBAN DE89370400440532013000": P.IBAN, "IBAN DE89 3704 0044 0532 0130 00 BIC COBADEFFXXX": P.BIC,
                 "Tel. 06151 123456": P.PHONE, "+49 170 1234567": P.PHONE, "Fax: 06151/98765": P.PHONE,
                 "Steuernummer 013/815/08153": P.TAX, "Steuer-ID 12 345 678 901": P.TAX,
                 "SV-Nr. 12 150485 M 123": P.SOCIAL, "KV-Nr. A123456789": P.HEALTH, "geb. 15.04.1985": P.BIRTH,
                 "Geburtsdatum: 1985-04-15": P.BIRTH, "Kennzeichen DA-X 1818": P.PLATE,
                 "Versicherungsschein VS-2026-004711": P.NUMBER, "Kundennummer: 4711": P.NUMBER,
                 "Policennr. 123 456 789 01": P.NUMBER, "Konto 1234567890": P.NUMBER,
                 "Mail an max.muster@example.org": P.MAIL}
        for text, kind in cases.items():
            with self.subTest(text):
                self.assertIn(f"[{kind}-1]", self.masked(text))

    def test_plain_dates_after_other_labels_stay(self):
        self.assertEqual(self.masked("Rechnungsdatum: 12.03.2026, Rechnungsbetrag: 123,45"),
                         "Rechnungsdatum: 12.03.2026, Rechnungsbetrag: 123,45")


class AnswerCheckTest(unittest.TestCase):
    def test_unknown_placeholder_is_refused(self):
        s = session()
        s.mask("Konrad")
        with self.assertRaises(PseudonymAnswerError) as caught:
            s.reveal_json(json.dumps({"titel": "Brief an [PERSON-2]"}))
        self.assertNotIn("Konrad", str(caught.exception))

    def test_a_term_the_call_did_not_send_is_a_notice(self):
        s = session()
        s.mask("Sehr geehrte Damen und Herren")
        with self.assertLogs("papierkram.documents.pseudonym", "WARNING") as logged:
            revealed = s.reveal_json(json.dumps({"absender": "Fabelwerk GmbH", "titel": "Fabelwerk"}))
        self.assertEqual(json.loads(revealed)["absender"], "Fabelwerk GmbH", "the answer is kept")
        self.assertEqual(["FIRMA"], s.unsent, "once per kind and call")
        notices = PseudonymSession.notices(s.unsent + ["FIRMA"])
        self.assertEqual(1, len(notices))
        self.assertIn("(Art FIRMA)", notices[0])
        self.assertIn("2 Antwort(en)", notices[0])
        self.assertNotIn("Fabelwerk", notices[0] + "".join(logged.output))

    def test_no_json_is_left_to_the_parser(self):
        self.assertEqual(session().reveal_json("kein json"), "kein json")


class FailClosedTest(unittest.TestCase):
    def test_broken_settings_refuse_every_session(self):
        for bad in ({"pseudonym": {"personen": "Konrad"}}, {"pseudonym": {"unbekannt": []}},
                    {"pseudonym": {"personen": ["*"]}}, {"privat": {"nur_lokal": [""]}},
                    {"pseudonym": {"familiengespraeche_zur_api": "ja"}}):
            with self.subTest(bad):
                pseudonymiser = Pseudonymiser.from_config(Config.from_dict(bad))
                self.assertTrue(pseudonymiser.broken)
                with self.assertRaises(PseudonymError):
                    pseudonymiser.session("Test")
                self.assertFalse(PseudonymTerms.switch_on(Config.from_dict(bad)))

    def test_an_internal_error_is_a_pseudonym_error(self):
        s = session()
        with mock.patch.object(PseudonymSession, "mask", side_effect=RuntimeError("kaputt")):
            with self.assertRaises(PseudonymError):
                Pseudonymiser.mask_all(s, ("Konrad",))

    def test_missing_table_means_patterns_only_and_switch_off(self):
        config = Config.from_dict({})
        self.assertEqual(Pseudonymiser.from_config(config).term_count, 0)
        self.assertFalse(PseudonymTerms.switch_on(config))
        self.assertTrue(PseudonymTerms.switch_on(Config.from_dict(
            {"pseudonym": {"familiengespraeche_zur_api": True}})))


if __name__ == "__main__":
    unittest.main()
