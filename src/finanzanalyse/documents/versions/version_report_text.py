"""The German text of a VersionReport, for 'dokumente dubletten' and the end of an intake report."""
from __future__ import annotations

from .pair_verdict import PairVerdict
from .version_report import VersionReport


class VersionReportText:
    LINK_HINT = "'finanz dokumente dubletten verknuepfen <haupt> <fassung>'"
    SEPARATE_HINT = "'finanz dokumente dubletten trennen <a> <b>'"

    def __init__(self, report: VersionReport):
        self.report = report

    def run_lines(self) -> list[str]:
        """a search or the check after an intake: what was linked (the intake never links), what is
        certain but not linked, what is possible, what failed"""
        r = self.report
        lines = []
        if r.fingerprints:
            lines.append(f"Textabdruck aus der Textebene des Originals {'würde ergänzt' if r.dry_run else 'ergänzt'}: "
                         f"{len(r.fingerprints)} Dokument(e).")
        if r.links:
            lines.append(f"Fassungen {'würden verknüpft' if r.dry_run else 'verknüpft'} ({len(r.links)}) - beide "
                         "Dateien bleiben unverändert, gezeigt wird das Papier einmal:")
            lines += [f"  {link.line()}" for link in r.links]
        lines += self._pending()
        lines += self._possible()
        lines += [f"Nicht verknüpft: {f}" for f in r.failures]
        lines += [f"Textebene nicht lesbar: {u}" for u in r.unreadable]
        return lines

    def listing_lines(self) -> list[str]:
        r = self.report
        lines = []
        if r.groups:
            lines.append(f"Papiere mit Fassungen ({len(r.groups)}):")
            for main, versions in r.groups:
                lines.append(f"  {main.line()}")
                lines += [f"      Fassung {v.sha256[:8]}  {v.file_name}" for v in versions]
        if r.invalid:
            lines.append(f"fassung_von ohne Hauptdokument ({len(r.invalid)}) - für sich gezeigt:")
            lines += [f"  {path}: {sha[:8]}… {why}" for path, sha, why in r.invalid]
        lines += self._pending()
        lines += self._possible()
        return lines

    def statistics(self) -> str:
        r = self.report
        return (f"{r.documents} Dokument(e), {r.pairs_checked} Paar(e) nach Datum/Absender/Referenz geprüft, "
                f"{r.texts_compared} Text(e) verglichen.")

    def _pending(self) -> list[str]:
        r = self.report
        if not r.pending:
            return []
        return [f"Sicher dasselbe Papier, noch nicht verknüpft ({len(r.pending)}) - 'finanz dokumente dubletten "
                f"suchen' verknüpft sie, {self.SEPARATE_HINT} wenn nicht:"] + self._pairs(r.pending)

    def _possible(self) -> list[str]:
        r = self.report
        if not r.possible:
            return []
        return [f"Mögliche Dubletten ({len(r.possible)}) - nur aufgelistet, nichts verknüpft. Dasselbe Papier: "
                f"{self.LINK_HINT}; verschieden: {self.SEPARATE_HINT}:"] + self._pairs(r.possible)

    @staticmethod
    def _pairs(verdicts: list[PairVerdict]) -> list[str]:
        return [f"  {line}" for v in verdicts for line in v.line().split("\n")]
