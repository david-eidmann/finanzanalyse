"""What the import of one file did - for Gunnar (German lines) and for agents (dict/JSON)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass
class FileImportResult:
    IMPORTED, KNOWN, REJECTED = "importiert", "bereits importiert", "abgelehnt"

    file_name: str
    status: str
    reason: str | None = None          # why it was rejected
    account: str | None = None         # 'Girokonto Sparkasse 12345678'
    account_created: bool = False
    format: str | None = None
    rows: int = 0                      # final bookings in the file
    new: int = 0
    same_text: int = 0                 # already known, same text
    same_amount: int = 0               # already known (day + amount), text differs
    content_updated: int = 0           # known bookings that took this file's fields (better source)
    pending: int = 0                   # 'vorgemerkt', not stored
    balances: int = 0
    invalid_value_dates: int = 0
    transfers_linked: int = 0
    stored_path: str | None = None
    archive_restored: bool = False
    warnings: list[str] = dataclasses.field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status != self.REJECTED

    @property
    def known(self) -> int:
        return self.same_text + self.same_amount

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    def lines(self) -> list[str]:
        if self.status == self.REJECTED:
            return [f"{self.file_name}: abgelehnt - {self.reason}"]
        if self.status == self.KNOWN:
            text = f"{self.file_name}: bereits importiert ({self.account}), nichts geändert"
            return [text + ("; fehlende Archivkopie wiederhergestellt" if self.archive_restored else "")]
        head = f"{self.file_name}: {self.account}" + (" (neu angelegt)" if self.account_created else "")
        lines = [head,
                 f"  {self.rows} Buchungen: {self.new} neu, {self.known} bereits bekannt"
                 + (f" (davon {self.same_amount} mit abweichendem Text)" if self.same_amount else "")
                 + (f", {self.pending} vorgemerkt übersprungen" if self.pending else "")]
        if self.content_updated:
            lines.append(f"  {self.content_updated} bekannte Buchungen haben die Felder dieser Datei übernommen "
                         "(bessere oder neuere Quelle)")
        if self.balances:
            lines.append(f"  {self.balances} Kontostand/-stände für den Saldenabgleich")
        if self.invalid_value_dates:
            lines.append(f"  {self.invalid_value_dates} ungültige Valuta (z. B. 30.02.) als Text behalten")
        if self.transfers_linked:
            lines.append(f"  {self.transfers_linked} Umbuchungen zwischen eigenen Konten erkannt")
        lines.extend(f"  Achtung: {w}" for w in self.warnings)
        lines.append(f"  abgelegt unter {self.stored_path}")
        return lines
