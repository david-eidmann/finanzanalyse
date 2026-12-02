"""papierkram dokumente nicht-aufgenommen [--art gescheitert|ausgelassen] [--grund <code>]
[--quelle mail|datei|eingang|scan] [--json]: the list 'nicht aufgenommen' - every source place a run of
'dokumente intake' or 'dokumente mails' looked at and did not archive (NotFiledListing; what got in
since by any way is not shown). With a mail index, a last line counts the mails 'dokumente mailtexte'
does not select (live, UnselectedMailRun; they are never on the list) with the command that lists them
(JSON 'mailtexte_nicht_ausgewaehlt', null without a mail index).

Text: the counts per kind and reason (with the code for --grund), then the failed sources one by one
(name, reason, where found, how often seen, what the API calls for it cost, the 'eintrag' handle that
'dokumente ausschliessen' takes); the left-out ones one by
one when a filter is given or when there are at most LEFT_OUT_SHOWN, else the hint how to list them -
so every entry is reachable by name. --json: everything (counts, entries with all fields)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ...mail.mail_error import MailError
from ..archive.archive_session import ArchiveSession
from ..archive.provenance import Provenance
from ..intake.cost_estimate import CostEstimate
from ..mailsource.unselected_mail_run import UnselectedMailRun
from ..mailtext.unselected_mails import UnselectedMails
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_listing import NotFiledListing
from ..notfiled.not_filed_reason import NotFiledReason


class DokumenteNichtAufgenommenCommand(Command):
    LEFT_OUT_SHOWN = 20

    def configure(self, parser):
        parser.add_argument("--art", choices=NotFiledReason.KINDS,
                            help="nur gescheiterte oder nur ausgelassene Quellen")
        parser.add_argument("--grund", choices=NotFiledReason.codes(), metavar="CODE",
                            help="nur dieser Grund: " + ", ".join(NotFiledReason.codes()))
        parser.add_argument("--quelle", choices=Provenance.KINDS, help="nur Mails, Dateien/Ordner, den Eingang oder Scan-Stapel")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        ArchiveSession(ctx, quiet=args.json)          # the index must be current: archived files are hidden
        listing = NotFiledListing(ctx.database)
        filters = {"kind": args.art, "reason": args.grund, "origin": args.quelle}
        counts = listing.counts(**filters)
        entries = listing.entries(**filters)
        out = ctx.output
        unselected = self._unselected(ctx)
        if args.json:
            out.line(json.dumps({"filter": {"art": args.art, "grund": args.grund, "quelle": args.quelle},
                                 "anzahl": counts, "eintraege": [e.to_dict() for e in entries],
                                 "mailtexte_nicht_ausgewaehlt": unselected}, ensure_ascii=False, indent=1))
            return 0
        filtered = any(v is not None for v in filters.values())
        if not entries:
            out.info("Gunnar, auf der Liste 'nicht aufgenommen' steht " + ("für diese Auswahl " if filtered else "")
                     + "nichts. Sie füllt sich bei jedem Lauf von 'dokumente intake' und 'dokumente mails'.")
            self._unselected_line(out, unselected)
            return 0
        failed = [e for e in entries if e.failed]
        left_out = [e for e in entries if not e.failed]
        out.info(f"Gunnar, nicht im Archiv{' (Auswahl)' if filtered else ''}: {len(failed)} gescheitert, "
                 f"{len(left_out)} ausgelassen.")
        for kind, title in ((NotFiledReason.FAILED, "Gescheitert"), (NotFiledReason.LEFT_OUT, "Ausgelassen")):
            if counts.get(kind):
                out.line(f"{title}:")
                for code, n in counts[kind].items():
                    out.line(f"  {n:>5}  {NotFiledReason.of_code(code).label} (--grund {code})")
        if failed:
            out.line("Gescheitert, einzeln:")
            for e in failed:
                out.lines(self._entry(e), prefix="")
        if left_out:
            if filtered or len(left_out) <= self.LEFT_OUT_SHOWN:
                out.line("Ausgelassen, einzeln:")
                for e in left_out:
                    out.lines(self._entry(e), prefix="")
            else:
                out.line("Ausgelassen einzeln: 'papierkram dokumente nicht-aufgenommen --art ausgelassen' "
                         "(oder --grund <code>, --quelle mail|datei|eingang|scan).")
        self._unselected_line(out, unselected)
        return 0

    @staticmethod
    def _unselected(ctx) -> dict[str, int] | None:
        """the reason counts of the mails 'dokumente mailtexte' does not select (live, not on the list);
        None without a mail index"""
        try:
            return UnselectedMailRun(ctx).counts()
        except MailError:
            return None

    @staticmethod
    def _unselected_line(out, unselected: dict[str, int] | None) -> None:
        if unselected:
            out.line(f"Mailtexte nicht ausgewählt (nur gezählt, nicht auf dieser Liste): "
                     f"{UnselectedMails.hint(unselected)}.")

    @staticmethod
    def _entry(e: NotFiledEntry) -> list[str]:
        head = f"  {e.name}" + (f" ({e.file_type})" if e.file_type == NotFiledEntry.FOLDER else "")
        lines = [f"{head} - {e.reason.label}" + (f": {e.reason_text}" if e.reason_text else "")]
        seen = f"gesehen {e.first_seen:%d.%m.%Y}" if e.first_seen else ""
        if e.last_seen and e.last_seen != e.first_seen:
            seen += f" bis {e.last_seen:%d.%m.%Y}"
        facts = [e.where(), seen]
        if e.tries:
            facts.append(f"in {e.tries} Lauf" + ("" if e.tries == 1 else "en") + " nicht aufgenommen")
        if e.paid_calls:
            facts.append(f"bezahlt: {e.paid_calls} Aufruf" + ("" if e.paid_calls == 1 else "e")
                         + f", {CostEstimate.text(e.paid_usd)}")
        if e.sha256:
            facts.append(f"id {e.sha256[:8]}")
        facts.append(f"eintrag {e.handle[:8]}")       # for 'dokumente ausschliessen'
        lines.append("      " + "; ".join(f for f in facts if f))
        return lines
