"""Old PowerPoint presentations (.ppt/.pps, PowerPoint 97-2003): the text of every slide, in order.

The current state of the file is found as PowerPoint finds it (MS-PPT 2.1.2): 'Current User' ->
the newest UserEditAtom -> the persist directories of it and of every older edit (the newer entry of
an id wins) -> the DocumentContainer. Its SlideListWithText (instance 0) gives the slides in order and
the placeholder texts of each; the slide's own container adds the texts of its free text boxes.
Per slide the marker PartMarkers.slide(n), then its text lines (paragraph mark and vertical tab ->
line end), then its speaker notes under 'Notizen:' (as in the pptx reader: the text atoms of the
Notes container whose notes id the slide's SlideAtom names - the notes list, SlideListWithText
instance 2, maps that id to the persist id); a slide with neither is '[kein Text auf dieser
Folie]'. Tables: an old ppt table is a group of cell shapes, each with
its own text box - their texts come out as lines of the slide, the table structure is not reachable
without the drawing geometry, so a ppt gives no table_heads (the bank rule sees the text only). parts = slides.

Fail closed: an encrypted file -> PasswordProtectedDocumentError; a chain or offset that does not add
up, or an older format -> UnreadableDocumentError with the way in; no text at all -> 'enthält keinen
lesbaren Text (nur Bilder?) - als PDF speichern und neu einwerfen'."""
from __future__ import annotations

import re
import struct
from pathlib import Path

from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .ole_compound_file import OleCompoundFile
from .ole_refusal import OleRefusal
from .part_markers import PartMarkers
from .ppt_record import PptRecord
from .ppt_records import PptRecords


