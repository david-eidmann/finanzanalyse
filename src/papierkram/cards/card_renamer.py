"""'karten umbenennen ALT NEU': a card gets a new kuerzel - the file is written under the new name (kuerzel inside
changed), account cards naming a renamed person as holder (inhaber) follow, the signature folder of a person moves
along, then the old file goes. Everything is checked before the first write (CardEditor's checks across cards)."""
from __future__ import annotations

from .card_error import CardError
from .card_field import CardField
from .card_rename import CardRename
from .card_store import CardStore
from .card_validator import CardValidator
from .signature.signature_store import SignatureStore


class CardRenamer:
    def __init__(self, store: CardStore, signatures: SignatureStore):
        self.store = store
        self.signatures = signatures

    def plan(self, name: str, new_key: str) -> CardRename:
        cards = self.store.all()
        card = self.store.get(name)
        if not CardField.KUERZEL.match(new_key):
            raise CardError(f"{new_key!r} ist kein gültiges Kürzel (Kleinbuchstaben a-z, Ziffern, '_', höchstens 40 "
                            "Zeichen)")
        if new_key == card.key:
            raise CardError(f"die Karte heißt schon {new_key!r}")
        taken = next((c for c in cards if c.key == new_key), None)
        if taken is not None:
            raise CardError(f"das Kürzel {new_key!r} hat schon {taken.path}")
        if self.signatures.has_folder(new_key):
            raise CardError(f"{self.signatures.folder(new_key)} gibt es schon - erst klären, wem er gehört")
        renamed = CardValidator(card.schema).card({**card.values, "kuerzel": new_key},
                                                  self.store.path_for(card.schema, new_key), card.comments)
        holders = []
        if card.kind == "person":
            for account in cards:
                owners = account.get("inhaber") or []
                if account.kind == "konto" and card.key in owners:
                    raw = {**account.values, "inhaber": [new_key if k == card.key else k for k in owners]}
                    holders.append(CardValidator(account.schema).card(raw, account.path, account.comments))
        changed = {c.key: c for c in holders}
        CardStore.check_unique([renamed, *(changed.get(c.key, c) for c in cards if c.key != card.key)])
        return CardRename(card, renamed, holders, self.signatures.has_folder(card.key))

    def apply(self, rename: CardRename) -> None:
        self.store.save(rename.new)
        for account in rename.holders:
            self.store.save(account)
        if rename.signatures_moved:
            self.signatures.rename(rename.old.key, rename.new.key)
        self.store.delete(rename.old)
