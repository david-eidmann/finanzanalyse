"""papierkram findings [SCHLÜSSEL|NR] [--json] [--all] [--decide gewollt|erledigt|falsch|offen] [--note TEXT]

Without a key: the findings ranked by annual effect x confidence (open ones; --all adds the decided ones
at the end). With a key (or the rank number of the list): detail and all evidence bookings; --decide
stores Gunnar's answer in finding_decision ('offen' removes it)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..analysis_error import AnalysisError
from ..analysis_run import AnalysisRun
from ..finding import Finding
from ..finding_decision_store import FindingDecisionStore
from ..finding_engine import FindingEngine
from ..german_format import GermanFormat
from .refreshed_run import RefreshedRun


class FindingsCommand(Command):
    DECISIONS = (*FindingDecisionStore.DECISIONS, "offen")
    DECISION_LABELS = {"gewollt": "gewollt", "erledigt": "erledigt", "falsch": "falsch erkannt"}
    PURPOSE_WIDTH = 60

    def configure(self, parser):
        parser.add_argument("key", nargs="?", metavar="SCHLÜSSEL",
                            help="Schlüssel einer Auffälligkeit oder ihre Nummer in der Liste")
        parser.add_argument("--json", action="store_true", help="maschinenlesbar ausgeben")
        parser.add_argument("--all", action="store_true", help="auch entschiedene Auffälligkeiten zeigen")
        parser.add_argument("--decide", choices=self.DECISIONS,
                            help="Entscheidung festhalten (offen = Entscheidung entfernen)")
        parser.add_argument("--note", help="Notiz zur Entscheidung")

    def run(self, args, ctx) -> int:
        if (args.decide or args.note) and not args.key:
            raise AnalysisError("--decide/--note brauchen den Schlüssel oder die Nummer einer Auffälligkeit")
        if args.note and not args.decide:
            raise AnalysisError("--note nur zusammen mit --decide")
        refreshed = RefreshedRun(ctx, quiet=args.json)
        store = FindingDecisionStore(ctx.database)
        decisions = store.decisions()
        findings = FindingEngine(refreshed.run, refreshed.akten, decisions).findings()
        out = ctx.output
        if not args.key:
            shown = findings if args.all else [f for f in findings if f.decision is None]
            if args.json:
                out.line(json.dumps([self._dict(f, n, decisions) for n, f in enumerate(shown, 1)],
                                    ensure_ascii=False, indent=1))
            else:
                self._list(refreshed.run, shown, len(findings) - len(shown), out)
            return 0
        rank, finding = self._find(findings, args.key)
        if args.decide:
            self._decide(store, finding, args.decide, args.note, out)
            return 0
        if args.json:
            data = self._dict(finding, rank, decisions)
            data["evidence"] = [self._booking_dict(refreshed.run, b) for b in self._evidence(refreshed.run, finding)]
            out.line(json.dumps(data, ensure_ascii=False, indent=1))
        else:
            self._detail(refreshed.run, finding, rank, decisions, out)
        return 0

    # --- lookup --------------------------------------------------------------------------
    @staticmethod
    def _find(findings: list[Finding], key: str) -> tuple[int, Finding]:
        key = key.strip()
        for n, f in enumerate(findings, 1):
            if key in f.keys:
                return n, f
        if key.isdigit() and 1 <= int(key) <= len(findings):
            return int(key), findings[int(key) - 1]
        hits = [(n, f) for n, f in enumerate(findings, 1) if f.key.startswith(key)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise AnalysisError(f"Schlüssel '{key}' ist nicht eindeutig ({len(hits)} Treffer, z. B. {hits[0][1].key})")
        raise AnalysisError(f"Auffälligkeit '{key}' gibt es nicht (mehr) - 'papierkram findings --all' listet alle")

    # --- output --------------------------------------------------------------------------
    def _list(self, run: AnalysisRun, findings: list[Finding], hidden: int, out) -> None:
        if not findings:
            out.info(f"Gunnar, keine offenen Auffälligkeiten (Daten bis {GermanFormat.date(run.horizon.isoformat())})"
                     + (f", {hidden} entschiedene ausgeblendet (--all)." if hidden else "."))
            return
        total = sum(f.annual_effect_cents for f in findings if f.decision is None)
        out.info(f"Gunnar, {len(findings)} Auffälligkeiten mit zusammen {GermanFormat.money(total)} Jahreswirkung "
                 f"(Daten bis {GermanFormat.date(run.horizon.isoformat())}; Reihenfolge: Jahreswirkung × Sicherheit)"
                 + (f", {hidden} entschiedene ausgeblendet (--all)." if hidden else "."))
        for n, f in enumerate(findings, 1):
            decided = f"  [{self.DECISION_LABELS[f.decision]}]" if f.decision else ""
            out.line(f"{n:>3}. {GermanFormat.money(f.annual_effect_cents):>12}/Jahr "
                     f"{GermanFormat.percent(f.confidence):>5}  {self._headline(f)}{decided}")
            out.line(f"       → {f.action}")
            out.line(f"       papierkram findings {f.key}")
        out.info("Details und Belege: 'papierkram findings <Nr. oder Schlüssel>', Entscheidung: "
                 "'papierkram findings <Nr.> --decide gewollt|erledigt|falsch'.")

    @staticmethod
    def _headline(f: Finding) -> str:
        """kind label and title, the label left out when the title starts with it already"""
        first = f.title.split(":", 1)[0]
        return f.title if first in f.kind_label or f.kind_label.startswith(first) else f"{f.kind_label}: {f.title}"

    def _detail(self, run: AnalysisRun, f: Finding, rank: int, decisions, out) -> None:
        out.info(f"Gunnar, Auffälligkeit {rank} ({f.kind_label}): {f.title}")
        out.line(f"  Jahreswirkung {GermanFormat.money(f.annual_effect_cents)}, Sicherheit "
                 f"{GermanFormat.percent(f.confidence)}")
        out.line(f"  {f.detail}")
        out.line(f"  → {f.action}")
        if f.akte_key:
            out.line(f"  Akte: {f.akte_key}")
        if f.decision:
            note = self._note(f, decisions)
            out.line(f"  Entschieden: {self.DECISION_LABELS[f.decision]}" + (f" ({note})" if note else ""))
        evidence = self._evidence(run, f)
        if evidence:
            out.line(f"  Belege ({len(evidence)}):")
            for b in evidence:
                d = self._booking_dict(run, b)
                out.line(f"    {b.id:>6} {GermanFormat.date(d['date'])} {GermanFormat.money(b.amount_cents):>13}  "
                         f"{d['counterparty'][:30]:30} {d['purpose'][:self.PURPOSE_WIDTH]}")
        out.line(f"  Schlüssel: {f.key}")
        out.info(f"Entscheidung festhalten: 'papierkram findings {rank} --decide gewollt|erledigt|falsch [--note …]'.")

    def _decide(self, store: FindingDecisionStore, f: Finding, decision: str, note: str | None, out) -> None:
        if decision == "offen":
            removed = store.clear(f.keys)
            out.info(f"Gunnar, '{f.title}' ist wieder offen." if removed
                     else f"Gunnar, zu '{f.title}' war nichts entschieden.")
            return
        store.clear(f.keys)
        store.decide(f.key, decision, note)
        out.info(f"Gunnar, '{f.title}' ist jetzt {self.DECISION_LABELS[decision]}; sie steht weiter in der Liste, "
                 f"aber am Ende ('papierkram findings --all').")

    # --- data ----------------------------------------------------------------------------
    @staticmethod
    def _evidence(run: AnalysisRun, f: Finding) -> list:
        by_id = run.bookings_by_id()
        return [by_id[i] for i in f.booking_ids if i in by_id]

    @staticmethod
    def _note(f: Finding, decisions) -> str | None:
        return next((decisions[k][1] for k in f.keys if k in decisions), None)

    @classmethod
    def _dict(cls, f: Finding, rank: int, decisions) -> dict:
        return {"rank": rank, "key": f.key, "kind": f.kind, "kind_label": f.kind_label, "title": f.title,
                "detail": f.detail, "annual_effect_cents": f.annual_effect_cents, "confidence": f.confidence,
                "score": f.score, "action": f.action, "booking_ids": list(f.booking_ids),
                "counterparty": f.counterparty, "akte_key": f.akte_key, "alt_keys": list(f.alt_keys),
                "decision": f.decision, "note": cls._note(f, decisions)}

    @staticmethod
    def _booking_dict(run: AnalysisRun, b) -> dict:
        try:
            account = run.account(b.account_id).label
        except KeyError:
            account = str(b.account_id)
        return {"id": b.id, "date": b.booking_date.isoformat(), "amount_cents": b.amount_cents, "account": account,
                "counterparty": run.counterparty(b).name, "purpose": " ".join(b.purpose.split())}
