"""Builds the sidecar of a transcription (design section 2): the model values over a base header,
the fingerprints recorded ([transkription.stand]) - and only then the presets and matched Akten on
top, so those count as hand-set. Tags are stored in their display form (TagCatalog.display),
deduplicated by TagKey; a tag without letters or digits is dropped. The model can never set the tag
erledigt (it closes every deadline of the document): it is reserved for Gunnar and dropped from
the model's tags; presets and hand edits may set it.

base() also carries what no transcription owns: herkunft (where the file was found) and textabdruck
(fingerprint of its local text). version() builds a further version ("Fassung") of an archived
main document without any call: text from the local text layer, the descriptive fields copied from
the main (datum, absender, titel, zusammenfassung, betrag_cent, referenzen), fassung_von - the link is
a pointer only: tags (state tags erledigt/bezahlt stay per file), Akten and the deadlines
faellig/frist/frist_text/handlungsbedarf are never copied; lists show the group's union. A copy of a
nur_lokal main is nur_lokal itself (the same text must not reach the API through the copy).

bank_released() notes in the header comments (kept at the top of every later write) that the document
went to the API only because Gunnar released it from the bank rule (BankRelease) - no new key, no index
column: the sidecar is where it is read."""
from __future__ import annotations

import datetime as dt
import logging
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Mapping

from ..archive.archived_document import ArchivedDocument
from ..archive.classification_info import ClassificationInfo
from ..archive.document_header import DocumentHeader
from ..archive.provenance import Provenance
from ..archive.reference import Reference
from ..archive.sidecar import Sidecar
from ..archive.tag_catalog import TagCatalog
from ..archive.tag_key import TagKey
from ..archive.transcription_info import TranscriptionInfo
from ..classification.classification_stamp import ClassificationStamp
from ..title_slug import TitleSlug
from ..transcription.transcription_result import TranscriptionResult
from .bank_release import BankRelease
from .intake_presets import IntakePresets

log = logging.getLogger("papierkram.documents.intake")


