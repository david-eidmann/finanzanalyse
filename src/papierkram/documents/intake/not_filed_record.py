"""What a run did to the list 'nicht aufgenommen' (NotFiledRun) - for the report: whether it refreshed
the list (a preview may not: another archive run holds the lock, the database is busy), how many
entries it wrote, how many entries the list shows now (gescheitert / ausgelassen) and the command that
shows them. JSON 'nicht_aufgenommen', and the last line of the text report."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class NotFiledRecord:
    COMMAND = "papierkram dokumente nicht-aufgenommen"

    real_run: bool
    refreshed: bool
    written: int = 0                    # entries of this run (upserted)
    failed: int | None = None           # visible on the list now (None: not read)
    left_out: int | None = None
    problem: str | None = None          # why the list was not refreshed

    @property
    def lost(self) -> bool:
        """a real run could not write the list: what it did not archive is not recorded"""
        return self.real_run and not self.refreshed

    def line(self) -> str:
        counts = (f"{self.failed} gescheitert, {self.left_out} ausgelassen" if self.failed is not None
                  else "Anzahl nicht lesbar")
        if self.refreshed:
            head = "Nicht aufgenommen" if self.real_run else "Nicht aufgenommen (nur diese Liste aufgefrischt)"
            return f"{head}: {counts} - zeigen mit '{self.COMMAND}'."
        return f"Nicht aufgenommen: Liste nicht aufgefrischt ({self.problem}); bisher {counts} - zeigen mit '{self.COMMAND}'."

    def to_dict(self) -> dict:
        return {"aufgefrischt": self.refreshed, "eintraege": self.written,
                "auf_der_liste": {"gescheitert": self.failed, "ausgelassen": self.left_out},
                "nicht_aufgefrischt_weil": self.problem, "befehl": self.COMMAND}
