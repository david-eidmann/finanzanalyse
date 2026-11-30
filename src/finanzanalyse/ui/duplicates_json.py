"""The answer of /api/dubletten (design section 4): the job's state, the existing version groups and invalid links
(cheap, read per request), and the job's result. In a pair, 'a' is the file that would become the main document
by the documents module's own rule (PairVerdict.ordered: MainChoice, a file that already is a main stays
main) and 'b' the version - 'befehle' are PairVerdict.commands, so 'verknuepfen' links them that way."""
from __future__ import annotations

from ..documents.versions.pair_verdict import PairVerdict
from .duplicates_state import DuplicatesState
from .paper_json import PaperJson


class DuplicatesJson:
    KINDS = {PairVerdict.LINK: "sicher", PairVerdict.POSSIBLE: "moeglich"}

    def __init__(self, papers: PaperJson):
        self.papers = papers

    def of(self, state: DuplicatesState, stamp_now: str, groups, invalid) -> dict:
        duration = (state.finished - state.started).total_seconds() if state.finished and state.started else None
        return {"status": state.status, "gestartet": self.when(state.started), "fertig": self.when(state.finished),
                "dauer_s": None if duration is None else round(duration, 1),
                "fortschritt": self.progress(state), "fehler": state.error,
                "veraltet": state.report is not None and state.stamp != stamp_now,
                "gruppen": [{"hauptdokument": self.papers.of(main), "fassungen": self.papers.many(versions)}
                            for main, versions in groups],
                "ungueltig": [{"pfad": path, "fassung_von": target, "grund": why} for path, target, why in invalid],
                "ergebnis": None if state.report is None else self.result(state.report)}

    def result(self, report) -> dict:
        return {"dokumente": report.documents, "paare_geprueft": report.pairs_checked,
                "texte_verglichen": report.texts_compared,
                "paare": [self.pair(v) for v in (*report.pending, *report.possible)]}

    def pair(self, verdict: PairVerdict) -> dict:
        a, b = verdict.ordered()
        rounded = lambda v: None if v is None else round(v, 3)
        return {"schluessel": f"{a.sha256}-{b.sha256}", "art": self.KINDS.get(verdict.kind, verdict.kind),
                "grund": verdict.reason, "text_aehnlichkeit": rounded(verdict.words),
                "zahlen_aehnlichkeit": rounded(verdict.numbers), "a": self.papers.of(a), "b": self.papers.of(b),
                "befehle": verdict.commands()}

    @staticmethod
    def progress(state: DuplicatesState) -> dict | None:
        if state.status != "laeuft":
            return None
        if state.total is None:
            text = f"{state.done} Paare vorgeprüft" if state.done else "Vorbereitung …"
        else:
            text = f"{state.done} von {state.total} Texten verglichen"
        return {"erledigt": state.done, "gesamt": state.total, "text": text}

    @staticmethod
    def when(moment) -> str | None:
        return moment.isoformat() if moment else None
