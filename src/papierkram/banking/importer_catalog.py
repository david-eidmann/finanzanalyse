"""All importers and the format detection. A file matches exactly one importer or is refused
with a clear message - the format is never guessed."""
from __future__ import annotations

from pathlib import Path

from .bank_file_error import BankFileError
from .bank_file_importer import BankFileImporter
from .consorsbank_csv_importer import ConsorsbankCsvImporter
from .pdf.sparkasse_pdf_importer import SparkassePdfImporter
from .sparkasse_camt_csv_importer import SparkasseCamtCsvImporter
from .sparkasse_short_csv_importer import SparkasseShortCsvImporter


class ImporterCatalog:
    IMPORTERS: tuple[type[BankFileImporter], ...] = (
        SparkasseCamtCsvImporter, SparkasseShortCsvImporter, ConsorsbankCsvImporter,
        SparkassePdfImporter)
    # the old Sparkasse 'CSV-MT940' export: account number and bank code instead of IBAN/BIC
    SPARKASSE_LEGACY_HEADER = ("Auftragskonto", "Buchungstag", "Valutadatum", "Buchungstext", "Verwendungszweck",
                               "Beguenstigter/Zahlungspflichtiger", "Kontonummer", "BLZ", "Betrag", "Waehrung", "Info")

    def detect(self, path: Path) -> BankFileImporter:
        with open(path, "rb") as f:
            head = f.read(BankFileImporter.SNIFF_BYTES)
        first_line = head.split(b"\n", 1)[0].rstrip(b"\r").decode("cp1252", errors="replace")
        if self._fields(first_line) == self.SPARKASSE_LEGACY_HEADER:
            raise BankFileError(
                f"{path.name}: altes Sparkasse-Format mit 11 Spalten (Kontonummer/BLZ statt IBAN, ohne "
                "Gläubiger-ID und Mandatsreferenz) - Gunnar, bitte im Online-Banking als 'CSV-CAMT' exportieren")
        hits = [cls for cls in self.IMPORTERS if cls.sniff(head)]
        if len(hits) > 1:
            raise BankFileError(f"{path.name}: passt zu mehreren Formaten ({', '.join(c.LABEL for c in hits)})")
        if not hits:
            raise BankFileError(f"{path.name}: unbekanntes Dateiformat - unterstützt: "
                                f"{', '.join(c.LABEL for c in self.IMPORTERS)} (siehe docs/banking.md)")
        return hits[0]()

    @staticmethod
    def _fields(line: str) -> tuple[str, ...]:
        try:
            return tuple(BankFileImporter.split_fields(line))
        except Exception:  # csv.Error on garbled bytes: then it is no legacy header either
            return ()

    def by_format(self, format_id: str) -> type[BankFileImporter] | None:
        return next((cls for cls in self.IMPORTERS if cls.FORMAT == format_id), None)

    def content_rank(self, format_id: str) -> int:
        """0 for a format this version does not know (it never wins over a known one)"""
        cls = self.by_format(format_id)
        return cls.CONTENT_RANK if cls else 0
