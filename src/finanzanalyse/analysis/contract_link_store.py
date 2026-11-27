"""The only SQL of the analysis on the truth table contract_transaction (booking <-> Akte).

Rows with linked_by='auto' are derived from ContractMatcher and kept in step with it; a rejected auto row
(rejected=1, Gunnar said 'does not belong there') is never re-created, never deleted and never returned
as a link; rows with linked_by='manual' are Gunnar's and never touched."""
from __future__ import annotations

from collections.abc import Mapping

from ..db.database import Database


class ContractLinkStore:
    def __init__(self, db: Database):
        self.db = db

    def store(self, matches: Mapping[int, str]) -> tuple[int, int]:
        """make the auto rows equal to matches (booking id -> akte_key): (inserted, deleted)"""
        rows = self.db.query("SELECT id, akte_key, transaction_id, linked_by, rejected FROM contract_transaction")
        existing = {(r["transaction_id"], r["akte_key"]) for r in rows}
        stale = [(r["id"],) for r in rows if r["linked_by"] == "auto" and not r["rejected"]
                 and matches.get(r["transaction_id"]) != r["akte_key"]]
        new = [(akte_key, booking_id) for booking_id, akte_key in sorted(matches.items())
               if (booking_id, akte_key) not in existing]
        if stale or new:
            with self.db.transaction():
                self.db.executemany("DELETE FROM contract_transaction WHERE id = ?", stale)
                self.db.executemany("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) "
                                    "VALUES (?, ?, 'auto')", new)
        return len(new), len(stale)

    def links(self) -> dict[int, str]:
        """booking id -> akte_key, rejected rows left out; a manual link wins over an auto one"""
        rows = self.db.query("SELECT transaction_id, akte_key FROM contract_transaction WHERE rejected = 0 "
                             "ORDER BY CASE linked_by WHEN 'manual' THEN 1 ELSE 0 END, akte_key DESC")
        return {r["transaction_id"]: r["akte_key"] for r in rows}

    def known(self) -> set[tuple[int, str]]:
        """every (booking id, akte_key) that has a row, rejected ones included"""
        return {(r["transaction_id"], r["akte_key"])
                for r in self.db.query("SELECT transaction_id, akte_key FROM contract_transaction")}
