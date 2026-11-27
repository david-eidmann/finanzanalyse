"""Every detector of the findings with a positive and a negative case, on invented runs (RunFactory:
giro data 2023-01-01 .. 2026-10-31, today 2026-11-27)."""
import datetime as dt
import unittest

from analysis.run_factory import RunFactory
from finanzanalyse.analysis.abo_detector import AboDetector
from finanzanalyse.analysis.ausgeblieben_detector import AusgebliebenDetector
from finanzanalyse.analysis.bankgebuehr_detector import BankgebuehrDetector
from finanzanalyse.analysis.bargeld_detector import BargeldDetector
from finanzanalyse.analysis.beendet_detector import BeendetDetector
from finanzanalyse.analysis.darlehen_detector import DarlehenDetector
from finanzanalyse.analysis.doppelzahlung_detector import DoppelzahlungDetector
from finanzanalyse.analysis.einmalzahlung_detector import EinmalzahlungDetector
from finanzanalyse.analysis.geschaeftlich_detector import GeschaeftlichDetector
from finanzanalyse.analysis.inkasso_detector import InkassoDetector
from finanzanalyse.analysis.kuendigungsfrist_detector import KuendigungsfristDetector
from finanzanalyse.analysis.neu_detector import NeuDetector
from finanzanalyse.analysis.preiserhoehung_detector import PreiserhoehungDetector
from finanzanalyse.analysis.sollzins_detector import SollzinsDetector
from finanzanalyse.analysis.trend_detector import TrendDetector
from finanzanalyse.analysis.unklar_detector import UnklarDetector
from finanzanalyse.analysis.versicherung_doppelt_detector import VersicherungDoppeltDetector
from finanzanalyse.contracts.akte_record import AkteRecord
from finanzanalyse.contracts.contract_term import ContractTerm
from finanzanalyse.contracts.dated_note import DatedNote
from finanzanalyse.contracts.period import Period
from finanzanalyse.contracts.premium import Premium

D = dt.date


class DetectorCase(unittest.TestCase):
    def setUp(self):
        self.f = RunFactory()

    def found(self, detector, akten=()):
        return detector(self.f.build(), akten).findings()

    def one(self, detector, akten=()):
        findings = self.found(detector, akten)
        self.assertEqual(len(findings), 1, [f.title for f in findings])
        return findings[0]


class AboTest(DetectorCase):
    def test_running_subscription(self):
        self.f.periodic("Streamfix", D(2024, 1, 5), 34, -999, "Abo/Streaming")
        f = self.one(AboDetector)
        self.assertEqual(f.annual_effect_cents, 11988)
        self.assertEqual(f.title, "Streamfix: 9,99 € monatlich seit 01/2024 (119,88 € pro Jahr)")
        self.assertIn("34 Abbuchungen, zuletzt 05.10.2026; Preis seit Beginn unverändert.", f.detail)
        self.assertTrue(f.action.startswith("Nutzt du Streamfix noch?"))
        self.assertEqual(len(f.booking_ids), 34)

    def test_subscription_with_a_pause_counts_from_its_first_start(self):
        self.f.periodic("Hörbuchfix", D(2023, 2, 5), 14, -995, "Abo/Streaming")      # until 03/2024
        self.f.periodic("Hörbuchfix", D(2024, 9, 5), 26, -995, "Abo/Streaming")
        f = self.one(AboDetector)
        self.assertIn("seit 02/2023", f.title)
        self.assertIn("40 Abbuchungen (1 Pause)", f.detail)

    def test_ended_subscription_and_other_category_are_not_reported(self):
        self.f.periodic("Altabo", D(2023, 1, 5), 12, -500, "Abo/Streaming")
        self.f.periodic("Stromwerk", D(2024, 1, 5), 34, -9000, "Strom")
        self.assertEqual(self.found(AboDetector), [])


