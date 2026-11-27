"""Fehlliste, documents: which expected documents an Akte lacks (policy, proof of the current
premium, terms and conditions, files akte.toml refers to)."""
from __future__ import annotations

import datetime as dt

from ..contracts.akte_layout import AkteLayout
from ..contracts.akte_record import AkteRecord
from ..contracts.missing_context import MissingContext
from ..contracts.missing_item import MissingItem
from ..contracts.missing_provider import MissingProvider
from .indexed_document import IndexedDocument
from .repository import DocumentRepository


class DocumentMissingProvider(MissingProvider):
    name = "Dokumente"
    RECENT_DAYS = 400   # a premium document younger than this counts for the current premium

    def items(self, context: MissingContext) -> list[MissingItem]:
        docs = DocumentRepository(context.database).by_akte()
        result = []
        for record in context.akten:
            if record.has_toml and record.status in ("active", "cancelled"):
                result += self._for(record, docs.get(record.akte_key, []), context)
        unsorted = docs.get(None, [])
        if unsorted:
            result.append(MissingItem(45, None, f"{len(unsorted)} Dokument(e) in {AkteLayout.UNSORTED}/ einer Akte zuordnen",
                                      "nur einsortierte Dokumente zählen für Fristen und Beiträge",
                                      f"akten/{AkteLayout.UNSORTED}/ (verschieben und 'finanz akten sync')"))
        return result

    def _for(self, r: AkteRecord, docs: list[IndexedDocument], context: MissingContext) -> list[MissingItem]:
        kinds = {d.kind for d in docs}
        names = {d.file_name for d in docs}
        hint = context.search_hint(r)
        items = []
        if "police" not in kinds:
            items.append(MissingItem(80, r.akte_key, "Police / Vertrag",
                                     "Nachweis, was vereinbart ist (Leistungen, Laufzeit, Beitrag)",
                                     f"Mail des Anbieters zum Vertragsbeginn ({hint}), Kundenportal, Papierordner"))
        if r.status == "active" and not self._premium_proof(r, docs, names, context.today):
            items.append(MissingItem(78, r.akte_key, f"Beleg für den Beitrag {context.today.year}",
                                     "aktueller Preis ist die Grundlage jedes Vergleichs und jeder Kündigung",
                                     f"Beitragsrechnung, meist im Nov./Dez. des Vorjahres ({hint}), Kundenportal"))
        if "bedingungen" not in kinds and r.status == "active":
            items.append(MissingItem(50, r.akte_key, "Vertragsbedingungen (AVB/AGB)",
                                     "Kündigungs-, Leistungs- und Anpassungsregeln nachlesen",
                                     "Anlage zur Police oder zum Antrag; sonst Website des Anbieters (Tarifstand "
                                     "zum Vertragsbeginn)"))
        referenced = {p.source_document for p in r.premiums} | {n.source_document for n in r.notes}
        for name in sorted(n for n in referenced if n and n not in names):
            items.append(MissingItem(40, r.akte_key, f"Datei {name}",
                                     "akte.toml nennt sie als Quelle", f"akten/{r.akte_key}/dokumente/ (umbenannt?)"))
        return items

    def _premium_proof(self, r: AkteRecord, docs: list[IndexedDocument], names: set[str],
                       today: dt.date) -> bool:
        """the current premium names a present source, or a policy/invoice is recent enough"""
        current = r.current_premium(today)
        if current is not None and current.source_document in names:
            return True
        recent = today - dt.timedelta(days=self.RECENT_DAYS)
        return any(d.kind in ("rechnung", "police") and d.date and d.date >= recent for d in docs)
