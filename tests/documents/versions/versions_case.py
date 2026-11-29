"""Test base for versions: invented invoices of an invented sender (transcripts and headers), stored
through the archive store into a temp data dir (never the real daten/)."""
import datetime as dt
import json
import textwrap

from finanzanalyse.documents.archive.archive_session import ArchiveSession
from finanzanalyse.documents.archive.reference import Reference
from finanzanalyse.documents.versions.version_linker import VersionLinker
from documents.archive.archive_case import ArchiveCase

TERMS = ("Bitte überweisen Sie den Gesamtbetrag innerhalb von vierzehn Tagen auf unser Konto. Bei Fragen zu "
         "dieser Rechnung erreichen Sie unseren Kundenservice werktags von acht bis achtzehn Uhr. Diese Rechnung "
         "wurde maschinell erstellt und ist ohne Unterschrift gültig. Abschläge und Guthaben werden mit der "
         "nächsten Jahresabrechnung verrechnet. Hinweise zum Datenschutz finden Sie auf unserer Internetseite "
         "unter dem Stichwort Datenschutz. Vielen Dank für Ihr Vertrauen in unsere Versorgung.")


def invoice(number: str, day: str, period: str, amount: str = "42,50", stamp: str = "", misread: bool = False,
            wrap: bool = False) -> str:
    """the transcript of an invented monthly invoice; wrap/misread/stamp make it read like a scan"""
    terms = TERMS.replace("Kundenservice", "Kundenserv1ce") if misread else TERMS
    if wrap:
        terms = "\n".join(textwrap.wrap(terms, 50))
    return (f"<!-- Seite 1 -->\n\nBeispielwerke GmbH · Musterweg 7 · 12345 Musterstadt\n\n"
            f"Rechnung Nr. {number}\nKundennummer: K-000123\nRechnungsdatum: {day}\n"
            f"Leistungszeitraum: {period}\n\n| Position | Betrag |\n|---|---|\n| Grundgebühr Strom | {amount} EUR |\n\n"
            f"Gesamtbetrag: {amount} EUR\n\n{terms}\n\nTelefon 0800 1234567 · Steuernummer 123/456/78901\n"
            + (f"\n{stamp}\n" if stamp else ""))


def telco(number: str, day: str, period: str, amount: str = "39,99", addressee: str = "Erika Beispiel",
          title: str = "Rechnung", extra: str = "") -> str:
    """an invented telecom invoice with the numbers a real one carries (address, phone, IBAN, ...) -
    the look-alikes of the review (two orders, reminder, credit note, ...) are built from it"""
    return (f"<!-- Seite 1 -->\nBeispielfunk GmbH · Postfach 10 20 30 · 40210 Musterstadt\n{addressee}\n"
            f"Musterweg 7\n12345 Musterdorf\n\n{title}\nRechnungsnummer: {number}\nRechnungsdatum: {day}\n"
            f"Kundennummer: 5550001234\nVertragsnummer: 9876543210\nRufnummer: 0171 2345678\n"
            f"Leistungszeitraum: {period}\n\n| Position | Betrag |\n|---|---|\n"
            f"| Tarif Beispiel Flat M, monatlicher Grundpreis | {amount} EUR |\n| Verbindungen im Inland | 0,00 EUR |\n"
            f"| enthaltene Umsatzsteuer 19 % | 6,39 EUR |\n\nGesamtbetrag: {amount} EUR\n{extra}\n"
            "Der Betrag wird am 15. des Monats von Ihrem Konto IBAN DE12 5001 0517 0123 4567 89 abgebucht.\n"
            "Gläubiger-Identifikationsnummer DE98ZZZ09999999999, Mandatsreferenz M-7770001234-01.\n"
            "Bei Fragen erreichen Sie unseren Kundenservice unter 0800 3301000 oder per Fax 0800 3301001,\n"
            "werktags von 8 bis 20 Uhr. Ihre Rechnung finden Sie auch online im Kundenportal.\n"
            "Beispielfunk GmbH, Sitz Musterstadt, Amtsgericht Musterstadt HRB 12345, USt-IdNr. DE 123 456 789.\n"
            "Geschäftsführung: Erfundene Person, Weitere Erfundene Person.\n")


def insurer(policy: str, day: str, amount: str = "312,40", plate: str = "MU-AB 123") -> str:
    return (f"<!-- Seite 1 -->\nBeispiel Versicherung AG · 80331 Musterstadt\nErika Beispiel, Musterweg 7, 12345 "
            f"Musterdorf\n\nBeitragsrechnung für Ihre Kraftfahrtversicherung\nMusterstadt, {day}\n"
            f"Versicherungsschein-Nr. {policy}\nFahrzeug: amtliches Kennzeichen {plate}\n"
            f"Versicherungsjahr 01.01.2027 - 31.01.2027\n\nHaftpflicht {amount} EUR\nFälligkeit 01.01.2027\n"
            "Der Beitrag wird von Ihrem Konto IBAN DE12 5001 0517 0123 4567 89 eingezogen, Gläubiger-ID "
            "DE98ZZZ09999999999.\nIhre Vermittlernummer 0047110815, Servicetelefon 0800 1112223.\n"
            "Beispiel Versicherung AG, Vorstand Erfundene Person, Sitz Musterstadt, HRB 54321, USt-IdNr. DE 987 654 321.\n"
            "Bitte prüfen Sie die Angaben. Änderungen der Fahrleistung teilen Sie uns bitte innerhalb eines Monats "
            "mit.\nMit freundlichen Grüßen, Ihre Beispiel Versicherung\n")


DIGITAL_FP = "d" * 64


class VersionsCase(ArchiveCase):
    def store_invoice(self, content: bytes, number: str, date: dt.date, text: str, *, sender="Beispielwerke GmbH",
                      amount=4250, refs=None, name="Rechnung.pdf", **kw):
        refs = refs if refs is not None else (Reference("Kundennummer", "K-000123"),
                                              Reference("Rechnungsnummer", number))
        values = dict(datum=date, absender=sender, titel=f"Rechnung {number}", betrag_cent=amount, referenzen=refs)
        values.update(kw)
        return self.put(content, slug="rechnung", text=text, name=name, **values)

    def digital_and_scan(self, digital_kw=None, **scan_kw):
        """the digital invoice (text layer -> textabdruck) and a scan of it, stored first; scan_kw go
        into the scan's header, digital_kw into the digital one's"""
        day = dt.date(2026, 10, 1)
        scan = self.store_invoice(
            b"%PDF scan", "R-2026-1001", day,
            invoice("R-2026-1001", "01.10.2026", "01.09.2026 - 30.09.2026", stamp="EINGEGANGEN 05.10.2026",
                    misread=True, wrap=True),
            sender="Beispielwerke", refs=(Reference("Kundennummer", "K 000123"),), name="Scan_0007.pdf",
            eingang=dt.date(2026, 10, 6), **scan_kw)
        digital = self.store_invoice(
            b"%PDF digital", "R-2026-1001", day, invoice("R-2026-1001", "01.10.2026", "01.09.2026 - 30.09.2026"),
            textabdruck=DIGITAL_FP, eingang=dt.date(2026, 10, 8), name="Rechnung_1001.pdf", **(digital_kw or {}))
        return digital, scan

    def session(self) -> ArchiveSession:
        return ArchiveSession(self.ctx, quiet=True)

    def linker(self) -> VersionLinker:
        return VersionLinker(self.session())

    def doc(self, stored):
        self.session()
        return self.repo.find_sha(stored.sha256)

    def run_json(self, *argv):
        code, out, err = self.finanz("dokumente", *argv, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)
