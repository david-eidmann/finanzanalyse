"""A stand-in for the later PDF statement importer: same source kind and rank, text formatted
differently from the CSV ('KARTENZAHLUNG' -> 'Kartenzahlung', purpose wrapped with stray spaces)."""
from pathlib import Path

from finanzanalyse.banking.account_identity import AccountIdentity
from finanzanalyse.banking.bank_file_importer import BankFileImporter
from finanzanalyse.banking.german_date import GermanDate
from finanzanalyse.banking.importer_catalog import ImporterCatalog
from finanzanalyse.banking.parsed_balance import ParsedBalance
from finanzanalyse.banking.parsed_booking import ParsedBooking
from finanzanalyse.banking.parsed_file import ParsedFile
from finanzanalyse.core.money import Money


class FakeStatementImporter(BankFileImporter):
    """file: 'FAKESTATEMENT;<iban>;<year>;<no>;<opening date>;<opening>;<closing date>;<closing>'
    then one booking per line: '<page>;<dd.mm.yyyy>;<amount>;<text>;<purpose>;<bic>'"""
    FORMAT = "fake_statement_pdf"
    SOURCE = "pdf"
    CONTENT_RANK = 10
    LABEL = "Test-Kontoauszug"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"FAKESTATEMENT;")

    def parse(self, path: Path) -> ParsedFile:
        lines = path.read_text(encoding="utf-8").splitlines()
        _, iban, year, number, open_day, opening, close_day, closing = lines[0].split(";")
        bookings = []
        for block, line in enumerate(lines[1:], start=1):
            page, day, amount, text, purpose, bic = line.split(";")
            bookings.append(ParsedBooking(line=block, page=int(page), booking_date=GermanDate.parse(day, "Test"),
                                          amount_cents=Money.parse_cents(amount), raw=line, booking_text=text,
                                          purpose=purpose, counterparty_bic=bic or None))
        identity = AccountIdentity("Sparkasse", account_number_of(iban), "giro", iban)
        ref = f"Auszug {int(number)}/{year}"
        return ParsedFile(format=self.FORMAT, identity=identity, bookings=bookings, statement_year=int(year),
                          statement_no=int(number),
                          balances=[ParsedBalance(GermanDate.parse(open_day, "x"), Money.parse_cents(opening), statement_ref=ref),
                                    ParsedBalance(GermanDate.parse(close_day, "x"), Money.parse_cents(closing), statement_ref=ref)])


def account_number_of(iban: str) -> str:
    return iban[12:].lstrip("0")


class CatalogWithStatements(ImporterCatalog):
    IMPORTERS = ImporterCatalog.IMPORTERS + (FakeStatementImporter,)


def write_statement(path: Path, iban: str, year: int, number: int, opening, closing, rows) -> Path:
    head = f"FAKESTATEMENT;{iban};{year};{number};{opening[0]};{opening[1]};{closing[0]};{closing[1]}"
    path.write_text("\n".join([head] + [";".join(r) for r in rows]) + "\n", encoding="utf-8")
    return path
