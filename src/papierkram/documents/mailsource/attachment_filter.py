"""Which attachments of a mail go into the archive - judged by the one table of file types
(FileTypes.of_attachment: the attachment's extension or, failing a known one, its content type):

- documents (PDF, .txt, every type whose text is read locally: docx, xlsx, xls, csv, html, ics, ...)
  and archives (zip: staged as a file, the intake unpacks it) are wanted;
- JPEG/PNG only when images are asked for (--bilder) and only from a minimum size (most mail images
  are logos and signatures); one not asked for from the minimum size on selects its mail all the
  same, so it is listed ('bild', the way in: --bilder);
- a type left out on purpose (FileCategory.LEFT_OUT: signatures, contact cards, program files,
  GIF/ICO decoration) is skipped with the table's reason ('keine_unterlage', 'bild');
- a type nothing here can read (UNSUPPORTED: tiff, rtf, eml, unknown, ...) is skipped as 'anderer Typ'
  ('dateityp'), with the table's hint how the file gets in.
A wanted attachment without a matching extension gets the one of its content type in staging
(staged_name).

Shop boilerplate by attachment name (BoilerplateNames, [beipack] of regeln/archivquellen.toml: AGB,
Widerruf, Datenschutz, Terms of Service) is skipped with the reason BOILERPLATE - only an otherwise
wanted attachment, of any wanted type, and not when boilerplate is None (--mit-beipack).

Gunnar's own hold-back by attachment name (--ohne-anhang MUSTER: a matching name is left out;
--nur-anhang MUSTER: a name matching no pattern is left out; a ZIP is held back whole by --ohne-anhang
(its members cannot be checked) and taken by --nur-anhang only when its own name matches; fnmatch on the NFC-normalised, casefolded
name; both together are an error) is judged last, only for an attachment that would be taken otherwise:
reason HELD_BACK, text from held_back().

The same rule judges the index's attachment list (before a mail is read at all: which mails are
selected, see selects) and the extracted files (after): reason() returns None for a wanted
attachment, else why it is skipped (the group the report counts); not_filed() gives its class and
text on the list 'nicht aufgenommen'."""
from __future__ import annotations

from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..intake.boilerplate_names import BoilerplateNames
from ..intake.source_rules import SourceRules
from ..notfiled.not_filed_reason import NotFiledReason
from .mail_source_error import MailSourceError


