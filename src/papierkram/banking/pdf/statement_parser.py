"""What the three Sparkasse statement layouts share: title and account on top, a table with the
columns Datum (Wert) Erläuterung Betrag EUR on every page, the opening balance as its first row,
one block per booking (a date line, then purpose lines indented to the Erläuterung column), the
closing balance as its last row. A subclass knows its title, its date line, its balance lines and
its amount format.

Columns are read from positions: the column header of each page gives where Erläuterung and
Betrag start; a line that starts left of Erläuterung starts a booking (or, if it is no date line,
ends the table of that page: page footer); every word right of the start of Betrag must be an
amount. Anything that does not fit raises StatementError with page and line - never a guess."""
from __future__ import annotations

import dataclasses
import datetime
import re

from ...core.errors import MoneyParseError
from ...core.money import Money
from ..german_date import GermanDate
from ..iban import Iban
from .pdf_document import PdfDocument
from .pdf_line import PdfLine
from .statement import Statement
from .statement_balance import StatementBalance
from .statement_booking import StatementBooking
from .statement_error import StatementError


@dataclasses.dataclass
class _Block:
    """a booking block while it is being collected"""
    first: PdfLine
    text: str                                   # first line left of the amount column
    lines: list[PdfLine] = dataclasses.field(default_factory=list)       # all printed lines
    purpose: list[str] = dataclasses.field(default_factory=list)
    amounts: list[str] = dataclasses.field(default_factory=list)


