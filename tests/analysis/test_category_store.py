from analysis.category_fixture import CATEGORIES, RULES, CategoryFixture
from finanzanalyse.analysis.analysis_error import AnalysisError
from finanzanalyse.analysis.categorize_service import CategorizeService
from finanzanalyse.analysis.category_store import CategoryStore
from support.scratch_dirs import TempDirTestCase


class CategoryStoreTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.f = CategoryFixture(self.tmp)
        self.addCleanup(self.f.db.close)
        self.kfz = self.f.booking(-30000, "Musterversicherung AG")
        self.bread = self.f.booking(-450, "Backstube Muster")
        self.other = self.f.booking(-9900, "Irgendwer")
        self.rate = self.f.booking(-80000, "Eigenes Darlehen", transfer_to=self.f.loan)
        self.rate_in = self.f.booking(80000, "Eigenes Giro", account=self.f.loan, transfer_to=self.f.giro)

    def run_service(self) -> CategorizeService:
        service = CategorizeService(self.f.db, self.f.root)
        self.result = service.run()
        return service

    def paths(self, service=None) -> dict[int, tuple[str, str]]:
        service = service or CategorizeService(self.f.db, self.f.root)
        return {i: (a.category.path, a.assigned_by) for i, a in service.assignments().items()}

    def test_run_assigns_every_booking(self):
        service = self.run_service()
        self.assertEqual(self.paths(service), {
            self.kfz: ("Versicherung/Kfz", "rule"), self.bread: ("Lebensmittel/Bäcker", "rule"),
            self.other: ("Unklar", "none"), self.rate: ("Darlehen/Rate", "rule"),
            self.rate_in: ("Umbuchung", "rule")})
        r = self.result
        self.assertEqual((r.bookings, r.unclear, r.manual), (5, 1, 0))
        self.assertEqual((r.unclear_volume_cents, r.total_volume_cents), (9900, 30000 + 450 + 9900),
                         "own transfers are left out of the volumes")
        self.assertEqual(r.by_rule["Bäcker"], 1)
        self.assertEqual(r.unmatched_rules, ["Markt"])
        self.assertEqual([(c.name, c.bookings, c.volume_cents) for c in r.unclear_counterparties],
                         [("Irgendwer", 1, 9900)])
        self.assertEqual(r.to_dict()["unclear"], 1)
        self.assertIsNotNone(service.rule_set.category("Versicherung/Kfz").id)
        self.assertIsNotNone(service.resolver)

    def test_unchanged_rerun_writes_nothing(self):
        self.run_service()
        ids = {r["path"]: r["id"] for r in self.f.db.query("SELECT id, path FROM category")}
        rule_ids = {r["name"]: r["id"] for r in self.f.db.query("SELECT id, name FROM category_rule")}
        before = self.f.changes()
        self.run_service()
        self.assertEqual(self.f.changes(), before, "an unchanged re-run performs zero writes")
        self.assertEqual(self.result.rule_writes, 0)
        self.assertEqual({r["path"]: r["id"] for r in self.f.db.query("SELECT id, path FROM category")}, ids)
        self.assertEqual({r["name"]: r["id"] for r in self.f.db.query("SELECT id, name FROM category_rule")},
                         rule_ids)

    def test_manual_wins_and_survives_reruns_and_rule_changes(self):
        service = self.run_service()
        store = CategoryStore(self.f.db)
        self.assertTrue(store.set_manual(self.bread, service.rule_set.category("Versicherung/Kfz")))
        self.assertFalse(store.set_manual(self.bread, service.rule_set.category("Versicherung/Kfz")))
        self.run_service()
        a = CategorizeService(self.f.db, self.f.root).assignments()[self.bread]
        self.assertEqual((a.category.path, a.assigned_by, a.rule_name, a.rule_category.path),
                         ("Versicherung/Kfz", "manual", "Bäcker", "Lebensmittel/Bäcker"))
        self.f.write(rules=RULES.replace("gegenpartei = 'backstube'", "gegenpartei = 'nirgends'"))
        self.run_service()
        a = CategorizeService(self.f.db, self.f.root).assignments()[self.bread]
        self.assertEqual((a.category.path, a.assigned_by, a.rule_name), ("Versicherung/Kfz", "manual", "Markt"))
        self.assertEqual(self.result.manual, 1)
        self.assertTrue(store.clear_manual(self.bread))
        self.assertFalse(store.clear_manual(self.bread))
        self.assertEqual(self.paths()[self.bread], ("Lebensmittel", "rule"))

    def test_removed_rule_reevaluates_its_bookings(self):
        self.run_service()
        self.f.write(rules=RULES.replace('name = "Bäcker"\nkategorie = "Lebensmittel/Bäcker"\n'
                                         "gegenpartei = 'backstube'\n[[regel]]\n", ""))
        self.run_service()
        self.assertEqual(self.paths()[self.bread], ("Lebensmittel", "rule"))
        self.assertIsNone(self.f.db.query_one("SELECT id FROM category_rule WHERE name = 'Bäcker'"))

    def test_rule_moved_to_another_category(self):
        self.run_service()
        self.f.write(rules=RULES.replace('kategorie = "Versicherung/Kfz"', 'kategorie = "Versicherung"'))
        self.run_service()
        self.assertEqual(self.paths()[self.kfz], ("Versicherung", "rule"))
        self.assertEqual(self.result.rule_writes, 1)

    def test_removing_category_with_manual_assignment_is_refused(self):
        service = self.run_service()
        CategoryStore(self.f.db).set_manual(self.other, service.rule_set.category("Lebensmittel/Bäcker"))
        self.f.write(categories=CATEGORIES.replace('[[kategorie]]\nname = "Lebensmittel/Bäcker"\n', ""),
                     rules=RULES.replace('kategorie = "Lebensmittel/Bäcker"', 'kategorie = "Lebensmittel"'))
        with self.assertRaisesRegex(AnalysisError, r"'Lebensmittel/Bäcker'.*1 manuelle"):
            self.run_service()
        self.assertIsNotNone(self.f.db.query_one("SELECT id FROM category WHERE path = 'Lebensmittel/Bäcker'"))
        a = CategoryStore(self.f.db).assignments()[self.bread]
        self.assertEqual((a.category.path, a.assigned_by), ("Lebensmittel/Bäcker", "rule"), "nothing was changed")

    def test_removing_category_without_manual_assignment(self):
        self.run_service()
        food_id = self.f.db.query_one("SELECT id FROM category WHERE path = 'Lebensmittel'")["id"]
        self.f.write(categories=CATEGORIES.replace('[[kategorie]]\nname = "Lebensmittel/Bäcker"\n', ""),
                     rules=RULES.replace('kategorie = "Lebensmittel/Bäcker"', 'kategorie = "Lebensmittel"'))
        self.run_service()
        self.assertIsNone(self.f.db.query_one("SELECT id FROM category WHERE path = 'Lebensmittel/Bäcker'"))
        self.assertEqual(self.f.db.query_one("SELECT id FROM category WHERE path = 'Lebensmittel'")["id"], food_id)
        self.assertEqual(self.paths()[self.bread], ("Lebensmittel", "rule"))

    def test_broken_file_changes_nothing(self):
        self.run_service()
        before = self.f.changes()
        self.f.write(rules=RULES + '[[regel]]\nname = "Kaputt"\nkategorie = "Lebensmittel"\nzweck = "(("\n')
        with self.assertRaisesRegex(AnalysisError, "regeln.toml.*'Kaputt'.*'zweck'"):
            self.run_service()
        self.assertEqual(self.f.changes(), before)
