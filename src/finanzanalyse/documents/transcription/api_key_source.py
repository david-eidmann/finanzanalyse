"""Where the Claude API key comes from: CLAUDE_API_KEY in the environment, else the line
CLAUDE_API_KEY=... in <repo>/.env (gitignored). The SDK itself would look for ANTHROPIC_API_KEY,
so the key is handed to it explicitly (api_key=).

The value is returned by read() and nowhere else: no log line, no error text and no repr contains
it, and a malformed .env is reported by line number only (never the line)."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Mapping

from .errors import ApiKeyMissingError

log = logging.getLogger("finanzanalyse.documents.transcription")


class ApiKeySource:
    VARIABLE = "CLAUDE_API_KEY"

    def __init__(self, env_file: Path, environ: Mapping[str, str] | None = None):
        self.env_file = Path(env_file)
        self._environ = os.environ if environ is None else environ

    def read(self) -> str:
        value = self._environ.get(self.VARIABLE, "").strip()
        if value:
            log.debug("API key taken from the environment variable %s", self.VARIABLE)
            return value
        value = self._from_env_file()
        if value:
            log.debug("API key taken from %s", self.env_file.name)
            return value
        raise ApiKeyMissingError(
            f"Gunnar, der Schlüssel für die Claude-API fehlt: eine Zeile {self.VARIABLE}=<Schlüssel> in "
            f"{self.env_file} eintragen (die Datei ist von git ausgenommen) oder die Umgebungsvariable "
            f"{self.VARIABLE} setzen. Ohne API geht nur die lokale Ablage (--lokal).")

    def where(self) -> str:
        """where the key is expected (never the key itself) - for messages"""
        return (f"{self.VARIABLE} in {self.env_file} (die Umgebungsvariable {self.VARIABLE} hat Vorrang, "
                "falls gesetzt)")

    def _from_env_file(self) -> str:
        if not self.env_file.is_file():
            return ""
        try:
            content = self.env_file.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            raise ApiKeyMissingError(f"{self.env_file} lässt sich nicht lesen ({type(e).__name__})") from None
        found = ""
        for number, line in enumerate(content.splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export "):].lstrip()
            name, sep, value = line.partition("=")
            if not sep:
                log.warning("%s line %d: no NAME=value, ignored", self.env_file.name, number)
                continue
            if name.strip() == self.VARIABLE:
                found = self._unquote(value.strip())
        return found

    @staticmethod
    def _unquote(value: str) -> str:
        """KEY="v", KEY='v', KEY=v - each optionally followed by ' # comment'"""
        if value[:1] in ("\"", "'"):
            end = value.find(value[0], 1)
            rest = value[end + 1:].strip() if end > 0 else ""
            if end > 0 and (not rest or rest.startswith("#")):
                return value[1:end].strip()
        if " #" in value:  # an inline comment after an unquoted value
            value = value.split(" #", 1)[0]
        return value.strip()

    def __repr__(self) -> str:
        return f"ApiKeySource({self.VARIABLE}, {str(self.env_file)!r})"
