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
call. Cache key = model, prompt version, sha256 of the exact transcript and the ordered pages (HeaderCache)."""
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
        self._private_check = HeaderPrivateCheck(run.ctx.config)     # family papers: no header call either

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
            if doc.filing is not None and doc.filing.current:
                self.report.counts["abgelegt"] += 1
                continue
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
                self.report.counts["schon im Cache"] += 1
                self._use(view, doc, key)
                continue
            request = TranscriptionRequest(
                path=Path(f"Scan-Dokument {doc.ref}.pdf"), media_type=DocumentMediaType.PDF, today=dt.date.today(),
                model=model, pages=len(pages), hints=self._hints(doc), known_tags=tags,
                extracted=ExtractedText(text), classification=classification)
            refusal = self._private_check.refusal(doc.ref, text) or self._bank().refusal(doc.ref, pages, text)
            if refusal:
                if cached is None:
                    local = LocalTranscriber().transcribe(request)
                    entry = HeaderEntry.of_result(local, pages.hashes, self._now(), text_sha, bank=refusal)
                    self.cache.put(key, entry)
                self._use(view, doc, key)
                self.report.count("privat: Kopf ohne API" if HeaderPrivateCheck.MARK in refusal
                                  else "Bankunterlage: Kopf ohne API", doc.ref, refusal)
                continue
            jobs.append(_Job(doc, key, pages.hashes, text_sha, request, CostEstimate(model).header(len(text))))
        return jobs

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
            entry = HeaderEntry.of_result(result, job.pages, self._now(), job.text_sha256)
            self.cache.put(job.key, entry)
            self._paid(job, n, entry.usage, entry.usd, budget, model)
            doc = view.plan.document(job.doc.nr)
            if doc is not None and doc.pages == job.doc.pages:
                view.put(replace(doc, header_key=job.key))
            self.report.counts["Kopf erstellt"] += 1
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
