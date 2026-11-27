import dataclasses
import datetime as dt
import unittest

from analysis.run_factory import RunFactory
from finanzanalyse.analysis.category import Category
from finanzanalyse.analysis.position_calculator import PositionCalculator
from finanzanalyse.analysis.position_figure import PositionFigure

D = dt.date


class YearFactory:
    """an invented year 11/2025 - 10/2026 (horizon 31.10.2026): salary 3,000 €, food 500 €, rent 800 €
    (fixed), a purchase of 1,000 € with a refund of 200 €, an own transfer of 2,000 € to the clearing
    account, a savings plan of 100 € there, a loan instalment of 1,000 € of which 200 € interest,
    one unclear debit of 50 € and one unclear credit of 30 €."""

    FIRST = D(2025, 11, 1)

    def __init__(self, start: D = D(2023, 1, 1), loan_from: D = FIRST, salary: bool = True):
        """salary=False: no income at all (no salary, no unclear credit)"""
        self.f = f = RunFactory(start=start)
        self.clearing = f.account("clearing", "Verrechnungskonto Muster")
        self.loan = f.account("loan", "Darlehen Musterbank")
        months = 12
        if salary:
            f.periodic("Beispiel AG", D(2025, 11, 28), months, 300000, "Gehalt")
        f.periodic("Frischmarkt", D(2025, 11, 10), months, -50000, "Lebensmittel")
        f.periodic("Vermieter Muster", D(2025, 11, 1), months, -80000, "Miete")
        f.booking(D(2026, 3, 2), -100000, "Möbelhaus", "Konsum")
        f.booking(D(2026, 3, 10), 20000, "Möbelhaus", "Konsum", purpose="Erstattung")
        f.booking(D(2026, 4, 2), -200000, category="Umbuchung", transfer_to=self.clearing)
        f.booking(D(2026, 4, 2), 200000, category="Umbuchung", account=self.clearing, transfer_to=f.GIRO)
        f.periodic("Sparplan Welt-ETF", D(2025, 11, 15), months, -10000, "Sparen", account=self.clearing)
        f.periodic("Darlehen", D(2025, 11, 30), months, -100000, "Darlehen/Rate", transfer_to=self.loan)
        n = sum(1 for i in range(months) if f.add_months(D(2025, 11, 30), i) >= loan_from)
        first = f.add_months(D(2025, 11, 30), months - n)
        f.periodic("Darlehen", first, n, 100000, "Umbuchung", account=self.loan, transfer_to=f.GIRO)
        f.periodic("Bank", first, n, -20000, "Darlehen/Zinsen", account=self.loan)
        f.booking(D(2026, 6, 5), -5000, "Irgendwer")
        if salary:
            f.booking(D(2026, 7, 5), 3000, "Jemand")

    def run(self, coverage_changes: dict | None = None):
        """coverage_changes: account id -> dict of AccountCoverage fields to replace"""
        run = self.f.build()
        coverage = tuple(dataclasses.replace(c, **(coverage_changes or {}).get(c.account_id, {})) for c in run.coverage)
        return dataclasses.replace(run, coverage=coverage)


def figures(calculator: PositionCalculator) -> dict[str, PositionFigure]:
    return {f.key: f for f in calculator.figures()}


