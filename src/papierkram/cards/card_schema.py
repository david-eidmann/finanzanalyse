"""The two kinds of card - person and account (konto) - with their folder and their known fields in the order
a card file and 'karten zeigen' list them. Any other key in a card file is a free extra field: kept, shown,
never checked (docs/karten.md)."""
from __future__ import annotations

import dataclasses

from .card_error import CardError
from .card_field import CardField


@dataclasses.dataclass(frozen=True)
class CardSchema:
    kind: str                       # 'person' | 'konto' - the word of the CLI
    folder: str                     # below daten/karten
    label: str                      # German, one card: 'Person'
    fields: tuple[CardField, ...]

    ACCOUNT_KINDS = ("giro", "sparen", "depot", "darlehen", "kreditkarte", "verrechnung", "sonst")

    def field(self, name: str) -> CardField | None:
        return next((f for f in self.fields if f.name == name), None)

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields)

    @classmethod
    def all(cls) -> tuple["CardSchema", ...]:
        return (PERSON, ACCOUNT)

    @classmethod
    def of(cls, kind: str) -> "CardSchema":
        for schema in cls.all():
            if schema.kind == kind:
                return schema
        raise CardError(f"unbekannte Kartenart {kind!r} (bekannt: {', '.join(s.kind for s in cls.all())})")


def _f(name: str, kind: str, help_text: str, **kw) -> CardField:
    return CardField(name, kind, help_text, **kw)


PERSON = CardSchema("person", "personen", "Person", (
    _f("kuerzel", "kuerzel", "Kürzel = Dateiname, z. B. vater"),
    _f("rolle", "text", "ich, ehefrau, vater, mutter, kind, … (frei)"),
    _f("anrede", "text", "Herr, Frau, …"),
    _f("titel", "text", "Dr., Prof., …"),
    _f("vorname", "text", "Rufname"),
    _f("weitere_vornamen", "text", "weitere Vornamen, mit Leerzeichen getrennt"),
    _f("nachname", "text", "Familienname"),
    _f("geburtsname", "text", "Name bei Geburt, falls anders"),
    _f("geburtsdatum", "date", "JJJJ-MM-TT oder TT.MM.JJJJ"),
    _f("geburtsort", "text", ""),
    _f("staatsangehoerigkeit", "text", ""),
    _f("strasse", "text", ""),
    _f("hausnummer", "text", ""),
    _f("plz", "text", ""),
    _f("ort", "text", ""),
    _f("land", "text", "leer = Deutschland"),
    _f("telefon", "text", ""),
    _f("mail", "mail", ""),
    _f("steuer_id", "digits", "steuerliche Identifikationsnummer, 11 Ziffern", digits=(11, 11)),
    _f("aliase", "list", "weitere Schreibweisen des Namens fürs Matchen (Liste)"),
    _f("notiz", "text", ""),
))

ACCOUNT = CardSchema("konto", "konten", "Konto", (
    _f("kuerzel", "kuerzel", "Kürzel = Dateiname, z. B. sparkasse_giro"),
    _f("bank", "text", "amtlicher Name der Bank (für Formulare)"),
    _f("bank_formular", "text", "Kurzform des amtlichen Namens für Formularfelder mit wenig Platz"),
    _f("bank_kurz", "text", "kurzer Name, wie die Datenbank ihn führt"),
    _f("inhaber", "kuerzel_list", "Kürzel der Personenkarten der Inhaber (Liste)"),
    _f("iban", "iban", "aktuelle IBAN, gespeichert ohne Leerzeichen"),
    _f("bic", "bic", ""),
    _f("kontonummer", "digits", "", digits=(1, 12)),
    _f("blz", "digits", "Bankleitzahl", digits=(8, 8)),
    _f("art", "choice", ", ".join(CardSchema.ACCOUNT_KINDS), choices=CardSchema.ACCOUNT_KINDS),
    _f("zweck", "text", "wofür das Konto da ist"),
    _f("alte_iban", "iban_list", "frühere IBANs, z. B. vor einer Fusion (Liste)"),
    _f("gueltig_ab", "date", "seit wann die aktuelle IBAN gilt"),
    _f("geschlossen_am", "date", ""),
    _f("db_konto", "text", "Verweis auf das Konto der Datenbank (storage_key, z. B. sparkasse/4711)"),
    _f("notiz", "text", ""),
))
