"""The hard cost cap of one intake run (--budget USD).

Before a file is sent: measured + reserved + estimate(next) <= limit, else the run stops sending
(fits False, stop() records why). measured: the cost of every finished document of this run, failed
calls with tokens included; reserved: the estimates of the documents still in flight (with parallel
calls their real cost is not known yet) - for a document in page ranges the estimate of ALL its
calls, reserved before its first call. settle() replaces a reservation by the measured cost of all
the document's calls and feeds the CostEstimate, so later estimates use the observed rate when it is
higher.

Between the calls of one document in page ranges, gate() answers RangedTranscriber's question "may
the next call be made?" with one rule:

    measured + reserved of the OTHER documents
      + max(reserved for this document, spent on it so far + estimate of its remaining calls) <= limit

So a document whose parts cost what was estimated always goes on (its reservation was within the
limit when it was sent); it is stopped only when it turns out dearer than reserved AND that excess
no longer fits next to the others. A "no" stops that document (TranscriptionStoppedError - a paid
failure 'budget', not sent again without --nochmal) and the run stops sending (stop_text). A spent
amount without a price (an unknown fallback model) counts as the whole reservation.

Thread-safe: the gate runs in the worker threads, everything else on the main thread; all state is
read and changed under one lock (also the CostEstimate, which only RunBudget changes).

Every run has a limit: DEFAULT_USD (the one place of the default cap) unless the caller gave one
(--budget). Only a run that sends nothing to the API is built without a limit: everything fits and
the costs are only counted."""
from __future__ import annotations

import threading
from decimal import Decimal

from ..transcription.page_range import PageRange
from ..transcription.ranged_transcriber import Gate
from ..transcription.transcription_request import TranscriptionRequest
from ..transcription.transcription_usage import TranscriptionUsage
from .cost_estimate import CostEstimate
from .intake_error import IntakeError


class RunBudget:
    DEFAULT_USD = Decimal(10)       # the cap of every intake run without --budget (manager decision M1)

    def __init__(self, limit: Decimal | None, estimate: CostEstimate | None):
        if limit is not None and limit < 0:
            raise IntakeError(f"--budget {limit}: 0 oder mehr USD erwartet")
        if limit is not None and estimate is None:
            raise IntakeError("--budget braucht eine Kostenschätzung (Modell mit bekanntem Preis)")
        self.limit = limit
        self.estimate = estimate
        self.measured = Decimal(0)
        self.calls = 0
        self._reserved: dict[int, Decimal] = {}
        self._stop_text: str | None = None
        self._lock = threading.Lock()

    @property
    def stop_text(self) -> str | None:
        with self._lock:
            return self._stop_text

    @property
    def reserved(self) -> Decimal:
        with self._lock:
            return self._reserved_sum()

    def _reserved_sum(self, without: int | None = None) -> Decimal:
        return sum((v for k, v in self._reserved.items() if k != without), Decimal(0))

    def cost_of(self, planned) -> Decimal:
        """the estimate of a whole document (all its calls; PlannedSource.estimated)"""
        with self._lock:
            return planned.estimated(self.estimate) if self.estimate is not None else Decimal(0)

    def fits(self, cost: Decimal) -> bool:
        if self.limit is None:
            return True
        with self._lock:
            return self.measured + self._reserved_sum() + cost <= self.limit

    def reserve(self, key: int, cost: Decimal) -> None:
        with self._lock:
            self._reserved[key] = cost

    def settle(self, key: int, cost: Decimal | None, pages: int, called: bool = True, calls: int = 1,
               planned_calls: int = 1, per_page: bool = True) -> None:
        """the document of key has finished: cost measured over all its calls (None: no tokens billed
        or no price known); calls: the paid calls it made, planned_calls: the calls it was planned in;
        per_page False: a header-only call - counted, but not fed into the rate per page of the PDFs"""
        with self._lock:
            self._reserved.pop(key, None)
            if not called:
                return
            self.calls += max(1, calls)
            if cost is not None:
                self.measured += cost
                if self.estimate is not None and per_page:
                    self.estimate.observe(cost, pages, planned_calls)

    def gate(self, key: int, name: str, document_pages: int) -> Gate:
        """RangedTranscriber's question between the calls of the document of key (see above)"""
        def may_go_on(request: TranscriptionRequest, spent: TranscriptionUsage | None,
                      remaining: tuple[PageRange, ...]) -> bool:
            return self.may_go_on(key, name, document_pages, spent, remaining)
        return may_go_on

    def may_go_on(self, key: int, name: str, document_pages: int, spent: TranscriptionUsage | None,
                  remaining: tuple[PageRange, ...]) -> bool:
        if self.limit is None:
            return True
        spent_usd = spent.cost() if spent is not None else Decimal(0)
        with self._lock:
            mine = self._reserved.get(key, Decimal(0))
            if spent_usd is not None and self.estimate is not None:
                rest = self.estimate.rest(document_pages, sum(r.count for r in remaining), len(remaining))
                mine = max(mine, spent_usd + rest)
            if self.measured + self._reserved_sum(without=key) + mine <= self.limit:
                return True
            if self._stop_text is None:
                usd = CostEstimate.text
                done = spent.calls if spent is not None else 0
                self._stop_text = (
                    f"Budget {usd(self.limit)} erreicht: {name} nach {done} Teilaufruf(en) für {usd(spent_usd)} "
                    f"angehalten - die restlichen {len(remaining)} Teilaufruf(e) hätten das Budget überschritten "
                    "(bezahlt und gescheitert, erneut senden nur mit --nochmal und höherem --budget); der Rest "
                    "wartet, ein neuer Lauf macht dort weiter")
            return False

    def stop(self, next_cost: Decimal, name: str) -> None:
        """the run stops sending: the next file (name) would cross the limit"""
        with self._lock:
            if self._stop_text is None:
                usd = CostEstimate.text
                self._stop_text = (f"Budget {usd(self.limit)} erreicht nach {self.calls} Aufruf(en) für "
                                   f"{usd(self.measured)}"
                                   + (f" (noch laufend geschätzt {usd(self._reserved_sum())})" if self._reserved else "")
                                   + f"; die nächste Datei {name} ist auf {usd(next_cost)} geschätzt - der Rest "
                                   "wartet, ein neuer Lauf macht dort weiter")
