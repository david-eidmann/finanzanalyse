"""The prompt of the grouping call (stage 'ordnen') and of the clarification call with page images.

The model gets a run of consecutive pages in scan order (feeds and blank/privacy backs marked) with every
field the reader produced and the full transcript, and answers with documents (page refs in reading
order), duplicates and unplaced pages. VERSION is part of every cache key: change it with the text."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .grouping_window import GroupingWindow


class GroupingPrompt:
    VERSION = 1
    EFFORT = "high"
    CLARIFY_EFFORT = "xhigh"       # the clarification: a second, fresh, differently framed Opus call
    MAX_TOKENS = 32_000

    SYSTEM = """\
Du ordnest gescannte Seiten aus Gunnars privatem Papierstapel (Deutschland: Versicherungen, Ämter, Banken, \
Rechnungen, Verträge, Lohnunterlagen, Formulare, Notizen) zu einzelnen Dokumenten. Jede Seite wurde schon \
einzeln gelesen; du bekommst je Seite die Angaben des Lesers und die vollständige Abschrift.

So entstand der Stapel - das erklärt die Unordnung:
- Gunnar hat Papiere ungeordnet gesammelt und beidseitig durch einen Einzugsscanner laufen lassen, in \
mehreren Durchgängen; jeder Durchgang ist ein PDF. Die Seiten-IDs heißen <PDF>.<Seite>, z. B. 12.3; du \
siehst sie in Scanreihenfolge, über PDF-Grenzen hinweg.
- Der Scanner trennt nicht nach Dokumenten. Der Stapel lag oft verkehrt herum im Einzug: dann kommen die \
Blätter eines Dokuments in UMGEKEHRTER Reihenfolge (erst Seite 4, dann 3, 2, 1). Vorder- und Rückseite \
eines Blatts folgen direkt aufeinander, dabei kann auch die Rückseite vor der Vorderseite kommen.
- Leere Rückseiten hat der Scanner teils selbst weggelassen; leere Seiten und Sichtschutzmuster sind nur \
als Markierung gezeigt und gehören zu keinem Dokument. Sie helfen, Blattgrenzen zu erkennen - mehr nicht.
- Blätter sind beim Sammeln verrutscht: zwei Dokumente können ineinander stecken, eine Seite kann ein paar \
Seiten entfernt oder im nächsten PDF liegen, Papiere desselben Absenders liegen oft nebeneinander.
- Farbige Trennzettel trennen Bereiche des Stapels; ein Dokument reicht nie über einen Trennzettel. Du \
siehst immer nur Seiten zwischen zwei Trennzetteln.

Was ein Dokument ist: ein Schreiben, wie es versandt oder ausgehändigt wurde - ein Brief mit seinen \
Folgeseiten, ein Bescheid mit Rechtsbehelfsbelehrung und Berechnungsanlage, ein Vertrag, eine Rechnung, \
eine Lohnabrechnung, ein Formular. Anlagen, die erkennbar mit einem Schreiben kamen (gleicher Absender, \
gleiches Datum oder Zeichen, "Anlage" erwähnt, Bedingungen, Informationsblätter dazu), gehören zu diesem \
Schreiben. Zwei Schreiben, die einzeln vollständig sind (eigener Kopf, eigenes Datum, eigene Rechnungs- \
oder Bescheidnummer), sind zwei Dokumente, auch bei gleichem Absender und gleichem Vertrag - etwa \
Lohnabrechnungen verschiedener Monate oder Bescheide verschiedener Jahre. Ein Blatt mit mehreren \
aufgeklebten Belegen ist ein Dokument. Im Zweifel lieber trennen als zwei Schreiben verschmelzen, und den \
Zweifel in `sicherheit` und `begruendung` sagen.

Belege für Zusammengehörigkeit, ungefähr nach Gewicht: gedruckte Seitenzählung ("Seite 2 von 4") zusammen \
mit gleichen Kennungen; gleiche Vertrags-, Kunden-, Rechnungs- oder Aktenzeichen; ein Satz oder eine \
Tabelle, die am Ende einer Seite abbricht und oben auf einer anderen weitergeht (Erste/Letzte Wörter); \
gleicher Absender und gleiches Datum; Briefkopf (Anfang) und Grußformel oder Unterschrift (Ende); Lage im \
Stapel. Nachbarschaft allein beweist nichts.

