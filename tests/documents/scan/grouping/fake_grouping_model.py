"""A fake GroupingModel: answers each window with a scripted function of the offered refs and counts the calls."""
from __future__ import annotations

import re

from papierkram.documents.transcription.transcription_usage import TranscriptionUsage


class FakeGroupingModel:
    def __init__(self, decide):
        """decide(offered_refs: list[str], images: list[str]) -> answer dict"""
        self.decide = decide
        self.calls: list[dict] = []

    def ask(self, *, model, system, content, schema, effort, max_tokens):
        text = content[0]["text"]
        offered = re.search(r"Angebotene Seiten \(\d+\): (.*)", text).group(1).split(", ")
        images = [re.search(r"Bild der Seite (\S+):", b["text"]).group(1) for b in content
                  if b["type"] == "text" and b["text"].startswith("Bild der Seite")]
        self.calls.append({"model": model, "offered": offered, "images": images, "text": text, "effort": effort,
                           "system": system})
        return self.decide(offered, images), TranscriptionUsage(model, 1000, 100)


def doc(refs, confidence="hoch", missing=(), title="T"):
    return {"seiten": list(refs), "titel": title, "absender": "", "datum": "", "seiten_erwartet": None,
            "fehlende_seiten": list(missing), "sicherheit": confidence, "begruendung": "weil"}


def answer(documents=(), duplicates=(), unplaced=()):
    return {"dokumente": list(documents),
            "dubletten": [{"seite": s, "von": v, "begruendung": "gleich"} for s, v in duplicates],
            "unzugeordnet": [{"seite": s, "begruendung": "unklar"} for s in unplaced]}


def by_letter(offered, title_of):
    """groups the offered refs by a key function (ref -> document key), keeping scan order"""
    groups: dict[str, list[str]] = {}
    for ref in offered:
        groups.setdefault(title_of(ref), []).append(ref)
    return [doc(refs, title=key) for key, refs in groups.items()]
