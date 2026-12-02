"""'dokumente einstufen': wichtigkeit, kategorie and unterkategorie for documents already in the archive.

Which documents (index, after the filters --tag/--seit/--bis; versions included - every file gets values):
- fields Gunnar set by hand are never touched (DocumentHeader.classification_by_hand; kategorie and
  unterkategorie belong together: one of them by hand keeps both);
- a document whose program-owned fields are all set is skipped (resumable) - unless --nochmal, or its values
  are only estimated and it may now get a call (an estimate is a stand-in);
- the rest: ClassificationEligibility says whether it may get the call. Yes: ONE small pseudonymised text
  call (ClassificationPrompt: title, sender, date, tags, summary, the first part of the transcript; never the
  file); no: the estimate table of regeln/einstufung.toml, no call, marked 'geschaetzt'.
Newest first; --limit N takes the N newest documents that need a call (the estimates are free and all done).
The budget (default RunBudget.DEFAULT_USD) is checked before each call with the estimate of the calls in
flight; --parallel N calls at a time (only the call runs in a worker; reading, writing and indexing stay on
this thread). Transient API errors are retried like the intake's (ScanCallRetry); a refused or missing key
stops the run; any other failure is named and the run goes on. A preview (--dry-run) sends and writes nothing.
Writing: ClassificationStamp.program on the sidecar through DocumentStore.rewrite (nothing else in the
sidecar changes) and the index of that document. Under the archive run lock."""
from __future__ import annotations

import datetime as dt
import logging
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable

from ..archive.archive_session import ArchiveSession
from ..archive.archived_document import ArchivedDocument
from ..archive.classification_info import ClassificationInfo
from ..documents_error import DocumentsError
from ..intake.archive_run_lock import ArchiveRunLock
from ..intake.run_budget import RunBudget
from ..intake.source_rules import SourceRules
from ..pseudonym.pseudonym_terms import PseudonymTerms
from ..pseudonym.pseudonymiser import Pseudonymiser
from ..scan.ai.scan_call_retry import ScanCallRetry
from ..transcription.claude_transcriber import ClaudeTranscriber
from ..transcription.errors import ApiAuthenticationError, ApiKeyMissingError, TranscriptionError
from ..transcription.model_catalog import ModelCatalog
from ..transcription.transcriber_factory import TranscriberFactory
from .classification import Classification
from .classification_backfill_report import ClassificationBackfillReport
from .classification_eligibility import ClassificationEligibility
from .classification_error import ClassificationError
from .classification_prompt import ClassificationPrompt
from .classification_stamp import ClassificationStamp

log = logging.getLogger("papierkram.documents.classification")


