"""One cached header call of a planned document (scan/koepfe/<key>.json): the header fields the archive's
HeaderPrompt filled, for exactly these ordered pages, with the model, prompt version, usage and price of the
call, and the sha256 of the exact transcript it was made from. bank: "" for a header from the API; else the
bank rule's refusal - the header was built locally WITHOUT any call (LocalTranscriber on the transcript: titel,
absender, datum from the grouping's hints), model "" and no usage. to_result() makes the TranscriptionResult
the intake stores (transcript and usage from the caller). The classification of the call (wichtigkeit, kategorie
'haupt/unter') is kept in 'kopf' when the call made one (CLASSIFICATION_KEYS, optional: older entries lack them).
Optional keys, written only when set (older entries lack them and stay readable): 'pseudonymisiert' - the call
went out pseudonymised, its replacements (TranscriptionResult.pseudonymised: the sidecar's '# Pseudonymisiert'
line); 'statt_privat' - this API header replaces one built locally because of the private name list (HeaderStage
with [pseudonym] familiengespraeche_zur_api on): a document filed with the local one gets it (FiledHeaderUpdate);
'abgelegt_erneuern' - the header was made for a document that is FILED already (text changed since, e.g. a
tie-break settled a number, or the private catch-up): the filing stage rewrites that document's sidecar and then
drops the key (FiledHeaderUpdate) - so a rerun does nothing."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace

from ...classification.classification import Classification
from ...transcription.transcription_result import TranscriptionResult
from ...transcription.transcription_usage import TranscriptionUsage
from ..ai.usage_record import UsageRecord
from ..scan_error import ScanError
from ..scan_json import ScanJson
from .header_private_check import HeaderPrivateCheck


@dataclass(frozen=True)
class HeaderEntry:
    VERSION = 1
    KEYS = ("version", "seiten", "modell", "prompt_version", "usage", "usd", "datum", "kopf", "abschrift_sha256")
    OPTIONAL = ("bankregel", "pseudonymisiert", "statt_privat", "abgelegt_erneuern")
    HEADER_KEYS = ("datum", "absender", "titel", "kurzname", "zusammenfassung", "tags", "betrag_cent", "faellig",
                   "frist", "frist_text", "handlungsbedarf", "referenzen")
    CLASSIFICATION_KEYS = ("wichtigkeit", "kategorie")

    pages: tuple[str, ...]
    model: str
    prompt_version: int
    usage: dict
    usd: str
    made: str
    header: dict
    text_sha256: str = ""
    bank: str = ""
    pseudonymised: int | None = None      # replacements of the pseudonymised call; None = not known / not one
    replaces_private: bool = False        # replaces a header built locally for the private name list
    update_filed: bool = False            # made for a filed document whose sidecar still has to take it

    @property
    def private(self) -> bool:
        """built locally because the transcript names someone of the private name list (not the bank rule)"""
        return self.private_reason(self.bank)

    @staticmethod
    def private_reason(reason: str) -> bool:
        return HeaderPrivateCheck.MARK in reason

    @classmethod
    def of_result(cls, result: TranscriptionResult, pages: tuple[str, ...], made: str, text_sha256: str,
                  bank: str = "", replaces_private: bool = False, update_filed: bool = False) -> "HeaderEntry":
        usage = result.usage if result.modell else None
        header = {"datum": cls._day(result.datum), "absender": result.absender, "titel": result.titel,
                  "kurzname": result.kurzname, "zusammenfassung": result.zusammenfassung, "tags": list(result.tags),
                  "betrag_cent": result.betrag_cent, "faellig": cls._day(result.faellig),
                  "frist": cls._day(result.frist), "frist_text": result.frist_text,
                  "handlungsbedarf": result.handlungsbedarf, "referenzen": [list(r) for r in result.referenzen]}
        if result.classification is not None:
            header.update(wichtigkeit=result.classification.wichtigkeit, kategorie=result.classification.pair)
        return cls(pages=tuple(pages), model=result.modell, prompt_version=result.prompt_version,
                   usage=UsageRecord.to_dict(usage) if usage is not None else {},
                   usd=UsageRecord.usd(usage) if usage is not None else "", made=made, header=header,
                   text_sha256=text_sha256, bank=bank,
                   pseudonymised=result.pseudonymised if result.modell else None, replaces_private=replaces_private,
                   update_filed=update_filed)

    @property
    def usage_record(self) -> TranscriptionUsage | None:
        """the header call's usage; None for a header built locally (bank rule)"""
        return UsageRecord.to_usage(self.usage) if self.usage else None

    def to_result(self, text: str, pages: int, usage: TranscriptionUsage, model: str) -> TranscriptionResult:
        h = self.header
        return TranscriptionResult(
            text=text, datum=self._date(h["datum"]), absender=h["absender"], titel=h["titel"],
            kurzname=h["kurzname"], zusammenfassung=h["zusammenfassung"], tags=tuple(h["tags"]),
            betrag_cent=h["betrag_cent"], faellig=self._date(h["faellig"]), frist=self._date(h["frist"]),
            frist_text=h["frist_text"], handlungsbedarf=h["handlungsbedarf"],
            referenzen=tuple((str(a), str(b)) for a, b in h["referenzen"]), seiten=pages, quelle="api",
            modell=model, prompt_version=self.prompt_version, input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens, cache_write_tokens=usage.cache_write_tokens,
            cache_read_tokens=usage.cache_read_tokens, usage_detail=replace(usage), classification=self._classification(),
            pseudonymised=self.pseudonymised)

    def _classification(self) -> Classification | None:
        if "kategorie" not in self.header:
            return None
        main, _, sub = str(self.header["kategorie"]).partition("/")
        return Classification(self.header.get("wichtigkeit"), main, sub)

    def to_dict(self) -> dict:
        return {"version": self.VERSION, "seiten": list(self.pages), "modell": self.model,
                "prompt_version": self.prompt_version, "usage": dict(self.usage), "usd": self.usd,
                "datum": self.made, "kopf": dict(self.header), "abschrift_sha256": self.text_sha256,
                **({"bankregel": self.bank} if self.bank else {}),
                **({"pseudonymisiert": self.pseudonymised} if self.pseudonymised is not None else {}),
                **({"statt_privat": True} if self.replaces_private else {}),
                **({"abgelegt_erneuern": True} if self.update_filed else {})}

    @classmethod
    def from_dict(cls, data: dict, where: str) -> "HeaderEntry":
        ScanJson.fields(data, cls.KEYS, where, cls.OPTIONAL)
        if not isinstance(data["kopf"], dict) or (set(data["kopf"]) - set(cls.CLASSIFICATION_KEYS)
                                                  != set(cls.HEADER_KEYS)):
            raise ScanError(f"{where}: 'kopf' hat nicht die Felder {cls.HEADER_KEYS}")
        return cls(pages=tuple(data["seiten"]), model=str(data["modell"]), prompt_version=int(data["prompt_version"]),
                   usage=dict(data["usage"]), usd=str(data["usd"]), made=str(data["datum"]), header=dict(data["kopf"]),
                   text_sha256=str(data["abschrift_sha256"]), bank=str(data.get("bankregel", "")),
                   pseudonymised=int(data["pseudonymisiert"]) if data.get("pseudonymisiert") is not None else None,
                   replaces_private=bool(data.get("statt_privat", False)),
                   update_filed=bool(data.get("abgelegt_erneuern", False)))

    @staticmethod
    def _day(value: dt.date | None) -> str | None:
        return value.isoformat() if value is not None else None

    @staticmethod
    def _date(value: str | None) -> dt.date | None:
        return dt.date.fromisoformat(value) if value else None
