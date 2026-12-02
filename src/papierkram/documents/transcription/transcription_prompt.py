"""The prompt and answer schema of the API transcription.

Order matters for the prompt cache: the system text (purpose, fidelity rules, field meanings, the
tag catalogue) is the same for every file of a run and comes first; the per-document text (file
name, today, hints) comes last, after the document block. 'transkript' is the first schema field,
so the model reads and writes down the whole paper before it derives any metadata from it.

VERSION goes into every sidecar ([transkription] prompt_version): raise it whenever the wording
or the schema changes in a way that changes results. A call for a page range (a long document in
parts, RangedTranscriber) differs only in the closing line of the user text: system text, schema
and the document block are the same in every call of the document, so they come from the cache.

FIELD_RULES, TAG_RULES, the tag list (tag_list), the hint lines (hint_lines) and the fields of the
schema besides `transkript` (header_properties) are shared with the header-only call on a locally
extracted text (HeaderPrompt) - they exist only here. KIND_NAMES: the labels of the transcribed
types from the table of file types (FileTypes)."""
from __future__ import annotations

from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..classification.classification_prompt import ClassificationPrompt
from ..classification.classification_rules import ClassificationRules
from .page_markers import PageMarkers
from .transcription_hints import TranscriptionHints
from .transcription_request import TranscriptionRequest

PURPOSE = """\
Du schreibst Dokumente für das private Papierarchiv von Gunnar ab. Gunnar führt keine Ablage: deine \
Abschrift ist die einzige durchsuchbare Fassung seiner Post – Versicherungen, Rechnungen, Bescheide von \
Ämtern, Steuer, KfW, Grundsteuer, Abwasser, Vereinspost, Unterlagen seiner Staudengärtnerei und von \
CORAmaps. Das Original bleibt daneben liegen, aber gesucht und gelesen wird in deiner Abschrift, oft \
Jahre später. Fehlt dort eine Frist, ein Betrag oder eine Vertragsnummer, oder steht dort etwas, das \
nicht auf dem Papier steht, verpasst Gunnar eine Zahlung oder eine Frist, ohne es zu merken. Darum \
zählen Vollständigkeit und Wörtlichkeit mehr als Lesbarkeit, und eine ehrlich markierte Lücke ist \
besser als eine plausible Vermutung."""

TRANSCRIPT_RULES = """\
## Die Abschrift (Feld `transkript`)

Lies das ganze Dokument und schreibe es vollständig ab, bevor du an die übrigen Felder gehst – sie \
werden aus der Abschrift abgeleitet.

- Der gesamte Text, Seite für Seite in der Reihenfolge des Papiers: Briefkopf, Anschriften, Datum, \
Betreff, Anrede, Fließtext, Tabellen, Fußnoten, Kleingedrucktes, Fußzeilen mit Bankverbindung und \
Registerangaben, Rückseiten. Nichts zusammenfassen, kürzen, umformulieren, übersetzen oder \
verbessern; auch Tippfehler bleiben stehen. Wiederkehrende Kopf- und Fußzeilen stehen auf jeder Seite, \
jede andere Zeile genau einmal an ihrer Stelle. Eigene Erläuterungen gehören nicht in die Abschrift – \
was du über das Dokument sagen willst, steht in der Zusammenfassung.
- Jede Seite beginnt mit einer eigenen Zeile `<!-- Seite N -->` (auch Seite 1). Eine leere Seite: \
Marker und `[leere Seite]`.
- Markdown nur, um die Gestalt des Papiers wiederzugeben: Überschriften, wo das Papier welche setzt, \
Absätze als Absätze, Aufzählungen als Listen, Fettdruck nur, wo das Papier hervorhebt.
- Tabellen als Markdown-Tabellen mit allen Zeilen und Spalten; Zahlen, Beträge und Daten genau so, \
wie sie gedruckt sind (`1.234,56 €`, `01.12.2026`). Läuft eine Tabelle über die Seite, geht sie nach \
dem Seitenmarker weiter. Formulare: Feldname und Eintrag, z. B. `Versicherungsnummer: 12 345 678`.
- Handschrift als `[handschriftlich: …]`, Unterschriften als `[Unterschrift]`, Stempel als \
`[Stempel: …]`, Ankreuzfelder als `[x]` / `[ ]`, Logos, Fotos und Grafiken knapp als `[Logo: …]` / \
`[Abbildung: …]`.
- Was du nicht sicher lesen kannst, wird an genau dieser Stelle `[unleserlich]`; bei teilweise \
lesbaren Wörtern das Lesbare und `[unleserlich]` für den Rest. Nie raten, nie ergänzen."""

