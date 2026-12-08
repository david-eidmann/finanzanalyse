"""The file the review page downloads ('Anmerkungen speichern', scan_anmerkungen_<datum>_<zeit>.json), read
strictly. Format (version 1; the page's script writes it, tests/documents/scan/annotations/ keeps an example):

    {"format": "papierkram-scan-anmerkungen", "version": 1, "stapel": "<12 hex>", "erstellt": "<ISO>",
     "eintraege": [
       {"ziel": "seite", "seite": "<page sha256>", "ref": "12.3", "zeit": "<ISO>",
        "marken": {"leer": true, "drehen": 180}, "trenner": {"kuerzel": "V1", "text": "Vogler Ordner"},
        "anmerkung": "free text"},
       {"ziel": "dokument", "seite": "<sha256 of its first page>", "dokument": 12, "zeit": "<ISO>",
        "anmerkung": "free text"}]}

'stapel' names the scan store the page was written from (stack_id: the first feed's SHA-256, 12 hex): a file of
another store is refused. A broken file (no JSON, wrong format or version) is a ScanError; a broken entry
(unknown mark, wrong value, unknown key) is a problem of that entry - reported, never silently dropped."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ....core.file_hash import FileHash
from ..scan_error import ScanError
from .annotation import Annotation
from .annotation_marks import AnnotationMarks


@dataclass
class AnnotationFile:
    FORMAT = "papierkram-scan-anmerkungen"
    VERSION = 1
    KEYS = ("format", "version", "stapel", "erstellt", "eintraege")
    PAGE_KEYS = ("ziel", "seite", "ref", "zeit")
    DOCUMENT_KEYS = ("ziel", "seite", "dokument", "zeit")
    OPTIONAL = ("marken", "trenner", "anmerkung")

    name: str
    sha256: str
    stack: str
    created: str
    annotations: list[Annotation] = field(default_factory=list)      # without id, state offen
    problems: list[str] = field(default_factory=list)                 # one line per broken entry

    @staticmethod
    def stack_id(feeds) -> str:
        """the identity of a scan store: the SHA-256 (12 hex) of its first feed (lowest number, never changes)"""
        feeds = list(feeds)
        return min(feeds, key=lambda f: f.nr).sha256[:12] if feeds else ""

    @classmethod
    def read(cls, path: Path, read_at: str) -> "AnnotationFile":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise ScanError(f"Anmerkungen {path.name}: nicht lesbar ({e})") from None
        if not isinstance(data, dict) or data.get("format") != cls.FORMAT:
            raise ScanError(f"Anmerkungen {path.name}: keine Datei der Prüfseite (format "
                            f"{data.get('format') if isinstance(data, dict) else None!r})")
        if data.get("version") != cls.VERSION:
            raise ScanError(f"Anmerkungen {path.name}: Version {data.get('version')!r} unbekannt (erwartet {cls.VERSION})")
        missing = [k for k in cls.KEYS if k not in data]
        unknown = sorted(set(data) - set(cls.KEYS))
        if missing or unknown or not isinstance(data["eintraege"], list):
            raise ScanError(f"Anmerkungen {path.name}: fehlende Schlüssel {missing}, unbekannte {unknown}"
                            + ("" if isinstance(data.get("eintraege"), list) else ", 'eintraege' ist keine Liste"))
        result = cls(name=path.name, sha256=FileHash.sha256(path), stack=str(data["stapel"]),
                     created=str(data["erstellt"]))
        for i, entry in enumerate(data["eintraege"], 1):
            try:
                result.annotations += cls._entry(entry, read_at, result)
            except ValueError as e:
                result.problems.append(f"Eintrag {i}: {e}")
        return result

    @classmethod
    def _entry(cls, entry, read_at: str, file: "AnnotationFile") -> list[Annotation]:
        if not isinstance(entry, dict):
            raise ValueError("kein Objekt")
        target = entry.get("ziel")
        if target not in Annotation.TARGETS:
            raise ValueError(f"Ziel {target!r} unbekannt (seite, dokument)")
        required = cls.PAGE_KEYS if target == "seite" else cls.DOCUMENT_KEYS
        missing = [k for k in required if k not in entry]
        unknown = sorted(set(entry) - set(required) - set(cls.OPTIONAL))
        if missing or unknown:
            raise ValueError(f"fehlende Schlüssel {missing}, unbekannte {unknown}")
        page = entry["seite"]
        if not (isinstance(page, str) and len(page) == 64 and all(c in "0123456789abcdef" for c in page)):
            raise ValueError(f"Seitenkennung {page!r} ist kein SHA-256")
        if target == "dokument" and ("marken" in entry or "trenner" in entry):
            raise ValueError("an einem Dokument gibt es nur die Anmerkung")
        base = dict(target=target, page=page, ref=str(entry.get("ref", "")),
                    document=entry.get("dokument") if isinstance(entry.get("dokument"), int) else None,
                    set_at=str(entry["zeit"]), read_at=read_at, source=file.name, source_sha256=file.sha256, id="")
        found = []
        marks = entry.get("marken", {})
        if not isinstance(marks, dict):
            raise ValueError("'marken' ist kein Objekt")
        for name, value in marks.items():
            mark = AnnotationMarks.get(name)
            if mark is None:
                raise ValueError(f"Marke {name!r} unbekannt ({', '.join(m.name for m in AnnotationMarks.MARKS)})")
            if mark.values is None and value is not True:
                raise ValueError(f"Marke {name!r}: Wert {value!r} (erwartet true)")
            if mark.values is not None and value not in mark.values:
                raise ValueError(f"Marke {name!r}: Wert {value!r} (erlaubt {', '.join(map(str, mark.values))})")
            found.append(Annotation(mark=name, value="" if value is True else str(value), **base))
        if "trenner" in entry:
            slip = entry["trenner"]
            if not isinstance(slip, dict) or set(slip) - {"kuerzel", "text"} or not str(slip.get("kuerzel", "")).strip():
                raise ValueError(f"'trenner' braucht ein Kürzel ({slip!r})")
            found.append(Annotation(mark=AnnotationMarks.SEPARATOR, value=str(slip["kuerzel"]).strip(),
                                    text=str(slip.get("text", "")).strip(), **base))
        text = entry.get("anmerkung")
        if text is not None:
            if not isinstance(text, str):
                raise ValueError("'anmerkung' ist kein Text")
            if text.strip():
                found.append(Annotation(mark=AnnotationMarks.TEXT, text=text.strip(), **base))
        return found