class PositionCalculatorTest(unittest.TestCase):
    def setUp(self):
        self.year = YearFactory()
        run = self.year.run({RunFactory.GIRO: {"balance": (D(2026, 10, 31), 1_000_000)}})
        self.calc = PositionCalculator(run, depot=None)
        self.fig = figures(self.calc)

    def test_period(self):
        p = self.calc.build()["period"]
        self.assertEqual(p, {"from": "2025-11-01", "to": "2026-10-31", "months": 12})
        self.assertEqual(self.fig["income"].period_text, "11/2025 - 10/2026 (12 Monate)")

    def test_income_without_own_transfers(self):
        self.assertEqual(self.calc.income, 36 * 100000 + 3000)
        self.assertEqual(self.fig["income"].value_text, "3.002,50 €")
        parts = dict(self.fig["income"].parts)
        self.assertEqual(parts["Gehalt & regelmäßig"], "3.000,00 €")
        self.assertIn("Unklare Gutschriften (30,00 € im Zeitraum) sind als Einnahmen gezählt",
                      self.fig["income"].coverage_text)

    def test_spending_net_of_refund_with_interest_and_unclear_debits(self):
        # food 6,000 + purchase net 800 + rent 9,600 + loan interest 2,400 + unclear 50
        self.assertEqual(self.calc.spending, 1_885_000)
        self.assertEqual(self.fig["spending"].value_text, "1.570,83 €")
        parts = dict(self.fig["spending"].parts)
        self.assertEqual(parts["darin Darlehenszinsen"], "200,00 €")
        self.assertIn("Unklare Lastschriften (50,00 € im Zeitraum)", self.fig["spending"].coverage_text)

    def test_savings_plan_is_investing_and_loan_split(self):
        self.assertEqual((self.calc.invested, self.calc.principal, self.calc.unsplit), (120000, 960000, 0))
        parts = dict(self.fig["savings_rate"].parts)
        self.assertEqual(parts["Tilgung pro Monat"], "800,00 €")
        self.assertEqual(parts["Wertpapierkäufe pro Monat"], "100,00 €")
        self.assertEqual(self.fig["savings_rate"].value_text, "48 %")   # (36,030 - 18,850) / 36,030

    def test_fixed_cost_ratio(self):
        # rent 9,600 + instalments 12,000 over income 36,030
        self.assertEqual(self.fig["fixed_cost_ratio"].value_text, "60 %")
        self.assertEqual(dict(self.fig["fixed_cost_ratio"].parts)["Darlehensraten pro Monat"], "1.000,00 €")

    def test_runway_with_known_and_unknown_balance(self):
        f = self.fig["liquidity_runway"]
        # 10,000 € / ((18,850 + 9,600) / 12)
        self.assertEqual(f.value_text, "4,2 Monate")
        self.assertIn("Girokonto Musterbank 1001 am 31.10.2026", dict(f.parts))
        self.assertIn("Ohne bekannten Kontostand, nicht eingerechnet: Verrechnungskonto Muster", f.coverage_text)
        self.assertEqual(f.period_text, "Stand 31.10.2026; Abfluss 11/2025 - 10/2026 (12 Monate)")

    def test_loan_burden_and_months(self):
        self.assertEqual(self.fig["loan_burden"].value_text, "33 %")
        months = self.calc.build()["months"]
        self.assertEqual(len(months), 12)
        self.assertEqual(months[0], {"month": "2025-11", "income_cents": 300000, "spending_cents": 150000,
                                     "principal_cents": 80000, "invested_cents": 10000})

    def test_categories_by_top_level(self):
        cats = {(c["kind"], c["category"]): c for c in self.calc.categories()}
        self.assertEqual(cats[("expense", "Konsum")]["total_cents"], 80000)
        self.assertEqual(cats[("expense", "Unklar")]["total_cents"], 5000)
        self.assertEqual(cats[("income", "Einkommen")]["monthly_cents"], 300000)
        self.assertNotIn(("expense", "Umbuchung"), cats)


