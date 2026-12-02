"""'dokumente mailtexte --namen-nachholen': the header call, pseudonymised, for the mail conversations that
were archived only locally because of Gunnar's private name list - after he turned the switch on
([pseudonym] familiengespraeche_zur_api). Nothing is archived again: each document keeps its file, id,
text, Akten and nur_lokal = true (other paths still treat it as local); only its header is made by ONE
pseudonymised header call (Retranscription with the old title and sender as hints: model-owned fields are
replaced, hand changes kept), and the sidecar notes it (HeaderBuilder: '# Pseudonymisiert: ...').

A document is taken only when ALL hold (anything else stays as it is):
- its original is a mail conversation (.mailtext - text only, never an image, never the lokal/ folder:
  mail conversations come from the mail index, not from a folder);
- nur_lokal = true and no header from the API yet (transkription.quelle = lokal) - a caught-up one has
  quelle api, so a second run continues where the first stopped (resumable);
- it is no version (fassung_von: shown through its main document);
- its text hits the private name list of settings.toml ([privat] nur_lokal / familienname; --ohne-inhalt
  is not accepted with this flag): a conversation without a hit was local for another reason (--lokal);
- none of its mails belongs to a conversation held back today ([zurueckhalten] of regeln/mailtexte.toml,
  --ohne-*, [mail] ohne_absender, the shared mailboxes, and the spread over the same subject - the planner
  decides; held_keys): held back means local, switch or not.
Newest first (date of the document); --limit N takes the N newest. The budget (--budget, default as the
intake) is checked before each call with the header estimate of its text (CostEstimate.header); a call that
would cross it is not made and the rest waits for the next run. --parallel N calls at a time (only the
call runs in a worker thread). A preview (--dry-run) sends nothing: count,
estimated cost, the list. A refused or missing key stops the run; any other failure is named and the run
goes on (exit code 1). Under the archive run lock."""
from __future__ import annotations

import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from decimal import Decimal
from typing import Callable

from ..archive.archive_session import ArchiveSession
from ..archive.archived_document import ArchivedDocument
from ..documents_error import DocumentsError
from ..intake.archive_run_lock import ArchiveRunLock
from ..intake.cost_estimate import CostEstimate
from ..intake.retranscription import Retranscription
from ..private_names import PrivateNames
from ..pseudonym.pseudonymiser import Pseudonymiser
from ..pseudonym.pseudonym_terms import PseudonymTerms
from ..transcription.errors import ApiAuthenticationError, ApiKeyMissingError, TranscriptionError
from ..transcription.transcriber_factory import TranscriberFactory
from .mail_source_error import MailSourceError
from .name_catch_up_report import NameCatchUpReport

log = logging.getLogger("papierkram.documents.mailsource")


