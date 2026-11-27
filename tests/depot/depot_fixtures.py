"""An invented 'Depotübersicht Kompakt' export (invented securities and numbers)."""
from finanzanalyse.depot.depot_export_parser import DepotExportParser

POSITION_HEADER = ";".join(DepotExportParser.POSITION_HEADER)

# name, wkn, kind, qty, cost price, cost value, price, price time, venue, value, today, gain
ROWS = [
    ("MUSTER AG ST", "100001", "Aktie", "10,00", "50,00", "500,00", "60,00", "20.01.2030 21:00:00", "Tradegate",
     "600,00", "5,00", "100,00"),
    ("BEISPIEL WELT ETF", "A0TEST", "ETF", "2,5", "100,123456", "250,31", "110,125", "20.01.2030 21:00:01",
     "Tradegate", "275,31", "-1,10", "25,00"),
    ("DEMO GOLD ZERT", "ZZ0001", "Zertifikat", "3,00", "90,50", "271,50", "88,00", "20.01.2030 20:59:00",
     "Baader Trading", "264,00", "0,00", "-7,50"),
]


def export_text(rows=ROWS, depot="123456789", view="Kompakt", exported="20.01.2030, 22:30:00", total="1.139,31",
                preamble="Depot;Inhaber;Portfolio Ansicht;Exportdatum", position_header=POSITION_HEADER) -> str:
    lines = [preamble, f"{depot};Erika Muster;{view};{exported}", "", "Gesamtdepot",
             "Gesamtdepotwert (EUR);Entwicklung seit Kauf (EUR);Entwicklung seit Kauf (%);"
             "Entwicklung Heute (EUR);Entwicklung Heute (%)",
             f"{total};117,50;11,50;3,90;0,34", "Positionen", position_header]
    for n, w, k, q, cp, cv, p, t, v, val, today, gain in rows:
        lines.append(";".join([n, w, k, q, cp, "EUR", cv, "EUR", p, "EUR", t, v, val, "EUR", today, "EUR", "0,10",
                               gain, "EUR", "1,00"]))
    return "\r\n".join(lines) + "\r\n"


def write_export(path, **kwargs):
    path.write_bytes(b"\xef\xbb\xbf" + export_text(**kwargs).encode("utf-8"))
    return path
