"""papierkram eingang [--dry-run] [--lokal] [--budget USD] [--limit N] [--parallel N] [--modell ID] [--nochmal]
[--ausfuehrlich] [--json]: everything Gunnar dropped, sorted (InboxSorter) - the quick inbox (core/
quick_inbox.py, its lokal/ never to the API), daten/inbox/ and daten/inbox/dokumente/ (with lokal/). Bank
files go to the bank import, raw scanner feeds stay for 'papierkram scan lauf' (named as their own way), the
rest goes through the document intake; what neither takes stays, named.
The options of the intake (IntakeOptions) apply to the archive part; --dry-run to both parts.
One run lock (the archive's, ArchiveRunLock) for the whole real run, taken before anything is collected."""
from __future__ import annotations

from ...cli.command import Command
from ...documents.intake.intake_options import IntakeOptions
from ...documents.intake.intake_output import IntakeOutput
from ...documents.intake.intake_presets import IntakePresets
from ...documents.intake.source_collector import SourceCollector
from ..inbox_sort_report import InboxSortReport
from ..inbox_sorter import InboxSorter


class EingangCommand(Command):
    def configure(self, parser):
        IntakeOptions.add(parser)

    def run(self, args, ctx) -> int:
        quick = ctx.quick_inbox
        collector = SourceCollector(ctx.data_dir, IntakePresets(), local=args.lokal, quick_inbox=quick)
        intake = IntakeOptions.intake(ctx, args)
        sorter = InboxSorter(ctx, collector, dry_run=args.dry_run)
        with intake.run_lock():         # busy: stops before anything is collected, imported or sent
            if not args.dry_run:
                sorter.ensure_folders()
            scans, sources = sorter.split_scans(sorter.collect())
            bank, documents = sorter.split(sources)
            sorter.bank(bank)
            report = intake.run(documents, collector.notes, collector.boilerplate, collector.not_filed)
        sort = InboxSortReport(ctx.data_dir, quick, bank, report, args.dry_run, scans)
        if sort.imported_any:
            ctx.backup_if_due()
        empty = (f"Gunnar, der Eingang ist leer ({sort.folders()})." if not sort.routes
                 else "Archiv: keine Datei für das Archiv.")
        code = IntakeOutput.finish(ctx, report, args.json, empty, args.ausfuehrlich,
                                   head=sort.lines(args.ausfuehrlich), extra={"eingang": sort.to_dict()})
        if not sort.ok:
            ctx.output.error(f"Gunnar, {sum(1 for r in sort.routes if r.route == r.BANK_STAYS)} Bankdatei(en) "
                             "bleiben im Eingang (Gründe oben) - sie gehen nie ans Archiv.")
            return 1
        return code
