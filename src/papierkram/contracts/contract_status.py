"""Status of an Akte: German in akte.toml, English in the DB (contract.status)."""
from __future__ import annotations


class ContractStatus:
    TO_DB = {"aktiv": "active", "gekündigt": "cancelled", "beendet": "ended", "thema": "topic"}
    TO_GERMAN = {v: k for k, v in TO_DB.items()}

    @classmethod
    def to_db(cls, german: str) -> str:
        try:
            return cls.TO_DB[german.strip().lower()]
        except KeyError:
            raise ValueError(f"{german!r} ist kein Status ({', '.join(cls.TO_DB)})") from None

    @classmethod
    def german(cls, db_value: str) -> str:
        return cls.TO_GERMAN.get(db_value, db_value)
