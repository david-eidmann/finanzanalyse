"""Strict reading and canonical writing of a sidecar header (TOML between the '+++' lines).

Reading: an unknown key, a missing key, a wrong type, a bad date or an id that is not 64 hex is a
SidecarError naming the file and the key ('herkunft[2].pfad'). Writing: fixed key order, optional
keys (datum, bereich, bereich_text, bereich_offen, betrag_cent, faellig, frist, seiten, scan_hinweis,
nur_lokal, textabdruck, fassung_von, nicht_fassung_von, referenzen, herkunft, transkription.kosten_usd,
transkription.stand, wichtigkeit, kategorie, unterkategorie, [einstufung] with its kosten_usd and stand; in a [[herkunft]] every key but art and pfad - and seiten of art scan) omitted
when empty, required text keys written as "" - so read -> write of an untouched sidecar is
byte-identical (also of one written before an optional key existed).
The chunk label (bereich, bereich_text, bereich_offen: where the paper lies) follows akten - it is
filing like the Akten; scan_hinweis follows seiten - it is about the pages. bereich_offen is written
only when true and never together with a bereich or bereich_text (open = the label is not known yet).
Comments ('#', on their own line or after a value) are read into DocumentHeader.kommentare and
written as comment lines at the top of the header: a hand note survives every program write, it
only moves there. Integers must fit the index (signed 64 bit)."""
from __future__ import annotations

import datetime as dt
import re
import tomllib
from decimal import Decimal

from ...contracts.akte_layout import AkteLayout
from ...core.toml_comments import TomlComments
from ...core.toml_writer import TomlWriter
from .classification_info import ClassificationInfo
from .document_header import DocumentHeader
from .field_fingerprint import FieldFingerprint
from .provenance import Provenance
from .reference import Reference
from .sidecar_error import SidecarError
from .tag_key import TagKey
from .transcription_info import TranscriptionInfo


