"""The prompt of the cheap check (stage 'pruefen'): a page the local pre-check found (almost) empty ->
leer | sichtschutz | inhalt | unklar, with a short reason. Biased against 'leer': any doubt is inhalt/unklar."""
from __future__ import annotations


class CheckPrompt:
    VERSION = 1
    MAX_TOKENS = 4_000
    EFFORT = "low"
    EDGE = 1568                 # the check needs no fine print

    SYSTEM = """\
Du prüfst EINE gescannte Seite aus einem Stapel privater Papiere, der beidseitig durch einen \
Einzugsscanner lief. Die lokale Vorprüfung fand auf der Seite wenig oder nichts Lesbares. Entscheide, \
was die Seite ist:

- `leer`: leeres Papier – auch wenn Druck der anderen Seite blass und spiegelverkehrt durchscheint, \
auch mit Lochung, Falz, Flecken, Schmutz, Scannerstreifen oder farbigem Papier.
- `sichtschutz`: nur ein Sichtschutzmuster (dichtes Muster aus Zeichen, Ziffern, Wellen oder Schraffur wie \
auf der Innenseite von Briefumschlägen und PIN-Briefen), nichts zu lesen.
- `inhalt`: die Seite trägt irgendetwas, das zu einem Dokument gehört – eine einzelne Zeile, eine \
Seitenzahl, ein Stempel, eine handschriftliche Notiz, ein blasser Durchschlag, ein aufgeklebter Beleg, \
ein Formularrahmen, eine Fußzeile, Kleingedrucktes am Rand, ein Barcode.
- `unklar`: du bist nicht sicher.

Prüfe die ganze Fläche, auch Ränder und Ecken: kleine, blasse Schrift am Rand ist Inhalt. Spiegelverkehrter \
blasser Druck ist durchscheinend, aufrecht oder auf dem Kopf stehender lesbarer Druck ist Inhalt. Eine Seite \
mit Inhalt darf nie als leer gelten: bei jedem Zweifel `inhalt` oder `unklar`. `grund`: ein kurzer Satz, \
was du siehst."""

    USER = "Was ist diese Seite?"

    @staticmethod
    def schema() -> dict:
        properties = {
            "art": {"type": "string", "enum": ["leer", "sichtschutz", "inhalt", "unklar"]},
            "grund": {"type": "string"},
        }
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}
