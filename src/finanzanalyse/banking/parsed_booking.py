"""One final booking as an importer read it from a file row (CSV line or statement block)."""
from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class ParsedBooking:
    # the content columns of bank_transaction, in this order; importers fill what the file has
    CONTENT_FIELDS = ("value_date", "value_date_raw", "currency", "booking_text", "purpose",
                      "counterparty_name", "counterparty_iban", "counterparty_bic", "creditor_id",
                      "mandate_reference", "end_to_end_reference", "collector_reference",
                      "bank_category")

    line: int                         # CSV line (1 = first line) or block number of a statement
    booking_date: datetime.date
    amount_cents: int
    raw: str                          # the original row / block, unchanged
    value_date: datetime.date | None = None
    value_date_raw: str | None = None  # delivered value date that is no date ('30.02.26')
    currency: str = "EUR"
    booking_text: str = ""
    purpose: str = ""
    counterparty_name: str | None = None
    counterparty_iban: str | None = None
    counterparty_bic: str | None = None
    creditor_id: str | None = None
    mandate_reference: str | None = None
    end_to_end_reference: str | None = None
    collector_reference: str | None = None
    bank_category: str | None = None
    page: int | None = None           # statement page (PDF)

    def content(self) -> dict:
        """the content columns as stored (dates ISO)"""
        values = {name: getattr(self, name) for name in self.CONTENT_FIELDS}
        if self.value_date is not None:
            values["value_date"] = self.value_date.isoformat()
        return values

    @property
    def group(self) -> tuple[str, int]:
        """the dedup group: booking day and amount"""
        return self.booking_date.isoformat(), self.amount_cents