class NameCatchUp:
    SUFFIX = ".mailtext"
    PROGRESS_EVERY = 25

    def __init__(self, ctx, model: str | None, budget: Decimal | None, limit: int | None, dry_run: bool,
                 progress: Callable[[str], None] | None = None, parallel: int = 1):
        self.ctx = ctx
        self.model = model
        self.budget = budget
        self.limit = limit
        self.dry_run = dry_run
        self.progress = progress
        self.parallel = max(1, parallel)

    def check_allowed(self) -> None:
        """MailSourceError before anything is read: the switch off, or the pseudonymiser cannot run"""
        if not PseudonymTerms.switch_on(self.ctx.config):
            raise MailSourceError(f"--namen-nachholen nur mit settings.toml [{PseudonymTerms.SECTION}] "
                                  f"{PseudonymTerms.SWITCH} = true (Gunnars Entscheidung) - nichts gelesen, nichts "
                                  "gesendet")
        pseudonymiser = Pseudonymiser.from_config(self.ctx.config)
        if pseudonymiser.broken:
            raise MailSourceError(f"--namen-nachholen: Pseudonymisierung nicht möglich ({pseudonymiser.broken}) - "
                                  "nichts gesendet")

    def run(self, held_keys: frozenset[str]) -> NameCatchUpReport:
        self.check_allowed()
        model = TranscriberFactory.chosen_model(self.ctx, self.model)
        estimate = CostEstimate(model)
        if self.dry_run:
            return self._judge(ArchiveSession(self.ctx, quiet=True), held_keys, estimate, model)
        with ArchiveRunLock(self.ctx.data_dir, command="papierkram dokumente mailtexte --namen-nachholen"):
            session = ArchiveSession(self.ctx, quiet=True)
            report = self._judge(session, held_keys, estimate, model)
            self._header_calls(session, report)
        return report

    # --- which documents -----------------------------------------------------------------------
    def _judge(self, session: ArchiveSession, held_keys: frozenset[str], estimate: CostEstimate,
               model: str) -> NameCatchUpReport:
        names = PrivateNames.from_config(self.ctx.config)
        repo = session.repo
        local = [d for d in repo.all() if self._local_conversation(d)]
        report = NameCatchUpReport(dry_run=self.dry_run, model=model, budget=self.budget,
                                   local_conversations=len(local))
        if not names:
            report.notes.append("[privat] nur_lokal ist leer - kein Gespräch ist wegen eines Namens lokal.")
            return report
        held = set(repo.mail_text_holders(held_keys)) if held_keys else set()
        texts = repo.transcripts(d.sha256 for d in local)
        targets = []
        for doc in local:
            text = texts.get(doc.sha256, "")
            if names.find([text]) is None:
                report.no_name += 1
            elif doc.sha256 in held:
                report.held_back += 1
            else:
                targets.append((doc, len(text)))
        targets.sort(key=lambda t: (t[0].document_date is not None, t[0].document_date, t[0].sha256), reverse=True)
        if self.limit is not None and len(targets) > self.limit:
            report.later = len(targets) - self.limit
            targets = targets[:self.limit]
        report.targets = [(doc, estimate.header(chars)) for doc, chars in targets]
        return report

    @classmethod
    def _local_conversation(cls, doc: ArchivedDocument) -> bool:
        return (doc.path.lower().endswith(cls.SUFFIX) and doc.local_only and doc.transcription_source == "lokal"
                and not doc.is_version)

    # --- the calls -----------------------------------------------------------------------------
    def _header_calls(self, session: ArchiveSession, report: NameCatchUpReport) -> None:
        """the calls, up to `parallel` at a time (only the API call runs in a worker; reading, the bank rule,
        writing and indexing stay on this thread); the budget counts measured cost plus the estimates of the
        calls in flight"""
        if not report.targets:
            return
        retranscription = Retranscription(self.ctx, model=self.model, allow_api=True, old_hints=True)
        stack = retranscription.api_transcriber()
        total, queue = len(report.targets), iter(report.targets)
        pending: dict = {}
        state = {"stop": False, "seen": 0}
        self._say(f"Gunnar, ich hole für {total} Gespräch(e) den Kopf pseudonymisiert über die API nach "
                  f"({self.parallel} gleichzeitig) ...")

        def fill(pool) -> None:
            while len(pending) < self.parallel and not state["stop"]:
                target = next(queue, None)
                if target is None:
                    return
                doc, estimated = target
                in_flight = sum(e for _, e, _ in pending.values())
                if self.budget is not None and report.spent + in_flight + estimated > self.budget:
                    report.budget_stop = len(report.done) + len(report.failed) + len(pending)
                    state["stop"] = True
                    log.info("name catch-up: budget reached")
                    return
                try:
                    job = retranscription.prepare(session, doc.path)
                except DocumentsError as e:
                    report.failed.append((doc, str(e)))
                    continue
                pending[pool.submit(stack.transcribe, job.request)] = (doc, estimated, job)

        with ThreadPoolExecutor(max_workers=self.parallel) as pool:
            fill(pool)
            while pending:
                finished, _ = wait(list(pending), return_when=FIRST_COMPLETED)
                for future in finished:
                    doc, _, job = pending.pop(future)
                    self._finish(session, retranscription, report, doc, job, future, state)
                    state["seen"] += 1
                    if state["seen"] % self.PROGRESS_EVERY == 0 or state["seen"] == total:
                        self._say(f"  [{state['seen']}/{total}] Gespräche bearbeitet, bisher {report.spent:.4f} USD")
                fill(pool)

    @staticmethod
    def _finish(session: ArchiveSession, retranscription: Retranscription, report: NameCatchUpReport,
                doc: ArchivedDocument, job, future, state: dict) -> None:
        try:
            result = retranscription.finish(session, job, future.result())
        except (ApiAuthenticationError, ApiKeyMissingError) as e:
            report.failed.append((doc, str(e)))
            report.stopped = str(e)
            state["stop"] = True
        except DocumentsError as e:
            cost = e.usage.cost() if getattr(e, "usage", None) is not None else None
            report.spent += cost or Decimal(0)
            report.failed.append((doc, str(e)))
            log.warning("name catch-up: %s failed: %s", doc.sha256[:8], type(e).__name__)
        else:
            report.spent += result.usage.cost() or Decimal(0)
            report.done.append((doc, result))

    def _say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
