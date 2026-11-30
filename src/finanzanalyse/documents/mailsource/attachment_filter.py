"""Which attachments of a mail go into the archive: PDFs always; JPEG/PNG only when images are asked
for (--bilder) and only from a minimum size (most mail images are logos and signatures). The type is
the attachment's extension or, failing that, its content type - an attachment without a document
extension but with content type pdf/jpeg/png is wanted and gets that extension in staging
(staged_name).

Shop boilerplate by attachment name (BoilerplateNames, [beipack] of regeln/archivquellen.toml: AGB,
Widerruf, Datenschutz) is skipped with the reason BOILERPLATE - only an otherwise wanted attachment,
and not when boilerplate is None (--mit-beipack).

The same rule judges the index's attachment list (before a mail is read at all) and the extracted
files (after): reason() returns None for a wanted attachment, else why it is skipped."""
from __future__ import annotations

from pathlib import PurePath

from ..intake.boilerplate_names import BoilerplateNames
from ..notfiled.not_filed_reason import NotFiledReason
from .mail_source_error import MailSourceError


class AttachmentFilter:
    PDF_EXTENSIONS = (".pdf",)
    IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
    # content type -> the extension a nameless or oddly named attachment gets in staging
    PDF_TYPES = {"application/pdf": ".pdf", "application/x-pdf": ".pdf"}
    IMAGE_TYPES = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/pjpeg": ".jpg", "image/png": ".png"}
    DEFAULT_IMAGE_MIN_KB = 30
    # skip reasons (counted in the report)
    OTHER_TYPE, IMAGE_NOT_ASKED, SMALL_IMAGE = "anderer Typ", "Bild (nur mit --bilder)", "kleines Bild"
    BOILERPLATE = BoilerplateNames.LABEL      # reported by name as its own group, not with the counts above
    # skip reason -> its class on the list 'nicht aufgenommen'
    NOT_FILED = {OTHER_TYPE: NotFiledReason.FILE_TYPE, IMAGE_NOT_ASKED: NotFiledReason.IMAGE,
                 SMALL_IMAGE: NotFiledReason.IMAGE, BOILERPLATE: NotFiledReason.BOILERPLATE}

    def __init__(self, images: bool = False, image_min_kb: int = DEFAULT_IMAGE_MIN_KB,
                 boilerplate: BoilerplateNames | None = None):
        if image_min_kb < 0:
            raise MailSourceError(f"--bild-min-kb {image_min_kb}: 0 oder mehr erwartet")
        self.images = images
        self.image_min_bytes = image_min_kb * 1000       # kB as in the reports (1000 bytes)
        self.boilerplate = boilerplate

    def reason(self, name: str, content_type: str, size: int) -> str | None:
        """None: wanted; else the skip reason"""
        kind = self.kind(name, content_type)
        if kind is None:
            return self.OTHER_TYPE
        if kind == "image":
            if not self.images:
                return self.IMAGE_NOT_ASKED
            if size < self.image_min_bytes:
                return self.SMALL_IMAGE
        if self.boilerplate is not None and self.boilerplate.match(name) is not None:
            return self.BOILERPLATE
        return None

    @classmethod
    def kind(cls, name: str, content_type: str) -> str | None:
        """'pdf', 'image' or None - by the extension first, then by the content type"""
        suffix = PurePath(name or "").suffix.casefold()
        if suffix in cls.PDF_EXTENSIONS:
            return "pdf"
        if suffix in cls.IMAGE_EXTENSIONS:
            return "image"
        base = cls._base_type(content_type)
        if base in cls.PDF_TYPES:
            return "pdf"
        if base in cls.IMAGE_TYPES:
            return "image"
        return None

    @classmethod
    def staged_name(cls, name: str, content_type: str) -> str:
        """the name with a document extension: unchanged when it has one, else the content type's added"""
        suffix = PurePath(name).suffix.casefold()
        if suffix in cls.PDF_EXTENSIONS + cls.IMAGE_EXTENSIONS:
            return name
        base = cls._base_type(content_type)
        extension = cls.PDF_TYPES.get(base) or cls.IMAGE_TYPES.get(base)
        return name + extension if extension else name

    @staticmethod
    def _base_type(content_type: str) -> str:
        return (content_type or "").split(";", 1)[0].strip().casefold()
