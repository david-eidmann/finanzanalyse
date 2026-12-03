"""When an open account has been silent for too long: the one place of the thresholds behind the hint
of 'papierkram status' ("seit <Datum> keine Datei/Buchung mehr", docs/banking.md).

Threshold = the longest usual gap between two bookings of the account kind (RHYTHM_DAYS) plus two months
in which the routine may simply not have fetched a file (SLACK_DAYS). Rhythms: a giro or credit card
account books at least monthly (account fee, statement); a loan books its rate at least quarterly (the
loan in the data pays monthly, others pay quarterly); a clearing account books dividends or a savings
plan, at least quarterly while the depot is held; a savings account at least its yearly interest.
A hint, never an error: the bank may simply have had nothing to book."""
from __future__ import annotations

import datetime


class AccountSilence:
    SLACK_DAYS = 62
    RHYTHM_DAYS = {"giro": 31, "credit_card": 31, "loan": 92, "clearing": 92, "savings": 365}
    DEFAULT_RHYTHM_DAYS = 92          # 'other' and any kind added later

    @classmethod
    def limit_days(cls, kind: str) -> int:
        return cls.RHYTHM_DAYS.get(kind, cls.DEFAULT_RHYTHM_DAYS) + cls.SLACK_DAYS

    @classmethod
    def silent_since(cls, kind: str, data_until: str | None, today: datetime.date) -> str | None:
        """data_until (ISO day) if nothing newer arrived for longer than the kind's limit, else None"""
        if data_until is None:
            return None
        days = (today - datetime.date.fromisoformat(data_until)).days
        return data_until if days > cls.limit_days(kind) else None
