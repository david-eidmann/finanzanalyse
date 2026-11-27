"""ContractLinkStore: auto rows follow the matches; manual and rejected rows stay untouched."""
from analysis.category_fixture import CategoryFixture
from finanzanalyse.analysis.contract_link_store import ContractLinkStore
from support.scratch_dirs import TempDirTestCase


class ContractLinkStoreTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.f = CategoryFixture(self.tmp)
        self.addCleanup(self.f.db.close)
        self.a, self.b, self.c, self.d = (self.f.booking(-1000 * (i + 1)) for i in range(4))
        self.store = ContractLinkStore(self.f.db)

    def rows(self):
        return {(r["transaction_id"], r["akte_key"], r["linked_by"], r["rejected"]) for r in self.f.db.query(
            "SELECT transaction_id, akte_key, linked_by, rejected FROM contract_transaction")}

    def test_auto_rows_inserted_once(self):
        self.assertEqual(self.store.store({self.a: "abo/x", self.b: "abo/x"}), (2, 0))
        self.assertEqual(self.store.store({self.a: "abo/x", self.b: "abo/x"}), (0, 0))
        self.assertEqual(self.store.links(), {self.a: "abo/x", self.b: "abo/x"})

    def test_stale_auto_rows_removed_manual_and_rejected_untouched(self):
        self.store.store({self.a: "abo/x", self.b: "abo/x"})
        self.f.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) "
                          "VALUES ('abo/y', ?, 'manual')", (self.c,))
        self.f.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by, rejected) "
                          "VALUES ('abo/x', ?, 'auto', 1)", (self.d,))
        self.assertEqual(self.store.store({self.a: "abo/z"}), (1, 2))
        self.assertEqual(self.rows(), {(self.a, "abo/z", "auto", 0), (self.c, "abo/y", "manual", 0),
                                       (self.d, "abo/x", "auto", 1)})

    def test_rejected_link_is_not_recreated_nor_returned(self):
        self.f.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by, rejected) "
                          "VALUES ('abo/x', ?, 'auto', 1)", (self.a,))
        self.assertEqual(self.store.store({self.a: "abo/x"}), (0, 0))
        self.assertEqual(self.store.links(), {})
        self.assertIn((self.a, "abo/x"), self.store.known())

    def test_manual_link_wins(self):
        self.store.store({self.a: "abo/x"})
        self.f.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) "
                          "VALUES ('abo/y', ?, 'manual')", (self.a,))
        self.assertEqual(self.store.links(), {self.a: "abo/y"})
