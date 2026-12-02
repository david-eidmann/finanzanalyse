"""The prompt and answer schema of the header-only call: the text of a document was extracted on this
machine (TranscriptionRequest.extracted - a local reader, later also a mail body); the API only fills
the header fields, the transcript is that text.

Shared with the transcript prompt (TranscriptionPrompt, the one place of these parts): the field
rules, the tag rules, the tag list, the hint lines and the schema fields besides `transkript`. Own:
the purpose (system, static and cached like the transcript's) and the user text - ONE text block with
file name, the type's label (FileTypes), today, the hints, what the extracted text is (the note of the
type's reader in NOTES, else EXTRACTION_NOTE), and the first HEADER_TEXT_CHARS characters of the text,
cut at a line end; a cut text ends with a line that says so. The note sits in the user text, so the
cached system text stays the same for every type. A text whose newest part is last
(ExtractedText.newest_last: a mail conversation) is shown by its END instead (tail, cut at a heading or
line start; the cut line in front, the sidecar note says 'aus den letzten N von M Zeichen').

VERSION goes into the sidecar ([transkription] prompt_version) of a document made by this call; it is
counted apart from the transcript prompt's (101 = header prompt, wording 1; 102 = the note for mail
conversations). Raise it whenever the wording or the schema changes.

Size of the call (next to the prompt, for the cost estimate - CostEstimate.header uses them, nothing
else does its own sums): INPUT_OVERHEAD_TOKENS (system text with a tag catalogue, schema, frame of the
user text), CHARS_PER_TOKEN for the extracted text (German with numbers and table syntax), the fixed
OUTPUT_TOKENS of an answer (the header JSON plus thinking), MAX_TOKENS the limit of the call (a header
with a large margin; reaching it is the ordinary truncated error)."""
from __future__ import annotations

import math
from decimal import Decimal

from ..filetypes.file_types import FileTypes
from ..localtext.extracted_text import ExtractedText
from .transcription_prompt import FIELD_RULES, TAG_RULES, TranscriptionPrompt
from .transcription_request import TranscriptionRequest

HEADER_PURPOSE = """\
Du füllst für das private Papierarchiv von Gunnar die Angaben über ein Dokument aus. Gunnar führt keine \
Ablage: das Archiv ist die einzige durchsuchbare Fassung seiner Unterlagen, gesucht wird darin oft Jahre \
später. Diesmal liest du kein Papier, sondern den Text, den ein Programm aus einer Datei ausgelesen hat \
(Word, Excel, Präsentation, CSV-Tabelle, Webseite, Kalendereintrag …). Dieser Text wird vollständig als \
Abschrift abgelegt – du schreibst ihn nicht ab, du leitest nur die Angaben daraus ab. Wo unten vom \
Papier die Rede ist, ist dieser Text gemeint. Fehlt in den Angaben eine Frist, ein Betrag oder eine \
Vertragsnummer, oder steht dort etwas, das nicht im Text steht, verpasst Gunnar eine Zahlung oder eine \
Frist, ohne es zu merken: eine ehrlich leere Angabe ist besser als eine plausible Vermutung."""

EXTRACTION_NOTE = """\
Den folgenden Text hat ein Programm auf Gunnars Rechner aus dieser Datei ausgelesen. Zahlen aus Tabellen \
sind Rohwerte mit Dezimalpunkt (1234.5 bedeutet 1.234,50), Daten stehen als JJJJ-MM-TT, die Zeilen \
`<!-- Blatt N: Name -->` und `<!-- Folie N -->` markieren Tabellenblätter und Folien. Schreib nichts ab, \
fülle nur die Felder."""

MAIL_CONVERSATION_NOTE = """\
Den folgenden Text hat ein Programm auf Gunnars Rechner aus seinem Postfach zusammengestellt: einen \
Mail-Schriftwechsel, die Mails nach Datum geordnet, jede mit einer Überschrift `## Mail N von M - Datum` \
und den Zeilen Von, An, Betreff und Anhänge. Text, der schon in einer früheren Mail steht (Zitate), ist \
weggelassen; die Zeile `[… N Zeilen ausgelassen …]` steht an seiner Stelle. Mails mit der Zeile \
„Von Gunnar gesendet.“ hat Gunnar selbst geschrieben. Fülle die Felder für den Vorgang als Ganzes: \
`absender` ist die Gegenseite, nie Gunnar; `datum` ist das Datum der letzten Mail; der Titel sagt, worum \
es geht und wie der Stand ist; die Zusammenfassung erzählt Verlauf und Ergebnis; `faellig`, `frist`, \
`frist_text` und `handlungsbedarf` nur für das, was nach der letzten Mail noch offen ist. Schreib nichts \
ab, fülle nur die Felder."""

NOTES = {"mailtext": MAIL_CONVERSATION_NOTE}     # FileType.reader -> note; every other type: EXTRACTION_NOTE


