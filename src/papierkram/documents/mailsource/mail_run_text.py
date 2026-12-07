"""The lines 'dokumente mails' adds around the intake report: before it, what was selected from the
mails (mails found and read, attachments taken, skipped by reason); after it, the sender domains
(in a preview, or with --ausfuehrlich) and the mails that could not be read. JSON: the same as the
key 'mails' next to the intake report's keys."""
from __future__ import annotations

from .mail_run_report import MailRunReport
from .sender_domain_table import SenderDomainTable


class MailRunText:
    def __init__(self, report: MailRunReport, domains: SenderDomainTable, dry_run: bool, detailed: bool = False):
        self.report = report
        self.domains = domains
        self.dry_run = dry_run
        self.detailed = detailed

    def head(self) -> list[str]:
        r = self.report
        lines = [f"Mails: {r.selection} - {r.mails_found} mit Dokument-Anhang gefunden, {r.mails_read} gelesen, "
                 f"{r.attachments} Anhänge ausgewählt."]
        skipped = [f"{n} {reason}" for reason, n in sorted(r.skipped.items(), key=lambda x: (-x[1], x[0]))]
        if r.mails_excluded:
            skipped.append(f"{r.mails_excluded} Mail(s) von ausgeschlossenen Absendern")
        if skipped:
            lines.append(f"Ausgelassen: {', '.join(skipped)}.")
        if r.mails_address_excluded:
            lines.append(f"{r.mails_address_excluded} Mail(s) von oder an gemeinsame Postfächer "
                         "([mail] ohne_adresse) ausgelassen - nichts davon gelesen, abgelegt oder gesendet.")
        if r.mails_folder_excluded:
            lines.append(f"{r.mails_folder_excluded} Mail(s) nur in Ordnern ohne Post (Entwürfe, Vorlagen, Postausgang: "
                         "[mail] ohne_ordner) ausgelassen - keine gesendete oder empfangene Mail, nichts gelesen.")
        return lines

    def tail(self) -> list[str]:
        lines = self.domains.lines(self.detailed) if self.dry_run or self.detailed else []
        if self.report.failures:
            lines.append("Nicht lesbare Mails (übersprungen, sie bleiben in Thunderbird):")
            lines += [f"  {f.line()}" for f in self.report.failures]
        return lines

    def to_dict(self) -> dict:
        return {"mails": {**self.report.to_dict(), "absender_domains": self.domains.to_list()}}
