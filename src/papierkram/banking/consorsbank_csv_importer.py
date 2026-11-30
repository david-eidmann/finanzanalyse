"""Consorsbank 'Umsatzübersicht' of a settlement account (Verrechnungskonto): UTF-8 with BOM,
';', no quoting, three sections - 'Allgemeine Informationen' (account number, owner, export time),
'Kontostand' (balance on the export day) and 'Kontoumsätze' (header with a trailing space after
'Buchung', missing values as 'n/a', also for the value date). The file names no IBAN; it is derived from the Consorsbank
bank code 76030080 and the account number (checked against transfers from the Sparkasse)."""
from __future__ import annotations

import csv
import datetime
from pathlib import Path

from ..core.errors import MoneyParseError
from ..core.money import Money
from .account_identity import AccountIdentity
from .bank_file_error import BankFileError
from .bank_file_importer import BankFileImporter
from .german_date import GermanDate
from .iban import Iban
from .parsed_balance import ParsedBalance
from .parsed_booking import ParsedBooking
from .parsed_file import ParsedFile


class ConsorsbankCsvImporter(BankFileImporter):
    FORMAT = "consorsbank_umsatz_csv"
    CONTENT_RANK = 30
    LABEL = "Consorsbank Umsatzübersicht"
    BANK = "Consorsbank"
    BANK_CODE = "76030080"
    ENCODING = "utf-8-sig"
    MISSING = ("", "n/a")
    INFO_TITLE, BALANCE_TITLE, ROWS_TITLE = "Allgemeine Informationen", "Kontostand", "Kontoumsätze"
    INFO_HEADER = ("Konto", "Inhaber", "Exportdatum")
    BALANCE_HEADER = ("Saldo", "Währung für Saldo", "Datum", "max. Verfügungsrahmen",
                      "Währung für max. Verfügungsrahmen")
    ROWS_HEADER = ("Buchung", "Valuta", "Sender / Empfänger", "IBAN", "BIC", "Buchungstext",
                   "Verwendungszweck", "Kategorie", "Stichwörter", "Umsatz geteilt", "Betrag", "Währung")

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        text = head.decode("utf-8-sig", errors="replace").replace("\r", "")
        return text.startswith(cls.INFO_TITLE + "\n") and f"\n{cls.ROWS_TITLE}\n" in text

    def parse(self, path: Path) -> ParsedFile:
        lines = [line.rstrip("\r") for line in self.decode(path, self.ENCODING).split("\n")]
        info = self._section(path, lines, self.INFO_TITLE, self.INFO_HEADER)
        number = info["Konto"].strip().lstrip("0")
        if not number.isdigit():
            raise BankFileError(f"{path.name}: Kontonummer {info['Konto']!r} ist keine Zahl")
        exported_at = self._export_time(path, info["Exportdatum"])
        balance = self._section(path, lines, self.BALANCE_TITLE, self.BALANCE_HEADER)
        if balance["Währung für Saldo"].strip() != "EUR":
            raise BankFileError(f"{path.name}: Saldo in {balance['Währung für Saldo']!r}, erwartet EUR")
        balance_date = GermanDate.parse(balance["Datum"], f"{path.name}, Kontostand-Datum")
        balance_cents = self._money(path, "Kontostand", balance["Saldo"])
        identity = AccountIdentity(self.BANK, number, "clearing", Iban.from_german(self.BANK_CODE, number),
                                   owner=self.optional(info["Inhaber"]))
        parsed = ParsedFile(format=self.FORMAT, identity=identity, bookings=self._bookings(path, lines),
                            exported_at=exported_at.isoformat(timespec="seconds"))
        parsed.balances.append(ParsedBalance(balance_date, balance_cents,
                                             note=f"Kontostand beim Export {exported_at:%d.%m.%Y %H:%M}"))
        return parsed

    # --- sections ----------------------------------------------------------------------
    def _title_index(self, path: Path, lines: list[str], title: str) -> int:
        try:
            return lines.index(title)
        except ValueError:
            raise BankFileError(f"{path.name}: Abschnitt '{title}' fehlt") from None

    def _section(self, path: Path, lines: list[str], title: str, header: tuple) -> dict[str, str]:
        """a section of one header line and one value line"""
        i = self._title_index(path, lines, title)
        names = tuple(f.strip() for f in self._split(path, i + 2, lines[i + 1]))
        if names != header:
            raise BankFileError(f"{path.name}, Zeile {i + 2}: Kopf von '{title}' unerwartet: {';'.join(names)}")
        values = self._split(path, i + 3, lines[i + 2])
        if len(values) != len(header):
            raise BankFileError(f"{path.name}, Zeile {i + 3}: {len(values)} statt {len(header)} Felder")
        return dict(zip(header, values))

    def _bookings(self, path: Path, lines: list[str]) -> list[ParsedBooking]:
        i = self._title_index(path, lines, self.ROWS_TITLE)
        names = tuple(f.strip() for f in self._split(path, i + 2, lines[i + 1]))
        if names != self.ROWS_HEADER:
            raise BankFileError(f"{path.name}, Zeile {i + 2}: Kopf der Kontoumsätze unerwartet: {';'.join(names)}")
        bookings = []
        for number in range(i + 3, len(lines) + 1):
            raw = lines[number - 1]
            if not raw.strip():
                continue
            fields = self._split(path, number, raw)
            if len(fields) != len(self.ROWS_HEADER):
                raise BankFileError(f"{path.name}, Zeile {number}: {len(fields)} statt "
                                    f"{len(self.ROWS_HEADER)} Felder")
            bookings.append(self._booking(path, number, dict(zip(self.ROWS_HEADER, fields)), raw))
        return bookings

    def _booking(self, path: Path, number: int, row: dict[str, str], raw: str) -> ParsedBooking:
        where = f"{path.name}, Zeile {number}"
        value_date, value_raw = GermanDate.parse_lenient(self.optional(row["Valuta"], self.MISSING) or "")
        currency = row["Währung"].strip()
        if len(currency) != 3:
            raise BankFileError(f"{where}: Währung {currency!r}")
        return ParsedBooking(
            line=number, booking_date=GermanDate.parse(row["Buchung"], f"{where}, Buchung"),
            amount_cents=self._money(path, f"Zeile {number}", row["Betrag"]), raw=raw,
            value_date=value_date, value_date_raw=value_raw, currency=currency,
            booking_text=self.optional(row["Buchungstext"], self.MISSING) or "",
            purpose=self.optional(row["Verwendungszweck"], self.MISSING) or "",
            counterparty_name=self.optional(row["Sender / Empfänger"], self.MISSING),
            counterparty_iban=self.optional(row["IBAN"], self.MISSING),
            counterparty_bic=self.optional(row["BIC"], self.MISSING),
            bank_category=self.optional(row["Kategorie"], self.MISSING))

    # --- values ------------------------------------------------------------------------
    def _split(self, path: Path, number: int, line: str) -> list[str]:
        """the export does not quote, fields are separated by ';' and nothing else. A line with a
        quotation mark is only accepted if CSV quoting would read the same fields - otherwise
        nobody knows whether the bank has started to quote, and the line is refused"""
        plain = line.split(";")
        if '"' in line:
            try:
                quoted = self.split_fields(line)
            except csv.Error:
                quoted = None
            if quoted != plain:
                raise BankFileError(f"{path.name}, Zeile {number}: Anführungszeichen am Feldrand - nicht eindeutig "
                                    "lesbar (die Umsatzübersicht kennt bisher keine Felder in Anführungszeichen)")
        return plain

    @staticmethod
    def _money(path: Path, where: str, text: str) -> int:
        try:
            return Money.parse_cents(text)
        except MoneyParseError as e:
            raise BankFileError(f"{path.name}, {where}: {e}") from None

    @staticmethod
    def _export_time(path: Path, text: str) -> datetime.datetime:
        try:
            return datetime.datetime.strptime(text.strip(), "%d.%m.%Y, %H:%M:%S")
        except ValueError:
            raise BankFileError(f"{path.name}: Exportdatum {text!r} nicht lesbar "
                                "(erwartet TT.MM.JJJJ, HH:MM:SS)") from None