class VersicherungDoppeltTest(DetectorCase):
    def test_two_insurers_same_kind(self):
        self.f.periodic("Haftpflicht Eins", D(2024, 1, 3), 34, -600, "Versicherung/Haftpflicht")
        self.f.periodic("Haftpflicht Zwei", D(2024, 2, 9), 33, -800, "Versicherung/Haftpflicht")
        f = self.one(VersicherungDoppeltDetector)
        self.assertEqual(f.annual_effect_cents, 7200)
        self.assertEqual(f.key, "versicherung_doppelt:haftpflicht")

    def test_different_kinds(self):
        self.f.periodic("Haftpflicht Eins", D(2024, 1, 3), 34, -600, "Versicherung/Haftpflicht")
        self.f.periodic("Hausrat Zwei", D(2024, 2, 9), 33, -800, "Versicherung/Hausrat")
        self.assertEqual(self.found(VersicherungDoppeltDetector), [])


class PreiserhoehungTest(DetectorCase):
    def test_recent_step_on_fixed_cost(self):
        self.f.periodic("Netzfix", D(2024, 1, 7), 34, [-3000] * 26 + [-3900] * 8, "Mobilfunk")
        f = self.one(PreiserhoehungDetector)
        self.assertEqual(f.annual_effect_cents, 900 * 12)
        self.assertIn("+30 %", f.title)
        self.assertEqual(f.key[:len("preiserhoehung:name:netzfix|debit|1|")], "preiserhoehung:name:netzfix|debit|1|")
        self.assertTrue(f.key.endswith("@2026-03"))

    def test_old_step_and_variable_category(self):
        self.f.periodic("Netzfix", D(2023, 1, 7), 46, [-3000] * 10 + [-3900] * 36, "Mobilfunk")
        self.f.periodic("Laden", D(2024, 1, 7), 34, [-3000] * 26 + [-3900] * 8, "Konsum")
        self.assertEqual(self.found(PreiserhoehungDetector), [])

    def test_yearly_energy_settlement_is_no_price_but_yearly_insurance_is(self):
        f = RunFactory(start=D(2022, 1, 1))
        f.periodic("Stromwerk", D(2022, 6, 20), 5, [-20000] * 3 + [-40000] * 2, "Strom", months=12)
        self.assertEqual(PreiserhoehungDetector(f.build()).findings(), [])
        f = RunFactory(start=D(2022, 1, 1))
        f.periodic("Kfz Muster", D(2022, 6, 20), 5, [-20000] * 3 + [-40000] * 2, "Versicherung/Kfz", months=12)
        self.assertEqual([x.annual_effect_cents for x in PreiserhoehungDetector(f.build()).findings()], [20000])

    def test_action_names_the_akte_deadline(self):
        bookings = self.f.periodic("Netzfix", D(2024, 1, 7), 34, [-3000] * 26 + [-3900] * 8, "Mobilfunk")
        self.f.link(bookings, "abo/netzfix")
        akte = AkteRecord("abo/netzfix", "Netzfix Mobilfunk",
                          notes=(DatedNote(D(2026, 12, 20), "sonderkuendigung", "nach Erhöhung"),))
        f = self.one(PreiserhoehungDetector, [akte])
        self.assertEqual(f.akte_key, "abo/netzfix")
        self.assertIn("Sonderkündigung bis 20.12.2026", f.action)


