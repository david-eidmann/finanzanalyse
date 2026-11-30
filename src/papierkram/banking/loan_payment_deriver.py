"""Derives loan_payment - interest and principal of every instalment of a loan account - from what
the stored bookings contain (docs/banking.md, "Darlehen"). Banking is the source of truth for the
loan; the table is derived and rebuilt as a whole per account (after an import of the account and
by 'papierkram booking derive').

An instalment is a credit on the loan account whose purpose names 'Darl.-Leistung' (CSV) or whose
booking text is 'Darlehensleistung' (PDF statement). Per figure, in this order:
  interest   'Zinsen x' in the purpose (text) - else the one interest debit of the same day
             ('Darlehenszins', interest_booking) - else instalment minus 'Tilgung x' (difference)
  principal  'Tilgung x' in the purpose (text) - else instalment minus interest (difference)
On the real data the interest of every instalment equals the same-day interest debit, and
principal = instalment - interest; a balance change between two checkpoints is the same sum (the
reconciliation checks it), so balances add no independent figure. Where the text and the interest
debit disagree, the text is kept and the contradiction is reported. An instalment without text
figures and with none or several interest debits that day cannot be split: no row, reported."""
from __future__ import annotations

import collections

from ..core.money import Money
from ..db.database import Database
from .loan_derive_result import LoanDeriveResult
from .loan_purpose_parser import LoanPurposeParser
from .loan_split import LoanSplit
from .repository import BankingRepository


class LoanPaymentDeriver:
    INSTALMENT_TEXT = "darlehensleistung"
    INTEREST_MARK = "darlehenszins"

    def __init__(self, db: Database):
        self.repo = BankingRepository(db)
        self.parser = LoanPurposeParser()

    def rebuild(self, account_ids: list[int] | None = None) -> LoanDeriveResult:
        """recompute loan_payment of the given (default: all) loan accounts; call inside a transaction"""
        total = LoanDeriveResult()
        for account in self.repo.accounts():
            if account["kind"] != "loan" or (account_ids is not None and account["id"] not in account_ids):
                continue
            result, splits = self.derive(self.repo.account_bookings(account["id"]))
            self.repo.replace_loan_payments(account["id"], splits)
            total.add(result)
        return total

    def derive(self, bookings: list) -> tuple[LoanDeriveResult, list[LoanSplit]]:
        """bookings: all bookings of one loan account (id, booking_date, amount_cents, booking_text, purpose)"""
        result, splits = LoanDeriveResult(), []
        interest_by_day = collections.defaultdict(list)
        for b in bookings:
            if b["amount_cents"] < 0 and self.INTEREST_MARK in f"{b['booking_text']} {b['purpose']}".lower():
                interest_by_day[b["booking_date"]].append(b)
        for b in bookings:
            if not self.is_instalment(b):
                continue
            result.instalments += 1
            split = self._split(b, interest_by_day.get(b["booking_date"], []), result)
            if split is None:
                continue
            splits.append(split)
            result.split += 1
            result.sources[f"interest:{split.interest_source}"] += 1
            result.sources[f"principal:{split.principal_source}"] += 1
        return result, splits

    @classmethod
    def is_instalment(cls, b) -> bool:
        return b["amount_cents"] > 0 and (LoanPurposeParser.MARKER in b["purpose"]
                                          or b["booking_text"].strip().lower() == cls.INSTALMENT_TEXT)

    def _split(self, b, interest_debits: list, result: LoanDeriveResult) -> LoanSplit | None:
        day, amount = b["booking_date"], b["amount_cents"]
        text = self.parser.parse(b["purpose"])
        stated_interest = text.interest_cents if text else None
        stated_principal = text.principal_cents if text else None
        debit = interest_debits[0] if len(interest_debits) == 1 else None
        interest, interest_source, interest_id = None, None, None
        if stated_interest is not None:
            interest, interest_source = stated_interest, LoanSplit.TEXT
            if debit is not None and -debit["amount_cents"] != stated_interest:
                result.findings.append(f"Rate vom {day} (Id {b['id']}): Zinsen laut Text "
                                       f"{Money.format(stated_interest)}, Zinsbuchung {Money.format(-debit['amount_cents'])}")
        elif debit is not None:
            interest, interest_source, interest_id = -debit["amount_cents"], LoanSplit.INTEREST_BOOKING, debit["id"]
        elif stated_principal is not None:
            interest, interest_source = amount - stated_principal, LoanSplit.DIFFERENCE
        if stated_principal is not None:
            principal, principal_source = stated_principal, LoanSplit.TEXT
            if interest_source != LoanSplit.DIFFERENCE and principal + interest != amount:
                result.findings.append(f"Rate vom {day} (Id {b['id']}): Tilgung {Money.format(principal)} + Zinsen "
                                       f"{Money.format(interest)} ≠ Rate {Money.format(amount)}")
        elif interest is not None:
            principal, principal_source = amount - interest, LoanSplit.DIFFERENCE
        else:
            reason = (f"{len(interest_debits)} Zinsbuchungen am selben Tag" if interest_debits
                      else "keine Zinsbuchung am selben Tag") + ", Text nennt weder Zinsen noch Tilgung"
            result.unsplit.append({"transaction_id": b["id"], "booking_date": day, "reason": reason})
            return None
        if principal < 0:
            result.findings.append(f"Rate vom {day} (Id {b['id']}): Zinsen {Money.format(interest)} größer als die "
                                   f"Rate {Money.format(amount)}")
        return LoanSplit(b["id"], text and text.period_start and text.period_start.isoformat(),
                         text and text.period_end and text.period_end.isoformat(),
                         principal, interest, principal_source, interest_source, interest_id)
