"""Invented bank files in the real formats (no real names, IBANs or amounts)."""
from __future__ import annotations

from pathlib import Path

from finanzanalyse.banking.iban import Iban

BLZ = "12345678"                       # invented bank code
GIRO = Iban.from_german(BLZ, "4711")
GIRO_OLD = Iban.from_german("12345600", "4711")   # the same account before an (invented) merger
LOAN = Iban.from_german(BLZ, "990011")
SHOP = Iban.from_german("87654321", "123456")

CAMT_HEADER = ("Auftragskonto;Buchungstag;Valutadatum;Buchungstext;Verwendungszweck;Glaeubiger ID;Mandatsreferenz;"
               "Kundenreferenz (End-to-End);Sammlerreferenz;Lastschrift Ursprungsbetrag;Auslagenersatz Ruecklastschrift;"
               "Beguenstigter/Zahlungspflichtiger;Kontonummer/IBAN;BIC (SWIFT-Code);Betrag;Waehrung;Info")
SHORT_HEADER = ("Auftragskonto;Buchungstag;Valutadatum;Buchungstext;Verwendungszweck;Beguenstigter/Zahlungspflichtiger;"
                "Kontonummer/IBAN;BIC (SWIFT-Code);Betrag;Waehrung;Info;Kategorie")
LEGACY_HEADER = ("Auftragskonto;Buchungstag;Valutadatum;Buchungstext;Verwendungszweck;Beguenstigter/Zahlungspflichtiger;"
                 "Kontonummer;BLZ;Betrag;Waehrung;Info")


def quoted(fields) -> str:
    return ";".join(f'"{f}"' for f in fields)


def camt_row(day, amount, text="KARTENZAHLUNG", purpose="Einkauf Laden ", name="Muster Laden", iban=SHOP,
             value=None, info="Umsatz gebucht", account=GIRO, category=None, e2e="", collector=""):
    fields = [account, day, value or day, text, purpose, "", "", e2e, collector, "", "", name, iban, "TESTDEFFXXX",
              amount, "EUR", info]
    if category is not None:
        fields.append(category)
    return fields


def short_row(day, amount, text="KARTENZAHLUNG", purpose="Einkauf Laden", name="Muster Laden", iban=SHOP,
              info="Umsatz gebucht", account=GIRO):
    return [account, day, day, text, purpose, name, iban, "TESTDEFFXXX", amount, "EUR", info, ""]


def write_sparkasse(path: Path, header: str, rows, kategorie: bool = False) -> Path:
    head = header + (";Kategorie" if kategorie else "")
    lines = [quoted(head.split(";"))] + [quoted(r) for r in rows]
    path.write_bytes(("\n".join(lines) + "\n").encode("cp1252"))
    return path


def write_consors(path: Path, rows, balance="1.234,56", balance_day="27.11.2026",
                  exported="27.11.2026, 01:02:20", number="123456789") -> Path:
    lines = ["Allgemeine Informationen", "Konto;Inhaber;Exportdatum", f"{number};Erika Muster;{exported}", "",
             "Kontostand", "Saldo;Währung für Saldo;Datum;max. Verfügungsrahmen;Währung für max. Verfügungsrahmen",
             f"{balance};EUR;{balance_day};{balance};EUR", "Kontoumsätze",
             "Buchung ;Valuta;Sender / Empfänger;IBAN;BIC;Buchungstext;Verwendungszweck;Kategorie;Stichwörter;"
             "Umsatz geteilt;Betrag;Währung"]
    lines += [";".join(r) for r in rows]
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8-sig"))
    return path


def consors_row(day, amount, text="Effekten", purpose="SPARPLAN 0300000001001 Kauf WKN: A0TEST FONDS",
                name="n/a", iban="n/a", bic="n/a", value=None):
    return [day, value or day, name, iban, bic, text, purpose, "Wertpapierkauf", "n/a", "n/a", amount, "EUR"]
