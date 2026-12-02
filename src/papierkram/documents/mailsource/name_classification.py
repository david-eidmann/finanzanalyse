"""The three-step decision of 'dokumente mailtexte' on Gunnar's private name list, per conversation read:

1. certain locally (PrivateNames.find: the first name next to the family name, or a pattern that holds
   it) -> local path, no call;
2. ambiguous (a listed first name without the family name) -> ONE small classification call with
   excerpts only (NameExcerpts: never the document; Transcriber.classify_names through the run's API
   stack - key, retries, refusal fallback shared): familie or unklar -> local path, nicht_familie ->
   normal path; a failed, refused or unaffordable call -> local path (fail closed, verdict 'fehler');
   the verdict is remembered per conversation content (NameVerdictStore) - a remembered one is not
   asked again;
3. no listed name -> normal path, no call.

A preview (dry_run) makes no call: an ambiguous conversation without a remembered verdict is 'offen'
(shown as local) and counted for the estimate (estimate_per_call: NamePrompt's size at the run's model).
The calls are paid from the run's budget (budget: what is left of --budget): a call whose estimate
would cross it is not made (local, 'fehler'); a refused key or a missing key stops asking (every
further ambiguous one is local). Nothing of the excerpts is logged or reported - only pattern and
verdict.

The switch ([pseudonym] familiengespraeche_zur_api, to_api - default off): with it on, every name hit
(certain or ambiguous) takes the normal path, i.e. the PSEUDONYMISED header call (documents/pseudonym: the
listed names become placeholders), and no classification call is made - its only use was to decide local or
API, which no longer changes anything (to_api conversations are collected in pseudonymised, for the
report). Never for a hit of a pattern given on the command line (--ohne-inhalt: Gunnar's "local" for this
call, unknown to the pseudonymiser) - that one is decided as before. With the switch off nothing here changes. A conversation that could not be read for the check never
reaches decide() (ConversationContentCheck: local, fail closed) - switch or not; holds of [zurueckhalten]
and --ohne-* are decided before and stay local."""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Callable

from ..mailtext.conversation import Conversation
from ..mailtext.conversation_file import ConversationFile
from ..mailtext.conversation_mail import ConversationMail
from ..mailtext.conversation_names import ConversationNames
from ..mailtext.held_back import HeldBack
from ..name_finding import NameFinding
from ..private_names import PrivateNames
from ..transcription.errors import ApiAuthenticationError, ApiKeyMissingError, TranscriptionError
from ..transcription.model_catalog import ModelCatalog
from ..transcription.name_prompt import NamePrompt
from ..transcription.name_question import NameQuestion
from ..transcription.name_verdict import NameVerdict
from ..transcription.transcriber import Transcriber
from .name_verdict_store import NameVerdictStore

log = logging.getLogger("papierkram.documents.mailsource")


class NameClassification:
    PENDING, FAILED = "offen", "fehler"

    def __init__(self, names: ConversationNames, store: NameVerdictStore, transcriber: Callable[[], Transcriber],
                 model: str, dry_run: bool, budget: Decimal | None, to_api: bool = False):
        self.names = names
        self.store = store
        self.transcriber = transcriber          # the run's API stack, made on the first call (needs the key)
        self.dry_run = dry_run
        self.budget = budget
        self.estimate_per_call = ModelCatalog.cost(model, NamePrompt.INPUT_TOKENS, NamePrompt.OUTPUT_TOKENS) \
            or Decimal(0)
        self.spent = Decimal(0)
        self.calls = 0
        self.stopped = ""                       # why no further call is made (key refused or missing)
        self.cleared: dict[int, tuple[Conversation, str, str]] = {}   # id -> (conversation, pattern, first name)
        self.to_api = to_api
        self._call_names: ConversationNames | None = None
        self.pseudonymised: dict[int, tuple[Conversation, str, str]] = {}   # id -> (conversation, pattern, '')

    def decide(self, conversation: Conversation, mails: tuple[ConversationMail, ...]) -> HeldBack | None:
        """the HeldBack (handle 'name') for the local path, None for the normal path"""
        finding = self.names.find(conversation, mails)
        if finding is None:
            return None
        if self.to_api and not self._call_hit(conversation, mails):   # the switch: pseudonymised header call
            self.pseudonymised[id(conversation)] = (conversation, finding.pattern.written, "")
            return None
        if finding.certain:
            return self.names.held(conversation, finding)
        key = NameVerdictStore.key(ConversationFile.render(mails), self.names.names.signature)
        known = self.store.get(key)
        if known is not None:
            return self._verdict(conversation, finding, *known)
        if self.dry_run:
            return self.names.held(conversation, finding, self.PENDING)
        verdict = self._ask(conversation, finding)
        if verdict is None:
            return self.names.held(conversation, finding, self.FAILED)
        self.store.put(key, verdict.verdict, verdict.first_name, verdict.usage.cost() if verdict.usage else None)
        return self._verdict(conversation, finding, verdict.verdict, verdict.first_name)

    def _call_hit(self, conversation: Conversation, mails: tuple[ConversationMail, ...]) -> bool:
        """a pattern of THIS call (--ohne-inhalt) hits: Gunnar asked to keep it local, and the pseudonymiser
        does not know it (only settings.toml) - the switch never applies to it"""
        if self._call_names is None:
            written = [p.written for p in self.names.patterns if p.origin == PrivateNames.CALL]
            self._call_names = ConversationNames(PrivateNames(call_patterns=written))
        return bool(self._call_names) and self._call_names.find(conversation, mails) is not None

    def _verdict(self, conversation: Conversation, finding: NameFinding, verdict: str,
                 first_name: str) -> HeldBack | None:
        if verdict == NameVerdict.NOT_FAMILY:
            self.cleared[id(conversation)] = (conversation, finding.pattern.written, first_name)
            return None
        return self.names.held(conversation, finding, verdict)

    def _ask(self, conversation: Conversation, finding: NameFinding) -> NameVerdict | None:
        if self.stopped:
            return None
        if self.budget is not None and self.spent + self.estimate_per_call > self.budget:
            log.info("name classification: budget reached - conversation stays local")
            return None
        question = NameQuestion(label=f"Einordnung {self.calls + 1}", excerpts=finding.excerpts,
                                subject=conversation.subject, parties=conversation.parties,
                                first_names=finding.first_names, family_name=self.names.names.family_name)
        try:
            transcriber = self.transcriber()
            self.calls += 1
            verdict = transcriber.classify_names(question)
        except (ApiAuthenticationError, ApiKeyMissingError) as e:
            self.stopped = str(e)
            log.warning("name classification stopped: %s", e)
            return None
        except TranscriptionError as e:
            cost = e.usage.cost() if getattr(e, "usage", None) is not None else None
            self.spent += cost or Decimal(0)
            log.warning("name classification failed (conversation stays local): %s", type(e).__name__)
            return None
        self.spent += (verdict.usage.cost() if verdict.usage else None) or Decimal(0)
        return verdict
