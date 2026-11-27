import datetime as dt
import unittest

from finanzanalyse.contracts.akte_missing_provider import AkteMissingProvider
from finanzanalyse.contracts.akte_record import AkteRecord
from finanzanalyse.contracts.contract_term import ContractTerm
from finanzanalyse.contracts.missing_context import MissingContext
from finanzanalyse.contracts.missing_item import MissingItem
from finanzanalyse.contracts.missing_list import MissingList
from finanzanalyse.contracts.missing_provider import MissingProvider
from finanzanalyse.contracts.missing_provider_discovery import MissingProviderDiscovery
from finanzanalyse.contracts.period import Period
from finanzanalyse.contracts.premium import Premium

TODAY = dt.date(2026, 11, 27)


class UnlinkedPaymentsProvider(MissingProvider):
    """stands in for the later analysis provider: items without an Akte"""
    name = "Buchungen"

    def items(self, context):
        return [MissingItem(85, None, "Akte für Lastschrift 'Erfundene GmbH' (12,00 € monatlich)",
                            "wiederkehrende Zahlung ohne Vertrag", "Kontoauszug, Mails des Absenders"),
                MissingItem(10, "abo/x", "Anbieter", "doppelt", "doppelt")]


class MissingListTest(unittest.TestCase):
    def context(self, *records):
        return MissingContext(database=None, today=TODAY, akten=tuple(records))

    def test_empty_record_lists_master_data_by_usefulness(self):
        items = AkteMissingProvider().items(self.context(AkteRecord("abo/x", "X", toml_sha256="0" * 64)))
        self.assertEqual([i.what.split(" (")[0] for i in items],
                         ["Anbieter", "Kündigungsfrist", "Laufzeit", "Verlängerung", "Vertragsnummer",
                          "Zahlungsempfänger", "Beitrag", "Zahlweise", "Vertragsbeginn"])
        self.assertTrue(all(i.why and i.where for i in items))

    def test_without_toml_and_topics(self):
        self.assertEqual([i.what for i in AkteMissingProvider().items(self.context(AkteRecord("abo/y", "y")))],
                         ["akte.toml fehlt"])
        topic = AkteRecord("steuer/2025", "Steuer 2025", status="topic", toml_sha256="0" * 64)
        self.assertEqual(AkteMissingProvider().items(self.context(topic)), [])

    def test_premium_gaps_only_for_yearly_renewal(self):
        term = ContractTerm(first_term_end=dt.date(2021, 12, 31), renewal_kind="verlaengerung",
                            renewal=Period(months=12), notice=Period(months=1))
        record = AkteRecord("versicherung/x", "X", provider="P", contract_number="1", term=term,
                            payment_interval_months=12, toml_sha256="0" * 64,
                            premiums=(Premium(dt.date(2021, 2, 1), 100, 12), Premium(dt.date(2025, 1, 1), 200, 12)))
        whats = [i.what for i in AkteMissingProvider().items(self.context(record))]
        self.assertIn("Beitrag 2022, 2023, 2024, 2026", whats)

    def test_providers_compose_and_sort(self):
        record = AkteRecord("abo/x", "X", toml_sha256="0" * 64)
        items = MissingList([AkteMissingProvider(), UnlinkedPaymentsProvider()]).collect(self.context(record))
        self.assertEqual(items[0].what, "Anbieter")
        unlinked = [i for i in items if i.akte_key is None]
        self.assertEqual([i.source for i in unlinked], ["Buchungen"])
        self.assertEqual([i.priority for i in items], sorted((i.priority for i in items), reverse=True))
        self.assertEqual(sum(1 for i in items if i.what == "Anbieter"), 1)  # duplicate dropped

    def test_discovery_finds_the_module_providers(self):
        names = [type(p).__name__ for p in MissingProviderDiscovery().providers()]
        self.assertIn("AkteMissingProvider", names)
        self.assertIn("DocumentMissingProvider", names)


if __name__ == "__main__":
    unittest.main()
