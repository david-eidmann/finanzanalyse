"""Merges two bookings of one account and amount into one ('papierkram booking merge', docs/banking.md
"Gemeldete Buchungen klären"): a re-dated payment that two exports list under two days, or a
doubled booking.

- Refused when a file lists both (two rows of one file are never the same booking), when account
  or amount differ, or when manual work of both contradicts itself - never dropped silently.
- The survivor is the booking whose content comes from the better source (ContentRank); the
  other one only fills its empty fields (ContentMerge.gaps). Its day is the survivor's day.
- Moved to the survivor: file rows (transaction_source), category assignments, document and
  contract links, contract_premium references. A rule assignment both have is dropped for the
  weaker booking (rules re-assign it), an identical link both have is kept once. loan_payment
  and booking_acknowledgement are derived and recomputed afterwards by the caller.
- Every other table that references bank_transaction makes the merge refuse while it holds rows
  of the booking to be removed (a table this code does not know must not lose data).
Everything is checked before the first write; call inside a transaction."""
from __future__ import annotations

import dataclasses
import logging

from ..db.database import Database
from .booking_decision_error import BookingDecisionError
from .content_merge import ContentMerge
from .content_rank import ContentRank
from .importer_catalog import ImporterCatalog
from .loan_payment_deriver import LoanPaymentDeriver
from .parsed_booking import ParsedBooking
from .repository import BankingRepository
from .slot_renumberer import SlotRenumberer

log = logging.getLogger("papierkram.banking.merge")


@dataclasses.dataclass
class MergeOutcome:
    survivor: int
    removed: int
    notes: list[str] = dataclasses.field(default_factory=list)


