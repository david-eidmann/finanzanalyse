"""What one ReadingRun did: counts per outcome, cost, paid failures and API errors with page refs, the
disagreements of second readings, the outcome of the tie-breaks, and why it stopped early (budget, key refused, repeated API errors).
Batch (documents/batch): counts 'eingereicht' (queued for the next batch in this run), 'wartet_auf_batch' (in an
open batch, not sent), 'aus_batch' (answers fetched from a batch and booked, also counted as gelesen/geprueft...);
queued_usd: the estimate (batch price, worst case) of what was queued - what ReadingStage submits."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class ReadingReport:
    counts: Counter = field(default_factory=Counter)
    usd: Decimal = Decimal(0)
    failures: list[tuple[str, str, str]] = field(default_factory=list)      # (ref, stage, reason)
    flags: list[tuple[str, str]] = field(default_factory=list)              # (ref, disagreement)
    tie_breaks: list[tuple[str, str]] = field(default_factory=list)         # (ref, outcome of the tie-break)
    stopped: str | None = None
    failed: bool = False
    seconds: float = 0.0
    queued_usd: Decimal = Decimal(0)

    LABELS = (
        ("geprueft_leer", "geprüft: leer/Sichtschutz"),
        ("geprueft_inhalt", "geprüft: Inhalt/unklar"),
        ("gelesen", "gelesen"),
        ("geklaert", "zweitgelesen"),
        ("drittgelesen", "drittgelesen (Stichentscheid)"),
        ("bezahlt_gescheitert", "bezahlt, aber unbrauchbar"),
        ("api_fehler", "API-Fehler (nicht bezahlt)"),
        ("aufgegeben", "aufgegeben nach wiederholtem Scheitern"),
        ("aus_batch", "davon aus dem Batch verbucht"),
        ("eingereicht", "für den Batch vorgemerkt"),
        ("wartet_auf_batch", "wartet auf Batch (nicht gesendet)"),
        ("gesperrt", "gesperrt, nie gesendet"),
        ("leer_sicher", "sicher leer, nicht gesendet"),
        ("fertig", "schon im Cache, nichts zu tun"),
        ("offen", "offen (Lauf vorzeitig beendet)"),
    )

    def add_usd(self, usd: str) -> None:
        if usd:
            self.usd += Decimal(usd)

    def lines(self) -> list[str]:
        parts = [f"{label}: {self.counts[key]}" for key, label in self.LABELS if self.counts[key]]
        lines = ["; ".join(parts) if parts else "keine Seite zu bearbeiten",
                 f"Kosten Lesen (prüfen, lesen, prüflesen, drittlesen): {self.usd.quantize(Decimal('0.01'))} USD"]
        if self.counts["eingereicht"]:
            lines.append(f"für den Batch vorgemerkt: {self.counts['eingereicht']} Aufruf(e), geschätzt "
                         f"{self.queued_usd.quantize(Decimal('0.01'))} USD (Batch-Preis, ohne Cache-Treffer)")
        for ref, stage, reason in self.failures[:20]:
            lines.append(f"Seite {ref} ({stage}): {reason}")
        if len(self.failures) > 20:
            lines.append(f"... und {len(self.failures) - 20} weitere Fehlschläge")
        for ref, flag in self.flags[:20]:
            lines.append(f"Seite {ref}: Zweitlesung weicht ab - {flag}")
        if len(self.flags) > 20:
            lines.append(f"... und {len(self.flags) - 20} weitere Abweichungen (siehe Prüfseite)")
        for ref, outcome in self.tie_breaks[:20]:
            lines.append(f"Seite {ref}: Drittlesung - {outcome}")
        if len(self.tie_breaks) > 20:
            lines.append(f"... und {len(self.tie_breaks) - 20} weitere Drittlesungen (siehe Prüfseite)")
        if self.stopped:
            lines.append(f"Angehalten: {self.stopped}")
        return lines

    def to_dict(self) -> dict:
        return {"anzahl": dict(sorted(self.counts.items())), "usd": str(self.usd.quantize(Decimal('0.000001'))),
                "fehlschlaege": [{"seite": r, "stufe": s, "grund": g} for r, s, g in self.failures],
                "abweichungen": [{"seite": r, "abweichung": f} for r, f in self.flags],
                "drittlesungen": [{"seite": r, "ergebnis": t} for r, t in self.tie_breaks],
                "angehalten": self.stopped, "fehler": self.failed, "sekunden": round(self.seconds, 1),
                "batch_vorgemerkt_usd": str(self.queued_usd)}

    @property
    def resting(self) -> int:
        """pages that wait for a batch in this run (queued now or in an open batch)"""
        return self.counts["eingereicht"] + self.counts["wartet_auf_batch"]
