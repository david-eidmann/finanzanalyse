"""finanz dokumente zeige <ref> [--text] [--json]: one archived document with all header fields,
its booking links and (with --text) the transcript. ref = id prefix (>= 4 hex) or file name."""
from __future__ import annotations

import json

from ...cli.command import Command
from ...core.money import Money
from ..archive.archive_session import ArchiveSession
from ..repository import DocumentRepository


class DokumenteZeigeCommand(Command):
    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("--text", action="store_true", help="auch die Transkription ausgeben")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx, quiet=args.json)
        doc = session.repo.get(args.ref)
        links = DocumentRepository(ctx.database).links_of(doc.sha256)
        text = session.store.open(doc.path).text if args.text else None
        out = ctx.output
        if args.json:
            data = {**doc.to_dict(), "verknuepfungen": links}
            if text is not None:
                data["text"] = text
            out.line(json.dumps(data, ensure_ascii=False, indent=1))
            return 0
        day = lambda d: f"{d:%d.%m.%Y}" if d else "-"
        out.info(f"Gunnar, {doc.title or doc.original_name}")
        rows = [("Datei", doc.path), ("id", doc.sha256), ("Original", doc.original_name),
                ("Datum", day(doc.document_date)), ("Eingang", day(doc.received_on)), ("Absender", doc.sender),
                ("Zusammenfassung", doc.summary), ("Schlagwörter", ", ".join(doc.tags)),
                ("Akten", ", ".join(doc.akten)),
                ("Betrag", Money.format(doc.amount_cents) if doc.amount_cents is not None else ""),
                ("fällig", day(doc.due_date) if doc.due_date else ""),
                ("Frist", f"{day(doc.deadline)} {doc.deadline_text}".strip() if doc.deadline else doc.deadline_text),
                ("Handlungsbedarf", doc.action), ("Seiten", "" if doc.pages is None else str(doc.pages)),
                ("Transkription", f"{doc.transcription_source} {doc.transcription_model}".strip()
                 + (", nur lokal" if doc.local_only else ""))]
        rows += [(r.art, r.wert) for r in doc.references]
        rows += [("Buchung", f"#{l['transaction_id']} ({l['linked_by']}{', abgelehnt' if l['rejected'] else ''})")
                 for l in links]
        width = max(len(k) for k, _ in rows)
        out.lines(f"{k:<{width}}  {v}" for k, v in rows if v)
        if text is not None:
            out.line()
            out.line(text.rstrip("\n"))
        return 0
