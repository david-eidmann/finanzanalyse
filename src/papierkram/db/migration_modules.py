"""Which module owns which migration number range - the single source (docs/modules.md and the
MigrationRunner docstring refer to it). A failing migration names its owner with it."""
from __future__ import annotations


class MigrationModules:
    RANGES = (
        (1, 99, "Fundament"),
        (100, 199, "banking"),
        (200, 299, "documents"),
        (300, 399, "analysis"),
        (400, 499, "contracts"),
        (500, 599, "depot"),
        (600, 699, "mail"),
        (700, 799, "automation"),
    )

    @classmethod
    def owner(cls, number: int) -> str:
        """the module the number belongs to, or 'kein Modul' for a number outside all ranges"""
        for low, high, name in cls.RANGES:
            if low <= number <= high:
                return name
        return "kein Modul"

    @classmethod
    def describe(cls, filename: str) -> str:
        """'0300_x.sql (Modul analysis, Nummernbereich 0300-0399)' for a migration file name"""
        try:
            number = int(filename[:4])
        except ValueError:
            return filename
        for low, high, name in cls.RANGES:
            if low <= number <= high:
                return f"{filename} (Modul {name}, Nummernbereich {low:04d}-{high:04d})"
        return f"{filename} (Nummer {number:04d} liegt in keinem Modul-Bereich)"
