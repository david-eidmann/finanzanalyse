"""The [einstufung] table of a sidecar: who set the classification fields wichtigkeit, kategorie and
unterkategorie (DocumentHeader), when, at what cost, and their fingerprints as the program wrote them.

quelle: 'api' (a model: the transcription, a header call or 'dokumente einstufen') or 'geschaetzt'
(the deterministic table of regeln/einstufung.toml, no call - a document that never goes to the API).
modell: the model that answered ("" for geschaetzt). kosten_usd: the measured cost of a separate
classification call ('dokumente einstufen'); None when the classification came with a transcription
(its cost is in [transkription]) or was estimated.

stand: FieldFingerprint of each classification field as the program wrote it. A field whose value no
longer has that fingerprint was set by hand (the 'dokumente einstufung' command, an editor, an agent) and
is never overwritten by any run - the same rule as [transkription.stand]. A sidecar without the table
has no program-set classification: every field it has was set by hand."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class ClassificationInfo:
    API = "api"
    ESTIMATED = "geschaetzt"
    SOURCES = (API, ESTIMATED)
    FIELDS = ("wichtigkeit", "kategorie", "unterkategorie")

    quelle: str
    modell: str
    datum: dt.date
    kosten_usd: Decimal | None = None
    stand: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"quelle": self.quelle, "modell": self.modell, "datum": self.datum.isoformat(),
                "kosten_usd": str(self.kosten_usd) if self.kosten_usd is not None else None}
