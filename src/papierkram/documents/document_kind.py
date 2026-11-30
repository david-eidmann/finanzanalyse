"""The fixed list of document kinds (docs/architecture.md, 'Akten') - the <art> of a file name."""
from __future__ import annotations


class DocumentKind:
    KINDS = {
        "police": "Police, Versicherungsschein, Vertrag, Nachtrag",
        "rechnung": "Rechnung, Beitragsrechnung, Abrechnung",
        "angebot": "Angebot, Vorschlag",
        "antrag": "Antrag, Auftrag",
        "schreiben": "sonstiger Schriftverkehr (Brief, Mail)",
        "kuendigung": "Kündigung und Kündigungsbestätigung",
        "bedingungen": "Vertrags-/Versicherungsbedingungen, AGB, Produktinformationen",
        "sonstiges": "alles andere",
    }

    @classmethod
    def check(cls, kind: str) -> str:
        if kind not in cls.KINDS:
            raise ValueError(f"Art {kind!r} unbekannt (erlaubt: {', '.join(cls.KINDS)})")
        return kind
