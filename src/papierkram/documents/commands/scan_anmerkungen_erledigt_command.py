"""papierkram scan anmerkungen erledigt <kennung ...> [--verworfen] [--notiz TEXT]: the agent ticks off marks it
handled itself (free text, 'nochmal_lesen', 'dublette') - state 'umgesetzt' (or 'verworfen') with the note;
rewrites the review page, which shows them pale."""
from __future__ import annotations

from ...cli.command import Command
from ..scan.annotations.annotation_session import AnnotationSession
from ..scan.scan_error import ScanError


class ScanAnmerkungenErledigtCommand(Command):
    def configure(self, parser):
        parser.add_argument("kennungen", nargs="+", metavar="KENNUNG", help="die Anmerkungen, z. B. A3 A7")
        parser.add_argument("--verworfen", action="store_true", help="nicht umgesetzt, sondern verworfen")
        parser.add_argument("--notiz", default="", help="was getan wurde oder warum verworfen")

    def run(self, args, ctx) -> int:
        with AnnotationSession(ctx, lock=True) as session:
            found = session.annotations.require(args.kennungen)
            closed = [f"{a.id} ({a.state})" for a in found if not a.is_open]
            if closed:
                raise ScanError(f"Anmerkung(en) {', '.join(closed)} sind nicht mehr offen")
            state = "verworfen" if args.verworfen else "umgesetzt"
            now = session.now()
            note = args.notiz.strip()
            for a in found:
                step = "" if args.verworfen else (note or "erledigt")
                session.annotations.put(a.closed(state, step, now, note if args.verworfen else ""))
            result = session.finish()
            ctx.output.info(f"Gunnar, {len(found)} Anmerkung(en) {state}.")
            for a in found:
                ctx.output.line("  " + session.targets.line(session.annotations.get(a.id)))
            ctx.output.line(f"  {result.line()}")
            return 0
