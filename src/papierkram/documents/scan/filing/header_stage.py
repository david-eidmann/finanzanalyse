"""Stage 'kopf' of 'scan lauf' (the only paid part of the filing): per planned document whose header is not
cached for exactly its ordered pages, ONE header-only call through the archive's own transcriber
(TranscriberFactory, HeaderPrompt, tag catalogue) on the document's transcript (the pages' current transcripts
in reading order, '<!-- Seite N -->' per page); hints from the grouping (title, sender, date).

Model: --modell, else with --gruendlich claude-opus-5-5, else [dokumente] modell. The answer is cached at once
(scan/koepfe/<key>.json), its key written into the plan document, the call into the ledger (stage 'kopf') - a
rerun, a crash or a later filing never pays twice. Budget: what is left of the run's --budget after the
earlier stages (RunBudget, stop before the next call would cross it; resumable). Calls on worker threads,
storing on the main thread. 401/403 stops; any other failure is named per document, which stays unfiled.

Never sent: a document with a page of a blocked feed, a document with an unread page (it waits), with --lokal
nothing at all. A filed document (current) needs no header.

Bank rule: before a header call, the intake's own BankRule checks exactly the transcript that would be sent
(HeaderBankCheck - the gate the intake applies to every header-only request). Refused: NO call; the header is
built locally (LocalTranscriber: titel/absender/datum from the grouping's hints, no summary, no tags) and cached
with the refusal (HeaderEntry.bank); the document is still filed (FilingStage). Such an entry is checked again on
every run until filed - a release by Gunnar ([freigabe] bankunterlagen_sha256 of the assembled PDF) then makes the
call. Cache key = model, prompt version, sha256 of the exact transcript and the ordered pages (HeaderCache).

Private name list (HeaderPrivateCheck): with [pseudonym] familiengespraeche_zur_api off, a transcript naming
someone of [privat] gets no call either (header built locally, entry with the reason). With the switch ON
(Gunnar 2026-12-02) a name hit no longer blocks: the document takes the normal header call, which goes out
pseudonymised like every header-only call (ClaudeTranscriber: terms of [pseudonym] and [privat] as
placeholders); the bank check stays in front. A header built locally for the name list is then not final:
every document whose entry is such a one - also a FILED one (catch-up: redo_private) - gets the call; the new
entry is marked replaces_private, and the filing stage updates the filed document's header (FiledHeaderUpdate).
A header built locally for the bank reason stays.
A FILED document whose transcript changed since its header was made (the entry's text_sha256 differs from the
pages' transcript now - e.g. a tie-break 'Drittlesung' settled a number) is treated like a new one: the checks
in front, then one header call (or the local header); its new entry is marked update_filed and the filing stage
rewrites the archived sidecar's transcript and header in place (FiledHeaderUpdate). filed_redo() decides both
reasons; filed_catch_up() lists them for the preview. A filed document Gunnar removed (no path, or taken out of
the archive later: PlanView.accounting.removed) is never asked.
An answer naming a protected term the call did not send is stored; the stage counts it as a notice."""
from __future__ import annotations

import datetime as dt
import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

from ...archive.tag_catalog import TagCatalog
from ...classification.classification_rules import ClassificationRules
from ...intake.cost_estimate import CostEstimate
from ...intake.run_budget import RunBudget
from ...localtext.extracted_text import ExtractedText
from ...pseudonym.pseudonym_session import PseudonymSession
from ...pseudonym.pseudonym_terms import PseudonymTerms
from ...transcription.local_transcriber import LocalTranscriber
from ...transcription.document_media_type import DocumentMediaType
from ...transcription.errors import ApiAuthenticationError, ApiCallError, TranscriptionError
from ...transcription.transcriber_factory import TranscriberFactory
from ...transcription.transcription_hints import TranscriptionHints
from ...transcription.transcription_request import TranscriptionRequest
from ..ai.usage_record import UsageRecord
from ..grouping.plan_document import PlanDocument
from ..scan_report import ScanReport
from ..scan_run_context import ScanRunContext
from .filing_report import FilingReport
from .header_bank_check import HeaderBankCheck
from .header_private_check import HeaderPrivateCheck
from .header_cache import HeaderCache
from .header_entry import HeaderEntry
from .plan_view import PlanView

