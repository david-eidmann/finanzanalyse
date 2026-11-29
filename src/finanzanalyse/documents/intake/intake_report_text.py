"""The intake report for Gunnar: what came in (one line per file), what he has to do and by when,
what it cost, what failed - in this order."""
from __future__ import annotations

from decimal import Decimal

from ..archive.deadline_entry import DeadlineEntry
from ..archive.deadline_list import DeadlineList
from .intake_file_result import IntakeFileResult
from .intake_report import IntakeReport


class IntakeReportText:
    def __init__(self, report: IntakeReport, empty_text: str):
        self.report = report
        self.empty_text = empty_text

    def lines(self) -> list[str]:
        r = self.report
        if not r.results:
            return [self.empty_text] + [f"Hinweis: {n}" for n in r.notes]
        lines = [self._summary()]
        for result in r.results:
            if result.status != IntakeFileResult.FAILED:
                lines += self._file(result)
        due = [e for e in r.deadlines if not e.lapsed]
        lapsed = [e for e in r.deadlines if e.lapsed]
        if due:
            lines.append("Zu tun (abhaken mit 'finanz dokumente tag add <id> erledigt', Zahlung: bezahlt):")
            lines += [self._deadline(e) for e in due]
        if lapsed:
            lines.append(f"Bei Eingang schon verstrichen (mehr als {DeadlineList.INTAKE_GRACE_DAYS} Tage vor dem "
                         "Eingang - nicht als offen geführt; prüfen, ob noch etwas zu tun ist):")
            lines += [self._deadline(e) for e in lapsed]
        if r.output_tokens or r.input_tokens:
            lines.append(self._cost())
        lines += [f"Hinweis: {n}" for n in r.notes]
        if r.failed:
            lines.append("Fehlgeschlagen (die Dateien bleiben, wo sie sind):")
            lines += [f"  {f.source}: {f.reason}" for f in r.failed]
        return lines

    def _summary(self) -> str:
        r = self.report
        S = IntakeFileResult
        if r.dry_run:
            would = sum(1 for x in r.results if x.status == S.CHECKED and not x.reason)
            parts = [f"{would} würde(n) gespeichert"]
            for label, n in (("schon im Archiv", len(r.with_status(S.KNOWN))),
                             ("würden scheitern", sum(1 for x in r.results if x.reason)),
                             ("warten (--limit)", len(r.with_status(S.WAITING)))):
                if n:
                    parts.append(f"{n} {label}")
            return f"Gunnar, Probelauf ohne API und ohne Schreiben: {len(r.results)} Datei(en) - {', '.join(parts)}."
        parts = [f"{len(r.with_status(S.STORED))} neu im Archiv"]
        for label, status in (("schon im Archiv", S.KNOWN), ("warten (--limit)", S.WAITING),
                              ("fehlgeschlagen", S.FAILED)):
            if r.with_status(status):
                parts.append(f"{len(r.with_status(status))} {label}")
        return f"Gunnar, {len(r.results)} Datei(en): {', '.join(parts)}."

    def _file(self, x: IntakeFileResult) -> list[str]:
        S = IntakeFileResult
        if x.status == S.WAITING:
            return [f"  wartet      {x.source} ({x.route}) - nächster Lauf"]
        if x.status == S.CHECKED:
            facts = ", ".join(t for t in (x.kind, self._size(x.size_bytes),
                                          f"{x.pages} S." if x.pages else None, x.route) if t)
            verdict = f"würde scheitern: {x.reason}" if x.reason else "würde gespeichert"
            return [f"  {x.source} ({facts}) - {verdict}"]
        id8 = (x.sha256 or "")[:8]
        if x.status == S.KNOWN:
            text = f"  schon da    {id8}  {x.source} = {x.stored_path}"
            if x.added:
                text += f" (ergänzt: {', '.join(x.added)})"
            if x.source_removed:
                text += " - aus dem Eingang entfernt"
            return [text]
        tags = f"  [{', '.join(x.tags)}]" if x.tags else ""
        akten = f"  Akten: {', '.join(x.akten)}" if x.akten else ""
        lines = [f"  neu         {id8}  {x.stored_path.rsplit('/', 1)[-1]}  {x.title or '(ohne Titel)'}{tags}{akten}",
                 f"              aus {x.source}" + (" (entfernt)" if x.source_removed else "")
                 + (" - nur lokal, nie an die API" if x.route == "lokal" else "")]
        lines += [f"              Akte erkannt: {m}" for m in x.matched_akten]
        return lines

    @staticmethod
    def _deadline(e: DeadlineEntry) -> str:
        mark = "ÜBERFÄLLIG " if e.overdue else ""
        day = f"{e.date:%d.%m.%Y}" if e.date else "ohne Datum"
        label = DeadlineEntry.KIND_LABELS[e.kind]
        doc = e.document
        head = " - ".join(t for t in (doc.sender, doc.title) if t) or doc.original_name
        return f"  {mark}{day}  {label}  {doc.sha256[:8]}  {head}: {e.text}"

    def _cost(self) -> str:
        r = self.report
        text = (f"Kosten: {r.input_tokens} Eingabe- und {r.output_tokens} Ausgabe-Tokens, geschätzt "
                f"{r.cost_usd.quantize(Decimal('0.01'))} USD ({', '.join(r.models) or 'lokal'})")
        if r.unpriced_models:
            text += f"; ohne Preis: {', '.join(r.unpriced_models)}"
        return text + "."

    @staticmethod
    def _size(size: int | None) -> str | None:
        if size is None:
            return None
        return f"{size / 1_000_000:.1f} MB" if size >= 100_000 else f"{max(1, round(size / 1000))} kB"
