"""Base case of the scan pipeline's spine tests: an initialised data dir with a quick inbox (a temp folder
named in the test's settings - never the repo's inbox/), invented scanner feeds (SyntheticScan) and a fast
fake local analysis. Invented data only."""
from __future__ import annotations

import json
from pathlib import Path

from documents.scan.synthetic_scan import SyntheticScan
from papierkram.documents.scan.local.local_findings import LocalFindings
from papierkram.documents.scan.local.scan_pdf import ScanPdf
from papierkram.documents.scan.scan_store import ScanStore
from support.cli_case import CliCase


class FakeAnalyser:
    """LocalFindings without image work: kind by page number (default 'inhalt'), the calls recorded"""

    def __init__(self, kinds: dict[int, str] | None = None):
        self.kinds = kinds or {}
        self.calls: list[Path] = []

    def analyse(self, pdf_path: Path) -> list[LocalFindings]:
        self.calls.append(Path(pdf_path))
        with ScanPdf(pdf_path) as pdf:
            count = pdf.page_count
        return [LocalFindings(595.0, 842.0, (100, 141), self.kinds.get(n, LocalFindings.INHALT), rotation=180)
                for n in range(1, count + 1)]


class ScanSpineCase(CliCase):
    def setUp(self):
        super().setUp()
        code, _, err = self.cli("init")
        self.assertEqual(0, code, err)
        self.quick = self.tmp / "schnell"
        self.quick.mkdir()
        settings = self.data / "settings.toml"
        folder = str(self.quick).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[eingang]\nordner = "{folder}"\n'.encode())
        self.scan = SyntheticScan(dpi=40, noise=False)

    def feed(self, folder: Path, name: str, pages: int = 2, seed: int = 0) -> Path:
        """an invented feed: text pages (seed varies their content, so other seeds give other bytes)"""
        images = [self.scan.text_page(lines=4 + seed * 3 + n) for n in range(pages)]
        return self.scan.pdf(Path(folder) / name, images)

    def store(self) -> ScanStore:
        return ScanStore(self.data)

    def lauf(self, *argv, code: int = 0) -> dict:
        exit_code, out, err = self.cli("scan", "lauf", *argv, "--json")
        self.assertEqual(code, exit_code, out + err)
        return json.loads(out)

    def files_below(self, folder: Path) -> list[str]:
        return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
