"""The intake report for Gunnar: what came in (one line per file), the certain and possible
duplicates among the stored files - only listed, never linked (VersionReportText) -, what he has to
do and by when, what it cost, what failed - in this order. A dry run adds the preview: what is archived already,
what is text-identical, what is new with pages and estimated cost, with --budget how much fits,
what would fail, the refused bank statements, the files a mixed bank folder releases (named one by
one unless compact), and what the archive has cost so far. The line about
the list 'nicht aufgenommen' (NotFiledRecord.line) is added last by IntakeOutput, after the caller's tail.

Above COMPACT_ABOVE files the text is compact unless detailed (--ausfuehrlich): counts instead of a
line per file, the "Zu tun" list capped at TODO_CAP, the refused bank statements as one line with a
few names; every other failure is still named. --json always has everything.

The files left out as Beipack (BoilerplateNames: shop AGB, Widerruf, Datenschutz) are one group line
with the count, in a preview and in a run; their names only with --ausfuehrlich. Never a failure.

The bank documents Gunnar released for the API (BankRelease, [freigabe] bankunterlagen_sha256) are a
group of their own in a preview and in a run, every file with its path - also when compact."""
from __future__ import annotations

from decimal import Decimal

from ..archive.deadline_entry import DeadlineEntry
from ..archive.deadline_list import DeadlineList
from ..versions.version_report_text import VersionReportText
from .bank_release import BankRelease
from .boilerplate_names import BoilerplateNames
from .cost_estimate import CostEstimate
from .intake_file_result import IntakeFileResult
from .intake_report import IntakeReport


