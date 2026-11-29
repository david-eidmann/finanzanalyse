"""The sidecar <stem>.md next to an archived original: UTF-8, LF; a line '+++', the TOML header, a
line '+++', one blank line, then the transcript (Markdown). The truth for everything about the
document (design section 2).

The transcript is kept canonical (no leading/trailing blank lines, one final newline), so
read -> write of an untouched sidecar is byte-identical. A sidecar written with CRLF or a BOM by an
editor is read as well; the next program write makes it canonical again."""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from .document_header import DocumentHeader
from .field_fingerprint import FieldFingerprint
from .sidecar_error import SidecarError
from .sidecar_header_codec import SidecarHeaderCodec


@dataclass(frozen=True)
class Sidecar:
    DELIMITER = "+++"
    SUFFIX = ".md"
    _LAYOUT = re.compile(r"\A\+\+\+[ \t]*\n(.*?)^\+\+\+[ \t]*(?:\n|\Z)", re.S | re.M)

    header: DocumentHeader
    text: str = ""

    def __post_init__(self):
        object.__setattr__(self, "text", self.canonical_text(self.text))

    @staticmethod
    def canonical_text(text: str) -> str:
        body = (text or "").replace("\r\n", "\n").strip("\n")
        return body + "\n" if body.strip() else ""

    # --- file ----------------------------------------------------------------------------------------
    @classmethod
    def read(cls, path: Path | str) -> "Sidecar":
        path = Path(path)
        try:
            raw = path.read_bytes()
        except OSError as e:
            raise SidecarError(f"{path.name}: lässt sich nicht lesen ({e.strerror or e})") from None
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise SidecarError(f"{path.name}: ist kein UTF-8") from None
        return cls.parse(content, path.name)

    @classmethod
    def parse(cls, content: str, source: str = "Begleitdatei") -> "Sidecar":
        content = content.removeprefix("﻿").replace("\r\n", "\n")
        match = cls._LAYOUT.match(content)
        if match is None:
            raise SidecarError(f"{source}: Kopf fehlt (erste Zeile '+++', Kopf, Zeile '+++')")
        header = SidecarHeaderCodec(source).parse(match.group(1))
        body = content[match.end():]
        return cls(header, body[1:] if body.startswith("\n") else body)

    def render(self) -> str:
        return (f"{self.DELIMITER}\n{SidecarHeaderCodec.render(self.header)}{self.DELIMITER}\n\n"
                f"{self.text}")

    def checked_render(self) -> str:
        """render(), parsed again in memory: SidecarError (or TomlValueError) when the reader would
        not give back exactly this sidecar - nothing is written then"""
        content = self.render()
        try:
            content.encode("utf-8")
        except UnicodeEncodeError as e:     # a lone surrogate in the transcript (the header refuses it itself)
            raise SidecarError(f"Abschrift: Zeichen {ord(content[e.start]):#06x} ist ein einzelnes Ersatzzeichen "
                               "(Surrogat) und lässt sich nicht speichern - nichts geschrieben") from None
        if self.parse(content, "neue Begleitdatei") != self:
            raise SidecarError("neue Begleitdatei liest sich anders zurück, als sie geschrieben würde - "
                               "nichts geschrieben")
        return content

    def write(self, path: Path | str) -> Path:
        """the checked text into temp_<name>, read back from there with the real reader and
        compared; only then renamed onto path. A failure leaves the previous file untouched."""
        path = Path(path)
        writer = AtomicWriter(path)
        try:
            content = self.checked_render()
        except SidecarError as e:
            raise SidecarError(f"{path.name}: {e}") from None
        with writer.temp_file() as tmp:
            tmp.write_bytes(content.encode("utf-8"))
            try:
                again = self.read(tmp)
            except SidecarError as e:
                raise SidecarError(f"{path.name}: ließe sich nach dem Schreiben nicht lesen ({e}) - "
                                   "nichts geschrieben") from None
            if again != self:
                raise SidecarError(f"{path.name}: liest sich nach dem Schreiben anders zurück - nichts geschrieben")
        return path

    # --- fingerprints (design section 2) -------------------------------------------------------------
    def field_value(self, name: str):
        if name == "text":
            return self.text
        if name not in FieldFingerprint.MODEL_FIELDS:
            raise KeyError(name)
        return getattr(self.header, name)

    def fingerprints(self) -> dict[str, str]:
        """the current fingerprint of every model-owned field"""
        return {name: FieldFingerprint.of_field(name, self.field_value(name))
                for name in FieldFingerprint.MODEL_FIELDS}

    def model_owned_fields(self) -> frozenset[str]:
        """fields whose value still has the fingerprint the transcription recorded; everything else
        was set or changed by hand (tag add, an editor, an agent, an intake preset)"""
        stand = self.header.transkription.stand
        current = self.fingerprints()
        return frozenset(name for name, fp in current.items() if stand.get(name) == fp)

    def stamped(self) -> "Sidecar":
        """a copy whose [transkription.stand] records the current values as model-owned - for a
        transcription right after it wrote the model values (presets are applied afterwards)"""
        info = dataclasses.replace(self.header.transkription, stand=self.fingerprints())
        return Sidecar(self.header.replace(transkription=info), self.text)
