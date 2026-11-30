"""The lines 'dokumente mailtexte' puts around the intake report.

Head: what was selected (seeds, companions, reasons, accounts, shared mailboxes), the conversations by
standing (and the study rule's count), what is held back per pattern WITH the subjects, what --limit
left for later; then one line per staged conversation (ConversationRow) - in a preview every line (the
manager scans what would be sent), in a real run with --ausfuehrlich or up to MAX_LINES; then one cost
line: the estimate and the measured sum side by side.
Tail: the version links of the reconciliation, its notes and the mails that could not be read."""
from __future__ import annotations

from decimal import Decimal

from .conversation_row import ConversationRow
from .conversation_standing import ConversationStanding
from .mail_text_run_report import MailTextRunReport


class MailTextRunText:
    MAX_LINES = 40
    HANDLES = {"betreff": "Betreff", "absender": "Adresse", "id": "Mail", "konto": "Konto",
               "adresse": "gemeinsames Postfach (nie archiviert)"}
    ORIGINS = {"regeln": "Regeln", "aufruf": "Aufruf"}

    def __init__(self, report: MailTextRunReport, dry_run: bool, detailed: bool = False):
        self.report = report
        self.dry_run = dry_run
        self.detailed = detailed

    def head(self) -> list[str]:
        r, counts = self.report, self.report.counts
        S = ConversationStanding
        lines = [f"Mailtexte: {counts.seeds} Mail(s) ausgewählt, {counts.companions} Begleitmail(s) dazu "
                 f"(Studienregel: {counts.study_rule_documents} Dokumente)."]
        reasons = [f"{n} {reason}" for reason, n in sorted(counts.by_reason.items(), key=lambda x: (-x[1], x[0]))]
        if reasons:
            lines.append(f"Nicht ausgewählt: {', '.join(reasons)}.")
        if counts.by_account:
            lines.append("Ausgewählt je Konto: " + ", ".join(f"{a or '(ohne Konto)'} {n}"
                                                            for a, n in counts.by_account.items()) + ".")
        if counts.address_dropped:
            lines.append(f"{counts.address_dropped} Mail(s) von oder an gemeinsame Postfächer ([mail] ohne_adresse) "
                         "ausgelassen - nichts davon gelesen, abgelegt oder gesendet.")
        which = "zurückgehaltene Gespräche" if r.held_only else "Gespräche"
        removed = f", {r.count(S.REMOVED)} von Gunnar entfernt (nie wieder gelesen)" if r.count(S.REMOVED) else ""
        lines.append(f"{len(r.judged)} {which}: {r.count(S.KNOWN)} schon im Archiv, {r.count(S.NEW)} neu, "
                     f"{r.count(S.GROWN)} gewachsen{removed}.")
        lines += self._held_lines()
        for pattern, origin in r.unused_holds:
            lines.append(f"Achtung: Zurückhalten nach Mail '{pattern}' ({self.ORIGINS.get(origin, origin)}) hält in "
                         "diesem Lauf nichts zurück - die Mail ist in keinem ausgewählten Gespräch (gelöscht? "
                         "Zeitraum?). Antworten, die sie zitieren, gingen an die API.")
        if r.left_for_later:
            lines.append(f"--limit: {r.left_for_later} weitere neue oder gewachsene Gespräche bleiben für einen "
                         "späteren Lauf (nicht angesehen).")
        if r.rows and (self.dry_run or self.detailed or len(r.rows) <= self.MAX_LINES):
            lines.append("Gespräche (neueste zuerst):")
            lines += [f"  {row.line()}" for row in r.rows]
        elif r.rows:
            lines.append(f"{len(r.rows)} Gespräche bearbeitet (einzeln mit --ausfuehrlich).")
        lines.append(self._cost_line())
        return lines

    def _held_lines(self) -> list[str]:
        held = self.report.held_back
        if not held:
            return []
        lines = [f"Zurückgehalten (nie an die API): {len(held)} Gespräch(e)"
                 + (" - dieser Lauf legt sie nur lokal ab:" if self.report.held_only else ":")]
        groups: dict[tuple[str, str, str], list] = {}
        for h, standing in held:
            groups.setdefault((h.handle, h.pattern, h.origin), []).append((h, standing))
        for (handle, pattern, origin), items in groups.items():
            subjects = ", ".join(f"„{h.conversation.subject or '(ohne Betreff)'}“"
                                 + (" (über den gleichen Betreff)" if h.through_subject else "")
                                 + (" (lokal im Archiv)" if s.known else "")
                                 + (" (entfernt)" if s.state == ConversationStanding.REMOVED else "") for h, s in items)
            lines.append(f"  {self.HANDLES.get(handle, handle)} '{pattern}' ({self.ORIGINS.get(origin, origin)}): "
                         f"{len(items)} - {subjects}")
        return lines

    def _cost_line(self) -> str:
        rows = self.report.rows
        estimated = sum((r.estimated_usd for r in rows if r.estimated_usd is not None), Decimal(0))
        measured = sum((r.measured_usd for r in rows if r.measured_usd is not None), Decimal(0))
        usd = ConversationRow.usd
        return f"Kosten der Gespräche: geschätzt {usd(estimated, 4)} USD, gemessen {usd(measured, 4)} USD."

    def tail(self) -> list[str]:
        r = self.report
        lines = []
        if r.links:
            lines.append("Fortgesetzte Schriftwechsel (ältere Fassung zeigt auf die neue):")
            lines += [f"  {link.line()}" for link in r.links]
        lines += r.notes
        if r.unreadable:
            lines.append("Nicht lesbare Mails (Gespräch übersprungen, die Mails bleiben in Thunderbird):")
            lines += [f"  „{row.subject}“: {row.reason}" for row in r.unreadable]
        return lines

    def to_dict(self) -> dict:
        return self.report.to_dict()
