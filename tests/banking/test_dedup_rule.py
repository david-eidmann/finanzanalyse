"""The dedup rule under attack (docs/banking.md, "Dedup-Regel"): when are two file rows the same
booking, when not, and what is reported instead of being merged or doubled silently."""
import itertools
import random
import sqlite3

from banking.bank_files import CAMT_HEADER, GIRO, LOAN, SHORT_HEADER, camt_row, short_row, write_sparkasse
from banking.fake_statement_importer import write_statement
from banking.import_case import ImportCase
from finanzanalyse.banking.parsed_booking import ParsedBooking
from finanzanalyse.banking.slot_order import SlotOrder
from finanzanalyse.banking.status_service import StatusService
from finanzanalyse.core.errors import FinanzError


class DedupCase(ImportCase):
    def groups(self):
        """{(day, cents): count} of the stored bookings"""
        return {(r[0], r[1]): r[2] for r in self.db.query(
            "SELECT booking_date, amount_cents, count(*) FROM bank_transaction GROUP BY 1, 2")}

    def purposes(self):
        return sorted(r[0] for r in self.db.query("SELECT purpose FROM bank_transaction"))

    def in_every_order(self, files):
        """imports the files in every order; yields the order after each complete run"""
        for order in itertools.permutations(files):
            self.reset()
            for path in order:
                self.service.import_file(path)
            yield [p.name for p in order]

    def statement(self, name, number, rows, opening=("31.12.2025", "100,00"), closing=("31.01.2026", "100,00")):
        return write_statement(self.files / name, GIRO, 2026, number, opening, closing,
                               [("1", day, amount, "Kartenzahlung", purpose, "") for day, amount, purpose in rows])

    def status(self):
        return StatusService(self.db).accounts()[0]

    def key_map(self):
        """{dedup_key: (purpose, {(file name, source line)})}: key, content and linked rows of every booking"""
        found = {}
        for r in self.db.query("SELECT t.dedup_key, t.purpose, f.original_name, s.source_line FROM bank_transaction t "
                               "JOIN transaction_source s ON s.transaction_id = t.id "
                               "JOIN import_file f ON f.id = s.import_file_id"):
            found.setdefault(r[0], (r[1], set()))[1].add((r[2], r[3]))
        return {key: (purpose, frozenset(rows)) for key, (purpose, rows) in found.items()}

    def export(self, name, rows, header=CAMT_HEADER, row=camt_row):
        return write_sparkasse(self.files / name, header, [row(day, amount, purpose=purpose) for day, amount, purpose in rows])


class StatementsTest(DedupCase):
    def test_two_statements_never_share_a_booking(self):
        """statement 1 ends in the middle of a booking day, statement 2 goes on with another payment
        of the same amount: two bookings, and the balances prove it"""
        first = self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Baecker Nord")],
                               ("31.12.2025", "100,00"), ("15.01.2026", "90,00"))
        second = self.statement("auszug2.txt", 2, [("15.01.2026", "-10,00", "Tankstelle Sued")],
                                ("15.01.2026", "90,00"), ("31.01.2026", "80,00"))
        for order in self.in_every_order([first, second]):
            self.assertEqual(self.groups(), {("2026-01-15", -1000): 2}, order)
            self.assertEqual(self.purposes(), ["Baecker Nord", "Tankstelle Sued"], order)

    def test_statements_add_up_and_an_export_confirms_them(self):
        first = self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Baecker Nord")])
        second = self.statement("auszug2.txt", 2, [("15.01.2026", "-10,00", "Tankstelle Sued")])
        export = write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER, [
            camt_row("20.01.26", "-1,00"), camt_row("15.01.26", "-10,00", purpose="Tankstelle Sued "),
            camt_row("15.01.26", "-10,00", purpose="Baecker Nord "), camt_row("02.01.26", "-2,00")])
        for order in self.in_every_order([first, second, export]):
            self.assertEqual(self.groups()[("2026-01-15", -1000)], 2, order)
            self.assertEqual(self.count("bank_transaction"), 4, order)
            linked = self.db.query("SELECT count(*) FROM transaction_source GROUP BY transaction_id ORDER BY 1")
            self.assertEqual([r[0] for r in linked], [1, 1, 2, 2], f"{order}: each statement row confirms one export row")
            self.assertEqual(self.status().unconfirmed, [], order)

    def test_the_same_statement_in_two_files_is_not_doubled(self):
        """a statement downloaded twice (other bytes, same number) lists the same bookings - also
        when a later statement continues the day and when the bookings look alike"""
        rows = [("15.01.2026", "-10,00", "Parkhaus"), ("15.01.2026", "-10,00", "Parkhaus")]
        first = self.statement("auszug1.txt", 1, rows)
        again = self.statement("auszug1_nochmal.txt", 1, rows + [("16.01.2026", "-3,00", "Kiosk")])
        second = self.statement("auszug2.txt", 2, [("15.01.2026", "-10,00", "Parkhaus")])
        for order in self.in_every_order([first, again, second]):
            self.assertEqual(self.groups(), {("2026-01-15", -1000): 3, ("2026-01-16", -300): 1}, order)

    def test_a_file_confirms_a_booking_with_one_row_only(self):
        self.service.import_file(self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Parkhaus")]))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO transaction_source (import_file_id, source_line, transaction_id, match_kind, raw) "
                            "SELECT import_file_id, 99, transaction_id, 'same_text', raw FROM transaction_source")


