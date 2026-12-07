"""One run of 'dokumente mailtexte' (design 'Mail-Schriftwechsel als Dokumente', section 6):

1. the whole mail index (MailCatalog) -> selection, conversations, window, holding back (MailTextPlanner;
   the address rule [mail] ohne_adresse, the mails whose attachment is archived); with a private name
   list (PrivateNames: settings.toml [privat] nur_lokal, --ohne-inhalt) the planner has the candidates
   read and judged (ConversationContentCheck, ConversationNames) - after the run lock, before anything
   is staged; the read mails are kept for the stager (ConversationReader, each mail read once). A hit
   (also a forward of such a mail) is no hold: the conversation is staged as a local source in this
   run (full text, never sent) and named in its own group (report.local_only) - unless the switch
   [pseudonym] familiengespraeche_zur_api is on: then it goes the normal, pseudonymised header call
   (report.pseudonymised; NameClassification);
2. every conversation judged against the archive by message keys (ConversationArchive): a known one is
   never rendered, staged or paid again; one that shares a mail with a conversation document Gunnar
   removed ('dokumente entfernen', the removal record) is never read either - also not when it grew -
   and gets ONE entry 'entfernt' on the list 'nicht aufgenommen'; a held-back one is not read at all and
   gets ONE entry 'zurueckgehalten' (unless it is archived already - locally - or removed);
   --nur-zurueckgehaltene takes exactly the held-back ones instead of the free ones and needs --lokal
   (else MailSourceError before the index is opened - fail closed); a hold through a shared mailbox
   (handle 'adresse') is never taken;
3. --limit N: only the N newest new or grown conversations go on, the others are not looked at (the
   report counts them; a real run lists each as 'nicht_versucht', as 'intake --limit' does);
4. a real run takes the run lock before anything is collected (as MailArchiveRun); each conversation is
   staged (ConversationStager) into the run's MailStaging folder - one whose mail cannot be read is listed
   as 'nicht_lesbar', one that fails otherwise (a file error) as 'fehler', and skipped; the run goes on;
5. ONE Intake.run over all staged conversations (identical bytes are 'schon im Archiv' by sha256 as for
   any file; budget, preview, list, paid failures unchanged);
6. real run only: ConversationVersions.reconcile over all selected conversations (still under the lock).

The mail index is only read; the staging folder is gone afterwards in every case."""
from __future__ import annotations

import contextlib
import logging
from datetime import datetime
from typing import Callable, Iterable

from ...mail.mail_catalog import MailCatalog
from ...mail.mail_context import MailContext
from ...mail.message_reader import MessageReader
from ..archive.archive_session import ArchiveSession
from ..intake.archive_run_lock import ArchiveRunLock
from ..intake.intake import Intake
from ..intake.intake_presets import IntakePresets
from ..intake.intake_report import IntakeReport
from ..intake.not_filed_run import NotFiledRun
from ..mailtext.conversation_names import ConversationNames
from ..mailtext.held_back import HeldBack
from ..mailtext.hold_back import HoldBack
from ..mailtext.mail_text_planner import MailTextPlanner
from ..mailtext.mail_text_rules import MailTextRules
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from ..pseudonym.pseudonym_terms import PseudonymTerms
from ..removal.removal_record import RemovalRecord
from ..transcription.transcriber_factory import TranscriberFactory
from .address_exclusion import AddressExclusion
from .folder_exclusion import FolderExclusion
from .conversation_archive import ConversationArchive
from .conversation_content_check import ConversationContentCheck
from .conversation_place import ConversationPlace
from .conversation_reader import ConversationReader
from .conversation_row import ConversationRow
from .conversation_stager import ConversationStager
from .conversation_standing import ConversationStanding
from .conversation_versions import ConversationVersions
from .mail_source_error import MailSourceError
from .mail_staging import MailStaging
from .mail_text_run_report import MailTextRunReport
from .name_classification import NameClassification
from .name_verdict_store import NameVerdictStore
from .staged_conversation import StagedConversation

