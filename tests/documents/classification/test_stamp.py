"""DocumentHeader.classification_by_hand and ClassificationStamp (program / hand / clear), invented data."""
import datetime as dt
import unittest
from decimal import Decimal

from documents.archive.archive_case import header_for
from papierkram.documents.archive.field_fingerprint import FieldFingerprint
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_stamp import ClassificationStamp

DAY = dt.date(2026, 12, 2)
VALUE = Classification(8, "steuer", "lohnsteuer")


def programmed(value=VALUE):
    return ClassificationStamp.program(header_for(b"stamp"), value, "api", "modell-x", DAY, Decimal("0.0005"))


class ByHandTest(unittest.TestCase):
    def test_no_table_every_set_field_is_hand(self):
        header = header_for(b"h").replace(wichtigkeit=4, kategorie="wohnen")
        self.assertEqual(header.classification_by_hand(), {"wichtigkeit", "kategorie"})
        self.assertEqual(header.classification_missing(), {"unterkategorie"})

    def test_nothing_set_nothing_by_hand(self):
        self.assertEqual(header_for(b"h").classification_by_hand(), frozenset())

    def test_matching_fingerprints_are_program(self):
        header = programmed()
        self.assertEqual(header.classification_by_hand(), frozenset())
        self.assertEqual(header.einstufung.stand["wichtigkeit"], FieldFingerprint.of(8))

    def test_changed_value_is_hand(self):
        header = programmed().replace(wichtigkeit=9)
        self.assertEqual(header.classification_by_hand(), {"wichtigkeit"})


class ProgramTest(unittest.TestCase):
    def test_program_writes_values_and_info(self):
        header = programmed()
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie), (8, "steuer", "lohnsteuer"))
        info = header.einstufung
        self.assertEqual((info.quelle, info.modell, info.datum, info.kosten_usd),
                         ("api", "modell-x", DAY, Decimal("0.0005")))
        self.assertEqual(set(info.stand), {"wichtigkeit", "kategorie", "unterkategorie"})

    def test_hand_field_is_kept(self):
        base = ClassificationStamp.hand(header_for(b"p"), wichtigkeit=2)
        header = ClassificationStamp.program(base, VALUE, "api", "m", DAY)
        self.assertEqual(header.wichtigkeit, 2)
        self.assertEqual((header.kategorie, header.unterkategorie), ("steuer", "lohnsteuer"))
        self.assertNotIn("wichtigkeit", header.einstufung.stand)
        self.assertEqual(header.classification_by_hand(), {"wichtigkeit"})

    def test_hand_category_keeps_the_sub_category_with_it(self):
        base = ClassificationStamp.hand(header_for(b"p"), kategorie="wohnen")
        header = ClassificationStamp.program(base, VALUE, "api", "m", DAY)
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie), (8, "wohnen", ""))

    def test_hand_sub_category_keeps_the_main_category_with_it(self):
        base = header_for(b"p").replace(kategorie="wohnen", unterkategorie="miete")
        base = ClassificationStamp.hand(base, unterkategorie="miete")
        header = ClassificationStamp.program(base, VALUE, "api", "m", DAY)
        self.assertEqual((header.kategorie, header.unterkategorie), ("wohnen", "miete"))

    def test_none_value_leaves_fields_empty_without_fingerprint(self):
        header = ClassificationStamp.program(header_for(b"p"), Classification(None, "", ""), "geschaetzt", "", DAY)
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie), (None, "", ""))
        self.assertEqual(header.einstufung.stand, {})
        self.assertEqual(header.einstufung.quelle, "geschaetzt")

    def test_second_program_run_overwrites_program_values(self):
        header = ClassificationStamp.program(programmed(), Classification(3, "wohnen", "miete"), "api", "m2", DAY)
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie), (3, "wohnen", "miete"))
        self.assertEqual(header.classification_by_hand(), frozenset())


class HandAndClearTest(unittest.TestCase):
    def test_hand_drops_the_fingerprint_and_counts_as_hand(self):
        header = ClassificationStamp.hand(programmed(), wichtigkeit=3)
        self.assertEqual(header.wichtigkeit, 3)
        self.assertNotIn("wichtigkeit", header.einstufung.stand)
        self.assertEqual(header.classification_by_hand(), {"wichtigkeit"})

    def test_hand_without_table_just_sets(self):
        header = ClassificationStamp.hand(header_for(b"h"), kategorie="wohnen", unterkategorie="miete")
        self.assertIsNone(header.einstufung)
        self.assertEqual(header.classification_by_hand(), {"kategorie", "unterkategorie"})

    def test_hand_unknown_field_raises(self):
        with self.assertRaises(KeyError):
            ClassificationStamp.hand(header_for(b"h"), titel="x")

    def test_hand_same_value_as_program_still_counts_as_hand(self):
        header = ClassificationStamp.hand(programmed(), wichtigkeit=8)
        self.assertEqual(header.classification_by_hand(), {"wichtigkeit"})

    def test_clear_empties_field_and_drops_fingerprint(self):
        header = ClassificationStamp.clear(programmed(), {"wichtigkeit", "kategorie", "unterkategorie"})
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie), (None, "", ""))
        self.assertEqual(header.einstufung.stand, {})
        self.assertEqual(header.classification_missing(), {"wichtigkeit", "kategorie", "unterkategorie"})

    def test_clear_one_field_keeps_the_others(self):
        header = ClassificationStamp.clear(programmed(), ["wichtigkeit"])
        self.assertIsNone(header.wichtigkeit)
        self.assertEqual(set(header.einstufung.stand), {"kategorie", "unterkategorie"})
        self.assertEqual(header.classification_by_hand(), frozenset())

    def test_clear_without_table(self):
        header = ClassificationStamp.clear(header_for(b"h").replace(wichtigkeit=5), ["wichtigkeit"])
        self.assertIsNone(header.wichtigkeit)
        self.assertIsNone(header.einstufung)

    def test_cleared_field_is_program_owned_again(self):
        header = ClassificationStamp.hand(programmed(), wichtigkeit=3)
        header = ClassificationStamp.clear(header, ["wichtigkeit"])
        header = ClassificationStamp.program(header, Classification(6, "steuer", "lohnsteuer"), "api", "m", DAY)
        self.assertEqual(header.wichtigkeit, 6)
        self.assertEqual(header.classification_by_hand(), frozenset())
