"""Invented statements in the real layouts (positions as in the Sparkasse PDFs, all names,
numbers and amounts made up), written as PDF by StatementPdfWriter."""
from __future__ import annotations

from pathlib import Path

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from finanzanalyse.banking.iban import Iban

BLZ = "12345678"
GIRO = Iban.from_german(BLZ, "4711")
LOAN = Iban.from_german(BLZ, "990011")
AMOUNT_X = 530.0
FOOTER = [(69.4, 782.0, "Sparkasse Musterstadt Vorstand: Erika Beispiel Telefon 0 12 34"),
          (476.0, 782.0, "DE 111 222 333"), (69.4, 790.0, "Musterweg 1 12345 Musterstadt")]


def spaced(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


class InventedStatement:
    ROW = 12.0
    LAST_ROW = 740.0

    def __init__(self, title: str, account_line: str, header: list[tuple[float, str]], text_x: float,
                 top_lines: tuple[str, ...] = ()):
        self.title, self.account_line, self.header, self.text_x = title, account_line, header, text_x
        self.top_lines = top_lines
        self.rows: list[tuple[list[tuple[float, str]], str | None]] = []
        self.after: list[str] = ["Der Kontostand kann Beträge mit späterer Wertstellung enthalten.", "Anzahl Anlagen 1"]
        self.margin_mark_on_row: int | None = None

    # --- the three layouts ---------------------------------------------------------------
    @classmethod
    def giro_a(cls, number: int, year: int, iban: str = GIRO) -> "InventedStatement":
        return cls(f"Kontoauszug {number}/{year} Seite {{page}} von {{pages}}",
                   f"Konto-Nr. {Iban.german_account_number(iban)}, {spaced(iban)}",
                   [(71.2, "Datum"), (118.4, "Wert"), (165.6, "Erläuterung"), (517.1, "Betrag"), (553.0, "EUR")], 165.3)

    @classmethod
    def giro_b(cls, number: int, year: int, iban: str = GIRO, duplicate: bool = False) -> "InventedStatement":
        copy = " (Zweitschrift)" if duplicate else ""
        return cls(f"Kontoauszug {number}/{year}{copy} Seite {{page}} von {{pages}}",
                   f"Konto-Nr. {Iban.german_account_number(iban)}, {spaced(iban)}",
                   [(70.9, "Datum"), (123.1, "Erläuterung"), (517.4, "Betrag"), (553.0, "EUR")], 123.1)

    @classmethod
    def loan(cls, start: str, end: str, iban: str = LOAN) -> "InventedStatement":
        statement = cls(f"Jahreskontoauszug für den Zeitraum {start} - {end} Seite {{page}} von {{pages}}",
                        f"Konto-Nr. {Iban.german_account_number(iban)}, {spaced(iban)}",
                        [(70.9, "Datum"), (123.1, "Erläuterung"), (517.4, "Betrag"), (553.0, "EUR")], 123.1,
                        top_lines=("Tilgungsform: Annuitätendarlehen Bewilligtes Darlehen EUR: 50.000,00",
                                   "Sollzinssatz: 1,000 v.H. fest"))
        statement.after = [f"Belastungskonto: {GIRO}"]
        return statement

    # --- rows ----------------------------------------------------------------------------
    def opening(self, day: str, amount: str, previous: int) -> "InventedStatement":
        return self.text_row(f"Kontostand am {day}, Auszug Nr. {previous}", amount)

    def closing(self, day: str, amount: str, time: str = "20:04") -> "InventedStatement":
        return self.text_row(f"Kontostand am {day} um {time} Uhr", amount)

    def text_row(self, text: str, amount: str | None = None) -> "InventedStatement":
        self.rows.append(([(self.text_x, text)], amount))
        return self

    def booking_a(self, day: str, value: str, text: str, amount: str, *purpose: str) -> "InventedStatement":
        self.rows.append(([(71.9, day), (119.1, value), (165.3, text)], amount))
        for line in purpose:
            self.rows.append(([(165.5, line)], None))
        return self

    def booking_b(self, day: str, text: str, amount: str, *purpose: str, value: str | None = None) -> "InventedStatement":
        first = f"{day}{text}" + (f" / Wert: {value}" if value else "")
        self.rows.append(([(69.9, first)], amount))
        for line in purpose:
            self.rows.append(([(123.3, line)], None))
        return self

    # --- output --------------------------------------------------------------------------
    def pages(self) -> list[list[tuple[float, float, str]]]:
        chunks: list[list[tuple[float, float, str]]] = []
        top = None
        for n, (cells, amount) in enumerate(self.rows):
            if top is None or top > self.LAST_ROW:
                chunks.append([])
                top = self._header_top(len(chunks)) + 14.9
            chunks[-1].extend((x, top, text) for x, text in cells)
            if amount is not None:
                chunks[-1].append((AMOUNT_X, top + 1.2, amount))
            if n == self.margin_mark_on_row:
                chunks[-1].append((18.4, top - 0.5, "."))
            top += self.ROW
        for text in self.after:
            chunks[-1].append((69.4, top + 4, text))
            top += self.ROW
        pages = []
        for number, rows in enumerate(chunks, start=1):
            head = self._title_top(number)
            items = [(68.0, head, self.title.format(page=number, pages=len(chunks))),
                     (68.0, head + 12.3, self.account_line)]
            if number == 1:
                items += [(68.6, 160.0, "Herrn"), (68.6, 171.0, "Max Mustermann"), (425.0, 272.5, "1. März 2030")]
                items += [(70.9, head + 24.6 + 12.0 * i, line) for i, line in enumerate(self.top_lines)]
            items += [(x, self._header_top(number), word) for x, word in self.header]
            pages.append(items + rows + FOOTER)
        return pages

    @staticmethod
    def _title_top(page: int) -> float:
        return 286.6 if page == 1 else 93.8

    def _header_top(self, page: int) -> float:
        return self._title_top(page) + 34.7 + (12.0 * len(self.top_lines) if page == 1 else 0.0)

    def write(self, path: Path) -> Path:
        return StatementPdfWriter().write(path, self.pages())
