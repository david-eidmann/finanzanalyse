"""Matching texts against the cards (CardSearch)."""
import unittest

from cards.card_case import NEW_IBAN, OLD_IBAN, OTHER_IBAN, CardCase
from papierkram.cards.card_search import CardSearch


class CardSearchTest(CardCase):
    def setUp(self):
        super().setUp()
        self.person("vater", vorname="Jürgen", weitere_vornamen="Peter", nachname="Müller-Brandt",
                    aliase=["J. Müller"])
        self.person("mutter", vorname="Erika", nachname="Müller-Brandt", geburtsname="Beispiel", rolle="mutter")
        self.account("giro", iban=NEW_IBAN, alte_iban=[OLD_IBAN], inhaber=["vater"])
        self.account("spar", kontonummer="99887766", blz="12345678")

    def find(self, text):
        return {m.card.key: m for m in CardSearch(self.store.all()).find(text)}

    def test_names_in_both_orders_with_folding(self):
        for text in ("Herrn Juergen Mueller-Brandt", "MÜLLER-BRANDT, JÜRGEN PETER", "Jürgen Peter Müller Brandt"):
            with self.subTest(text=text):
                hit = self.find(text)["vater"]
                self.assertEqual(hit.strength, "stark")
        self.assertEqual(self.find("Erika Beispiel")["mutter"].reason, "Vorname und Geburtsname")
        self.assertEqual(self.find("gez. J. Müller")["vater"].reason, "Alias 'J. Müller'")

    def test_first_name_alone_is_weak_and_whole_words_only(self):
        hit = self.find("Liebe Erika, anbei die Unterlagen")["mutter"]
        self.assertEqual((hit.strength, hit.reason), ("schwach", "nur Vorname"))
        self.assertEqual(self.find("Erikas Garten, Müllerbrandtstraße"), {})

    def test_accounts_by_iban_old_iban_and_number(self):
        spaced = " ".join(OLD_IBAN[i:i + 4] for i in range(0, 22, 4))
        self.assertEqual(self.find(f"Lastschrift von {spaced}")["giro"].reason, "alte IBAN")
        self.assertEqual(self.find(f"IBAN: {NEW_IBAN.lower()}")["giro"].reason, "IBAN")
        self.assertEqual(self.find("Konto 99887766, BLZ 123 45678")["spar"].strength, "schwach")
        self.assertEqual(self.find("Konto 0099887766 bei BLZ 12345678")["spar"].reason, "Kontonummer mit BLZ")
        self.assertEqual(self.find("Konto 4711 BLZ 87654321")["giro"].reason, "Kontonummer mit BLZ")
        self.assertNotIn("spar", self.find(f"Überweisung an {OTHER_IBAN[:10]}"))

    def test_same_name_twice_is_ambiguous(self):
        self.person("onkel", vorname="Jürgen", nachname="Müller-Brandt", rolle="onkel")
        found = self.find("Jürgen Müller-Brandt")
        self.assertTrue(found["vater"].ambiguous and found["onkel"].ambiguous)
        self.assertFalse(self.find("Jürgen Peter Müller-Brandt")["vater"].ambiguous)

    def test_order_strong_first(self):
        keys = [m.card.key for m in CardSearch(self.store.all()).find(f"Erika und {NEW_IBAN}")]
        self.assertEqual(keys, ["giro", "mutter"])


if __name__ == "__main__":
    unittest.main()
