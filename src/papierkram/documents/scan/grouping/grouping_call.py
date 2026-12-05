"""One grouping or clarification call with its cache: a cached answer is returned without a call; a new
answer is cached the moment it arrives, recorded in the ledger (stage, model, key, usd) and in the report,
then validated. Validation failures come back as (None, reason) - the caller keeps the pages unclear.

budget: an optional RunBudget (the intake's semantics, shared with 'scan lauf'): before a call is sent its
estimate (GroupingCostEstimate) must fit, else GroupingBudgetStop is raised with RunBudget's stop text; after
the call its measured cost is settled. Cache hits cost nothing and are never stopped.

Pseudonymised (Gunnar 2026-12-02: no text goes to the API unmasked): a call WITHOUT page images - every
window of 'ordnen', and a clarification that got no image - goes out masked through the archive's own
Pseudonymiser (Pseudonymiser.mask_request: one session per call, the listed terms of [pseudonym]/[privat] and
the patterns, the system text with the listed terms only, the placeholder note in front of the window text).
The answer is mapped back before it is cached or parsed, so scan/fenster/ and the plan hold the real text.
An answer naming a placeholder the call never sent is an unusable answer like any other (cached with
`pseudonymisiert.unbekannt`, paid, in the ledger, its pages stay the local proposal; a rerun reads it and
fails the same way); a protected term the answer names but the call did not send is a notice (report entry
`hinweise`). A pseudonymiser that cannot run raises GroupingPseudonymError before anything is sent.
A clarification WITH images ('ordnen_klaeren') is an image call and is never masked: the images show the
same pages, and every page image already went to the API when it was read - masking the text next to them
would protect nothing. The cache key hashes the unmasked input (GroupingWindow.key), independent of masking.

Batch (gate: the run's BatchGate of 'ordnen', None without one; only a client that is `batched` takes part - a
test fake without it calls as before): the identity of a call is its subject, not its parameters (slot): a window
is 'ordnen:<hash of its first offered page>', a clarification 'ordnen_klaeren:<hash of the first page of its
group>'; compat = the window key without model and effort (the unmasked input; for a clarification with the refs
of its images, never the JPEG bytes - a page rendered a little differently is the same question) plus, for a masked
call, the fingerprint of its placeholder table. So another model or effort in settings.toml, or a page image
rendered anew, never sends a window twice while it waits or after it was fetched; a changed window (new pages, a
changed reading) or another term list makes a fetched answer stale (paid and booked, asked again). After the cache
and the masking the slot is looked up BEFORE the budget: 'wartet' (in an open batch or already queued) ->
BatchPendingError, nothing sent; 'da' (fetched) -> the call is made without a budget check, the gate answers it;
cache and report as for a direct answer, but NO ledger line (ScanBatch wrote it when the answer was fetched) and
nothing settled against the budget. Every stored answer is confirmed with gate.done(slot) (also a fetched answer
that failed: it leaves the inbox; a refusal then goes direct). Otherwise the budget check as before - for a
request the gate will queue (submitting gate, subject new) at the batch price; a BatchPendingError(queued) from ask
keeps its estimate reserved in the budget (so --budget caps what is queued) and adds it to
report.batch_queued_usd (GroupingStage submits it)."""
from __future__ import annotations

import base64
import logging
import time
from datetime import datetime
from decimal import Decimal

from ...batch.batch_desk import BatchDesk
from ...batch.batch_slot import BatchSlot
from ...pseudonym.pseudonym_error import PseudonymError
from ...pseudonym.pseudonymiser import Pseudonymiser
from ...transcription.errors import BatchPendingError, TranscriptionError
from .grouping_answer_error import GroupingAnswerError
from .grouping_budget_stop import GroupingBudgetStop
from .grouping_cost_estimate import GroupingCostEstimate
from .grouping_prompt import GroupingPrompt
from .grouping_pseudonym_error import GroupingPseudonymError
from .grouping_report import GroupingReport
from .grouping_window import GroupingWindow
from .window_answer import WindowAnswer
from .window_cache import WindowCache

