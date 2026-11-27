"""The known intermediaries, loaded strictly from a TOML file (by default the package's
intermediaries.toml). Any unknown key, wrong type or invalid regular expression raises an
AnalysisError naming file and key, so a typo never silently disables a rule."""
from __future__ import annotations

import tomllib
from importlib import resources
from pathlib import Path

from .analysis_error import AnalysisError
from .booking import Booking
from .intermediary import Intermediary
from .intermediary_entry_reader import IntermediaryEntryReader



class IntermediaryCatalog:
    DEFAULT_FILE = "intermediaries.toml"

    def __init__(self, intermediaries: list[Intermediary], source: str = "<intern>"):
        keys = [i.key for i in intermediaries]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise AnalysisError(f"{source}: Zwischenhändler doppelt definiert: {', '.join(dupes)}")
        self.intermediaries = tuple(intermediaries)
        self.source = source

    @classmethod
    def default(cls) -> "IntermediaryCatalog":
        text = resources.files("finanzanalyse.analysis").joinpath(cls.DEFAULT_FILE).read_text(encoding="utf-8")
        return cls.from_text(text, cls.DEFAULT_FILE)

    @classmethod
    def load(cls, path: Path | str) -> "IntermediaryCatalog":
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            raise AnalysisError(f"{path}: Katalog der Zwischenhändler nicht lesbar ({e})") from e
        return cls.from_text(text, str(path))

    @classmethod
    def from_text(cls, text: str, source: str) -> "IntermediaryCatalog":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise AnalysisError(f"{source}: kein gültiges TOML ({e})") from e
        unknown = sorted(set(data) - {"intermediary"})
        if unknown:
            raise AnalysisError(f"{source}: unbekannter Schlüssel '{unknown[0]}' (erlaubt: [[intermediary]])")
        entries = data.get("intermediary", [])
        if not isinstance(entries, list):
            raise AnalysisError(f"{source}: 'intermediary' muss eine Liste von Tabellen sein ([[intermediary]])")
        return cls([IntermediaryEntryReader(source, i, e).read() for i, e in enumerate(entries)], source)

    def find(self, booking: Booking) -> Intermediary | None:
        """the first intermediary that recognises this booking"""
        for intermediary in self.intermediaries:
            if intermediary.recognises(booking):
                return intermediary
        return None

    def creditor_ids(self) -> frozenset[str]:
        return frozenset(c for i in self.intermediaries for c in i.creditor_ids)