class ExportsTest(DedupCase):
    def test_one_export_shows_one_booking_the_other_both(self):
        one = self.export("eins.CSV", [("10.03.26", "-7,00", "Kino")])
        both = self.export("beide.CSV", [("12.03.26", "-1,00", "x"), ("10.03.26", "-7,00", "Kino"), ("10.03.26", "-7,00", "Imbiss")])
        for order in self.in_every_order([one, both]):
            self.assertEqual(self.groups()[("2026-03-10", -700)], 2, order)
            self.assertEqual(self.purposes(), ["Imbiss", "Kino", "x"], order)

    def test_count_is_the_rule_not_the_text(self):
        """KNOWN LIMIT, pinned on purpose: two exports that each show ONE row for a day and amount
        confirm one booking, however different the texts - exports of one account are complete for
        the days they cover, and the bank rewords texts between exports. Two partial files (a
        text-filtered export) with different payments would be merged; a complete export of that
        day brings the second booking back."""
        kino = self.export("a.CSV", [("10.03.26", "-7,00", "Kino")])
        imbiss = self.export("b.CSV", [("11.03.26", "-1,00", "x"), ("10.03.26", "-7,00", "Imbiss")])
        for order in self.in_every_order([kino, imbiss]):
            self.assertEqual(self.groups()[("2026-03-10", -700)], 1, order)
            self.assertEqual(self.purposes(), ["Imbiss", "x"], f"{order}: the newer export carries the fields")
        both = self.export("c.CSV", [("12.03.26", "-1,00", "y"), ("10.03.26", "-7,00", "Kino"), ("10.03.26", "-7,00", "Imbiss")])
        self.service.import_file(both)
        self.assertEqual(self.groups()[("2026-03-10", -700)], 2)

    def test_a_redated_booking_is_reported_not_hidden(self):
        """the newer export shows the booking one day later: both stay (nothing is ever deleted),
        and import and status say so instead of counting the payment twice in silence"""
        old = self.export("alt.CSV", [("20.03.26", "-6,00", "c"), ("10.03.26", "-77,00", "Versicherung"), ("01.03.26", "-5,00", "a")])
        new = self.export("neu.CSV", [("25.03.26", "-8,00", "d"), ("20.03.26", "-6,00", "c"),
                                      ("11.03.26", "-77,00", "Versicherung"), ("01.03.26", "-5,00", "a")])
        for order in self.in_every_order([old, new]):
            self.assertEqual((self.groups()[("2026-03-10", -7700)], self.groups()[("2026-03-11", -7700)]), (1, 1), order)
            status = self.status()
            self.assertEqual([(u["booking_date"], u["amount_cents"], u["missing_in"]) for u in status.unconfirmed],
                             [("2026-03-10", -7700, ["neu.CSV"]), ("2026-03-11", -7700, ["alt.CSV"])], order)
            self.assertTrue(status.has_findings)
            text = "\n".join(status.lines())
            self.assertIn("ACHTUNG: 2 Buchung(en) fehlen in einem Export, der ihren Tag abdeckt", text)
            self.assertIn("10.03.2026 -77,00 €", text)
        self.reset()
        self.service.import_file(old)
        result = self.service.import_file(new)
        self.assertEqual(result.unconfirmed, 2)
        self.assertTrue(any("fehlen in einem Export" in w for w in result.warnings))

    def test_a_booking_missing_in_the_newer_export_stays_and_is_reported(self):
        old = self.export("alt.CSV", [("20.03.26", "-6,00", "c"), ("10.03.26", "-9,00", "Storniert"), ("01.03.26", "-5,00", "a")])
        new = self.export("neu.CSV", [("25.03.26", "-8,00", "d"), ("20.03.26", "-6,00", "c"), ("01.03.26", "-5,00", "a")])
        for order in self.in_every_order([old, new]):
            self.assertEqual(self.count("bank_transaction"), 4, order)
            self.assertEqual([(u["booking_date"], u["missing_in"]) for u in self.status().unconfirmed],
                             [("2026-03-10", ["neu.CSV"])], order)

    def test_the_edge_days_of_an_export_prove_nothing(self):
        """on the export day more bookings follow later, and the first day may be cut: a booking
        of those days missing in the file is normal and not reported"""
        early = self.export("frueh.CSV", [("20.03.26", "-6,00", "morgens"), ("10.03.26", "-5,00", "a")])
        late = self.export("spaet.CSV", [("25.03.26", "-8,00", "d"), ("20.03.26", "-6,00", "morgens"),
                                         ("20.03.26", "-4,00", "abends"), ("10.03.26", "-5,00", "a"), ("10.03.26", "-3,00", "b")])
        for order in self.in_every_order([early, late]):
            self.assertEqual(self.count("bank_transaction"), 5, order)
            self.assertEqual(self.status().unconfirmed, [], order)

    def test_a_filtered_export_denies_only_its_own_side(self):
        """a debits-only export covering a day says nothing about credits and zero rows, but a
        debit it does not list is reported"""
        debits = self.export("soll.CSV", [(f"{d:02d}.03.26", "-1,00", f"Tag {d}") for d in range(1, 21)], SHORT_HEADER, short_row)
        full = self.export("alles.CSV", [(f"{d:02d}.03.26", "-1,00", f"Tag {d}") for d in range(20, 8, -1)] + [
            ("10.03.26", "250,00", "Gehalt"), ("10.03.26", "0,00", "Entgeltinformation"),
            ("10.03.26", "-2,50", "fehlt im Soll-Export")])
        for order in self.in_every_order([debits, full]):
            self.assertEqual(self.count("bank_transaction"), 23, order)
            self.assertEqual([(u["booking_date"], u["amount_cents"], u["missing_in"]) for u in self.status().unconfirmed],
                             [("2026-03-10", -250, ["soll.CSV"])], order)

    def test_three_kinds_of_sources_disagree_on_the_count(self):
        """CSV-CAMT shows two, the debits-only short export two, the statement three (its reader
        doubled a block): three bookings are kept, the one no export knows is reported"""
        camt = self.export("camt.CSV", [("20.01.26", "-1,00", "z"), ("15.01.26", "-10,00", "Baecker"),
                                        ("15.01.26", "-10,00", "Metzger"), ("02.01.26", "-1,00", "a")])
        short = self.export("kurz.CSV", [("20.01.26", "-1,00", "z"), ("15.01.26", "-10,00", "Baecker"),
                                         ("15.01.26", "-10,00", "Metzger"), ("02.01.26", "-1,00", "a")], SHORT_HEADER, short_row)
        statement = self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Baecker"), ("15.01.2026", "-10,00", "Metzger"),
                                                      ("15.01.2026", "-10,00", "Metzger")])
        for order in self.in_every_order([camt, short, statement]):
            self.assertEqual(self.groups()[("2026-01-15", -1000)], 3, order)
            unconfirmed = self.status().unconfirmed
            self.assertEqual([(u["booking_date"], sorted(u["missing_in"])) for u in unconfirmed],
                             [("2026-01-15", ["camt.CSV", "kurz.CSV"])], order)

    def test_reversal_and_zero_rows(self):
        """a payment and its reversal (same day, opposite sign) are two bookings; several 0,00 rows
        of one day stay apart; overlapping exports do not double any of them"""
        rows = [("12.03.26", "-1,00", "x"), ("10.03.26", "-45,00", "Lastschrift Verein"),
                ("10.03.26", "45,00", "Storno Lastschrift Verein"), ("10.03.26", "0,00", "Entgeltinformation Konto"),
                ("10.03.26", "0,00", "Entgeltinformation Karte"), ("05.03.26", "-1,00", "w")]
        first = self.export("a.CSV", rows)
        second = self.export("b.CSV", [("14.03.26", "-2,00", "v")] + rows)
        for order in self.in_every_order([first, second]):
            groups = self.groups()
            self.assertEqual((groups[("2026-03-10", -4500)], groups[("2026-03-10", 4500)], groups[("2026-03-10", 0)]),
                             (1, 1, 2), order)
            self.assertEqual(self.db.query_one("SELECT sum(amount_cents) FROM bank_transaction WHERE booking_date = '2026-03-10'")[0], 0)
            self.assertEqual(self.count("bank_transaction"), 7, order)
            self.assertEqual(self.status().unconfirmed, [], order)


