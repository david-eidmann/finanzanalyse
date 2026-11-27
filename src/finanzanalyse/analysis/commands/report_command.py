"""finanz report [--json] [--stichtag JJJJ-MM-TT]

Start like every analysis command (RefreshedRun: Akten sync, categorise and link, one run), build the report data (ReportBuilder) and write it as
one standalone HTML file <data_dir>/reports/finanzbericht_<JJJJ-MM-TT>.html; --json prints the data."""
from __future__ import annotations

import datetime as dt
import json

from ...cli.command import Command
from ...core.atomic_writer import AtomicWriter
from ...depot.repository import DepotRepository
from ..analysis_error import AnalysisError
from ..depot_summary import DepotSummary
from ..finding_decision_store import FindingDecisionStore
from ..finding_engine import FindingEngine
from ..html_report import HtmlReport
from ..report_builder import ReportBuilder
from .refreshed_run import RefreshedRun


class ReportCommand(Command):
    FOLDER = "reports"

    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="die Berichtsdaten als JSON ausgeben statt HTML")
        parser.add_argument("--stichtag", help="Bericht zu diesem Tag (JJJJ-MM-TT), Standard heute")

    def run(self, args, ctx) -> int:
        today = self._day(args.stichtag)
        db = ctx.database
        refreshed = RefreshedRun(ctx, quiet=args.json, today=today)
        run, akten = refreshed.run, refreshed.akten
        findings = FindingEngine(run, akten, FindingDecisionStore(db).decisions()).findings()
        data = ReportBuilder(run, findings, refreshed.categorize_result, akten,
                             DepotSummary(DepotRepository(db)).to_dict()).build()
        if args.json:
            ctx.output.line(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        path = ctx.data_dir.root / self.FOLDER / f"finanzbericht_{today.isoformat()}.html"
        AtomicWriter(path).write_text(HtmlReport().render(data))
        ctx.output.info(f"Gunnar, der Finanzbericht steht in {path} ({data['summary']['findings']} Auffälligkeiten).")
        return 0

    @staticmethod
    def _day(text: str | None) -> dt.date:
        if text is None:
            return dt.date.today()
        try:
            return dt.date.fromisoformat(text)
        except ValueError:
            raise AnalysisError(f"--stichtag {text!r}: erwartet JJJJ-MM-TT") from None
