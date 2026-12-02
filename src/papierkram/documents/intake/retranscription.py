"""'papierkram dokumente transkribieren': transcribe an archived document again and replace exactly the
model-owned fields (Sidecar.model_owned_fields: the value still has the fingerprint the last
transcription recorded); every field changed by hand since - by 'tag add', an editor, an agent, an
intake preset - is kept and named. --alles replaces all model fields. Akten, id, original, eingang
and nur_lokal are never touched (matched Akten are only added).

A nur_lokal document is refused unless allow_api. A bank statement is refused always
(BankRule on the archived original: recognised by banking or looking like one; a locally read type -
xlsx, csv, ... - is read again, checked by its text and tables and gets ONE header-only call, its
transcript is the fresh local text). Any failure happens before the rewrite, so the
sidecar stays untouched; DocumentStore.rewrite itself refuses when the sidecar changed on disk
while the transcription ran.

The API transcriber is layered as in the intake (TranscriberStack): a long PDF in page ranges, each
call retried on its own. A PDF the local reader cannot open goes as in the intake (no bank content
check possible, path and name checks still apply; local_unreadable on the request); a
password-protected or broken one is refused before anything is sent.

run(ref) opens the archive and builds the API stack for ONE document; rewrite(session, path, transcriber)
is the same work for a caller that handles many with one session and one stack (NameCatchUp; transcriber
is a callable, asked after the local checks). old_hints:
the old title and sender always go as hints (a local document's own hints - subject and counterpart of a
mail conversation - are model-owned by their fingerprint and would otherwise be dropped).

ownership(doc) and apply(...) are the two halves of finish for a caller that has the result already (a scan
document's header made by the scan stage 'kopf': FiledHeaderUpdate) - the same rule for hand changes."""
from __future__ import annotations

import datetime as dt
from pathlib import PureWindowsPath
from typing import Callable

from ..archive.provenance import Provenance

from ..archive.archive_session import ArchiveSession
from ..archive.field_fingerprint import FieldFingerprint
from ..transcription.model_catalog import ModelCatalog
from ..transcription.transcriber import Transcriber
from ..transcription.transcriber_factory import TranscriberFactory
from ..transcription.transcription_hints import TranscriptionHints
from ..transcription.transcription_request import TranscriptionRequest
from .akte_matcher import AkteMatcher
from .bank_rule import BankRule
from .bank_statement_guard import BankStatementGuard
from .file_inspection import FileInspection
from .header_builder import HeaderBuilder
from .intake_error import IntakeError
from .retranscription_job import RetranscriptionJob
from .retranscription_result import RetranscriptionResult
from .source_rules import SourceRules
from .transcriber_stack import TranscriberStack
from .zip_unpack import ZipUnpack


