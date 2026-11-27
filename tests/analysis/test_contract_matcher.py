"""ContractMatcher: per payee block the strongest identifier both sides have decides."""
import datetime as dt
import unittest

from finanzanalyse.analysis.analysis_error import AnalysisError
from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.contract_matcher import ContractMatcher
from finanzanalyse.analysis.counterparty import Counterparty
from finanzanalyse.contracts.akte_record import AkteRecord
from finanzanalyse.contracts.payee import Payee

CID_KFZ, CID_LEBEN = "DE11ZZZ00000000001", "DE22ZZZ00000000002"
IBAN_KFZ = "DE02100100100006820101"


def booking(name="Muster Versicherung AG", cid=None, iban=None, mandate=None, booking_id=1):
    return Booking(id=booking_id, account_id=1, account_kind="giro", booking_date=dt.date(2026, 1, 2),
                   amount_cents=-30000, counterparty_name=name, creditor_id=cid, counterparty_iban=iban,
                   mandate_reference=mandate)


class ContractMatcherTest(unittest.TestCase):
    def setUp(self):
        self.kfz = AkteRecord("versicherung/kfz", "Kfz", payees=(
            Payee(creditor_id=CID_KFZ, iban=IBAN_KFZ, name_pattern="muster versicherung"),))
        self.matcher = ContractMatcher([self.kfz])

    def test_creditor_id(self):
        self.assertEqual(self.matcher.match(booking(cid=CID_KFZ)), "versicherung/kfz")

    def test_same_name_stem_but_other_creditor_id_does_not_match(self):
        self.assertIsNone(self.matcher.match(booking(cid=CID_LEBEN)))

    def test_other_iban_without_creditor_id_does_not_match(self):
        self.assertIsNone(self.matcher.match(booking(iban="DE89370400440532013000")))

    def test_older_booking_without_creditor_id_matches_through_iban_or_name(self):
        self.assertEqual(self.matcher.match(booking(iban=IBAN_KFZ)), "versicherung/kfz")
        self.assertEqual(self.matcher.match(booking()), "versicherung/kfz")

    def test_name_in_the_resolved_counterparty(self):
        cp = Counterparty("via:paypal:muster versicherung", "Muster Versicherung", "intermediary")
        self.assertEqual(self.matcher.match(booking(name="PayPal Europe"), cp), "versicherung/kfz")
        self.assertIsNone(self.matcher.match(booking(name="PayPal Europe")))

    def test_old_booking_matches_through_the_creditor_id_of_its_counterparty(self):
        cp = Counterparty(f"cid:{CID_KFZ}", "Muster Versicherung", "creditor_id",
                          aliases=frozenset({f"cid:{CID_KFZ}", "name:muster versicherung"}))
        self.assertEqual(self.matcher.match(booking(name="MUSTER VERS."), cp), "versicherung/kfz")

    def test_old_booking_with_other_creditor_id_in_its_counterparty_does_not_match_by_name(self):
        cp = Counterparty(f"cid:{CID_LEBEN}", "Muster Versicherung Leben", "creditor_id",
                          aliases=frozenset({f"cid:{CID_LEBEN}", "name:muster versicherung leben"}))
        self.assertIsNone(self.matcher.match(booking(name="Muster Versicherung Leben"), cp))

    def test_other_iban_in_the_counterparty_does_not_match_by_name(self):
        cp = Counterparty("iban:DE89370400440532013000", "Muster Versicherung", "iban")
        self.assertIsNone(self.matcher.match(booking(), cp))

    def test_booking_without_any_id_matches_by_name(self):
        cp = Counterparty("name:muster versicherung", "Muster Versicherung", "name",
                          aliases=frozenset({"name:muster versicherung"}))
        self.assertEqual(self.matcher.match(booking(), cp), "versicherung/kfz")

    def test_name_alone_is_ambiguous_when_it_also_fits_a_payee_with_other_ids(self):
        other = Counterparty(f"cid:{CID_LEBEN}", "Muster Versicherung Leben", "creditor_id")
        old = Counterparty("name:muster versicherung", "Muster Versicherung", "name")
        matcher = ContractMatcher([self.kfz], [other, old])
        self.assertIsNone(matcher.match(booking(), old))
        self.assertEqual(matcher.match(booking(cid=CID_KFZ), old), "versicherung/kfz")

    def test_name_alone_decides_without_a_conflicting_counterparty(self):
        own = Counterparty(f"cid:{CID_KFZ}", "Muster Versicherung", "creditor_id")
        old = Counterparty("name:muster versicherung", "Muster Versicherung", "name")
        matcher = ContractMatcher([self.kfz], [own, old])
        self.assertEqual(matcher.match(booking(), old), "versicherung/kfz")

    def test_block_with_only_a_name_pattern_is_never_ambiguous(self):
        by_name = AkteRecord("abo/muster", "M", payees=(Payee(name_pattern="muster versicherung"),))
        other = Counterparty(f"cid:{CID_LEBEN}", "Muster Versicherung Leben", "creditor_id")
        matcher = ContractMatcher([by_name], [other])
        self.assertEqual(matcher.match(booking()), "abo/muster")

    def test_mandate_separates_two_contracts_of_one_creditor(self):
        a = AkteRecord("versicherung/a", "A", payees=(Payee(creditor_id=CID_KFZ, mandate_reference="M-1"),))
        b = AkteRecord("versicherung/b", "B", payees=(Payee(creditor_id=CID_KFZ, mandate_reference="M-2"),))
        matcher = ContractMatcher([a, b])
        self.assertEqual(matcher.match(booking(cid=CID_KFZ, mandate="M-2")), "versicherung/b")
        self.assertEqual(matcher.match(booking(cid=CID_KFZ, mandate="M-1")), "versicherung/a")

    def test_stronger_identifier_wins_over_a_name_match_of_another_akte(self):
        by_name = AkteRecord("versicherung/aaa", "A", payees=(Payee(name_pattern="muster"),))
        matcher = ContractMatcher([by_name, self.kfz])
        self.assertEqual(matcher.match(booking(cid=CID_KFZ)), "versicherung/kfz")

    def test_broken_pattern(self):
        with self.assertRaises(AnalysisError):
            ContractMatcher([AkteRecord("abo/x", "X", payees=(Payee(name_pattern="(kaputt"),))])

    def test_matches(self):
        entries = [(booking(cid=CID_KFZ, booking_id=1), None), (booking(cid=CID_LEBEN, booking_id=2), None)]
        self.assertEqual(self.matcher.matches(entries), {1: "versicherung/kfz"})


if __name__ == "__main__":
    unittest.main()
