import datetime as dt
import unittest

from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.categorizer import Categorizer
from finanzanalyse.analysis.category import Category
from finanzanalyse.analysis.counterparty import Counterparty
from finanzanalyse.analysis.rule import Rule
from finanzanalyse.analysis.rule_set import RuleSet

FOOD = Category("Lebensmittel", "expense", "lebensmittel")
BAKERY = Category("Lebensmittel/Bäcker", "expense", "lebensmittel")
UNCLEAR = Category("Unklar", "neutral", "unklar")


def booking(**kw) -> Booking:
    values = dict(id=1, account_id=1, account_kind="giro", booking_date=dt.date(2026, 3, 2), amount_cents=-1250,
                  booking_text="KARTENZAHLUNG", purpose="Einkauf Filiale 12", counterparty_name="BACKSTUBE MUSTER")
    values.update(kw)
    return Booking(**values)


def party(name="Backstube Muster", via=None, resolved=True) -> Counterparty:
    return Counterparty(key="name:x", name=name, basis="name", via=via, resolved=resolved)


def rule(name="R", category=FOOD, position=1, **conditions) -> Rule:
    return Rule(name=name, category=category, position=position, **conditions)


class RuleConditionTest(unittest.TestCase):
    def check(self, condition: dict, hit: Booking, miss: Booking, cp=None, cp_miss=None):
        r = rule(**condition)
        self.assertTrue(r.matches(hit, cp or party()), f"{condition} should match")
        self.assertFalse(r.matches(miss, cp_miss or cp or party()), f"{condition} should not match")
        self.assertTrue(r.conditions())

    def test_counterparty_on_resolved_and_raw_name(self):
        r = rule(counterparty_pattern="backstube")
        self.assertTrue(r.matches(booking(counterparty_name=""), party("Backstube Muster")))
        self.assertTrue(r.matches(booking(), party("Muster GmbH")), "raw name")
        self.assertFalse(r.matches(booking(counterparty_name="Muster"), party("Muster GmbH")))

    def test_via(self):
        self.check({"via_pattern": "paypal"}, booking(), booking(),
                   cp=party(via="PayPal"), cp_miss=party(via="Klarna"))
        self.assertFalse(rule(via_pattern="paypal").matches(booking(), party(via=None)))

    def test_purpose_and_booking_text(self):
        self.check({"purpose_pattern": r"filiale\s*\d+"}, booking(), booking(purpose="Rechnung"))
        self.check({"booking_text_pattern": "^karten"}, booking(), booking(booking_text="LASTSCHRIFT"))

    def test_exact_fields(self):
        self.check({"creditor_id": "DE98ZZZ0999"}, booking(creditor_id="DE98ZZZ0999"), booking(creditor_id=None))
        self.check({"counterparty_iban": "DE02120300000000202051"},
                   booking(counterparty_iban="DE02120300000000202051"), booking(counterparty_iban="DE00"))
        self.check({"mandate_reference": "M-1"}, booking(mandate_reference="M-1"), booking(mandate_reference="M-10"))

    def test_direction(self):
        self.check({"direction": "debit", "purpose_pattern": "."}, booking(), booking(amount_cents=500))
        self.check({"direction": "credit", "purpose_pattern": "."}, booking(amount_cents=500), booking())

    def test_account_kinds(self):
        self.check({"account_kind": "loan"}, booking(account_kind="loan"), booking())
        own_loan = booking(transfer_account_id=7, transfer_account_kind="loan")
        own_clearing = booking(transfer_account_id=8, transfer_account_kind="clearing")
        self.check({"own_account_kind": "loan"}, own_loan, own_clearing)
        self.check({"own_account_kind": Rule.ANY}, own_clearing, booking())

    def test_amount_bounds(self):
        self.check({"amount_min_cents": -2000, "amount_max_cents": -1000}, booking(), booking(amount_cents=-2500))
        self.assertFalse(rule(amount_min_cents=-2000, amount_max_cents=-1000).matches(booking(amount_cents=-500),
                                                                                     party()))

    def test_all_conditions_must_match(self):
        r = rule(counterparty_pattern="backstube", purpose_pattern="nichts")
        self.assertFalse(r.matches(booking(), party()))

    def test_rule_without_condition_is_refused(self):
        with self.assertRaises(ValueError):
            rule()


class CategorizerTest(unittest.TestCase):
    def setUp(self):
        self.rules = RuleSet([FOOD, BAKERY, UNCLEAR], [
            rule("Bäcker", BAKERY, 1, counterparty_pattern="backstube"),
            rule("Markt", FOOD, 2, counterparty_pattern="markt|backstube"),
            rule("Karte", FOOD, 3, booking_text_pattern="karte"),
        ])
        self.cat = Categorizer(self.rules)

    def test_first_matching_rule_wins(self):
        self.assertEqual(self.cat.match(booking(), party()).name, "Bäcker")
        self.assertEqual(self.cat.match(booking(counterparty_name="Frischmarkt"), party("Frischmarkt")).name, "Markt")
        self.assertIsNone(self.cat.match(booking(counterparty_name="X", booking_text="LASTSCHRIFT"), party("X")))

    def test_explain_names_winner_conditions_and_later_matches(self):
        lines = self.cat.explain(booking(), party())
        self.assertIn("Regel Nr. 1 'Bäcker' -> Kategorie 'Lebensmittel/Bäcker'", lines[0])
        self.assertIn("Gegenpartei passt auf /backstube/", lines[1])
        self.assertIn("'Markt'", lines[-1])
        self.assertIn("'Karte'", lines[-1])

    def test_explain_without_match(self):
        lines = self.cat.explain(booking(counterparty_name="X", booking_text="LASTSCHRIFT"), party("X"))
        self.assertEqual(lines, ["Keine Regel passt -> Kategorie 'Unklar'."])
