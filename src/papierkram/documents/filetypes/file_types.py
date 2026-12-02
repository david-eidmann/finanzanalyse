"""THE table of file types: FileTypes.of(name) -> FileType. The one place that says which extension
is transcribed by the API, read locally, unpacked, left out on purpose, or not supported.

Rules of the table:
- TRANSCRIBED: the API reads the file (PDF, JPG/PNG, .txt).
- LOCAL_TEXT: a reader of documents/localtext extracts the text on this machine (complete, free);
  one API call on that text fills the header. `reader` names the reader (LocalTextReaders).
- ARCHIVE: unpacked member by member (documents/intake); every rule applies per member.
- LEFT_OUT: no paperwork - listed on 'nicht aufgenommen' as deliberately left out, not as a failure.
  Only types that are never a paper of their own stand here; when in doubt a type is UNSUPPORTED
  (a failure Gunnar sees), never LEFT_OUT.
- UNSUPPORTED: may be paperwork, but nothing here reads it; the hint says how it gets in. An extension
  that is not in the table is UNSUPPORTED with a general hint - nothing is ever dropped silently.

CONTENT_TYPES gives the extension for a mail attachment whose name has no known extension."""
from __future__ import annotations

from pathlib import PurePath

from .file_category import FileCategory
from .file_type import FileType


