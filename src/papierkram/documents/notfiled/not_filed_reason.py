"""Why a source is on the list 'nicht aufgenommen': a code (stored in document_not_filed.reason and
used by '--grund'), its kind - 'gescheitert' (the run wanted it and could not take it in) or
'ausgelassen' (a rule left it out on purpose) - and a German label."""
from __future__ import annotations

import enum

from ..documents_error import DocumentsError


class NotFiledReason(enum.Enum):
    FAILED = enum.nonmember("gescheitert")
    LEFT_OUT = enum.nonmember("ausgelassen")
    KINDS = enum.nonmember(("gescheitert", "ausgelassen"))

    # gescheitert
    TOO_LONG = ("zu_lang", "gescheitert", "zu lang für einen Aufruf")
    TOO_LARGE = ("zu_gross", "gescheitert", "zu groß für die API (Seiten, Bytes oder Bildgröße)")
    UNREADABLE = ("nicht_lesbar", "gescheitert", "nicht lesbar (Datei kaputt oder Mail nicht lesbar)")
    PASSWORD = ("passwort", "gescheitert", "mit Passwort geschützt")
    FILE_TYPE = ("dateityp", "gescheitert", "Dateityp wird hier nicht gelesen")
    API_FAILURE = ("api_fehler", "gescheitert", "nach einem bezahlten API-Aufruf gescheitert")
    BANK = ("bankunterlage", "gescheitert", "als Bankunterlage abgelehnt (nie an die API)")
    NOT_TRIED = ("nicht_versucht", "gescheitert", "nicht versucht (Budget, --limit, Abbruch, wartet auf andere Datei)")
    ERROR = ("fehler", "gescheitert", "anderer Fehler")
    # ausgelassen
    BOILERPLATE = ("beipack", "ausgelassen", "Beipack (AGB, Widerruf, Datenschutz)")
    SENDER = ("absender", "ausgelassen", "Absender ausgeschlossen")
    IMAGE = ("bild", "ausgelassen", "Bild (nicht angefordert oder zu klein)")
    HELD_BACK = ("zurueckgehalten", "ausgelassen", "von Gunnar zurückgehalten (Ausschluss)")
    FOLDER_PATTERN = ("ordnermuster", "ausgelassen", "Ordner oder Name ausgeschlossen")
    NOT_PAPERWORK = ("keine_unterlage", "ausgelassen",
                     "keine Unterlage (Programm-, Code-, Hilfsdatei oder Mail-Dekoration)")
    REMOVED = ("entfernt", "ausgelassen", "von Gunnar entfernt (dokumente entfernen)")
    EXCLUDED = ("ausgeschlossen", "ausgelassen", "von Gunnar ausgeschlossen (dokumente ausschliessen)")

    def __new__(cls, code: str, kind: str, label: str):
        member = object.__new__(cls)
        member._value_ = code
        member.kind = kind
        member.label = label
        return member

    @property
    def code(self) -> str:
        return self.value

    @property
    def certain_untried(self) -> bool:
        """known without trying - a preview (--dry-run) records it: every 'ausgelassen' and the failures
        a real run would meet before any call (too long/too large, unreadable, password, type, bank,
        a content blocked after a paid failure); not 'nicht_versucht' and 'fehler' (they depend on
        the run)"""
        return self.kind == NotFiledReason.LEFT_OUT or self.code in (
            "zu_lang", "zu_gross", "nicht_lesbar", "passwort", "dateityp", "bankunterlage", "api_fehler")

    @classmethod
    def of_code(cls, code: str) -> "NotFiledReason":
        try:
            return cls(code)
        except ValueError:
            raise DocumentsError(f"Grund {code!r} unbekannt (erlaubt: {', '.join(cls.codes())})") from None

    @classmethod
    def codes(cls, kind: str | None = None) -> list[str]:
        return [r.code for r in cls if kind is None or r.kind == kind]