class HeaderBuilder:
    FALLBACK_SLUG = "dokument"
    COST_STEP = Decimal("0.000001")     # transkription.kosten_usd: a millionth of a USD
    PSEUDONYM_LABEL = "Pseudonymisiert"

    def __init__(self, catalog: TagCatalog, today: dt.date, spellings: Mapping[str, Counter] | None = None):
        self.catalog = catalog
        self.today = today
        self.spellings = spellings or {}

    def base(self, sha256: str, original: str, local: bool, provenance: Provenance | None = None,
             fingerprint: str = "") -> DocumentHeader:
        """the fields of a new document that no transcription owns"""
        info = TranscriptionInfo(quelle="lokal", modell="", prompt_version=0, datum=self.today)
        return DocumentHeader(id=sha256, original=original, eingang=self.today, transkription=info,
                              nur_lokal=local, textabdruck=fingerprint,
                              herkunft=(provenance,) if provenance is not None else ())

    def version(self, base: DocumentHeader, main: DocumentHeader, result: TranscriptionResult) -> Sidecar:
        """a further version of main: local text, main's descriptive fields, fassung_von = main.id"""
        info = TranscriptionInfo(quelle="lokal", modell="", prompt_version=0, datum=self.today)
        header = base.replace(
            datum=main.datum, absender=main.absender, titel=main.titel, zusammenfassung=main.zusammenfassung,
            betrag_cent=main.betrag_cent, referenzen=main.referenzen, nur_lokal=base.nur_lokal or main.nur_lokal,
            seiten=result.seiten if result.seiten is not None else base.seiten, transkription=info,
            fassung_von=main.id)
        return Sidecar(header, result.text).stamped()

    def transcribed(self, base: DocumentHeader, result: TranscriptionResult) -> Sidecar:
        """every model-owned field from the result, everything else from base; stamped. An API result
        records its measured cost (all calls of a document in page ranges, each part at its model and
        cache price - TranscriptionResult.usage), rounded to a millionth of a USD"""
        info = TranscriptionInfo(quelle=result.quelle, modell=result.modell, prompt_version=result.prompt_version,
                                 datum=self.today, input_tokens=result.input_tokens,
                                 output_tokens=result.output_tokens, kosten_usd=self._cost(result))
        header = base.replace(
            datum=result.datum, absender=self._text(result.absender), titel=self._text(result.titel),
            zusammenfassung=self._text(result.zusammenfassung), tags=self.tags(self._model_tags(result.tags)),
            betrag_cent=result.betrag_cent, faellig=result.faellig, frist=result.frist,
            frist_text=self._text(result.frist_text), handlungsbedarf=self._text(result.handlungsbedarf),
            referenzen=[Reference(self._text(a), self._text(w)) for a, w in result.referenzen
                        if self._text(a) and self._text(w)],
            seiten=result.seiten if result.seiten is not None else base.seiten, transkription=info,
            kommentare=self._pseudonym_note(base.kommentare, result.pseudonymised))
        if result.classification is not None:      # the answer classified too; hand-set values stay
            header = ClassificationStamp.program(header, result.classification, ClassificationInfo.API, result.modell,
                                                 self.today)
        return Sidecar(header, result.text).stamped()

    def _pseudonym_note(self, comments: tuple[str, ...], replacements: int | None) -> tuple[str, ...]:
        """the header comment of a header made from pseudonymised text (documents/pseudonym): one line,
        renewed by every transcription, dropped by one that was not pseudonymised - counts only, no term"""
        kept = tuple(c for c in comments if not c.startswith(f"# {self.PSEUDONYM_LABEL}:"))
        if replacements is None:
            return kept
        return (*kept, f"# {self.PSEUDONYM_LABEL}: Kopf aus pseudonymisiertem Text erstellt ({replacements} "
                       f"Ersetzungen), {self.today.isoformat()}")

    @classmethod
    def _cost(cls, result: TranscriptionResult) -> Decimal | None:
        if result.quelle != "api":
            return None
        cost = result.usage.cost()
        return cost.quantize(cls.COST_STEP, rounding=ROUND_HALF_UP) if cost is not None else None

    def bank_released(self, header: DocumentHeader) -> DocumentHeader:
        """header with the comment that its content went to the API by Gunnar's release from the bank
        rule ([freigabe] in regeln/archivquellen.toml); once - an existing note is kept as it is"""
        note = f"# {BankRelease.LABEL}: trotz Bankregel an die API ({BankRelease.WHERE}), {self.today.isoformat()}"
        if any(c.startswith(f"# {BankRelease.LABEL}:") for c in header.kommentare):
            return header
        return header.replace(kommentare=(*header.kommentare, note))

    def with_presets(self, sidecar: Sidecar, presets: IntakePresets) -> Sidecar:
        h = sidecar.header
        changes = {}
        if presets.akten:
            changes["akten"] = self.akten(h.akten, presets.akten)
        if presets.tags:
            changes["tags"] = self.tags(presets.tags, start=h.tags)
        if presets.datum is not None:
            changes["datum"] = presets.datum
        if presets.titel:
            changes["titel"] = presets.titel.strip()
        if presets.bereich or presets.bereich_text or presets.bereich_offen:
            changes.update(bereich=presets.bereich, bereich_text=presets.bereich_text,
                           bereich_offen=presets.bereich_offen)
        if presets.scan_hinweis:
            changes["scan_hinweis"] = presets.scan_hinweis
        return Sidecar(h.replace(**changes), sidecar.text) if changes else sidecar

    def tags(self, tags: Iterable[str], start: Iterable[str] = ()) -> tuple[str, ...]:
        """start as it is, then each new tag in its display form unless its key is already there"""
        result = list(start)
        keys = {TagKey.of(t) for t in result if TagKey.is_valid(t)}
        for tag in tags:
            if not TagKey.is_valid(tag):
                log.info("tag %r dropped: no letters or digits", tag)
                continue
            key = TagKey.of(tag)
            if key not in keys:
                keys.add(key)
                result.append(self.catalog.display(tag, self.spellings))
        return tuple(result)

    @staticmethod
    def _model_tags(tags: Iterable[str]) -> list[str]:
        result = []
        for tag in tags:
            if TagKey.is_valid(tag) and TagKey.of(tag) == TagKey.of(ArchivedDocument.DONE_TAG):
                log.info("tag %r from the model dropped: reserved for Gunnar", tag)
                continue
            result.append(tag)
        return result

    @staticmethod
    def akten(current: Iterable[str], more: Iterable[str]) -> tuple[str, ...]:
        return tuple(dict.fromkeys([*current, *more]))

    def slug(self, result: TranscriptionResult, presets: IntakePresets, original: str) -> str:
        """the <slug> of the stored name: a preset title, else the model's kurzname, else its title,
        else the original file name"""
        return self.slug_of(presets.titel, result.kurzname, result.titel, original.rsplit(".", 1)[0])

    def slug_of(self, *texts: str | None) -> str:
        """the slug of the first text that makes one, else FALLBACK_SLUG"""
        for text in texts:
            try:
                return TitleSlug.make(text or "")
            except ValueError:
                continue
        return self.FALLBACK_SLUG

    @staticmethod
    def _text(value) -> str:
        return (value or "").strip()
