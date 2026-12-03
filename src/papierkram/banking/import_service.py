"""Imports one bank file: detect the format, parse, archive the raw file, merge the bookings into
the database in one transaction (docs/banking.md). Idempotent: the same file again changes
nothing; an overlapping file adds only the bookings the database does not have yet."""
from __future__ import annotations

import collections
import datetime
import logging
from pathlib import Path

from ..core.data_dir import DataDir
from ..core.errors import UserError
from ..core.file_hash import FileHash
from ..db.database import Database
from .account_closings import AccountClosings
from .account_lookup import AccountLookup
from .account_registry import AccountRegistry
from .bank_file_error import BankFileError
from .bank_file_importer import BankFileImporter
from .booking_matcher import BookingMatcher
from .booking_decisions import BookingDecisions
from .content_merge import ContentMerge
from .content_rank import ContentRank
from .decision_applier import DecisionApplier
from .dedup_key import DedupKey
from .loan_payment_deriver import LoanPaymentDeriver
from .file_import_result import FileImportResult
from .importer_catalog import ImporterCatalog
from .parsed_booking import ParsedBooking
from .parsed_file import ParsedFile
from .pdf.not_a_statement_error import NotAStatementError
from .raw_file_store import RawFileStore
from .repository import BankingRepository
from .slot_renumberer import SlotRenumberer
from .transfer_linker import TransferLinker

log = logging.getLogger("papierkram.banking.import")


