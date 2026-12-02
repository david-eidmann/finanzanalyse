"""The prompt of the tie-break ('Drittlesung', stage 'drittlesen'): a page whose reading and verification
reading (both Opus) read some numbers differently is shown once more to Opus, at the highest effort, with the
disputed places - and decides each from the image: the value as printed, 'nicht_vorhanden' (no number there)
or 'unleserlich'. The two readings are named neutrally A and B (which one is the first reading is not said), and
the answer is the value READ from the image, never a choice between A and B: the program compares it with both
(TieBreakSettlement) - a third value is allowed.

Image: the upright page in BANDS (upper and lower part, overlapping), each rendered at BAND_EDGE px long edge:
a whole A4 page at the reader's 2200 px is ~3.4 MP, at the limit of what the API takes without scaling down, so
a sharper whole page buys nothing; two half pages at 3000 px (each ~2120 x 1650 px, ~3.5 MP) show the print
~1.36 times larger. Crops around the disputed numbers would be sharper still, but no reading carries positions
on the page. VERSION is part of every cached tie-break (PageTieBreak.prompt_version)."""
from __future__ import annotations

import hashlib

from .number_dispute import NumberDispute


class TieBreakPrompt:
    VERSION = 1
    EFFORT = "max"                  # the highest effort of the API: few pages, the numbers matter most
    MAX_TOKENS = 32_000
    BAND_EDGE = 3000
    BANDS = ((0.0, 0.55), (0.45, 1.0))
    FINDINGS = ("gelesen", "nicht_vorhanden", "unleserlich")

    PURPOSE = """\
Du bist Schiedsleser. Eine gescannte Seite aus Gunnars privaten Papieren (Deutschland) wurde zweimal unabhängig \
abgeschrieben, Lesung A und Lesung B. An einigen Stellen lesen A und B eine Zahl verschieden (eine Ziffer mehr \
oder weniger, eine andere Ziffer, ein Datum mit oder ohne Jahrhundert, eine Kennung mit oder ohne Vorsatz). Du \
entscheidest jede dieser Stellen allein nach dem Bild.

Das Bild: die aufrecht gedrehte Seite in zwei Teilen in hoher Auflösung – Bild 1 die obere, Bild 2 die untere \
Hälfte; die Teile überlappen sich in der Mitte.

So entscheidest du:
- Suche die Stelle auf der Seite mit Hilfe der Zeile, in der A oder B die Zahl gelesen haben.
- Lies die Zahl dort Ziffer für Ziffer vom Bild ab. A und B können beide falsch sein; ihre Werte sind nur ein \
Hinweis, wo du suchen sollst – keine Auswahl. Verwechslungen prüfen: 1/7, 3/8, 5/6, 0/8, 0/O, 1/I/l, 2/Z, 4/9; \
Punkt, Komma, Schrägstrich und Leerzeichen genau wie gedruckt.
- `befund`: `gelesen`, wenn du die Zahl dort Zeichen für Zeichen sicher lesen kannst – `wert` ist dann die Zahl \
genau wie gedruckt (nur die Zahl, ohne Wörter davor oder danach); `nicht_vorhanden`, wenn an dieser Stelle \
keine Zahl steht (eine Lesung hat sie erfunden) – `wert` leer; `unleserlich`, wenn du auch nur eine Ziffer \
nicht sicher bestimmen kannst – `wert` leer. Nie eine plausible Vermutung: lieber `unleserlich`.
- `begruendung`: ein kurzer Satz, was du auf dem Bild siehst.
Beantworte jede Stelle genau einmal, mit ihrer Nummer."""

    @classmethod
    def system_text(cls) -> str:
        return cls.PURPOSE

    @staticmethod
    def user_text(disputes: list[NumberDispute]) -> str:
        lines = ["Strittige Stellen dieser Seite:"]
        for d in disputes:
            a = (f"A liest „{d.first}“ in der Zeile „{d.first_line}“" if d.first is not None
                 else "A hat an dieser Stelle keine Zahl")
            b = (f"B liest „{d.second}“ in der Zeile „{d.second_line}“" if d.second is not None
                 else "B hat an dieser Stelle keine Zahl")
            lines.append(f"Stelle {d.nr}: {a}; {b}.")
        lines.append("Entscheide jede Stelle nach dem Bild.")
        return "\n".join(lines)

    @classmethod
    def schema(cls) -> dict:
        item = {"type": "object", "properties": {
            "nr": {"type": "integer"},
            "befund": {"type": "string", "enum": list(cls.FINDINGS)},
            "wert": {"type": "string"},
            "begruendung": {"type": "string"},
        }, "required": ["nr", "befund", "wert", "begruendung"], "additionalProperties": False}
        return {"type": "object", "properties": {"entscheide": {"type": "array", "items": item}},
                "required": ["entscheide"], "additionalProperties": False}

    @staticmethod
    def basis(first_text: str, second_text: str) -> str:
        """the key of the two transcripts a tie-break decided (a new reading makes it stale)"""
        return hashlib.sha256((first_text + "\n\x00\n" + second_text).encode("utf-8")).hexdigest()[:16]
