"""Reads the Consorsbank export 'Depotübersicht Kompakt' (UTF-8 with BOM, ';', German numbers).

The view is taken from the preamble; any view other than the known ones is rejected, the
column layout is verified against the expected header - nothing is guessed."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from pathlib import Path

from ..core.errors import MoneyParseError
from ..core.money import Money
from .depot_errors import DepotFormatError
from .depot_export import DepotExport
from .depot_position import DepotPosition
from .german_decimal import GermanDecimal


class DepotExportParser:
    FORMAT_ID = "consorsbank_depot_kompakt"
    PREAMBLE_HEADER = ["Depot", "Inhaber", "Portfolio Ansicht", "Exportdatum"]
    KNOWN_VIEWS = ("Kompakt",)
    TOTAL_HEADER = ["Gesamtdepotwert (EUR)", "Entwicklung seit Kauf (EUR)", "Entwicklung seit Kauf (%)",
                    "Entwicklung Heute (EUR)", "Entwicklung Heute (%)"]
    POSITION_HEADER = [
        "Name", "WKN", "Gattung", "Stück/Nominal", "Einstandskurs inkl. NK",
        "Einstandskurs inkl. NK Währung/Prozent", "Einstandswert", "Einstandswert Währung", "Kurs",
        "Kurs Währung/Prozent", "Datum/Uhrzeit", "Handelsplatz", "Gesamtwert", "Gesamtwert Währung",
        "Entwicklung absolut (Heute)", "Entwicklung absolut (Heute) Währung",
        "Entwicklung prozentual (Heute)", "Entwicklung absolut (Seit Kauf)",
        "Entwicklung absolut (Seit Kauf) Währung", "Entwicklung prozentual (Seit Kauf)"]
    CURRENCY_COLUMNS = (5, 7, 9, 13, 15, 18)

    def parse_file(self, path: Path | str) -> DepotExport:
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as e:
            raise DepotFormatError(f"{Path(path).name}: keine UTF-8-Datei ({e})") from e
        try:
            return self.parse_text(text)
        except DepotFormatError as e:
            raise DepotFormatError(f"{Path(path).name}: {e}") from e

    def parse_text(self, text: str) -> DepotExport:
        rows = csv.reader(io.StringIO(text), delimiter=";")
        lines = iter([r for r in rows if any(c.strip() for c in r)])
        header = self._next(lines, "Kopfzeile")
        if [c.strip() for c in header] != self.PREAMBLE_HEADER:
            raise DepotFormatError(f"Kopfzeile {header!r} unbekannt, erwartet {';'.join(self.PREAMBLE_HEADER)} "
                                   "- ist das eine Depotübersicht von Consorsbank?")
        values = self._next(lines, "Depotzeile")
        if len(values) != 4:
            raise DepotFormatError(f"Depotzeile hat {len(values)} statt 4 Felder")
        number, owner, view, exported = (v.strip() for v in values)
        if view not in self.KNOWN_VIEWS:
            raise DepotFormatError(f"Portfolio-Ansicht {view!r} wird nicht unterstützt (bekannt: "
                                   f"{', '.join(self.KNOWN_VIEWS)}) - bitte die Ansicht 'Kompakt' exportieren")
        if not number.isdigit():
            raise DepotFormatError(f"Depotnummer {number!r} ist nicht numerisch")
        exported_at = self._timestamp(exported, "Exportdatum", "%d.%m.%Y, %H:%M:%S")

        self._expect(self._next(lines, "Abschnitt"), ["Gesamtdepot"], "Abschnitt 'Gesamtdepot'")
        self._expect(self._next(lines, "Gesamtdepot-Kopf"), self.TOTAL_HEADER, "Spalten von 'Gesamtdepot'")
        total = self._next(lines, "Gesamtdepot-Zeile")
        if len(total) != len(self.TOTAL_HEADER):
            raise DepotFormatError(f"Gesamtdepot-Zeile hat {len(total)} statt {len(self.TOTAL_HEADER)} Felder")
        self._expect(self._next(lines, "Abschnitt"), ["Positionen"], "Abschnitt 'Positionen'")
        self._expect(self._next(lines, "Positionen-Kopf"), self.POSITION_HEADER, "Spalten von 'Positionen'")
        positions = tuple(self._position(r, n) for n, r in enumerate(lines, 1))
        if not positions:
            raise DepotFormatError("keine Positionen in der Datei")
        wkns = [p.wkn for p in positions]
        if len(set(wkns)) != len(wkns):
            raise DepotFormatError(f"WKN mehrfach in den Positionen: {sorted(w for w in set(wkns) if wkns.count(w) > 1)}")
        return DepotExport(
            depot_number=number, owner=owner, view=view, exported_at=exported_at,
            total_value_cents=self._cents(total[0], "Gesamtdepotwert"),
            total_gain_cents=self._cents(total[1], "Entwicklung seit Kauf"),
            total_today_cents=self._cents(total[3], "Entwicklung Heute"),
            positions=positions)

    # ---------------------------------------------------------------------------------
    def _position(self, row: list[str], number: int) -> DepotPosition:
        where = f"Position {number}"
        if len(row) != len(self.POSITION_HEADER):
            raise DepotFormatError(f"{where}: {len(row)} statt {len(self.POSITION_HEADER)} Felder")
        f = [c.strip() for c in row]
        what = f"{where} ({f[1]})"
        for col in self.CURRENCY_COLUMNS:
            if f[col] != "EUR":
                raise DepotFormatError(f"{what}: Währung/Prozent {f[col]!r} in Spalte "
                                       f"'{self.POSITION_HEADER[col]}' - nur EUR wird unterstützt")
        quantity = GermanDecimal.parse(f[3], f"{what} Stück")
        if quantity <= 0:
            raise DepotFormatError(f"{what}: Stückzahl {f[3]!r} nicht positiv")
        return DepotPosition(
            name=re.sub(r"\s+", " ", f[0]), wkn=f[1], kind=f[2], quantity=quantity,
            cost_price=GermanDecimal.parse(f[4], f"{what} Einstandskurs"),
            cost_value_cents=self._cents(f[6], f"{what} Einstandswert"),
            price=GermanDecimal.parse(f[8], f"{what} Kurs"),
            price_at=self._timestamp(f[10], f"{what} Datum/Uhrzeit", "%d.%m.%Y %H:%M:%S"),
            venue=f[11],
            value_cents=self._cents(f[12], f"{what} Gesamtwert"),
            today_change_cents=self._cents(f[14], f"{what} Entwicklung heute"),
            gain_cents=self._cents(f[17], f"{what} Entwicklung seit Kauf"))

    @staticmethod
    def _next(lines, what: str) -> list[str]:
        try:
            return next(lines)
        except StopIteration:
            raise DepotFormatError(f"Datei endet vor {what}") from None

    @staticmethod
    def _expect(row: list[str], expected: list[str], what: str) -> None:
        cells = [c.strip() for c in row]
        while len(cells) > len(expected) and not cells[-1]:
            cells.pop()
        if cells != expected:
            raise DepotFormatError(f"{what}: gefunden {cells!r}, erwartet {expected!r}")

    @staticmethod
    def _cents(text: str, what: str) -> int:
        try:
            return Money.parse_cents(text)
        except MoneyParseError as e:
            raise DepotFormatError(f"{what}: {e}") from e

    @staticmethod
    def _timestamp(text: str, what: str, fmt: str) -> str:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            raise DepotFormatError(f"{what} {text!r}: kein Zeitstempel im Format {fmt}") from None