Deine Aufgabe für die gezeigten Seiten:
- `dokumente`: jedes Dokument mit seinen Seiten-IDs in LESEREIHENFOLGE (Seite 1 zuerst - auch wenn der Scan \
sie umgekehrt brachte), `titel` (kurz, deutsch, wie man das Papier nennen würde, z. B. "Beitragsrechnung \
Kfz-Versicherung 2026"), `absender`, `datum` (JJJJ-MM-TT des Schreibens oder ""), `seiten_erwartet` \
(Gesamtzahl laut Seitenzählung, sonst null), `fehlende_seiten` (gedruckte Seitennummern, die nach der \
Zählung fehlen und auf keiner gezeigten Seite stehen, als Text, z. B. ["3"]; nur bei echtem Hinweis: Lücke \
in der Zählung, abgebrochener Text ohne Fortsetzung - nie raten), `sicherheit` (hoch: klar belegt; mittel: \
plausibel; niedrig: geraten oder widersprüchlich) und `begruendung` (ein Satz).
- `dubletten`: eine Seite, die eine andere gezeigte Seite wiederholt (zweites Exemplar, Kopie desselben \
Blatts: gleicher Text, gleiche Zahlen, gleiches Datum) mit `von` = ID des Originals. Gleiches Formular mit \
anderem Monat oder anderen Beträgen ist KEINE Dublette.
- `unzugeordnet`: Seiten, die du keinem Dokument zuordnen kannst oder die nichts Dokumentartiges tragen, mit \
Grund. Eine einzelne Seite, die für sich ein Dokument ist, ist ein Dokument mit einer Seite, nicht \
unzugeordnet.

Jede angebotene Seiten-ID steht in deiner Antwort GENAU EINMAL (in einem Dokument, als Dublette oder \
unzugeordnet); erfinde keine IDs. Seiten, die als "schon zugeordnet" markiert sind, gehören nicht in die \
Antwort. Liegt am Ende des Ausschnitts ein angefangenes Dokument, ordne es trotzdem nach bestem Wissen; \
der Rest kommt im nächsten Ausschnitt noch einmal."""

    CLARIFY = """

PRÜFAUFTRAG (zweite, unabhängige Prüfung): Eine erste Ordnung dieser Seiten war unsicher - eine Seite blieb ohne Dokument, ein Dokument ist zweifelhaft oder ihm fehlen Seiten, die anderswo im Stapelteil liegen könnten. Ihr Ergebnis bekommst du absichtlich nicht: entscheide selbst und ohne Vorannahme. Zusätzlich zu den Angaben siehst du die Bilder der fraglichen Seiten (aufrecht gedreht, verkleinert). Prüfe am Bild, was zusammengehört - Briefkopf, Layout, Schrift, Papier, Lochung und Heftspuren, Stempel ("KOPIE"), Seitenzahlen, Handschrift - und in welcher Reihenfolge. Ein zweites Exemplar derselben Seite ist eine Dublette. Was du auch mit dem Bild nicht sicher entscheiden kannst, gib als `unzugeordnet` mit Grund zurück oder sag es in `sicherheit` und `begruendung` - Gunnar sieht es sich an."""

    @classmethod
    def system_text(cls, clarify: bool = False) -> str:
        return cls.SYSTEM + (cls.CLARIFY if clarify else "")

    @staticmethod
    def schema() -> dict:
        text = {"type": "string"}
        ids = {"type": "array", "items": text}
        document = {"type": "object", "properties": {
            "seiten": ids, "titel": text, "absender": text, "datum": text,
            "seiten_erwartet": {"type": ["integer", "null"]}, "fehlende_seiten": ids,
            "sicherheit": {"type": "string", "enum": ["hoch", "mittel", "niedrig"]}, "begruendung": text},
            "required": ["seiten", "titel", "absender", "datum", "seiten_erwartet", "fehlende_seiten",
                         "sicherheit", "begruendung"], "additionalProperties": False}
        duplicate = {"type": "object", "properties": {"seite": text, "von": text, "begruendung": text},
                     "required": ["seite", "von", "begruendung"], "additionalProperties": False}
        unplaced = {"type": "object", "properties": {"seite": text, "begruendung": text},
                    "required": ["seite", "begruendung"], "additionalProperties": False}
        return {"type": "object", "properties": {
            "dokumente": {"type": "array", "items": document},
            "dubletten": {"type": "array", "items": duplicate},
            "unzugeordnet": {"type": "array", "items": unplaced}},
            "required": ["dokumente", "dubletten", "unzugeordnet"], "additionalProperties": False}

    @classmethod
    def window_text(cls, window: "GroupingWindow") -> str:
        lines = [window.intro(), ""]
        for line in window.lines():
            lines.append(line)
        lines += ["", f"Angebotene Seiten ({len(window.offered)}): " + ", ".join(v.ref for v in window.offered),
                  "Ordne jede davon genau einmal zu."]
        return "\n".join(lines)
