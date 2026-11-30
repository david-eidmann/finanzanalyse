"""The parts of a zip-based container (docx, xlsx, pptx, OpenDocument, pkpass), read with zipfile only.

Rules: nothing is ever extracted to disk; a part is read in a stream with a byte counter and is
refused beyond LocalTextLimits.MAX_PART_BYTES (the size the container claims is not trusted); a member
with the encryption flag is a PasswordProtectedDocumentError; a file that is no zip but starts with
the OLE2 magic is an encrypted office file (an encrypted docx/xlsx/pptx is an OLE container) ->
PasswordProtectedDocumentError, any other non-zip is unreadable; a missing part or a zip error is an
UnreadableDocumentError."""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

from ..transcription.errors import (DocumentTooLargeError, PasswordProtectedDocumentError,
                                    UnreadableDocumentError)
from .local_text_limits import LocalTextLimits
from .safe_xml import SafeXml


class ZipParts:
    OLE_MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")
    CHUNK = 1 << 16

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.name = self.path.name
        self._zip: zipfile.ZipFile | None = None

    def __enter__(self) -> "ZipParts":
        try:
            self._zip = zipfile.ZipFile(self.path)
        except zipfile.BadZipFile:
            with self.path.open("rb") as f:
                magic = f.read(len(self.OLE_MAGIC))
            if magic == self.OLE_MAGIC:
                raise PasswordProtectedDocumentError(
                    f"{self.name}: mit Passwort geschützt (verschlüsselte Office-Datei)") from None
            raise UnreadableDocumentError(f"{self.name}: keine gültige Container-Datei (ZIP)") from None
        except (OSError, NotImplementedError, ValueError) as e:
            raise UnreadableDocumentError(f"{self.name}: Container nicht lesbar ({type(e).__name__})") from None
        return self

    def __exit__(self, *exc) -> None:
        if self._zip is not None:
            self._zip.close()
            self._zip = None

    def names(self) -> list[str]:
        return [info.filename for info in self._zip.infolist() if not info.is_dir()]

    def has(self, name: str) -> bool:
        return name in self._zip.NameToInfo

    def read(self, name: str) -> bytes:
        info = self._zip.NameToInfo.get(name)
        if info is None:
            raise UnreadableDocumentError(f"{self.name}: Teil '{name}' fehlt")
        if info.flag_bits & 0x1:
            raise PasswordProtectedDocumentError(f"{self.name}: mit Passwort geschützt (verschlüsselter Teil '{name}')")
        limit = LocalTextLimits.MAX_PART_BYTES
        chunks, count = [], 0
        try:
            with self._zip.open(info) as stream:
                while True:
                    chunk = stream.read(self.CHUNK)
                    if not chunk:
                        break
                    count += len(chunk)
                    if count > limit:
                        raise DocumentTooLargeError(
                            f"{self.name}: Teil '{name}' ist größer als {limit / 1e6:.0f} MB entpackt - zu groß")
                    chunks.append(chunk)
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError) as e:
            raise UnreadableDocumentError(f"{self.name}: Teil '{name}' nicht lesbar ({type(e).__name__})") from None
        return b"".join(chunks)

    def xml(self, name: str) -> ET.Element:
        return SafeXml.parse(self.read(name), f"{self.name} ({name})")
