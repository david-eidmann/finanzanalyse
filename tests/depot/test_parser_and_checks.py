import unittest
from dataclasses import replace
from decimal import Decimal

from finanzanalyse.depot.depot_consistency_check import DepotConsistencyCheck
from finanzanalyse.depot.depot_errors import DepotConsistencyError, DepotFormatError
from finanzanalyse.depot.depot_export_parser import DepotExportParser
from depot.depot_fixtures import ROWS, export_text


class ParserTest(unittest.TestCase):
    def parse(self, **kw):
        return DepotExportParser().parse_text(export_text(**kw))

    def test_parses_header_total_and_positions(self):
        e = self.parse()
        self.assertEqual((e.depot_number, e.owner, e.view), ("123456789", "Erika Muster", "Kompakt"))
        self.assertEqual(e.exported_at, "2030-01-20T22:30:00")
        self.assertEqual((e.total_value_cents, e.total_gain_cents, e.total_today_cents), (113931, 11750, 390))
        self.assertEqual(len(e.positions), 3)
        etf = e.positions[1]
        self.assertEqual(etf.quantity, Decimal("2.5"))
        self.assertEqual(etf.cost_price, Decimal("100.123456"))
        self.assertEqual(etf.price, Decimal("110.125"))
        self.assertEqual(etf.price_at, "2030-01-20T21:00:01")
        self.assertEqual((etf.value_cents, etf.gain_cents, etf.today_change_cents), (27531, 2500, -110))

    def test_unknown_view_is_rejected(self):
        with self.assertRaisesRegex(DepotFormatError, "Ansicht 'Detail' wird nicht unterstützt"):
            self.parse(view="Detail")

    def test_unknown_preamble_and_columns_are_rejected(self):
        with self.assertRaisesRegex(DepotFormatError, "Kopfzeile"):
            self.parse(preamble="Konto;Inhaber;Ansicht;Datum")
        with self.assertRaisesRegex(DepotFormatError, "Spalten von 'Positionen'"):
            self.parse(position_header="Name;WKN;Gattung")

    def test_bad_values_are_rejected(self):
        bad = [list(r) for r in ROWS]
        bad[0][3] = "1,2,3"
        with self.assertRaisesRegex(DepotFormatError, "keine deutsche Zahl"):
            self.parse(rows=[tuple(r) for r in bad])
        with self.assertRaisesRegex(DepotFormatError, "Exportdatum"):
            self.parse(exported="2030-01-20")

    def test_duplicate_wkn_is_rejected(self):
        with self.assertRaisesRegex(DepotFormatError, "mehrfach"):
            self.parse(rows=[ROWS[0], ROWS[0]])


class ConsistencyTest(unittest.TestCase):
    def export(self, **kw):
        return DepotExportParser().parse_text(export_text(**kw))

    def test_valid_export_passes(self):
        DepotConsistencyCheck().verify(self.export())

    def test_sum_mismatch(self):
        with self.assertRaisesRegex(DepotConsistencyError, "Summe der Positionswerte"):
            DepotConsistencyCheck().verify(self.export(total="1.139,35"))

    def test_sum_tolerance_is_one_cent_per_position(self):
        DepotConsistencyCheck().verify(self.export(total="1.139,34"))  # 3 positions -> 3 cents

    def test_value_not_quantity_times_price(self):
        rows = [ROWS[0][:9] + ("601,00",) + ROWS[0][10:], ROWS[1], ROWS[2]]
        with self.assertRaisesRegex(DepotConsistencyError, r"MUSTER AG ST \(100001\): Gesamtwert"):
            DepotConsistencyCheck().verify(self.export(rows=rows, total="1.140,31"))

    def test_cost_value_not_quantity_times_cost_price(self):
        rows = [ROWS[0][:5] + ("499,00",) + ROWS[0][6:], ROWS[1], ROWS[2]]
        with self.assertRaisesRegex(DepotConsistencyError, r"Einstandswert"):
            DepotConsistencyCheck().verify(self.export(rows=rows))

    def test_non_eur_is_rejected(self):
        text = export_text().replace(";EUR;", ";USD;", 1)
        with self.assertRaisesRegex(DepotFormatError, "nur EUR"):
            DepotExportParser().parse_text(text)
