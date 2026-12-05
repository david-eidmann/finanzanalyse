"""PseudonymSession.fingerprint: equal for the same texts masked the same way, different when the table differs
(another term list, another text), never the table itself. Invented names."""
import unittest

from papierkram.documents.pseudonym.placeholder import Placeholder as P
from papierkram.documents.pseudonym.pseudonym_terms import PseudonymTerms
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser

TERMS = PseudonymTerms({P.FIRST_NAME: ("Tilda",), P.FAMILY_NAME: ("Beispielmann",)})
TEXT = "Herr Beispielmann und Tilda, Beispielstadt"


def fingerprint(terms, text: str = TEXT) -> str:
    session = Pseudonymiser(terms).session("Test")
    session.mask(text)
    return session.fingerprint()


class FingerprintTest(unittest.TestCase):
    def test_same_masking_same_fingerprint(self):
        self.assertEqual(fingerprint(TERMS), fingerprint(TERMS))
        self.assertRegex(fingerprint(TERMS), r"^[0-9a-f]{64}$")

    def test_other_table_other_fingerprint(self):
        self.assertNotEqual(fingerprint(TERMS), fingerprint(PseudonymTerms({P.FIRST_NAME: ("Tilda",)})))
        self.assertNotEqual(fingerprint(TERMS), fingerprint(TERMS, "Herr Beispielmann"))

    def test_no_term_in_the_fingerprint(self):
        self.assertNotIn("tilda", fingerprint(TERMS).casefold())
