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
would protect nothing. The cache key hashes the unmasked input (GroupingWindow.key), independent of masking."""
from __future__ import annotations

import base64
import logging
import time
from datetime import datetime
from decimal import Decimal

from ...pseudonym.pseudonym_error import PseudonymError
from ...pseudonym.pseudonymiser import Pseudonymiser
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
                 pseudonymiser: Pseudonymiser | None = None):
        self.client = client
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
            session = None
            if self.budget is not None:
                cost = self.estimate.usd(model, len(system) + len(text), len(images))
                if not self.budget.fits(cost):
                    self.budget.stop(cost, f"Ordnung {window.offered[0].ref}..{window.offered[-1].ref}")
                    raise GroupingBudgetStop(self.budget.stop_text)
            if not images:
                session, system, text = self._masked(window, system, text)
            content = [{"type": "text", "text": text}]
            for ref, jpeg in images:
                content.append({"type": "text", "text": f"Bild der Seite {ref}:"})
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                            "data": base64.standard_b64encode(jpeg).decode("ascii")}})
            started = time.monotonic()
            answer, usage = self.client.ask(model=model, system=system,
                                            content=content, schema=GroupingPrompt.schema(), effort=effort,
                                            max_tokens=GroupingPrompt.MAX_TOKENS)
            seconds = time.monotonic() - started
            pseudonymised = None
            if session is not None:
                answer = session.reveal_data(answer, strict=False)
                pseudonymised = {"ersetzungen": session.replacements, "nicht_gesendet": list(session.unsent),
                                 "unbekannt": list(session.unknown)}
                masked, notices = session.replacements, list(session.unsent)
            cost = usage.cost()
            usage_dict = {name: getattr(usage, name, 0) for name in self.USAGE_FIELDS}
            usd = str(cost) if cost is not None else ""
            self.cache.put(key, model=model, effort=effort, prompt_version=GroupingPrompt.VERSION, answer=answer,
                           usage=usage_dict, usd=usd, seconds=seconds, date=datetime.now().isoformat(timespec="seconds"),
                           pages=[v.hash for v in window.offered], pseudonymised=pseudonymised)
            if self.budget is not None:
                self.budget.settle(len(self.report.calls), cost if cost is not None else Decimal(0), 0,
                                   per_page=False)
            if self.ledger is not None:
                self.ledger.append(stage, model, key, usd, usage=usage_dict)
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

    def _masked(self, window: GroupingWindow, system: str, text: str):
        """(session, masked system text, masked window text with the note); nothing sent when it cannot run"""
        label = f"Ordnung {window.offered[0].ref}..{window.offered[-1].ref}"
        try:
            session, (system,), (text,) = self.pseudonymiser.mask_request(label, (system,), (text,))
        except PseudonymError as e:
            raise GroupingPseudonymError(str(e)) from None
        return session, system, text