class AttachmentFilter:
    DEFAULT_IMAGE_MIN_KB = 30
    # skip reasons = groups the report counts
    OTHER_TYPE, IMAGE_NOT_ASKED, SMALL_IMAGE = "anderer Typ", "Bild (nur mit --bilder)", "kleines Bild"
    NOT_PAPERWORK, DECORATION = "keine Unterlage", "Grafik (Logo, Dekoration)"
    BOILERPLATE = BoilerplateNames.LABEL      # reported by name as its own group, not with the counts above
    HELD_BACK = "zurückgehalten (--ohne-anhang/--nur-anhang)"   # Gunnar's own pattern; its own group in the report
    # a LEFT_OUT type's reason code (FileTypes) -> its group
    LEFT_OUT_GROUPS = {FileTypes.NOT_PAPERWORK: NOT_PAPERWORK, FileTypes.IMAGE: DECORATION}
    # the groups judged by the type alone: their list text is the table's refusal (with its hint)
    TYPE_GROUPS = (OTHER_TYPE, *LEFT_OUT_GROUPS.values())
    # the verdicts that make a mail worth looking at (selects); an image not asked for only from the
    # minimum size (a photographed letter, not a logo)
    SELECTING = (None, BOILERPLATE, OTHER_TYPE, HELD_BACK, IMAGE_NOT_ASKED)
    # skip reason -> its class on the list 'nicht aufgenommen'
    NOT_FILED = {OTHER_TYPE: NotFiledReason.of_code(FileTypes.FILE_TYPE), IMAGE_NOT_ASKED: NotFiledReason.IMAGE,
                 SMALL_IMAGE: NotFiledReason.IMAGE, BOILERPLATE: NotFiledReason.BOILERPLATE,
                 HELD_BACK: NotFiledReason.HELD_BACK,
                 **{group: NotFiledReason.of_code(code) for code, group in LEFT_OUT_GROUPS.items()}}

    def __init__(self, images: bool = False, image_min_kb: int = DEFAULT_IMAGE_MIN_KB,
                 boilerplate: BoilerplateNames | None = None, without: tuple[str, ...] = (),
                 only: tuple[str, ...] = ()):
        if image_min_kb < 0:
            raise MailSourceError(f"--bild-min-kb {image_min_kb}: 0 oder mehr erwartet")
        self.images = images
        self.image_min_bytes = image_min_kb * 1000       # kB as in the reports (1000 bytes)
        self.boilerplate = boilerplate
        if without and only:
            raise MailSourceError("--ohne-anhang und --nur-anhang schließen sich aus - nur eines von beiden angeben")
        self.without = tuple(without)
        self.only = tuple(only)

    def reason(self, name: str, content_type: str, size: int) -> str | None:
        """None: wanted; else the skip reason (one of the groups above)"""
        file_type = FileTypes.of_attachment(name, content_type)
        if not file_type.is_wanted:
            if file_type.category == FileCategory.LEFT_OUT:
                return self.LEFT_OUT_GROUPS.get(file_type.reason, self.NOT_PAPERWORK)
            return self.OTHER_TYPE
        if file_type.is_image:
            if not self.images:
                return self.IMAGE_NOT_ASKED
            if size < self.image_min_bytes:
                return self.SMALL_IMAGE
        if self.boilerplate is not None and self.boilerplate.match(name) is not None:
            return self.BOILERPLATE
        if self.held_back(name, content_type) is not None:
            return self.HELD_BACK
        return None

    def held_back(self, name: str, content_type: str = "") -> str | None:
        """why Gunnar's --ohne-anhang / --nur-anhang leaves this attachment out (flag and pattern), else None.
        The members of a ZIP are never seen by the patterns (the intake unpacks it afterwards): with
        --ohne-anhang every ZIP is held back whole (fail closed); with --nur-anhang a ZIP is taken only when
        its own name matches (an explicit choice: all its members go in)"""
        if self.without and FileTypes.of_attachment(name, content_type).category == FileCategory.ARCHIVE:
            return (f"--ohne-anhang {' '.join(self.without)}: ZIP-Inhalt nicht prüfbar - von Hand entpacken "
                    "oder in einem Lauf ohne diese Option aufnehmen")
        if self.without:
            pattern = SourceRules.matches(name, self.without)
            return None if pattern is None else f"--ohne-anhang {pattern}"
        if self.only and SourceRules.matches(name, self.only) is None:
            return f"--nur-anhang {' '.join(self.only)}: nicht gewählt"
        return None

    def selects(self, attachments: list[dict]) -> bool:
        """a mail is looked at when at least one attachment of the index's list is wanted, boilerplate
        (reported and listed as 'beipack'), of a type nothing reads (UNSUPPORTED: a possible paper,
        listed as 'dateityp' with the hint), held back by Gunnar's pattern, or an image not asked for
        from the minimum size on (a photographed letter: listed as 'bild', taken with --bilder) - a
        possible paper must never vanish without a trace. A mail whose attachments are all left out on
        purpose (logos, signatures, contact cards: GIF/ICO, .p7s, .vcf) or images below the minimum
        size (logos and signature images, also with --bilder) is not looked at and leaves no list entry"""
        return any(self._selecting(a) for a in attachments)

    def _selecting(self, attachment: dict) -> bool:
        reason = self.reason(attachment["filename"], attachment["content_type"], attachment["size"])
        if reason == self.IMAGE_NOT_ASKED:
            return (attachment["size"] or 0) >= self.image_min_bytes
        return reason in self.SELECTING

    def not_filed(self, name: str, content_type: str, reason: str) -> tuple[NotFiledReason, str]:
        """a skipped attachment on the list 'nicht aufgenommen': its class and the text - for a type
        reason the table's sentence (why left out, or how the file gets in), else the skip reason"""
        if reason in self.TYPE_GROUPS:
            return self.NOT_FILED[reason], FileTypes.of_attachment(name, content_type).refusal(name)
        if reason == self.HELD_BACK:
            return self.NOT_FILED[reason], self.held_back(name, content_type) or reason
        return self.NOT_FILED[reason], reason

    @staticmethod
    def staged_name(name: str, content_type: str) -> str:
        """the name with the extension of its type: unchanged when it has it, else the content type's
        extension added ('Rechnung' + application/pdf -> 'Rechnung.pdf')"""
        file_type = FileTypes.of_attachment(name, content_type)
        if not file_type.extension or name.casefold().endswith(file_type.extension):
            return name
        return name + file_type.extension
