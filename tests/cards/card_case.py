"""Test base of the cards module: a card store below the temp dir and invented IBANs with a valid checksum."""
from papierkram.banking.iban import Iban
from papierkram.cards.card_editor import CardEditor
from papierkram.cards.card_store import CardStore
from support.scratch_dirs import TempDirTestCase

# invented bank codes and account numbers; the IBANs get a correct mod-97 checksum
OLD_IBAN = Iban.from_german("12345678", "4711")
NEW_IBAN = Iban.from_german("87654321", "4711")
OTHER_IBAN = Iban.from_german("12345678", "99887766")


class CardCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.store = CardStore(self.tmp / "karten")
        self.editor = CardEditor(self.store)

    def person(self, key="vater", **values):
        base = {"vorname": "Hans", "nachname": "Muster", "rolle": "vater"}
        return self.editor.create("person", key, {**base, **values})

    def account(self, key="erfundenbank_giro", **values):
        return self.editor.create("konto", key, values)
