"""An invented demo archive for the Unterlagen page - built through the real intake pipeline ('papierkram dokumente
intake' with the tests' FakeTranscriber, no network, no key), then linked, ticked off and filed with the real
commands. About 40 papers: several senders and years, tags, Akten, amounts, open / overdue / done deadlines, all
three provenance kinds (inbox drop, a folder file, a mail attachment), a linked version pair, a possible
duplicate pair, a three-page transcript with a table, a transcript with <script> and <img onerror>, PDF, PNG and
.txt originals, a classification (wichtigkeit, kategorie) on most papers - a few without one, one set by hand -, two
papers filed only locally (inbox lokal/: one with the PDF's text layer, one image without a transcript), and a few sources on the list 'nicht aufgenommen' (NOT_FILED: failed - one with a paid call - and
left out; written with the documents module's own NotFiledList). Invented names only.

Tests use DemoArchive(data_dir).build(); by hand (only ever into a fresh temporary folder):

    python tests/ui/demo_archive.py <empty temp folder>
"""
from __future__ import annotations

import datetime as dt
import io
import json
import struct
import sys
import zlib
from pathlib import Path
from unittest import mock

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/ for 'support' and 'documents'

from papierkram.cli.main import Cli
from papierkram.cli.output import Output
from papierkram.core.data_dir import DataDir
from papierkram.core.file_hash import FileHash
from papierkram.db.database import Database
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.classification.classification import Classification
from papierkram.documents.intake.retrying_transcriber import RetryingTranscriber
from papierkram.documents.localtext.part_markers import PartMarkers
from papierkram.documents.notfiled.not_filed_entry import NotFiledEntry
from papierkram.documents.notfiled.not_filed_list import NotFiledList
from papierkram.documents.notfiled.not_filed_reason import NotFiledReason
from papierkram.documents.notfiled.paid_failures import PaidFailures
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage
from documents.localtext.office_package_builder import OfficePackageBuilder
from support.fake_keyring import FakeKeyring
from support.fake_transcriber import FakeTranscriber

D = dt.date
XSS_TEXT = ("<!-- Seite 1 -->\n\n# Rückfrage zum Formular\n\nBitte senden Sie das Formular zurück. "
            "<script>alert('xss')</script>\n\n<img src=x onerror=alert(2)>\n\nMit freundlichen Grüßen\n")
LONG_TEXT = ("<!-- Seite 1 -->\n\n# Jahresabrechnung Strom 2026\n\nBeispielwerke GmbH · Musterweg 7 · 12345 Musterstadt\n\n"
             "Kundennummer: K-000123\n\n<!-- Seite 2 -->\n\n## Verbrauch\n\n| Zeitraum | kWh | Betrag |\n|---|---|---|\n"
             "| 01.01.-30.06. | 1.204 | 402,10 EUR |\n| 01.07.-31.12. | 1.311 | 433,75 EUR |\n\n- Grundpreis enthalten\n"
             "- Abschläge verrechnet\n\n<!-- Seite 3 -->\n\nNachzahlung: 123,45 EUR, fällig am 15.12.2026.\n")
INVOICE = ("<!-- Seite 1 -->\n\nBeispielfunk GmbH · Postfach 10 20 30 · 40210 Musterstadt\n\nRechnung\n"
           "Rechnungsnummer: F-2026-0815\nRechnungsdatum: 03.10.2026\nKundennummer: 5550001234\n"
           "Leistungszeitraum: 01.09.2026 - 30.09.2026\n\n| Position | Betrag |\n|---|---|\n"
           "| Tarif Beispiel Flat M | 39,99 EUR |\n\nGesamtbetrag: 39,99 EUR\nDer Betrag wird am 15. des Monats von "
           "Ihrem Konto abgebucht. Bei Fragen erreichen Sie unseren Kundenservice werktags von 8 bis 20 Uhr. "
           "Ihre Rechnung finden Sie auch online im Kundenportal. Beispielfunk GmbH, Sitz Musterstadt.\n")


