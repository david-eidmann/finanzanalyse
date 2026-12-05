"""papierkram scan lauf [PFADE...] [--dry-run] [--bis seiten|gruppen] [--budget USD] [--parallel N] [--modell ID]
[--gruendlich] [--lokal] [--batch] [--warten] [--json]: raw scanner feeds into single archived
documents (ScanRun). Without paths the feeds of the quick inbox (and its lokal/: never to the API); given paths
are copied, the source stays. --batch: reading, grouping and headers through the Message Batches API (half price,
answer later, typically 5-10 rounds): the run submits and ends, the same command fetches and goes on; --warten stays
and polls (ScanBatch).
Progress lines during a real run without --json; a plain summary at the end (ScanReport). Waiting for a batch is
no failure (exit code 0)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..scan.scan_run import ScanRun
from ..scan.scan_run_context import ScanRunContext
from ..scan.scan_run_options import ScanRunOptions
from ..scan.scan_settings import ScanSettings
from ..scan.scan_store import ScanStore


class ScanLaufCommand(Command):
    def configure(self, parser):
        ScanRunOptions.add(parser)

    def run(self, args, ctx) -> int:
        options = ScanRunOptions.of(args)
        progress = None if options.json else ctx.output.line
        rc = ScanRunContext(ctx, ScanStore(ctx.data_dir), ScanSettings.from_config(ctx.config), options, progress)
        report = ScanRun(rc).run()
        if options.json:
            ctx.output.line(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            for line in report.lines():
                ctx.output.line(line)
        if report.failed:
            ctx.output.error(f"Gunnar, der Scan-Lauf ist nicht durchgelaufen: {report.stopped}")
            return 1
        if report.stays:
            ctx.output.error(f"Gunnar, {len(report.stays)} Scan-Stapel bleiben im Eingang (Gründe oben).")
            return 1
        return 0
