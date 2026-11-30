"""One entry of the list 'nicht aufgenommen' as the page shows it: exactly what 'papierkram dokumente
nicht-aufgenommen --json' prints for it (NotFiledEntry.to_dict) plus what the page needs to show it
without rules of its own - the short id, the place as one German line (Provenance.line), the paid amount as
text, and, only where it is certain, one line on what Gunnar can do ('hilfe', else None).

The reasons: every NotFiledReason in its own order with kind, label and the visible count (0 included), so
the page groups and filters without a list of its own."""
from __future__ import annotations

from ..documents.intake.cost_estimate import CostEstimate
from ..documents.notfiled.not_filed_entry import NotFiledEntry
from ..documents.notfiled.not_filed_reason import NotFiledReason


class NotFiledJson:
    HELP = {
        NotFiledReason.PASSWORD: "Den Passwortschutz entfernen und die Datei in daten/inbox/dokumente/ legen - "
                                 "'papierkram dokumente intake' nimmt sie dann auf.",
        NotFiledReason.API_FAILURE: "Erneut senden mit --nochmal am nächsten Lauf (kostet wieder).",
        NotFiledReason.NOT_TRIED: "Nichts zu tun: der nächste Lauf nimmt sie mit.",
    }

    @classmethod
    def of(cls, entry: NotFiledEntry) -> dict:
        return {**entry.to_dict(), "id_kurz": entry.sha256[:8] or None, "fundort": entry.where(),
                "bezahlt_text": CostEstimate.text(entry.paid_usd) if entry.paid_calls else None,
                "hilfe": cls.HELP.get(entry.reason)}

    @classmethod
    def many(cls, entries) -> list[dict]:
        return [cls.of(e) for e in entries]

    @staticmethod
    def reasons(counts: dict[str, dict[str, int]]) -> list[dict]:
        """every reason (NotFiledListing.counts per kind and code -> the count, 0 when absent)"""
        return [{"grund": r.code, "art": r.kind, "text": r.label, "anzahl": counts.get(r.kind, {}).get(r.code, 0)}
                for r in NotFiledReason]
