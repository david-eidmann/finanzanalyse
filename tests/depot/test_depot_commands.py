import io
import json
import shutil
import sys
import unittest
from unittest import mock

from finanzanalyse.cli.main import Cli
from finanzanalyse.cli.output import Output
from finanzanalyse.core.file_hash import FileHash
from finanzanalyse.db.database import Database
from depot.depot_fixtures import ROWS, write_export
from support.fake_keyring import FakeKeyring
from support.scratch_dirs import TempDirTestCase


class DepotCommandsTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.data = self.tmp / "daten"
        self.keyring = FakeKeyring()
        self.assertEqual(self.finanz("init")[0], 0)

    def finanz(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        cli = Cli(Output(out, err), key_backend=self.keyring)
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            code = cli.run(["--data-dir", str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()

    def query(self, sql):
        with Database(self.data / "finanz.db") as db:
            return [tuple(r) for r in db.query(sql)]

    def first_export(self):
        return write_export(self.tmp / "Depotuebersicht_123456789_Kompakt_20-01-2030_22-30.csv")

    def second_export(self):
        rows = [ROWS[0][:3] + ("12,00",) + ROWS[0][4:9] + ("720,00",) + ROWS[0][10:],  # bought 2 more
                ROWS[1][:6] + ("112,00", "21.01.2030 21:00:00") + ROWS[1][8:9] + ("280,00",) + ROWS[1][10:]]
        # cost value of row 0 stays consistent with 10 pieces at 50: fix to 12 pieces
        rows[0] = rows[0][:5] + ("600,00",) + rows[0][6:]
        return write_export(self.tmp / "Depotuebersicht_123456789_Kompakt_21-01-2030_22-30.csv", rows=rows,
                            exported="21.01.2030, 22:30:00", total="1.000,00")

    def test_import_is_idempotent_and_stores_raw_file(self):
        f = self.first_export()
        code, out, err = self.finanz("depot", "import", str(f))
        self.assertEqual(code, 0, err)
        self.assertIn("3 Positionen importiert", out)
        stored = self.data / "bank" / "consorsbank" / "123456789" / f.name
        self.assertEqual(FileHash.sha256(stored), FileHash.sha256(f))

        code, out, _ = self.finanz("depot", "import", str(f))
        self.assertEqual(code, 0)
        self.assertIn("schon importiert", out)
        self.assertEqual(self.query("SELECT count(*) FROM depot_snapshot"), [(1,)])
        self.assertEqual(self.query("SELECT count(*) FROM depot_position"), [(3,)])
        self.assertEqual(self.query("SELECT count(*) FROM import_file"), [(1,)])
        self.assertEqual(self.query("SELECT kind, account_number, bank FROM account"),
                         [("depot", "123456789", "Consorsbank")])
        self.assertEqual(self.query("SELECT quantity, cost_price_micro, price_micro FROM depot_position "
                                    "WHERE security_id = (SELECT id FROM security WHERE wkn = 'A0TEST')"),
                         [("2.5", 100123456, 110125000)])

    def test_same_snapshot_time_from_other_file_is_refused(self):
        self.finanz("depot", "import", str(self.first_export()))
        other = write_export(self.tmp / "other.csv", rows=ROWS[:1], total="600,00")
        # same export time, different content
        code, _, err = self.finanz("depot", "import", str(other))
        self.assertEqual(code, 1)
        self.assertIn("schon einen Stand", err)

    def test_consistency_failure_imports_nothing(self):
        bad = write_export(self.tmp / "bad.csv", total="9,99")
        code, _, err = self.finanz("depot", "import", str(bad))
        self.assertEqual(code, 1)
        self.assertIn("Summe der Positionswerte", err)
        self.assertEqual(self.query("SELECT count(*) FROM depot_snapshot"), [(0,)])
        self.assertFalse((self.data / "bank" / "consorsbank").exists())

    def test_unknown_view_is_refused(self):
        bad = write_export(self.tmp / "detail.csv", view="Detail")
        code, _, err = self.finanz("depot", "import", str(bad))
        self.assertEqual(code, 1)
        self.assertIn("nicht unterstützt", err)

    def test_status_single_snapshot(self):
        self.finanz("depot", "import", str(self.first_export()))
        code, out, err = self.finanz("depot", "status", "--json")
        self.assertEqual(code, 0, err)
        report = json.loads(out)[0]
        self.assertEqual(report["total_value_cents"], 113931)
        self.assertEqual(report["cost_value_cents"], 102181)
        self.assertIsNone(report["previous"])
        top = report["positions"][0]
        self.assertEqual((top["wkn"], top["share_percent"], top["gain_percent"]), ("100001", 52.66, 20.0))
        self.assertEqual(top["cost_price"], "50")
        code, out, _ = self.finanz("depot", "status")
        self.assertIn("MUSTER AG ST", out)
        self.assertIn("1.139,31 €", out)
        self.assertIn("Kein früherer Stand", out)

    def test_status_compares_with_previous_snapshot(self):
        self.finanz("depot", "import", str(self.first_export()))
        code, out, err = self.finanz("depot", "import", str(self.second_export()))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.query("SELECT count(*) FROM depot_snapshot"), [(2,)])
        code, out, err = self.finanz("depot", "status", "--json")
        self.assertEqual(code, 0, err)
        report = json.loads(out)[0]
        self.assertEqual(report["exported_at"], "2030-01-21T22:30:00")
        prev = report["previous"]
        self.assertEqual(prev["exported_at"], "2030-01-20T22:30:00")
        self.assertEqual(prev["total_change_cents"], 100000 - 113931)
        by_wkn = {p["wkn"]: p for p in prev["positions"]}
        self.assertEqual((by_wkn["100001"]["quantity_before"], by_wkn["100001"]["quantity_after"]), ("10", "12"))
        self.assertEqual(by_wkn["ZZ0001"]["quantity_after"], None)  # sold / gone
        self.assertEqual(self.query("SELECT count(*) FROM security"), [(3,)])

    def test_status_without_data(self):
        code, _, err = self.finanz("depot", "status")
        self.assertEqual(code, 1)
        self.assertIn("Kein Depotstand", err)


if __name__ == "__main__":
    unittest.main()
