"""Imports one bank file: detect the format, parse, archive the raw file, merge the bookings into
the database in one transaction (docs/banking.md). Idempotent: the same file again changes
nothing; an overlapping file adds only the bookings the database does not have yet."""
from __future__ import annotations

import collections
import datetime
import logging
from pathlib import Path

from ..core.data_dir import DataDir
from ..core.errors import FinanzError
from ..core.file_hash import FileHash
from ..db.database import Database
from .account_registry import AccountRegistry
from .bank_file_error import BankFileError
from .bank_file_importer import BankFileImporter
from .booking_matcher import BookingMatcher
from .content_rank import ContentRank
from .dedup_key import DedupKey
from .file_import_result import FileImportResult
from .importer_catalog import ImporterCatalog
from .parsed_booking import ParsedBooking
from .parsed_file import ParsedFile
from .pdf.not_a_statement_error import NotAStatementError
from .raw_file_store import RawFileStore
from .repository import BankingRepository
from .slot_order import SlotOrder
from .transfer_linker import TransferLinker

log = logging.getLogger("finanzanalyse.banking.import")


class ImportService:
    # a value pair that is only taken over together (CHECK: never both set)
    VALUE_DATE_FIELDS = ("value_date", "value_date_raw")
    # booking days outside this range are a misread year ('05.03.99' -> 2099), never a booking
    EARLIEST_BOOKING = datetime.date(1990, 1, 1)
    FUTURE_DAYS = 7

    def __init__(self, db: Database, data_dir: DataDir, catalog: ImporterCatalog | None = None):
        self.db = db
        self.catalog = catalog or ImporterCatalog()
        self.repo = BankingRepository(db)
        self.registry = AccountRegistry(self.repo)
        self.store = RawFileStore(data_dir)
        self.matcher = BookingMatcher()
        self.ranks = ContentRank(self.catalog)

    def try_import(self, path: Path) -> FileImportResult:
        """like import_file, but a file Gunnar can fix is reported as rejected instead of raised"""
        try:
            return self.import_file(path)
        except NotAStatementError as e:   # a letter as PDF: no bank file, not a failure
            log.info("skipped %s: %s", path, e)
            return FileImportResult(path.name, FileImportResult.SKIPPED, reason=str(e))
        except FinanzError as e:
            log.info("rejected %s: %s", path, e)
            return FileImportResult(path.name, FileImportResult.REJECTED, reason=str(e))

    def import_file(self, path: Path) -> FileImportResult:
        path = Path(path)
        if not path.is_file():
            raise FinanzError(f"{path}: Datei nicht gefunden")
        sha = FileHash.sha256(path)
        known = self.repo.import_file_by_sha(sha)
        if known is not None:
            return self._already_imported(path, known)
        importer = self.catalog.detect(path)
        parsed = importer.parse(path)
        self._check_booking_days(path, parsed)
        stored, created = self.store.store(path, parsed.identity.storage_key, parsed.file_stem(), sha)
        try:
            with self.db.transaction():
                result = self._merge_file(path, sha, stored, importer, parsed)
        except BaseException:
            if created:
                self.store.discard(stored)
            raise
        log.info("imported %s: %s new, %s known, %s pending", path.name, result.new, result.known, result.pending)
        return result

    # --- one file ------------------------------------------------------------------------
    def _check_booking_days(self, path: Path, parsed: ParsedFile) -> None:
        latest_allowed = datetime.date.today() + datetime.timedelta(days=self.FUTURE_DAYS)
        for booking in parsed.bookings:
            if not self.EARLIEST_BOOKING <= booking.booking_date <= latest_allowed:
                raise BankFileError(
                    f"{path.name}, Zeile {booking.line}: Buchungstag {booking.booking_date:%d.%m.%Y} liegt "
                    f"{'in der Zukunft' if booking.booking_date > latest_allowed else 'vor 1990'} - "
                    "Jahr falsch gelesen?")

    def _already_imported(self, path: Path, known) -> FileImportResult:
        account = self.repo.account(known["account_id"])
        restored = self.store.restore_if_missing(path, known["stored_path"])
        return FileImportResult(path.name, FileImportResult.KNOWN, format=known["format"],
                                account=f"{account['name']} {account['bank']} {account['account_number']}",
                                rows=known["row_count"], stored_path=known["stored_path"], archive_restored=restored)

    def _merge_file(self, path: Path, sha: str, stored: str, importer: BankFileImporter,
                    parsed: ParsedFile) -> FileImportResult:
        account, created = self.registry.ensure(parsed)
        file_id = self.repo.insert_import_file({
            "sha256": sha, "account_id": account["id"], "format": parsed.format, "original_name": path.name,
            "stored_path": stored, "size_bytes": path.stat().st_size,
            "period_start": parsed.period_start and parsed.period_start.isoformat(),
            "period_end": parsed.period_end and parsed.period_end.isoformat(),
            "row_count": len(parsed.bookings), "skipped_pending": parsed.pending_count,
            "exported_at": parsed.exported_at, "statement_year": parsed.statement_year,
            "statement_no": parsed.statement_no, "content_filter": parsed.content_filter})
        result = FileImportResult(path.name, FileImportResult.IMPORTED, format=parsed.format,
                                  account=f"{account['name']} {account['bank']} {account['account_number']}",
                                  account_created=created, rows=len(parsed.bookings), pending=parsed.pending_count,
                                  stored_path=stored, warnings=list(parsed.warnings),
                                  invalid_value_dates=sum(1 for b in parsed.bookings if b.value_date_raw))
        rank = self.ranks.of_file(parsed.format, parsed.period_end and parsed.period_end.isoformat(),
                                  parsed.exported_at, sha)
        groups: dict[tuple[str, int], list[ParsedBooking]] = collections.defaultdict(list)
        for booking in parsed.bookings:
            groups[booking.group].append(booking)
        for (day, amount), rows in sorted(groups.items()):
            self._merge_group(account["id"], file_id, importer.SOURCE, rank, day, amount, rows, parsed, result)
        for balance in parsed.balances:
            self.repo.insert_balance(account["id"], balance, importer.SOURCE, file_id)
        result.balances = len(parsed.balances)
        self.repo.set_inserted_count(file_id, result.new)
        result.transfers_linked = TransferLinker(self.db).link()
        result.unconfirmed = len({r["transaction_id"] for r in self.repo.unconfirmed(account["id"])})
        if result.unconfirmed:
            result.warnings.append(
                f"{result.unconfirmed} Buchung(en) dieses Kontos fehlen in einem Export, der ihren Tag abdeckt "
                "(von der Bank umdatiert oder storniert, oder ein Export ist gefiltert) - siehe 'finanz status'")
        return result

    def _merge_group(self, account_id: int, file_id: int, source: str, rank: tuple, day: str, amount: int,
                     rows: list[ParsedBooking], parsed: ParsedFile, result: FileImportResult) -> None:
        existing = self.repo.group(account_id, day, amount)
        DedupKey.check_slots(day, amount, [e["dedup_key"] for e in existing])
        next_slot = len(existing) + 1   # provisional; _renumber gives the canonical slots
        blocked: set[int] = set()     # listed by another statement: another booking
        preferred: set[int] = set()   # listed by another file of the same statement: these first
        if parsed.statement_no is not None and existing:
            own = (parsed.statement_year, parsed.statement_no)
            for c in self.repo.statement_confirmations(account_id, day, amount, parsed.format):
                same = (c["statement_year"], c["statement_no"]) == own
                (preferred if same else blocked).add(c["transaction_id"])
        for match in self.matcher.match(existing, rows, blocked, preferred):
            booking = match.incoming
            carries_content = True   # does the booking carry this file's fields afterwards?
            if match.existing is None:
                transaction_id = self.repo.insert_booking(account_id, booking, source, file_id,
                                                          DedupKey.make(day, amount, next_slot))
                next_slot += 1
                result.new += 1
            else:
                transaction_id = match.existing["id"]
                if rank > self.ranks.of_booking(match.existing):
                    changes = self._takeover(match.existing, booking.content())
                    changes.update(source=source, import_file_id=file_id)
                    result.content_updated += 1
                else:
                    changes = self._gaps(match.existing, booking.content())
                    carries_content = False
                self.repo.update_booking(transaction_id, changes)
                if match.kind == "same_text":
                    result.same_text += 1
                else:
                    result.same_amount += 1
            self.repo.insert_source(file_id, booking, transaction_id, match.kind)
            details = parsed.loan_details.get(booking.line)
            if details is not None:
                self.repo.save_loan_payment(transaction_id, details, replace=carries_content)
        self._renumber(account_id, day, amount)

    def _renumber(self, account_id: int, day: str, amount: int) -> None:
        """slots 1..k in the canonical order of the group's final state (SlotOrder), whatever the
        import order was; bookings whose slot moves get a new key (references are by id)"""
        group = self.repo.group(account_id, day, amount)
        current = {b["id"]: b["dedup_key"] for b in group}
        ordered = SlotOrder().order(group, self.repo.group_sources(account_id, day, amount))
        wanted = {b["id"]: DedupKey.make(day, amount, n) for n, b in enumerate(ordered, start=1)}
        self.repo.set_dedup_keys({i: key for i, key in wanted.items() if key != current[i]})

    def _takeover(self, existing, content: dict) -> dict:
        """a better source: its values replace the stored ones; where it has none, the old value stays"""
        changes = {k: v for k, v in content.items()
                   if k not in self.VALUE_DATE_FIELDS and not self._empty(v) and v != existing[k]}
        if any(content[k] is not None for k in self.VALUE_DATE_FIELDS):
            changes.update({k: content[k] for k in self.VALUE_DATE_FIELDS if content[k] != existing[k]})
        return changes

    def _gaps(self, existing, content: dict) -> dict:
        """a weaker source only fills fields the stored booking does not have"""
        changes = {k: v for k, v in content.items()
                   if k not in self.VALUE_DATE_FIELDS and self._empty(existing[k]) and not self._empty(v)}
        if all(existing[k] is None for k in self.VALUE_DATE_FIELDS):
            changes.update({k: content[k] for k in self.VALUE_DATE_FIELDS if content[k] is not None})
        return changes

    @staticmethod
    def _empty(value) -> bool:
        return value is None or value == ""