class SidecarHeaderCodec:
    SHA256 = re.compile(r"^[0-9a-f]{64}$")
    FINGERPRINT = re.compile(r"^[0-9a-f]{" + str(FieldFingerprint.LENGTH) + r"}$")
    REQUIRED = ("id", "original", "eingang", "absender", "titel", "zusammenfassung", "tags", "akten",
                "frist_text", "handlungsbedarf", "transkription")
    OPTIONAL = ("datum", "bereich", "bereich_text", "bereich_offen", "betrag_cent", "faellig", "frist", "seiten",
                "scan_hinweis", "nur_lokal", "textabdruck", "fassung_von", "nicht_fassung_von", "referenzen",
                "herkunft", "wichtigkeit", "kategorie", "unterkategorie", "einstufung")
    CLASSIFICATION_KEYS = ("quelle", "modell", "datum")
    CATEGORY_KEY = re.compile(r"^[a-z0-9_]{1,40}$")
    IMPORTANCE = (1, 10)
    TRANSCRIPTION_KEYS = ("quelle", "modell", "prompt_version", "datum", "input_tokens", "output_tokens")
    COST = re.compile(r"^[0-9]{1,9}(\.[0-9]{1,12})?$")     # transkription.kosten_usd: decimal text, USD
    INT_MIN, INT_MAX = -2 ** 63, 2 ** 63 - 1   # what the index (SQLite INTEGER) can hold

    def __init__(self, source: str):
        self.source = source   # file name for the messages

    # --- reading -----------------------------------------------------------------------------------
    def parse(self, toml_text: str) -> DocumentHeader:
        try:
            data = tomllib.loads(toml_text)
        except tomllib.TOMLDecodeError as e:
            raise SidecarError(f"{self.source}: Kopf ist kein gültiges TOML ({e})") from None
        self._check_keys(data, self.REQUIRED, self.OPTIONAL, "")
        sha = self._str(data, "id")
        if not self.SHA256.match(sha):
            raise self._error("id", "64 Hex-Zeichen (SHA-256, klein) erwartet")
        tags = self._str_list(data, "tags")
        for tag in tags:
            if not TagKey.is_valid(tag):
                raise self._error("tags", f"{tag!r} hat keine Buchstaben oder Ziffern")
        nur_lokal = self._opt_bool(data, "nur_lokal")
        bereich, bereich_text = self._opt_str(data, "bereich", ""), self._opt_str(data, "bereich_text", "")
        bereich_offen = self._opt_bool(data, "bereich_offen")
        if bereich_offen and (bereich.strip() or bereich_text.strip()):
            raise self._error("bereich_offen", "true verträgt sich nicht mit bereich/bereich_text "
                                               "(offen = der Trennzettel ist noch nicht gescannt)")
        fassung_von = self._opt_sha(data, "fassung_von", sha)
        nicht_fassung_von = self._sha_list(data, "nicht_fassung_von", sha)
        if fassung_von and fassung_von in nicht_fassung_von:
            raise self._error("nicht_fassung_von", f"{fassung_von[:8]}… steht auch in fassung_von")
        return DocumentHeader(
            id=sha, original=self._str(data, "original"), eingang=self._date(data, "eingang"),
            datum=self._opt_date(data, "datum"), absender=self._str(data, "absender"),
            titel=self._str(data, "titel"), zusammenfassung=self._str(data, "zusammenfassung"),
            tags=tuple(tags), akten=self._akten(data), bereich=bereich, bereich_text=bereich_text,
            bereich_offen=bereich_offen, scan_hinweis=self._opt_str(data, "scan_hinweis", ""),
            betrag_cent=self._opt_int(data, "betrag_cent", None),
            faellig=self._opt_date(data, "faellig"), frist=self._opt_date(data, "frist"),
            frist_text=self._str(data, "frist_text"), handlungsbedarf=self._str(data, "handlungsbedarf"),
            referenzen=self._references(data), seiten=self._opt_int(data, "seiten", 0),
            nur_lokal=nur_lokal, textabdruck=self._opt_sha(data, "textabdruck", None), fassung_von=fassung_von,
            nicht_fassung_von=nicht_fassung_von, herkunft=self._provenances(data),
            transkription=self._transcription(data), kommentare=TomlComments.of(toml_text),
            **self._classification(data))

    def _classification(self, data: dict) -> dict:
        """wichtigkeit (1..10), kategorie, unterkategorie (keys a-z0-9_; a sub-category needs its main
        category) and the [einstufung] table - all optional"""
        low, high = self.IMPORTANCE
        importance = self._opt_int(data, "wichtigkeit", low)
        if importance is not None and importance > high:
            raise self._error("wichtigkeit", f"ganze Zahl von {low} bis {high} erwartet")
        main, sub = self._opt_str(data, "kategorie"), self._opt_str(data, "unterkategorie")
        for key, value in (("kategorie", main), ("unterkategorie", sub)):
            if key in data and not self.CATEGORY_KEY.match(value):
                raise self._error(key, "Schlüssel aus regeln/einstufung.toml erwartet (a-z, 0-9, _)")
        if sub and not main:
            raise self._error("unterkategorie", "nur zusammen mit kategorie")
        return {"wichtigkeit": importance, "kategorie": main, "unterkategorie": sub,
                "einstufung": self._classification_info(data)}

    def _classification_info(self, data: dict) -> ClassificationInfo | None:
        if "einstufung" not in data:
            return None
        t = data["einstufung"]
        p = "einstufung."
        if not isinstance(t, dict):
            raise self._error("einstufung", "Tabelle [einstufung] erwartet")
        self._check_keys(t, self.CLASSIFICATION_KEYS, ("kosten_usd", "stand"), p)
        quelle = self._str(t, "quelle", p)
        if quelle not in ClassificationInfo.SOURCES:
            raise self._error(p + "quelle", f"{quelle!r}: erlaubt {', '.join(ClassificationInfo.SOURCES)}")
        stand = t.get("stand", {})
        if not isinstance(stand, dict):
            raise self._error(p + "stand", "Tabelle [einstufung.stand] erwartet")
        self._check_keys(stand, (), ClassificationInfo.FIELDS, p + "stand.")
        for key, value in stand.items():
            if not isinstance(value, str) or not self.FINGERPRINT.match(value):
                raise self._error(f"{p}stand.{key}", f"{FieldFingerprint.LENGTH} Hex-Zeichen erwartet")
        return ClassificationInfo(quelle=quelle, modell=self._str(t, "modell", p), datum=self._date(t, "datum", p),
                                  kosten_usd=self._cost(t, p),
                                  stand={k: stand[k] for k in ClassificationInfo.FIELDS if k in stand})

    def _opt_bool(self, data: dict, key: str) -> bool:
        value = data.get(key, False)
        if not isinstance(value, bool):
            raise self._error(key, "true oder false erwartet")
        return value

    def _opt_sha(self, data: dict, key: str, own: str | None) -> str:
        """64 lower hex or "" (absent); own: the document's id, which the value must not be"""
        if key not in data:
            return ""
        value = self._str(data, key)
        if value and not self.SHA256.match(value):
            raise self._error(key, "64 Hex-Zeichen (SHA-256, klein) erwartet")
        if own is not None and value == own:
            raise self._error(key, "verweist auf das Dokument selbst")
        return value

    def _sha_list(self, data: dict, key: str, own: str) -> tuple[str, ...]:
        if key not in data:
            return ()
        values = self._str_list(data, key)
        for value in values:
            if not self.SHA256.match(value):
                raise self._error(key, f"{value!r}: 64 Hex-Zeichen (SHA-256, klein) erwartet")
            if value == own:
                raise self._error(key, "verweist auf das Dokument selbst")
        if len(set(values)) != len(values):
            raise self._error(key, "eine id steht doppelt darin")
        return tuple(values)

    def _provenances(self, data: dict) -> tuple[Provenance, ...]:
        raw = data.get("herkunft", [])
        if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
            raise self._error("herkunft", "Liste von [[herkunft]]-Tabellen erwartet")
        return tuple(self._provenance(item, f"herkunft[{i}].") for i, item in enumerate(raw, 1))

    def _provenance(self, item: dict, prefix: str) -> Provenance:
        if "art" not in item:
            raise self._error(prefix + "art", "fehlt")
        art = self._str(item, "art", prefix)
        if art not in Provenance.KINDS:
            raise self._error(prefix + "art", f"{art!r}: erlaubt {', '.join(Provenance.KINDS)}")
        allowed = Provenance.keys_of(art)
        unknown = sorted(set(item) - {"art", *allowed})
        if unknown:
            raise self._error(prefix + unknown[0], f"bei art {art!r} nicht erlaubt (erlaubt: {', '.join(allowed)})")
        if art == Provenance.MAIL:
            return Provenance.mail(
                datum=self._opt_date(item, "datum", prefix), absender=self._opt_str(item, "absender", prefix),
                betreff=self._opt_str(item, "betreff", prefix), anhang=self._opt_str(item, "anhang", prefix),
                message_id=self._opt_str(item, "message_id", prefix),
                mail_id=self._opt_int(item, "mail_id", 0, prefix))
        if "pfad" not in item:
            raise self._error(prefix + "pfad", "fehlt")
        pfad = self._str(item, "pfad", prefix)
        if not pfad:
            raise self._error(prefix + "pfad", "leer")
        if art == Provenance.SCAN:
            if "seiten" not in item:
                raise self._error(prefix + "seiten", "fehlt")
            seiten = self._str(item, "seiten", prefix)
            if not Provenance.PAGES.match(seiten):
                raise self._error(prefix + "seiten", f"{seiten!r}: Seiten des Scans erwartet, z. B. \"3-5,7\"")
            return Provenance.scan(pfad, seiten, self._opt_datetime(item, "geaendert", prefix))
        return Provenance(art, pfad=pfad, geaendert=self._opt_datetime(item, "geaendert", prefix))

    def _opt_str(self, data: dict, key: str, prefix: str = "") -> str:
        return self._str(data, key, prefix) if key in data else ""

    def _opt_datetime(self, data: dict, key: str, prefix: str) -> dt.datetime | None:
        if key not in data:
            return None
        value = data[key]
        if type(value) is not dt.datetime or value.tzinfo is not None or value.microsecond:
            raise self._error(prefix + key, "lokale Zeit JJJJ-MM-TTTHH:MM:SS (ohne Anführungszeichen, ohne "
                                            "Zeitzone und Sekundenbruchteile) erwartet")
        return value

    def _akten(self, data: dict) -> tuple[str, ...]:
        result = []
        for key in self._str_list(data, "akten"):
            try:
                canonical = AkteLayout.check_key(key)
            except ValueError as e:
                raise self._error("akten", str(e)) from None
            if canonical != key:
                raise self._error("akten", f"{key!r} bitte als {canonical!r} schreiben")
            result.append(key)
        return tuple(result)

    def _references(self, data: dict) -> tuple[Reference, ...]:
        raw = data.get("referenzen", [])
        if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
            raise self._error("referenzen", "Liste von [[referenzen]]-Tabellen erwartet")
        result = []
        for i, item in enumerate(raw, 1):
            prefix = f"referenzen[{i}]."
            self._check_keys(item, ("art", "wert"), (), prefix)
            result.append(Reference(self._str(item, "art", prefix), self._str(item, "wert", prefix)))
        return tuple(result)

    def _transcription(self, data: dict) -> TranscriptionInfo:
        t = data["transkription"]
        if not isinstance(t, dict):
            raise self._error("transkription", "Tabelle [transkription] erwartet")
        p = "transkription."
        self._check_keys(t, self.TRANSCRIPTION_KEYS, ("kosten_usd", "stand"), p)
        quelle = self._str(t, "quelle", p)
        if quelle not in TranscriptionInfo.SOURCES:
            raise self._error(p + "quelle", f"{quelle!r}: erlaubt {', '.join(TranscriptionInfo.SOURCES)}")
        stand = t.get("stand", {})
        if not isinstance(stand, dict):
            raise self._error(p + "stand", "Tabelle [transkription.stand] erwartet")
        self._check_keys(stand, (), FieldFingerprint.MODEL_FIELDS, p + "stand.")
        for key, value in stand.items():
            if not isinstance(value, str) or not self.FINGERPRINT.match(value):
                raise self._error(f"{p}stand.{key}", f"{FieldFingerprint.LENGTH} Hex-Zeichen erwartet")
        return TranscriptionInfo(
            quelle=quelle, modell=self._str(t, "modell", p),
            prompt_version=self._opt_int(t, "prompt_version", 0, p), datum=self._date(t, "datum", p),
            input_tokens=self._opt_int(t, "input_tokens", 0, p),
            output_tokens=self._opt_int(t, "output_tokens", 0, p),
            stand={k: stand[k] for k in FieldFingerprint.MODEL_FIELDS if k in stand},
            kosten_usd=self._cost(t, p))

    def _cost(self, t: dict, prefix: str) -> Decimal | None:
        if "kosten_usd" not in t:
            return None
        value = t["kosten_usd"]
        if not isinstance(value, str) or not self.COST.match(value):
            raise self._error(prefix + "kosten_usd", "Betrag in USD als Text erwartet, z. B. \"0.123456\"")
        return Decimal(value)

    def _check_keys(self, data: dict, required: tuple, optional: tuple, prefix: str) -> None:
        unknown = sorted(set(data) - set(required) - set(optional))
        if unknown:
            raise self._error(prefix + unknown[0], "unbekannter Schlüssel")
        missing = [k for k in required if k not in data]
        if missing:
            raise self._error(prefix + missing[0], "fehlt")

    def _str(self, data: dict, key: str, prefix: str = "") -> str:
        value = data[key]
        if not isinstance(value, str):
            raise self._error(prefix + key, "Text erwartet")
        return value

    def _str_list(self, data: dict, key: str) -> list[str]:
        value = data[key]
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise self._error(key, "Liste von Texten erwartet")
        return value

    def _date(self, data: dict, key: str, prefix: str = "") -> dt.date:
        value = data[key]
        if type(value) is not dt.date:   # a datetime is a date subclass, but not allowed here
            raise self._error(prefix + key, "Datum JJJJ-MM-TT (ohne Anführungszeichen) erwartet")
        return value

    def _opt_date(self, data: dict, key: str, prefix: str = "") -> dt.date | None:
        return self._date(data, key, prefix) if key in data else None

    def _opt_int(self, data: dict, key: str, minimum: int | None, prefix: str = "") -> int | None:
        if key not in data:
            return None
        value = data[key]
        low = self.INT_MIN if minimum is None else minimum
        if type(value) is not int or not low <= value <= self.INT_MAX:
            raise self._error(prefix + key, f"ganze Zahl von {low} bis {self.INT_MAX} erwartet")
        return value

    def _error(self, key: str, text: str) -> SidecarError:
        return SidecarError(f"{self.source}: Schlüssel {key!r}: {text}")

    # --- writing -----------------------------------------------------------------------------------
    @classmethod
    def render(cls, h: DocumentHeader) -> str:
        """the header TOML (without the '+++' lines), LF, ends with a newline"""
        v = TomlWriter.value
        lines = [cls._comment(c) for c in h.kommentare]
        lines += [f"id = {v(h.id)}", f"original = {v(h.original)}", f"eingang = {v(h.eingang)}"]
        if h.datum is not None:
            lines.append(f"datum = {v(h.datum)}")
        lines += [f"absender = {v(h.absender)}", f"titel = {v(h.titel)}",
                  f"zusammenfassung = {v(h.zusammenfassung)}", f"tags = {v(list(h.tags))}",
                  f"akten = {v(list(h.akten))}"]
        for key in ("bereich", "bereich_text"):
            if getattr(h, key):
                lines.append(f"{key} = {v(getattr(h, key))}")
        if h.bereich_offen:
            lines.append("bereich_offen = true")
        for key in ("betrag_cent", "faellig", "frist"):
            if getattr(h, key) is not None:
                lines.append(f"{key} = {v(getattr(h, key))}")
        lines += [f"frist_text = {v(h.frist_text)}", f"handlungsbedarf = {v(h.handlungsbedarf)}"]
        if h.wichtigkeit is not None:
            lines.append(f"wichtigkeit = {v(h.wichtigkeit)}")
        for key in ("kategorie", "unterkategorie"):
            if getattr(h, key):
                lines.append(f"{key} = {v(getattr(h, key))}")
        if h.seiten is not None:
            lines.append(f"seiten = {v(h.seiten)}")
        if h.scan_hinweis:
            lines.append(f"scan_hinweis = {v(h.scan_hinweis)}")
        if h.nur_lokal:
            lines.append("nur_lokal = true")
        for key in ("textabdruck", "fassung_von"):
            if getattr(h, key):
                lines.append(f"{key} = {v(getattr(h, key))}")
        if h.nicht_fassung_von:
            lines.append(f"nicht_fassung_von = {v(list(h.nicht_fassung_von))}")
        for ref in h.referenzen:
            lines += ["", "[[referenzen]]", f"art = {v(ref.art)}", f"wert = {v(ref.wert)}"]
        for p in h.herkunft:
            lines += ["", "[[herkunft]]", f"art = {v(p.art)}"]
            lines += [f"{key} = {v(getattr(p, key))}" for key in p.keys() if getattr(p, key) not in (None, "")]
        t = h.transkription
        table = {"quelle": t.quelle, "modell": t.modell, "prompt_version": t.prompt_version, "datum": t.datum,
                 "input_tokens": t.input_tokens, "output_tokens": t.output_tokens}
        if t.kosten_usd is not None:
            table["kosten_usd"] = str(t.kosten_usd)
        if t.stand:
            table["stand"] = {k: t.stand[k] for k in FieldFingerprint.MODEL_FIELDS if k in t.stand}
        lines += [""] + TomlWriter.table("transkription", table)
        c = h.einstufung
        if c is not None:
            table = {"quelle": c.quelle, "modell": c.modell, "datum": c.datum}
            if c.kosten_usd is not None:
                table["kosten_usd"] = str(c.kosten_usd)
            if c.stand:
                table["stand"] = {k: c.stand[k] for k in ClassificationInfo.FIELDS if k in c.stand}
            lines += [""] + TomlWriter.table("einstufung", table)
        return "\n".join(lines) + "\n"

    @staticmethod
    def _comment(text: str) -> str:
        """one comment line; anything that would break the header (a line break, a '+++' line)
        cannot come from a read header, but a caller may build one. Only TOML's own line breaks
        count: U+2028, U+2029, U+0085 and the like are ordinary characters of a comment and stay"""
        line = " ".join(str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")).rstrip()
        return line if line.startswith("#") else "# " + line
