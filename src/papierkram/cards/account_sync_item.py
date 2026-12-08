"""What 'karten konten-abgleich' does (or would do) with one account of the database."""
from __future__ import annotations

import dataclasses

from .card import Card


@dataclasses.dataclass
class AccountSyncItem:
    NEW = "neu"
    CHANGED = "geaendert"
    UNCHANGED = "unveraendert"

    db_account: str               # account.storage_key
    label: str                    # 'Girokonto Sparkasse 4711'
    status: str                   # NEW | CHANGED | UNCHANGED
    card: Card                    # the card as it is (or will be) written
    changed: list[str] = dataclasses.field(default_factory=list)   # fields set or changed
    notes: list[str] = dataclasses.field(default_factory=list)     # differences kept as Gunnar set them

    def as_json(self) -> dict:
        return {"db_konto": self.db_account, "konto": self.label, "status": self.status, "kuerzel": self.card.key,
                "datei": str(self.card.path), "geaendert": self.changed, "hinweise": self.notes}