class OrderIndependenceTest(DedupCase):
    def test_counts_and_sums_never_depend_on_the_order(self):
        """per (day, amount): bookings = max(most rows of any export, sum over the statements) -
        checked on random groups in every import order"""
        rng = random.Random(20261127)
        for scenario in range(8):
            for path in self.files.iterdir():
                path.unlink()
            days = ["10.02.2026", "11.02.2026"]
            amounts = ["-5,00", "-7,50", "20,00"]
            files, exports, statements = [], [], []
            for n in range(rng.randint(1, 2)):
                counts = {(d, a): rng.randint(0, 3) for d in days for a in amounts}
                rows = [camt_row("01.03.26", "-0,01", purpose=f"Rand {n}")]
                payments = [camt_row(d[:6] + d[8:], a, purpose=f"Zahlung {i}") for (d, a), k in counts.items() for i in range(k)]
                rows += payments[::-1] if n % 2 else payments   # the second export lists a day in the other order
                rows.append(camt_row("01.02.26", "-0,01", purpose=f"Rand {n}"))
                files.append(write_sparkasse(self.files / f"export{n}.CSV", CAMT_HEADER, rows))
                exports.append(counts)
            for n in range(1, rng.randint(1, 2) + 1):
                counts = {(d, a): rng.randint(0, 2) for d in days for a in amounts}
                rows = [(d, a, f"Zahlung {rng.randint(0, 3)}") for (d, a), k in counts.items() for _ in range(k)]
                files.append(self.statement(f"auszug{n}.txt", n, rows))
                statements.append(counts)
            expected = {}
            for d in days:
                for a in amounts:
                    count = max(max(c[(d, a)] for c in exports), sum(c[(d, a)] for c in statements))
                    if count:
                        cents = round(float(a.replace(",", ".")) * 100)
                        expected[(f"{d[6:]}-{d[3:5]}-{d[:2]}", cents)] = count
            keys_by_content = {}   # the same bookings (content) must have the same keys in every order
            for order in self.in_every_order(files):
                found = {k: v for k, v in self.groups().items() if k[1] != -1}
                self.assertEqual(found, expected, f"scenario {scenario}, order {order}")
                content = tuple(row[:-1] for row in self.bookings())
                keys = sorted(tuple(r) for r in self.db.query("SELECT dedup_key, purpose FROM bank_transaction"))
                self.assertEqual(keys_by_content.setdefault(content, keys), keys, f"scenario {scenario}, order {order}")

    def test_fields_of_the_best_export_win_in_every_order(self):
        """three complete exports word the two bookings of a day differently. In every order the
        bookings carry the texts of the newest export. KNOWN LIMIT: a field only an older export
        has (here the reference) is added to the booking that export's row was paired with, and
        with three wordings that pairing can depend on the order - so the reference is compared
        as a set only, not per booking."""
        wordings = (("neu.CSV", "20.01.26", "RG A NR", "A B RATE", ""), ("mitte.CSV", "15.01.26", "KD A", "1 B WOHNUNG", ""),
                    ("alt.CSV", "12.01.26", "NR NOV", "GARAGE A", "REF"))
        files = [write_sparkasse(self.files / name, CAMT_HEADER, [
            camt_row(last, "-1,00", purpose="Rand"),
            camt_row("10.01.26", "-50,00", purpose=x, e2e=ref and ref + "-X"),
            camt_row("10.01.26", "-50,00", purpose=y, e2e=ref and ref + "-Y")]) for name, last, x, y, ref in wordings]
        for order in self.in_every_order(files):
            rows = self.db.query("SELECT purpose, end_to_end_reference FROM bank_transaction WHERE amount_cents = -5000")
            self.assertEqual(sorted(r[0] for r in rows), ["A B RATE", "RG A NR"], order)
            self.assertEqual(sorted(r[1] for r in rows), ["REF-X", "REF-Y"], order)

    def test_loan_figures_follow_the_booking_content_in_every_order(self):
        """two exports state different figures for one installment (the bank rewrote the purpose):
        the figures of the export whose text the booking carries are stored, whatever came first;
        the interest is the debit of the same day (the newer file's debit lies on another day)"""
        def loan_file(name, last_day, figures):
            return write_sparkasse(self.files / name, CAMT_HEADER, [
                camt_row(last_day, "-20,00", text="DARLEHENSZINSEN", purpose="Darlehenszins", account=LOAN, iban="0000926903"),
                camt_row("30.09.26", "1000,00", text="GUTSCHRIFT", account=LOAN, iban=GIRO,
                         purpose=f"ReNr. 1 Darl.-Leistung 990011 Für 01.09.2026 - 30.09.2026 {figures}")])
        files = [loan_file("alt.CSV", "30.09.26", "Tilgung 980,00"), loan_file("neu.CSV", "30.10.26", "Tilgung 975,00")]
        for order in self.in_every_order(files):
            self.assertEqual([tuple(r) for r in self.db.query(
                "SELECT principal_cents, interest_cents, principal_source, interest_source FROM loan_payment")],
                [(97500, 2000, "text", "interest_booking")], order)


