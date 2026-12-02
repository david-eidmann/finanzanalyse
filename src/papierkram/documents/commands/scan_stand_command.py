"""papierkram scan stand [--json]: the page accounting of the scan cache so far (ScanStatus) - no API call."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..scan.scan_status import ScanStatus
from ..scan.scan_store import ScanStore


class ScanStandCommand(Command):
    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        status = ScanStatus(ScanStore(ctx.data_dir))
        if args.json:
            ctx.output.line(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            for line in status.lines():
                ctx.output.line(line)
        return 0
