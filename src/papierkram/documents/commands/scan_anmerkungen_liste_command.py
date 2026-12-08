"""papierkram scan anmerkungen liste [--offen | --alle] [--json]: the work list of Gunnar's marks from the review
page - per mark its page or document now (feed, page, document number, title), the mark, the free text, the
state and what was done. Default: the open ones. Reads only."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..scan.annotations.annotation_session import AnnotationSession


class ScanAnmerkungenListeCommand(Command):
    def configure(self, parser):
        which = parser.add_mutually_exclusive_group()
        which.add_argument("--offen", action="store_true", help="nur offene (Standard)")
        which.add_argument("--alle", action="store_true", help="auch umgesetzte und verworfene")
        parser.add_argument("--json", action="store_true", help="vollständig als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        with AnnotationSession(ctx) as session:
            chosen = session.annotations.annotations if args.alle else session.annotations.open()
            if args.json:
                data = {"anmerkungen": [dict(a.to_dict(), ort=session.targets.describe(a)) for a in chosen],
                        "offen": len(session.annotations.open()), "gesamt": len(session.annotations.annotations),
                        "dateien": session.annotations.files}
                ctx.output.line(json.dumps(data, ensure_ascii=False, indent=2))
                return 0
            out = ctx.output
            total, still = len(session.annotations.annotations), len(session.annotations.open())
            if not chosen:
                out.info(f"Gunnar, keine {'' if args.alle else 'offenen '}Anmerkungen ({total} eingelesen).")
                return 0
            out.info(f"Gunnar, {len(chosen)} Anmerkung(en) ({still} offen von {total}):")
            for a in chosen:
                out.line("  " + session.targets.line(a))
            return 0