class SlotTest(DedupCase):
    """dedup_key slot n inside a group: canonical (SlotOrder), never the order of arrival"""
    DAY = "v1:2026-01-15:-1000:"

    def maps_in_every_order(self, files):
        first = None
        for order in self.in_every_order(files):
            found = self.key_map()
            first = first or found
            self.assertEqual(found, first, f"{order}: the keys depend on the order")
        return first

    def statement_and_export(self):
        statement = self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Baecker Nord"),
                                                      ("15.01.2026", "-10,00", "Tankstelle Sued")])
        export = self.export("alt.CSV", [("15.01.26", "-10,00", "Tankstelle Sued "), ("15.01.26", "-10,00", "Baecker Nord "),
                                         ("02.01.26", "-2,00", "a")])
        return statement, export

    def test_slots_do_not_depend_on_the_order_of_statement_and_export(self):
        """the statement and the export list the two bookings in opposite order"""
        found = self.maps_in_every_order(list(self.statement_and_export()))
        self.assertEqual(found[self.DAY + "1"], ("Baecker Nord", {("auszug1.txt", 1), ("alt.CSV", 3)}))
        self.assertEqual(found[self.DAY + "2"], ("Tankstelle Sued", {("auszug1.txt", 2), ("alt.CSV", 2)}))

    def test_a_later_booking_renumbers_the_group_and_references_follow(self):
        """a newer export adds a third booking to the group: in every position of the import order
        the keys are the same; the group is renumbered, a category keeps its booking (by id)"""
        statement, export = self.statement_and_export()
        newer = self.export("neu.CSV", [("20.01.26", "-1,00", "z"), ("15.01.26", "-10,00", "Baecker Nord "),
                                        ("15.01.26", "-10,00", "Apotheke West "), ("15.01.26", "-10,00", "Tankstelle Sued "),
                                        ("02.01.26", "-2,00", "a")])
        three = self.maps_in_every_order([statement, export, newer])
        self.assertEqual({k: v[0] for k, v in three.items() if k.startswith(self.DAY)},
                         {self.DAY + "1": "Apotheke West", self.DAY + "2": "Baecker Nord", self.DAY + "3": "Tankstelle Sued"})
        self.reset()
        self.service.import_file(statement)
        self.service.import_file(export)
        two = self.key_map()
        self.assertEqual(two[self.DAY + "2"][0], "Tankstelle Sued")
        tx = self.db.query_one("SELECT id FROM bank_transaction WHERE dedup_key = ?", (self.DAY + "2",))[0]
        cat = self.db.execute("INSERT INTO category (name, kind) VALUES ('Auto', 'expense')").lastrowid
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, assigned_by) "
                        "VALUES (?, ?, 'manual')", (tx, cat))
        self.service.import_file(newer)
        self.assertEqual(self.key_map(), three, "a later file gives what every other order gives")
        moved = {k for k in two if k.startswith(self.DAY) and two[k][0] != three[k][0]}
        self.assertEqual(moved, {self.DAY + "1", self.DAY + "2"}, "Baecker 1 -> 2, Tankstelle 2 -> 3")
        row = self.db.query_one("SELECT t.purpose, t.dedup_key FROM transaction_category c "
                                "JOIN bank_transaction t ON t.id = c.transaction_id")
        self.assertEqual(tuple(row), ("Tankstelle Sued", self.DAY + "3"), "the category stays with its booking")

    def test_identical_bookings_are_told_apart_by_their_file_rows(self):
        statement = self.statement("auszug1.txt", 1, [("15.01.2026", "-10,00", "Parkhaus"), ("15.01.2026", "-10,00", "Parkhaus")])
        export = self.export("alt.CSV", [("15.01.26", "-10,00", "Parkhaus "), ("15.01.26", "-10,00", "Parkhaus "),
                                         ("02.01.26", "-2,00", "a")])
        found = self.maps_in_every_order([statement, export])
        rows = [found[self.DAY + n] for n in "12"]
        self.assertEqual([purpose for purpose, _ in rows], ["Parkhaus", "Parkhaus"])
        self.assertEqual(sorted(len(linked) for _, linked in rows), [2, 2], "one statement row and one export row each")

    def test_two_bookings_without_any_difference_are_refused(self):
        content = {name: None for name in ParsedBooking.CONTENT_FIELDS}
        same = [dict(content, id=i, booking_date="2026-01-15", amount_cents=-1000, purpose="Bar") for i in (1, 2)]
        with self.assertRaisesRegex(FinanzError, "Buchungen 1 und 2"):
            SlotOrder().order(same, {})
        self.assertEqual([b["id"] for b in SlotOrder().order(same, {2: [("a" * 64, 1)], 1: [("b" * 64, 1)]})], [2, 1])

    def test_a_broken_group_is_refused_not_repaired(self):
        statement, export = self.statement_and_export()
        self.service.import_file(statement)
        self.db.execute("UPDATE bank_transaction SET dedup_key = ? WHERE dedup_key = ?", (self.DAY + "5", self.DAY + "2"))
        with self.assertRaisesRegex(RuntimeError, "erwartet 1..2"):
            self.service.import_file(export)
