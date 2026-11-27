"""UnlinkedPaymentProvider: recurring fixed costs without an Akte, Akten without matching bookings."""
import datetime as dt

from analysis.category_fixture import CategoryFixture
from finanzanalyse.analysis.categorize_service import CategorizeService
from finanzanalyse.analysis.unlinked_payment_provider import UnlinkedPaymentProvider
from finanzanalyse.contracts.akte_record import AkteRecord
from finanzanalyse.contracts.missing_context import MissingContext
from finanzanalyse.contracts.missing_provider_discovery import MissingProviderDiscovery
from finanzanalyse.contracts.payee import Payee
from support.scratch_dirs import TempDirTestCase

TODAY = dt.date(2026, 4, 10)
KFZ = AkteRecord("versicherung/kfz_muster", "Kfz Muster", payees=(Payee(name_pattern="musterversicherung"),))
ELSEWHERE = AkteRecord("versicherung/haftpflicht", "Haftpflicht", payees=(Payee(name_pattern="nirgendwo"),))


class UnlinkedPaymentProviderTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.f = CategoryFixture(self.tmp)
        self.addCleanup(self.f.db.close)
        for i in range(15):
            year, month = divmod(2025 * 12 + i, 12)
            self.f.booking(-30000, "Musterversicherung AG", day=f"{year}-{month + 1:02d}-03")
            self.f.booking(-450, "Backstube Muster", day=f"{year}-{month + 1:02d}-05")
        CategorizeService(self.f.db, self.f.root).run()

    def items(self, *akten):
        return UnlinkedPaymentProvider().items(MissingContext(self.f.db, TODAY, akten))

    def test_payment_without_akte_and_akte_without_payments(self):
        items = sorted(self.items(ELSEWHERE), key=lambda i: i.sort_key())
        self.assertEqual(len(items), 2, [i.what for i in items])
        unlinked, lonely = items
        self.assertIsNone(unlinked.akte_key)
        self.assertEqual(unlinked.priority, 85)
        self.assertIn("3.600,00 €/Jahr an Musterversicherung AG ohne Akte", unlinked.what)
        self.assertIn("finanz akten new versicherung/musterversicherung_ag", unlinked.where)
        self.assertEqual((lonely.akte_key, lonely.priority), ("versicherung/haftpflicht", 58))

    def test_linked_payment_and_matching_akte_give_nothing(self):
        self.assertEqual(self.items(KFZ), [])

    def test_cancelled_akte_without_payments_is_fine(self):
        cancelled = AkteRecord("versicherung/alt", "Alt", status="cancelled", payees=(Payee(name_pattern="x"),))
        self.assertEqual([i.akte_key for i in self.items(KFZ, cancelled)], [])

    def test_loan_instalment_names_the_loan_account(self):
        for i in range(15):
            year, month = divmod(2025 * 12 + i, 12)
            self.f.booking(-80000, "", transfer_to=self.f.loan, day=f"{year}-{month + 1:02d}-28")
        CategorizeService(self.f.db, self.f.root).run()
        loan = [i for i in self.items(KFZ) if "Konto 1002" in i.what]
        self.assertEqual(len(loan), 1, [i.what for i in self.items(KFZ)])
        self.assertIn("finanz akten new bank/konto_1002", loan[0].where)

    def test_registered_for_the_fehlliste(self):
        self.assertIn("UnlinkedPaymentProvider", [type(p).__name__ for p in MissingProviderDiscovery().providers()])
