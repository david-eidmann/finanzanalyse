"""Fixed layout of akten/ (docs/architecture.md, 'Akten'): areas, the dokumente/ folder and how
paths are written into the index ('akten/<bereich>/<akte>/dokumente/<datei>', '/'-separated,
independent of where the tree lies on disk)."""
from __future__ import annotations

import re


class AkteLayout:
    AREAS = ("versicherung", "bank", "haus", "fahrzeug", "steuer", "arbeit", "abo", "sonstiges")
    UNSORTED = "_unsortiert"
    DOCS_DIR = "dokumente"
    INDEX_PREFIX = "akten"
    NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

    @classmethod
    def check_key(cls, akte_key: str) -> str:
        """'versicherung/generali_kfz' -> itself; ValueError with a German reason otherwise"""
        parts = akte_key.strip().strip("/").replace("\\", "/").split("/")
        if len(parts) != 2:
            raise ValueError(f"{akte_key!r}: Akte als <bereich>/<akte> angeben, z. B. versicherung/beispiel_kfz")
        area, name = parts
        if area not in cls.AREAS:
            raise ValueError(f"{akte_key!r}: Bereich {area!r} unbekannt (erlaubt: {', '.join(cls.AREAS)})")
        if not cls.NAME_PATTERN.match(name):
            raise ValueError(f"{akte_key!r}: Aktenname nur aus Kleinbuchstaben, Ziffern, _ und - "
                             "(ohne Umlaute und Leerzeichen)")
        return f"{area}/{name}"

    @classmethod
    def document_path(cls, akte_key: str, file_name: str) -> str:
        return f"{cls.INDEX_PREFIX}/{akte_key}/{cls.DOCS_DIR}/{file_name}"

    @staticmethod
    def file_name(document_path: str | None) -> str | None:
        return document_path.rsplit("/", 1)[-1] if document_path else None
