"""Fingerprint of one field value (design section 2): the first 12 hex of the sha256 over the
canonical JSON of the value (absent = null, dates ISO, tags sorted by tag key, references as
[art, wert] pairs, the transcript stripped). A field is model-owned while its current value still
has the fingerprint the transcription recorded."""
from __future__ import annotations

import datetime as dt
import hashlib
import json

from .reference import Reference
from .tag_key import TagKey


class FieldFingerprint:
    LENGTH = 12
    # the fields a transcription writes; 'text' is the transcript below the header
    MODEL_FIELDS = ("datum", "absender", "titel", "zusammenfassung", "tags", "betrag_cent", "faellig",
                    "frist", "frist_text", "handlungsbedarf", "referenzen", "text")

    @classmethod
    def of(cls, value) -> str:
        data = json.dumps(cls._plain(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode("utf-8")).hexdigest()[:cls.LENGTH]

    @classmethod
    def of_field(cls, name: str, value) -> str:
        """fingerprint of a named field: tags sorted by key, the transcript stripped first"""
        if name == "tags":
            value = sorted(value, key=lambda t: (TagKey.of(t), t))
        elif name == "text":
            value = (value or "").strip()
        return cls.of(value)

    @classmethod
    def _plain(cls, value):
        if isinstance(value, Reference):
            return [value.art, value.wert]
        if isinstance(value, (dt.date, dt.datetime)):
            return value.isoformat()
        if isinstance(value, (list, tuple)):
            return [cls._plain(v) for v in value]
        return value
