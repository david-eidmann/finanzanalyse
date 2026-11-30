"""Removes the API key from any text that leaves the transcription (error messages built from SDK
exceptions). Defensive: besides the known key it blanks anything shaped like an Anthropic key,
so a key that reaches a message by another route is caught as well. repr shows no secret."""
from __future__ import annotations

import re


class SecretScrubber:
    MASK = "[Schlüssel entfernt]"
    KEY_SHAPE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")

    def __init__(self, *secrets: str):
        self._secrets = tuple(s for s in secrets if s and len(s) >= 8)

    def scrub(self, text: str) -> str:
        text = str(text)
        for secret in self._secrets:
            text = text.replace(secret, self.MASK)
        return self.KEY_SHAPE.sub(self.MASK, text)

    def __repr__(self) -> str:
        return f"SecretScrubber({len(self._secrets)} Geheimnis(se))"
