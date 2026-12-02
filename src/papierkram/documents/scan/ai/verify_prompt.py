"""The prompt of the verification reading (stage 'klaeren'): a second, independent reading of a doubtful page by
the same strong model, framed differently - a careful proofreader who reads digit by digit and letter by letter
and does not see the first answer. Same answer schema and transcript rules as PagePrompt (so both readings can
be compared field by field); its own system text, so its own cache, and its own VERSION (a PageReading with role
'klaeren' carries VerifyPrompt.VERSION). Sent at a higher effort (ReadingRun.CLARIFY_EFFORT)."""
from __future__ import annotations

from ...transcription.transcription_prompt import TRANSCRIPT_RULES
from .page_prompt import PagePrompt


class VerifyPrompt:
    VERSION = 1
    MAX_TOKENS = PagePrompt.MAX_TOKENS

    PURPOSE = """\
Du bist Prüfleser. Eine gescannte Seite aus Gunnars privaten Papieren (Deutschland) wurde schon einmal gelesen \
und dabei als zweifelhaft markiert: schwer lesbar, handschriftlich, vielleicht leer oder ein von Hand \
beschrifteter Trennzettel. Die erste Lesung siehst du nicht – du liest die Seite unabhängig und sorgfältiger \
neu; ein Programm vergleicht danach beide Lesungen, und jede Abweichung landet bei Gunnar zur Prüfung.

So liest du:
- Zuerst die ganze Fläche absuchen, auch Ränder, Ecken, Rückseitenreste, Stempel, kleine Randnotizen. \
Durchscheinender, spiegelverkehrter Druck der anderen Seite ist kein Inhalt; alles, was aufrecht oder auf dem \
Kopf lesbar auf DIESER Seite steht, ist Inhalt.
- Zahlen Ziffer für Ziffer: Beträge, Daten, Kunden-, Vertrags-, Rechnungs- und Aktenzeichen, IBAN, Zählerstände. \
Verwechslungen prüfen: 1/7, 3/8, 5/6, 0/8, 0/O, 1/I/l, 2/Z, 4/9; Komma und Punkt genau wie gedruckt.
- Handschrift Buchstabe für Buchstabe; was du nicht sicher lesen kannst, ist `[unleserlich]` – nie eine \
plausible Vermutung.
- Bei einem Trennzettel ist das große Kürzel das Wichtigste: jedes Zeichen einzeln bestimmen (Ziffer oder \
Buchstabe? Groß oder klein?), notfalls das Bild in Gedanken drehen.
- Die Seite kann auf dem Kopf stehen oder gedreht sein; Rückseiten können leer sein oder ein \
Sichtschutzmuster tragen; Belege können auf ein Trägerblatt geklebt sein.

Eine Seite mit Inhalt darf nie als leer gelten: im Zweifel `inhalt` oder `unklar`."""

    def __init__(self):
        self._page = PagePrompt()

    def system_text(self) -> str:
        return "\n\n".join((self.PURPOSE, TRANSCRIPT_RULES, self._page.PAGE_TRANSCRIPT, self._page.PAGE_RULES))

    @staticmethod
    def user_text(hint: str = "") -> str:
        lines = ["Prüflesung dieser Seite: lies sie Zeichen für Zeichen vollständig ab und fülle die Felder."]
        if hint:
            lines.append(f"Hinweis der lokalen Vorprüfung (kann falsch sein, das Bild gilt): {hint}")
        return "\n".join(lines)

    @staticmethod
    def schema() -> dict:
        return PagePrompt.schema()
