"""The open cases of reported bookings with their evidence ('papierkram booking cases'):

- unconfirmed: a booking an export does not list although it covers its day (re-dated, cancelled,
  or a filtered export) - with merge candidates: bookings of the same account and amount within
  MAX_DAYS that no file lists together with it (the same payment under another day?);
- undecided: two bookings of one day and amount that no single file lists together - their count
  rests on the rule "statements add up" (a statement that ends mid-day), not on one file showing both.
Evidence per booking: its fields and every file row (file name, format, period, line, raw text).
A case disappears once it is resolved: merged, or confirmed (real / distinct)."""
from __future__ import annotations

from ..db.database import Database
from .repository import BankingRepository


class BookingCases:
    MAX_DAYS = 10
    FIELDS = ("id", "account_id", "booking_date", "value_date", "amount_cents", "booking_text", "purpose",
              "counterparty_name", "counterparty_iban", "source", "file_name", "dedup_key")

    def __init__(self, db: Database):
        self.repo = BankingRepository(db)

    def cases(self) -> list[dict]:
        found = []
        accounts = {a["id"]: a for a in self.repo.accounts()}
        for account in accounts.values():
            missing: dict[int, list[str]] = {}
            for row in self.repo.unconfirmed(account["id"]):
                missing.setdefault(row["transaction_id"], []).append(row["original_name"])
            for transaction_id, files in missing.items():
                found.append({
                    "kind": "unconfirmed", "account": self._label(account), "missing_in": files,
                    "booking": self.evidence(transaction_id),
                    "candidates": [self.evidence(c["id"]) for c in
                                   self.repo.merge_candidates(transaction_id, self.MAX_DAYS)]})
        for pair in self.repo.undecided_pairs():
            first, second = self.evidence(pair["first"]), self.evidence(pair["second"])
            found.append({"kind": "undecided", "account": self._label(accounts[first["account_id"]]),
                          "booking": first, "candidates": [second], "missing_in": []})
        for n, case in enumerate(found, start=1):
            case["case"] = n
        return found

    def evidence(self, transaction_id: int) -> dict:
        b = self.repo.booking_with_rank(transaction_id)
        out = {name: b[name] for name in self.FIELDS}
        out["rows"] = [{"file": r["original_name"], "format": r["format"], "period": [r["period_start"], r["period_end"]],
                        "line": r["source_line"], "page": r["source_page"], "match_kind": r["match_kind"],
                        "raw": r["raw"]} for r in self.repo.booking_rows(transaction_id)]
        return out

    @staticmethod
    def _label(account) -> str:
        return f"{account['name']} {account['bank']} {account['account_number']}"
