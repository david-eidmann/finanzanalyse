"""Which attachments of a mail go into the archive - judged by the one table of file types
(FileTypes.of_attachment: the attachment's extension or, failing a known one, its content type):

- documents (PDF, .txt, every type whose text is read locally: docx, xlsx, xls, csv, html, ics, ...)
  and archives (zip: staged as a file, the intake unpacks it) are wanted;
- JPEG/PNG only when images are asked for (--bilder) and only from a minimum size (most mail images
  are logos and signatures);
- a type left out on purpose (FileCategory.LEFT_OUT: signatures, contact cards, program files,
  GIF/ICO decoration) is skipped with the table's reason ('keine_unterlage', 'bild');
- a type nothing here can read (UNSUPPORTED: tiff, rtf, eml, unknown, ...) is skipped as 'anderer Typ'
  ('dateityp'), with the table's hint how the file gets in.
A wanted attachment without a matching extension gets the one of its content type in staging
(staged_name).

Shop boilerplate by attachment name (BoilerplateNames, [beipack] of regeln/archivquellen.toml: AGB,
Widerruf, Datenschutz, Terms of Service) is skipped with the reason BOILERPLATE - only an otherwise
wanted attachment, of any wanted type, and not when boilerplate is None (--mit-beipack).

The same rule judges the index's attachment list (before a mail is read at all: which mails are
selected, see selects) and the extracted files (after): reason() returns None for a wanted
attachment, else why it is skipped (the group the report counts); not_filed() gives its class and
text on the list 'nicht aufgenommen'."""
from __future__ import annotations

from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..intake.boilerplate_names import BoilerplateNames
from ..notfiled.not_filed_reason import NotFiledReason
from .mail_source_error import MailSourceError


class AttachmentFilter:
    DEFAULT_IMAGE_MIN_KB = 30
    # skip reasons = groups the report counts
    OTHER_TYPE, IMAGE_NOT_ASKED, SMALL_IMAGE = "anderer Typ", "Bild (nur mit --bilder)", "kleines Bild"
    NOT_PAPERWORK, DECORATION = "keine Unterlage", "Grafik (Logo, Dekoration)"
    BOILERPLATE = BoilerplateNames.LABEL      # reported by name as its own group, not with the counts above
    # a LEFT_OUT type's reason code (FileTypes) -> its group
    LEFT_OUT_GROUPS = {FileTypes.NOT_PAPERWORK: NOT_PAPERWORK, FileTypes.IMAGE: DECORATION}
    # the groups judged by the type alone: their list text is the table's refusal (with its hint)
    TYPE_GROUPS = (OTHER_TYPE, *LEFT_OUT_GROUPS.values())
    # the verdicts that make a mail worth looking at (selects)
    SELECTING = (None, BOILERPLATE, OTHER_TYPE)
    # skip reason -> its class on the list 'nicht aufgenommen'
    NOT_FILED = {OTHER_TYPE: NotFiledReason.of_code(FileTypes.FILE_TYPE), IMAGE_NOT_ASKED: NotFiledReason.IMAGE,
                 SMALL_IMAGE: NotFiledReason.IMAGE, BOILERPLATE: NotFiledReason.BOILERPLATE,
                 **{group: NotFiledReason.of_code(code) for code, group in LEFT_OUT_GROUPS.items()}}

    def __init__(self, images: bool = False, image_min_kb: int = DEFAULT_IMAGE_MIN_KB,
                 boilerplate: BoilerplateNames | None = None):
        if image_min_kb < 0:
            raise MailSourceError(f"--bild-min-kb {image_min_kb}: 0 oder mehr erwartet")
        self.images = images
        self.image_min_bytes = image_min_kb * 1000       # kB as in the reports (1000 bytes)
        self.boilerplate = boilerplate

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
        return None

    def selects(self, attachments: list[dict]) -> bool:
        """a mail is looked at when at least one attachment of the index's list is wanted, boilerplate
        (reported and listed as 'beipack') or of a type nothing reads (UNSUPPORTED: a possible paper,
        listed as 'dateityp' with the hint - it must never vanish without a trace); a mail whose
        attachments are all left out on purpose (logos, signatures, contact cards) or images not asked
        for / too small is not looked at and leaves no list entry"""
        return any(self.reason(a["filename"], a["content_type"], a["size"]) in self.SELECTING
                   for a in attachments)

    @classmethod
    def not_filed(cls, name: str, content_type: str, reason: str) -> tuple[NotFiledReason, str]:
        """a skipped attachment on the list 'nicht aufgenommen': its class and the text - for a type
        reason the table's sentence (why left out, or how the file gets in), else the skip reason"""
        if reason in cls.TYPE_GROUPS:
            return cls.NOT_FILED[reason], FileTypes.of_attachment(name, content_type).refusal(name)
        return cls.NOT_FILED[reason], reason

    @staticmethod
    def staged_name(name: str, content_type: str) -> str:
        """the name with the extension of its type: unchanged when it has it, else the content type's
        extension added ('Rechnung' + application/pdf -> 'Rechnung.pdf')"""
        file_type = FileTypes.of_attachment(name, content_type)
        if not file_type.extension or name.casefold().endswith(file_type.extension):
            return name
        return name + file_type.extension