class PptReader(LocalTextReader):
    HINT = "in PowerPoint als .pptx oder PDF speichern und neu einwerfen"
    STREAM, CURRENT_USER = "PowerPoint Document", "Current User"
    TOKEN_PLAIN, TOKEN_ENCRYPTED = 0xE391C05F, 0xF3D1C4DF
    USER_EDIT, PERSIST_DIRECTORY, DOCUMENT, SLIDE = 0x0FF5, 0x1772, 0x03E8, 0x03EE
    SLIDE_LIST, SLIDE_PERSIST = 0x0FF0, 0x03F3
    SLIDE_ATOM, NOTES, NOTES_ID_OFFSET, NOTES_LIST = 0x03EF, 0x03F0, 16, 2
    TEXT_CHARS, TEXT_BYTES, CRYPT_SESSION = 0x0FA0, 0x0FA8, 0x2F14
    NO_TEXT = "[kein Text auf dieser Folie]"
    SLIDE_NUMBER = "*"  # the text of a slide-number placeholder (left out, as in the pptx reader)

    def read(self, path: Path) -> ExtractedText:
        refusal = OleRefusal(path.name, self.HINT)
        ole = OleCompoundFile(path.read_bytes(), refusal)
        if ole.has("EncryptedSummary"):
            raise refusal.password()
        if not ole.has(self.STREAM) or not ole.has(self.CURRENT_USER):
            raise refusal.unreadable("keine PowerPoint-Präsentation ab Version 97 (Teile fehlen)")
        records = PptRecords(ole.read(self.STREAM), refusal)
        try:
            persist, document_ref = self._persist_directory(ole.read(self.CURRENT_USER), records, refusal)
        except struct.error as error:
            raise refusal.unreadable("Datei beschädigt (Verzeichnis der Folien abgeschnitten)") from error
        document = self._object(records, persist, document_ref, self.DOCUMENT, refusal)
        slides = self._slides(records, document, refusal)
        notes_pages = self._notes_pages(records, document, refusal)
        builder = ExtractedTextBuilder(path.name)
        any_text = False
        for number, (slide_ref, texts) in enumerate(slides, start=1):
            slide = self._object(records, persist, slide_ref, self.SLIDE, refusal)
            texts = texts + self._texts(records, records.descendants(slide), refusal)
            notes = "\n".join(self._notes(records, persist, notes_pages, slide, refusal))
            builder.text(PartMarkers.slide(number))
            lines = "\n\n".join(text for text in texts if text)
            if lines:
                builder.text(lines)
            if notes:
                builder.text("Notizen:\n" + notes)
            if not (lines or notes):
                builder.text(self.NO_TEXT)
            any_text = any_text or bool(lines or notes)
        if not any_text:
            raise refusal.unreadable("enthält keinen lesbaren Text (nur Bilder?) - als PDF speichern und neu einwerfen")
        return builder.build(parts=len(slides))

    def _persist_directory(self, current_user: bytes, records: PptRecords,
                           refusal: OleRefusal) -> tuple[dict[int, int], int]:
        """persist id -> stream offset of the current state, and the persist id of the document"""
        token, offset = struct.unpack_from("<II", current_user, 12)
        if token == self.TOKEN_ENCRYPTED:
            raise refusal.password()
        if token != self.TOKEN_PLAIN:
            raise refusal.unreadable("Datei beschädigt (Kennung des Benutzerstands fehlt)")
        persist: dict[int, int] = {}
        document_ref, seen = None, set()
        while True:
            if offset in seen:
                raise refusal.unreadable("Datei beschädigt (Bearbeitungsstände laufen im Kreis)")
            seen.add(offset)
            edit = records.at(offset)
            data = records.data(edit)
            if edit.kind != self.USER_EDIT or len(data) < 28:
                raise refusal.unreadable("Datei beschädigt (Bearbeitungsstand fehlt)")
            if len(data) >= 32:
                raise refusal.password()
            last_edit, directory_offset, reference = struct.unpack_from("<III", data, 8)
            document_ref = reference if document_ref is None else document_ref
            self._read_directory(records, directory_offset, persist, refusal)
            if last_edit == 0:
                return persist, document_ref
            offset = last_edit

    def _read_directory(self, records: PptRecords, offset: int, persist: dict[int, int],
                        refusal: OleRefusal) -> None:
        directory = records.at(offset)
        if directory.kind != self.PERSIST_DIRECTORY:
            raise refusal.unreadable("Datei beschädigt (Verzeichnis der Objekte fehlt)")
        data = records.data(directory)
        position = 0
        while position < len(data):
            info = struct.unpack_from("<I", data, position)[0]
            first, count = info & 0xFFFFF, info >> 20
            offsets = struct.unpack_from(f"<{count}I", data, position + 4)
            for index, value in enumerate(offsets):
                persist.setdefault(first + index, value)
            position += 4 + 4 * count

    def _object(self, records: PptRecords, persist: dict[int, int], reference: int, kind: int,
                refusal: OleRefusal) -> PptRecord:
        if reference not in persist:
            raise refusal.unreadable(f"Datei beschädigt (Objekt {reference} fehlt)")
        record = records.at(persist[reference])
        if record.kind != kind or not record.container:
            raise refusal.unreadable(f"Datei beschädigt (Objekt {reference} hat die falsche Art)")
        return record

    def _notes(self, records: PptRecords, persist: dict[int, int], notes_pages: dict[int, int],
               slide: PptRecord, refusal: OleRefusal) -> list[str]:
        """the texts of the slide's notes page (SlideAtom.notesIdRef -> the notes list's persist id ->
        NotesContainer); [] without one"""
        for child in records.children(slide):
            if child.kind != self.SLIDE_ATOM:
                continue
            data = records.data(child)
            if len(data) < self.NOTES_ID_OFFSET + 4:
                raise refusal.unreadable("Datei beschädigt (Folienkopf abgeschnitten)")
            notes_id = struct.unpack_from("<I", data, self.NOTES_ID_OFFSET)[0]
            if notes_id == 0:
                return []
            if notes_id not in notes_pages:
                raise refusal.unreadable(f"Datei beschädigt (Notizseite {notes_id} fehlt in der Liste)")
            notes = self._object(records, persist, notes_pages[notes_id], self.NOTES, refusal)
            return self._texts(records, records.descendants(notes), refusal)
        return []

    def _notes_pages(self, records: PptRecords, document: PptRecord, refusal: OleRefusal) -> dict[int, int]:
        """notes id -> persist id, from the notes list (SlideListWithText instance 2)"""
        pages: dict[int, int] = {}
        for child in records.children(document):
            if child.kind != self.SLIDE_LIST or child.instance != self.NOTES_LIST:
                continue
            for record in records.children(child):
                if record.kind == self.SLIDE_PERSIST:
                    data = records.data(record)
                    if len(data) < 16:
                        raise refusal.unreadable("Datei beschädigt (Verweis auf eine Notizseite abgeschnitten)")
                    reference, notes_id = struct.unpack_from("<I8xI", data)
                    pages[notes_id] = reference
        return pages

    def _slides(self, records: PptRecords, document: PptRecord,
                refusal: OleRefusal) -> list[tuple[int, list[str]]]:
        """(persist id of the slide, its placeholder texts) in presentation order"""
        slides: list[tuple[int, list[str]]] = []
        for child in records.children(document):
            if child.kind != self.SLIDE_LIST or child.instance != 0:
                continue
            for record in records.children(child):
                if record.kind == self.SLIDE_PERSIST:
                    data = records.data(record)
                    if len(data) < 4:
                        raise refusal.unreadable("Datei beschädigt (Verweis auf eine Folie abgeschnitten)")
                    slides.append((struct.unpack_from("<I", data)[0], []))
                elif record.kind in (self.TEXT_CHARS, self.TEXT_BYTES) and slides:
                    slides[-1][1].extend(self._texts(records, [record], refusal))
        return slides

    def _texts(self, records: PptRecords, candidates, refusal: OleRefusal) -> list[str]:
        texts = []
        for record in candidates:
            if record.kind == self.CRYPT_SESSION:
                raise refusal.password()
            if record.kind == self.TEXT_CHARS:
                raw = records.data(record).decode("utf-16-le", "replace")
            elif record.kind == self.TEXT_BYTES:
                raw = records.data(record).decode("latin-1")
            else:
                continue
            text = re.sub(r"[\x00-\x08\x0c-\x1f]", "", raw.replace("\r", "\n").replace("\x0b", "\n")).strip()
            if text and text != self.SLIDE_NUMBER:
                texts.append(text)
        return texts
