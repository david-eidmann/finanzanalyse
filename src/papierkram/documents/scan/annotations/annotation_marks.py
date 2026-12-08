"""The one set of marks Gunnar can set on the review page - the page's buttons and the importer both read it
from here, so a new mark is one row (plus, if it should change the plan, a step in AnnotationPlanner).

Each mark: name (in the JSON file), short German label (button), hint (tooltip), values (None = a plain
switch; else the allowed values, e.g. the rotation) and mechanical (True = 'scan anmerkungen anwenden' turns it
into a step of the plan editor; False = for the agent). Besides the buttons there are two fields: 'trenner'
(the corrected label of a separator slip: value = code, text = the slip's text) and 'anmerkung' (free text for
the agent, on a page or a document)."""
from __future__ import annotations

from .annotation_mark import AnnotationMark as Mark


class AnnotationMarks:
    MARKS = (
        Mark("leer", "leer", "Die Seite ist leer: aussortieren (scan seite … --leer)", True),
        Mark("inhalt", "Inhalt", "Die Seite ist doch nicht leer: zurückholen (scan seite … --inhalt)", True),
        Mark("neu", "neu", "Hier beginnt ein neues Dokument (scan trennen / scan seite … --neu)", True),
        Mark("zum_vorigen", "zum vorigen", "Die Seite gehört zum Dokument davor (scan verbinden / scan seite … --nach)",
             True),
        Mark("dublette", "Dublette", "Dieselbe Seite gibt es schon (für die KI: prüfen und einordnen)", False),
        Mark("drehen", "drehen", "Die Seite steht falsch herum: so viele Grad im Uhrzeigersinn drehen", True,
             (90, 180, 270)),
        Mark("nochmal_lesen", "neu lesen", "Die Lesung ist falsch: bitte neu lesen (für die KI)", False),
        Mark("ok", "ok", "Geprüft, stimmt so", False),
    )
    SEPARATOR = "trenner"            # corrected label of a separator slip (mechanical: scan trenner)
    TEXT = "anmerkung"               # free text for the agent (page or document)
    # marks of one page that contradict each other: neither is applied, both are reported
    CONFLICTS = (("leer", "inhalt"), ("leer", "neu"), ("leer", "zum_vorigen"), ("neu", "zum_vorigen"),
                 ("trenner", "neu"), ("trenner", "zum_vorigen"), ("leer", "trenner"))
    # 'ok' says "nothing to change": it contradicts every mechanical mark on the same page
    CHECKED = "ok"

    @classmethod
    def names(cls) -> tuple[str, ...]:
        return tuple(m.name for m in cls.MARKS) + (cls.SEPARATOR, cls.TEXT)

    @classmethod
    def get(cls, name: str) -> Mark | None:
        return next((m for m in cls.MARKS if m.name == name), None)

    @classmethod
    def mechanical(cls, name: str) -> bool:
        if name == cls.SEPARATOR:
            return True
        mark = cls.get(name)
        return bool(mark and mark.mechanical)

    @classmethod
    def label(cls, name: str) -> str:
        mark = cls.get(name)
        return mark.label if mark else {cls.SEPARATOR: "Trennblatt", cls.TEXT: "Anmerkung"}.get(name, name)

    @classmethod
    def conflict(cls, a: str, b: str) -> bool:
        if a == b:
            return False
        if cls.CHECKED in (a, b):
            other = b if a == cls.CHECKED else a
            return cls.mechanical(other)
        return (a, b) in cls.CONFLICTS or (b, a) in cls.CONFLICTS

    @classmethod
    def to_page(cls) -> list[dict]:
        """the buttons for the review page's script"""
        return [{"name": m.name, "label": m.label, "hint": m.hint, "values": list(m.values) if m.values else None}
                for m in cls.MARKS]
