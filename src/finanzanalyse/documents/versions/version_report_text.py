"""The German text of a VersionReport, for 'dokumente dubletten' and the end of an intake report.
Nothing is ever linked automatically: every certain or possible pair names the exact commands
(PairVerdict.commands) that link or separate it by hand."""
from __future__ import annotations

from .pair_verdict import PairVerdict
from .version_report import VersionReport


class VersionReportText:
    def __init__(self, report: VersionReport):
        self.report = report

    def run_lines(self) -> list[str]:
        """a search or the check after an intake: fingerprints back-filled, what is certain, what is
        possible (both only listed), what failed"""
        r = self.report
        lines = []
        if r.fingerprints:
            lines.append(f"Textabdruck aus der Textebene des Originals {'würde ergänzt' if r.dry_run else 'ergänzt'}: "
                         f"{len(r.fingerprints)} Dokument(e).")
        lines += self._pending()
        lines += self._possible()
        lines += [f"Fehlgeschlagen: {f}" for f in r.failures]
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
        return [f"Sicher dasselbe Papier, noch nicht verknüpft ({len(r.pending)}) - nichts verknüpft. Bitte prüfen; "
                "dasselbe Papier: den Befehl 'verknüpfen' unter dem Paar, verschieden: 'trennen':"] + self._pairs(r.pending)

    def _possible(self) -> list[str]:
        r = self.report
        if not r.possible:
            return []
        return [f"Mögliche Dubletten ({len(r.possible)}) - nur aufgelistet, nichts verknüpft. Dasselbe Papier: "
                "den Befehl 'verknüpfen' unter dem Paar, verschieden: 'trennen':"] + self._pairs(r.possible)

    @staticmethod
    def _pairs(verdicts: list[PairVerdict]) -> list[str]:
        lines = []
        for v in verdicts:
            commands = v.commands()
            lines += [f"  {line}" for line in v.line().split("\n")]
            lines += [f"      verknüpfen: {commands['verknuepfen']}", f"      trennen:    {commands['trennen']}"]
        return lines
