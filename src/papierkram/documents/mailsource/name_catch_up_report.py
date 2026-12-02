"""What 'dokumente mailtexte --namen-nachholen' found and did (NameCatchUp): the local conversation documents
without an API header, how many were left alone (no name hit: local for another reason; held back), the
targets with their estimate, and in a real run the documents caught up, the failures, the measured cost,
where the budget stopped it and how many --limit left for later. Counts, ids, titles - never a term.
JSON key 'namen_nachholen'."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from ..archive.archived_document import ArchivedDocument
from ..intake.retranscription_result import RetranscriptionResult
from ..pseudonym.pseudonym_session import PseudonymSession


@dataclass
class NameCatchUpReport:
    dry_run: bool
    model: str
    budget: Decimal | None
    local_conversations: int = 0               # .mailtext, nur_lokal, no API header, no version
    no_name: int = 0                           # of those: no hit of [privat] - local for another reason
    held_back: int = 0                         # of those: a mail of a held-back conversation
    later: int = 0                             # cut by --limit
    targets: list[tuple[ArchivedDocument, Decimal]] = field(default_factory=list)   # (document, estimate)
    done: list[tuple[ArchivedDocument, RetranscriptionResult]] = field(default_factory=list)
    failed: list[tuple[ArchivedDocument, str]] = field(default_factory=list)
    spent: Decimal = Decimal(0)
    budget_stop: int | None = None             # calls made before the budget said no
    stopped: str = ""                          # key refused or missing
    notes: list[str] = field(default_factory=list)

    @property
    def estimated(self) -> Decimal:
        return sum((e for _, e in self.targets), Decimal(0))

    @property
    def replacements(self) -> int:
        return sum(r.pseudonymised or 0 for _, r in self.done)

    @property
    def pseudonym_notices(self) -> list[str]:
        """answers naming a protected term the call did not send, per kind (stored all the same)"""
        return PseudonymSession.notices(k for _, r in self.done for k in r.pseudonym_unsent)

    @property
    def waiting(self) -> int:
        """targets not tried in this run (budget or a stop)"""
        return len(self.targets) - len(self.done) - len(self.failed)

    def lines(self, detailed: bool = False) -> list[str]:
        head = "Vorschau (nichts gesendet, nichts geändert)" if self.dry_run else "Lauf"
        lines = [f"Gunnar, Kopf nachholen für Gespräche, die wegen eines Namens nur lokal liegen - {head}:",
                 f"  lokal abgelegte Gespräche ohne Kopf der API: {self.local_conversations}; davon ohne Namen aus "
                 f"[privat] (aus anderem Grund lokal, bleiben): {self.no_name}; zurückgehalten (bleiben lokal): "
                 f"{self.held_back}",
                 f"  nachzuholen: {len(self.targets)} (geschätzt {self.estimated:.2f} USD, Modell {self.model}, "
                 f"je ein pseudonymisierter Kopf-Aufruf)"
                 + (f"; {self.later} weitere wegen --limit später" if self.later else "")]
        if self.dry_run:
            shown = self.targets if detailed else self.targets[:20]
            lines += [f"    {d.sha256[:8]}  {d.document_date or '----------'}  {d.title or d.original_name}  "
                      f"~{e:.4f} USD" for d, e in shown]
            if len(shown) < len(self.targets):
                lines.append(f"    ... und {len(self.targets) - len(shown)} weitere (--ausfuehrlich)")
        else:
            lines.append(f"  nachgeholt: {len(self.done)}, gescheitert: {len(self.failed)}, nicht versucht: "
                         f"{self.waiting}; Kosten {self.spent:.4f} USD; pseudonymisiert mit zusammen "
                         f"{self.replacements} Ersetzung(en)")
            lines += [f"    gescheitert {d.sha256[:8]}: {reason}" for d, reason in self.failed]
            if self.budget_stop is not None:
                lines.append(f"  Budget ({self.budget} USD) erreicht - der nächste Lauf setzt fort (--budget erhöhen).")
            if self.stopped:
                lines.append(f"  abgebrochen: {self.stopped}")
        lines += [f"  Hinweis: {n}" for n in self.notes + self.pseudonym_notices]
        return lines

    def to_dict(self) -> dict:
        return {"namen_nachholen": {
            "vorschau": self.dry_run, "modell": self.model,
            "budget_usd": str(self.budget) if self.budget is not None else None,
            "lokale_gespraeche": self.local_conversations, "ohne_namen": self.no_name,
            "zurueckgehalten": self.held_back, "spaeter": self.later,
            "geschaetzt_usd": str(self.estimated.quantize(Decimal("0.0001"))),
            "ziele": [{"id": d.sha256, "datum": d.document_date.isoformat() if d.document_date else None,
                       "titel": d.title, "geschaetzt_usd": str(e.quantize(Decimal("0.0001")))}
                      for d, e in self.targets],
            "nachgeholt": [{"id": d.sha256, "titel": r.title, "ersetzungen": r.pseudonymised} for d, r in self.done],
            "gescheitert": [{"id": d.sha256, "grund": reason} for d, reason in self.failed],
            "kosten_usd": str(self.spent), "ersetzungen": self.replacements, "nicht_versucht": self.waiting,
            "budget_erreicht": self.budget_stop is not None, "abgebrochen": self.stopped or None,
            "hinweise": list(self.notes) + self.pseudonym_notices}}
