"""Placeholder provider of 'Nicht aufgenommen': the sources (mail attachments, folder files) that were seen
but never filed into the archive. Not available yet - a later package plugs its provider in here (same
to_dict shape, available = True, entries filled)."""
from __future__ import annotations


class NotFiledSources:
    available = False
    NOTE = ("Gunnar, die Liste der gesehenen, aber nicht aufgenommenen Quellen (Mail-Anhänge, Dateien) kommt "
            "mit einem späteren Paket. Bis dahin zeigt 'finanz dokumente intake --dry-run' den Eingang.")

    def entries(self) -> list[dict]:
        return []

    def to_dict(self) -> dict:
        return {"verfuegbar": self.available, "eintraege": self.entries(), "hinweis": self.NOTE}