FIELD_RULES = """\
## Die Angaben über das Dokument

Sie stammen nur aus dem Papier. Was es nicht hergibt, ist `null` (Listen leer) – nicht geschätzt, \
nicht aus Allgemeinwissen ergänzt. Die Hinweise im Auftrag (aus Dateiname, Akte oder von Gunnar) \
sind nur Hinweise: wo das Papier etwas anderes sagt, gilt das Papier. Daten immer als `JJJJ-MM-TT`.

- `datum`: das Datum des Schreibens (Brief-, Rechnungs-, Bescheiddatum) – nicht das Eingangsdatum, \
nicht ein Leistungszeitraum. Nennt das Papier nur Monat und Jahr („im November 2026“), gilt das \
Datum aus den Hinweisen, wenn es in diesen Monat fällt, sonst `null` – nie einen Tag annehmen.
- `absender`: wer das Dokument ausgestellt hat, so wie er sich nennt, ohne Anschrift.
- `titel`: ein kurzer deutscher Titel, der das Dokument unter vielen ähnlichen erkennbar macht, mit \
Gegenstand und Zeitraum (z. B. „Jahresabrechnung Strom 2026“, „Beitragsrechnung Kfz-Versicherung 2027“).
- `kurzname`: 2–5 Wörter für den Dateinamen, Absender zuerst (z. B. „Beispielwerke Jahresabrechnung \
Strom“).
- `zusammenfassung`: 2–3 Sätze für Gunnar: worum es geht und was daraus folgt. Nur hier wird verdichtet.
- `betrag_cent`: der Betrag, um den es geht – Rechnungsbetrag, Nachzahlung, Erstattung, Beitrag, \
Darlehensbetrag – als ganze Zahl in Cent, immer positiv (ob gezahlt oder erstattet wird, sagt die \
Zusammenfassung). Bei mehreren Beträgen der, den Gunnar zahlen muss oder bekommt.
- `faellig`: bis wann ein Betrag zu zahlen ist oder wann er abgebucht wird. Ausrechnen nur, wenn das \
Papier die Regel eindeutig nennt („zahlbar 14 Tage nach Rechnungsdatum“).
- `frist`: bis wann Gunnar etwas anderes als Zahlen tun muss oder kann – Widerspruch, Einspruch, \
Kündigung, Unterlagen einreichen, Rückmeldung, Antrag. Bei mehreren die nächste; alle stehen in \
`frist_text`.
- `frist_text`: die Frist(en) in Worten, nah am Papier (z. B. „Einspruch innerhalb eines Monats nach \
Bekanntgabe“); "" wenn das Papier keine setzt.
- `handlungsbedarf`: was Gunnar heute noch konkret tun muss, kurz und im Imperativ („Nachzahlung bis \
01.12.2026 überweisen“, „Einspruch prüfen“); "" wenn nichts zu tun ist – bei reiner Information, wenn \
eine Lastschrift ohnehin läuft (auch kein „Konto decken“), oder wenn der Anlass vorbei ist. Gunnar \
legt auch Papiere ab, die Jahre alt sind; gemessen am heutigen Datum ist bei ihnen die Zahlung längst \
gelaufen, die Frist verstrichen, das Angebot erledigt. Ein solches Papier soll nicht als offen \
erscheinen: die Fakten (`faellig`, `frist`, `frist_text`) bleiben, `handlungsbedarf` ist "".
- `referenzen`: jede Kennung, unter der Gunnars Vorgang geführt wird – Kundennummer, Vertragsnummer, \
Versicherungsscheinnummer, Rechnungsnummer, Aktenzeichen, Steuernummer, Mandatsreferenz, \
Zählernummer, Darlehensnummer … – `art` so benannt wie auf dem Papier, `wert` zeichengenau. Nicht \
dazu gehören die Register- und Steuernummern des Absenders aus dem Briefkopf oder der Fußzeile."""

TAG_RULES = """\
## Tags

Tags machen das Archiv durchsuchbar und zeigen, was offen ist. Vergib alle, die zutreffen (meist 2–6), \
aus der Liste unten. Ein neues Tag nur, wenn kein vorhandenes den Gesichtspunkt trifft – dann ein \
kurzes, kleingeschriebenes deutsches Wort. Zustände wie `bezahlt` oder `ausstehend` nur, wenn das \
Papier es zeigt."""

NO_TAGS = "Es gibt noch keine Tagliste; vergib kurze, kleingeschriebene deutsche Tags."

