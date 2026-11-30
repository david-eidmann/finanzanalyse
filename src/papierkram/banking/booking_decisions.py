"""Gunnar's decisions on reported bookings (BookingDecision), stored in state.toml as
[[banking.decisions]] - outside the database, so that they survive a rebuild of the database from
the raw files; state.toml is written atomically and saved with every backup (docs/backup.md). The
import re-applies them after every file (DecisionApplier), 'papierkram booking derive' too."""
from __future__ import annotations

from ..core.data_dir import DataDir
from ..core.machine_state import MachineState
from .booking_decision import BookingDecision


class BookingDecisions:
    OWNER, KEY = "banking", "decisions"

    def __init__(self, state: MachineState):
        self.state = state

    @classmethod
    def for_data_dir(cls, data_dir: DataDir) -> "BookingDecisions":
        return cls(MachineState(data_dir.state_path))

    @classmethod
    def of(cls, ctx) -> "BookingDecisions":
        return cls.for_data_dir(ctx.data_dir)

    def all(self) -> list[BookingDecision]:
        return [BookingDecision.from_dict(d) for d in self.state.get(self.OWNER, self.KEY, [])]

    def add(self, decision: BookingDecision) -> bool:
        """store a decision; False if the same one is already stored"""
        known = self.all()
        if any(decision.same_as(d) for d in known):
            return False
        self.state.update(self.OWNER, **{self.KEY: [d.to_dict() for d in known + [decision]]})
        return True
