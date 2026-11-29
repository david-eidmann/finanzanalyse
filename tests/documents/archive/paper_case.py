"""Test base for paper lists (PaperFilter, PaperQuery, ArchiveStatistics): a small invented archive
with a version, origins of every kind, senders of one SenderKey in two spellings and deadlines in
every state. Invented data only."""
import datetime as dt

from documents.archive.archive_case import ArchiveCase
from documents.archive.test_tag_service import CATALOG, content
from finanzanalyse.documents.archive.provenance import Provenance

D = dt.date
TODAY = D(2026, 12, 10)


class PaperCase(ArchiveCase):
    def setUp(self):
        super().setUp()
        mail = Provenance.mail(datum=D(2026, 3, 2), absender="rechnung@beispielwerke.example", betreff="Ihre Rechnung",
                               anhang="rechnung.pdf", message_id="erfunden-1@beispielwerke.example")
        self.a = self.put(content(1), slug="strom", titel="Stromrechnung", absender="Beispielwerke GmbH",
                          datum=D(2026, 3, 1), eingang=D(2026, 3, 5), tags=("rechnung",), akten=("haus/strom",),
                          faellig=D(2026, 12, 1), betrag_cent=4250, seiten=2, herkunft=(mail,),
                          text="Rechnung über Strom für den Zeitraum Februar, Kundennummer K-000123.").sha256
        self.a2 = self.put(content(2), slug="strom-scan", titel="Stromrechnung", absender="Beispielwerke GmbH",
                           datum=D(2026, 3, 1), eingang=D(2026, 3, 6), tags=("Mahnung",), akten=("haus/zweit",),
                           handlungsbedarf="Zählerstand melden", fassung_von=self.a, seiten=2,
                           herkunft=(Provenance(Provenance.FILE, pfad="C:/erfunden/scan.pdf"),),
                           text="Rechnung über Strom, handschriftlich: Zählerstand notiert.").sha256
        self.b = self.put(content(3), slug="pflanzen", titel="Lieferschein Stauden", absender="Beispielwerke AG",
                          datum=D(2025, 6, 1), eingang=D(2025, 6, 5), tags=("pflanzen", "erledigt"),
                          frist=D(2025, 7, 1), frist_text="Reklamation", seiten=1,
                          text="Lieferung von Stauden und Gräsern.").sha256
        self.c = self.put(content(4), slug="bescheid", titel="Bescheid", absender="Finanzamt Beispielstadt",
                          eingang=D(2026, 11, 20), tags=("firma", "Sonstiges"), seiten=3,
                          herkunft=(Provenance(Provenance.INBOX, pfad="bescheid.pdf"),),
                          text="Bescheid über Rechnung und Gebühren, Strom nicht betroffen.").sha256
        self.d = self.put(content(5), slug="alt", titel="Alte Rechnung", datum=D(2024, 1, 10), eingang=D(2026, 11, 29),
                          faellig=D(2024, 2, 1), text="Eine alte Sache ohne Absender.").sha256
        self.e = self.put(content(6), slug="vertrag", titel="Vertrag", absender="Beispiel Versicherung",
                          datum=D(2026, 10, 1), eingang=D(2026, 10, 2), frist=D(2027, 1, 31),
                          frist_text="Kündigung", text="Vertrag [Anlage 2] mit Kündigungsfrist.").sha256
        self.index().refresh(quiet=True)
        self.catalog = CATALOG

    def name(self, sha: str) -> str:
        return {self.a: "a", self.a2: "a2", self.b: "b", self.c: "c", self.d: "d", self.e: "e"}[sha]

    def names(self, shas) -> list[str]:
        return [self.name(s) for s in shas]
