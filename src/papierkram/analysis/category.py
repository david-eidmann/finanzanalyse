"""A category of the taxonomy in regeln/kategorien.toml (docs/analysis.md, "Kategorien").

path is the identity ('Versicherung/Kfz'); role is the machine-readable meaning the detectors
and figures rely on (names can be changed freely, roles not); a subcategory inherits kind, role
and fixed from its parent unless it sets them."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    path: str                          # 'Versicherung/Kfz', top level: 'Versicherung'
    kind: str                          # expense | income | transfer | neutral
    role: str                          # one of ROLES
    fixed: bool = False                # a fixed cost (contractual, recurring)
    insurance_kind: str | None = None  # one of InsuranceChecklist kinds, only below role 'versicherung'
    id: int | None = None              # category.id once synced into the database

    KINDS = ("expense", "income", "transfer", "neutral")
    ROLES = (
        "einkommen", "kapitalertrag", "privat", "wohnen", "darlehen_rate", "darlehen_zins", "hausbau",
        "energie", "telekom", "versicherung", "abo", "mobilitaet", "lebensmittel", "freizeit", "konsum",
        "gesundheit", "kinder", "steuern", "bankgebuehr", "sollzins", "kreditkarte", "bargeld", "inkasso",
        "sparen", "umbuchung", "geschaeft", "spenden", "haendler_unbekannt", "unklar", "sonstiges")

    @property
    def top(self) -> str:
        return self.path.split("/", 1)[0]

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def is_unclear(self) -> bool:
        return self.role == "unklar"