log = logging.getLogger("papierkram.documents.scan")


@dataclass
class _Job:
    doc: PlanDocument
    key: str
    pages: tuple[str, ...]
    text_sha256: str
    request: TranscriptionRequest
    estimate: Decimal
    replaces_private: bool = False      # the document's header was built locally for the private name list
    update_filed: bool = False          # the document is filed: its sidecar takes the new header (FiledHeaderUpdate)


class HeaderStage:
    name = "kopf"
    THOROUGH_MODEL = "claude-opus-5-5"
    NOTE = ("Der Text ist die seitenweise Abschrift eines gescannten Papiers: jede Seite wurde einzeln von einem "
            "Modell gelesen, '<!-- Seite N -->' beginnt Seite N dieses Dokuments.")
    MAX_ERRORS_IN_A_ROW = 3

    def __init__(self, run: ScanRunContext):
        self.rc = run
        self.cache = HeaderCache(run.store.paths)
        self.report = FilingReport(self.name)
        self._stop = False
        self._errors = 0
        self._bank_check: HeaderBankCheck | None = None
        self._private_check = HeaderPrivateCheck(run.ctx.config)     # family papers: no header call either...
        self.to_api = PseudonymTerms.switch_on(run.ctx.config)       # ...unless Gunnar's switch sends them pseudonymised

    def model(self) -> str:
        o = self.rc.options
        return TranscriberFactory.chosen_model(self.rc.ctx, o.model or (self.THOROUGH_MODEL if o.thorough else None))

    def run(self, report: ScanReport) -> None:
        report.stage_reports[self.name] = self.report
        view = PlanView(self.rc.store, self.rc.settings.separator_side)
        model = self.model()
        jobs = self._jobs(view, model)
        if not jobs:
            return
        if self.rc.options.local:
            self.report.counts["wartet (--lokal)"] += len(jobs)
            return
        left = max(Decimal(0), self.rc.options.budget - report.cost)
        budget = RunBudget(left, CostEstimate(model))
        self._execute(view, jobs, budget, model)
        if self.report.stopped:
            report.stopped = self.report.stopped
            report.failed = self.report.failed

    # --- what needs a call -----------------------------------------------------------------------------
    def _jobs(self, view: PlanView, model: str) -> list[_Job]:
        tags = TagCatalog.load(self.rc.ctx).descriptions()
        classification = ClassificationRules.load(self.rc.ctx)
        jobs = []
        for doc in view.plan.documents:
            if doc.nr in view.accounting.removed:
                self.report.counts[FilingReport.REMOVED] += 1
                continue
            filed = doc.filing is not None and doc.filing.current
            reason = self.filed_redo(view, doc) if filed else ""
            if filed and not reason:
                self.report.counts["abgelegt"] += 1
                continue
            redo = reason == self.PRIVATE
            if reason == self.CHANGED:
                self.report.count("abgelegt, Abschrift geändert", doc.ref, "neuer Kopf, dann Begleitdatei erneuert")
            pages = view.pages(doc)
            if not len(pages):
                self.report.count("ohne Seiten", doc.ref, "keine gültige Seite im Plan")
                continue
            if pages.blocked:
                self.report.count("gesperrt", doc.ref, "enthält eine Seite eines gesperrten Stapels - nie gesendet")
                continue
            if pages.unread:
                self.report.count("wartet auf Lesung", doc.ref, "Seiten ungelesen: " + ", ".join(pages.unread))
                continue
            text = pages.transcript()
            text_sha = pages.transcript_sha256()
            key = self.cache.key(pages.hashes, model, text_sha)
            cached = self.cache.get(key)
            if cached is not None and not cached.bank:
                if filed and not cached.update_filed:          # the filing stage must still update the filed one
                    self.cache.put(key, replace(cached, update_filed=True,
                                                replaces_private=cached.replaces_private or redo))
                self.report.counts["schon im Cache"] += 1
                self._use(view, doc, key)
                continue
            request = TranscriptionRequest(
                path=Path(f"Scan-Dokument {doc.ref}.pdf"), media_type=DocumentMediaType.PDF, today=dt.date.today(),
                model=model, pages=len(pages), hints=self._hints(doc), known_tags=tags,
                extracted=ExtractedText(text), classification=classification)
            private = "" if self.to_api else self._private_check.refusal(doc.ref, text)
            refusal = private or self._bank().refusal(doc.ref, pages, text)
            if refusal:
                if cached is None or (self.to_api and cached.private):
                    local = LocalTranscriber().transcribe(request)
                    entry = HeaderEntry.of_result(local, pages.hashes, self._now(), text_sha, bank=refusal,
                                                  update_filed=filed)
                    self.cache.put(key, entry)
                elif filed and not cached.update_filed:
                    self.cache.put(key, replace(cached, update_filed=True))
                self._use(view, doc, key)
                self.report.count("privat: Kopf ohne API" if HeaderPrivateCheck.MARK in refusal
                                  else "Bankunterlage: Kopf ohne API", doc.ref, refusal)
                continue
            jobs.append(_Job(doc, key, pages.hashes, text_sha, request, CostEstimate(model).header(len(text)),
                             replaces_private=redo or (cached is not None and cached.private),
                             update_filed=filed))
        return jobs

    PRIVATE = "privat"          # header built locally for the private name list, switch now on
    CHANGED = "abschrift"       # the transcript changed since the header was made

    def filed_redo(self, view: PlanView, doc: PlanDocument) -> str:
        """why a FILED document (in the archive: it has a path) needs a new header: PRIVATE, CHANGED or ''"""
        if doc.filing is None or not doc.filing.path or not doc.header_key or doc.nr in view.accounting.removed:
            return ""
        entry = self.cache.get(doc.header_key)
        if entry is None:
            return ""
        if self.to_api and entry.private:
            return self.PRIVATE
        pages = view.pages(doc)
        if len(pages) and not pages.blocked and not pages.unread and entry.text_sha256 != pages.transcript_sha256():
            return self.CHANGED
        return ""

    def filed_catch_up(self, view: PlanView, model: str) -> list[tuple[PlanDocument, str, Decimal]]:
        """the FILED documents the next run gives a new header (filed_redo), with the reason and the estimate
        of the call (an upper bound: the checks in front may build it locally); nothing sent or written"""
        found = []
        for doc in view.plan.documents:
            reason = self.filed_redo(view, doc) if doc.filing is not None and doc.filing.current else ""
            if not reason:
                continue
            pages = view.pages(doc)
            if len(pages) and not pages.blocked and not pages.unread:
                found.append((doc, reason, CostEstimate(model).header(len(pages.transcript())) or Decimal(0)))
        return found

    def _bank(self) -> HeaderBankCheck:
        if self._bank_check is None:
            self._bank_check = HeaderBankCheck(self.rc.ctx, self.rc.store)
        return self._bank_check

    @staticmethod
    def _use(view: PlanView, doc: PlanDocument, key: str) -> None:
        if doc.header_key != key:
            view.put(replace(doc, header_key=key))

    @staticmethod
    def _now() -> str:
        return dt.datetime.now().isoformat(timespec="seconds")

    def _hints(self, doc: PlanDocument) -> TranscriptionHints:
        try:
            day = dt.date.fromisoformat(doc.date) if doc.date else None
        except ValueError:
            day = None
        return TranscriptionHints(date=day, title=doc.title or None, sender=doc.sender or None, note=self.NOTE)

    # --- calls -----------------------------------------------------------------------------------------
    def _execute(self, view: PlanView, jobs: list[_Job], budget: RunBudget, model: str) -> None:
        transcriber = TranscriberFactory.create(self.rc.ctx, model, local=False)
        pending = list(jobs)
        inflight = {}
        parallel = max(1, self.rc.options.parallel)
        pool = ThreadPoolExecutor(parallel, thread_name_prefix="scan-kopf")
        keys = iter(range(1, len(jobs) + 1))
        try:
            while pending or inflight:
                while pending and len(inflight) < parallel and not self._stop:
                    job = pending[0]
                    if not budget.fits(job.estimate):
                        budget.stop(job.estimate, job.doc.ref)
                        self._halt(budget.stop_text, failed=False)
                        break
                    pending.pop(0)
                    n = next(keys)
                    budget.reserve(n, job.estimate)
                    inflight[pool.submit(transcriber.transcribe, job.request)] = (job, n)
                if not inflight:
                    break
                done, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                for future in done:
                    job, n = inflight.pop(future)
                    self._store(view, job, n, future, budget, model)
        except KeyboardInterrupt:
            for future, (job, n) in list(inflight.items()):
                if future.done() and not future.cancelled():
                    self._store(view, job, n, future, budget, model)
            pool.shutdown(wait=False, cancel_futures=True)
            raise
        pool.shutdown(wait=True)
        for job in pending:
            self.report.count("wartet (Budget)" if not self.report.failed else "nicht gesendet", job.doc.ref,
                              "Kopf noch nicht erstellt")

    def _store(self, view: PlanView, job: _Job, n: int, future, budget: RunBudget, model: str) -> None:
        """main thread: cache, ledger, plan - at once"""
        error = future.exception()
        if error is None:
            result = future.result()
            entry = HeaderEntry.of_result(result, job.pages, self._now(), job.text_sha256,
                                          replaces_private=job.replaces_private, update_filed=job.update_filed)
            self.cache.put(job.key, entry)
            self._paid(job, n, entry.usage, entry.usd, budget, model)
            doc = view.plan.document(job.doc.nr)
            if doc is not None and doc.pages == job.doc.pages:
                view.put(replace(doc, header_key=job.key))
            self.report.counts["Kopf erstellt"] += 1
            if job.replaces_private:
                self.report.counts["davon statt lokalem Kopf (Namensliste, pseudonymisiert)"] += 1
            for kind in result.pseudonym_unsent:
                self.report.count(f"Hinweis: {PseudonymSession.notice(kind)}", job.doc.ref, "Antwort gespeichert")
            self._errors = 0
            self.rc.say(f"{job.doc.ref}: Kopf {entry.model} -> {entry.header['titel']!r} ({entry.usd} USD)")
            return
        if not isinstance(error, TranscriptionError):
            budget.settle(n, None, 1, called=False)
            raise error
        if error.usage is not None:
            usage = UsageRecord.to_dict(error.usage)
            self._paid(job, n, usage, UsageRecord.usd(error.usage), budget, model)
        else:
            budget.settle(n, None, 1, called=False)
        self.report.count("fehlgeschlagen", job.doc.ref, f"Kopf: {error}")
        if isinstance(error, ApiAuthenticationError):
            self._halt(str(error), failed=True)
        elif isinstance(error, ApiCallError):
            self._errors += 1
            if self._errors >= self.MAX_ERRORS_IN_A_ROW:
                self._halt(f"{self._errors} API-Fehler in Folge, zuletzt: {error}", failed=True)

    def _paid(self, job: _Job, n: int, usage: dict, usd: str, budget: RunBudget, model: str) -> None:
        self.rc.store.ledger.append(self.name, usage.get("model", model), key=job.key, usd=usd or None, usage=usage)
        cost = Decimal(usd) if usd else None
        budget.settle(n, cost, 1, per_page=False)
        if cost is not None:
            self.report.usd += cost

    def _halt(self, text: str | None, failed: bool) -> None:
        self._stop = True
        if self.report.stopped is None:
            self.report.stopped = text
            self.report.failed = failed
