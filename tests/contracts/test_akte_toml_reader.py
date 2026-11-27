import datetime as dt
import re
import tomllib
import unittest
from pathlib import Path

from contracts.sample_akte import SAMPLE_TOML
from finanzanalyse.contracts.akte_template import AkteTemplate
from finanzanalyse.contracts.akte_toml_error import AkteTomlError
from finanzanalyse.contracts.akte_toml_reader import AkteTomlReader
from finanzanalyse.contracts.contract_term import ContractTerm
from finanzanalyse.contracts.period import Period
from support.scratch_dirs import TempDirTestCase

KEY = "versicherung/hausrat_beispiel"
REPO = Path(__file__).resolve().parents[2]


class AkteTomlReaderTest(TempDirTestCase):
    def read(self, text: str):
        path = self.tmp / "akte.toml"
        path.write_text(text, encoding="utf-8")
        return AkteTomlReader().read(path, KEY)

    def assert_error(self, text: str, key: str, fragment: str):
        with self.assertRaises(AkteTomlError) as cm:
            self.read(text)
        self.assertEqual(cm.exception.key, key, str(cm.exception))
        self.assertIn(fragment, str(cm.exception))
        self.assertIn(str(self.tmp / "akte.toml"), str(cm.exception))

    def test_full_sample(self):
        r = self.read(SAMPLE_TOML)
        self.assertEqual((r.akte_key, r.area, r.title, r.kind, r.status), (KEY, "versicherung", "Hausrat Beispielstraße",
                                                                         "hausrat", "active"))
        self.assertEqual(r.term, ContractTerm(start=dt.date(2022, 4, 1), first_term_end=dt.date(2023, 3, 31),
                                              renewal_kind="verlaengerung", renewal=Period(months=12),
                                              notice=Period(months=3)))
        self.assertEqual(r.payment_interval_months, 12)
        self.assertEqual(r.payees[0].iban, "DE89370400440532013000")
        self.assertEqual(r.payees[0].creditor_id, "DE98ZZZ09999999999")
        self.assertEqual(len(r.premiums), 3)
        effective = r.effective_premiums()
        self.assertEqual([p.amount_cents for p in effective], [10000, 13050])
        self.assertIn("ersetzt 120,00 € vom 2025-02-15", effective[1].note)
        self.assertEqual(r.current_premium(dt.date(2026, 1, 1)).amount_cents, 13050)
        self.assertEqual(r.notes[0].kind, "sonderkuendigung")
        self.assertEqual(len(r.toml_sha256), 64)

    def test_template_is_valid_and_empty(self):
        r = self.read(AkteTemplate().text('Neue "Akte"'))
        self.assertEqual(r.title, 'Neue "Akte"')
        self.assertEqual((r.provider, r.term, r.premiums, r.payees), (None, ContractTerm(), (), ()))

    def test_docs_show_the_template(self):
        doc = (REPO / "docs" / "akten.md").read_text(encoding="utf-8")
        block = re.search(r"```toml\n(.*?)```", doc, re.S).group(1)
        self.assertEqual(block, AkteTemplate.PATH.read_text(encoding="utf-8"))

    def test_errors_name_file_and_key(self):
        self.assert_error('titel = "x"\ntitle = "y"\n', "title", "unbekannter Schlüssel")
        self.assert_error('anbieter = "x"\n', "titel", "fehlt")
        self.assert_error('titel = "x"\nstatus = "läuft"\n', "status", "kein Status")
        self.assert_error('titel = "x"\n[laufzeit]\nkuendigungsfrist = "3 Quartale"\n', "[laufzeit] kuendigungsfrist",
                          "keine Dauer")
        self.assert_error('titel = "x"\n[laufzeit]\nbeginn = 2022-02-30\n', "", "kein gültiges TOML")
        self.assert_error('titel = "x"\n[laufzeit]\nbeginn = "2022-13-01"\n', "[laufzeit] beginn", "JJJJ-MM-TT")
        self.assert_error('titel = "x"\n[laufzeit]\nverlaengerung = "14 Tage"\n', "[laufzeit] verlaengerung", "Monaten")
        self.assert_error('titel = "x"\n[laufzeit]\nbeginn = 2022-01-01\nerstes_ende = 2022-06-30\ndauer = "12 Monate"\n',
                          "[laufzeit] erstes_ende", "passt nicht")
        self.assert_error('titel = "x"\n[[beitrag]]\nab = 2022-01-01\nbetrag = "10,00"\n', "[[beitrag]] Nr. 1: intervall",
                          "fehlt")
        self.assert_error('titel = "x"\n[zahlung]\nintervall = "jährlich"\n[[beitrag]]\nab = 2022-01-01\nbetrag = 10.5\n',
                          "[[beitrag]] Nr. 1: betrag", "als Text")
        self.assert_error('titel = "x"\n[[zahlungsempfaenger]]\niban = "DE00 1234 5678 9012 3456 78"\n',
                          "[[zahlungsempfaenger]] Nr. 1: iban", "Prüfziffer")
        self.assert_error('titel = "x"\n[[zahlungsempfaenger]]\nmandatsreferenz = ""\n', "[[zahlungsempfaenger]] Nr. 1",
                          "mindestens eins")
        self.assert_error('titel = "x"\n[[termin]]\ndatum = 2026-01-01\nart = "erinnerung"\ntext = "t"\n',
                          "[[termin]] Nr. 1: art", "erlaubt")
        self.assert_error('titel = "x"\nstatus = "gekündigt"\n', "status", "ende")
        self.assert_error('titel = "x"\nart = "Kfz Haftpflicht"\n', "art", "Kleinbuchstaben")

    def test_sample_is_plain_toml(self):
        self.assertIn("laufzeit", tomllib.loads(SAMPLE_TOML))


if __name__ == "__main__":
    unittest.main()
