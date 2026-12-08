"""Account cards from the database (AccountCardSync), against an invented test database."""
import datetime
import unittest

from cards.card_case import NEW_IBAN, OLD_IBAN, OTHER_IBAN, CardCase
from papierkram.banking.repository import BankingRepository
from papierkram.cards.account_card_sync import AccountCardSync
from papierkram.db.database import Database
from papierkram.db.migration_runner import MigrationRunner


class AccountCardSyncTest(CardCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp / "finanz.db")
        self.addCleanup(self.db.close)
        MigrationRunner(self.db).migrate()
        self.giro_id = self.add_account("Sparkasse", "4711", "giro", "sparkasse/4711", bic="TESTDEFFXXX")
        self.note_iban(self.giro_id, OLD_IBAN, "2019-01-01", "2024-05-31")
        self.sync = AccountCardSync(self.store, BankingRepository(self.db))

    def add_account(self, bank, number, kind, key, bic=None, closed_on=None):
        return self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key, bic, closed_on) "
                               "VALUES (?, ?, ?, 'Erfunden', ?, ?, ?)",
                               (bank, number, kind, key, bic, closed_on)).lastrowid

    def note_iban(self, account_id, iban, first, last):
        BankingRepository(self.db).note_iban(account_id, iban, first, last)

    def statuses(self, items):
        return {i.card.key: i.status for i in items}

    def test_creates_then_unchanged_and_dry_run_writes_nothing(self):
        preview = self.sync.run(dry_run=True)
        self.assertEqual(self.statuses(preview), {"sparkasse_giro": "neu"})
        self.assertEqual(self.store.all(), [])
        self.sync.run()
        card = self.store.get("sparkasse_giro")
        self.assertEqual((card.get("iban"), card.get("kontonummer"), card.get("blz"), card.get("bic"),
                          card.get("art"), card.get("bank_kurz"), card.get("db_konto")),
                         (OLD_IBAN, "4711", "12345678", "TESTDEFFXXX", "giro", "Sparkasse", "sparkasse/4711"))
        self.assertEqual(self.statuses(self.sync.run()), {"sparkasse_giro": "unveraendert"})

    def test_iban_change_after_merger_keeps_manual_fields(self):
        self.sync.run()
        self.editor.update("sparkasse_giro", {"bank": "Sparkasse Erfundenland", "zweck": "Haushalt",
                                              "notiz": "Fusion 2024", "bic": "HANDDEFFXXX", "farbe": "rot"})
        self.note_iban(self.giro_id, NEW_IBAN, "2024-06-01", "2026-11-30")
        items = self.sync.run()
        self.assertEqual(items[0].status, "geaendert")
        self.assertEqual(sorted(items[0].changed), ["alte_iban", "blz", "gueltig_ab", "iban"])
        self.assertTrue(any("bic: die Karte sagt HANDDEFFXXX" in n for n in items[0].notes))
        card = self.store.get("sparkasse_giro")
        self.assertEqual((card.get("iban"), card.get("alte_iban"), card.get("blz")), (NEW_IBAN, [OLD_IBAN], "87654321"))
        self.assertEqual((card.get("bank"), card.get("zweck"), card.get("notiz"), card.get("bic"), card.get("farbe")),
                         ("Sparkasse Erfundenland", "Haushalt", "Fusion 2024", "HANDDEFFXXX", "rot"))

    def test_card_with_newer_iban_than_database_keeps_it(self):
        self.account("giro_haushalt", iban=NEW_IBAN, alte_iban=[OLD_IBAN])
        items = self.sync.run()
        self.assertEqual(items[0].card.key, "giro_haushalt", "found by the IBAN both know")
        card = self.store.get("giro_haushalt")
        self.assertEqual((card.get("iban"), card.get("alte_iban"), card.get("db_konto")),
                         (NEW_IBAN, [OLD_IBAN], "sparkasse/4711"))
        self.assertTrue(any("kennt sie noch nicht" in n for n in items[0].notes))

    def test_second_account_same_bank_and_kind_gets_number_and_kinds_map(self):
        self.sync.run()
        second = self.add_account("Sparkasse", "99887766", "giro", "sparkasse/99887766",
                                  closed_on="2025-12-31")
        self.note_iban(second, OTHER_IBAN, "2020-01-01", "2025-12-31")
        self.add_account("Consors Bank", "555", "loan", "consors_bank/555")
        self.sync.run()
        keys = {c.key: c for c in self.store.all()}
        self.assertEqual(sorted(keys), ["consors_bank_darlehen", "sparkasse_giro", "sparkasse_giro_99887766"])
        self.assertEqual(keys["sparkasse_giro_99887766"].get("geschlossen_am"), datetime.date(2025, 12, 31))
        self.assertNotIn("iban", keys["consors_bank_darlehen"].values)

    def test_clearing_account_becomes_verrechnung_and_old_sonst_cards_stay(self):
        clearing = self.add_account("Consors Bank", "777", "clearing", "consors_bank/777")
        self.note_iban(clearing, OTHER_IBAN, "2021-03-01", "2026-11-30")
        self.sync.run()
        card = self.store.get("consors_bank_verrechnung")
        self.assertEqual(card.get("art"), "verrechnung")

        self.editor.remove(card)
        self.account("consors_bank_sonst", art="sonst", db_konto="consors_bank/777")
        items = {i.card.key: i for i in self.sync.run()}
        self.assertEqual(self.store.get("consors_bank_sonst").get("art"), "sonst", "an older card stays valid")
        self.assertTrue(any("art=verrechnung" in n for n in items["consors_bank_sonst"].notes))

    def test_gueltig_ab_from_first_booking_of_the_current_iban(self):
        self.sync.run()
        self.assertEqual(self.store.get("sparkasse_giro").get("gueltig_ab"), datetime.date(2019, 1, 1))
        self.note_iban(self.giro_id, NEW_IBAN, "2024-06-01", "2026-11-30")
        self.sync.run()
        self.assertEqual(self.store.get("sparkasse_giro").get("gueltig_ab"), datetime.date(2024, 6, 1),
                         "the date taken from the former IBAN follows the new one")

        self.editor.update("sparkasse_giro", {"gueltig_ab": "15.05.2024"})
        self.assertEqual(self.statuses(self.sync.run()), {"sparkasse_giro": "unveraendert"})
        self.assertEqual(self.store.get("sparkasse_giro").get("gueltig_ab"), datetime.date(2024, 5, 15),
                         "a date Gunnar set stays")

    def test_orphan_cards_are_reported(self):
        self.account("weg", db_konto="sparkasse/1")
        self.assertEqual([c.key for c in self.sync.orphans()], ["weg"])


if __name__ == "__main__":
    unittest.main()
