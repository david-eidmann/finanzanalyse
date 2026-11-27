"""Common part of the Sparkasse CSV exports: cp1252, ';', every field quoted, header in line 1,
dates 'dd.mm.yy', own account as IBAN in 'Auftragskonto', 'Info' says gebucht / vorgemerkt.
The subclasses name the exact header they accept. A file that is valid UTF-8 with umlauts (or has
a UTF-8 BOM) is read as UTF-8: cp1252 text never forms valid UTF-8 sequences, and reading UTF-8
as cp1252 would store 'MÃ¼ller' without any error."""
from __future__ import annotations

import codecs
import datetime
from pathlib import Path

from ..core.errors import MoneyParseError
from ..core.money import Money
from .account_identity import AccountIdentity
from .bank_file_error import BankFileError
from .bank_file_importer import BankFileImporter
from .german_date import GermanDate
from .iban import Iban
from .loan_purpose_parser import LoanPurposeParser
from .parsed_balance import ParsedBalance
from .parsed_booking import ParsedBooking
from .parsed_file import ParsedFile


class SparkasseCsvImporter(BankFileImporter):
    ENCODING = "cp1252"
    BANK = "Sparkasse"
    HEADERS: tuple[tuple[str, ...], ...] = ()   # accepted header variants
    BOOKED, PENDING = "Umsatz gebucht", "Umsatz vorgemerkt"
    LOAN_BOOKING_TEXTS = {"DARLEHENSZINSEN"}
    FILTERED_MIN_ROWS = 20   # a file this long without a single credit (or debit) was filtered

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        head = head.removeprefix(codecs.BOM_UTF8)
        first = head.split(b"\n", 1)[0].rstrip(b"\r").decode(cls.ENCODING, errors="replace")
        try:
            return tuple(cls.split_fields(first)) in cls.HEADERS
        except Exception:  # a binary or garbled first line is simply not this format
            return False

    def parse(self, path: Path) -> ParsedFile:
        lines = self._text(path).split("\n")
        header = tuple(self.split_fields(lines[0].rstrip("\r")))
        if header not in self.HEADERS:
            raise BankFileError(f"{path.name}: Kopfzeile passt nicht zu {self.LABEL}")
        own_iban, bookings, pending = None, [], 0
        for number, text in enumerate(lines[1:], start=2):
            raw = text.rstrip("\r")
            if not raw.strip():
                continue
            row = self._row(path, number, header, raw)
            iban = Iban.normalize(row["Auftragskonto"])
            if own_iban is None:
                own_iban = iban
            elif iban != own_iban:
                raise BankFileError(f"{path.name}, Zeile {number}: anderes Auftragskonto {iban} als in "
                                    f"den Zeilen davor ({own_iban}) - eine Datei muss genau ein Konto enthalten")
            info = row["Info"].strip()
            if info == self.PENDING:
                pending += 1
                continue
            if info != self.BOOKED:
                raise BankFileError(f"{path.name}, Zeile {number}: unbekannter Status 'Info' = {info!r} "
                                    f"(erwartet '{self.BOOKED}' oder '{self.PENDING}')")
            bookings.append(self._booking(path, number, row, raw))
        if own_iban is None:
            raise BankFileError(f"{path.name}: enthält keine Umsätze - das Konto ist daraus nicht erkennbar")
        account_number = Iban.german_account_number(own_iban)
        if account_number is None:
            raise BankFileError(f"{path.name}: Auftragskonto {own_iban} ist keine gültige deutsche IBAN")
        is_loan = self._is_loan(bookings, account_number)
        kind = "loan" if is_loan else "giro"
        identity = AccountIdentity(self.BANK, account_number, kind, own_iban, kind_is_certain=is_loan)
        parsed = ParsedFile(format=self.FORMAT, identity=identity, bookings=bookings, pending_count=pending)
        if kind == "loan":
            self._read_loan_figures(path, parsed)
        self._check_filter(parsed)
        return parsed

    # --- text and rows -----------------------------------------------------------------
    def _text(self, path: Path) -> str:
        data = path.read_bytes()
        if data.startswith(codecs.BOM_UTF8):
            return self.decode_bytes(path, data[len(codecs.BOM_UTF8):], "utf-8")
        if not data.isascii():
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError:
                pass   # the normal case: cp1252
        return self.decode_bytes(path, data, self.ENCODING)

    def _row(self, path: Path, number: int, header: tuple, raw: str) -> dict[str, str]:
        try:
            fields = self.split_fields(raw)
        except Exception as e:
            raise BankFileError(f"{path.name}, Zeile {number}: nicht lesbar ({e})") from None
        if len(fields) != len(header):
            raise BankFileError(f"{path.name}, Zeile {number}: {len(fields)} statt {len(header)} Spalten")
        return dict(zip(header, fields))

    def _booking(self, path: Path, number: int, row: dict[str, str], raw: str) -> ParsedBooking:
        where = f"{path.name}, Zeile {number}"
        booking_date = GermanDate.parse(row["Buchungstag"], f"{where}, Buchungstag")
        value_date, value_raw = GermanDate.parse_lenient(row["Valutadatum"])
        try:
            amount = Money.parse_cents(row["Betrag"])
        except MoneyParseError as e:
            raise BankFileError(f"{where}: {e}") from None
        currency = row["Waehrung"].strip()
        if len(currency) != 3:
            raise BankFileError(f"{where}: Währung {currency!r}")
        return ParsedBooking(
            line=number, booking_date=booking_date, amount_cents=amount, raw=raw,
            value_date=value_date, value_date_raw=value_raw, currency=currency,
            booking_text=row["Buchungstext"].strip(), purpose=row["Verwendungszweck"].strip(),
            counterparty_name=self.optional(row["Beguenstigter/Zahlungspflichtiger"]),
            counterparty_iban=self.optional(row["Kontonummer/IBAN"]),
            counterparty_bic=self.optional(row["BIC (SWIFT-Code)"]),
            **self._extra_fields(row))

    def _extra_fields(self, row: dict[str, str]) -> dict:
        """columns only some variants have"""
        extra = {}
        for column, field in (("Glaeubiger ID", "creditor_id"), ("Mandatsreferenz", "mandate_reference"),
                              ("Kundenreferenz (End-to-End)", "end_to_end_reference"),
                              ("Sammlerreferenz", "collector_reference"), ("Kategorie", "bank_category")):
            if column in row:
                extra[field] = self.optional(row[column])
        return extra

    # --- account kind, loan figures, filtered exports ------------------------------------
    def _is_loan(self, bookings: list[ParsedBooking], account_number: str) -> bool:
        """a loan account books interest ('DARLEHENSZINSEN') or names itself in its installments
        ('Darl.-Leistung <own number>'); the giro account paying the installment names the loan's number"""
        own = f"{LoanPurposeParser.MARKER} {account_number}"
        return any(b.booking_text in self.LOAN_BOOKING_TEXTS or own in b.purpose for b in bookings)

    def _read_loan_figures(self, path: Path, parsed: ParsedFile) -> None:
        parser = LoanPurposeParser()
        balances: dict[datetime.date, int] = {}
        for b in parsed.bookings:
            details = parser.parse(b.purpose)
            if details is None:
                continue
            if details.principal_cents is not None or details.interest_cents is not None:
                parsed.loan_details[b.line] = details
            if details.interest_cents is not None and details.principal_cents is None \
                    and details.interest_cents != b.amount_cents:
                parsed.warnings.append(f"Zeile {b.line}: Zinsen laut Text {Money.format(details.interest_cents)} "
                                       f"≠ Betrag {Money.format(b.amount_cents)}")
            if details.balance_cents is not None:
                known = balances.setdefault(b.booking_date, details.balance_cents)
                if known != details.balance_cents:
                    raise BankFileError(f"{path.name}, Zeile {b.line}: zweiter, abweichender Saldo für "
                                        f"{b.booking_date:%d.%m.%Y} im Verwendungszweck")
        parsed.balances.extend(ParsedBalance(day, cents, note="Saldo laut Verwendungszweck der Rate")
                               for day, cents in sorted(balances.items()))

    def _check_filter(self, parsed: ParsedFile) -> None:
        if len(parsed.bookings) < self.FILTERED_MIN_ROWS:
            return
        amounts = [b.amount_cents for b in parsed.bookings]
        if all(a < 0 for a in amounts):
            parsed.content_filter, has, lacks, missing = "debits_only", "Belastungen", "Gutschrift", "Gutschriften"
        elif all(a > 0 for a in amounts):
            parsed.content_filter, has, lacks, missing = "credits_only", "Gutschriften", "Belastung", "Belastungen"
        else:
            return
        parsed.warnings.append(
            f"die Datei enthält nur {has} ({len(amounts)} Zeilen, keine einzige {lacks}) - "
            f"vermutlich ein gefilterter Export; {missing} dieses Zeitraums fehlen")