class KuendigungsfristTest(DetectorCase):
    def akte(self, **term):
        return AkteRecord("versicherung/kfz_muster", "Kfz Muster", provider="Muster AG",
                          term=ContractTerm(**term),
                          premiums=(Premium(D(2026, 1, 1), 48000, 12),))

    def test_regular_deadline_within_90_days(self):
        akte = self.akte(first_term_end=D(2026, 12, 31), renewal_kind="verlaengerung",
                         renewal=Period(months=12), notice=Period(months=1))
        f = self.one(KuendigungsfristDetector, [akte])
        self.assertEqual(f.title, "Kfz Muster: Kündigung bis 30.11.2026 möglich (noch 3 Tage)")
        self.assertEqual(f.annual_effect_cents, 48000)

    def test_special_deadline_from_termin(self):
        akte = AkteRecord("versicherung/kfz_muster", "Kfz Muster",
                          notes=(DatedNote(D(2027, 1, 20), "sonderkuendigung", "Beitragserhöhung"),))
        f = self.one(KuendigungsfristDetector, [akte])
        self.assertIn("Sonderkündigung bis 20.01.2027", f.detail)

    def test_regular_and_special_deadline_both_named(self):
        akte = AkteRecord("versicherung/kfz_muster", "Kfz Muster", term=ContractTerm(
            first_term_end=D(2026, 12, 31), renewal_kind="verlaengerung", renewal=Period(months=12),
            notice=Period(months=1)), notes=(DatedNote(D(2026, 12, 26), "sonderkuendigung", "Erhöhung"),))
        f = self.one(KuendigungsfristDetector, [akte])
        self.assertTrue(f.key.endswith("@2026-11-30"))
        self.assertIn("regulär kündbar bis 30.11.2026 zum 31.12.2026; Sonderkündigung bis 26.12.2026", f.detail)

    def test_far_deadline_and_cancelled_akte(self):
        far = self.akte(first_term_end=D(2027, 12, 31), renewal_kind="verlaengerung",
                        renewal=Period(months=12), notice=Period(months=1))
        cancelled = AkteRecord("abo/alt", "Alt", status="cancelled",
                               notes=(DatedNote(D(2026, 12, 1), "frist", "x"),))
        self.assertEqual(self.found(KuendigungsfristDetector, [far, cancelled]), [])


class RoleSumTest(DetectorCase):
    def test_bank_fees(self):
        self.f.periodic("Musterbank", D(2025, 11, 30), 12, -495, "Bankgebühr")
        self.assertEqual(self.one(BankgebuehrDetector).annual_effect_cents, 5940)

    def test_old_bank_fees_do_not_count(self):
        self.f.periodic("Musterbank", D(2023, 1, 30), 12, -495, "Bankgebühr")
        self.assertEqual(self.found(BankgebuehrDetector), [])

    def test_overdraft_interest(self):
        self.f.booking(D(2026, 6, 30), -1234, "Musterbank", "Sollzins")
        self.assertEqual(self.one(SollzinsDetector).annual_effect_cents, 1234)

    def test_no_overdraft_interest(self):
        self.f.booking(D(2026, 6, 30), -1234, "Musterbank", "Bankgebühr")
        self.assertEqual(self.found(SollzinsDetector), [])

    def test_cash(self):
        self.f.booking(D(2026, 6, 3), -20000, "Automat", "Bargeld")
        self.f.booking(D(2026, 8, 3), -4000, "Automat", "Bargeld")
        f = self.one(BargeldDetector)
        self.assertEqual((f.annual_effect_cents, f.confidence), (24000, 0.2))

    def test_no_cash(self):
        self.f.booking(D(2024, 6, 3), -20000, "Automat", "Bargeld")
        self.assertEqual(self.found(BargeldDetector), [])

    def test_business_like(self):
        self.f.booking(D(2026, 6, 3), -30000, "Saatgut Muster", "Geschäftlich?")
        self.f.booking(D(2026, 7, 3), 12000, "Kunde Muster", "Geschäftlich?")
        f = self.one(GeschaeftlichDetector)
        self.assertIn("300,00 € Ausgaben, 120,00 € Einnahmen", f.title)

    def test_nothing_business_like(self):
        self.f.booking(D(2026, 6, 3), -30000, "Saatgut Muster", "Konsum")
        self.assertEqual(self.found(GeschaeftlichDetector), [])


