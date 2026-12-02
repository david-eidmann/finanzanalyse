"""The header of a FILED scan document made anew in place (Gunnar 2026-12-02): a document filed with a header
built locally because its transcript names someone of the private name list, whose cache entry is now an API
header made for it (HeaderEntry.replaces_private: stage 'kopf' with [pseudonym] familiengespraeche_zur_api on).

Nothing is filed again: the PDF, its id, the transcript, Akten, Bereich and provenance stay; only the sidecar's
header is rewritten through the archive's own re-transcription rule (Retranscription.ownership/apply): every
model-owned field whose value still has the fingerprint of [transkription.stand] takes the new value, a field
changed by hand since (title, tags, the transcript, ...) is kept; the scan note loses exactly the part
FilingStage.PRIVATE_NOTE (anything else in it stays). [transkription] then names the header prompt and the cost
of the readings plus the header call, like any scan document with an API header; the '# Pseudonymisiert' line
says the header came from pseudonymised text. DocumentStore.rewrite refuses a sidecar changed meanwhile.

Done is decided by the archive: a filed document whose scan note no longer holds PRIVATE_NOTE is up to date (a
rerun does nothing; a note Gunnar removed by hand counts as done too). A document gone from the archive or a
failure is named; it is tried again by the next run."""
from __future__ import annotations

import datetime as dt
import logging

from ...archive.archive_session import ArchiveSession
from ...documents_error import DocumentsError
from ...intake.intake import Intake
from ...intake.retranscription import Retranscription

log = logging.getLogger("papierkram.documents.scan")


class FiledHeaderUpdate:
    DONE = "Kopf ersetzt (statt lokalem Kopf wegen Namensliste)"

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
            if self.stage.PRIVATE_NOTE not in parts:
                continue                    # done before (or Gunnar took the note out)
            result, _ = self.stage.filed_result(doc, pages, entry)
            note = "; ".join(p for p in parts if p != self.stage.PRIVATE_NOTE)
            owned, kept = retranscription.ownership(stored)
            try:
                done = retranscription.apply(session, stored, owned, kept, self._bank(), result,
                                             {"scan_hinweis": note})
            except DocumentsError as e:
                self.stage.report.count("Kopf nicht ersetzt", doc.ref, str(e))
                continue
            what = f"{done.stored_path} - {done.title}"
            if done.kept:
                what += f" (von Hand geändert, behalten: {', '.join(done.kept)})"
            self.stage.report.count(self.DONE, doc.ref, what)

    def _targets(self):
        """filed, current documents whose cache entry is an API header made in place of a private local one,
        for exactly the pages and transcript as they are now"""
        for doc in self.view.plan.documents:
            if doc.filing is None or not doc.filing.current or not doc.filing.path:
                continue
            entry = self.stage.cache.get(doc.header_key)
            if entry is None or entry.bank or not entry.replaces_private:
                continue
            pages = self.view.pages(doc)
            if entry.pages == pages.hashes and entry.text_sha256 == pages.transcript_sha256():
                yield doc, pages, entry

    def _bank(self):
        """the intake's bank rule (is_released keeps a document Gunnar released marked as such)"""
        if self._bank_rule is None:
            self._bank_rule = Intake(self.stage.rc.ctx, quiet=True).guard
        return self._bank_rule