class FileTypes:
    NOT_PAPERWORK = "keine_unterlage"   # NotFiledReason codes used by the table
    IMAGE = "bild"
    FILE_TYPE = "dateityp"

    @staticmethod
    def _transcribed(label: str, media_type: str, *extensions: str) -> list[FileType]:
        return [FileType(e, FileCategory.TRANSCRIBED, label, media_type=media_type) for e in extensions]

    @staticmethod
    def _local(label: str, reader: str, *extensions: str) -> list[FileType]:
        return [FileType(e, FileCategory.LOCAL_TEXT, label, reader=reader) for e in extensions]

    @staticmethod
    def _left_out(label: str, hint: str, *extensions: str, reason: str = NOT_PAPERWORK) -> list[FileType]:
        return [FileType(e, FileCategory.LEFT_OUT, label, reason=reason, hint=hint) for e in extensions]

    @staticmethod
    def _unsupported(label: str, hint: str, *extensions: str) -> list[FileType]:
        return [FileType(e, FileCategory.UNSUPPORTED, label, reason="dateityp", hint=hint) for e in extensions]

    NO_PAPER = "keine Unterlage, bewusst ausgelassen"
    EXECUTABLE = "keine Unterlage (ausführbare Datei)"
    ROWS: tuple[FileType, ...] = tuple(
        _transcribed("PDF", "application/pdf", ".pdf")
        + _transcribed("Bild (JPG)", "image/jpeg", ".jpg", ".jpeg")
        + _transcribed("Bild (PNG)", "image/png", ".png")
        + _transcribed("Textdatei", "text/plain", ".txt")
        # --- text extracted locally -------------------------------------------------------------------
        + _local("Word-Dokument", "docx", ".docx", ".docm")
        + _local("Excel-Tabelle", "xlsx", ".xlsx", ".xlsm")
        + _local("PowerPoint-Präsentation", "pptx", ".pptx", ".ppsx")
        + _local("OpenDocument-Text", "odf", ".odt")
        + _local("OpenDocument-Tabelle", "odf", ".ods")
        + _local("OpenDocument-Präsentation", "odf", ".odp")
        + _local("Excel-Tabelle (altes Format)", "xls", ".xls")
        + _local("Word-Dokument (altes Format)", "doc", ".doc")
        + _local("PowerPoint-Präsentation (altes Format)", "ppt", ".ppt", ".pps")
        + _local("CSV-Tabelle", "csv", ".csv")
        + _local("HTML-Seite", "html", ".html", ".htm")
        + _local("XML-Datei", "xml", ".xml")
        + _local("Kalendereintrag", "ics", ".ics")
        + _local("Wallet-Karte", "pkpass", ".pkpass")
        + _local("Mail-Schriftwechsel", "mailtext", ".mailtext")
        # --- containers ---------------------------------------------------------------------------------
        + [FileType(".zip", FileCategory.ARCHIVE, "ZIP-Archiv")]
        # --- no paperwork: left out on purpose --------------------------------------------------------
        # what Windows runs on a double click (also as the last part of 'Rechnung.pdf.exe'): never
        # extracted from a ZIP, never opened, never sent
        + _left_out(EXECUTABLE, "nie geöffnet, nie gesendet; bewusst ausgelassen", ".exe", ".scr", ".com", ".pif",
                    ".msi", ".msp", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta",
                    ".jar", ".lnk", ".cpl", ".scf", ".reg")
        + _left_out("Programmcode", NO_PAPER, ".py", ".pyc", ".pyw", ".ipynb", ".ts", ".css", ".java", ".c",
                    ".cpp", ".h", ".cs", ".go", ".rs", ".php", ".rb", ".sh", ".sql", ".r")
        + _left_out("Konfigurations- oder Datendatei eines Programms", NO_PAPER, ".json", ".yaml", ".yml", ".toml",
                    ".ini", ".cfg", ".conf", ".lock", ".log", ".map")
        + _left_out("Programmdatei", NO_PAPER, ".dll", ".sys", ".so", ".class", ".apk")
        + _left_out("Schriftart", NO_PAPER, ".ttf", ".otf", ".woff", ".woff2", ".eot")
        + _left_out("Verknüpfung oder Systemdatei", NO_PAPER, ".url", ".tmp", ".bak", ".db", ".sqlite")
        + _left_out("digitale Signatur", "Signatur einer Mail, keine Unterlage; bewusst ausgelassen",
                    ".p7s", ".sig", ".asc")
        + _left_out("Kontaktkarte", NO_PAPER, ".vcf")
        + _left_out("Geodaten", NO_PAPER, ".shp", ".shx", ".dbf", ".prj", ".cpg", ".qpj", ".sbn", ".sbx", ".gpx",
                    ".kml", ".kmz")
        + _left_out("GIF-Grafik", "fast immer Logo oder Mail-Dekoration; bewusst ausgelassen", ".gif", ".ico",
                    reason=IMAGE)
        # --- may be paperwork, cannot be read here: a failure with a hint -------------------------------
        + _unsupported("Bild in einem anderen Format", "als PDF, JPG oder PNG speichern und neu einwerfen",
                       ".tif", ".tiff", ".bmp", ".webp", ".heic", ".heif", ".svg")
        + _unsupported("RTF-Dokument", "in Word oder LibreOffice als .docx oder PDF speichern", ".rtf")
        + _unsupported("Markdown-Datei", "als .txt speichern, wenn sie ins Archiv soll", ".md")
        + _unsupported("Mail-Datei", "Anhänge kommen über 'dokumente mails' ins Archiv; eine einzelne Mail als "
                       "PDF drucken", ".eml", ".msg")
        + _unsupported("Outlook-Anhangspaket (winmail.dat)", "den Absender um die Anhänge als normale Dateien "
                       "bitten", ".dat")
        + _unsupported("Archiv in einem anderen Format", "entpacken und den Ordner einlesen", ".7z", ".rar", ".tar",
                       ".gz", ".tgz", ".bz2", ".xz")
        + _unsupported("Apple-Dokument", "als PDF exportieren", ".pages", ".numbers", ".key")
        + _unsupported("Excel-Binärtabelle", "in Excel als .xlsx speichern", ".xlsb")
    )
    BY_EXTENSION: dict[str, FileType] = {row.extension: row for row in ROWS}
    UNKNOWN_HINT = "als PDF speichern oder drucken und neu einwerfen"

    # content type of a mail attachment -> extension, for a name without a known extension
    CONTENT_TYPES: dict[str, str] = {
        "application/pdf": ".pdf", "application/x-pdf": ".pdf",
        "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/pjpeg": ".jpg", "image/png": ".png",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
        "application/vnd.oasis.opendocument.text": ".odt",
        "application/vnd.oasis.opendocument.spreadsheet": ".ods",
        "application/vnd.oasis.opendocument.presentation": ".odp",
        "application/vnd.ms-excel": ".xls", "application/msword": ".doc",
        "application/vnd.ms-powerpoint": ".ppt",
        "text/csv": ".csv", "text/html": ".html", "text/calendar": ".ics",
        "application/vnd.apple.pkpass": ".pkpass", "application/zip": ".zip",
        "application/x-zip-compressed": ".zip",
    }

    @classmethod
    def of(cls, name) -> FileType:
        """the row for a file name or path (extension compared in lower case); an unknown extension
        gets an UNSUPPORTED row of its own - of() never fails. Trailing dots and spaces are not part
        of the extension (Windows drops them: 'Rechnung.exe .' is run as 'Rechnung.exe')"""
        extension = PurePath(str(name or "").rstrip(". ")).suffix.lower()
        row = cls.BY_EXTENSION.get(extension)
        if row is not None:
            return row
        return FileType(extension, FileCategory.UNSUPPORTED, "", reason=cls.FILE_TYPE, hint=cls.UNKNOWN_HINT)

    @classmethod
    def of_attachment(cls, name: str, content_type: str) -> FileType:
        """the row for a mail attachment: by the extension first; a name without a known extension is
        judged by the content type"""
        row = cls.of(name)
        if row.extension in cls.BY_EXTENSION:
            return row
        extension = cls.CONTENT_TYPES.get((content_type or "").split(";", 1)[0].strip().casefold())
        return cls.BY_EXTENSION[extension] if extension else row

    @classmethod
    def extensions(cls, *categories: FileCategory) -> tuple[str, ...]:
        return tuple(row.extension for row in cls.ROWS if row.category in categories)
