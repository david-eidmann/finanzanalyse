"""PaperTraits: the scan note parts it matches are the ones the scan code writes, unknown values are rejected, the
'measure:segment' values are unique and every partition has its catch-all."""
import unittest

from papierkram.documents.archive.paper_traits import PaperTraits
from papierkram.documents.documents_error import DocumentsError
from papierkram.documents.scan.filing.filing_stage import FilingStage
from papierkram.documents.scan.filing.scan_note import ScanNote

BLOCKED_NOTE = "gesperrter Stapel"          # the start of the note of blocked_feed_filing.py


class PaperTraitsTest(unittest.TestCase):
    def test_every_scan_part_is_a_note_the_scan_code_writes(self):
        for key, prefixes in PaperTraits.SCAN_PARTS.items():
            for prefix in prefixes:
                with self.subTest(key=key, prefix=prefix):
                    known = (prefix in ScanNote.PREFIXES or FilingStage.PRIVATE_NOTE.startswith(prefix)
                             or BLOCKED_NOTE.startswith(prefix))
                    self.assertTrue(known)

    def test_parse_rejects_unknown_values(self):
        traits = PaperTraits()
        for value in ("gibtsnicht:x", "abschrift:gibtsnicht", "abschrift", "", ":", "einstufung:"):
            with self.subTest(value=value), self.assertRaises(DocumentsError):
                traits.parse(value)
        measure, segment = traits.parse("abschrift:kopf")
        self.assertEqual((measure.key, segment.key), ("abschrift", "kopf"))

    def test_values_are_unique_and_parse(self):
        traits = PaperTraits()
        values = traits.values()
        self.assertEqual(len(values), len(set(values)))
        for value in values:
            sql, params = traits.condition(value)
            self.assertEqual(sql.count("?"), len(params), value)

    def test_partitions_have_a_catch_all(self):
        for measure in PaperTraits().measures:
            if measure.kind == measure.PARTITION:
                self.assertIsNotNone(measure.segment(PaperTraits.OTHER), measure.key)


if __name__ == "__main__":
    unittest.main()
