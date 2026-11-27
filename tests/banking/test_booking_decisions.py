"""Gunnar's decisions on reported bookings (docs/banking.md, "Gemeldete Buchungen klären"): the cases
with their evidence, merge / confirm and their refusals, and that every decision holds after a
rebuild of the database from the raw files - whatever the order of the files."""
import json

from banking.bank_files import CAMT_HEADER, camt_row, write_sparkasse
from banking.test_dedup_rule import DedupCase
from finanzanalyse.banking.booking_case_text import BookingCaseText
from finanzanalyse.banking.booking_cases import BookingCases
from finanzanalyse.banking.booking_decision import BookingDecision
from finanzanalyse.banking.booking_decision_error import BookingDecisionError
from finanzanalyse.banking.booking_decisions import BookingDecisions
from finanzanalyse.banking.booking_merger import BookingMerger
from finanzanalyse.banking.booking_resolver import BookingResolver
from finanzanalyse.banking.decision_applier import DecisionApplier
from support.cli_case import CliCase

SHA = "a" * 64
# the insurance payment of 10.03. appears in the newer export on 11.03. (re-dated by the bank)
OLD = [("20.03.26", "-6,00", "c", "Laden C"), ("10.03.26", "-77,00", "Versicherung alt", "Versicherer"),
       ("01.03.26", "-5,00", "a", "Laden A")]
NEW = [("25.03.26", "-8,00", "d", "Laden D"), ("20.03.26", "-6,00", "c", "Laden C"),
       ("11.03.26", "-77,00", "Versicherung", ""), ("01.03.26", "-5,00", "a", "Laden A")]
TABLES = ("bank_transaction", "transaction_source", "transaction_category", "document_link", "contract_transaction",
          "booking_acknowledgement", "loan_payment")


def write_export(path, rows):
    return write_sparkasse(path, CAMT_HEADER, [camt_row(day, amount, purpose=purpose, name=name)
                                               for day, amount, purpose, name in rows])


class DecisionCase(DedupCase):
    def setUp(self):
        super().setUp()
        self.old = write_export(self.files / "alt.CSV", OLD)
        self.new = write_export(self.files / "neu.CSV", NEW)

    def import_files(self, *paths):
        for path in paths:
            self.service.import_file(path)

    def resolver(self):
        return BookingResolver(self.db, self.data_dir)

    def booking_id(self, day, cents=-7700):
        rows = self.db.query("SELECT id FROM bank_transaction WHERE booking_date = ? AND amount_cents = ?", (day, cents))
        self.assertEqual(len(rows), 1, (day, cents))
        return rows[0]["id"]

    def cases(self):
        return BookingCases(self.db).cases()

    def decisions(self):
        return BookingDecisions.for_data_dir(self.data_dir).all()

    def snapshot(self):
        """everything a refused decision must leave as it was: the tables and state.toml"""
        state = self.data_dir.state_path
        tables = {t: [tuple(r) for r in self.db.query(f"SELECT * FROM {t} ORDER BY rowid")] for t in TABLES}
        return tables, state.read_bytes() if state.exists() else None

    def category(self, name):
        return self.db.execute("INSERT INTO category (name, kind) VALUES (?, 'expense')", (name,)).lastrowid

    def assign(self, transaction_id, category_id, by="manual"):
        rule = None
        if by == "rule":
            rule = self.db.execute("INSERT INTO category_rule (category_id, name, purpose_pattern) VALUES (?, ?, 'x')",
                                   (category_id, f"Regel {category_id} {transaction_id}")).lastrowid
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, rule_id, assigned_by) "
                        "VALUES (?, ?, ?, ?)", (transaction_id, category_id, rule, by))

    def link(self, table, target, transaction_id, by="manual", rejected=0):
        column = "akte_key" if table == "contract_transaction" else "document_path, document_sha256"
        values = (target,) if table == "contract_transaction" else (target, SHA)
        self.db.execute(f"INSERT INTO {table} ({column}, transaction_id, linked_by, rejected) "
                        f"VALUES ({', '.join('?' for _ in values)}, ?, ?, ?)", (*values, transaction_id, by, rejected))


