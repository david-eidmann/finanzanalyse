"""The cached header calls (scan/koepfe/<key>.json). key = sha256 over the ordered page hashes, the header
prompt version and the model: the same pages in the same order never cost a second call; a regrouped document
(other pages or order) costs exactly one small text call."""
from __future__ import annotations

import hashlib

from ...transcription.header_prompt import HeaderPrompt
from ..scan_json import ScanJson
from ..scan_paths import ScanPaths
from .header_entry import HeaderEntry


class HeaderCache:
    def __init__(self, paths: ScanPaths):
        self.folder = paths.headers

    @staticmethod
    def key(pages: tuple[str, ...] | list[str], model: str, prompt_version: int = HeaderPrompt.VERSION) -> str:
        seed = "\n".join([f"kopf v{prompt_version}", model, *pages])
        return hashlib.sha256(seed.encode()).hexdigest()

    def path(self, key: str):
        return self.folder / f"{key}.json"

    def get(self, key: str) -> HeaderEntry | None:
        if not key:
            return None
        path = self.path(key)
        if not path.is_file():
            return None
        return HeaderEntry.from_dict(ScanJson.read(path), str(path))

    def put(self, key: str, entry: HeaderEntry) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        ScanJson.write(self.path(key), entry.to_dict())
