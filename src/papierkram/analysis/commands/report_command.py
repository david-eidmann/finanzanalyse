"""papierkram report [--kategorie NAME] [--json] [--stichtag JJJJ-MM-TT]

Start like every analysis command (RefreshedRun: Akten sync, categorise and link, one run), build the report data (ReportBuilder) and write it as
one standalone HTML file <data_dir>/reports/finanzbericht_<JJJJ-MM-TT>.html; --json prints the data.
With --kategorie: the category report of one top category (CategoryReportBuilder, CategoryHtmlReport) as
<data_dir>/reports/kategorie_<name>_<JJJJ-MM-TT>.html; the name is checked before the run."""
from __future__ import annotations

import datetime as dt
import json

from ...cli.command import Command
from ...core.atomic_writer import AtomicWriter
from ...depot.repository import DepotRepository
from ..analysis_error import AnalysisError
from ..category_choice import CategoryChoice
from ..category_html_report import CategoryHtmlReport
from ..category_report_builder import CategoryReportBuilder
from ..depot_summary import DepotSummary
from ..finding_decision_store import FindingDecisionStore
from ..finding_engine import FindingEngine
from ..german_format import GermanFormat as G
from ..html_report import HtmlReport
from ..report_builder import ReportBuilder
from ..rule_files import RuleFiles
from ..rules_root import RulesRoot
from .refreshed_run import RefreshedRun


class ReportCommand(Command):
    FOLDER = "reports"

    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="die Berichtsdaten als JSON ausgeben statt HTML")
        parser.add_argument("--stichtag", help="Bericht zu diesem Tag (JJJJ-MM-TT), Standard heute")
        parser.add_argument("--kategorie", metavar="NAME",
                            help="Bericht zu einer Oberkategorie aus kategorien.toml (z. B. Lebensmittel): "
                                 "pro Monat, Jahr, Unterkategorie und Gegenpartei")

    def run(self, args, ctx) -> int:
        today = self._day(args.stichtag)
        if args.kategorie is not None:
            return self._category(args, ctx, today)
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

    def _category(self, args, ctx, today: dt.date) -> int:
        choice = CategoryChoice(RuleFiles(RulesRoot.from_context(ctx)).load(), args.kategorie)
        refreshed = RefreshedRun(ctx, quiet=args.json, today=today)
        data = CategoryReportBuilder(refreshed.run, choice).build()
        if args.json:
            ctx.output.line(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        path = ctx.data_dir.root / self.FOLDER / f"kategorie_{choice.slug}_{today.isoformat()}.html"
        AtomicWriter(path).write_text(CategoryHtmlReport().render(data))
        s = data["summary"]
        ctx.output.info(f"Gunnar, der Bericht zu {choice.top.path} steht in {path} "
                        f"({s['months']} Monate, zusammen {G.money(s['total_cents'])}).")
        return 0

    @staticmethod
    def _day(text: str | None) -> dt.date:
        if text is None:
            return dt.date.today()
        try:
            return dt.date.fromisoformat(text)
        except ValueError:
            raise AnalysisError(f"--stichtag {text!r}: erwartet JJJJ-MM-TT") from None
