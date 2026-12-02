"""One window of the grouping: a run of consecutive page places in scan order inside one pile (between
separators), the pages offered to the model (content pages with a reading, not yet placed) and markers for
the other places in the run (empty, privacy, already placed, unread), plus what lies before and after.
Its text is the exact model input; key() hashes it with prompt version, model and effort (cache key)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .grouping_prompt import GroupingPrompt
from .page_view import PageView


@dataclass(frozen=True)
class GroupingWindow:
    span: tuple[PageView, ...]              # all places of the run, scan order
    offered: tuple[PageView, ...]           # the pages the model must place
    markers: tuple[tuple[int, str], ...]    # (position, marker text) for places not offered
    pile_start: bool                        # the run starts at a separator or the start of the scans
    pile_end: bool                          # the run ends at a separator
    scans_end: bool                         # the run ends at the end of everything scanned so far

    def intro(self) -> str:
        first, last = self.span[0], self.span[-1]
        before = ("Davor liegt ein Trennzettel oder der Anfang des Stapels." if self.pile_start
                  else "Davor liegen weitere, schon geordnete Seiten desselben Stapelteils.")
        if self.pile_end:
            after = "Danach kommt ein Trennzettel: hier endet der Stapelteil."
        elif self.scans_end:
            after = "Danach ist (bisher) nichts mehr gescannt."
        else:
            after = "Danach folgen weitere Seiten, die im nächsten Ausschnitt noch einmal vorkommen."
        return f"Ausschnitt {first.ref} bis {last.ref} in Scanreihenfolge. {before} {after}"

    def lines(self) -> list[str]:
        marker = dict(self.markers)
        offered = {v.position for v in self.offered}
        lines, feed = [], None
        for view in self.span:
            if view.feed_nr != feed:
                lines.append(f"===== PDF {view.feed_nr} =====")
                feed = view.feed_nr
            if view.position in offered:
                lines += self.page_block(view)
            else:
                lines.append(f"--- {view.ref}: {marker.get(view.position, 'nicht angeboten')} ---")
        return lines

    @staticmethod
    def page_block(view: PageView) -> list[str]:
        f = view.field
        refs = "; ".join(f"{r.get('art', '')}: {r.get('wert', '')}" for r in f("referenzen", []) or [])
        number = ""
        if f("seite", None) is not None or f("seiten_gesamt", None) is not None:
            number = f"{f('seite', None) or '?'} von {f('seiten_gesamt', None) or '?'}"
        facts = [("Art", f("dokumentart")), ("Absender", f("absender")), ("Empfänger", f("empfaenger")),
                 ("Datum", f("datum")), ("Titel", f("titel")), ("Kennungen", refs), ("Gedruckte Seitenzahl", number),
                 ("Anfang eines Dokuments", f("anfang")), ("Ende eines Dokuments", f("ende")),
                 ("Erste Wörter", f("anschluss_oben")), ("Letzte Wörter", f("anschluss_unten")),
                 ("Handschrift", "ja" if f("handschrift", False) else ""), ("Lesbarkeit", f("lesbarkeit")),
                 ("Beschreibung", f("beschreibung"))]
        if view.kind != "inhalt":
            facts.insert(0, ("Klasse", view.kind))
        out = [f"##### Seite {view.ref}"]
        out += [f"{name}: {value}" for name, value in facts if value not in ("", None)]
        out += ["Abschrift:", str(f("transkript")).strip() or "(leer)", f"##### Ende Seite {view.ref}"]
        return out

    def key(self, model: str, effort: str, version: int, extra: str = "") -> str:
        data = {"version": version, "model": model, "effort": effort, "extra": extra,
                "text": GroupingPrompt.window_text(self), "system": GroupingPrompt.system_text(bool(extra))}
        return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
