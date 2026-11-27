"""DB access of the contracts module: the index tables contract, contract_payee, contract_premium
and contract_note. They mirror akte.toml and are rebuilt by 'finanz akten sync' (AktenSync)."""
from __future__ import annotations

import datetime as dt

from ..db.database import Database
from .akte_layout import AkteLayout
from .akte_record import AkteRecord
from .contract_term import ContractTerm
from .dated_note import DatedNote
from .payee import Payee
from .period import Period
from .premium import Premium


class ContractRepository:
    def __init__(self, db: Database):
        self.db = db

    # --- writing (inside the caller's transaction) -----------------------------------------------
    def clear(self) -> None:
        """empty the index; documents point at contract with ON DELETE SET NULL"""
        for table in ("contract_note", "contract_premium", "contract_payee", "contract"):
            self.db.execute(f"DELETE FROM {table}")

    def insert(self, r: AkteRecord) -> None:
        t = r.term
        notice = t.notice
        self.db.execute(
            "INSERT INTO contract (akte_key, area, title, provider, kind, contract_number, start_date, end_date, "
            "term_months, notice_period_months, notice_text, payment_interval_months, status, akte_toml_sha256, "
            "first_term_end, renewal_kind, renewal_months, notice_period_days) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (r.akte_key, r.area, r.title, r.provider, r.kind, r.contract_number, self._iso(t.start),
             self._iso(t.end_date), self._first_term_months(t),
             notice.months if notice and notice.is_months else None, t.notice_text, r.payment_interval_months,
             r.status, r.toml_sha256, self._iso(t.first_term_end), t.renewal_kind,
             t.renewal.months if t.renewal else None,
             notice.days if notice and not notice.is_months else None))
        self.db.executemany(
            "INSERT INTO contract_payee (akte_key, iban, creditor_id, mandate_reference, counterparty_pattern) "
            "VALUES (?, ?, ?, ?, ?)",
            [(r.akte_key, p.iban, p.creditor_id, p.mandate_reference, p.name_pattern) for p in r.payees])
        self.db.executemany(
            "INSERT INTO contract_premium (akte_key, valid_from, amount_cents, interval_months, source, "
            "document_path, note) VALUES (?, ?, ?, ?, 'akte', ?, ?)",
            [(r.akte_key, p.valid_from.isoformat(), p.amount_cents, p.interval_months,
              self._doc(r.akte_key, p.source_document), p.note) for p in r.effective_premiums()])
        self.db.executemany(
            "INSERT INTO contract_note (akte_key, note_date, kind, text, document_path) VALUES (?, ?, ?, ?, ?)",
            [(r.akte_key, n.date.isoformat(), n.kind, n.text, self._doc(r.akte_key, n.source_document))
             for n in r.notes])

    # --- reading -----------------------------------------------------------------------------------
    def keys(self) -> list[str]:
        return [row["akte_key"] for row in self.db.query("SELECT akte_key FROM contract ORDER BY akte_key")]

    def orphaned_link_keys(self) -> list[str]:
        """akte_keys in contract_transaction (truth table) without an indexed Akte"""
        rows = self.db.query("SELECT DISTINCT t.akte_key FROM contract_transaction t "
                             "LEFT JOIN contract c ON c.akte_key = t.akte_key WHERE c.akte_key IS NULL "
                             "ORDER BY t.akte_key")
        return [r["akte_key"] for r in rows]

    def all(self) -> list[AkteRecord]:
        """every indexed Akte; premiums are the effective ones of source 'akte' (one per valid_from)"""
        payees, premiums, notes = {}, {}, {}
        for row in self.db.query("SELECT * FROM contract_payee ORDER BY id"):
            payees.setdefault(row["akte_key"], []).append(
                Payee(row["iban"], row["creditor_id"], row["mandate_reference"], row["counterparty_pattern"]))
        for row in self.db.query("SELECT * FROM contract_premium WHERE source = 'akte' ORDER BY valid_from"):
            premiums.setdefault(row["akte_key"], []).append(
                Premium(self._date(row["valid_from"]), row["amount_cents"], row["interval_months"],
                        source_document=AkteLayout.file_name(row["document_path"]), note=row["note"]))
        for row in self.db.query("SELECT * FROM contract_note ORDER BY note_date, id"):
            notes.setdefault(row["akte_key"], []).append(
                DatedNote(self._date(row["note_date"]), row["kind"], row["text"],
                          AkteLayout.file_name(row["document_path"])))
        result = []
        for row in self.db.query("SELECT * FROM contract ORDER BY akte_key"):
            key = row["akte_key"]
            result.append(AkteRecord(
                akte_key=key, title=row["title"], provider=row["provider"], kind=row["kind"],
                contract_number=row["contract_number"], status=row["status"], term=self._term(row),
                payment_interval_months=row["payment_interval_months"], payees=tuple(payees.get(key, ())),
                premiums=tuple(premiums.get(key, ())), notes=tuple(notes.get(key, ())),
                toml_sha256=row["akte_toml_sha256"]))
        return result

    # --- helpers -----------------------------------------------------------------------------------
    @classmethod
    def _term(cls, row) -> ContractTerm:
        notice = None
        if row["notice_period_months"] is not None:
            notice = Period(months=row["notice_period_months"])
        elif row["notice_period_days"] is not None:
            notice = Period(days=row["notice_period_days"])
        renewal = Period(months=row["renewal_months"]) if row["renewal_months"] else None
        return ContractTerm(start=cls._date(row["start_date"]), first_term_end=cls._date(row["first_term_end"]),
                            renewal_kind=row["renewal_kind"], renewal=renewal, notice=notice,
                            notice_text=row["notice_text"], end_date=cls._date(row["end_date"]))

    @staticmethod
    def _first_term_months(t: ContractTerm) -> int | None:
        """term_months of 0001: length of the first term in whole months, when it is whole months"""
        if not (t.start and t.first_term_end):
            return None
        after = t.first_term_end + dt.timedelta(days=1)
        months = (after.year - t.start.year) * 12 + after.month - t.start.month
        return months if months > 0 and Period(months=months).after(t.start) == after else None

    @staticmethod
    def _doc(akte_key: str, file_name: str | None) -> str | None:
        return AkteLayout.document_path(akte_key, file_name) if file_name else None

    @staticmethod
    def _iso(day: dt.date | None) -> str | None:
        return day.isoformat() if day else None

    @staticmethod
    def _date(text: str | None) -> dt.date | None:
        return dt.date.fromisoformat(text) if text else None
