"""papierkram dokumente zeige <ref> [--text] [--json]: one archived document with all header fields,
where it was found (Herkunft; a scan stack: feed and pages), its chunk label (Bereich: where the paper
lies, or 'offen' while its separator slip is not scanned) and scan note, its version link (Fassung von / Fassungen), the documents of the same mail (Gehört zusammen), its booking links and
(with --text) the transcript. ref = id prefix (>= 4 hex) or file name."""
from __future__ import annotations

import json

from ...cli.command import Command
from ...core.money import Money
from ..archive.archive_session import ArchiveSession
from ..repository import DocumentRepository
from .classification_display import ClassificationDisplay


class DokumenteZeigeCommand(Command):
    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("--text", action="store_true", help="auch die Transkription ausgeben")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx, quiet=args.json)
        doc = session.document(args.ref)
        links = DocumentRepository(ctx.database).links_of(doc.sha256)
        main = session.repo.find_sha(doc.version_of) if doc.version_of else None
        versions = session.repo.versions_of(doc.sha256)
        related = session.repo.related_by_mail(doc.sha256)
        text = session.store.open(doc.path).text if args.text else None
        out = ctx.output
        if args.json:
            data = {**doc.to_dict(), "fassungen": [v.sha256 for v in versions],
                    "zugehoerig": [d.sha256 for d in related], "verknuepfungen": links}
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
                ("Bereich", "offen (Trennzettel noch nicht gescannt)" if doc.chunk_open else doc.chunk_label),
                ("Scan-Hinweis", doc.scan_note),
                ("Betrag", Money.format(doc.amount_cents) if doc.amount_cents is not None else ""),
                ("fällig", day(doc.due_date) if doc.due_date else ""),
                ("Frist", f"{day(doc.deadline)} {doc.deadline_text}".strip() if doc.deadline else doc.deadline_text),
                ("Handlungsbedarf", doc.action), ("Seiten", "" if doc.pages is None else str(doc.pages)),
                ("Transkription", f"{doc.transcription_source} {doc.transcription_model}".strip()
                 + (", nur lokal" if doc.local_only else ""))]
        rows += ClassificationDisplay.rows(doc, session)
        rows += [(r.art, r.wert) for r in doc.references]
        rows += [("Herkunft" if i == 0 else "", p.line()) for i, p in enumerate(doc.origins)]
        if doc.version_of:
            rows.append(("Fassung von", f"{doc.version_of[:8]} {main.file_name}" if main
                         else f"{doc.version_of[:8]} (nicht im Archiv)"))
        rows += [("Fassungen" if i == 0 else "", f"{v.sha256[:8]} {v.file_name}") for i, v in enumerate(versions)]
        rows += [("Buchung", f"#{l['transaction_id']} ({l['linked_by']}{', abgelehnt' if l['rejected'] else ''})")
                 for l in links]
        width = max(len(k) for k, _ in rows)
        out.lines(f"{k:<{width}}  {v}" for k, v in rows if v)
        if related:
            out.line()
            out.line("Gehört zusammen (dieselbe Mail):")
            out.lines(f"  {d.sha256[:8]}  {d.file_name}  {d.title}".rstrip() for d in related)
        if text is not None:
            out.line()
            out.line(text.rstrip("\n"))
        return 0
