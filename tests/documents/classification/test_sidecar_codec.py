"""Sidecar codec for wichtigkeit, kategorie, unterkategorie and the table [einstufung]: byte-identical round trip,
old sidecars unchanged, every malformed value refused (invented data)."""
import datetime as dt
from decimal import Decimal

from documents.archive.archive_case import header_for
from papierkram.documents.archive.classification_info import ClassificationInfo
from papierkram.documents.archive.document_header import DocumentHeader
from papierkram.documents.archive.sidecar import Sidecar
from papierkram.documents.archive.sidecar_error import SidecarError
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_stamp import ClassificationStamp
from support.scratch_dirs import TempDirTestCase

DAY = dt.date(2026, 12, 2)
FP = "0123456789ab"


def sidecar_text(top: str = "", table: str = "") -> str:
    base = Sidecar(header_for(b"codec"), "Text.\n").render()
    head, rest = base.split('handlungsbedarf = ""\n', 1)
    text = head + 'handlungsbedarf = ""\n' + top + rest
    return text.replace("\n+++\n", "\n" + table + "+++\n", 1) if table else text


class SidecarClassificationCodecTest(TempDirTestCase):
    def test_round_trip_with_all_keys_is_byte_identical(self):
        header = ClassificationStamp.program(header_for(b"codec"), Classification(8, "steuer", "lohnsteuer"),
                                             "api", "modell-x", DAY, Decimal("0.001234"))
        path = self.tmp / "a.md"
        Sidecar(header, "Text.\n").write(path)
        first = path.read_bytes()
        text = first.decode("utf-8")
        for needle in ('wichtigkeit = 8', 'kategorie = "steuer"', 'unterkategorie = "lohnsteuer"', "[einstufung]",
                       'quelle = "api"', 'kosten_usd = "0.001234"', "[einstufung.stand]"):
            self.assertIn(needle, text)
        again = Sidecar.read(path)
        self.assertEqual(again.header.einstufung, header.einstufung)
        self.assertEqual((again.header.wichtigkeit, again.header.kategorie, again.header.unterkategorie),
                         (8, "steuer", "lohnsteuer"))
        again.write(path)
        self.assertEqual(path.read_bytes(), first)

    def test_sidecar_without_keys_is_unchanged_and_has_no_classification(self):
        text = Sidecar(header_for(b"old"), "").render()
        for needle in ("wichtigkeit", "kategorie", "einstufung"):
            self.assertNotIn(needle, text)
        parsed = Sidecar.parse(text)
        self.assertEqual((parsed.header.wichtigkeit, parsed.header.kategorie, parsed.header.einstufung),
                          (None, "", None))
        self.assertEqual(parsed.render(), text)

    def test_hand_values_without_table_round_trip(self):
        text = sidecar_text('wichtigkeit = 3\nkategorie = "wohnen"\n')
        parsed = Sidecar.parse(text)
        self.assertEqual((parsed.header.wichtigkeit, parsed.header.kategorie, parsed.header.unterkategorie),
                         (3, "wohnen", ""))
        self.assertIsNone(parsed.header.einstufung)
        self.assertEqual(parsed.render(), text)

    def bad(self, top: str = "", table: str = "", needle: str = ""):
        with self.assertRaises(SidecarError) as caught:
            Sidecar.parse(sidecar_text(top, table))
        self.assertIn(needle, str(caught.exception))

    def test_importance_out_of_range_or_wrong_type_is_refused(self):
        self.bad("wichtigkeit = 0\n", needle="wichtigkeit")
        self.bad("wichtigkeit = 11\n", needle="wichtigkeit")
        self.bad('wichtigkeit = "8"\n', needle="wichtigkeit")

    def test_subcategory_needs_its_main_category(self):
        self.bad('unterkategorie = "lohnsteuer"\n', needle="unterkategorie")

    def test_bad_category_key_characters_are_refused(self):
        self.bad('kategorie = "Steuer"\n', needle="kategorie")
        self.bad('kategorie = "steuer"\nunterkategorie = "lohn steuer"\n', needle="unterkategorie")
        self.bad('kategorie = "steuer/lohn"\n', needle="kategorie")
        self.bad('kategorie = ""\n', needle="kategorie")

    def table(self, quelle='"api"', extra="", stand=""):
        return (f'\n[einstufung]\nquelle = {quelle}\nmodell = "m"\ndatum = 2026-12-02\n{extra}{stand}')

    def test_einstufung_table_is_checked_strictly(self):
        self.assertEqual(Sidecar.parse(sidecar_text('wichtigkeit = 5\n', self.table())).header.einstufung.quelle, "api")
        self.bad('wichtigkeit = 5\n', self.table('"hand"'), "quelle")
        self.bad('wichtigkeit = 5\n', self.table(extra='farbe = "rot"\n'), "farbe")
        self.bad('wichtigkeit = 5\n', self.table(stand="\n[einstufung.stand]\nwichtigkeit = \"xyz\"\n"),
                 "wichtigkeit")
        self.bad('wichtigkeit = 5\n', self.table(stand=f"\n[einstufung.stand]\ntitel = \"{FP}\"\n"), "titel")
        self.bad('wichtigkeit = 5\n', self.table(stand=f"\n[einstufung.stand]\nwichtigkeit = \"{FP.upper()}\"\n"),
                 "wichtigkeit")

    def test_valid_stand_is_kept(self):
        text = sidecar_text('wichtigkeit = 5\n', self.table(stand=f"\n[einstufung.stand]\nwichtigkeit = \"{FP}\"\n"))
        info = Sidecar.parse(text).header.einstufung
        self.assertEqual(info.stand, {"wichtigkeit": FP})
        self.assertEqual(info.datum, DAY)
        self.assertIsInstance(info, ClassificationInfo)
        self.assertIsInstance(Sidecar.parse(text).header, DocumentHeader)
