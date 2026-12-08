"""Form spellings of card values (CardFormatter)."""
import unittest

from cards.card_case import NEW_IBAN, OLD_IBAN, CardCase
from papierkram.cards.card_error import CardError
from papierkram.cards.card_formatter import CardFormatter


class CardFormatterTest(CardCase):
    def setUp(self):
        super().setUp()
        self.father = self.person(titel="Dr.", weitere_vornamen="Peter", geburtsdatum="1950-03-01",
                                  strasse="Musterweg", hausnummer="3a", plz="12345", ort="Musterstadt")
        self.giro = self.account(iban=NEW_IBAN, alte_iban=[OLD_IBAN], inhaber=["vater"])
        self.f = CardFormatter(self.store.all())

    def test_dates(self):
        self.assertEqual(self.f.value(self.father, "geburtsdatum"), "1950-03-01")
        self.assertEqual(self.f.value(self.father, "geburtsdatum", "tt.mm.jjjj"), "01.03.1950")
        self.assertEqual(self.f.value(self.father, "geburtsdatum", "ttmmjjjj"), "01031950")

    def test_ibans(self):
        self.assertEqual(self.f.value(self.giro, "iban"), NEW_IBAN)
        grouped = self.f.value(self.giro, "iban", "gruppen")
        self.assertEqual(grouped.replace(" ", ""), NEW_IBAN)
        self.assertEqual(len(grouped.split(" ")[0]), 4)
        masked = self.f.value(self.giro, "iban", "maskiert")
        self.assertTrue(masked.startswith(NEW_IBAN[:4] + " ****"))
        self.assertTrue(masked.replace(" ", "").endswith(NEW_IBAN[-4:]))
        self.assertEqual(self.f.value(self.giro, "alte_iban", "kompakt"), OLD_IBAN)

    def test_derived(self):
        self.assertEqual(self.f.value(self.father, "name"), "Hans Muster")
        self.assertEqual(self.f.value(self.father, "name_voll"), "Dr. Hans Peter Muster")
        self.assertEqual(self.f.value(self.father, "name_komma"), "Muster, Hans")
        self.assertEqual(self.f.value(self.father, "anschrift_zeile"), "Musterweg 3a, 12345 Musterstadt")
        self.assertEqual(self.f.value(self.father, "anschrift"), "Dr. Hans Peter Muster\nMusterweg 3a\n12345 Musterstadt")
        self.assertEqual(self.f.value(self.giro, "inhaber_namen"), "Hans Muster")

    def test_errors(self):
        with self.assertRaisesRegex(CardError, "erlaubt: iso"):
            self.f.value(self.father, "geburtsdatum", "gruppen")
        with self.assertRaisesRegex(CardError, "nur eine Schreibweise"):
            self.f.value(self.father, "vorname", "iso")
        with self.assertRaisesRegex(CardError, "ist auf der Karte 'vater' leer"):
            self.f.value(self.father, "steuer_id")
        with self.assertRaisesRegex(CardError, "gibt es auf der Karte 'vater' nicht"):
            self.f.value(self.father, "schuhgroesse")


if __name__ == "__main__":
    unittest.main()
