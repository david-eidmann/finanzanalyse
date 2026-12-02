"""Writes a classification into a sidecar header - the one place for every writer (HeaderBuilder after a
transcription or header call, 'dokumente einstufen', 'dokumente einstufung').

program(): the values of a run (api or geschaetzt). A field set by hand (DocumentHeader.classification_by_hand:
its value lacks the program's fingerprint) keeps its value; every other field gets the new value, and
[einstufung] records source, model, day, cost and the fingerprints of exactly the fields the program wrote.
hand(): Gunnar's value - written without a fingerprint, so it counts as set by hand from now on.
clear(): the field emptied and its fingerprint dropped - empty and program-owned again, so the next run fills it."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from ..archive.classification_info import ClassificationInfo
from ..archive.document_header import DocumentHeader
from ..archive.field_fingerprint import FieldFingerprint
from .classification import Classification


class ClassificationStamp:
    FIELDS = ClassificationInfo.FIELDS

    @classmethod
    def program(cls, header: DocumentHeader, value: Classification, quelle: str, modell: str, today: dt.date,
                kosten_usd: Decimal | None = None) -> DocumentHeader:
        hand = header.classification_by_hand()
        changes = {f: value.value(f) for f in cls.FIELDS if f not in hand}
        if "kategorie" in changes and "unterkategorie" in hand:      # a sub-category belongs to its main one
            changes.pop("kategorie")
        if "unterkategorie" in changes and "kategorie" in hand:
            changes.pop("unterkategorie")
        changes = {f: (v if v is not None else (None if f == "wichtigkeit" else "")) for f, v in changes.items()}
        written = header.replace(**changes)
        stand = {f: FieldFingerprint.of(getattr(written, f)) for f in changes if written.classification_set(f)}
        info = ClassificationInfo(quelle=quelle, modell=modell, datum=today, kosten_usd=kosten_usd, stand=stand)
        return written.replace(einstufung=info)

    @classmethod
    def hand(cls, header: DocumentHeader, **values) -> DocumentHeader:
        """wichtigkeit=..., kategorie=..., unterkategorie=... set by Gunnar (no fingerprint: hand)"""
        unknown = set(values) - set(cls.FIELDS)
        if unknown:
            raise KeyError(sorted(unknown)[0])
        changed = header.replace(**values)
        info = changed.einstufung
        if info is None:
            return changed
        stand = {f: fp for f, fp in info.stand.items() if f not in values}
        return changed.replace(einstufung=cls._with_stand(info, stand))

    @classmethod
    def clear(cls, header: DocumentHeader, fields) -> DocumentHeader:
        fields = set(fields)
        empty = {f: (None if f == "wichtigkeit" else "") for f in fields}
        changed = header.replace(**empty)
        info = changed.einstufung
        if info is None:
            return changed
        stand = {f: fp for f, fp in info.stand.items() if f not in fields}
        return changed.replace(einstufung=cls._with_stand(info, stand))

    @staticmethod
    def _with_stand(info: ClassificationInfo, stand: dict) -> ClassificationInfo:
        return ClassificationInfo(info.quelle, info.modell, info.datum, info.kosten_usd, stand)
