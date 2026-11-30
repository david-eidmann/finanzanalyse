"""Something in the store or the index that is out of order, found by a reindex (the run continues;
the affected document is left out of the index unless the kind says otherwise)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ArchiveProblem:
    KIND_LABELS = {
        "begleitdatei": "Begleitdatei (.md) lässt sich nicht lesen",
        "ohne_original": "Begleitdatei ohne Original",
        "ohne_begleitdatei": "Original ohne Begleitdatei",
        "name": "Datei passt nicht zum Schema <datum>_<kurzname>_<hash8>.<endung> im Jahresordner",
        "kennung": "id der Begleitdatei passt nicht zum Hash im Dateinamen",
        "doppelt": "zwei Begleitdateien mit derselben id",
        "inhalt": "Original passt nicht mehr zu seiner id (Inhalt verändert)",
        "akte": "verweist auf eine Akte, die nicht im Akten-Index steht",
        "verknuepfung": "Buchungs-Verknüpfung zeigt ins Leere",
        "fassung": "fassung_von zeigt auf kein Hauptdokument (das Dokument wird für sich gezeigt)",
        "index": "Begleitdatei lesbar, aber nicht in den Index übernehmbar",
        "zwischendatei": "liegengebliebene Zwischendatei temp_* (abgebrochenes Schreiben; prüfen und löschen)",
    }

    # a file of the archive drops out of the index: named every time with file and reason
    HIDING_KINDS = ("begleitdatei", "index", "kennung", "doppelt", "name", "ohne_original", "ohne_begleitdatei")

    kind: str
    path: str      # index path ('dokumente/2026/...') or an akte key
    text: str

    def __post_init__(self):
        if self.kind not in self.KIND_LABELS:
            raise ValueError(f"problem kind {self.kind!r}")

    @property
    def hides_document(self) -> bool:
        return self.kind in self.HIDING_KINDS

    def line(self) -> str:
        return f"{self.path}: {self.text}"

    def to_dict(self) -> dict:
        return {"art": self.kind, "pfad": self.path, "text": self.text}
