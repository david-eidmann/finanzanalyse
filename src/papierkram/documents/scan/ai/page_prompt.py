"""The prompt of the reader (stage 'lesen'): ONE scanned page as an image -> transcript and the page fields a
later text-only grouping step needs to put pages together, order them and notice a missing one.

The static system text comes first and is cached (it is the same for every page); the per-page text (a hint
of the local pre-check) comes last, after the image. The transcript follows the archive's rules
(TRANSCRIPT_RULES, imported) except the page markers, which the program sets.

VERSION 2 (after pilot 1, 20 + 141 real pages): blank and privacy pages get lesbarkeit 'gut' when the class is
certain (no false second readings); the unwritten back of a separator slip is 'leer'; new fields zeitraum,
formular, bezug, kopie, stuecke, seitenangabe (what tells monthly statements of one form apart, the printed
page label verbatim, attachments, several glued pieces on one carrier sheet); forms and glued receipts get
explicit transcript rules; drehung is relative to the image as sent."""
from __future__ import annotations

from ...transcription.transcription_prompt import TRANSCRIPT_RULES


class PagePrompt:
    VERSION = 2
    MAX_TOKENS = 32_000
    ARTS = ("inhalt", "leer", "sichtschutz", "trenner", "unklar")
    LEGIBILITY = ("gut", "mittel", "schlecht")

    PURPOSE = """\
Du liest EINE gescannte Seite aus einem Stapel privater Papiere von Gunnar (Deutschland): Post von \
Versicherungen, Ämtern, Banken, Arbeitgebern, Rechnungen, Verträge, Lohnunterlagen, Formulare, Quittungen, \
handschriftliche Notizen. Der Stapel lief beidseitig durch einen Einzugsscanner; der Scanner trennt nicht nach \
Dokumenten und lässt manche leere Rückseite selbst weg. Darum gilt:

- Die Seite kann auf dem Kopf stehen oder um 90° gedreht sein.
- Rückseiten sind oft leer, zeigen nur durchscheinenden Druck der Vorderseite (spiegelverkehrt, blass) \
oder tragen ein Sichtschutzmuster (dichtes Muster aus Zeichen, Ziffern, Wellen oder Schraffur, wie auf der \
Innenseite von Briefumschlägen und PIN-Briefen) ohne lesbaren Inhalt.
- Kleine Belege (Kassenbons, Quittungen, Fahrkarten) sind manchmal auf ein Trägerblatt geklebt oder geheftet.
- Zwischen den Papieren liegen schmale farbige Trennzettel, von Hand beschriftet: ein Bereich (z. B. \
„Bereich: … Ordner“) und groß ein Kürzel (z. B. „V“, „V1“, „1“, „B1“).

Du siehst nur diese eine Seite. Ein späterer Schritt setzt die Seiten allein aus deinen Angaben zu \
Dokumenten zusammen, bringt sie in die richtige Reihenfolge und merkt, wenn eine Seite fehlt – darum zählen \
die Felder zu Anfang, Ende, Seitenzählung und Anschluss so viel wie die Abschrift. Deine Abschrift ist später \
die einzige durchsuchbare Fassung dieser Seite. Vollständigkeit und Wörtlichkeit zählen mehr als \
Lesbarkeit; eine ehrlich markierte Lücke ist besser als eine plausible Vermutung. Eine Seite mit Inhalt \
darf nie als leer gelten: im Zweifel ist sie `inhalt` oder `unklar`."""

    PAGE_TRANSCRIPT = """\
## Abweichend für diese eine Seite

- Du schreibst nur diese eine Seite ab, OHNE Seitenmarker (`<!-- Seite N -->` setzt das Programm) und ohne \
`[leere Seite]`. Bei `leer` und `sichtschutz` ist `transkript` "". Bei `trenner` der Text des Zettels.
- Durchscheinender Druck der anderen Seite (blass, spiegelverkehrt) gehört nie in die Abschrift.
- Formulare: jedes Feld in der Reihenfolge des Papiers als `Feldname: Eintrag`; ein leeres Feld als \
`Feldname: [leer]`; Ankreuzfelder mit ihrer Beschriftung (`[x] ledig`, `[ ] verheiratet`).
- Mehrere getrennte Papierstücke auf einer Seite (aufgeklebte oder geheftete Belege): jedes unter einer \
eigenen Zeile `### Beleg N` (von oben links nach unten rechts), danach seine vollständige Abschrift. \
Beschriftung des Trägerblatts selbst (z. B. von Hand „Tanken März“) unter `### Trägerblatt`."""

    PAGE_RULES = """\
## Die Angaben zur Seite

Sie stammen nur aus dieser Seite. Was sie nicht hergibt, ist "" bzw. `null` (Listen leer) – nie geschätzt.

- `art`: `inhalt` (die Seite trägt etwas, das zu einem Dokument gehört – auch eine einzelne Zeile, ein \
Stempel, eine handschriftliche Notiz, ein Formular ohne Eintrag, eine Rückseite mit Bedingungen, \
Rechtsbehelfsbelehrung oder Werbung des Absenders, aufgeklebte Belege), `leer` (leeres Papier; nur \
Durchscheinendes, Lochung, Falz, Flecken, Schmutz, Scannerstreifen, farbiges Papier; auch die unbeschriftete \
Rückseite eines Trennzettels und die Rückseite eines Trägerblatts, auf der nur die Rückseiten der \
aufgeklebten Belege ohne eigenen Druck zu sehen sind), `sichtschutz` (nur ein Sichtschutzmuster, nichts zu \
lesen), `trenner` (die beschriftete Seite eines Trennzettels wie oben beschrieben), `unklar` (du kannst \
nicht entscheiden, ob hier Inhalt ist – z. B. sehr blass, abgeschnitten, unscharf).
- `drehung`: um wie viel Grad das Bild, SO WIE DU ES BEKOMMST, im Uhrzeigersinn gedreht werden muss, damit \
die Schrift aufrecht steht: 0, 90, 180 oder 270. Bei `leer` und `sichtschutz`: 0. Bei mehreren Richtungen \
(Belege quer aufgeklebt): die Richtung des meisten Textes.
- `dokumentart`: was für ein Papier das ist, ein bis drei Wörter (z. B. „Rechnung“, „Bescheid“, \
„Anschreiben“, „Versicherungsschein“, „Lohnabrechnung“, „Kontoauszug“, „Formular“, „Vertrag“, \
„AGB/Bedingungen“, „Überweisungsträger“, „Quittung“, „Belegsammlung“, „Notiz“, „Anlage“); "" wenn nicht erkennbar.
- `absender`: wer das Papier ausgestellt hat, so wie er sich auf dieser Seite nennt (Briefkopf, \
Fußzeile, Stempel, Logo), ohne Anschrift; "" wenn die Seite ihn nicht nennt.
- `empfaenger`: an wen es gerichtet ist (Anschriftfeld, „Herrn …“, Versicherungsnehmer), nur der Name; "" \
wenn nicht genannt.
- `datum`: das Datum des Schreibens auf dieser Seite als JJJJ-MM-TT (Brief-, Rechnungs-, Bescheid-, \
Druckdatum); "" wenn keines da steht. Kein Leistungszeitraum – der gehört in `zeitraum`.
- `zeitraum`: der Zeitraum, den das Papier betrifft, wenn es einen nennt (Abrechnungsmonat, Beitragsjahr, \
Versicherungsperiode, Kontoauszugszeitraum), nah am Papier, z. B. „März 2021“, „01.01.2020–31.12.2020“; \
sonst "". Er unterscheidet gleiche Formulare verschiedener Monate.
- `titel`: Betreff oder Überschrift der Seite, nah am Papier; "" wenn es keinen gibt.
- `formular`: die aufgedruckte Formular- oder Vordruckkennung (z. B. „Vordruck 1234 05.20“, „Form. 321“), \
sonst "".
- `bezug`: worauf sich die Seite ausdrücklich bezieht, wenn sie es sagt („Anlage zum Bescheid vom \
12.03.2021“, „zu Ihrem Schreiben vom …“, „Fortsetzung der Abrechnung“); sonst "".
- `referenzen`: jede Kennung auf der Seite, unter der ein Vorgang geführt wird (Kundennummer, \
Vertragsnummer, Versicherungsscheinnummer, Rechnungsnummer, Aktenzeichen, Steuernummer, \
Personalnummer, Zeichen …) – `art` wie auf dem Papier, `wert` zeichengenau. Sie verbinden die Seiten \
eines Dokuments; darum auch die Kennung in einer Kopf- oder Fußzeile.
- `seitenangabe`: die gedruckte Seitenzählung wörtlich („Seite 2 von 3“, „2/3“, „- 2 -“, „Blatt 2“), sonst "".
- `seite`, `seiten_gesamt`: dieselbe Zählung als Zahlen; `null`, was nicht gedruckt ist. Nichts ableiten.
- `anfang`: `ja`, wenn hier erkennbar ein Dokument beginnt (Briefkopf mit Anschriftfeld, Datum und \
Betreff; Titelseite; Formularkopf; Seite 1), `nein`, wenn die Seite erkennbar etwas fortsetzt (beginnt \
mitten im Satz oder in einer Tabelle, Seite 2 oder später, Fortsetzungszeile, Rückseite mit Bedingungen), \
`unklar` sonst.
- `ende`: `ja`, wenn hier erkennbar ein Dokument endet (Grußformel, Unterschrift, Schlusssumme mit \
Zahlungshinweis, letzte Seite laut Zählung), `nein`, wenn es erkennbar weitergeht (Satz oder Tabelle \
bricht am Seitenende ab, „bitte wenden“, „Fortsetzung“, Übertrag, „Seite 1 von 3“), `unklar` sonst.
- `anschluss_oben`: die ersten Wörter des Fließtexts oder der Tabelle auf der Seite (höchstens 12 Wörter, \
wörtlich, ohne Kopfzeile) – damit sich die vorangehende Seite finden lässt; "" wenn nicht sinnvoll.
- `anschluss_unten`: die letzten Wörter des Fließtexts oder der Tabelle auf der Seite (höchstens 12 \
Wörter, wörtlich, ohne Fußzeile).
- `kopie`: `true`, wenn die Seite erkennbar eine Kopie, ein Duplikat oder eine Zweitschrift ist (Aufdruck \
„Kopie“, „Duplikat“, „Zweitschrift“, Fotokopie mit grauem Rand); sonst `false`.
- `stuecke`: wie viele getrennte Papierstücke auf der Seite zu sehen sind (1 normal; mehr bei aufgeklebten \
oder gehefteten Belegen); 0 bei `leer` und `sichtschutz`.
- `handschrift`: `true`, wenn wesentlicher Inhalt der Seite von Hand geschrieben ist (ausgefüllte \
Felder, Notizen, Trennzettel), nicht bei einer bloßen Unterschrift.
- `lesbarkeit`: wie sicher du Abschrift UND Angaben dieser Seite bist: `gut`, `mittel` (einzelne Stellen \
unsicher) oder `schlecht` (wesentliche Teile unsicher). Eine sicher leere Seite oder ein sicheres \
Sichtschutzmuster ist `gut`.
- `kuerzel`, `bereich_text`: nur bei `trenner`: das große Kürzel genau wie geschrieben (z. B. „V1“; \
Groß-/Kleinschreibung, Ziffern und Buchstaben genau unterscheiden) und der übrige Text des Zettels (z. B. \
„Vogler Ordner“, ohne das Wort „Bereich:“); sonst "".
- `beschreibung`: ein Satz, was auf der Seite ist (für die Prüfliste; z. B. „Seite 2 einer \
Beitragsrechnung mit Zahlungsplan“). Bei `leer`/`sichtschutz` kurz, was zu sehen ist."""

    def system_text(self) -> str:
        return "\n\n".join((self.PURPOSE, TRANSCRIPT_RULES, self.PAGE_TRANSCRIPT, self.PAGE_RULES))

    @staticmethod
    def user_text(hint: str = "") -> str:
        lines = ["Lies diese Seite: schreib sie vollständig ab und fülle die Felder."]
        if hint:
            lines.append(f"Hinweis der lokalen Vorprüfung (kann falsch sein, das Bild gilt): {hint}")
        return "\n".join(lines)

    @classmethod
    def schema(cls) -> dict:
        text = {"type": "string"}
        tri = {"type": "string", "enum": ["ja", "nein", "unklar"]}
        number = {"type": ["integer", "null"]}
        properties = {
            "transkript": text,
            "art": {"type": "string", "enum": list(cls.ARTS)},
            "drehung": {"type": "integer", "enum": [0, 90, 180, 270]},
            "dokumentart": text,
            "absender": text,
            "empfaenger": text,
            "datum": text,
            "zeitraum": text,
            "titel": text,
            "formular": text,
            "bezug": text,
            "referenzen": {"type": "array", "items": {
                "type": "object", "properties": {"art": text, "wert": text},
                "required": ["art", "wert"], "additionalProperties": False}},
            "seitenangabe": text,
            "seite": number,
            "seiten_gesamt": number,
            "anfang": tri,
            "ende": tri,
            "anschluss_oben": text,
            "anschluss_unten": text,
            "kopie": {"type": "boolean"},
            "stuecke": {"type": "integer"},
            "handschrift": {"type": "boolean"},
            "lesbarkeit": {"type": "string", "enum": list(cls.LEGIBILITY)},
            "kuerzel": text,
            "bereich_text": text,
            "beschreibung": text,
        }
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}
