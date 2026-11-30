import unittest

from contracts.sample_akte import SAMPLE_TOML
from documents.akten_case import HAUSRAT, STROM, AktenCase
from finanzanalyse.contracts.akte_toml_error import AkteTomlError
from finanzanalyse.contracts.repository import ContractRepository
from finanzanalyse.documents.archive.archive_index_tables import ArchiveIndexTables

CONTRACT_TABLES = {
    "contract_payee": "SELECT akte_key, iban, creditor_id, mandate_reference, counterparty_pattern "
                      "FROM contract_payee ORDER BY akte_key, iban",
    "contract_premium": "SELECT akte_key, valid_from, valid_to, amount_cents, interval_months, source, document_path, "
                        "note FROM contract_premium ORDER BY akte_key, valid_from",
    "contract_note": "SELECT akte_key, note_date, kind, text, document_path FROM contract_note ORDER BY akte_key, note_date",
}
TERMIN_QUELLE = "2026-11-15_schreiben_beitragserhoehung.pdf"


class AktenSyncTest(AktenCase):
    def snapshot(self) -> dict:
        """the contract and archive index, without indexed_at: a rebuild stamps it anew (whole seconds)"""
        cols = [r["name"] for r in self.db.query("PRAGMA table_info(contract)") if r["name"] != "indexed_at"]
        result = {"contract": [dict(r) for r in self.db.query(
            f"SELECT {', '.join(cols)} FROM contract ORDER BY akte_key")]}
        result.update({table: [dict(r) for r in self.db.query(sql)] for table, sql in CONTRACT_TABLES.items()})
        result.update(self.table_dump())
        return result

    def add_booking(self) -> int:
        return self.booking()

    def test_akten_and_archive_are_indexed_and_disorder_reported(self):
        report = self.sync()
        self.assertEqual((report.akten, report.akten_with_toml, report.documents, report.documents_in_akten),
                         (2, 1, 6, 5))
        kinds = {k: [p.path for p in v] for k, v in report.by_kind().items()}
        self.assertEqual(kinds, {
            "ohne_akte_toml": [STROM],
            "fehl_abgelegt": [f"akten/{HAUSRAT}/brief.pdf"],
            "ordner": ["akten/privat", f"akten/{HAUSRAT}/anlagen"],
            "akte": [self.docs["fremd"].index_path],
            "verweis": [HAUSRAT],
        })
        self.assertIn(repr(TERMIN_QUELLE), report.by_kind()["verweis"][0].text)
        self.assertEqual(report.archive_problems, 0)
        # former document folders: hints, never problems and never indexed
        self.assertEqual([(f.folder, f.in_archive, f.pending) for f in report.legacy],
                         [("akten/_unsortiert", 0, 1), (f"akten/{STROM}/dokumente", 1, 0),
                          (f"akten/{HAUSRAT}/dokumente", 2, 1)])
        self.assertEqual(report.legacy[2].lines(),
                         [f"akten/{HAUSRAT}/dokumente: 1 Datei(en) noch nicht im Archiv - 'finanz dokumente uebernehmen'",
                          f"akten/{HAUSRAT}/dokumente: 2 Datei(en) schon im Archiv - kann aus git entfernt werden"])
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document WHERE path LIKE 'akten/%'")["n"], 0)

        strom = self.db.query_one("SELECT * FROM contract WHERE akte_key = ?", (STROM,))
        self.assertEqual((strom["title"], strom["akte_toml_sha256"], strom["area"]), ("strom_beispiel", None, "haus"))
        hausrat = self.db.query_one("SELECT * FROM contract WHERE akte_key = ?", (HAUSRAT,))
        self.assertEqual((hausrat["first_term_end"], hausrat["term_months"], hausrat["renewal_kind"],
                          hausrat["renewal_months"], hausrat["notice_period_months"]),
                         ("2023-03-31", 12, "verlaengerung", 12, 3))
        premiums = self.db.query("SELECT valid_from, amount_cents, document_path FROM contract_premium ORDER BY valid_from")
        self.assertEqual([(p["valid_from"], p["amount_cents"]) for p in premiums],
                         [("2022-04-01", 10000), ("2025-04-01", 13050)])
        # the contract index keeps quelle as written
        self.assertEqual(premiums[0]["document_path"], "2022-03-20_police_hausrat.pdf")
        self.assertEqual(self.db.query_one("SELECT document_path FROM contract_note")["document_path"], TERMIN_QUELLE)

    def test_quelle_resolves_by_stored_or_original_name_of_a_document_of_the_akte(self):
        # a document with the quelle's original name, but not of this Akte: still dangling
        other = self.put(b"%PDF erhoehung", slug="beispiel-erhoehung", name=TERMIN_QUELLE, akten=(STROM,))
        self.assertIn("verweis", self.sync().by_kind())
        # the stored name, in another case, of a document of the Akte
        doc = self.docs["rechnung"]
        self.write(f"{HAUSRAT}/akte.toml", SAMPLE_TOML.replace(TERMIN_QUELLE, doc.original_path.name.upper()))
        self.assertNotIn("verweis", self.sync().by_kind())
        # the original name, in another case, once the document lists the Akte
        self.write(f"{HAUSRAT}/akte.toml", SAMPLE_TOML.replace(TERMIN_QUELLE, TERMIN_QUELLE.upper()))
        self.assertIn("verweis", self.sync().by_kind())
        self.store.rewrite(other, other.header.replace(akten=(STROM, HAUSRAT)))
        self.assertNotIn("verweis", self.sync().by_kind())

    def test_index_round_trips_into_records(self):
        self.sync()
        record = {r.akte_key: r for r in ContractRepository(self.db).all()}[HAUSRAT]
        self.assertEqual(record.term.notice.months, 3)
        self.assertEqual(record.payees[0].creditor_id, "DE98ZZZ09999999999")
        self.assertEqual(record.notes[0].source_document, TERMIN_QUELLE)
        self.assertEqual([p.amount_cents for p in record.effective_premiums()], [10000, 13050])
        self.assertEqual(record.source_documents(), ["2022-03-20_police_hausrat.pdf", TERMIN_QUELLE])

    def test_rebuild_gives_the_same_index_and_keeps_links(self):
        self.sync()
        tx = self.add_booking()
        police = self.docs["police"]
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (police.index_path, police.sha256, tx))
        self.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) VALUES (?, ?, 'manual')",
                        (HAUSRAT, tx))
        before = self.snapshot()
        with self.db.transaction():
            ArchiveIndexTables(self.db).clear()
            for table in ("contract_note", "contract_premium", "contract_payee", "contract"):
                self.db.execute(f"DELETE FROM {table}")
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document")["n"], 0)
        self.sync()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.db.query_one("SELECT document_path FROM document_link")["document_path"], police.index_path)
        self.assertEqual(self.db.query_one("SELECT akte_key FROM contract_transaction")["akte_key"], HAUSRAT)

    def test_link_to_a_former_akten_path_moves_to_the_archive(self):
        """a link made when the file still lay in akten/.../dokumente/ follows its content into the archive"""
        tx = self.add_booking()
        old = f"akten/{HAUSRAT}/dokumente/2025-02-15_rechnung_beitrag-2025.pdf"
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (old, self.docs["rechnung"].sha256, tx))
        report = self.sync()
        self.assertEqual(report.links_reattached, 1)
        self.assertNotIn("verknuepfung", report.by_kind())
        self.assertEqual(self.db.query_one("SELECT document_path FROM document_link")["document_path"],
                         self.docs["rechnung"].index_path)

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

    def test_other_archive_problems_are_counted_not_listed(self):
        (self.docs["ohne_akte"].sidecar_path).unlink()
        report = self.sync()
        self.assertEqual(report.archive_problems, 1)
        self.assertEqual(report.documents, 5)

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
