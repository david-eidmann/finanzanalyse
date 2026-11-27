"""Test base: a migrated database and a small invented akten/ tree below the temp dir."""
from pathlib import Path

from contracts.sample_akte import SAMPLE_TOML
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import MigrationRunner
from finanzanalyse.documents.akten_root import AktenRoot
from support.scratch_dirs import TempDirTestCase

HAUSRAT = "versicherung/hausrat_beispiel"
STROM = "haus/strom_beispiel"


class AktenCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.root = AktenRoot(self.tmp / "akten")
        self.db = Database(self.tmp / "finanz.db")
        MigrationRunner(self.db).migrate()
        self.build_tree()

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def write(self, rel: str, data: bytes | str) -> Path:
        path = self.root.path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            data = data.encode("utf-8")
        path.write_bytes(data)
        return path

    def build_tree(self):
        """two Akten (one without akte.toml), one unsorted document, and some disorder"""
        self.write(f"{HAUSRAT}/akte.toml", SAMPLE_TOML)
        self.write(f"{HAUSRAT}/notizen.md", "# Notizen\n")
        self.write(f"{HAUSRAT}/dokumente/2022-03-20_police_hausrat.pdf", b"%PDF police")
        self.write(f"{HAUSRAT}/dokumente/2025-02-15_rechnung_beitrag-2025.pdf", b"%PDF rechnung 2025")
        self.write(f"{HAUSRAT}/dokumente/.gitkeep", b"")
        self.write(f"{STROM}/dokumente/2026-01-10_rechnung_abschlag.pdf", b"%PDF strom")
        self.write("_unsortiert/2026-10-01_schreiben_unbekannt.pdf", b"%PDF unsortiert")
        # disorder the sync must report
        self.write(f"{HAUSRAT}/dokumente/Scan 0001.pdf", b"%PDF scan")
        self.write(f"{HAUSRAT}/dokumente/2026-02-01_sonstiges_kopie.pdf", b"%PDF police")  # same as the police
        self.write(f"{HAUSRAT}/brief.pdf", b"%PDF lose")
        self.write("privat/notiz.txt", "x")
