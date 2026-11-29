"""Per sender domain: how many attachments were selected, how many of them need an API call, their
pages and estimated cost - so Gunnar can choose exclusions (--ohne-absender, [mail] ohne_absender)
before the real run. Built from the selected sources' domains and the intake results, which come in
the same order (one result per source)."""
from __future__ import annotations

from decimal import Decimal

from ..intake.cost_estimate import CostEstimate
from ..intake.intake_file_result import IntakeFileResult
from .mail_source_error import MailSourceError
from .sender_domain_row import SenderDomainRow


class SenderDomainTable:
    TOP = 15

    def __init__(self, domains: list[str], results: list[IntakeFileResult]):
        if len(domains) != len(results):
            raise MailSourceError(f"Absender-Tabelle: {len(domains)} Domains für {len(results)} Ergebnisse "
                                  "des Eingangs - Programmfehler, bitte melden")
        rows: dict[str, SenderDomainRow] = {}
        for domain, r in zip(domains, results):
            row = rows.setdefault(domain, SenderDomainRow(domain))
            row.attachments += 1
            if r.estimated_usd is not None:
                row.api += 1
                row.pages += max(1, r.pages or 0)
                row.usd += r.estimated_usd
        self.rows = sorted(rows.values(), key=lambda x: (-x.usd, -x.attachments, x.domain))

    def lines(self, detailed: bool = False) -> list[str]:
        if not self.rows:
            return []
        shown = self.rows if detailed else self.rows[:self.TOP]
        width = max(len(r.domain) for r in shown)
        lines = ["Absender-Domains (Anhänge, davon an die API, Seiten, geschätzt) - ausschließen mit "
                 "--ohne-absender DOMAIN oder [mail] ohne_absender in regeln/archivquellen.toml:"]
        lines += [f"  {r.domain:<{width}}  {r.attachments:>5}  {r.api:>5}  {r.pages:>6} S.  "
                  f"{CostEstimate.text(r.usd):>12}" for r in shown]
        if len(self.rows) > len(shown):
            rest = self.rows[len(shown):]
            lines.append(f"  ... und {len(rest)} weitere Domains mit {sum(r.attachments for r in rest)} Anhängen, "
                         f"geschätzt {CostEstimate.text(sum((r.usd for r in rest), Decimal(0)))} "
                         "('--ausfuehrlich' zeigt alle)")
        return lines

    def to_list(self) -> list[dict]:
        return [r.to_dict() for r in self.rows]
