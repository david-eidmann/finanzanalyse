"""The only SQL of the analysis on finding_decision: Gunnar's answer to a finding (truth, never derived)."""
from __future__ import annotations

from collections.abc import Iterable

from ..db.database import Database
from .analysis_error import AnalysisError


class FindingDecisionStore:
    DECISIONS = ("gewollt", "erledigt", "falsch")

    def __init__(self, db: Database):
        self.db = db

    def decisions(self) -> dict[str, tuple[str, str | None]]:
        """finding key -> (decision, note)"""
        return {r["finding_key"]: (r["decision"], r["note"])
                for r in self.db.query("SELECT finding_key, decision, note FROM finding_decision")}

    def decide(self, key: str, decision: str, note: str | None = None) -> None:
        if decision not in self.DECISIONS:
            raise AnalysisError(f"Entscheidung {decision!r} gibt es nicht ({', '.join(self.DECISIONS)})")
        with self.db.transaction():
            self.db.execute("INSERT INTO finding_decision (finding_key, decision, note) VALUES (?, ?, ?) "
                            "ON CONFLICT (finding_key) DO UPDATE SET decision = excluded.decision, "
                            "note = excluded.note, decided_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')",
                            (key, decision, note))

    def clear(self, keys: Iterable[str]) -> int:
        """remove the decision stored under any of the keys; how many rows went"""
        keys = list(keys)
        with self.db.transaction():
            return self.db.execute(f"DELETE FROM finding_decision WHERE finding_key IN ({','.join('?' * len(keys))})",
                                   keys).rowcount