class ClassificationBackfill:
    DEFAULT_MODEL = "claude-haiku-5-5"       # measured 2026-12-02 on invented documents (docs/archiv.md)
    MAX_PARALLEL = 8                         # as the intake (Intake.MAX_PARALLEL)
    PROGRESS_EVERY = 100
    COST_STEP = Decimal("0.000001")
    TRUNCATED_ADVICE = "erneut versuchen ('dokumente einstufen' setzt fort)"

    def __init__(self, ctx, *, model: str | None = None, budget: Decimal | None = None, limit: int | None = None,
                 parallel: int = 4, dry_run: bool = False, again: bool = False, tag: str = "",
                 since: dt.date | None = None, until: dt.date | None = None,
                 progress: Callable[[str], None] | None = None):
        if not 1 <= parallel <= self.MAX_PARALLEL:
            raise ClassificationError(f"--parallel {parallel}: 1 bis {self.MAX_PARALLEL} erwartet")
        if limit is not None and limit < 0:
            raise ClassificationError(f"--limit {limit}: 0 oder mehr erwartet")
        self.ctx = ctx
        self.model = ModelCatalog.check_priced(model or self.DEFAULT_MODEL, "--modell")
        self.budget = budget if budget is not None else RunBudget.DEFAULT_USD
        self.limit = limit
        self.parallel = parallel
        self.dry_run = dry_run
        self.again = again
        self.tag = tag
        self.since, self.until = since, until
        self.progress = progress
        self.today = dt.date.today()

    def run(self) -> ClassificationBackfillReport:
        if self.dry_run:
            session = ArchiveSession(self.ctx, quiet=True)
            return self._plan(session)
        with ArchiveRunLock(self.ctx.data_dir, command="papierkram dokumente einstufen"):
            session = ArchiveSession(self.ctx, quiet=True)
            report = self._plan(session)
            self._estimate_all(session, report)
            self._calls(session, report)
        return report

    # --- which documents -----------------------------------------------------------------------------
    def _plan(self, session: ArchiveSession) -> ClassificationBackfillReport:
        rules = session.classification
        prompt = ClassificationPrompt(rules)
        eligibility = ClassificationEligibility(PseudonymTerms.switch_on(self.ctx.config),
                                                SourceRules.load(self.ctx).excluded_addresses)
        report = ClassificationBackfillReport(dry_run=self.dry_run, model=self.model, budget=self.budget)
        docs = sorted((d for d in session.repo.all() if self._selected(d)),
                      key=lambda d: (d.date, d.path), reverse=True)
        report.seen = len(docs)
        calls = []
        for doc in docs:
            owned = self.program_fields(doc)
            if not owned:
                report.all_by_hand += 1
                report.complete += 1
                continue
            reason = eligibility.reason(doc)
            missing = any(not self._has(doc, f) for f in owned)
            stand_in = doc.classification_source == ClassificationInfo.ESTIMATED and reason == eligibility.OK
            if not (self.again or missing or stand_in):
                report.complete += 1
                continue
            if reason == eligibility.OK:
                calls.append(doc)
            else:
                report.estimates.append((doc, reason))
        if self.limit is not None and len(calls) > self.limit:
            report.later = len(calls) - self.limit
            calls = calls[:self.limit]
        texts = session.repo.transcripts(d.sha256 for d in calls)
        for doc in calls:
            chars = len(self._user_text(prompt, doc, texts.get(doc.sha256, "")))
            estimate = ModelCatalog.cost(self.model, ClassificationPrompt.input_tokens(chars),
                                         ClassificationPrompt.OUTPUT_TOKENS) or Decimal(0)
            report.calls.append((doc, estimate))
        return report

    def _selected(self, doc: ArchivedDocument) -> bool:
        if self.tag and self.tag not in doc.tag_keys:
            return False
        if self.since is not None and doc.date < self.since:
            return False
        return self.until is None or doc.date <= self.until

    @staticmethod
    def program_fields(doc: ArchivedDocument) -> tuple[str, ...]:
        """the classification fields a run may write: all but the hand-set ones (the category pair together)"""
        hand = set(doc.classification_hand)
        if hand & {"kategorie", "unterkategorie"}:
            hand |= {"kategorie", "unterkategorie"}
        return tuple(f for f in ClassificationInfo.FIELDS if f not in hand)

    @staticmethod
    def _has(doc: ArchivedDocument, field: str) -> bool:
        value = {"wichtigkeit": doc.importance, "kategorie": doc.category, "unterkategorie": doc.subcategory}[field]
        return value is not None and value != ""

    @staticmethod
    def _user_text(prompt: ClassificationPrompt, doc: ArchivedDocument, text: str) -> str:
        return prompt.user_text(title=doc.title, sender=doc.sender,
                                date=doc.document_date.isoformat() if doc.document_date else "",
                                tags=doc.tags, summary=doc.summary, text=text, file_name=doc.original_name)

    # --- without a call ------------------------------------------------------------------------------
    def _estimate_all(self, session: ArchiveSession, report: ClassificationBackfillReport) -> None:
        rules = session.classification
        for doc, _ in report.estimates:
            value = rules.estimate(doc.tags, doc.sender, doc.title)
            try:
                self._write(session, doc, value, ClassificationInfo.ESTIMATED, "", None)
            except DocumentsError as e:
                report.failed.append((doc, str(e)))
            else:
                report.estimated_done.append((doc, value))
        if report.estimates:
            self._say(f"Gunnar, {len(report.estimated_done)} Dokument(e) ohne Aufruf geschätzt.")

    def _write(self, session: ArchiveSession, doc: ArchivedDocument, value: Classification, quelle: str,
               model: str, cost: Decimal | None) -> None:
        stored = session.store.open(doc.path)
        header = ClassificationStamp.program(stored.header, value, quelle, model, self.today, cost)
        if header != stored.header:
            session.index_document(session.store.rewrite(stored, header))

    # --- the calls -----------------------------------------------------------------------------------
    def _client(self) -> ClaudeTranscriber:
        if Pseudonymiser.from_config(self.ctx.config).broken:
            raise ClassificationError("Pseudonymisierung nicht möglich ([pseudonym]/[privat] in settings.toml prüfen) "
                                      "- nichts gesendet")
        transcriber = TranscriberFactory.create(self.ctx, None, local=False)
        if not isinstance(transcriber, ClaudeTranscriber):
            raise ClassificationError("kein API-Transkribierer - nichts gesendet")
        return transcriber

    def _calls(self, session: ArchiveSession, report: ClassificationBackfillReport) -> None:
        if not report.calls:
            return
        client = self._client()
        retry = ScanCallRetry(client)
        prompt = ClassificationPrompt(session.classification)
        beta = ClaudeTranscriber.FALLBACK_BETA if ModelCatalog.has_refusal_fallback(self.model) else None
        total, queue = len(report.calls), iter(report.calls)
        pending: dict = {}
        state = {"stop": False, "seen": 0}
        started = time.monotonic()
        self._say(f"Gunnar, ich stufe {total} Dokument(e) über die API ein ({self.model}, {self.parallel} "
                  "gleichzeitig) ...")

        def call(name: str, params: dict):
            def parse(answer: str, answered_by: str, usage):
                return prompt.answer(answer, name)
            return retry.call(name, lambda: client.pseudonymised_call(
                name, params, ClassificationPrompt.MAX_TOKENS, self.TRUNCATED_ADVICE, parse))

        def fill(pool) -> None:
            while len(pending) < self.parallel and not state["stop"]:
                target = next(queue, None)
                if target is None:
                    return
                doc, estimated = target
                in_flight = sum(e for _, e in pending.values())
                if report.spent + in_flight + estimated > self.budget:
                    report.budget_stop = len(report.done) + len(report.failed) + len(pending)
                    state["stop"] = True
                    return
                text = session.repo.transcripts([doc.sha256]).get(doc.sha256, "")
                params = prompt.build_params(self.model, self._user_text(prompt, doc, text), beta)
                pending[pool.submit(call, doc.sha256[:8], params)] = (doc, estimated)

        with ThreadPoolExecutor(max_workers=self.parallel) as pool:
            fill(pool)
            while pending:
                finished, _ = wait(list(pending), return_when=FIRST_COMPLETED)
                for future in finished:
                    doc, _ = pending.pop(future)
                    self._finish(session, report, doc, future, state)
                    state["seen"] += 1
                    if state["seen"] % self.PROGRESS_EVERY == 0 or state["seen"] == total:
                        self._say(f"  [{state['seen']}/{total}] eingestuft, bisher {report.spent:.4f} USD, "
                                  f"{time.monotonic() - started:.0f} s")
                fill(pool)
        report.seconds = time.monotonic() - started

    def _finish(self, session: ArchiveSession, report: ClassificationBackfillReport, doc: ArchivedDocument,
                future, state: dict) -> None:
        try:
            value, answered_by, usage = future.result()
        except (ApiAuthenticationError, ApiKeyMissingError) as e:
            report.failed.append((doc, str(e)))
            report.stopped = str(e)
            state["stop"] = True
            return
        except TranscriptionError as e:
            cost = e.usage.cost() if getattr(e, "usage", None) is not None else None
            report.spent += cost or Decimal(0)
            report.failed.append((doc, str(e)))
            log.warning("classification: %s failed: %s", doc.sha256[:8], type(e).__name__)
            return
        cost = (usage.cost() or Decimal(0)).quantize(self.COST_STEP, rounding=ROUND_HALF_UP)
        report.spent += cost
        try:
            self._write(session, doc, value, ClassificationInfo.API, answered_by, cost)
        except DocumentsError as e:
            report.failed.append((doc, str(e)))
            return
        report.done.append((doc, value, cost))

    def _say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
