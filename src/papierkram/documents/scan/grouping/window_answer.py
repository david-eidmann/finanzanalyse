"""A validated grouping answer: every offered page appears exactly once - in a document, as a duplicate (of
another page of the input) or as unplaced. Anything else (a lost, invented or repeated page, an empty
document, a duplicate of an unknown page) raises GroupingAnswerError."""
from __future__ import annotations

from dataclasses import dataclass

from .answered_document import AnsweredDocument
from .grouping_answer_error import GroupingAnswerError


@dataclass(frozen=True)
class WindowAnswer:
    documents: tuple[AnsweredDocument, ...]
    duplicates: tuple[tuple[str, str, str], ...]       # (ref, original ref, reason)
    unplaced: tuple[tuple[str, str], ...]             # (ref, reason)

    CONFIDENCES = ("hoch", "mittel", "niedrig")

    @classmethod
    def parse(cls, answer: dict, offered: list[str], known: set[str] | None = None) -> "WindowAnswer":
        """offered: the refs that must be placed; known: refs a duplicate may point to (default: offered)"""
        known = set(offered) | (known or set())
        try:
            documents = tuple(AnsweredDocument(
                refs=tuple(str(r).strip() for r in d["seiten"]), title=str(d.get("titel", "")),
                sender=str(d.get("absender", "")), date=str(d.get("datum", "")),
                expected=d.get("seiten_erwartet") if isinstance(d.get("seiten_erwartet"), int) else None,
                missing=tuple(str(m) for m in d.get("fehlende_seiten", [])),
                confidence=d.get("sicherheit") if d.get("sicherheit") in cls.CONFIDENCES else "niedrig",
                reason=str(d.get("begruendung", ""))) for d in answer["dokumente"])
            duplicates = tuple((str(d["seite"]).strip(), str(d["von"]).strip(), str(d.get("begruendung", "")))
                               for d in answer["dubletten"])
            unplaced = tuple((str(u["seite"]).strip(), str(u.get("begruendung", ""))) for u in answer["unzugeordnet"])
        except (KeyError, TypeError, AttributeError) as exc:
            raise GroupingAnswerError(f"Antwort hat nicht die erwartete Form ({exc!r})") from None
        placed = [r for d in documents for r in d.refs] + [d[0] for d in duplicates] + [u[0] for u in unplaced]
        expected = set(offered)
        lost = sorted(expected - set(placed))
        invented = sorted(set(placed) - expected)
        repeated = sorted({r for r in placed if placed.count(r) > 1})
        empty = [i for i, d in enumerate(documents, 1) if not d.refs]
        bad_original = sorted(d[1] for d in duplicates if d[1] not in known or d[1] == d[0])
        if lost or invented or repeated or empty or bad_original:
            raise GroupingAnswerError(
                "Antwort unbrauchbar: " + "; ".join(text for text in (
                    f"fehlende Seiten {lost}" if lost else "", f"erfundene Seiten {invented}" if invented else "",
                    f"doppelt genannt {repeated}" if repeated else "", f"leere Dokumente {empty}" if empty else "",
                    f"Dublette von unbekannter Seite {bad_original}" if bad_original else "") if text))
        return cls(documents=documents, duplicates=duplicates, unplaced=unplaced)
