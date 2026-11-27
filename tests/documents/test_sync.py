import unittest

from documents.akten_case import HAUSRAT, STROM, AktenCase
from finanzanalyse.contracts.akte_toml_error import AkteTomlError
from finanzanalyse.contracts.repository import ContractRepository
from finanzanalyse.documents.akten_sync import AktenSync

INDEX_TABLES = {
    "contract": "SELECT * FROM contract ORDER BY akte_key",
    "contract_payee": "SELECT akte_key, iban, creditor_id, mandate_reference, counterparty_pattern "
                      "FROM contract_payee ORDER BY akte_key, iban",
    "contract_premium": "SELECT akte_key, valid_from, valid_to, amount_cents, interval_months, source, document_path, "
                        "note FROM contract_premium ORDER BY akte_key, valid_from",
    "contract_note": "SELECT akte_key, note_date, kind, text, document_path FROM contract_note ORDER BY akte_key, note_date",
    "document": "SELECT * FROM document ORDER BY path",
}


class AktenSyncTest(AktenCase):
    def sync(self):
        return AktenSync(self.db, self.root).run()

    def snapshot(self) -> dict:
        result = {}
        for table, sql in INDEX_TABLES.items():
            rows = [dict(r) for r in self.db.query(sql)]
            for r in rows:
                r.pop("indexed_at", None)
            result[table] = rows
        return result

    def add_booking(self) -> int:
        self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                        "VALUES ('Testbank', '4711', 'giro', 'Erfunden', 'testbank/4711')")
        cur = self.db.execute("INSERT INTO bank_transaction (account_id, booking_date, amount_cents, source, "
                              "dedup_key) VALUES (1, '2025-04-01', -13050, 'manual', 'k1')")
        return cur.lastrowid

    def test_tree_is_indexed_and_disorder_reported(self):
        report = self.sync()
        self.assertEqual((report.akten, report.akten_with_toml, report.documents, report.unsorted), (2, 1, 5, 1))
        kinds = {k: [p.path for p in v] for k, v in report.by_kind().items()}
        self.assertEqual(kinds["name"], [f"akten/{HAUSRAT}/dokumente/Scan 0001.pdf"])
        self.assertEqual(kinds["doppelt"], [f"akten/{HAUSRAT}/dokumente/2022-03-20_police_hausrat.pdf"])
        self.assertEqual(kinds["ohne_akte_toml"], [STROM])
        self.assertEqual(kinds["fehl_abgelegt"], [f"akten/{HAUSRAT}/brief.pdf"])
        self.assertEqual(kinds["ordner"], ["akten/privat"])
        self.assertEqual(kinds["verweis"], [HAUSRAT])
        self.assertNotIn("verknuepfung", kinds)

        docs = {r["path"]: r for r in self.db.query("SELECT * FROM document")}
        police = docs[f"akten/{HAUSRAT}/dokumente/2022-03-20_police_hausrat.pdf"]
        self.assertEqual((police["akte_key"], police["kind"], police["title"], police["document_date"]),
                         (HAUSRAT, "police", "hausrat", "2022-03-20"))
        self.assertIsNone(docs["akten/_unsortiert/2026-10-01_schreiben_unbekannt.pdf"]["akte_key"])
        strom = self.db.query_one("SELECT * FROM contract WHERE akte_key = ?", (STROM,))
        self.assertEqual((strom["title"], strom["akte_toml_sha256"], strom["area"]), ("strom_beispiel", None, "haus"))
        hausrat = self.db.query_one("SELECT * FROM contract WHERE akte_key = ?", (HAUSRAT,))
        self.assertEqual((hausrat["first_term_end"], hausrat["term_months"], hausrat["renewal_kind"],
                          hausrat["renewal_months"], hausrat["notice_period_months"]),
                         ("2023-03-31", 12, "verlaengerung", 12, 3))
        premiums = self.db.query("SELECT valid_from, amount_cents, document_path FROM contract_premium ORDER BY valid_from")
        self.assertEqual([(p["valid_from"], p["amount_cents"]) for p in premiums],
                         [("2022-04-01", 10000), ("2025-04-01", 13050)])
        self.assertEqual(premiums[0]["document_path"], f"akten/{HAUSRAT}/dokumente/2022-03-20_police_hausrat.pdf")

    def test_index_round_trips_into_records(self):
        self.sync()
        record = {r.akte_key: r for r in ContractRepository(self.db).all()}[HAUSRAT]
        self.assertEqual(record.term.notice.months, 3)
        self.assertEqual(record.payees[0].creditor_id, "DE98ZZZ09999999999")
        self.assertEqual(record.notes[0].source_document, "2026-11-15_schreiben_beitragserhoehung.pdf")
        self.assertEqual([p.amount_cents for p in record.effective_premiums()], [10000, 13050])

    def test_rebuild_gives_the_same_index_and_keeps_links(self):
        self.sync()
        tx = self.add_booking()
        police = f"akten/{HAUSRAT}/dokumente/2022-03-20_police_hausrat.pdf"
        sha = self.db.query_one("SELECT sha256 FROM document WHERE path = ?", (police,))["sha256"]
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (police, sha, tx))
        self.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) VALUES (?, ?, 'manual')",
                        (HAUSRAT, tx))
        before = self.snapshot()
        for table in ("document", "contract_note", "contract_premium", "contract_payee", "contract"):
            self.db.execute(f"DELETE FROM {table}")
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document")["n"], 0)
        self.sync()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.db.query_one("SELECT document_path FROM document_link")["document_path"], police)
        self.assertEqual(self.db.query_one("SELECT akte_key FROM contract_transaction")["akte_key"], HAUSRAT)

    def test_renamed_document_keeps_its_link(self):
        self.sync()
        tx = self.add_booking()
        old = f"akten/{HAUSRAT}/dokumente/2025-02-15_rechnung_beitrag-2025.pdf"
        sha = self.db.query_one("SELECT sha256 FROM document WHERE path = ?", (old,))["sha256"]
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (old, sha, tx))
        docs = self.root.docs_dir(HAUSRAT)
        (docs / "2025-02-15_rechnung_beitrag-2025.pdf").rename(docs / "2025-02-15_rechnung_jahresbeitrag.pdf")
        report = self.sync()
        self.assertEqual(report.links_reattached, 1)
        self.assertEqual(self.db.query_one("SELECT document_path FROM document_link")["document_path"],
                         f"akten/{HAUSRAT}/dokumente/2025-02-15_rechnung_jahresbeitrag.pdf")

    def test_vanished_document_and_akte_are_reported(self):
        self.sync()
        tx = self.add_booking()
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES ('akten/abo/weg/dokumente/2020-01-01_rechnung_x.pdf', ?, ?, 'manual')", ("0" * 64, tx))
        self.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) "
                        "VALUES ('abo/weg', ?, 'manual')", (tx,))
        report = self.sync()
        self.assertEqual(sorted(p.path for p in report.by_kind()["verknuepfung"]),
                         ["abo/weg", "akten/abo/weg/dokumente/2020-01-01_rechnung_x.pdf"])
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document_link")["n"], 1)

    def test_broken_akte_toml_aborts_and_keeps_the_old_index(self):
        self.sync()
        before = self.snapshot()
        self.write(f"{HAUSRAT}/akte.toml", 'titel = "x"\n[laufzeit]\nkuendigungsfrist = "bald"\n')
        with self.assertRaises(AkteTomlError) as cm:
            self.sync()
        self.assertIn("[laufzeit] kuendigungsfrist", str(cm.exception))
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
