"""What filling does to one field: its new value (None: left as it is), the status against the value the form
already has, where the value came from (template or call) and whether it is sensitive (shown masked)."""
from __future__ import annotations

import dataclasses

from .form_field import FormField
from .value_mask import ValueMask


@dataclasses.dataclass
class FieldChange:
    NEW = "neu"
    CHANGED = "geaendert"
    SAME = "gleich"
    KEPT = "bleibt"
    SKIPPED = "ausgelassen"

    field: FormField
    status: str
    new: str | None = None
    source: str = ""           # 'vorlage' | 'aufruf' | ''
    sensitive: bool = False
    note: str = ""

    @classmethod
    def of(cls, field: FormField, new: str, source: str, sensitive: bool = False, note: str = "") -> "FieldChange":
        old = field.value if field.value != FormField.OFF else None     # an unticked box counts as empty
        empty_new = not new or new == FormField.OFF
        if not old:
            status = cls.SAME if empty_new else cls.NEW
        else:
            status = cls.SAME if old == new else cls.CHANGED
        return cls(field, status, new, source, sensitive or ValueMask.is_iban(field.value), note)

    @property
    def writes(self) -> bool:
        return self.new is not None and self.status in (self.NEW, self.CHANGED)

    def shown_old(self) -> str | None:
        return ValueMask.show(self.field.value, self.sensitive)

    def shown_new(self) -> str | None:
        return ValueMask.show(self.new, self.sensitive)

    def as_json(self) -> dict:
        return {"feld": self.field.name, "art": self.field.kind, "status": self.status, "alt": self.shown_old(),
                "neu": self.shown_new(), "quelle": self.source or None, "hinweis": self.note or None}
