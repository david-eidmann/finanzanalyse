"""Invented page places for the grouping tests: a stack described as feeds of short page specs.

spec per page: "leer", "sichtschutz", "trenner:V1:Vogler Ordner", or a dict of answer fields for a content
page (art 'inhalt' by default). Hashes are derived from feed and page numbers."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class FakeReading:
    answer: dict
    prompt_version: int = 0
    role: str = "lesen"

    @property
    def art(self) -> str:
        return self.answer["art"]


@dataclass
class FakeLocal:
    kind: str


@dataclass
class FakeRecord:
    """PageVerdict reads local/check/readings: the class is the reading's art, else the local kind"""
    hash: str
    kind: str
    rotation: int = 0
    reading: FakeReading | None = None
    check: None = None

    @property
    def local(self) -> FakeLocal:
        return FakeLocal(self.kind)

    @property
    def readings(self) -> tuple:
        return (self.reading,) if self.reading is not None else ()


@dataclass
class FakeFeed:
    nr: int
    blocked: str = ""


@dataclass
class FakePlace:
    feed: FakeFeed
    number: int
    record: FakeRecord
    position: int = 0

    @property
    def ref(self) -> str:
        return f"{self.feed.nr}.{self.number}"


ANSWER = {"art": "inhalt", "drehung": 0, "dokumentart": "", "absender": "", "empfaenger": "", "datum": "",
          "titel": "", "referenzen": [], "seite": None, "seiten_gesamt": None, "anfang": "unklar",
          "ende": "unklar", "anschluss_oben": "", "anschluss_unten": "", "handschrift": False,
          "lesbarkeit": "gut", "kuerzel": "", "bereich_text": "", "beschreibung": "", "transkript": ""}


def page_hash(feed: int, number: int) -> str:
    return hashlib.sha256(f"fake-{feed}-{number}".encode()).hexdigest()


def stack(*feeds, first_feed: int = 1) -> list[FakePlace]:
    places = []
    for f, pages in enumerate(feeds, start=first_feed):
        for n, spec in enumerate(pages, start=1):
            h = page_hash(f, n)
            if isinstance(spec, dict):
                answer = dict(ANSWER, **spec)
                record = FakeRecord(h, answer["art"], 0, FakeReading(answer))
            elif spec.startswith("trenner"):
                _, code, text = (spec.split(":") + ["", ""])[:3]
                answer = dict(ANSWER, art="trenner", kuerzel=code, bereich_text=text, transkript=f"{code} {text}")
                record = FakeRecord(h, "trenner", 0, FakeReading(answer))
            else:
                record = FakeRecord(h, spec, 0, None)
            places.append(FakePlace(FakeFeed(f), n, record, len(places)))
    return places


def letter(sender: str, title: str, seite=None, total=None, anfang="unklar", ende="unklar", text="", **more) -> dict:
    return dict(absender=sender, titel=title, seite=seite, seiten_gesamt=total, anfang=anfang, ende=ende,
                transkript=text or f"{sender}: {title} Seite {seite}", **more)