class Retranscription:
    def __init__(self, ctx, model: str | None = None, replace_all: bool = False, allow_api: bool = False,
                 today: dt.date | None = None, old_hints: bool = False):
        self.ctx = ctx
        self.model = ModelCatalog.check_selectable(model) if model else None
        self.replace_all = replace_all
        self.allow_api = allow_api
        self.today = today or dt.date.today()
        self.old_hints = old_hints

    def run(self, ref: str) -> RetranscriptionResult:
        session = ArchiveSession(self.ctx)
        path = session.document(ref).path
        return self.rewrite(session, path, self.api_transcriber)

    def api_transcriber(self):
        """the API stack as the intake layers it (TranscriberStack); IntakeError without an API transcriber"""
        transcriber = TranscriberFactory.create(self.ctx, self.model, local=False)
        if transcriber.source != "api":
            raise IntakeError("kein API-Transkribierer - nichts geändert")
        return TranscriberStack.api(transcriber, TranscriberFactory.max_output_tokens(self.ctx))

    def rewrite(self, session: ArchiveSession, path: str, transcriber: Callable[[], Transcriber]) -> RetranscriptionResult:
        """the document at path (index path) transcribed again and rewritten; transcriber() gives the API
        stack - asked only after the local checks (bank rule), as before"""
        job = self.prepare(session, path)
        return self.finish(session, job, transcriber().transcribe(job.request))

    def prepare(self, session: ArchiveSession, path: str) -> RetranscriptionJob:
        """every local step before the call: open, nur_lokal rule, owned fields, bank rule, request"""
        doc = session.store.open(path)
        old = doc.header
        name = doc.file_name
        if old.nur_lokal and not self.allow_api:
            raise IntakeError(f"{name}: ist nur lokal abgelegt (nur_lokal) und geht nicht an die API - "
                              "nur mit --api-erlauben, wenn Gunnar das ausdrücklich will")
        owned, kept = self.ownership(doc)
        inspection = FileInspection.of(doc.original_path, api=True)
        bank_rule = BankRule(BankStatementGuard(SourceRules.load(self.ctx)))
        bank_rule.check(
            doc.original_path, inspection.local_text, old.original, locally_unreadable=inspection.locally_unreadable,
            extracted=inspection.extracted, container_name=self.containers(old.herkunft))
        # the old date is always a hint: it may come from the intake's hints (old file name, mail date)
        # when the paper only names a month - without it a re-transcription would lose it
        hints = TranscriptionHints(date=old.datum,
                                   title=old.titel if ("titel" in kept or self.old_hints) and old.titel else None,
                                   sender=old.absender if ("absender" in kept or self.old_hints) and old.absender
                                   else None)
        request = TranscriptionRequest(doc.original_path, inspection.media_type, self.today, model=None,
                                       local_text=inspection.local_text, pages=inspection.pages, hints=hints,
                                       known_tags=session.catalog.descriptions(),
                                       local_unreadable=inspection.locally_unreadable,
                                       extracted=inspection.extracted,
                                       classification=session.classification)
        return RetranscriptionJob(doc, owned, kept, bank_rule, request)

    def ownership(self, doc) -> tuple[frozenset[str], tuple[str, ...]]:
        """(the model-owned fields a new result replaces, the fields changed by hand that stay)"""
        owned = set(FieldFingerprint.MODEL_FIELDS) if self.replace_all else doc.sidecar.model_owned_fields()
        return frozenset(owned), tuple(f for f in FieldFingerprint.MODEL_FIELDS if f not in owned)

    def finish(self, session: ArchiveSession, job: RetranscriptionJob, result) -> RetranscriptionResult:
        """the answer into the sidecar (model-owned fields replaced, kept ones restored) and the index"""
        return self.apply(session, job.doc, job.owned, job.kept, job.bank_rule, result)

    def apply(self, session: ArchiveSession, doc, owned: frozenset[str], kept: tuple[str, ...], bank_rule: BankRule,
              result, fields: dict | None = None) -> RetranscriptionResult:
        """result into doc's sidecar: owned fields replaced, kept ones restored, then `fields` (header fields the
        caller sets, e.g. the scan note) - written (DocumentStore.rewrite refuses a sidecar changed meanwhile)
        and indexed"""
        kept = list(kept)
        old = doc.header
        builder = HeaderBuilder(session.catalog, self.today, session.repo.tag_spellings())
        fresh = builder.transcribed(old, result)
        restore = {f: getattr(old, f) for f in kept if f != "text"}
        text = doc.text if "text" in kept else fresh.text
        header = fresh.header.replace(**restore, **(fields or {}))
        if bank_rule.is_released(doc.sha256):
            header = builder.bank_released(header)
        matches = [m for m in AkteMatcher(self.ctx.database).match(header.referenzen) if m.akte not in header.akten]
        if matches:
            header = header.replace(akten=builder.akten(header.akten, [m.akte for m in matches]))
        stored = session.store.rewrite(doc, header, text)
        session.index_document(stored)
        return RetranscriptionResult(
            sha256=stored.sha256, stored_path=stored.index_path, title=stored.header.titel,
            replaced=[f for f in FieldFingerprint.MODEL_FIELDS if f in owned], kept=kept, usage=result.usage,
            matched_akten=[m.text() for m in matches], pseudonymised=result.pseudonymised,
            pseudonym_unsent=result.pseudonym_unsent)

    @staticmethod
    def containers(places: tuple[Provenance, ...]) -> str:
        """the ZIP archives the document was unpacked from, for the bank rule ('' none): every place
        whose path or attachment names a member ('<archive>!/<member>'), the archives without folders"""
        sep = ZipUnpack.SEPARATOR
        found = []
        for place in places:
            where = (place.anhang if place.art == Provenance.MAIL else place.pfad) or ""
            if sep in where:
                outer, *inner = where.rsplit(sep, 1)[0].split(sep)
                found.append(sep.join([PureWindowsPath(outer).name, *inner]))
        return ", ".join(dict.fromkeys(found))
