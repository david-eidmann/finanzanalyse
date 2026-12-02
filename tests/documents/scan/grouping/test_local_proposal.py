import unittest

from papierkram.documents.scan.grouping.local_proposal import LocalProposal
from papierkram.documents.scan.grouping.page_view import PageView

from .fake_places import letter, stack


class LocalProposalTest(unittest.TestCase):
    def test_reversed_stack_is_joined_and_put_in_printed_order(self):
        ref = [{"art": "Kundennummer", "wert": "KD 123456"}]
        places = stack([letter("Muster AG", "Rechnung", seite=n, total=3, referenzen=ref) for n in (3, 2, 1)]
                       + [letter("Amt", "Bescheid", seite=1, total=1)])
        views = [v for v in PageView.all(places)]
        groups = LocalProposal().documents(views)
        self.assertEqual([[v.ref for v in g] for g in groups], [["1.3", "1.2", "1.1"], ["1.4"]])
        self.assertEqual(LocalProposal().starts(views), {"1.1", "1.4"})

    def test_two_first_pages_are_two_documents(self):
        places = stack([letter("Lohn GmbH", "Abrechnung", seite=1, datum="2024-01-31"),
                        letter("Lohn GmbH", "Abrechnung", seite=1, datum="2024-01-31")])
        self.assertEqual(len(LocalProposal().documents(PageView.all(places))), 2)


if __name__ == "__main__":
    unittest.main()