log = logging.getLogger("papierkram.documents.mailsource")


class MailTextRun:
    PROGRESS_EVERY = 100
    FLAGS = {"betreff": "--ohne-betreff", "absender": "--ohne-absender", "id": "--ohne-id", "konto": "--ohne-konto"}

    def __init__(self, ctx, rules: MailTextRules, hold_back: HoldBack, intake: Intake, presets: IntakePresets,
                 local: bool = False, held_only: bool = False, since: str | None = None, until: str | None = None,
                 ids: Iterable[int] = (), progress: Callable[[str], None] | None = None,
                 names: ConversationNames | None = None, classify_only: bool = False):
        if held_only and not local:
            raise MailSourceError("--nur-zurueckgehaltene geht nur mit --lokal: zurückgehaltene Gespräche gehen nie "
                                  "an die API - nichts gelesen")
        if classify_only and (intake.dry_run or held_only):
            raise MailSourceError("--nur-einordnen ordnet die Namen wirklich ein und legt nichts ab - nicht mit "
                                  "--dry-run oder --nur-zurueckgehaltene")
        self.ctx = ctx
        self.rules = rules
        self.hold_back = hold_back
        self.names = names or ConversationNames()
        self.intake = intake
        self.presets = presets
        self.local = local
        self.held_only = held_only
        self.since, self.until, self.ids = since, until, tuple(ids)
        self.progress = progress
        self.classify_only = classify_only

    def run(self) -> tuple[MailTextRunReport, IntakeReport]:
        with contextlib.ExitStack() as stack:
            index = stack.enter_context(MailContext(self.ctx).open_index())
            if not self.intake.dry_run:      # the run lock before anything is judged or staged; Intake.run takes it again
                stack.enter_context(ArchiveRunLock(self.ctx.data_dir))
            repo = ArchiveSession(self.ctx, quiet=True).repo
            planner = self._planner(repo, self.since, self.until, self.ids)
            archive = ConversationArchive(repo, RemovalRecord(self.ctx.data_dir).blocked_mail_texts())
            reader = ConversationReader(MessageReader(index))
            decision = NameClassification(self.names, NameVerdictStore(self.ctx.data_dir),
                                          lambda: self.intake.transcriber(local=False),
                                          TranscriberFactory.chosen_model(self.ctx, self.intake.model),
                                          self.intake.dry_run, self.intake.budget,
                                          to_api=PseudonymTerms.switch_on(self.ctx.config))
            # --lokal (also --nur-zurueckgehaltene): everything is stored locally anyway - no name check, no call
            needed = self.names and not self.local and not self.held_only
            check = ConversationContentCheck(decision, archive, reader, self.progress) if needed else None
            plan = planner.plan(MailCatalog(index).entries(), check)
            self.intake.deduct(decision.spent)          # the classification is paid from the run's budget
            free = archive.classify(plan.conversations)
            held = list(zip(plan.held_back, archive.classify(h.conversation for h in plan.held_back)))
            # --nur-zurueckgehaltene: the held-back ones that may be archived locally; a conversation held
            # through a shared mailbox ([mail] ohne_adresse, HeldBack.ADDRESS) is out entirely, also locally
            taken = [(h, s) for h, s in held if self.held_only and self._local_allowed(h)]
            judged = [s for _, s in taken] if self.held_only else free
            report = MailTextRunReport(plan.counts, held_back=held, judged=judged, held_only=self.held_only,
                                       unused_holds=list(plan.unmatched_ids),
                                       name_patterns=[(p.written, p.origin) for p in self.names.patterns],
                                       name_read=check.read if check else 0)
            private = {id(h.conversation): h for h in plan.local_only}
            report.local_only = [(private[id(s.conversation)], s) for s in free     # new or grown: staged locally
                                 if id(s.conversation) in private and s.taken and not self.held_only]
            report.cleared = [(decision.cleared[id(s.conversation)], s) for s in free
                              if id(s.conversation) in decision.cleared and id(s.conversation) not in private
                              and s.taken and not self.held_only]
            report.pseudonymised = [(decision.pseudonymised[id(s.conversation)], s) for s in free
                                    if id(s.conversation) in decision.pseudonymised
                                    and id(s.conversation) not in private and s.taken and not self.held_only]
            report.classification = (decision.calls, decision.spent, decision.estimate_per_call, decision.stopped)
            report.classify_only = self.classify_only
            if self.classify_only:              # the numbers for Gunnar before the big run: nothing staged or stored
                log.info("dokumente mailtexte --nur-einordnen: %d calls", decision.calls)
                return report, IntakeReport(budget=self.intake.budget)
            left_out = [self._held_entry(h) for h, s in held if s.taken and (h, s) not in taken]
            left_out += [self._removed_entry(s) for s in [*free, *(s for _, s in held)]
                         if s.state == ConversationStanding.REMOVED]
            targets = [s for s in judged if s.taken]               # newest first (the plan's order)
            if self.intake.limit is not None and len(targets) > self.intake.limit:
                report.left_for_later = len(targets) - self.intake.limit
                if not self.intake.dry_run:     # as 'intake --limit': a real run lists the rest (a preview never)
                    left_out += [ConversationPlace(s.conversation).entry(
                        NotFiledReason.NOT_TRIED, f"nicht versucht - --limit {self.intake.limit} erreicht")
                        for s in targets[self.intake.limit:]]
                targets = targets[:self.intake.limit]
            staging = stack.enter_context(MailStaging(self.ctx.data_dir))
            staged: list[StagedConversation] = []
            try:
                self._stage(targets, ConversationStager(reader, staging, self.presets, self.local),
                            report, left_out, staged, frozenset(private))
            except BaseException:       # Ctrl+C or an error outside one conversation: Intake.run is never reached
                NotFiledRun(self.intake, left_out).record([s.source for s in staged], [],
                                                          real_run=not self.intake.dry_run)
                raise
            if staged:
                self._say(f"Prüfe {len(staged)} Gespräch(e) (Prüfsumme, Archiv, Kosten) ...")
            intake_report = self.intake.run([s.source for s in staged], [], [], left_out)
            report.rows = sorted(self._rows(staged, intake_report) + report.rows, reverse=True,   # newest first
                                 key=lambda row: (row.last is not None, row.last or datetime.min))
            if not self.intake.dry_run:
                conversations = [*plan.conversations, *(h.conversation for h in plan.held_back)]
                report.links, report.notes = ConversationVersions(ArchiveSession(self.ctx, quiet=True)).reconcile(
                    conversations)
        log.info("dokumente mailtexte: %d judged, %d staged, %d unreadable, %d linked", len(judged), len(staged),
                 len(report.unreadable), len(report.links))
        return report, intake_report

    def held_message_keys(self) -> frozenset[str]:
        """the message keys of every conversation held back today (the planner over the whole index, with
        the holds of the rules and the call, the shared mailboxes and the spread over the same subject) - no
        name check, no lock, nothing staged or sent (NameCatchUp leaves their documents local)"""
        with MailContext(self.ctx).open_index() as index:
            repo = ArchiveSession(self.ctx, quiet=True).repo
            planner = self._planner(repo, None, None, ())
            plan = planner.plan(MailCatalog(index).entries(), None)
        return frozenset(k for h in plan.held_back for k in h.conversation.message_keys)

    def _planner(self, repo, since, until, ids) -> MailTextPlanner:
        """the planner with the shared mailboxes ([mail] ohne_adresse), the folders without post ([mail] ohne_ordner)
        and the archived attachments"""
        rules = self.intake.rules
        return MailTextPlanner(self.rules, self.hold_back, AddressExclusion(rules.excluded_addresses),
                               FolderExclusion(rules.excluded_mail_folders), repo.mail_attachment_keys(),
                               since, until, ids)

    def _stage(self, targets: list[ConversationStanding], stager: ConversationStager, report: MailTextRunReport,
               left_out: list[NotFiledEntry], staged: list[StagedConversation],
               private: frozenset[int] = frozenset()) -> None:
        """fills staged (kept by the caller when the staging stops as a whole); private: id() of the
        conversations that hit the private name list - staged as local sources"""
        if targets:
            self._say(f"Gunnar, ich lese die Mails von {len(targets)} Gespräch(en) nach {stager.staging.path} ...")
        for number, standing in enumerate(targets, 1):
            try:
                staged.append(stager.stage(standing, number, local=id(standing.conversation) in private))
            except stager.errors() as e:
                log.warning("conversation %r not staged: %s", standing.conversation.subject, e)
                left_out.append(ConversationPlace(standing.conversation).entry(
                    NotFiledReason.UNREADABLE, f"Mail nicht lesbar ({e})"))
                report.rows.append(ConversationRow.of(standing, None, None, self.intake.dry_run, reason=str(e)))
            except Exception as e:      # noqa: BLE001 - a file error of one conversation never ends the run
                log.error("conversation %r not staged", standing.conversation.subject, exc_info=e)
                text = f"{type(e).__name__}: {e}"
                left_out.append(ConversationPlace(standing.conversation).entry(
                    NotFiledReason.ERROR, f"Gespräch nicht bereitgestellt ({text})"))
                report.rows.append(ConversationRow.of(standing, None, None, self.intake.dry_run, reason=text))
            if number % self.PROGRESS_EVERY == 0 or number == len(targets):
                self._say(f"  [{number}/{len(targets)}] Gespräche gelesen")

    def _rows(self, staged: list[StagedConversation], intake_report: IntakeReport) -> list[ConversationRow]:
        results = {r.source: r for r in intake_report.results}
        return [ConversationRow.of(s.standing, s.chars, results.get(self.intake.shown_source(s.source)),
                                   self.intake.dry_run) for s in staged]

    @staticmethod
    def _local_allowed(held: HeldBack) -> bool:
        """may be archived locally (--nur-zurueckgehaltene --lokal): every hold but a shared mailbox's"""
        return held.handle != HeldBack.ADDRESS

    def _held_entry(self, held: HeldBack) -> NotFiledEntry:
        through = f" (gleicher Betreff „{held.through_subject}“ wie Zurückgehaltenes)" if held.through_subject else ""
        if not self._local_allowed(held):
            text = (f"zurückgehalten: gemeinsames Postfach '{held.pattern}' ([mail] ohne_adresse){through} - "
                    "nichts gelesen, nichts gesendet, wird nie archiviert (auch nicht lokal)")
        else:
            where = "Regeln (regeln/mailtexte.toml [zurueckhalten], Adressen auch [mail] ohne_absender)" \
                if held.origin == "regeln" else f"Aufruf ({self.FLAGS.get(held.handle, held.handle)})"
            text = (f"zurückgehalten: {held.handle} '{held.pattern}' aus {where}{through} - nichts gelesen, nichts "
                    "gesendet; lokal ablegen: 'papierkram dokumente mailtexte --nur-zurueckgehaltene --lokal'")
        return ConversationPlace(held.conversation).entry(NotFiledReason.HELD_BACK, text)

    @staticmethod
    def _removed_entry(standing: ConversationStanding) -> NotFiledEntry:
        e = standing.removal
        text = (f"entfernt: teilt Mails mit dem Schriftwechsel {e.short()}, den Gunnar am {e.entfernt_am:%d.%m.%Y} "
                f"entfernt hat ({e.grund}) - nichts gelesen, nichts gesendet; wieder zulassen: "
                f"'papierkram dokumente entfernen --wiederzulassen {e.id[:8]}'")
        return ConversationPlace(standing.conversation).entry(NotFiledReason.REMOVED, text)

    def _say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
