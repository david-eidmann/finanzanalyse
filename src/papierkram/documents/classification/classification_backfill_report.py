"""What 'dokumente einstufen' found and did (ClassificationBackfill): how many documents were looked at, how many
are complete already (skipped), how many get a call (with the estimate) and how many are estimated without one
(by reason), and in a real run what was written, failed, the measured cost and seconds, where the budget
stopped it. JSON key 'einstufen'."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from ..archive.archived_document import ArchivedDocument
from .classification import Classification


@dataclass
class ClassificationBackfillReport:
    dry_run: bool
    model: str
    budget: Decimal | None
    seen: int = 0                              # documents after the filters
    complete: int = 0                          # every field set (by the program or by hand) - skipped
    all_by_hand: int = 0                       # every field set by hand - never touched, also not with --nochmal
    later: int = 0                             # cut by --limit
    calls: list[tuple[ArchivedDocument, Decimal]] = field(default_factory=list)       # (document, estimate)
    estimates: list[tuple[ArchivedDocument, str]] = field(default_factory=list)       # (document, why no call)
    done: list[tuple[ArchivedDocument, Classification, Decimal]] = field(default_factory=list)
    estimated_done: list[tuple[ArchivedDocument, Classification]] = field(default_factory=list)
    failed: list[tuple[ArchivedDocument, str]] = field(default_factory=list)
    spent: Decimal = Decimal(0)
    seconds: float = 0.0                       # wall time of the calls
    budget_stop: int | None = None
    stopped: str = ""

    @property
    def estimated_usd(self) -> Decimal:
        return sum((e for _, e in self.calls), Decimal(0))

    @property
    def waiting(self) -> int:
        return len(self.calls) - len(self.done) - len(self.failed)

    def reasons(self) -> Counter:
        return Counter(reason for _, reason in self.estimates)

    def lines(self, detailed: bool = False) -> list[str]:
        head = "Vorschau (nichts gesendet, nichts geändert)" if self.dry_run else "Lauf"
        lines = [f"Gunnar, Einstufung (Wichtigkeit, Kategorie) - {head}:",
                 f"  Dokumente: {self.seen}; schon eingestuft (übersprungen): {self.complete}"
                 + (f", davon ganz von Hand: {self.all_by_hand}" if self.all_by_hand else ""),
                 f"  mit Aufruf: {len(self.calls)} (geschätzt {self.estimated_usd:.2f} USD, Modell {self.model}, je ein "
                 "kleiner pseudonymisierter Textaufruf)" + (f"; {self.later} weitere wegen --limit später"
                                                            if self.later else ""),
                 f"  ohne Aufruf geschätzt (Tabelle in regeln/einstufung.toml): {len(self.estimates)}"
                 + "".join(f"; {reason}: {n}" for reason, n in sorted(self.reasons().items()))]
        if self.dry_run:
            shown = self.calls if detailed else self.calls[:10]
            lines += [f"    {d.sha256[:8]}  {d.date:%d.%m.%Y}  {d.title or d.original_name}  ~{e:.4f} USD"
                      for d, e in shown]
            if len(shown) < len(self.calls):
                lines.append(f"    ... und {len(self.calls) - len(shown)} weitere (--ausfuehrlich)")
        else:
            per_doc = (self.seconds / len(self.done)) if self.done else 0.0
            lines.append(f"  eingestuft: {len(self.done)}, geschätzt: {len(self.estimated_done)}, gescheitert: "
                         f"{len(self.failed)}, nicht versucht: {self.waiting}; Kosten {self.spent:.4f} USD; "
                         f"{self.seconds:.0f} s für die Aufrufe" + (f" ({per_doc:.1f} s je Dokument im Mittel, "
                                                                     "gleichzeitige zusammen)" if self.done else ""))
            if detailed:
                lines += [f"    {d.sha256[:8]}  {c.wichtigkeit:>2}  {c.pair:<28}  {d.title or d.original_name}"
                          for d, c, _ in self.done]
            lines += [f"    gescheitert {d.sha256[:8]}: {reason}" for d, reason in self.failed]
            if self.budget_stop is not None:
                lines.append(f"  Budget ({self.budget} USD) erreicht - der nächste Lauf setzt fort (--budget erhöhen).")
            if self.stopped:
                lines.append(f"  abgebrochen: {self.stopped}")
        return lines

    def to_dict(self) -> dict:
        q = lambda v: str(v.quantize(Decimal("0.000001")))
        return {"einstufen": {
            "vorschau": self.dry_run, "modell": self.model,
            "budget_usd": str(self.budget) if self.budget is not None else None,
            "dokumente": self.seen, "schon_eingestuft": self.complete, "ganz_von_hand": self.all_by_hand,
            "spaeter": self.later, "mit_aufruf": len(self.calls), "geschaetzt_usd": q(self.estimated_usd),
            "ohne_aufruf": len(self.estimates), "ohne_aufruf_gruende": dict(self.reasons()),
            "eingestuft": [{"id": d.sha256, "wichtigkeit": c.wichtigkeit, "kategorie": c.kategorie,
                            "unterkategorie": c.unterkategorie, "kosten_usd": q(cost)} for d, c, cost in self.done],
            "geschaetzt": len(self.estimated_done),
            "gescheitert": [{"id": d.sha256, "grund": reason} for d, reason in self.failed],
            "kosten_usd": q(self.spent), "sekunden": round(self.seconds, 1),
            "budget_erreicht": self.budget_stop is not None, "abgebrochen": self.stopped or None}}