class CasesTest(DecisionCase):
    def test_a_redated_booking_is_a_case_with_the_other_day_as_candidate(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        cases = {c["booking"]["id"]: c for c in self.cases()}
        self.assertEqual(sorted(cases), [early, late])
        self.assertEqual(cases[early]["kind"], "unconfirmed")
        self.assertEqual(cases[early]["missing_in"], ["neu.CSV"])
        self.assertEqual([c["id"] for c in cases[early]["candidates"]], [late])
        self.assertEqual([c["id"] for c in cases[late]["candidates"]], [early])
        self.assertEqual([(r["file"], r["line"]) for r in cases[early]["booking"]["rows"]], [("alt.CSV", 3)])
        text = "\n".join(BookingCaseText().lines(cases[early]))
        self.assertIn(f"finanz booking merge {early} {late}", text)
        self.assertIn(f"finanz booking confirm {early}", text)
        self.assertIn("alt.CSV", text)

    def test_no_case_without_findings(self):
        self.import_files(self.new)
        self.assertEqual(self.cases(), [])


class MergeTest(DecisionCase):
    def test_merge_moves_files_categories_and_links_to_the_survivor(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        mine, rule_a, rule_b = self.category("Versicherung"), self.category("Regel A"), self.category("Regel B")
        self.assign(early, mine)
        self.assign(early, rule_a, "rule")
        self.assign(late, rule_b, "rule")
        self.link("document_link", "akten/versicherung/police.pdf", early)
        self.link("document_link", "akten/versicherung/beide.pdf", early)
        self.link("document_link", "akten/versicherung/beide.pdf", late)
        self.link("contract_transaction", "versicherung/haftpflicht", early)
        outcome = self.resolver().merge(early, late)
        # the newer export ranks higher: its booking survives, the older one only fills gaps
        self.assertEqual((outcome.survivor, outcome.removed), (late, early))
        self.assertEqual(self.count("bank_transaction"), 4)
        self.assertIsNone(self.db.query_one("SELECT 1 FROM bank_transaction WHERE id = ?", (early,)))
        kept = self.db.query_one("SELECT * FROM bank_transaction WHERE id = ?", (late,))
        self.assertEqual((kept["booking_date"], kept["purpose"], kept["counterparty_name"]),
                         ("2026-03-11", "Versicherung", "Versicherer"))
        self.assertEqual(kept["dedup_key"], "v1:2026-03-11:-7700:1")
        self.assertEqual(sorted((r["original_name"], r["source_line"]) for r in self.resolver().repo.booking_rows(late)),
                         [("alt.CSV", 3), ("neu.CSV", 4)])
        self.assertEqual({(r[0], r[1]) for r in self.db.query(
            "SELECT category_id, assigned_by FROM transaction_category WHERE transaction_id = ?", (late,))},
            {(mine, "manual"), (rule_b, "rule")})
        self.assertEqual(sorted(r[0] for r in self.db.query(
            "SELECT document_path FROM document_link WHERE transaction_id = ?", (late,))),
            ["akten/versicherung/beide.pdf", "akten/versicherung/police.pdf"])
        self.assertEqual(self.db.query_one("SELECT akte_key FROM contract_transaction WHERE transaction_id = ?",
                                           (late,))[0], "versicherung/haftpflicht")
        self.assertEqual(len(outcome.notes), 2, outcome.notes)   # rule category dropped, link kept once
        self.assertEqual(self.db.integrity_problems(), [])
        self.assertEqual(self.cases(), [])
        self.assertEqual(self.status().unconfirmed, [])
        self.assertEqual([(d.kind, d.account) for d in self.decisions()], [("merge", "sparkasse/4711")])

    def test_merge_renumbers_the_slots_of_the_day_the_booking_left(self):
        old = write_export(self.files / "alt.CSV", [("20.03.26", "-6,00", "c", "C"), ("10.03.26", "-77,00", "Versicherung", "V"),
                                                    ("10.03.26", "-77,00", "Zahlung", "Z"), ("01.03.26", "-5,00", "a", "A")])
        new = write_export(self.files / "neu.CSV", [("25.03.26", "-8,00", "d", "D"), ("20.03.26", "-6,00", "c", "C"),
                                                    ("11.03.26", "-77,00", "Versicherung", "V"),
                                                    ("10.03.26", "-77,00", "Zahlung", "Z"), ("01.03.26", "-5,00", "a", "A")])
        self.import_files(old, new)
        slots = {r[0]: r[1] for r in self.db.query("SELECT purpose, dedup_key FROM bank_transaction "
                                                   "WHERE booking_date = '2026-03-10'")}
        self.assertEqual(slots, {"Versicherung": "v1:2026-03-10:-7700:1", "Zahlung": "v1:2026-03-10:-7700:2"})
        moved = self.db.query_one("SELECT id FROM bank_transaction WHERE booking_date = '2026-03-10' "
                                  "AND purpose = 'Versicherung'")["id"]
        self.resolver().merge(moved, self.booking_id("2026-03-11"))
        self.assertEqual([r[0] for r in self.db.query("SELECT dedup_key FROM bank_transaction WHERE amount_cents = -7700 "
                                                      "ORDER BY booking_date")],
                         ["v1:2026-03-10:-7700:1", "v1:2026-03-11:-7700:1"])
        self.service.import_file(new)   # known file: no change; a later file of the day still finds slot 1
        self.assertEqual(self.cases(), [])

    def refused(self, first, second, message):
        before = self.snapshot()
        with self.assertRaises(BookingDecisionError) as raised:
            self.resolver().merge(first, second)
        self.assertIn(message, str(raised.exception))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.decisions(), [])

    def test_a_file_listing_both_refuses(self):
        both = write_export(self.files / "beide.CSV", [("20.03.26", "-1,00", "z", "Z"), ("11.03.26", "-77,00", "x", "X"),
                                                       ("10.03.26", "-77,00", "y", "Y"), ("01.03.26", "-1,00", "a", "A")])
        self.import_files(both)
        self.refused(self.booking_id("2026-03-10"), self.booking_id("2026-03-11"), "stehen beide in beide.CSV")

    def test_another_amount_refuses(self):
        self.import_files(self.old, self.new)
        early, other = self.booking_id("2026-03-10"), self.booking_id("2026-03-20", -600)
        self.refused(early, other, "gleichem Betrag")
        with self.assertRaises(BookingDecisionError) as raised:
            BookingMerger(self.db).merge(early, other)
        self.assertIn("verschiedene Beträge", str(raised.exception))

    def test_contradicting_manual_categories_refuse(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        self.assign(early, self.category("Versicherung"))
        self.assign(late, self.category("Auto"))
        self.refused(early, late, "verschiedene manuelle Kategorien")

    def test_contradicting_link_flags_refuse(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        self.link("document_link", "akten/versicherung/police.pdf", early)
        self.link("document_link", "akten/versicherung/police.pdf", late, by="auto", rejected=1)
        self.refused(early, late, "verschieden verknüpft")

    def test_an_unknown_table_with_rows_of_the_booking_refuses(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        self.db.execute("CREATE TABLE zusatz (id INTEGER PRIMARY KEY, buchung INTEGER REFERENCES bank_transaction (id))")
        self.db.executemany("INSERT INTO zusatz (buchung) VALUES (?)", [(early,), (late,)])
        self.refused(early, late, "in zusatz")


class ConfirmTest(DecisionCase):
    def test_confirm_real_quiets_status_and_cases(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        self.assertEqual(self.resolver().confirm_real(early), ["neu.CSV"])
        self.assertEqual([c["booking"]["id"] for c in self.cases()], [late])
        self.assertEqual(self.resolver().confirm_real(late), ["alt.CSV"])
        self.assertEqual(self.status().unconfirmed, [])
        self.assertEqual(self.cases(), [])
        self.assertEqual(self.count("booking_acknowledgement"), 2)
        before = self.snapshot()
        with self.assertRaises(BookingDecisionError):
            self.resolver().confirm_real(early)   # nothing left to confirm
        self.assertEqual(self.snapshot(), before)

    def test_confirm_distinct_quiets_an_undecided_pair(self):
        first, second = self.two_statements()
        self.import_files(first, second)
        cases = self.cases()
        self.assertEqual([c["kind"] for c in cases], ["undecided"])
        a, b = cases[0]["booking"]["id"], cases[0]["candidates"][0]["id"]
        self.resolver().confirm_distinct(b, a)
        self.assertEqual(self.cases(), [])
        self.assertEqual(self.status().unconfirmed, [])
        self.assertEqual([d.kind for d in self.decisions()], ["distinct"])
        self.resolver().confirm_distinct(a, b)   # the same decision again is stored once
        self.assertEqual(len(self.decisions()), 1)

    def test_distinct_drops_the_merge_candidate(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        self.resolver().confirm_distinct(early, late)
        self.assertEqual([c["candidates"] for c in self.cases()], [[], []])

    def two_statements(self):
        first = self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Baecker Nord")],
                               ("31.12.2025", "100,00"), ("15.01.2026", "90,00"))
        second = self.statement("auszug2.txt", 2, [("15.01.2026", "-10,00", "Tankstelle Sued")],
                                ("15.01.2026", "90,00"), ("31.01.2026", "80,00"))
        return first, second


class RebuildTest(DecisionCase):
    """state.toml outlives the database: the import re-applies every decision"""

    def test_a_merge_holds_after_a_rebuild_in_every_order(self):
        self.import_files(self.old, self.new)
        self.resolver().merge(self.booking_id("2026-03-10"), self.booking_id("2026-03-11"))
        expected = self.bookings()
        for order in self.in_every_order([self.old, self.new]):
            self.assertEqual(self.bookings(), expected, order)
            self.assertEqual(self.count("transaction_source"), 7, order)
            self.assertEqual(self.cases(), [], order)

    def test_a_merge_waits_for_its_second_file(self):
        self.import_files(self.old, self.new)
        self.resolver().merge(self.booking_id("2026-03-10"), self.booking_id("2026-03-11"))
        for files in ([self.old], [self.new]):
            self.reset()
            self.import_files(*files)
            self.assertEqual(self.count("bank_transaction"), len(files[0].read_text("cp1252").splitlines()) - 1)
            result = DecisionApplier(self.db).apply(self.decisions())
            self.assertEqual((result.merged, result.dormant, result.problems), (0, 1, []))
        self.import_files(self.old)
        self.assertEqual(self.count("bank_transaction"), 4)

    def test_confirm_real_holds_after_a_rebuild_in_every_order(self):
        self.import_files(self.old, self.new)
        self.resolver().confirm_real(self.booking_id("2026-03-10"))
        self.resolver().confirm_real(self.booking_id("2026-03-11"))
        for order in self.in_every_order([self.old, self.new]):
            self.assertEqual(self.count("bank_transaction"), 5, order)
            self.assertEqual(self.status().unconfirmed, [], order)
            self.assertEqual(self.cases(), [], order)

    def test_confirm_distinct_holds_after_a_rebuild_in_every_order(self):
        first, second = ConfirmTest.two_statements(self)
        self.import_files(first, second)
        case = self.cases()[0]
        self.resolver().confirm_distinct(case["booking"]["id"], case["candidates"][0]["id"])
        for order in self.in_every_order([first, second]):
            self.assertEqual(self.count("booking_acknowledgement"), 1, order)
            self.assertEqual(self.cases(), [], order)

    def test_a_later_file_listing_the_old_day_brings_the_booking_back_as_a_case(self):
        """KNOWN LIMIT, pinned on purpose: a merge decision names the file rows it knew. Another file
        listing the payment under the old day (a second download, the PDF statement) finds no booking
        on that day once the merge happened and adds one - reported as a case, never silent. Imported
        before the merge applies, its row joins the merged booking."""
        late_copy = write_export(self.files / "alt2.CSV", OLD)
        late_copy.write_bytes(late_copy.read_bytes() + b"\n")   # other bytes, same rows
        self.import_files(self.old, self.new)
        self.resolver().merge(self.booking_id("2026-03-10"), self.booking_id("2026-03-11"))
        self.import_files(late_copy)
        self.assertEqual(self.count("bank_transaction"), 5)
        self.assertEqual(len({c["booking"]["id"] for c in self.cases()}), 2)
        self.reset()
        self.import_files(self.old, late_copy, self.new)
        self.assertEqual((self.count("bank_transaction"), self.cases()), (4, []))

    def test_a_merge_refused_at_import_is_reported_not_raised(self):
        self.import_files(self.old, self.new)
        early, late = self.booking_id("2026-03-10"), self.booking_id("2026-03-11")
        self.resolver().merge(early, late)
        self.reset()
        self.import_files(self.old)
        self.db.execute("CREATE TABLE zusatz (id INTEGER PRIMARY KEY, buchung INTEGER REFERENCES bank_transaction (id))")
        self.db.execute("INSERT INTO zusatz (buchung) SELECT id FROM bank_transaction WHERE amount_cents = -7700")
        result = self.service.import_file(self.new)
        self.assertTrue(any("nicht angewandt" in w for w in result.warnings), result.warnings)
        self.assertEqual(self.count("bank_transaction"), 5)


class DecisionValueTest(DecisionCase):
    def test_a_decision_needs_valid_rows(self):
        row = BookingDecision.row_key(SHA, 3)
        for bad in (dict(kind="merge", account="x", rows=(row,)),                    # no other side
                    dict(kind="real", account="x", rows=(row,)),                     # no files
                    dict(kind="merge", account="x", rows=("abc:1",), other_rows=(row,)),
                    dict(kind="kaputt", account="x", rows=(row,), other_rows=(row,))):
            with self.assertRaises(BookingDecisionError, msg=bad):
                BookingDecision(**bad)
        decision = BookingDecision("distinct", "x", (row,), other_rows=(BookingDecision.row_key(SHA, 4),))
        self.assertEqual(BookingDecision.from_dict(decision.to_dict()), decision)
        with self.assertRaises(BookingDecisionError):
            BookingDecision.from_dict({**decision.to_dict(), "extra": 1})


class BookingCliTest(CliCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.finanz("init")[0], 0)
        src = self.tmp / "quelle"
        src.mkdir()
        self.old, self.new = write_export(src / "alt.CSV", OLD), write_export(src / "neu.CSV", NEW)
        code, out, err = self.finanz("import", str(self.old), str(self.new))
        self.assertEqual(code, 0, err)

    def json_of(self, *argv):
        code, out, err = self.finanz(*argv, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_cases_and_confirm_as_json(self):
        cases = self.json_of("booking", "cases")
        self.assertEqual([c["kind"] for c in cases], ["unconfirmed", "unconfirmed"])
        early, late = (c["booking"]["id"] for c in cases)
        self.assertEqual(self.json_of("booking", "confirm", str(early)),
                         {"kind": "real", "transaction_id": early, "missing_in": ["neu.CSV"], "problems": []})
        code, out, err = self.finanz("booking", "confirm", str(late))
        self.assertEqual(code, 0, err)
        self.assertIn("gilt als echt", out)
        self.assertEqual(self.json_of("booking", "cases"), [])
        code, out, err = self.finanz("booking", "cases")
        self.assertIn("keine offenen Fälle", out)

    def test_merge_and_derive_as_json(self):
        code, out, err = self.finanz("booking", "cases")
        self.assertIn("finanz booking merge", out)
        early, late = (c["booking"]["id"] for c in self.json_of("booking", "cases"))
        merged = self.json_of("booking", "merge", str(early), str(late))
        self.assertEqual((merged["survivor"], merged["removed"], merged["problems"]), (late, early, []))
        derived = self.json_of("booking", "derive")
        self.assertEqual(derived["decisions"], {"merged": 0, "acknowledged": 0, "dormant": 0, "problems": []})
        self.assertEqual(derived["loan"]["instalments"], 0)
        code, out, err = self.finanz("booking", "derive")
        self.assertEqual(code, 0, err)
        self.assertIn("Darlehensraten: 0", out)

    def test_a_refused_merge_exits_with_the_reason(self):
        code, out, err = self.finanz("booking", "merge", "1", "999")
        self.assertNotEqual(code, 0)
        self.assertIn("Buchung 999 gibt es nicht", out + err)