class ImportService:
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
        self.renumberer = SlotRenumberer(self.repo)
        self.decisions = BookingDecisions.for_data_dir(data_dir)
        self.closings = AccountClosings.for_data_dir(data_dir)

    def try_import(self, path: Path) -> FileImportResult:
        """like import_file, but a file Gunnar can fix is reported as rejected instead of raised"""
        try:
            return self.import_file(path)
        except NotAStatementError as e:   # a letter as PDF: no bank file, not a failure
            log.info("skipped %s: %s", path, e)
            return FileImportResult(path.name, FileImportResult.SKIPPED, reason=str(e))
        except UserError as e:
            log.info("rejected %s: %s", path, e)
            return FileImportResult(path.name, FileImportResult.REJECTED, reason=str(e))

    def preview(self, path: Path) -> FileImportResult:
        """what try_import would do, writing nothing: already imported (by its hash; a missing archive copy
        is not restored here), rejected or skipped with the import's reason, or 'würde importiert' with
        format, bookings and balances (parsed and checked like the import, not merged)"""
        path = Path(path)
        try:
            if not path.is_file():
                raise UserError(f"{path}: Datei nicht gefunden")
            known = self.repo.import_file_by_sha(FileHash.sha256(path))
            if known is not None:
                account = self.repo.account(known["account_id"])
                return FileImportResult(path.name, FileImportResult.KNOWN, format=known["format"],
                                        account=AccountLookup.label(account),
                                        rows=known["row_count"], stored_path=known["stored_path"])
            parsed = self.catalog.detect(path).parse(path)
            self._check_booking_days(path, parsed)
            account = self.repo.account_by_number(parsed.identity.bank, parsed.identity.account_number)
            if account is not None:
                self._check_closed(path, parsed, account)
        except NotAStatementError as e:
            return FileImportResult(path.name, FileImportResult.SKIPPED, reason=str(e))
        except UserError as e:
            return FileImportResult(path.name, FileImportResult.REJECTED, reason=str(e))
        return FileImportResult(path.name, FileImportResult.WOULD_IMPORT, format=parsed.format,
                                rows=len(parsed.bookings), pending=parsed.pending_count,
                                balances=len(parsed.balances), warnings=list(parsed.warnings))

    def import_file(self, path: Path) -> FileImportResult:
        path = Path(path)
        if not path.is_file():
            raise UserError(f"{path}: Datei nicht gefunden")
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

    @staticmethod
    def _check_closed(path: Path, parsed: ParsedFile, account) -> None:
        """a closed account takes no booking after its closing day (AccountClosing has the same rule)"""
        closed_on = account["closed_on"]
        if not closed_on:
            return
        after = sorted(b.booking_date for b in parsed.bookings if b.booking_date.isoformat() > closed_on)
        if after:
            closed = datetime.date.fromisoformat(closed_on)
            raise BankFileError(
                f"{path.name}: {AccountLookup.label(account)} ist seit {closed:%d.%m.%Y} geschlossen, die Datei hat "
                f"{len(after)} Buchung(en) danach ({after[0]:%d.%m.%Y} bis {after[-1]:%d.%m.%Y}) - Gunnar, gehört "
                f"sie zu diesem Konto? Ist es noch offen: 'papierkram konto oeffnen {account['account_number']}', "
                "dann erneut importieren")

    def _already_imported(self, path: Path, known) -> FileImportResult:
        account = self.repo.account(known["account_id"])
        restored = self.store.restore_if_missing(path, known["stored_path"])
        return FileImportResult(path.name, FileImportResult.KNOWN, format=known["format"],
                                account=AccountLookup.label(account),
                                rows=known["row_count"], stored_path=known["stored_path"], archive_restored=restored)

    def _merge_file(self, path: Path, sha: str, stored: str, importer: BankFileImporter,
                    parsed: ParsedFile) -> FileImportResult:
        account, created = self.registry.ensure(parsed)
        self.closings.apply(self.repo)           # an account created anew gets its closing day back
        account = self.repo.account(account["id"])
        self._check_closed(path, parsed, account)
        file_id = self.repo.insert_import_file({
            "sha256": sha, "account_id": account["id"], "format": parsed.format, "original_name": path.name,
            "stored_path": stored, "size_bytes": path.stat().st_size,
            "period_start": parsed.period_start and parsed.period_start.isoformat(),
            "period_end": parsed.period_end and parsed.period_end.isoformat(),
            "row_count": len(parsed.bookings), "skipped_pending": parsed.pending_count,
            "exported_at": parsed.exported_at, "statement_year": parsed.statement_year,
            "statement_no": parsed.statement_no, "content_filter": parsed.content_filter})
        result = FileImportResult(path.name, FileImportResult.IMPORTED, format=parsed.format,
                                  account=AccountLookup.label(account),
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
        applied = DecisionApplier(self.db, self.catalog).apply(self.decisions.all())
        result.warnings.extend(applied.problems)
        result.transfers_linked = TransferLinker(self.db).link()
        if account["kind"] == "loan":
            result.warnings.extend(LoanPaymentDeriver(self.db).rebuild([account["id"]]).warnings())
        result.unconfirmed = len({r["transaction_id"] for r in self.repo.unconfirmed(account["id"])})
        if result.unconfirmed:
            result.warnings.append(
                f"{result.unconfirmed} Buchung(en) dieses Kontos fehlen in einem Export, der ihren Tag abdeckt "
                "(von der Bank umdatiert oder storniert, oder ein Export ist gefiltert) - Belege und Entscheidung: "
                "'papierkram booking cases'")
        return result

    def _merge_group(self, account_id: int, file_id: int, source: str, rank: tuple, day: str, amount: int,
                     rows: list[ParsedBooking], parsed: ParsedFile, result: FileImportResult) -> None:
        existing = self.repo.group(account_id, day, amount)
        DedupKey.check_slots(day, amount, [e["dedup_key"] for e in existing])
        next_slot = len(existing) + 1   # provisional; the renumberer gives the canonical slots
        blocked: set[int] = set()     # listed by another statement: another booking
        preferred: set[int] = set()   # listed by another file of the same statement: these first
        if parsed.statement_no is not None and existing:
            own = (parsed.statement_year, parsed.statement_no)
            for c in self.repo.statement_confirmations(account_id, day, amount, parsed.format):
                same = (c["statement_year"], c["statement_no"]) == own
                (preferred if same else blocked).add(c["transaction_id"])
        for match in self.matcher.match(existing, rows, blocked, preferred):
            booking = match.incoming
            if match.existing is None:
                transaction_id = self.repo.insert_booking(account_id, booking, source, file_id,
                                                          DedupKey.make(day, amount, next_slot))
                next_slot += 1
                result.new += 1
            else:
                transaction_id = match.existing["id"]
                if rank > self.ranks.of_booking(match.existing):
                    changes = ContentMerge.takeover(match.existing, booking.content())
                    changes.update(source=source, import_file_id=file_id)
                    result.content_updated += 1
                else:
                    changes = ContentMerge.gaps(match.existing, booking.content())
                self.repo.update_booking(transaction_id, changes)
                if match.kind == "same_text":
                    result.same_text += 1
                else:
                    result.same_amount += 1
            self.repo.insert_source(file_id, booking, transaction_id, match.kind)
        self.renumberer.renumber(account_id, day, amount)