class DarlehenTest(DetectorCase):
    def test_interest_and_principal(self):
        loan = self.f.account("loan", "Darlehen Musterbank")
        for month in range(1, 11):
            self.f.booking(D(2026, month, 30 if month != 2 else 28), 100000, "", "Darlehen/Rate", account=loan,
                           transfer_to=RunFactory.GIRO)
            self.f.booking(D(2026, month, 30 if month != 2 else 28), -25000, "", "Darlehen/Zinsen", account=loan)
        f = self.one(DarlehenDetector)
        self.assertEqual(f.annual_effect_cents, 250000)
        self.assertIn("Raten 10.000,00 €, davon Zinsen 2.500,00 € (25 %) und Tilgung 7.500,00 €", f.detail)
        self.assertIn("Zinsbindung", f.action)

    def test_no_loan_account(self):
        self.f.booking(D(2026, 6, 3), -25000, "Musterbank", "Darlehen/Zinsen")
        self.assertEqual(self.found(DarlehenDetector), [])


class InkassoTest(DetectorCase):
    def test_dunning_fee_by_purpose(self):
        self.f.booking(D(2026, 5, 3), -500, "Versand Muster", "Konsum", purpose="Mahngebühr Rechnung 12")
        self.f.booking(D(2025, 5, 3), -1500, "Versand Muster", "Konsum", purpose="2. Mahnung")
        f = self.one(InkassoDetector)
        self.assertEqual(f.annual_effect_cents, 500)
        self.assertIn("2x in 24 Monaten (20,00 €)", f.title)

    def test_old_or_harmless(self):
        self.f.booking(D(2023, 5, 3), -500, "Versand Muster", "Konsum", purpose="Mahngebühr")
        self.f.booking(D(2026, 5, 3), -500, "Versand Muster", "Konsum", purpose="Bestellung 12")
        self.assertEqual(self.found(InkassoDetector), [])


class EinmalzahlungTest(DetectorCase):
    def test_large_unclear_payment_is_a_question(self):
        self.f.booking(D(2026, 4, 3), -250000, "Herr Muster", purpose="Danke")
        self.f.booking(D(2026, 5, 3), -180000, "Möbelhaus", "Konsum")
        found = {f.counterparty: f for f in self.found(EinmalzahlungDetector)}
        self.assertEqual((found["Herr Muster"].confidence, found["Herr Muster"].action), (0.4, "Wofür war diese Zahlung?"))
        self.assertEqual(found["Möbelhaus"].confidence, 0.1)

    def test_small_old_series_and_own_transfers(self):
        savings = self.f.account("savings")
        self.f.booking(D(2026, 4, 3), -99999, "Herr Muster")
        self.f.booking(D(2025, 4, 3), -250000, "Herr Muster")
        self.f.booking(D(2026, 4, 3), -500000, "", "Umbuchung", transfer_to=savings)
        self.f.periodic("Vermieter", D(2024, 1, 1), 34, -120000, "Miete")
        self.assertEqual(self.found(EinmalzahlungDetector), [])


class TrendTest(DetectorCase):
    def test_spending_grows(self):
        for month in range(1, 13):
            self.f.booking(D(2025, month, 10) if month <= 10 else D(2024, month, 10), -5000, "Baumarkt", "Konsum")
        for month in range(1, 11):
            self.f.booking(D(2026, month, 12), -12000, "Baumarkt", "Konsum", purpose="a")
            self.f.booking(D(2026, month, 20), -6000, "Baumarkt", "Konsum", purpose="b")
        self.f.booking(D(2025, 11, 20), -6000, "Baumarkt", "Konsum")
        self.f.series()      # no recurring series: the purchases are habitual, not a contract
        f = self.one(TrendDetector)
        self.assertEqual(f.key, "trend:name:baumarkt")
        self.assertEqual(f.annual_effect_cents, 186000 - 60000)

    def test_small_increase_or_new_payee(self):
        for month in range(1, 11):
            self.f.booking(D(2025, month, 10), -5000, "Baumarkt", "Konsum")
            self.f.booking(D(2026, month, 10), -5500, "Baumarkt", "Konsum")
            self.f.booking(D(2026, month, 12), -9000, "Neuer Laden", "Konsum")
        self.f.series()
        self.assertEqual(self.found(TrendDetector), [])


