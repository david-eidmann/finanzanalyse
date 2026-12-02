"""The cached answers of grouping calls: scan/fenster/<key>.json (key = sha256 of the exact window input,
prompt version, model, effort). Written the moment an answer arrives - also an answer that later fails
validation (it was paid; a rerun reads it and fails the same way instead of paying again).

The key hashes the UNMASKED window text: it does not depend on whether or how the call was pseudonymised, so
an entry written before the grouping was masked is found again. The stored answer is always the real text
(a masked call's answer is mapped back before it is put). Optional key `pseudonymisiert` (since 2026-12-02,
only for a masked call): `ersetzungen` (replacements in the request), `nicht_gesendet` (kinds of protected
terms the answer named, never sent: a notice), `unbekannt` (placeholders in the answer the call never sent:
the answer is unusable - such a placeholder stays in the stored answer as it came). Entries without it stay
valid."""
from __future__ import annotations

from pathlib import Path

from ..scan_json import ScanJson


class WindowCache:
    KEYS = ("version", "modell", "effort", "prompt_version", "antwort", "nutzung", "usd", "sekunden", "datum",
            "seiten")
    OPTIONAL = ("pseudonymisiert",)
    VERSION = 1

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def path(self, key: str) -> Path:
        return self.directory / f"{key}.json"

    def get(self, key: str) -> dict | None:
        path = self.path(key)
        if not path.exists():
            return None
        return ScanJson.fields(ScanJson.read(path), self.KEYS, path.name, self.OPTIONAL)

    def put(self, key: str, *, model: str, effort: str, prompt_version: int, answer: dict, usage: dict, usd: str,
            seconds: float, date: str, pages: list[str], pseudonymised: dict | None = None) -> None:
        data = {"version": self.VERSION, "modell": model, "effort": effort, "prompt_version": prompt_version,
                "antwort": answer, "nutzung": usage, "usd": usd, "sekunden": round(seconds, 1), "datum": date,
                "seiten": pages}
        if pseudonymised is not None:
            data["pseudonymisiert"] = pseudonymised
        ScanJson.write(self.path(key), data)

    @staticmethod
    def unknown_placeholders(entry: dict) -> list[str]:
        """the placeholders a masked call's answer named that the call never sent ([] = none or not masked)"""
        return list((entry.get("pseudonymisiert") or {}).get("unbekannt", []))
