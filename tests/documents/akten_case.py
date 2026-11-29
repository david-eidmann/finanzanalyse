"""Test base: an initialised data dir with an archive of invented documents (DocumentStore.add with
hand-built headers, no transcription) and a small invented akten/ tree below the temp dir, which
settings.toml [akten] verzeichnis points at. The tree still has former document folders (legacy) and
some disorder."""
import datetime as dt
from pathlib import Path

from contracts.sample_akte import SAMPLE_TOML
from documents.archive.archive_case import ArchiveCase
from finanzanalyse.documents.akten_root import AktenRoot
from finanzanalyse.documents.akten_sync import AktenSync

HAUSRAT = "versicherung/hausrat_beispiel"
STROM = "haus/strom_beispiel"

POLICE = b"%PDF police"
RECHNUNG = b"%PDF rechnung 2025"
ABSCHLAG = b"%PDF strom"
ERLEDIGT = b"%PDF erledigtes schreiben"
OHNE_AKTE = b"%PDF ohne akte"
FREMD = b"%PDF fremde akte"


class AktenCase(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.root = AktenRoot(self.tmp / "akten")
        settings = self.data / "settings.toml"
        path = str(self.root.path).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[akten]\nverzeichnis = "{path}"\n'.encode())
        self.build_tree()
        self.docs = self.build_archive()

    def sync(self):
        return AktenSync(self.ctx, self.root).run()

    def write(self, rel: str, data: bytes | str) -> Path:
        path = self.root.path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            data = data.encode("utf-8")
        path.write_bytes(data)
        return path

    def build_tree(self):
        """two Akten (one without akte.toml), former document folders and some disorder"""
        self.write(f"{HAUSRAT}/akte.toml", SAMPLE_TOML)
        self.write(f"{HAUSRAT}/notizen.md", "# Notizen\n")
        # legacy document folders: two files already archived (same content), two not yet
        self.write(f"{HAUSRAT}/dokumente/2022-03-20_police_hausrat.pdf", POLICE)
        self.write(f"{HAUSRAT}/dokumente/2025-02-15_rechnung_beitrag-2025.pdf", RECHNUNG)
        self.write(f"{HAUSRAT}/dokumente/2026-02-01_sonstiges_kopie.pdf", b"%PDF nicht archiviert")
        self.write(f"{HAUSRAT}/dokumente/.gitkeep", b"")
        self.write(f"{STROM}/dokumente/2026-01-10_rechnung_abschlag.pdf", ABSCHLAG)
        self.write("_unsortiert/2026-10-01_schreiben_unbekannt.pdf", b"%PDF unsortiert")
        # disorder the sync must report
        self.write(f"{HAUSRAT}/brief.pdf", b"%PDF lose")
        self.write(f"{HAUSRAT}/anlagen/x.pdf", b"%PDF anlage")
        self.write("privat/notiz.txt", "x")

    def build_archive(self) -> dict:
        """invented archive documents; the quelle lines of SAMPLE_TOML name them by original name"""
        return {
            "police": self.put(POLICE, slug="beispiel-versicherung-police", name="2022-03-20_police_hausrat.pdf",
                               datum=dt.date(2022, 3, 20), titel="Police Hausrat", tags=("Police",),
                               akten=(HAUSRAT,)),
            "rechnung": self.put(RECHNUNG, slug="beispiel-versicherung-beitrag", name="2025-02-15_rechnung_beitrag-2025.pdf",
                                 datum=dt.date(2025, 2, 15), titel="Beitragsrechnung 2025", tags=("rechnung",),
                                 akten=(HAUSRAT,), frist=dt.date(2027, 1, 10), frist_text="Widerspruch gegen Beitrag"),
            "erledigt": self.put(ERLEDIGT, slug="beispiel-versicherung-schreiben", name="Schreiben.pdf",
                                 datum=dt.date(2026, 10, 1), tags=("erledigt",), akten=(HAUSRAT,),
                                 frist=dt.date(2026, 12, 1), frist_text="Rückmeldung"),
            "abschlag": self.put(ABSCHLAG, slug="beispielwerke-abschlag", name="2026-01-10_rechnung_abschlag.pdf",
                                 datum=dt.date(2026, 1, 10), tags=("rechnung",), akten=(STROM,)),
            "ohne_akte": self.put(OHNE_AKTE, slug="beispiel-ohne-akte", name="ohne.pdf"),
            "fremd": self.put(FREMD, slug="beispiel-fremd", name="fremd.pdf", akten=("abo/weg",)),
        }
