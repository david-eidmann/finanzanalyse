"""Gunnar's protected terms - what a pseudonymised text call never shows - and the switch for mail
conversations with a private name. In HIS settings.toml (never in the repository; agents only propose lines):

    [pseudonym]
    personen  = ["Vorname", "Nachname"]          # each word on its own: covers 'Nachname, Vorname'
    orte      = ["Musterstraße", "12345", "Musterstadt"]
    firmen    = ["Arbeitgeber GmbH"]
    sonstiges = ["eigene-domain.de"]
    familiengespraeche_zur_api = false           # the switch (default off), see MailTextRun

The names of [privat] (nur_lokal = first names of the family -> VORNAME, familienname -> NACHNAME) are
protected terms automatically; their table is read and checked by PrivateNames.settings (one rule). A
missing table or key is an empty list / the switch off; another key, a value of the wrong type or a term
without a letter or digit is a PseudonymError - the caller turns that into a pseudonymiser that refuses
every text call (fail closed), never into an unprotected call.

Kinds and their order (an overlap at the same place goes to the earlier kind): VORNAME, NACHNAME, PERSON,
FIRMA, ORT, BEGRIFF."""
from __future__ import annotations

from ..documents_error import DocumentsError
from ..private_names import PrivateNames
from .placeholder import Placeholder
from .pseudonym_error import PseudonymError
from .pseudonym_term import PseudonymTerm


class PseudonymTerms:
    SECTION = "pseudonym"
    SWITCH = "familiengespraeche_zur_api"
    LISTS = {"personen": Placeholder.PERSON, "firmen": Placeholder.COMPANY, "orte": Placeholder.PLACE,
             "sonstiges": Placeholder.TERM}
    ORDER = (Placeholder.FIRST_NAME, Placeholder.FAMILY_NAME, Placeholder.PERSON, Placeholder.COMPANY,
             Placeholder.PLACE, Placeholder.TERM)

    def __init__(self, written: dict[str, tuple[str, ...]] | None = None, family_to_api: bool = False):
        written = written or {}
        terms = []
        for rank, kind in enumerate(self.ORDER):
            for term in dict.fromkeys(t.strip() for t in written.get(kind, ()) if t and t.strip()):
                terms.append(PseudonymTerm.of(term, kind, rank))
        self.terms: tuple[PseudonymTerm, ...] = tuple(terms)
        self.family_to_api = family_to_api

    @classmethod
    def from_config(cls, config) -> "PseudonymTerms":
        """PseudonymError for anything wrong in [pseudonym] or [privat]"""
        where = f"settings.toml [{cls.SECTION}]"
        section = config.section(cls.SECTION)
        if not isinstance(section, dict):
            raise PseudonymError(f"{where}: Tabelle erwartet")
        allowed = (*cls.LISTS, cls.SWITCH)
        unknown = sorted(set(section) - set(allowed))
        if unknown:
            raise PseudonymError(f"{where}: unbekannte Schlüssel {', '.join(unknown)} (erlaubt: {', '.join(allowed)})")
        written: dict[str, tuple[str, ...]] = {}
        for key, kind in cls.LISTS.items():
            value = section.get(key, [])
            if not isinstance(value, list) or not all(isinstance(t, str) and t.strip() for t in value):
                raise PseudonymError(f'{where} {key}: Liste von Texten erwartet (keine leeren), z. B. ["Begriff"]')
            written[kind] = tuple(value)
        switch = section.get(cls.SWITCH, False)
        if not isinstance(switch, bool):
            raise PseudonymError(f"{where} {cls.SWITCH}: true oder false erwartet")
        try:
            first_names, family = PrivateNames.settings(config.section(PrivateNames.SECTION))
        except DocumentsError as e:
            raise PseudonymError(str(e)) from None
        written[Placeholder.FIRST_NAME] = first_names
        written[Placeholder.FAMILY_NAME] = (family,) if family else ()
        return cls(written, switch)

    @classmethod
    def switch_on(cls, config) -> bool:
        """[pseudonym] familiengespraeche_zur_api - False also when the table is broken (fail closed: the
        private-name rule then keeps conversations local)"""
        try:
            return cls.from_config(config).family_to_api
        except PseudonymError:
            return False

    def __len__(self) -> int:
        return len(self.terms)
