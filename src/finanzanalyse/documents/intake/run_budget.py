"""The hard cost cap of one intake run (--budget USD).

Before a file is sent: measured + reserved + estimate(next) <= limit, else the run stops sending
(fits False, stop() records why). measured: the cost of every finished call of this run, failed
calls with tokens included; reserved: the estimates of the calls still in flight (with parallel
calls their real cost is not known yet). settle() replaces a reservation by the measured cost and
feeds the CostEstimate, so later estimates use the observed rate when it is higher.

Every run has a limit: DEFAULT_USD (the one place of the default cap) unless the caller gave one
(--budget). Only a run that sends nothing to the API is built without a limit: everything fits and
the costs are only counted."""
from __future__ import annotations

from decimal import Decimal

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
        self.stop_text: str | None = None

    @property
    def reserved(self) -> Decimal:
        return sum(self._reserved.values(), Decimal(0))

    def cost_of(self, pages: int) -> Decimal:
        return self.estimate.of(pages) if self.estimate is not None else Decimal(0)

    def fits(self, cost: Decimal) -> bool:
        if self.limit is None:
            return True
        return self.measured + self.reserved + cost <= self.limit

    def reserve(self, key: int, cost: Decimal) -> None:
        self._reserved[key] = cost

    def settle(self, key: int, cost: Decimal | None, pages: int, called: bool = True) -> None:
        """the call of key has finished: cost measured (None: no tokens billed or no price known)"""
        self._reserved.pop(key, None)
        if not called:
            return
        self.calls += 1
        if cost is not None:
            self.measured += cost
            if self.estimate is not None:
                self.estimate.observe(cost, pages)

    def stop(self, next_cost: Decimal, name: str) -> None:
        """the run stops sending: the next file (name) would cross the limit"""
        if self.stop_text is None:
            usd = CostEstimate.text
            self.stop_text = (f"Budget {usd(self.limit)} erreicht nach {self.calls} Aufruf(en) für {usd(self.measured)}"
                              + (f" (noch laufend geschätzt {usd(self.reserved)})" if self._reserved else "")
                              + f"; die nächste Datei {name} ist auf {usd(next_cost)} geschätzt - der Rest wartet, "
                              "ein neuer Lauf macht dort weiter")
