"""Sparkasse short CSV export with IBAN/BIC and 'Kategorie' but without the SEPA reference
columns (12 columns). Seen in an export from 2025; often created with a filter (only debits)."""
from .sparkasse_csv_importer import SparkasseCsvImporter


class SparkasseShortCsvImporter(SparkasseCsvImporter):
    FORMAT = "sparkasse_short_csv"
    CONTENT_RANK = 20   # fewer fields than CSV-CAMT: a CSV-CAMT row of the same booking wins
    LABEL = "Sparkasse CSV kurz (12 Spalten)"
    HEADERS = (("Auftragskonto", "Buchungstag", "Valutadatum", "Buchungstext", "Verwendungszweck",
                "Beguenstigter/Zahlungspflichtiger", "Kontonummer/IBAN", "BIC (SWIFT-Code)", "Betrag",
                "Waehrung", "Info", "Kategorie"),)