def pdf_bytes(label: str) -> bytes:
    """a small valid one-page PDF showing label (no long text layer: no text-identical shortcut)"""
    text = label.encode("cp1252", "replace").replace(b"(", b"[").replace(b")", b"]")
    stream = b"BT /F1 28 Tf 60 760 Td (" + text + b") Tj ET 0.2 0.4 0.8 rg 60 600 300 80 re f"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


SHEET_NAME = "Haushalt"
SHEET_TEXT = (PartMarkers.sheet(1, SHEET_NAME) + "\n\n| Gerät | Anzahl | Preis |\n|---|---|---|\n"
              "| Erfundener Wasserkocher | 1 | 29.9 |\n| Erfundener Toaster | 2 | 19.5 |\n")
HTML_BYTES = ("<html><head><title>Erfundene Bestätigung</title></head><body><h1>Erfundene Versicherung AG</h1>"
              + "<p>Wir bestätigen die erfundene Änderung Ihres Vertrags zum 01.01.2027. Der neue Beitrag beträgt "
                "12,34 Euro im Monat. Bitte prüfen Sie die Angaben.</p>" * 3 +
              "<script>alert('xss')</script></body></html>").encode("utf-8")
HTML_TEXT = "# Erfundene Versicherung AG\n\nWir bestätigen die erfundene Änderung Ihres Vertrags zum 01.01.2027.\n"


def xlsx_bytes(directory: Path) -> bytes:
    """a one-sheet workbook (inline strings) built with the localtext tests' package builder"""
    rows = [("Gerät", "Anzahl", "Preis"), ("Erfundener Wasserkocher", "1", "29.9"), ("Erfundener Toaster", "2", "19.5")]
    cell = lambda r, c, v: f'<c r="{chr(65 + c)}{r}" t="inlineStr"><is><t>{v}</t></is></c>'
    data = "".join(f'<row r="{r}">' + "".join(cell(r, c, v) for c, v in enumerate(row)) + "</row>"
                   for r, row in enumerate(rows, 1))
    styles = '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>'
    directory.mkdir(parents=True, exist_ok=True)
    return OfficePackageBuilder.xlsx(directory / "build.xlsx", [(SHEET_NAME, data)], [], styles).read_bytes()


