"""One cached header call of a planned document (scan/koepfe/<key>.json): the header fields the archive's
HeaderPrompt filled, for exactly these ordered pages, with the model, prompt version, usage and price of the
call. to_result() makes the TranscriptionResult the intake stores (transcript and usage from the caller)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace

from ...transcription.transcription_result import TranscriptionResult
from ...transcription.transcription_usage import TranscriptionUsage
from ..ai.usage_record import UsageRecord
from ..scan_error import ScanError
from ..scan_json import ScanJson


@dataclass(frozen=True)
class HeaderEntry:
    VERSION = 1
    KEYS = ("version", "seiten", "modell", "prompt_version", "usage", "usd", "datum", "kopf")
    HEADER_KEYS = ("datum", "absender", "titel", "kurzname", "zusammenfassung", "tags", "betrag_cent", "faellig",
                   "frist", "frist_text", "handlungsbedarf", "referenzen")

    pages: tuple[str, ...]
    model: str
    prompt_version: int
    usage: dict
    usd: str
    made: str
    header: dict

    @classmethod
    def of_result(cls, result: TranscriptionResult, pages: tuple[str, ...], made: str) -> "HeaderEntry":
        usage = result.usage
        header = {"datum": cls._day(result.datum), "absender": result.absender, "titel": result.titel,
                  "kurzname": result.kurzname, "zusammenfassung": result.zusammenfassung, "tags": list(result.tags),
                  "betrag_cent": result.betrag_cent, "faellig": cls._day(result.faellig),
                  "frist": cls._day(result.frist), "frist_text": result.frist_text,
                  "handlungsbedarf": result.handlungsbedarf, "referenzen": [list(r) for r in result.referenzen]}
        return cls(pages=tuple(pages), model=result.modell, prompt_version=result.prompt_version,
                   usage=UsageRecord.to_dict(usage), usd=UsageRecord.usd(usage), made=made, header=header)

    @property
    def usage_record(self) -> TranscriptionUsage:
        return UsageRecord.to_usage(self.usage)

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
            cache_read_tokens=usage.cache_read_tokens, usage_detail=replace(usage))

    def to_dict(self) -> dict:
        return {"version": self.VERSION, "seiten": list(self.pages), "modell": self.model,
                "prompt_version": self.prompt_version, "usage": dict(self.usage), "usd": self.usd,
                "datum": self.made, "kopf": dict(self.header)}

    @classmethod
    def from_dict(cls, data: dict, where: str) -> "HeaderEntry":
        ScanJson.fields(data, cls.KEYS, where)
        if not isinstance(data["kopf"], dict) or set(data["kopf"]) != set(cls.HEADER_KEYS):
            raise ScanError(f"{where}: 'kopf' hat nicht die Felder {cls.HEADER_KEYS}")
        return cls(pages=tuple(data["seiten"]), model=str(data["modell"]), prompt_version=int(data["prompt_version"]),
                   usage=dict(data["usage"]), usd=str(data["usd"]), made=str(data["datum"]), header=dict(data["kopf"]))

    @staticmethod
    def _day(value: dt.date | None) -> str | None:
        return value.isoformat() if value is not None else None

    @staticmethod
    def _date(value: str | None) -> dt.date | None:
        return dt.date.fromisoformat(value) if value else None