class DoppelzahlungTest(DetectorCase):
    def test_paid_twice(self):
        self.f.periodic("Streamfix", D(2024, 1, 5), 34, -999, "Abo/Streaming")
        self.f.booking(D(2026, 3, 18), -999, "Streamfix", "Abo/Streaming")
        f = self.one(DoppelzahlungDetector)
        self.assertEqual(f.annual_effect_cents, 999)
        self.assertIn("zweimal abgebucht im 03/2026", f.title)

    def test_no_double_or_different_amounts(self):
        self.f.periodic("Streamfix", D(2024, 1, 5), 34, -999, "Abo/Streaming")
        self.f.booking(D(2026, 3, 18), -4999, "Streamfix", "Abo/Streaming")
        self.assertEqual(self.found(DoppelzahlungDetector), [])


class SeriesStatusDetectorTest(DetectorCase):
    def test_overdue_income(self):
        self.f.periodic("Arbeitgeber", D(2024, 1, 10), 33, 300000, "Gehalt")   # last 10.09.2026
        f = self.one(AusgebliebenDetector)
        self.assertIn("Zahlungseingang über 3.000,00 €", f.title)

    def test_running_series_is_not_overdue(self):
        self.f.periodic("Arbeitgeber", D(2024, 1, 28), 34, 300000, "Gehalt")
        self.assertEqual(self.found(AusgebliebenDetector), [])

    def test_new_contract(self):
        self.f.periodic("Fitnessstudio", D(2026, 8, 1), 3, -3900, "Konsum")
        self.f.periodic("Fitnessstudio", D(2026, 8, 2), 3, -100, "Konsum", key="name:x")
        f = next(f for f in self.found(NeuDetector) if f.counterparty == "Fitnessstudio")
        self.assertEqual(f.annual_effect_cents, 46800)

    def test_new_spelling_of_an_old_contract_is_not_new(self):
        self.f.periodic("Stromwerk", D(2024, 1, 15), 31, -9000, "Strom")             # last 07/2026
        self.f.periodic("Stromwerk GmbH", D(2026, 8, 15), 3, -9000, "Strom")
        self.assertEqual(self.found(NeuDetector), [])
        self.assertEqual(self.found(BeendetDetector), [])
        self.assertEqual(self.found(AusgebliebenDetector), [])

    def test_ended(self):
        self.f.periodic("Zeitung", D(2024, 1, 15), 30, -2500, "Konsum")             # last 06/2026
        f = self.one(BeendetDetector)
        self.assertEqual(f.annual_effect_cents, 0)
        self.assertIn("zuletzt 15.06.2026", f.title)

    def test_long_ended_is_not_reported(self):
        self.f.periodic("Zeitung", D(2023, 1, 15), 12, -2500, "Konsum")
        self.assertEqual(self.found(BeendetDetector), [])


class UnklarTest(DetectorCase):
    def test_unclear_remainder(self):
        self.f.booking(D(2026, 4, 3), -2500, "Irgendwer")
        self.f.booking(D(2026, 4, 9), 1500, "Jemand")
        f = self.one(UnklarDetector)
        self.assertEqual((f.annual_effect_cents, len(f.booking_ids)), (0, 2))
        self.assertIn("finanz categorize --unclear", f.action)

    def test_everything_categorised(self):
        self.f.booking(D(2026, 4, 3), -2500, "Bäcker", "Lebensmittel")
        self.assertEqual(self.found(UnklarDetector), [])


class OwnTransfersTest(DetectorCase):
    def test_no_detector_reports_own_transfers(self):
        savings = self.f.account("savings")
        self.f.periodic("", D(2024, 1, 1), 34, [-20000] * 30 + [-40000] * 4, "Umbuchung", transfer_to=savings)
        self.f.booking(D(2026, 5, 1), -900000, "", "Umbuchung", transfer_to=savings)
        from finanzanalyse.analysis.finding_engine import FindingEngine
        self.assertEqual(FindingEngine(self.f.build()).findings(), [])


if __name__ == "__main__":
    unittest.main()
