"""The transcript and header of a FILED scan document made anew in place (Gunnar 2026-12-02). Taken: a filed
document whose cache entry the stage 'kopf' made for it as a filed one (HeaderEntry.update_filed: its transcript
changed since filing - a tie-break settled a number -, or its header had been built locally for the private name
list and [pseudonym] familiengespraeche_zur_api is on now), and - from runs before that key existed - an entry
marked replaces_private only (then done is decided by the scan note, see below).

Nothing is filed again: the PDF, its id, the transcript, Akten, Bereich and provenance stay; only the sidecar's
header is rewritten through the archive's own re-transcription rule (Retranscription.ownership/apply): every
model-owned field whose value still has the fingerprint of [transkription.stand] takes the new value, a field
changed by hand since (title, tags, the transcript, ...) is kept. The scan note: the parts the program writes
(ScanNote.PREFIXES, PRIVATE_NOTE, BANK_NOTE) are replaced by the note as filing would write it now, any other
part (Gunnar's) stays. [transkription] then names the header prompt and the cost of the readings plus the header
call, like any scan document with an API header; the '# Pseudonymisiert' line says the header came from
pseudonymised text. DocumentStore.rewrite refuses a sidecar changed meanwhile.

Done: after the rewrite the entry loses update_filed (a rerun does nothing). An older entry with replaces_private
only counts as done when the scan note no longer holds PRIVATE_NOTE (a note Gunnar removed by hand counts as done
too). A document gone from the archive or a failure is named; it is tried again by the next run."""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import replace

from ...archive.archive_session import ArchiveSession
from ...documents_error import DocumentsError
from ...intake.intake import Intake
from ...intake.retranscription import Retranscription
from .scan_note import ScanNote

log = logging.getLogger("papierkram.documents.scan")


class FiledHeaderUpdate:
    DONE = "Kopf ersetzt (statt lokalem Kopf wegen Namensliste)"
    RENEWED = "Abschrift und Kopf erneuert (Abschrift geändert)"

    def __init__(self, stage, view):
        self.stage = stage                  # FilingStage: report, cache, filed_result, PRIVATE_NOTE
        self.view = view
        self._bank_rule = None

    def run(self) -> None:
        targets = list(self._targets())
        if not targets:
            return
        session = ArchiveSession(self.stage.rc.ctx, quiet=True)
        retranscription = Retranscription(self.stage.rc.ctx, today=dt.date.today())
        for doc, pages, entry in targets:
            stored = session.store.find(doc.filing.sha256)
            if stored is None:
                self.stage.report.count("Kopf nicht ersetzt", doc.ref, f"{doc.filing.path}: nicht mehr im Archiv")
                continue
            parts = [p for p in (stored.header.scan_hinweis or "").split("; ") if p]
            if not entry.update_filed and self.stage.PRIVATE_NOTE not in parts:
                continue                    # done before (or Gunnar took the note out)
            result, fresh = self.stage.filed_result(doc, pages, entry)
            note = "; ".join([*filter(None, [fresh]), *(p for p in parts if not self._program_part(p))])
            owned, kept = retranscription.ownership(stored)
            try:
                done = retranscription.apply(session, stored, owned, kept, self._bank(), result,
                                             {"scan_hinweis": note})
            except DocumentsError as e:
                self.stage.report.count("Kopf nicht ersetzt", doc.ref, str(e))
                continue
            if entry.update_filed:
                self.stage.cache.put(doc.header_key, replace(entry, update_filed=False))
            what = f"{done.stored_path} - {done.title}"
            if done.kept:
                what += f" (von Hand geändert, behalten: {', '.join(done.kept)})"
            self.stage.report.count(self.DONE if entry.replaces_private else self.RENEWED, doc.ref, what)

    def _targets(self):
        """filed, current documents (in the archive) whose cache entry is to be taken (update_filed, or an older
        API entry replacing a private local one), for exactly the pages and transcript as they are now"""
        for doc in self.view.plan.documents:
            if doc.filing is None or not doc.filing.current or not doc.filing.path:
                continue
            entry = self.stage.cache.get(doc.header_key)
            if entry is None or not (entry.update_filed or (entry.replaces_private and not entry.bank)):
                continue
            pages = self.view.pages(doc)
            if entry.pages == pages.hashes and entry.text_sha256 == pages.transcript_sha256():
                yield doc, pages, entry

    def _program_part(self, part: str) -> bool:
        return part in (self.stage.PRIVATE_NOTE, self.stage.BANK_NOTE) or part.startswith(ScanNote.PREFIXES)

    def _bank(self):
        """the intake's bank rule (is_released keeps a document Gunnar released marked as such)"""
        if self._bank_rule is None:
            self._bank_rule = Intake(self.stage.rc.ctx, quiet=True).guard
        return self._bank_rule