class PositionGapsTest(unittest.TestCase):
    def test_loan_account_missing_months_split_unknown(self):
        year = YearFactory(loan_from=D(2026, 1, 1))
        run = year.run({year.loan: {"complete": ((D(2026, 1, 1), D(2026, 10, 31)),)}})
        calc = PositionCalculator(run, depot=None)
        self.assertEqual((calc.unsplit, calc.principal), (200000, 800000))
        fig = figures(calc)
        self.assertIn(("Darlehensrate (Aufteilung unbekannt), nicht enthalten", "166,67 €"), fig["spending"].parts)
        self.assertIn("In 11/2025, 12/2025 deckt kein Darlehenskonto den Monat ab", fig["spending"].coverage_text)
        self.assertIn("zu hoch", fig["savings_rate"].coverage_text)
        self.assertIn("Darlehen Musterbank ohne vollständige Daten für 11/2025, 12/2025", fig["income"].coverage_text)

    def test_short_data_set(self):
        year = YearFactory(start=D(2026, 5, 1))
        calc = PositionCalculator(year.run(), depot=None)
        self.assertEqual(calc.period.months[0], "2026-05")
        fig = figures(calc)
        self.assertEqual(fig["income"].period_text, "05/2026 - 10/2026 (6 Monate)")
        self.assertIn("nur 6 volle Monate mit vollständigen Girodaten (Girokonto Musterbank 1001 ab 01.05.2026)",
                      fig["income"].coverage_text)
        self.assertEqual(fig["income"].value_text, "3.005,00 €")   # 18,000 + 30 over 6 months

    def test_no_income_ratios_not_computable(self):
        calc = PositionCalculator(YearFactory(salary=False).run(), depot=None)
        fig = figures(calc)
        for key in ("savings_rate", "fixed_cost_ratio", "loan_burden"):
            self.assertEqual(fig[key].value_text, PositionFigure.NOT_COMPUTABLE)
            self.assertIn("keine Einnahmen im Zeitraum 11/2025 - 10/2026", fig[key].coverage_text)
        self.assertEqual(fig["liquidity_runway"].value_text, PositionFigure.NOT_COMPUTABLE)
        self.assertIn("kein Kontostand bekannt", fig["liquidity_runway"].coverage_text)

    def test_no_giro_complete(self):
        run = YearFactory().run({RunFactory.GIRO: {"complete": ()}})
        calc = PositionCalculator(run, depot=None)
        data = calc.build()
        self.assertEqual(data["period"]["months"], 0)
        self.assertIn("kein Monat, in dem jedes Girokonto vollständig vorliegt",
                      figures(calc)["income"].coverage_text)
        self.assertEqual(data["categories"], [])

    def test_transfers_to_own_accounts_outside_the_data(self):
        year = YearFactory()
        year.f.booking(D(2026, 2, 1), -70000, "Eigenes Tagesgeld", "Umbuchung")
        fig = figures(PositionCalculator(year.run(), depot=None))
        self.assertIn("An eigene Konten außerhalb der importierten Daten gingen netto 700,00 €",
                      fig["savings_rate"].coverage_text)
        self.assertEqual(fig["income"].value_text, "3.002,50 €")
        self.assertIn(("größter Posten: Wohnen", "800,00 €"), fig["spending"].parts)

    def test_building_project_shown_apart(self):
        year = YearFactory()
        building = Category("Hausbau & Sanierung/Handwerker", "expense", "hausbau")
        year.f.booking(D(2026, 3, 5), -600000, "Handwerk Muster", building)
        year.f.booking(D(2026, 4, 5), 60000, "Handwerk Muster", building, purpose="Gutschrift")
        calc = PositionCalculator(year.run(), depot=None)
        self.assertEqual((calc.building, calc.spending), (540000, 1_885_000 + 540000))
        fig = figures(calc)
        self.assertEqual(fig["spending"].value_text, "2.020,83 €")   # 24,250 / 12, consistent with the months
        self.assertEqual(sum(m["spending_cents"] for m in calc.build()["months"]), calc.spending)
        parts = dict(fig["spending"].parts)
        self.assertEqual(parts["davon Hausbau & Sanierung"], "450,00 €")
        self.assertEqual(parts["laufende Ausgaben ohne Hausbau"], "1.570,83 €")
        self.assertEqual(fig["savings_rate"].value_text, "33 %")     # (36,030 - 24,250) / 36,030
        self.assertEqual(dict(fig["savings_rate"].parts)["ohne Hausbau & Sanierung gerechnet"], "48 %")
        self.assertIn("zählen als Ausgabe, obwohl sie Vermögen schaffen", fig["savings_rate"].coverage_text)

    def test_building_parts_omitted_without_building_spending(self):
        fig = figures(PositionCalculator(YearFactory().run(), depot=None))
        labels = [label for label, _ in fig["spending"].parts + fig["savings_rate"].parts]
        self.assertFalse([label for label in labels if "Hausbau" in label], labels)
        self.assertIn("keine Einnahme", fig["savings_rate"].coverage_text)

    def test_depot_figure(self):
        depot = {"value_cents": 1_000_000, "date": "2026-10-30", "largest_name": "Welt-ETF Muster",
                 "largest_share": 0.6, "shares": [{"label": "ETFs", "share": 0.9}], "positions": [],
                 "note": "Die Klasse ist die Gattung laut Export."}
        fig = figures(PositionCalculator(YearFactory().run(), depot=depot))["depot"]
        self.assertEqual((fig.value_text, fig.period_text), ("10.000,00 €", "Stand 30.10.2026"))
        self.assertIn(("Größte Position: Welt-ETF Muster", "60 %"), fig.parts)


if __name__ == "__main__":
    unittest.main()
