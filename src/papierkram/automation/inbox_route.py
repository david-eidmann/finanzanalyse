"""Where one file of the inbox goes (or went) - a line of 'papierkram eingang' and its JSON entry."""
from __future__ import annotations

import dataclasses
from decimal import Decimal


@dataclasses.dataclass(frozen=True)
class InboxRoute:
    # the ways, in the order the report shows them, and their German group titles
    BANK, BANK_STAYS, API, LOCAL, KNOWN, WAITING, SCAN, STAYS = (
        "bank", "bank_bleibt", "archiv_api", "archiv_lokal", "schon_im_archiv", "wartet", "scan_stapel", "bleibt")
    ORDER = (BANK, API, LOCAL, KNOWN, WAITING, SCAN, BANK_STAYS, STAYS)
    TITLES = {BANK: "Bankimport", API: "ins Archiv über die API", LOCAL: "ins Archiv ohne API (lokal)",
              KNOWN: "schon im Archiv", WAITING: "wartet auf den nächsten Lauf",
              SCAN: "Scan-Stapel - wird von 'papierkram scan lauf' verarbeitet",
              BANK_STAYS: "bleibt liegen - Bankdatei, nie ans Archiv", STAYS: "bleibt liegen"}

    file: str                         # as shown ('inbox/scan.pdf', 'inbox/dokumente/brief.pdf')
    route: str                        # one of ORDER
    reason: str = ""                  # why it stays or waits; the format of a bank file
    estimated_usd: Decimal | None = None
    removed: bool = False             # a run: the file has left the inbox

    @classmethod
    def title(cls, route: str, dry_run: bool) -> str:
        title = cls.TITLES[route]
        return f"{title}, wird aus dem Eingang genommen" if dry_run and route == cls.KNOWN else title

    def to_dict(self) -> dict:
        return {"datei": self.file, "weg": self.route, "grund": self.reason or None,
                "geschaetzt_usd": str(self.estimated_usd) if self.estimated_usd is not None else None,
                "entfernt": self.removed}
