"""Invented taxonomy, rules and bookings for the tests of the category system: a regeln/ folder and a
migrated database with a giro and a loan account."""
from __future__ import annotations

import textwrap
from pathlib import Path

from finanzanalyse.analysis.rules_root import RulesRoot
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import MigrationRunner

CATEGORIES = """
[[kategorie]]
name = "Versicherung"
art = "ausgabe"
rolle = "versicherung"
fix = true
[[kategorie]]
name = "Versicherung/Kfz"
versicherungsart = "kfz"
[[kategorie]]
name = "Lebensmittel"
art = "ausgabe"
rolle = "lebensmittel"
[[kategorie]]
name = "Lebensmittel/Bäcker"
[[kategorie]]
name = "Darlehen"
art = "umbuchung"
rolle = "umbuchung"
[[kategorie]]
name = "Darlehen/Rate"
rolle = "darlehen_rate"
fix = true
[[kategorie]]
name = "Umbuchung"
art = "umbuchung"
rolle = "umbuchung"
[[kategorie]]
name = "Unklar"
art = "neutral"
rolle = "unklar"
"""

RULES = """
[[regel]]
name = "Rate"
kategorie = "Darlehen/Rate"
eigenes_gegenkonto = "loan"
[[regel]]
name = "Eigene Konten"
kategorie = "Umbuchung"
eigenes_gegenkonto = "beliebig"
[[regel]]
name = "Kfz Muster"
kategorie = "Versicherung/Kfz"
gegenpartei = 'musterversicherung'
[[regel]]
name = "Bäcker"
kategorie = "Lebensmittel/Bäcker"
gegenpartei = 'backstube'
[[regel]]
name = "Markt"
kategorie = "Lebensmittel"
gegenpartei = 'frischmarkt|backstube'
"""


class CategoryFixture:
    def __init__(self, tmp: Path, db_path: Path | None = None):
        self.root = RulesRoot(tmp / "regeln")
        self.root.path.mkdir()
        self.write(CATEGORIES, RULES)
        self.db = Database(db_path or tmp / "finanz.db")
        MigrationRunner(self.db).migrate()
        self.giro = self._account("1001", "giro")
        self.loan = self._account("1002", "loan")
        self._slot = 0

    def write(self, categories: str | None = None, rules: str | None = None) -> None:
        if categories is not None:
            self.root.categories_file.write_text(textwrap.dedent(categories), encoding="utf-8")
        if rules is not None:
            self.root.rules_file.write_text(textwrap.dedent(rules), encoding="utf-8")

    def _account(self, number: str, kind: str) -> int:
        return self.db.execute(
            "INSERT INTO account (bank, account_number, kind, name, storage_key) VALUES (?, ?, ?, ?, ?)",
            ("Musterbank", number, kind, f"Konto {number}", f"musterbank/{number}")).lastrowid

    def booking(self, amount_cents: int, name: str = "", purpose: str = "", account: int | None = None,
                transfer_to: int | None = None, day: str = "2026-03-02") -> int:
        self._slot += 1
        return self.db.execute(
            "INSERT INTO bank_transaction (account_id, booking_date, amount_cents, purpose, counterparty_name, "
            "source, dedup_key, transfer_account_id) VALUES (?, ?, ?, ?, ?, 'manual', ?, ?)",
            (account or self.giro, day, amount_cents, purpose, name or None, f"t{self._slot}", transfer_to)).lastrowid

    def changes(self) -> int:
        return self.db.connection.total_changes
