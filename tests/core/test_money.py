import unittest

from finanzanalyse.core.errors import MoneyParseError
from finanzanalyse.core.money import Money


class MoneyParseTest(unittest.TestCase):
    def test_german_formats(self):
        cases = {
            "1.234,56": 123456, "-43,81": -4381, "62,63-": -6263, "3.512,11+": 351211,
            "0,00": 0, "0,00+": 0, "-10.995,59": -1099559, "20.000,00": 2000000, "4019,89": 401989,
            "5": 500, "12,5": 1250, " 1.234,56 EUR ": 123456, "7,10 €": 710, "−99,00": -9900,
            "1.000.000,01": 100000001, "-140,76": -14076, "+10,00": 1000,
        }
        for text, cents in cases.items():
            with self.subTest(text=text):
                self.assertEqual(Money.parse_cents(text), cents)

    def test_rejects_ambiguous_or_broken(self):
        for text in ["", "-", "12.34", "1.23,45", "1,234", "abc", "1,2,3", "-5,00-", "1.2345,00", "12,345"]:
            with self.subTest(text=text):
                with self.assertRaises(MoneyParseError):
                    Money.parse_cents(text)

    def test_format(self):
        self.assertEqual(Money.format(123456), "1.234,56 €")
        self.assertEqual(Money.format(-5), "-0,05 €")
        self.assertEqual(Money.format(100000001, currency=""), "1.000.000,01")
        with self.assertRaises(TypeError):
            Money.format(1.5)

    def test_round_trip(self):
        for cents in (0, 1, -1, 99, 100, 123456789, -987654):
            self.assertEqual(Money.parse_cents(Money.format(cents)), cents)


if __name__ == "__main__":
    unittest.main()
