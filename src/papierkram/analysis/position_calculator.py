"""The financial position (docs/analysis.md, "Finanzlage"): a small set of figures over the period
of PositionPeriod, each naming its period and what it rests on, plus the months, the categories, the
loan and the depot - the 'position' part of the report."""
from __future__ import annotations

from collections import Counter

from .analysis_run import AnalysisRun
from .german_format import GermanFormat as G
from .loan_summary import LoanSummary
from .position_figure import PositionFigure
from .position_ledger import PositionLedger
from .position_period import PositionPeriod


class PositionCalculator:
    INCOME_LABELS = {"einkommen": "Gehalt & regelmäßig", "privat": "Privat", "geschaeft": "Geschäftlich",
                     "kapitalertrag": "Kapitalerträge", "unklar": "Unklar (Gutschriften)", "sonstige": "Sonstige"}
    CASH_KINDS = ("giro", "clearing", "savings")
    UNSPLIT_LABEL = "Darlehensrate (Aufteilung unbekannt)"
    BUILDING_LABEL = "Hausbau & Sanierung"   # spending of role hausbau, shown apart in spending and savings rate

    def __init__(self, run: AnalysisRun, loans: list[LoanSummary] | None = None, depot: dict | None = None):
        self.run = run
        self.period = PositionPeriod.from_coverage(run.coverage, run.horizon)
        self.ledger = PositionLedger(run, self.period)
        self.loans = LoanSummary.for_run(run) if loans is None else loans
        self.depot = depot
        self.n = len(self.period.months)
        self.income = self.ledger.total("income_cents")
        self.spending = self.ledger.total("spending_cents")
        self.principal = self.ledger.total("principal_cents")
        self.invested = self.ledger.total("invested_cents")
        self.unsplit = self.ledger.total("unsplit_instalment_cents")
        self.instalments = self.ledger.total("instalment_cents")
        self.building = self.ledger.total("building_cents")

    def build(self) -> dict:
        p = self.period
        return {"period": {"from": p.first_day and p.first_day.isoformat(),
                           "to": p.last_day and p.last_day.isoformat(), "months": self.n},
                "figures": [f.to_dict() for f in self.figures()],
                "months": [m.to_dict() for m in self.ledger.ordered()],
                "categories": self.categories(), "loan": self.loan(), "depot": self.depot}

    def figures(self) -> list[PositionFigure]:
        result = [self.income_figure(), self.spending_figure(), self.savings_rate(), self.fixed_cost_ratio(),
                  self.liquidity_runway()]
        if self.loans or self.instalments:
            result.append(self.loan_burden())
        if self.depot is not None:
            result.append(self.depot_figure())
        return result

    # --- figures -------------------------------------------------------------------------
    def income_figure(self) -> PositionFigure:
        label = "Einnahmen pro Monat"
        if not self.n:
            return PositionFigure.not_computable("income", label, self.period.text, self.period.reason)
        parts = self._sum(m.income for m in self.ledger.ordered())
        unclear = self.ledger.total("unclear_income_cents")
        return PositionFigure(
            "income", label, self._monthly(self.income), self.period.text,
            self._text(f"Unklare Gutschriften ({G.money(unclear)} im Zeitraum) sind als Einnahmen gezählt."
                       if unclear else "", "Umbuchungen zwischen eigenen Konten sind nicht enthalten."),
            tuple((self.INCOME_LABELS[k], self._monthly(v)) for k, v in sorted(parts.items(), key=lambda t: -t[1])
                  if v))

    def spending_figure(self) -> PositionFigure:
        label = "Ausgaben pro Monat"
        if not self.n:
            return PositionFigure.not_computable("spending", label, self.period.text, self.period.reason)
        unclear = self.ledger.total("unclear_spending_cents")
        interest = self.ledger.total("interest_cents")
        tops = self._sum(m.spending for m in self.ledger.ordered())
        parts = [(f"größter Posten: {name}", self._monthly(cents)) for name, cents in tops.most_common(1) if cents > 0]
        if self.building:
            parts.append((f"davon {self.BUILDING_LABEL}", self._monthly(self.building)))
            parts.append(("laufende Ausgaben ohne Hausbau", self._monthly(self.spending - self.building)))
        if interest:
            parts.append(("darin Darlehenszinsen", self._monthly(interest)))
        if unclear:
            parts.append(("darin unklare Lastschriften", self._monthly(unclear)))
        if self.unsplit:
            parts.append((f"{self.UNSPLIT_LABEL}, nicht enthalten", self._monthly(self.unsplit)))
        return PositionFigure(
            "spending", label, self._monthly(self.spending), self.period.text,
            self._text("Erstattungen sind verrechnet; Wertpapierkäufe und Darlehenstilgung sind Vermögensaufbau, "
                       "eigene Umbuchungen nicht enthalten.",
                       f"Unklare Lastschriften ({G.money(unclear)} im Zeitraum) sind als Ausgaben gezählt."
                       if unclear else "", self._unsplit_text()),
            tuple(parts))

    def savings_rate(self) -> PositionFigure:
        key, label = "savings_rate", "Sparquote"
        if self.income <= 0:
            return PositionFigure.not_computable(key, label, self.period.text, self._no_income())
        rest = self.income - self.spending - self.principal - self.invested - self.unsplit
        parts = [("Einnahmen pro Monat", self._monthly(self.income)),
                 ("Ausgaben pro Monat", self._monthly(self.spending)),
                 ("Tilgung pro Monat", self._monthly(self.principal)),
                 ("Wertpapierkäufe pro Monat", self._monthly(self.invested))]
        if self.unsplit:
            parts.append((self.UNSPLIT_LABEL, self._monthly(self.unsplit)))
        parts.append(("Rest (Kontostände, Bargeld, eigene Konten außerhalb der Daten)", self._monthly(rest)))
        if self.building:
            parts.append((f"ohne {self.BUILDING_LABEL} gerechnet",
                          G.percent((self.income - (self.spending - self.building)) / self.income)))
        outside = self.ledger.total("outside_cents")
        return PositionFigure(
            key, label, G.percent((self.income - self.spending) / self.income), self.period.text,
            self._text("Sparquote = (Einnahmen - Ausgaben) / Einnahmen.",
                       f"Baukosten ({self.BUILDING_LABEL}) zählen als Ausgabe, obwohl sie Vermögen schaffen; Geld "
                       "von eigenen Konten außerhalb der Daten ist keine Einnahme.",
                       self._outside_text(outside),
                       "Die Quote ist um den unbekannten Zinsanteil der Darlehensrate zu hoch." if self.unsplit else ""),
            tuple(parts))

    def fixed_cost_ratio(self) -> PositionFigure:
        key, label = "fixed_cost_ratio", "Fixkostenquote"
        if self.income <= 0:
            return PositionFigure.not_computable(key, label, self.period.text, self._no_income())
        fixed = self.ledger.total("fixed_cents")
        return PositionFigure(
            key, label, G.percent((fixed + self.instalments) / self.income), self.period.text,
            self._text("Fixkosten = Kategorien mit 'fix = true' in regeln/kategorien.toml; die Darlehenszinsen "
                       "stecken in der Rate."),
            (("Fixkosten ohne Darlehen pro Monat", self._monthly(fixed)),
             ("Darlehensraten pro Monat", self._monthly(self.instalments)),
             ("Einnahmen pro Monat", self._monthly(self.income))))

    def liquidity_runway(self) -> PositionFigure:
        key, label = "liquidity_runway", "Liquiditätsreserve"
        cash = [c for c in self.run.coverage if c.kind in self.CASH_KINDS]
        known = [c for c in cash if c.balance is not None]
        unknown = [c.label for c in cash if c.balance is None]
        outflow = self.spending + self.principal + self.unsplit
        if not known:
            return PositionFigure.not_computable(key, label, self.period.text, "kein Kontostand bekannt")
        if not self.n or outflow <= 0:
            return PositionFigure.not_computable(key, label, self.period.text,
                                                 self.period.reason or "kein Geldabfluss im Zeitraum")
        balance = sum(c.balance[1] for c in known)
        latest = max(c.balance[0] for c in known)
        parts = [(f"{c.label} am {G.date(c.balance[0].isoformat())}", G.money(c.balance[1])) for c in known]
        parts.append(("Abfluss pro Monat (Ausgaben, Tilgung" + (", Rate unbekannter Aufteilung" if self.unsplit
                                                                else "") + ")", self._monthly(outflow)))
        return PositionFigure(
            key, label, f"{G.number(balance * self.n / outflow)} Monate",
            f"Stand {G.date(latest.isoformat())}; Abfluss {self.period.text}",
            self._text("Kontostand = letzter Saldo laut Kontoauszug, fortgeschrieben mit den späteren Buchungen.",
                       f"Ohne bekannten Kontostand, nicht eingerechnet: {', '.join(unknown)}." if unknown else "",
                       "Depot nicht eingerechnet."),
            tuple(parts))

    def loan_burden(self) -> PositionFigure:
        key, label = "loan_burden", "Darlehensbelastung"
        if self.income <= 0:
            return PositionFigure.not_computable(key, label, self.period.text, self._no_income())
        parts = [("Rate pro Monat", self._monthly(self.instalments)),
                 ("Einnahmen pro Monat", self._monthly(self.income))]
        parts += [loan.balance_part() for loan in self.loans]
        return PositionFigure(
            key, label, G.percent(self.instalments / self.income), self.period.text,
            self._text("Rate = Lastschriften/Überweisungen an das Darlehenskonto (Kategorie mit Rolle darlehen_rate)."),
            tuple(parts))

    def depot_figure(self) -> PositionFigure:
        d = self.depot
        parts = [(f"Größte Position: {d['largest_name']}", G.percent(d["largest_share"]))]
        parts += [(s["label"], G.percent(s["share"])) for s in d["shares"]]
        return PositionFigure("depot", "Depot", G.money(d["value_cents"]), f"Stand {G.date(d['date'])}",
                              d["note"], tuple(parts))

    # --- tables ------------------------------------------------------------------------
    def categories(self) -> list[dict]:
        result = []
        for kind, attribute, total in (("expense", "spending", self.spending), ("income", "income_tops", self.income)):
            sums = self._sum(getattr(m, attribute) for m in self.ledger.ordered())
            for name, cents in sorted(sums.items(), key=lambda t: (-t[1], t[0])):
                if cents:
                    result.append({"category": name, "kind": kind, "total_cents": cents,
                                   "monthly_cents": round(cents / self.n),
                                   "share": round(cents / total, 4) if total > 0 else 0.0})
        return result

    def loan(self) -> dict | None:
        if not self.loans:
            return None
        loans = sorted(self.loans, key=lambda s: -abs(s.balance_cents or 0))
        data = loans[0].to_dict()
        if len(loans) > 1:
            data["note"] += " Weitere Darlehenskonten: " + "; ".join(s.balance_text() for s in loans[1:]) + "."
        return data

    # --- helpers -------------------------------------------------------------------------
    def _monthly(self, cents: int) -> str:
        return G.money(round(cents / self.n)) if self.n else G.UNKNOWN

    def _no_income(self) -> str:
        if not self.n:
            return self.period.reason
        return f"keine Einnahmen im Zeitraum {self.period.text}"

    @staticmethod
    def _outside_text(outside: int) -> str:
        """net transfers to (positive) or from (negative) own accounts that are not imported"""
        if outside > 0:
            return f"An eigene Konten außerhalb der importierten Daten gingen netto {G.money(outside)} (im Rest)."
        if outside < 0:
            return (f"Von eigenen Konten außerhalb der importierten Daten kamen netto {G.money(-outside)}; "
                    "sie sind keine Einnahme, was davon ausgegeben wurde, macht den Rest kleiner.")
        return ""

    def _unsplit_text(self) -> str:
        months = [m.month for m in self.ledger.ordered() if m.unsplit_instalment_cents]
        if not months:
            return ""
        return (f"In {PositionPeriod.months_text(months)} deckt kein Darlehenskonto den Monat ab: die Rate "
                f"({G.money(self.unsplit)}) ist als '{self.UNSPLIT_LABEL}' getrennt ausgewiesen, ihr Zinsanteil "
                f"fehlt in den Ausgaben.")

    def _text(self, *sentences: str) -> str:
        """the figure's own sentences, then what the period and the accounts leave out"""
        basis = [self.period.reason + "." if self.period.reason else "",
                 "Konten: " + ", ".join(c.label for c in self.run.coverage) + "." if self.run.coverage else ""]
        for c in self.run.coverage:
            if c.kind == "giro":
                continue
            missing = self.period.missing_months(c)
            if missing:
                basis.append(f"{c.label} ohne vollständige Daten für {PositionPeriod.months_text(missing)}.")
        return " ".join(s for s in (*sentences, *basis) if s)


    @staticmethod
    def _sum(counters) -> Counter:
        total: Counter = Counter()
        for counter in counters:
            total.update(counter)
        return total