class StatementParser:
    LAYOUT = ""
    KIND = "giro"
    KIND_IS_CERTAIN = False   # a monthly 'Kontoauszug' looks the same for every kind of account
    HEADER_WORDS: tuple[str, ...] = ()          # the column header, word by word
    TITLE: re.Pattern = re.compile("(?!)")     # on every page; groups per subclass
    AMOUNT: re.Pattern = re.compile("(?!)")    # the printed amount format of the layout
    DATE = r"\d{2}\.\d{2}\.\d{4}"
    MARGIN = 60.0          # words ending left of this are fold and punch marks, not text
    COLUMN_SLACK = 10.0    # a purpose line starts at most this far left of 'Erläuterung'
    ACCOUNT = re.compile(r"onto-Nr\.\s*(\d+),\s*([A-Z]{2}\d{2}(?: ?[0-9A-Z]{1,4})+)")
    CREDITOR = re.compile(r"Gläubiger-ID:\s*([A-Z]{2}\d{2}[A-Z0-9]+)")
    CARD_PAYMENT = "Kartenzahlung"

    # --- detection -----------------------------------------------------------------------
    @classmethod
    def matches(cls, document: PdfDocument) -> bool:
        """title and column header of this layout on the first page"""
        lines = [cls._clean(line) for line in document.pages[0]] if document.pages else []
        texts = [line.text for line in lines if line]
        return (any(cls.TITLE.search(t) for t in texts)
                and any(tuple(w.text for w in line.words) == cls.HEADER_WORDS for line in lines if line))

    # --- parsing -------------------------------------------------------------------------
    def parse(self, document: PdfDocument) -> Statement:
        self.name = document.name
        title = self._title(document)
        account_number, iban = self._account(document)
        opening, closing, blocks = self._walk(document, title)
        opening, closing = self._complete_balances(title, opening, closing, blocks)
        bookings = tuple(self._booking(n, block) for n, block in enumerate(blocks, start=1))
        start, end = self._period(title, opening, closing)
        return Statement(layout=self.LAYOUT, kind=self.KIND, kind_is_certain=self.KIND_IS_CERTAIN,
                         account_number=account_number, iban=iban,
                         year=title["year"], number=title.get("number"), period_start=start, period_end=end,
                         opening=opening, closing=closing, bookings=bookings)

    # --- hooks of the layouts ------------------------------------------------------------
    def _title_fields(self, match: re.Match) -> dict:
        raise NotImplementedError

    def _date_line(self, text: str, where: str) -> tuple[datetime.date, str, str | None]:
        """(booking date, booking text, printed value date or None) of a booking's first line"""
        raise NotImplementedError

    def _balance(self, text: str, cents: int, where: str, title: dict,
                 opening: StatementBalance | None) -> tuple[str, StatementBalance]:
        """('opening'|'closing', balance) for a 'Kontostand am ...' line; StatementError if it fits neither"""
        raise NotImplementedError

    def _complete_balances(self, title: dict, opening, closing, blocks) -> tuple[StatementBalance, StatementBalance]:
        if opening is None:
            raise self._error("Anfangssaldo ('Kontostand am ..., Auszug Nr. ...') fehlt")
        if closing is None:
            raise self._error("Endsaldo ('Kontostand am ... um ... Uhr') fehlt")
        return opening, closing

    def _period(self, title: dict, opening: StatementBalance, closing: StatementBalance) -> tuple[datetime.date, datetime.date]:
        """the days the statement covers: after the opening balance up to the closing balance"""
        return opening.balance_date + datetime.timedelta(days=1), closing.balance_date

    # --- title and account ---------------------------------------------------------------
    def _title(self, document: PdfDocument) -> dict:
        found = None
        for line in document.lines():
            m = self.TITLE.search(line.text)
            if not m:
                continue
            fields = self._title_fields(m)
            if found is None:
                found = fields
            elif fields != found:
                raise self._error(f"Seite {line.page}: Titel {m.group(0)!r} passt nicht zu Seite 1")
        if found is None:
            raise self._error("kein Titel")
        return found

    def _account(self, document: PdfDocument) -> tuple[str, str]:
        for line in document.pages[0]:
            m = self.ACCOUNT.search(line.text)
            if m:
                number, iban = m.group(1).lstrip("0"), Iban.normalize(m.group(2))
                if Iban.german_account_number(iban) != number:
                    raise self._error(f"Kontonummer {number} passt nicht zur IBAN {iban} (oder IBAN ungültig)")
                return number, iban
        raise self._error("Kontonummer und IBAN ('Konto-Nr. ..., DE..') fehlen auf Seite 1")

    # --- the table -----------------------------------------------------------------------
    def _walk(self, document: PdfDocument, title: dict):
        opening = closing = None
        blocks: list[_Block] = []
        for page_lines in document.pages:
            lines = [c for c in (self._clean(line) for line in page_lines) if c]
            header = next((i for i, line in enumerate(lines)
                           if tuple(w.text for w in line.words) == self.HEADER_WORDS), None)
            if header is None:
                raise self._error(f"Seite {page_lines[0].page if page_lines else '?'}: Spaltenkopf "
                                  f"{' '.join(self.HEADER_WORDS)!r} fehlt, Endsaldo noch nicht erreicht")
            columns = {w.text: w for w in lines[header].words}
            text_x, amount_x = columns["Erläuterung"].x0, columns["Betrag"].x0
            for line in lines[header + 1:]:
                where = f"Seite {line.page}, Zeile {line.text!r}"
                text_line = line.left_of(amount_x)
                text = text_line.text if text_line else ""
                starts_booking = line.x0 < text_x - self.COLUMN_SLACK
                if starts_booking and not re.match(self.DATE, text):
                    break                          # page footer: the table of this page ends
                amounts = [w.text for w in line.right_of(amount_x)]
                for amount in amounts:
                    if not self.AMOUNT.match(amount):
                        raise self._error(f"{where}: {amount!r} in der Betragsspalte ist kein Betrag dieses Layouts")
                if starts_booking:
                    if opening is None:
                        raise self._error(f"{where}: Buchung vor dem Anfangssaldo")
                    blocks.append(_Block(first=line, text=text))
                elif text.startswith("Kontostand am"):
                    role, balance = self._balance(text, self._single_amount(amounts, where), where, title, opening)
                    if role == "closing":
                        return opening, balance, blocks
                    if opening is not None or blocks:
                        raise self._error(f"{where}: zweiter Anfangssaldo")
                    opening = balance
                    continue
                elif not blocks:
                    raise self._error(f"{where}: Text ohne Buchung davor")
                else:
                    blocks[-1].purpose.append(text)
                blocks[-1].lines.append(line)
                blocks[-1].amounts.extend(amounts)
        return opening, closing, blocks

    def _booking(self, number: int, block: _Block) -> StatementBooking:
        where = f"Seite {block.first.page}, Buchung {number} ({block.first.text!r})"
        booking_date, booking_text, value_text = self._date_line(block.text, where)
        cents = self._single_amount(block.amounts, where)
        value_date, value_raw = GermanDate.parse_lenient(value_text) if value_text else (booking_date, None)
        creditor = self.CREDITOR.search(" ".join(block.purpose))
        counterparty = None
        if booking_text == self.CARD_PAYMENT and block.purpose and "//" in block.purpose[0]:
            counterparty = block.purpose[0].split("//", 1)[0].strip() or None
        return StatementBooking(number=number, page=block.first.page, booking_date=booking_date, amount_cents=cents,
                                booking_text=booking_text, purpose_lines=tuple(block.purpose),
                                raw="\n".join(line.text for line in block.lines), value_date=value_date,
                                value_date_raw=value_raw, counterparty_name=counterparty,
                                creditor_id=creditor.group(1) if creditor else None)

    def _single_amount(self, amounts: list[str], where: str) -> int:
        if len(amounts) != 1:
            raise self._error(f"{where}: {len(amounts)} Beträge statt genau einem ({', '.join(amounts) or '-'})")
        try:
            return Money.parse_cents(amounts[0])
        except MoneyParseError as e:
            raise self._error(f"{where}: {e}") from None

    def _date(self, text: str, where: str) -> datetime.date:
        return GermanDate.parse(text, where)

    @classmethod
    def _clean(cls, line: PdfLine) -> PdfLine | None:
        """the line without the marks in the left margin (None if nothing else is on it)"""
        words = tuple(w for w in line.words if w.x1 > cls.MARGIN)
        return PdfLine(line.page, line.top, words) if words else None

    def _error(self, text: str) -> StatementError:
        return StatementError(f"{self.name}: {text} - Kontoauszug nicht importiert")
