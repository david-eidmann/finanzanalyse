"""papierkram mail status: what the mail index holds (per account), when it ran, the check mark."""
from __future__ import annotations

from ...cli.command import Command
from ..check_mark import CheckMark
from ..mail_context import MailContext
from ..repository import MailRepository


class MailStatusCommand(Command):
    def run(self, args, ctx) -> int:
        path = ctx.data_dir.mail_index_path
        with MailContext(ctx).open_index() as index:
            repo = MailRepository(index)
            t = repo.totals()
            accounts = repo.account_counts()
            last_indexed = index.meta("last_indexed")
            mark = CheckMark(index).get()
        out = ctx.output
        size = sum(p.stat().st_size for p in path.parent.glob(path.name + "*") if p.is_file())
        out.info(f"Gunnar, Mail-Index {path} ({size / 1024 / 1024:.0f} MiB), zuletzt aktualisiert "
                 f"{last_indexed or 'nie'}, zuletzt geprüft {mark or 'nie'}.")
        out.line(f"  {t['messages']} Mails ({t['copies']} Ablageorte, davon {t['deleted_copies']} in Thunderbird "
                 f"gelöscht), {t['attachments']} Anhänge, {t['files']} Postfachdateien")
        out.line(f"  finanzrelevant: {t['finance']} (davon hoch: {t['finance_high']}); nicht lesbar: {t['errors']}")
        for a in accounts:
            out.line(f"  {a['account']:<28} {a['messages']:>7} Mails  {a['finance']:>6} Finanz  "
                     f"{(a['bytes'] or 0) / 1024 ** 3:6.2f} GiB")
        return 0
