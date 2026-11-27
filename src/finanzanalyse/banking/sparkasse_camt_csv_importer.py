"""Sparkasse 'CSV-CAMT' export: 17 columns, the current online banking adds 'Kategorie' (18)."""
from .sparkasse_csv_importer import SparkasseCsvImporter


class SparkasseCamtCsvImporter(SparkasseCsvImporter):
    FORMAT = "sparkasse_camt_csv"
    CONTENT_RANK = 30
    LABEL = "Sparkasse CSV-CAMT (17/18 Spalten)"
    _BASE = ("Auftragskonto", "Buchungstag", "Valutadatum", "Buchungstext", "Verwendungszweck",
             "Glaeubiger ID", "Mandatsreferenz", "Kundenreferenz (End-to-End)", "Sammlerreferenz",
             "Lastschrift Ursprungsbetrag", "Auslagenersatz Ruecklastschrift",
             "Beguenstigter/Zahlungspflichtiger", "Kontonummer/IBAN", "BIC (SWIFT-Code)", "Betrag",
             "Waehrung", "Info")
    HEADERS = (_BASE, _BASE + ("Kategorie",))