class BookingMerger:
    # tables that reference bank_transaction and how a merge treats them
    MOVED = ("transaction_source", "transaction_category", "document_link", "contract_transaction",
             "contract_premium")
    DERIVED = ("loan_payment", "booking_acknowledgement")

    def __init__(self, db: Database, catalog: ImporterCatalog | None = None):
        self.db = db
        self.repo = BankingRepository(db)
        self.ranks = ContentRank(catalog or ImporterCatalog())

    def merge(self, first: int, second: int) -> MergeOutcome:
        a, b = self._booking(first), self._booking(second)
        self._check_pair(a, b)
        keep, drop = (a, b) if self.ranks.of_booking(a) >= self.ranks.of_booking(b) else (b, a)
        outcome = MergeOutcome(keep["id"], drop["id"])
        plan = self._plan(keep["id"], drop["id"], outcome)   # raises before anything is written
        for sql, params in plan:
            self.db.execute(sql, params)
        changes = ContentMerge.gaps(keep, {k: drop[k] for k in ParsedBooking.CONTENT_FIELDS})
        if keep["transfer_account_id"] is None and drop["transfer_account_id"] is not None:
            changes["transfer_account_id"] = drop["transfer_account_id"]
        self.repo.update_booking(keep["id"], changes)
        self.db.execute("DELETE FROM bank_transaction WHERE id = ?", (drop["id"],))
        renumber = SlotRenumberer(self.repo)
        for day in {keep["booking_date"], drop["booking_date"]}:
            renumber.renumber(keep["account_id"], day, keep["amount_cents"])
        LoanPaymentDeriver(self.db).rebuild([keep["account_id"]])   # a no-op unless it is a loan account
        log.info("merged booking %s into %s", drop["id"], keep["id"])
        return outcome

    # --- checks ----------------------------------------------------------------------------
    def _booking(self, transaction_id: int):
        row = self.repo.booking_with_rank(transaction_id)
        if row is None:
            raise BookingDecisionError(f"Buchung {transaction_id} gibt es nicht")
        return row

    def _check_pair(self, a, b) -> None:
        if a["id"] == b["id"]:
            raise BookingDecisionError(f"Buchung {a['id']} lässt sich nicht mit sich selbst zusammenführen")
        if a["account_id"] != b["account_id"]:
            raise BookingDecisionError(f"Buchungen {a['id']} und {b['id']} gehören zu verschiedenen Konten")
        if a["amount_cents"] != b["amount_cents"]:
            raise BookingDecisionError(f"Buchungen {a['id']} und {b['id']} haben verschiedene Beträge "
                                       f"({a['amount_cents']} / {b['amount_cents']} Cent)")
        common = self.db.query(
            "SELECT DISTINCT f.original_name FROM transaction_source x JOIN transaction_source y "
            "ON x.import_file_id = y.import_file_id JOIN import_file f ON f.id = x.import_file_id "
            "WHERE x.transaction_id = ? AND y.transaction_id = ? ORDER BY 1", (a["id"], b["id"]))
        if common:
            raise BookingDecisionError(
                f"Buchungen {a['id']} und {b['id']} stehen beide in {common[0]['original_name']} - zwei Zeilen "
                "einer Datei sind nie dieselbe Buchung; nicht zusammengeführt")

    def _plan(self, keep: int, drop: int, outcome: MergeOutcome) -> list[tuple[str, tuple]]:
        plan: list[tuple[str, tuple]] = []
        for table, column in self.repo.booking_references():
            if table in self.MOVED or table in self.DERIVED:
                continue
            n = self.db.query_one(f'SELECT count(*) FROM "{table}" WHERE "{column}" = ?', (drop,))[0]
            if n:
                raise BookingDecisionError(
                    f"Buchung {drop} hat {n} Eintrag/Einträge in {table}, die das Zusammenführen nicht kennt - "
                    f"nicht zusammengeführt (das Modul von {table} muss das zuerst unterstützen)")
        plan.append(("DELETE FROM loan_payment WHERE transaction_id IN (?, ?) OR interest_transaction_id IN (?, ?)",
                     (keep, drop, keep, drop)))
        plan.append(("DELETE FROM booking_acknowledgement WHERE transaction_id = ?1 OR other_transaction_id = ?1",
                     (drop,)))
        plan.append(("UPDATE transaction_source SET transaction_id = ? WHERE transaction_id = ?", (keep, drop)))
        plan.append(("UPDATE contract_premium SET transaction_id = ? WHERE transaction_id = ?", (keep, drop)))
        plan += self._categories(keep, drop, outcome)
        plan += self._links("document_link", "document_path", "Dokument", keep, drop, outcome)
        plan += self._links("contract_transaction", "akte_key", "Akte", keep, drop, outcome)
        return plan

    def _categories(self, keep: int, drop: int, outcome: MergeOutcome) -> list[tuple[str, tuple]]:
        plan = []
        kept = {r["assigned_by"]: r for r in self.db.query(
            "SELECT * FROM transaction_category WHERE transaction_id = ?", (keep,))}
        for r in self.db.query("SELECT * FROM transaction_category WHERE transaction_id = ?", (drop,)):
            other = kept.get(r["assigned_by"])
            if other is None:
                plan.append(("UPDATE transaction_category SET transaction_id = ? WHERE transaction_id = ? "
                             "AND assigned_by = ?", (keep, drop, r["assigned_by"])))
                continue
            if r["assigned_by"] == "manual" and r["category_id"] != other["category_id"]:
                raise BookingDecisionError(
                    f"Buchungen {keep} und {drop} haben verschiedene manuelle Kategorien ({other['category_id']} / "
                    f"{r['category_id']}) - erst eine davon ändern, dann zusammenführen")
            plan.append(("DELETE FROM transaction_category WHERE transaction_id = ? AND assigned_by = ?",
                         (drop, r["assigned_by"])))
            if r["category_id"] != other["category_id"]:
                outcome.notes.append(f"Regel-Kategorie {r['category_id']} von Buchung {drop} entfällt "
                                     f"(Buchung {keep} hat Regel-Kategorie {other['category_id']})")
        return plan

    def _links(self, table: str, target: str, label: str, keep: int, drop: int,
               outcome: MergeOutcome) -> list[tuple[str, tuple]]:
        plan = []
        kept = {r[target]: r for r in self.db.query(f"SELECT * FROM {table} WHERE transaction_id = ?", (keep,))}
        for r in self.db.query(f"SELECT * FROM {table} WHERE transaction_id = ?", (drop,)):
            other = kept.get(r[target])
            if other is None:
                plan.append((f"UPDATE {table} SET transaction_id = ? WHERE id = ?", (keep, r["id"])))
            elif (other["linked_by"], other["rejected"]) == (r["linked_by"], r["rejected"]):
                plan.append((f"DELETE FROM {table} WHERE id = ?", (r["id"],)))
                outcome.notes.append(f"{label} {r[target]} war mit beiden Buchungen gleich verknüpft - einmal behalten")
            else:
                raise BookingDecisionError(
                    f"{label} {r[target]} ist mit Buchung {keep} und {drop} verschieden verknüpft "
                    f"({other['linked_by']}/abgelehnt={other['rejected']} gegen {r['linked_by']}/abgelehnt="
                    f"{r['rejected']}) - erst klären, dann zusammenführen")
        return plan
