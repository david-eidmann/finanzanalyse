"""'karten umbenennen': file and kuerzel, the inhaber of account cards, the signature folder."""
import unittest

from cards.form_case import FormCase
from papierkram.cards.card_error import CardError
from papierkram.cards.card_renamer import CardRenamer


class CardRenamerTest(FormCase):
    def test_person_with_holder_references_and_signatures(self):
        self.family()
        self.own_signatures("kuli")
        renamer = CardRenamer(self.store, self.signatures)
        rename = renamer.plan("ich", "hans")
        self.assertEqual([c.key for c in rename.holders], ["giro"])
        self.assertTrue(rename.signatures_moved)
        renamer.apply(rename)
        self.assertIsNone(self.store.find("ich"))
        self.assertEqual(self.store.get("hans").get("kuerzel"), "hans")
        self.assertEqual(self.store.get("giro").get("inhaber"), ["hans"])
        self.assertEqual(len(self.signatures.variants(self.store.get("hans"))), 1)
        self.assertFalse(self.signatures.folder("ich").exists())

    def test_account_and_refusals(self):
        self.family()
        renamer = CardRenamer(self.store, self.signatures)
        renamer.apply(renamer.plan("giro", "sparkasse_giro"))
        self.assertEqual(self.store.get("sparkasse_giro").get("bank_formular"), "Spk Erfundenland")
        for new in ("mutter", "Groß", "sparkasse_giro"):
            with self.subTest(new=new), self.assertRaises(CardError):
                renamer.plan("sparkasse_giro", new)


if __name__ == "__main__":
    unittest.main()
