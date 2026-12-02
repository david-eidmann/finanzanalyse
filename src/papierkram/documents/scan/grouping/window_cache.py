"""The cached answers of grouping calls: scan/fenster/<key>.json (key = sha256 of the exact window input,
prompt version, model, effort). Written the moment an answer arrives - also an answer that later fails
validation (it was paid; a rerun reads it and fails the same way instead of paying again)."""
from __future__ import annotations

from pathlib import Path

from ..scan_json import ScanJson


class WindowCache:
    KEYS = ("version", "modell", "effort", "prompt_version", "antwort", "nutzung", "usd", "sekunden", "datum",
            "seiten")
    VERSION = 1

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def path(self, key: str) -> Path:
        return self.directory / f"{key}.json"

    def get(self, key: str) -> dict | None:
        path = self.path(key)
        if not path.exists():
            return None
        return ScanJson.fields(ScanJson.read(path), self.KEYS, path.name)

    def put(self, key: str, *, model: str, effort: str, prompt_version: int, answer: dict, usage: dict, usd: str,
            seconds: float, date: str, pages: list[str]) -> None:
        ScanJson.write(self.path(key), {
            "version": self.VERSION, "modell": model, "effort": effort, "prompt_version": prompt_version,
            "antwort": answer, "nutzung": usage, "usd": usd, "sekunden": round(seconds, 1), "datum": date,
            "seiten": pages})