log = logging.getLogger("papierkram.documents.scan.grouping")


class GroupingCall:
    USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens")

    def __init__(self, client, cache: WindowCache, report: GroupingReport, ledger=None, budget=None,
                 pseudonymiser: Pseudonymiser | None = None, gate=None):
        self.client = client
        self.gate = gate
        self.budget = budget
        self.estimate = GroupingCostEstimate()
        self.cache = cache
        self.report = report
        self.ledger = ledger
        self.pseudonymiser = pseudonymiser or Pseudonymiser()      # patterns only without a term list

    def run(self, window: GroupingWindow, *, model: str, effort: str, stage: str,
            images: list[tuple[str, bytes]] = (), known: set[str] = frozenset()) -> tuple[WindowAnswer | None, str]:
        extra = ("bilder:" + ",".join(ref for ref, _ in images)) if images else ""
        key = window.key(model, effort, GroupingPrompt.VERSION, extra)
        cached = self.cache.get(key)
        notices: list[str] = []
        masked: int | None = None
        if cached is None:
            text = GroupingPrompt.window_text(window)
            system = GroupingPrompt.system_text(bool(images))
            characters = len(system) + len(text)          # the estimate on the unmasked input, as always
            label = f"Ordnung {window.offered[0].ref}..{window.offered[-1].ref}"
            session = None
            if not images:
                session, system, text = self._masked(label, system, text)
            content = [{"type": "text", "text": text}]
            for ref, jpeg in images:
                content.append({"type": "text", "text": f"Bild der Seite {ref}:"})
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                            "data": base64.standard_b64encode(jpeg).decode("ascii")}})
            request = {"model": model, "system": system, "content": content, "schema": GroupingPrompt.schema(),
                       "effort": effort, "max_tokens": GroupingPrompt.MAX_TOKENS}
            slot = self.slot(window, stage, key, extra, session)
            slot, state = self._batch_state(slot, label)
            fetched = state == BatchDesk.HERE
            queues = state == BatchDesk.NEW and self.gate.submit
            reserved = None
            if self.budget is not None and not fetched:
                cost = self.estimate.usd(model, characters, len(images), batch=queues)
                if not self.budget.fits(cost):
                    self.budget.stop(cost, label)
                    raise GroupingBudgetStop(self.budget.stop_text)
                if queues:
                    reserved = f"batch:{slot.key}"
                    self.budget.reserve(reserved, cost)
            started = time.monotonic()
            try:
                answer, usage = self.client.ask(**request, **({"slot": slot} if slot is not None else {}))
            except BatchPendingError as pending:
                self._pending(pending, reserved, model, characters, len(images))
                raise
            except TranscriptionError as e:
                if fetched and e.usage is not None:     # a fetched answer that failed: out of the inbox
                    self.gate.done(slot)
                if reserved is not None:                # it went direct and failed: no batch reservation stays
                    self.budget.settle(reserved, None, 0, called=False)
                raise
            if reserved is not None:            # the gate let it go direct after all
                self.budget.settle(reserved, None, 0, called=False)
            seconds = time.monotonic() - started
            pseudonymised = None
            if session is not None:
                answer = session.reveal_data(answer, strict=False)
                pseudonymised = {"ersetzungen": session.replacements, "nicht_gesendet": list(session.unsent),
                                 "unbekannt": list(session.unknown)}
                masked, notices = session.replacements, list(session.unsent)
            cost = usage.cost()
            usage_dict = {name: getattr(usage, name, 0) for name in self.USAGE_FIELDS}
            fetched = fetched or bool(getattr(usage, "batch", False))
            if fetched:
                usage_dict["batch"] = True
            usd = str(cost) if cost is not None else ""
            self.cache.put(key, model=model, effort=effort, prompt_version=GroupingPrompt.VERSION, answer=answer,
                           usage=usage_dict, usd=usd, seconds=seconds, date=datetime.now().isoformat(timespec="seconds"),
                           pages=[v.hash for v in window.offered], pseudonymised=pseudonymised)
            if self.budget is not None and not fetched:
                self.budget.settle(len(self.report.calls), cost if cost is not None else Decimal(0), 0,
                                   per_page=False)
            if self.ledger is not None and not fetched:     # a fetched answer was booked when it was fetched
                self.ledger.append(stage, model, key, usd, usage=usage_dict)
            if slot is not None:
                self.gate.done(slot)
            cached_flag = False
            unknown = list(session.unknown) if session is not None else []
        else:
            answer, usage_dict, usd, seconds = cached["antwort"], cached["nutzung"], cached["usd"], cached["sekunden"]
            cached_flag = True
            unknown = WindowCache.unknown_placeholders(cached)
        error = ""
        try:
            if unknown:
                raise GroupingAnswerError(f"Antwort enthält Platzhalter, die der Aufruf nicht gesendet hat "
                                          f"({', '.join(unknown)}) - pseudonymisierte Antwort unbrauchbar")
            parsed = WindowAnswer.parse(answer, [v.ref for v in window.offered], known)
        except GroupingAnswerError as exc:
            parsed, error = None, str(exc)
            log.warning("grouping answer %s unusable: %s", key[:12], error)
        self.report.add(stufe=stage, key=key, von=window.offered[0].ref, bis=window.offered[-1].ref,
                        seiten=len(window.offered), bilder=len(images), cached=cached_flag,
                        ein=usage_dict.get("input_tokens", 0), aus=usage_dict.get("output_tokens", 0), usd=usd,
                        sekunden=seconds, fehler=error, modell=model, pseudonymisiert=masked, hinweise=notices)
        return parsed, error

    @staticmethod
    def slot(window: GroupingWindow, stage: str, key: str, extra: str, session=None) -> BatchSlot:
        """the batch identity of a window or clarification call: its first offered page waits; compat over the
        input without model and effort (image refs, never their bytes), guarded by the masking's fingerprint"""
        compat = window.key("", "", GroupingPrompt.VERSION, extra)
        slot = BatchSlot(subject=f"{stage}:{window.offered[0].hash}", compat=compat, stage=stage, ledger_key=key)
        return slot.with_guard(session.fingerprint()) if session is not None else slot

    def _batch_state(self, slot: BatchSlot, label: str) -> tuple[BatchSlot | None, str | None]:
        """(slot, gate state) of the call; (None, None) without a gate or with a client not on the batch path.
        'wartet' raises BatchPendingError at once (nothing sent, no budget asked)"""
        if self.gate is None or not getattr(self.client, "batched", False):
            return None, None
        state = self.gate.state(slot)
        if state == BatchDesk.WAITING:
            self.report.batch_waiting += 1
            raise BatchPendingError(f"{label}: wartet auf Batch")
        return slot, state

    def _pending(self, pending: BatchPendingError, reserved: str | None, model: str, characters: int,
                 images: int) -> None:
        """ask did not send: queued (the reservation stays, the estimate goes to the submit) or waiting"""
        if not pending.queued:
            self.report.batch_waiting += 1
            if reserved is not None:
                self.budget.settle(reserved, None, 0, called=False)
            return
        self.report.batch_queued += 1
        self.report.batch_queued_usd += self.estimate.usd(model, characters, images, batch=True)

    def _masked(self, label: str, system: str, text: str):
        """(session, masked system text, masked window text with the note); nothing sent when it cannot run"""
        try:
            session, (system,), (text,) = self.pseudonymiser.mask_request(label, (system,), (text,))
        except PseudonymError as e:
            raise GroupingPseudonymError(str(e)) from None
        return session, system, text