def png_bytes(width: int = 160, height: int = 90) -> bytes:
    """a small valid PNG: a blue-green gradient"""
    rows = b"".join(b"\x00" + bytes(v for x in range(width) for v in (20, 80 + x % 120, 160 + y % 90))
                    for y in range(height))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class DemoArchive:
    SENDERS = ("Beispielwerke GmbH", "Musterwasser AG", "Beispiel Versicherung AG", "Finanzamt Musterstadt",
               "Gärtnerbedarf Muster KG", "Erfundene Firma AG", "Beispielfunk GmbH", "Hausverwaltung Beispiel",
               "Autohaus Muster")
    TAGS = (("rechnung",), ("versicherung", "kfz"), ("steuer",), ("pflanzen", "rechnung"), ("firma", "lohn"),
            ("vertrag",), ("haus", "nebenkosten"), ("rechnung", "mahnung"))

    def __init__(self, data_dir: Path | str, today: dt.date | None = None):
        self.data = Path(data_dir)
        self.today = today or dt.date.today()
        self.work = self.data.parent / (self.data.name + "_quellen")
        self.results: dict[str, object] = {}     # id -> canned transcription
        self.ids: dict[str, str] = {}          # name -> id of the stored document
        self.local_files: list[Path] = []      # filed with --lokal (never sent)
        self.out = io.StringIO()

    # --- the run ----------------------------------------------------------------------------------------
    def build(self) -> "DemoArchive":
        if self.data.exists() and any(self.data.iterdir()):
            raise ValueError(f"{self.data} is not empty - the demo archive goes only into a fresh folder")
        self.cli("init")
        akten = self.data.parent / (self.data.name + "_akten")
        akten.mkdir(parents=True, exist_ok=True)
        settings = DataDir(self.data).settings_path
        settings.write_bytes(settings.read_bytes() + f'\n[akten]\nverzeichnis = "{akten.as_posix()}"\n'.encode())
        self.cli("akten", "new", "haus/beispiel_strom")
        self.cli("akten", "new", "versicherung/beispiel_kfz")
        drops, folder_files, mail_file = self.files()
        fake = FakeTranscriber(self.results, default=None)     # every file has its result (by id)
        with mock.patch.object(TranscriberFactory, "create", return_value=fake), \
                mock.patch.object(RetryingTranscriber, "wait", return_value=None):
            self.cli("dokumente", "intake")
            self.cli("dokumente", "intake", *map(str, folder_files))
            self.cli("dokumente", "intake", str(mail_file))
        self.cli("dokumente", "intake", "--lokal", *map(str, self.local_files))
        self.cli("dokumente", "dubletten", "verknuepfen", self.ids["strom_2026"][:8], self.ids["strom_2026_scan"][:8])
        for name in ("mahnung_2025", "steuer_2025"):
            self.cli("dokumente", "tag", "add", self.ids[name][:8], "erledigt")
        self.cli("dokumente", "tag", "add", self.ids["wasser_2025"][:8], "bezahlt")
        for name in ("strom_2026", "strom_2025", "strom_2024"):
            self.cli("dokumente", "akte", self.ids[name][:8], "haus/beispiel_strom")
        for name in ("kfz_2026", "kfz_2025"):
            self.cli("dokumente", "akte", self.ids[name][:8], "versicherung/beispiel_kfz")
        self.cli("dokumente", "einstufung", self.ids["urkunde_lokal"][:8], "--wichtigkeit", "10",
                 "--kategorie", "familie/personenstand")
        self.not_filed()
        return self

    # --- the list 'nicht aufgenommen' --------------------------------------------------------------------
    NOT_FILED = ("Kontouebersicht.xlsx", "Vertrag_geschuetzt.pdf", "Jahresbericht_lang.pdf", "logo.png")
    LONG_SHA = "d" * 64

    def not_filed(self) -> None:
        """what a run would have left on the list: a type that is not transcribed and a left-out logo from the
        demo mail, a password-protected folder file, a file that failed after a paid call"""
        mail = lambda name: Provenance.mail(datum=D(2026, 11, 20), absender="Beispiel Versicherung AG "
                                            "<service@versicherung.example>", betreff="Ihre Beitragsrechnung 2027",
                                            anhang=name, message_id="demo-1@versicherung.example", mail_id=7)
        folder = self.work / "Ablage"
        entries = [
            NotFiledEntry.of(mail(self.NOT_FILED[0]), NotFiledReason.FILE_TYPE,
                             "Dateityp '.xlsx' wird nicht transkribiert", size_bytes=18_432),
            NotFiledEntry.of(Provenance(Provenance.FILE, pfad=str(folder / self.NOT_FILED[1])), NotFiledReason.PASSWORD,
                             "PDF mit Passwort geschützt - nicht gesendet", size_bytes=245_760),
            NotFiledEntry.of(Provenance(Provenance.FILE, pfad=str(folder / self.NOT_FILED[2])),
                             NotFiledReason.API_FAILURE, "Antwort an der Grenze der Ausgabe-Tokens abgeschnitten",
                             sha256=self.LONG_SHA, size_bytes=3_145_728),
            NotFiledEntry.of(mail(self.NOT_FILED[3]), NotFiledReason.IMAGE, "Bild unter der Mindestgröße",
                             size_bytes=4_096),
        ]
        with Database(DataDir(self.data).db_path) as db:
            PaidFailures(db).record(self.LONG_SHA, "abgeschnitten", "abgeschnitten", 64000,
                                    TranscriptionUsage("claude-sonnet-5-5", 52_000, 64_000), self.today)
            NotFiledList(db).record(entries, [], real_run=True, today=self.today)

    def cli(self, *argv: str) -> str:
        out, err = io.StringIO(), io.StringIO()
        code = Cli(Output(out, err), key_backend=FakeKeyring()).run(["--data-dir", str(self.data), *argv])
        self.out.write(out.getvalue() + err.getvalue())
        if code != 0:
            raise RuntimeError(f"papierkram {' '.join(argv)} -> {code}: {err.getvalue()[-500:]}")
        return out.getvalue()

    # --- the files ------------------------------------------------------------------------------------
    def files(self) -> tuple[list[Path], list[Path], Path]:
        inbox = DataDir(self.data).documents_inbox
        folder = self.work / "Ablage"
        drops, folder_files = [], []
        for spec in self.specs():
            name, file_name, content = spec["name"], spec["file"], spec.pop("content")
            local = spec.pop("lokal", False)
            target = (self.work / "lokal" if local else folder if spec.pop("folder", False) else inbox) / file_name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            if local:                   # filed by 'intake --lokal' without a call: no canned result
                self.ids[name] = FileHash.sha256(target)
                self.local_files.append(target)
                continue
            (folder_files if target.parent == folder else drops).append(target)
            self.ids[name] = FileHash.sha256(target)
            self.results[self.ids[name]] = FakeTranscriber.result(**spec["result"])
        mail_dir = self.data / "inbox" / "mail" / "7"
        mail_dir.mkdir(parents=True)
        mail_file = mail_dir / "Beitragsrechnung_2026.pdf"
        mail_file.write_bytes(pdf_bytes("Beitragsrechnung Kfz 2027"))
        self.ids["kfz_2026"] = FileHash.sha256(mail_file)
        (mail_dir / "Beitragsrechnung_2026.pdf.json").write_text(json.dumps({
            "date": "2026-11-20T10:00:00", "subject": "Ihre Beitragsrechnung 2027", "sha256": self.ids["kfz_2026"],
            "original_name": "Beitragsrechnung_2026.pdf", "message_id": "demo-1@versicherung.example",
            "from": "Beispiel Versicherung AG <service@versicherung.example>", "index_id": 7}), encoding="utf-8")
        self.results[self.ids["kfz_2026"]] = FakeTranscriber.result(
            text="<!-- Seite 1 -->\n\nBeitragsrechnung Kraftfahrtversicherung 2027\n\nBeitrag: 312,40 EUR\n",
            datum=D(2026, 11, 18), absender="Beispiel Versicherung AG", titel="Beitragsrechnung Kfz 2027",
            kurzname="kfz-beitrag-2027", zusammenfassung="Beitrag für 2027, Abbuchung im Januar.",
            tags=("versicherung", "kfz", "rechnung"), betrag_cent=31240, faellig=D(2027, 1, 2),
            referenzen=(("Versicherungsschein", "KV-4711"),), classification=Classification(7, "versicherung", "kfz"))
        return drops, folder_files, mail_file

    # invented classification (wichtigkeit, kategorie, unterkategorie) per paper; a name not here stays unclassified
    CLASSES = {"strom_2026": (7, "wohnen", "versorgung"), "strom_2026_scan": (7, "wohnen", "versorgung"),
               "strom_2025": (6, "wohnen", "versorgung"), "strom_2024": (4, "wohnen", "versorgung"),
               "wasser_2025": (6, "wohnen", "versorgung"), "wasser_2026": (6, "wohnen", "versorgung"),
               "kfz_2025": (7, "versicherung", "kfz"), "steuer_2025": (9, "steuer", "einkommensteuer"),
               "steuer_2026": (9, "steuer", "einkommensteuer"), "mahnung_2025": (6, "alltag", "telekom"),
               "funk_digital": (5, "alltag", "telekom"), "funk_scan": (5, "alltag", "telekom"),
               "foto": (7, "versicherung", "haus"), "notiz": (3, "wohnen", "versorgung"),
               "haushalt_xlsx": (3, "alltag", "kauf"), "bestaetigung_html": (7, "versicherung", "sonstiges"),
               "pflanzen_2026": (5, "gewerbe", "eingang")}
    TAG_CLASSES = ((4, "alltag", "kauf"), (7, "versicherung", "kfz"), (8, "steuer", "belege"), (5, "gewerbe", "eingang"),
                   (8, "arbeit", "gehalt"), (10, "arbeit", "vertrag"), (6, "wohnen", "abgaben"), (5, "alltag", "abo"))

    def specs(self) -> list[dict]:
        def doc(name, file, label, *, folder=False, lokal=False, content=None, **result):
            values = dict(text=f"<!-- Seite 1 -->\n\n{label}\n\nErfundener Inhalt für die Demo.\n", titel=label,
                          kurzname=name.replace("_", "-"), zusammenfassung=f"{label} (erfunden).", seiten=1,
                          referenzen=())
            if name in self.CLASSES:
                values["classification"] = Classification(*self.CLASSES[name])
            values.update(result)
            return {"name": name, "file": file, "folder": folder, "lokal": lokal, "result": values,
                    "content": content if content is not None else pdf_bytes(label)}
        specs = [
            doc("strom_2026", "Strom_2026.pdf", "Jahresabrechnung Strom 2026", text=LONG_TEXT, seiten=3,
                datum=D(2026, 11, 14), absender="Beispielwerke GmbH", tags=("rechnung", "haus"), betrag_cent=12345,
                faellig=D(2026, 12, 15), referenzen=(("Kundennummer", "K-000123"),)),
            doc("strom_2026_scan", "Scan_Strom_2026.pdf", "Jahresabrechnung Strom 2026 (Scan)", datum=D(2026, 11, 14),
                absender="Beispielwerke GmbH", tags=("rechnung", "ausstehend"), betrag_cent=12345,
                frist=D(2026, 11, 20), frist_text="Einspruch gegen den Zählerstand",
                text=LONG_TEXT.replace("Kundennummer", "EINGEGANGEN 18.11.2026\n\nKundennummer")),
            doc("strom_2025", "Strom_2025.pdf", "Jahresabrechnung Strom 2025", datum=D(2025, 11, 12),
                absender="Beispielwerke GmbH", tags=("rechnung", "haus"), betrag_cent=-2350),
            doc("strom_2024", "Strom_2024.pdf", "Jahresabrechnung Strom 2024", datum=D(2024, 11, 15),
                absender="Beispielwerke GmbH", tags=("rechnung", "haus"), betrag_cent=8790),
            doc("wasser_2025", "Wasser_2025.pdf", "Wasserabrechnung 2025", datum=D(2025, 2, 3),
                absender="Musterwasser AG", tags=("rechnung", "nebenkosten"), betrag_cent=21480, faellig=D(2025, 3, 1)),
            doc("wasser_2026", "Wasser_2026.pdf", "Wasserabrechnung 2026", datum=D(2026, 2, 4),
                absender="Musterwasser AG", tags=("rechnung", "nebenkosten"), betrag_cent=19920, faellig=D(2026, 11, 25)),
            doc("kfz_2025", "Kfz_2025.pdf", "Beitragsrechnung Kfz 2026", datum=D(2025, 11, 20),
                absender="Beispiel Versicherung AG", tags=("versicherung", "kfz"), betrag_cent=29870),
            doc("steuer_2025", "Steuerbescheid_2024.pdf", "Einkommensteuerbescheid 2024", datum=D(2025, 6, 30),
                absender="Finanzamt Musterstadt", tags=("steuer",), betrag_cent=-41200, frist=D(2025, 7, 31),
                frist_text="Einspruchsfrist"),
            doc("steuer_2026", "Steuerbescheid_2025.pdf", "Einkommensteuerbescheid 2025", datum=D(2026, 11, 10),
                absender="Finanzamt Musterstadt", tags=("steuer",), betrag_cent=-38900, frist=D(2026, 12, 10),
                frist_text="Einspruchsfrist", handlungsbedarf="Bescheid prüfen"),
            doc("mahnung_2025", "Mahnung.pdf", "Zahlungserinnerung", datum=D(2025, 9, 1), absender="Beispielfunk GmbH",
                tags=("rechnung", "mahnung"), betrag_cent=3999, faellig=D(2025, 9, 15)),
            doc("formular", "Formular.pdf", "Rückfrage zum Formular", text=XSS_TEXT, datum=D(2026, 10, 20),
                absender="Erfundene Firma AG", tags=("firma",), handlungsbedarf="Formular ausfüllen und zurückschicken"),
            doc("funk_digital", "Rechnung_F-2026-0815.pdf", "Mobilfunkrechnung September 2026", text=INVOICE,
                datum=D(2026, 10, 3), absender="Beispielfunk GmbH", tags=("rechnung",), betrag_cent=3999,
                referenzen=(("Rechnungsnummer", "F-2026-0815"),)),
            doc("funk_scan", "Scan_Funk.pdf", "Mobilfunkrechnung September 2026", datum=D(2026, 10, 3),
                content=pdf_bytes("Mobilfunkrechnung September 2026 - Scan"),
                absender="Beispielfunk GmbH", tags=("rechnung",), betrag_cent=3999, referenzen=(("Kundennummer", "5550001234"),),
                text=INVOICE.replace("Kundenservice", "Kundenserv1ce") + "\nEINGEGANGEN 06.10.2026\n"),
            doc("foto", "Schaden.png", "Foto Wasserschaden Keller", folder=True, content=png_bytes(),
                datum=D(2026, 3, 2), absender="", tags=("haus", "versicherung"), betrag_cent=None),
            doc("notiz", "Notiz.txt", "Notiz Zählerstand", folder=True, content="Zählerstand 4711 am 01.11.2026\n".encode(),
                text="Zählerstand 4711 am 01.11.2026", datum=D(2026, 11, 1), absender="", tags=("haus",),
                betrag_cent=None),
            # documents of other types: the transcript was extracted locally, the original is a download only
            doc("haushalt_xlsx", "Haushaltsgeraete.xlsx", "Tabelle Haushaltsgeräte", text=SHEET_TEXT, seiten=None,
                content=xlsx_bytes(self.work / "bau"), datum=D(2026, 9, 5), absender="Gärtnerbedarf Muster KG",
                tags=("haus",), betrag_cent=None),
            doc("bestaetigung_html", "Bestaetigung.html", "Bestätigung Vertragsänderung", text=HTML_TEXT, seiten=None,
                content=HTML_BYTES, datum=D(2026, 10, 9), absender="Beispiel Versicherung AG",
                tags=("versicherung",), betrag_cent=None),
            doc("pflanzen_2026", "Pflanzen_2026.pdf", "Rechnung Stauden", folder=True, datum=D(2026, 4, 12),
                absender="Gärtnerbedarf Muster KG", tags=("pflanzen", "rechnung"), betrag_cent=15890),
            # filed only locally (inbox lokal/): never sent - the PDF's text layer, or no transcript at all
            doc("urkunde_lokal", "Urkunde_Beispiel.pdf", "Erfundene Urkunde Beispiel", lokal=True),
            doc("bild_lokal", "Foto_Beleg.png", "Foto Beleg", lokal=True, content=png_bytes(120, 80)),
        ]
        months = [D(2023, 1, 15), D(2023, 4, 15), D(2023, 7, 15), D(2023, 10, 15), D(2024, 1, 15), D(2024, 4, 15)]
        for i in range(24):
            sender = self.SENDERS[i % len(self.SENDERS)]
            day = months[i % len(months)] + dt.timedelta(days=30 * (i // len(months)))
            tags = self.TAGS[i % len(self.TAGS)]
            label = f"{'Lohnabrechnung' if 'lohn' in tags else 'Schreiben'} {i + 1:02d} {sender.split()[0]}"
            more = {} if i % 7 == 6 else {"classification": Classification(*self.TAG_CLASSES[i % len(self.TAGS)])}
            specs.append(doc(f"weitere_{i:02d}", f"Dokument_{i:02d}.pdf", label, datum=day, absender=sender, tags=tags,
                             betrag_cent=(i * 1379) % 50000 or None, folder=i % 8 == 3, **more))
        return specs


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stdout.write(__doc__)
        return 2
    demo = DemoArchive(Path(argv[0])).build()
    sys.stdout.write(demo.out.getvalue()[-2000:] + f"\n{len(demo.ids)} Dateien, Daten in {demo.data}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
