"""A small invented archive for the data routes: a strom invoice with a scanned version (an overdue frist on the
version), a plants invoice from a mail, a letter of an employer with a to-do and a <script> transcript, a done
deadline, an undated document without sender, a PNG and a .txt original. Served by a real server (UiCase)."""
import datetime as dt
import json
from urllib.parse import quote

from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.archive.reference import Reference
from ui.ui_case import TODAY, UiCase

SCRIPT_TEXT = "Bitte das Formular <script>alert(1)</script> und <img src=x onerror=alert(2)> zurückschicken."


class DataCase(UiCase):
    def build(self):
        self.strom = self.put(
            b"%PDF strom original", slug="strom", name="Strom.pdf", datum=dt.date(2026, 11, 14),
            eingang=dt.date(2026, 11, 20), absender="Beispielwerke GmbH", titel="Jahresabrechnung Strom 2026",
            zusammenfassung="Nachzahlung", tags=("rechnung",), akten=("haus/strom",), betrag_cent=12345,
            faellig=dt.date(2026, 12, 1), seiten=2,
            referenzen=(Reference("Kundennummer", "K-000123"),),
            herkunft=(Provenance(Provenance.INBOX, pfad="Scan_0001.pdf"),),
            text="<!-- Seite 1 -->\n\n# Jahresabrechnung\n\nZählerstand 4711 kWh\n\n| A | B |\n|---|---|\n| 1 | 2 |")
        self.strom_scan = self.put(
            b"%PDF strom scan", slug="strom-scan", name="Scan_0002.pdf", datum=dt.date(2026, 11, 14),
            eingang=dt.date(2026, 11, 21), absender="Beispielwerke GmbH", titel="Jahresabrechnung Strom 2026",
            tags=("ausstehend",), frist=dt.date(2026, 11, 25), frist_text="Widerspruch",
            fassung_von=self.strom.sha256, text="Jahresabrechnung Kopie mit Eingangsstempel Zählerstand")
        self.plants = self.put(
            b"%PDF pflanzen", slug="pflanzen", name="Pflanzen.pdf", datum=dt.date(2025, 3, 10),
            eingang=dt.date(2025, 3, 12), absender="Gärtnerbedarf Muster KG", titel="Rechnung Pflanzen",
            tags=("pflanzen", "rechnung"), betrag_cent=4999,
            herkunft=(Provenance.mail(datum=dt.date(2025, 3, 11), absender="shop@gaertnerbedarf.example",
                                      betreff="Ihre Rechnung", anhang="Rechnung.pdf", message_id="m1@example"),),
            text="Rechnung Pflanzen Topf Erde")
        self.letter = self.put(
            b"%PDF firma", slug="firma", name="Brief.pdf", datum=dt.date(2024, 7, 1), eingang=dt.date(2024, 7, 2),
            absender="Erfundene Firma AG", titel="Formular", tags=("firma",), handlungsbedarf="Formular zurückschicken",
            herkunft=(Provenance(Provenance.FILE, pfad="C:/Ablage/Brief.pdf"),), text=SCRIPT_TEXT)
        self.done = self.put(
            b"%PDF erledigt", slug="erledigt", name="Erledigt.pdf", datum=dt.date(2026, 9, 15),
            eingang=dt.date(2026, 9, 16), absender="Beispielwerke GmbH.", titel="Mahnung", tags=("mahnung", "erledigt"),
            frist=dt.date(2026, 10, 1), text="Mahnung erledigt")
        self.undated = self.put(b"erfundener Text ohne Datum", slug="notiz", name="Notiz.txt", eingang=TODAY,
                                text="Notiz ohne Absender")
        self.image = self.put(b"\x89PNG erfunden", slug="foto", name="Foto.png", eingang=dt.date(2026, 1, 5),
                              datum=dt.date(2026, 1, 4), absender="Beispiel Versicherung AG", titel="Foto Schaden",
                              tags=("versicherung",), text="Foto eines Schadens")
        self.index().refresh()
        self.papers = [self.strom, self.plants, self.letter, self.done, self.undated, self.image]

    def get(self, path: str, **params):
        """(status, parsed JSON) of a GET with params (lists repeat the parameter)"""
        pairs = []
        for name, value in params.items():
            for v in value if isinstance(value, list) else [value]:
                pairs.append(f"{name}={quote(str(v), safe='')}")
        if pairs:
            path += "?" + "&".join(pairs)
        status, headers, body = self.request(path)
        self.last_headers = headers
        return status, json.loads(body.decode("utf-8"))

    def ids(self, data) -> list[str]:
        return [t["id"] for t in data["treffer"]]
