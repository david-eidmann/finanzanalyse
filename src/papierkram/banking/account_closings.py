"""Gunnar's closing days ('papierkram konto schliessen'), stored in state.toml as [[banking.closed_accounts]]
(bank, account_number, closed_on) - outside the database like the booking decisions, so that they survive a
rebuild of the database from the raw files; state.toml is written atomically and saved with every backup.
account.closed_on is their applied form: the import and 'papierkram booking derive' apply them again."""
from __future__ import annotations

from ..core.data_dir import DataDir
from ..core.machine_state import MachineState
from .repository import BankingRepository


class AccountClosings:
    OWNER, KEY = "banking", "closed_accounts"

    def __init__(self, state: MachineState):
        self.state = state

    @classmethod
    def for_data_dir(cls, data_dir: DataDir) -> "AccountClosings":
        return cls(MachineState(data_dir.state_path))

    def all(self) -> dict[tuple[str, str], str]:
        """(bank, account_number) -> closing day (ISO)"""
        return {(e["bank"], e["account_number"]): e["closed_on"] for e in self.state.get(self.OWNER, self.KEY, [])}

    def record(self, bank: str, account_number: str, closed_on: str | None) -> None:
        """store the closing day of an account; None: the account is open"""
        closings = self.all()
        closings.pop((bank, account_number), None)
        if closed_on is not None:
            closings[(bank, account_number)] = closed_on
        entries = [{"bank": b, "account_number": n, "closed_on": day} for (b, n), day in sorted(closings.items())]
        self.state.update(self.OWNER, **{self.KEY: entries or None})

    def apply(self, repo: BankingRepository) -> None:
        """account.closed_on of every account as stored here (call inside a transaction)"""
        closings = self.all()
        for row in repo.accounts():
            wanted = closings.get((row["bank"], row["account_number"]))
            if row["closed_on"] != wanted:
                repo.set_closed_on(row["id"], wanted)