class IntakeReportText:
    COMPACT_ABOVE = 40
    TODO_CAP = 15
    BANK_NAMES_SHOWN = 5
    LEFT_OUT = "bewusst ausgelassen (keine Unterlage)"
    HEADER_ONLY = "lokal gelesen, nur der Kopf über die API"

    def __init__(self, report: IntakeReport, empty_text: str, detailed: bool = False):
        self.report = report
        self.empty_text = empty_text
        self.detailed = detailed
        self.compact = len(report.results) > self.COMPACT_ABOVE and not detailed

    def lines(self) -> list[str]:
        r = self.report
        if not r.results:
            return [self.empty_text] + self._boilerplate() + [f"Hinweis: {n}" for n in r.notes]
        lines = [self._summary()]
        if r.dry_run:
            lines += self._preview()
        lines += self._bank_released()
        lines += self._local_by_name()
        lines += self._boilerplate()
        if not self.compact:
            for result in r.results:
                if result.status != IntakeFileResult.FAILED:
                    lines += self._file(result)
        elif not r.dry_run:
            lines.append("  (eine Zeile je Datei mit --ausfuehrlich)")
        if r.budget_stop:
            lines.append(f"Gunnar, {r.budget_stop}" + (f" ({self._budget_origin().strip(' ()')})"
                                                       if r.budget_default else "") + ".")
        if r.versions is not None:
            lines += VersionReportText(r.versions).run_lines()
        lines += self._todo()
        if r.output_tokens or r.input_tokens:
            lines.append(self._cost())
        calls, replaced = r.pseudonymised
        if calls:
            lines.append(f"Pseudonymisiert: {calls} Textaufruf(e) mit zusammen {replaced} Ersetzung(en) (Namen, "
                         "Anschriften, Nummern als Platzhalter an die API, im Archiv der echte Text).")
        lines += [f"Hinweis: {n}" for n in r.pseudonym_notices]
        if r.retries:
            lines.append(f"API-Aufrufe wiederholt (Ratenlimit, Server- oder Netzfehler): {r.retries}.")
        lines += [f"Hinweis: {n}" for n in r.notes]
        lines += self._failures()
        return lines

    # --- summary and preview -------------------------------------------------------------------------
    def _summary(self) -> str:
        r = self.report
        S = IntakeFileResult
        if r.dry_run:
            counts = r.preview_counts()
            parts = [f"{counts[S.P_NEW] + counts[S.P_VERSION]} würde(n) gespeichert"]
            for label, n in (("schon im Archiv", counts[S.P_KNOWN]), ("doppelt in diesem Lauf", counts[S.P_TWIN]),
                             ("würden scheitern", counts[S.P_FAIL]),
                             (f"{S.P_TOO_LONG} (würden scheitern)", counts[S.P_TOO_LONG]),
                             (f"{S.P_PAID} (nicht erneut gesendet)", counts[S.P_PAID]), *self._waiting_counts(),
                             (self.LEFT_OUT, counts[S.P_LEFT_OUT])):
                if n:
                    parts.append(f"{n} {label}")
            return (f"Gunnar, Probelauf ohne API und ohne Ablage: {len(r.results)} Datei(en) - "
                    f"{', '.join(parts)}.")
        parts = [f"{len(r.with_status(S.STORED))} neu im Archiv"]
        for label, n in (("schon im Archiv", len(r.with_status(S.KNOWN))), *self._waiting_counts(),
                         (self.LEFT_OUT, len(r.with_status(S.LEFT_OUT))),
                         ("fehlgeschlagen", len(r.with_status(S.FAILED)))):
            if n:
                parts.append(f"{n} {label}")
        versions = sum(1 for x in r.with_status(S.STORED) if x.version_of)
        tail = f" (davon {versions} als Fassung ohne API)" if versions else ""
        return f"Gunnar, {len(r.results)} Datei(en): {', '.join(parts)}{tail}."

    def _waiting_counts(self) -> list[tuple[str, int]]:
        S = IntakeFileResult
        waiting = self.report.with_status(S.WAITING)
        return [(f"warten ({label})", sum(1 for x in waiting if x.wait_reason == reason))
                for reason, label in ((S.WAIT_LIMIT, "--limit"), (S.WAIT_BUDGET, "Budget"),
                                      (S.WAIT_LEADER, "auf eine andere Datei"))]

    def _preview(self) -> list[str]:
        r = self.report
        S = IntakeFileResult
        usd = CostEstimate.text
        versions = [x for x in r.results if x.preview == S.P_VERSION]
        new = [x for x in r.results if x.preview == S.P_NEW]
        api = [x for x in new if x.route == "api"]
        lines = ["Vorschau:"]
        lines.append(f"  schon im Archiv: {len(r.with_status(S.KNOWN))}")
        lines.append(f"  doppelt in diesem Lauf (gleicher Inhalt, wird als Herkunft vermerkt): "
                     f"{sum(1 for x in r.results if x.preview == S.P_TWIN)}")
        lines.append(f"  gleicher Text wie ein Dokument (Fassung, ohne API): {len(versions)}")
        header = [x for x in api if x.header_only]
        pages = sum(x.pages or 1 for x in api if not x.header_only)
        lines.append(f"  neu: {len(new)}, davon an die API {len(api) - len(header)} mit {pages} Seite(n), geschätzt "
                     f"{usd(sum((x.estimated_usd or Decimal(0) for x in api if not x.header_only), Decimal(0)))}")
        if header:
            lines.append(f"  davon {len(header)} {self.HEADER_ONLY} (je ein kurzer Aufruf, das Original wird nicht "
                         f"gesendet), geschätzt "
                         f"{usd(sum((x.estimated_usd or Decimal(0) for x in header), Decimal(0)))}")
        ranged = [x for x in api if x.calls and x.calls > 1]
        if ranged:
            lines.append(f"  davon in Seitenbereichen (lange PDFs, mehrere Aufrufe je Dokument): {len(ranged)} mit "
                         f"zusammen {sum(x.calls for x in ranged)} Aufrufen, geschätzt "
                         f"{usd(sum((x.estimated_usd or Decimal(0) for x in ranged), Decimal(0)))}")
        guessed = [x for x in api if x.estimate_from_size]
        if guessed:
            lines.append(f"  davon {self.SIZE_GUESS}: {len(guessed)}")
        budget_wait = [x for x in r.with_status(S.WAITING) if x.wait_reason == S.WAIT_BUDGET]
        if r.budget is not None:
            lines.append(f"  mit Budget {usd(r.budget)}{self._budget_origin()}: {len(api)} passen, "
                         f"{len(budget_wait)} warten (zusammen geschätzt {usd(r.estimated_usd)})")
            if budget_wait:
                lines.append(f"  Gunnar, die Schätzung {usd(r.estimated_usd)} übersteigt das Budget {usd(r.budget)} - "
                             f"{len(budget_wait)} Datei(en) warten auf einen nächsten Lauf; für mehr in einem Lauf "
                             "'--budget USD' angeben.")
        lines += self._without_text()
        lines += self._mixed_released()
        lines += self._without_transcript()
        too_long = [x for x in r.results if x.preview == S.P_TOO_LONG]
        if too_long:
            lines.append(f"  {S.P_TOO_LONG} (nichts gesendet; teilen, --lokal oder max_output_tokens erhöhen): "
                         f"{len(too_long)}")
        paid = [x for x in r.results if x.preview == S.P_PAID]
        if paid:
            lines.append(f"  {S.P_PAID} (nichts gesendet; erneut senden mit --nochmal - kostet wieder): {len(paid)}")
        failing = [x for x in r.results if x.preview == S.P_FAIL]
        bank = [x for x in failing if x.bank_refused]
        lines.append(f"  würden scheitern: {len(failing) - len(bank)}; als Kontoauszug abgelehnt (nie an die API): "
                     f"{len(bank)}")
        if r.left_out:
            lines.append(f"  {self.LEFT_OUT}, kein Fehler: {len(r.left_out)}")
        if self.compact:            # MINOR 10: the compact preview names them too (no line per file there)
            lines += [f"    {x.source}: {x.reason}" for x in [*too_long, *paid, *failing] if not x.bank_refused]
            if bank:
                lines.append(f"    abgelehnt: {self._some_names(bank)} - '--ausfuehrlich' nennt alle mit Grund")
        if r.archive_cost_usd is not None:
            failed = (f"; davon {usd(r.archive_failed_usd)} für bezahlte Aufrufe, deren Datei nicht im Archiv liegt"
                      if r.archive_failed_usd else "")
            lines.append(f"Archiv bisher: höchstens {usd(r.archive_cost_usd)} (gemessene Kosten aus den Begleitdateien, "
                         "bei älteren aus den Tokens mit Cache-Lesen zum vollen Eingabepreis, dazu die bezahlten "
                         f"gescheiterten Aufrufe{failed}).")
        return lines

    def _boilerplate(self) -> list[str]:
        files = self.report.boilerplate
        if not files:
            return []
        lines = [f"Ausgelassen: {BoilerplateNames.LABEL}: {len(files)} Datei(en) - kein Fehler, mitnehmen mit "
                 f"{BoilerplateNames.FLAG}" + (":" if self.detailed else " ('--ausfuehrlich' nennt sie)")]
        if self.detailed:
            lines += [f"  {name}" for name in files]
        return lines

    def _without_text(self) -> list[str]:
        """M5: what goes to the API unchecked for being a statement - always counted, named in detail"""
        files = self.report.without_text
        if not files:
            return []
        pages = sum(x.no_text_pages for x in files)
        lines = [f"  ohne Textschicht - nicht auf Bankunterlage prüfbar, gingen an die API: {len(files)} Datei(en) "
                 f"mit {pages} Seite(n) ohne Text" + (" ('--ausfuehrlich' nennt sie)" if self.compact else ":")]
        if not self.compact:
            lines += [f"    {x.source}" for x in files]
        return lines

    def _mixed_released(self) -> list[str]:
        """what a mixed bank folder lets through to the API - always counted, named one by one in detail"""
        files = self.report.mixed_released
        if not files:
            return []
        lines = [f"  aus gemischten Bankordnern für die API freigegeben (Text-PDF, kein Kontoauszug erkannt): "
                 f"{len(files)} Datei(en)" + (" ('--ausfuehrlich' nennt sie)" if self.compact else ":")]
        if not self.compact:
            lines += [f"    {x.source}" for x in files]
        return lines

    def _without_transcript(self) -> list[str]:
        """lokal files that would be stored without a transcript - counted, named in detail"""
        files = self.report.without_transcript
        if not files:
            return []
        lines = [f"  nur lokal ohne Abschrift abgelegt (Scan, Bild, unlesbar oder geschützt - das Original liegt im "
                 f"Archiv, nie an die API): {len(files)} Datei(en)" + (" ('--ausfuehrlich' nennt sie)"
                                                                     if self.compact else ":")]
        if not self.compact:
            lines += [f"    {x.source} ({x.no_transcript})" for x in files]
        return lines

    def _bank_released(self) -> list[str]:
        """the bank documents Gunnar released for the API - always named one by one, preview and run"""
        files = self.report.bank_released
        if not files:
            return []
        return ([f"{BankRelease.LABEL} ({BankRelease.WHERE}), trotz Bankregel für die API: "
                 f"{len(files)} Datei(en):"] + [f"  {x.source}" for x in files])

    def _local_by_name(self) -> list[str]:
        """files local because of their file name ([privat] nur_lokal) - named one by one, preview and run"""
        files = self.report.local_by_name
        if not files:
            return []
        return ([f"Nur lokal wegen Name im Dateinamen ([privat] nur_lokal; nie an die API): {len(files)} Datei(en):"]
                + [f"  nur lokal wegen Name: '{x.private_name}' - {x.source}" for x in files])

    def _budget_origin(self) -> str:
        return " (Standard, mehr nur mit --budget USD)" if self.report.budget_default else " (--budget)"

    # --- one line per file ---------------------------------------------------------------------------
    def _file(self, x: IntakeFileResult) -> list[str]:
        S = IntakeFileResult
        if x.status == S.WAITING:
            why = x.note or {S.WAIT_BUDGET: "Budget erreicht", S.WAIT_LIMIT: "--limit"}.get(x.wait_reason, "")
            return [f"  wartet      {x.source} ({x.route}) - nächster Lauf" + (f" ({why})" if why else "")]
        if x.status == S.CHECKED:
            facts = ", ".join(t for t in (x.kind, self._size(x.size_bytes),
                                          f"{x.pages} S." if x.pages else None, x.route) if t)
            if x.left_out:
                verdict = f"{'bewusst ausgelassen (von Gunnar entfernt)' if x.removed else self.LEFT_OUT}: {x.reason}"
            elif x.reason:
                verdict = f"würde scheitern: {x.reason}"
            elif x.preview == S.P_TWIN:
                verdict = f"doppelt in diesem Lauf ({x.note}) - wird als Herkunft vermerkt"
            elif x.preview == S.P_VERSION:
                target = x.note or f"Dokument {x.version_of[:8]}"
                verdict = f"würde als Fassung abgelegt ({target}, ohne API)"
            else:
                verdict = "würde gespeichert" + self._estimate(x) + (f" ({x.note})" if x.note else "")
            return [f"  {x.source} ({facts}) - {verdict}"]
        if x.status == S.LEFT_OUT:
            return [f"  ausgelassen {x.source} - {x.reason}"]
        id8 = (x.sha256 or "")[:8]
        if x.status == S.KNOWN:
            target = x.stored_path or x.note
            text = f"  schon da    {id8}  {x.source} = {target}"
            if x.added:
                text += f" (ergänzt: {', '.join(x.added)})"
            if x.source_removed:
                text += " - aus dem Eingang entfernt"
            return [text]
        tags = f"  [{', '.join(x.tags)}]" if x.tags else ""
        akten = f"  Akten: {', '.join(x.akten)}" if x.akten else ""
        lines = [f"  neu         {id8}  {x.stored_path.rsplit('/', 1)[-1]}  {x.title or '(ohne Titel)'}{tags}{akten}",
                 f"              aus {x.source}" + (" (entfernt)" if x.source_removed else "")
                 + (" - nur lokal, nie an die API" if x.route == "lokal"
                    else f" - {self.HEADER_ONLY}" if x.header_only else "")]
        if x.version_of:
            lines.append(f"              Fassung von {x.version_of[:8]} (gleicher Text, ohne API)")
        lines += [f"              Akte erkannt: {m}" for m in x.matched_akten]
        return lines

    # the per-file estimate of the preview: the calls of a document in page ranges, and a page count
    # guessed from the size (PDF the local reader cannot open)
    SIZE_GUESS = "Seitenzahl unbekannt, Kosten aus der Dateigröße geschätzt"

    @classmethod
    def _estimate(cls, x: IntakeFileResult) -> str:
        if x.estimated_usd is None:
            return ""
        text = f", geschätzt {CostEstimate.text(x.estimated_usd)}"
        if x.header_only:
            text = f", {cls.HEADER_ONLY}{text}"
        if x.calls and x.calls > 1:
            text += f" in {x.calls} Aufrufen (Seitenbereiche)"
        if x.estimate_from_size:
            text += f" ({cls.SIZE_GUESS})"
        return text

    # --- to do, cost, failures -----------------------------------------------------------------------
    def _todo(self) -> list[str]:
        r = self.report
        lines = []
        due = [e for e in r.deadlines if not e.lapsed]
        lapsed = [e for e in r.deadlines if e.lapsed]
        if due:
            lines.append("Zu tun (abhaken mit 'papierkram dokumente tag add <id> erledigt', Zahlung: bezahlt):")
            lines += self._capped([self._deadline(e) for e in due])
        if lapsed:
            lines.append(f"Bei Eingang schon verstrichen (mehr als {DeadlineList.INTAKE_GRACE_DAYS} Tage vor dem "
                         "Eingang - nicht als offen geführt; prüfen, ob noch etwas zu tun ist):")
            lines += self._capped([self._deadline(e) for e in lapsed])
        return lines

    def _capped(self, lines: list[str]) -> list[str]:
        if not self.compact or len(lines) <= self.TODO_CAP:
            return lines
        return lines[:self.TODO_CAP] + [f"  ... und {len(lines) - self.TODO_CAP} weitere ('papierkram dokumente "
                                        "fristen' zeigt alle)"]

    def _failures(self) -> list[str]:
        r = self.report
        failed = r.failed
        if not failed:
            return []
        lines = ["Fehlgeschlagen (die Dateien bleiben, wo sie sind):"]
        bank = [f for f in failed if f.bank_refused]
        shown = [f for f in failed if not (self.compact and f.bank_refused)]
        lines += [f"  {f.source}: {f.reason}" for f in shown]
        if self.compact and bank:
            lines.append(f"  {len(bank)} Kontoauszug/-auszüge abgelehnt (nie an die API): {self._some_names(bank)} - "
                         "'--ausfuehrlich' nennt alle mit Grund")
        return lines

    def _some_names(self, results: list[IntakeFileResult]) -> str:
        names = ", ".join(x.file_name for x in results[:self.BANK_NAMES_SHOWN])
        more = len(results) - self.BANK_NAMES_SHOWN
        return names + (f" und {more} weitere" if more > 0 else "")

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
