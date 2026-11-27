import datetime as dt
import unittest

from analysis.run_factory import RunFactory
from finanzanalyse.analysis.insurance_checklist import InsuranceChecklist
from finanzanalyse.analysis.insurance_overview import InsuranceOverview
from finanzanalyse.contracts.akte_record import AkteRecord
from finanzanalyse.contracts.contract_term import ContractTerm
from finanzanalyse.contracts.dated_note import DatedNote
from finanzanalyse.contracts.period import Period
from finanzanalyse.contracts.premium import Premium

D = dt.date
YEARLY = ContractTerm(first_term_end=D(2026, 12, 31), renewal_kind=ContractTerm.RENEWS,
                      renewal=Period.parse("1 Jahr"), notice=Period.parse("1 Monat"))


class InsuranceOverviewTest(unittest.TestCase):
    """today 27.11.2026: a Kfz series linked to its Akte (deadline 30.11.2026), a liability series without
    Akte, a household Akte without payments, an ended accident series and an inactive legal Akte"""

    def setUp(self):
        f = RunFactory()
        kfz = f.periodic("Musterversicherung", D(2023, 1, 2), 4, -40000, "Versicherung/Kfz", months=12)
        f.link(kfz, "versicherung/kfz_muster")
        f.periodic("Beispiel Haftpflicht", D(2023, 3, 15), 44, -600, "Versicherung/Haftpflicht")
        f.periodic("Unfall Muster", D(2023, 1, 20), 12, -1500, "Versicherung/Haftpflicht")   # ended 12/2023
        self.run = f.build()
        self.akten = [
            AkteRecord("versicherung/kfz_muster", "Kfz Muster", kind="kfz_haftpflicht", term=YEARLY,
                       premiums=(Premium(D(2026, 1, 1), 40000, 12),)),
            AkteRecord("versicherung/hausrat_muster", "Hausrat Muster", kind="hausrat",
                       premiums=(Premium(D(2026, 4, 1), 1000, 1),),
                       notes=(DatedNote(D(2026, 12, 15), "sonderkuendigung", "nach Beitragserhöhung"),)),
            AkteRecord("versicherung/rechtsschutz_alt", "Rechtsschutz alt", kind="rechtsschutz", status="ended"),
            AkteRecord("abo/zeitung", "Zeitung", kind="rechtsschutz"),
        ]
        self.data = InsuranceOverview(self.run, self.akten).build()
        self.contracts = {c["name"]: c for c in self.data["contracts"]}

    def test_series_and_akte_merged(self):
        self.assertEqual(sorted(self.contracts), ["Beispiel Haftpflicht", "Hausrat Muster", "Musterversicherung"])
        kfz = self.contracts["Musterversicherung"]
        self.assertEqual((kfz["kind_label"], kfz["annual_cents"], kfz["interval_label"], kfz["akte_key"],
                          kfz["last_paid"]), ("Kfz", 40000, "jährlich", "versicherung/kfz_muster", "2026-01-02"))
        household = self.contracts["Hausrat Muster"]
        self.assertEqual((household["annual_cents"], household["last_paid"], household["status_label"]),
                         (12000, None, "laut Akte"))
        self.assertIn("keine Zahlung in den Konten gefunden", household["note"])
        self.assertEqual(self.data["annual_total_cents"], 40000 + 7200 + 12000)

    def test_deadline_from_the_akte(self):
        kfz = self.contracts["Musterversicherung"]
        self.assertEqual((kfz["deadline"], kfz["deadline_text"]), ("2026-11-30", "Kündigung bis 30.11.2026 zum 31.12.2026"))
        household = self.contracts["Hausrat Muster"]
        self.assertEqual((household["deadline"], household["deadline_text"]),
                         ("2026-12-15", "Sonderkündigung: nach Beitragserhöhung"))
        self.assertIsNone(self.contracts["Beispiel Haftpflicht"]["deadline"])

    def test_checklist_states_the_data(self):
        items = {i["label"]: i for i in self.data["checklist"]}
        self.assertEqual(list(items), ["Privathaftpflicht", "Berufsunfähigkeit", "Hausrat", "Wohngebäude",
                                       "Risikoleben", "Kfz", "Rechtsschutz", "Kranken-Zusatz", "Unfall"])
        self.assertEqual((items["Privathaftpflicht"]["status"], items["Privathaftpflicht"]["source"]),
                         ("erkannt", "Zahlungen an Beispiel Haftpflicht"))
        self.assertEqual((items["Hausrat"]["status"], items["Hausrat"]["source"]),
                         ("erkannt", "Akte versicherung/hausrat_muster"))
        self.assertEqual(items["Kfz"]["status"], "erkannt")
        for label in ("Berufsunfähigkeit", "Rechtsschutz", "Unfall"):   # ended Akte, other area, ended series
            self.assertEqual(items[label]["status"], "nicht erkannt")
        note = self.data["note"]
        self.assertIn("keine Beratung", note)
        self.assertIn("von einem anderen Konto oder vom Arbeitgeber", note)

    def test_akte_kind_stems(self):
        self.assertEqual(InsuranceChecklist.kind_of_akte("kfz_haftpflicht"), "kfz")
        self.assertEqual(InsuranceChecklist.kind_of_akte("privathaftpflicht"), "haftpflicht")
        self.assertEqual(InsuranceChecklist.kind_of_akte("berufsunfaehigkeit"), "bu")
        self.assertIsNone(InsuranceChecklist.kind_of_akte("bausparvertrag"))
        self.assertIsNone(InsuranceChecklist.kind_of_akte(None))


if __name__ == "__main__":
    unittest.main()