class HeaderPrompt:
    VERSION = 103        # 103: wichtigkeit and kategorie
    HEADER_TEXT_CHARS = 60_000
    MAX_TOKENS = 16_000
    INPUT_OVERHEAD_TOKENS = 4_000
    CHARS_PER_TOKEN = Decimal("2.5")
    OUTPUT_TOKENS = 2_000

    def __init__(self, known_tags: tuple[tuple[str, str], ...] = (), classification=None):
        self._shared = TranscriptionPrompt(known_tags, classification)

    def system_text(self) -> str:
        return "\n\n".join((HEADER_PURPOSE, FIELD_RULES, TAG_RULES, self._shared.tag_list(), *self._shared.guide()))

    def user_text(self, request: TranscriptionRequest) -> str:
        extracted = self._extracted(request)
        label = FileTypes.of(request.path).label or "Datei"
        lines = [f"Dokument: {request.file_name} ({label}). Heute ist der {request.today.isoformat()}."]
        lines.extend(TranscriptionPrompt.hint_lines(request.hints))
        lines += [self.note(request), "", "Text der Datei:", ""]
        cut = [f"[… gekürzt: die {self._which(extracted)} {self._count(self.sent_chars(extracted))} von "
               f"{self._count(extracted.total_chars)} Zeichen]"] if self.seen_part(extracted) else []
        shown = [self.shown_of(extracted).rstrip("\n")]
        if cut and extracted.newest_last:
            lines += cut + [""] + shown           # the cut line where the text is missing: in front
        else:
            lines += shown + ([""] + cut if cut else [])
        return "\n".join(lines)

    @staticmethod
    def note(request: TranscriptionRequest) -> str:
        """what the extracted text is: the note of the file's reader, EXTRACTION_NOTE for every other type"""
        return NOTES.get(FileTypes.of(request.path).reader, EXTRACTION_NOTE)

    def schema(self) -> dict:
        return TranscriptionPrompt.object_schema(self._shared.classified(TranscriptionPrompt.header_properties()))

    # --- the part of the text the call sees ---------------------------------------------------
    @classmethod
    def shown(cls, text: str) -> str:
        """the first HEADER_TEXT_CHARS characters of text, cut at the last line end inside them (at
        the limit itself when that part has no line end)"""
        if len(text) <= cls.HEADER_TEXT_CHARS:
            return text
        cut = text.rfind("\n", 0, cls.HEADER_TEXT_CHARS)
        return text[:cut if cut > 0 else cls.HEADER_TEXT_CHARS]

    @classmethod
    def tail(cls, text: str) -> str:
        """the last HEADER_TEXT_CHARS characters of text at most, beginning at a line start: at the first
        heading line ('## ' - a mail of a conversation) inside them, else at the first line start (at the
        limit itself when that part has no line end)"""
        if len(text) <= cls.HEADER_TEXT_CHARS:
            return text
        start = len(text) - cls.HEADER_TEXT_CHARS
        heading = text.find("\n## ", start - 1)
        line = text.find("\n", start - 1)
        if heading >= 0:
            return text[heading + 1:]
        return text[line + 1:] if 0 <= line < len(text) - 1 else text[start:]

    @classmethod
    def shown_of(cls, extracted: ExtractedText) -> str:
        """the part of the text the call sees: its end for a text whose newest part is last
        (ExtractedText.newest_last - a mail conversation), else its beginning"""
        return cls.tail(extracted.text) if extracted.newest_last else cls.shown(extracted.text)

    @classmethod
    def sent_chars(cls, extracted: ExtractedText) -> int:
        return len(cls.shown_of(extracted))

    @classmethod
    def seen_part(cls, extracted: ExtractedText) -> bool:
        """the call sees only a part of the document's text (cut here, or already by the reader)"""
        return cls.sent_chars(extracted) < extracted.total_chars

    @classmethod
    def notes(cls, extracted: ExtractedText) -> tuple[str, ...]:
        """the notes in front of the stored transcript: the reader's, and when the call saw only a part
        of the text, which part the header was made from"""
        if not cls.seen_part(extracted):
            return extracted.notes
        return extracted.notes + (f"Kopfdaten (Titel, Datum, Betrag, Schlagwörter) aus den {cls._which(extracted)} "
                                  f"{cls._count(cls.sent_chars(extracted))} von "
                                  f"{cls._count(extracted.total_chars)} Zeichen erstellt.",)

    # --- size of the call (cost estimate) --------------------------------------------------------
    @classmethod
    def input_tokens(cls, chars: int) -> int:
        """the estimated input tokens of a header call on a text of `chars` characters"""
        sent = min(max(0, chars), cls.HEADER_TEXT_CHARS)
        return cls.INPUT_OVERHEAD_TOKENS + math.ceil(Decimal(sent) / cls.CHARS_PER_TOKEN)

    @staticmethod
    def _which(extracted: ExtractedText) -> str:
        return "letzten" if extracted.newest_last else "ersten"

    @staticmethod
    def _count(n: int) -> str:
        return f"{n:,}".replace(",", ".")

    @staticmethod
    def _extracted(request: TranscriptionRequest) -> ExtractedText:
        if request.extracted is None:
            raise ValueError(f"{request.file_name}: header prompt without extracted text")
        return request.extracted
