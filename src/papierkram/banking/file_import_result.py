"""What the import of one file did - for Gunnar (German lines) and for agents (dict/JSON)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass
class FileImportResult:
    IMPORTED, KNOWN, REJECTED, SKIPPED = "importiert", "bereits importiert", "abgelehnt", "übersprungen"
    WOULD_IMPORT = "würde importiert"   # ImportService.preview: parsed and checked, nothing written

    file_name: str
    status: str
    reason: str | None = None          # why it was rejected or skipped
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
    unconfirmed: int = 0               # bookings of the account an export covering their day does not list
    stored_path: str | None = None
    archive_restored: bool = False
    warnings: list[str] = dataclasses.field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status != self.REJECTED

    @property
    def skipped(self) -> bool:
        """no bank file (e.g. a letter as PDF): not a failure, nothing imported, nothing archived"""
        return self.status == self.SKIPPED

    @property
    def stored(self) -> bool:
        """the file is in the archive (imported now or known from before)"""
        return self.status in (self.IMPORTED, self.KNOWN)

    @property
    def known(self) -> int:
        return self.same_text + self.same_amount

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    def _reason_without_name(self) -> str:
        """the importers prefix their messages with the file name; the line already starts with it"""
        reason = self.reason or ""
        prefix = f"{self.file_name}: "
        return reason[len(prefix):] if reason.startswith(prefix) else reason

    def lines(self) -> list[str]:
        if self.status == self.REJECTED:
            return [f"{self.file_name}: abgelehnt - {self._reason_without_name()}"]
        if self.status == self.SKIPPED:
            return [f"{self.file_name}: übersprungen - keine Bankdatei ({self._reason_without_name()})"]
        if self.status == self.KNOWN:
            text = f"{self.file_name}: bereits importiert ({self.account}), nichts geändert"
            return [text + ("; fehlende Archivkopie wiederhergestellt" if self.archive_restored else "")]
        if self.status == self.WOULD_IMPORT:
            return [f"{self.file_name}: würde importiert ({self.format}, {self.rows} Buchungen"
                    + (f", {self.balances} Kontostand/-stände" if self.balances else "") + ")"]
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