KIND_NAMES = {row.media_type: row.label for row in FileTypes.ROWS if row.category == FileCategory.TRANSCRIBED}


class TranscriptionPrompt:
    VERSION = 4          # 4: wichtigkeit and kategorie (regeln/einstufung.toml)

    def __init__(self, known_tags: tuple[tuple[str, str], ...] = (),
                 classification: ClassificationRules | None = None):
        self.known_tags = tuple(known_tags)
        self.classification = classification

    def system_text(self) -> str:
        return "\n\n".join((PURPOSE, TRANSCRIPT_RULES, FIELD_RULES, TAG_RULES, self.tag_list(), *self.guide()))

    def guide(self) -> tuple[str, ...]:
        """the classification block of the system text (rubric and catalogue) when the request classifies"""
        return (self.classification.guide(),) if self.classification is not None else ()

    def classified(self, properties: dict) -> dict:
        """properties plus wichtigkeit and kategorie when the request classifies (ClassificationPrompt)"""
        if self.classification is None:
            return properties
        return {**properties, **ClassificationPrompt.properties(self.classification)}

    def tag_list(self) -> str:
        if not self.known_tags:
            return NO_TAGS
        return "\n".join(f"- `{name}`: {description}" if description else f"- `{name}`"
                         for name, description in self.known_tags)

    def user_text(self, request: TranscriptionRequest, pages: int | None) -> str:
        kind = KIND_NAMES.get(request.media_type, request.media_type)
        size = f", {pages} Seite{'n' if pages != 1 else ''}" if pages else ""
        lines = [f"Dokument: {request.file_name} ({kind}{size}). Heute ist der {request.today.isoformat()}."]
        lines.extend(self.hint_lines(request.hints))
        part = request.page_range
        if part is None:
            lines.append("Schreib das Dokument vollständig ab und fülle die Felder.")
        else:       # only this closing line differs between the calls of one document (cache)
            lines.append(
                f"Dieser Auftrag ist ein Teil: schreib nur die Seiten {part.first} bis {part.last} von {pages} ab – "
                "vollständig, jede mit ihrem Marker mit der Seitenzahl des ganzen Dokuments "
                f"({PageMarkers.marker(part.first)} … {PageMarkers.marker(part.last)}), keine anderen Seiten. "
                f"Die übrigen Felder beschreiben das ganze Dokument (alle {pages} Seiten).")
        return "\n".join(lines)

    @staticmethod
    def hint_lines(hints: TranscriptionHints) -> list[str]:
        if hints.is_empty():
            return []
        lines = ["Hinweise (können falsch sein – das Papier gilt):"]
        if hints.date:
            lines.append(f"- Datum: {hints.date.isoformat()}")
        if hints.title:
            lines.append(f"- Titel: {hints.title}")
        if hints.sender:
            lines.append(f"- Absender: {hints.sender}")
        if hints.tags:
            lines.append(f"- Tags: {', '.join(hints.tags)}")
        if hints.note:
            lines.append(f"- Notiz von Gunnar: {hints.note}")
        return lines

    def schema(self) -> dict:
        transcript = {"type": "string",
                      "description": "vollständige, wörtliche Abschrift als Markdown mit <!-- Seite N -->"}
        return self.object_schema(self.classified({"transkript": transcript, **self.header_properties()}))

    @staticmethod
    def object_schema(properties: dict) -> dict:
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}

    @staticmethod
    def header_properties() -> dict:
        """the fields about the document (everything but `transkript`), in schema order"""
        date_or_null = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}
        text_or_null = {"anyOf": [{"type": "string"}, {"type": "null"}]}
        return {
            "datum": {**date_or_null, "description": "Datum des Schreibens"},
            "absender": {**text_or_null, "description": "Aussteller, ohne Anschrift"},
            "titel": {"type": "string"},
            "kurzname": {"type": "string", "description": "2-5 Wörter, Absender zuerst"},
            "zusammenfassung": {"type": "string", "description": "2-3 Sätze"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "betrag_cent": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "faellig": {**date_or_null, "description": "Zahlungsziel oder Abbuchung"},
            "frist": {**date_or_null, "description": "nächste Frist für eine Handlung"},
            "frist_text": {"type": "string"},
            "handlungsbedarf": {"type": "string"},
            "referenzen": {"type": "array", "items": {
                "type": "object",
                "properties": {"art": {"type": "string"}, "wert": {"type": "string"}},
                "required": ["art", "wert"],
                "additionalProperties": False}},
        }
