import datetime as dt
import unittest

from documents.archive.archive_case import full_header, header_for
from finanzanalyse.documents.archive.document_header import DocumentHeader
from finanzanalyse.documents.archive.field_fingerprint import FieldFingerprint
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.archive.sidecar_error import SidecarError
from support.scratch_dirs import TempDirTestCase

SHA = "ab" * 32
GOOD = f"""+++
id = "{SHA}"
original = "Scan_0001.pdf"
eingang = 2026-11-29
absender = ""
titel = "Brief"
zusammenfassung = ""
tags = []
akten = []
frist_text = ""
handlungsbedarf = ""

[transkription]
quelle = "lokal"
modell = ""
prompt_version = 0
datum = 2026-11-29
input_tokens = 0
output_tokens = 0
+++

Hallo.
"""


class SidecarFormatTest(TempDirTestCase):
    def test_full_header_read_write_is_byte_identical(self):
        sidecar = Sidecar(full_header(b"%PDF strom"), "# Abrechnung\n\n| Posten | Betrag |\n|---|---|\n| A | 1,00 |\n")
        path = self.tmp / "a.md"
        sidecar.write(path)
        first = path.read_bytes()
        again = Sidecar.read(path)
        self.assertEqual(again, sidecar)
        again.write(path)
        self.assertEqual(path.read_bytes(), first)
        self.assertNotIn(b"\r\n", first)
        self.assertTrue(first.startswith(b"+++\nid = "))
        self.assertIn(b"\n+++\n\n# Abrechnung", first)

    def test_hand_written_canonical_file_survives_read_write(self):
        path = self.tmp / "b.md"
        path.write_bytes(GOOD.encode("utf-8"))
        Sidecar.read(path).write(path)
        self.assertEqual(path.read_bytes().decode("utf-8"), GOOD)

    def test_optional_keys_are_omitted(self):
        text = Sidecar(header_for(b"x"), "").render()
        top = text.split("[transkription]")[0]
        for key in ("datum =", "betrag_cent", "faellig", "frist =", "seiten", "nur_lokal", "[[referenzen]]",
                    "[transkription.stand]"):
            self.assertNotIn(key, top)
        self.assertIn('absender = ""', text)
        self.assertEqual(Sidecar.parse(text), Sidecar(header_for(b"x"), ""))

    def test_crlf_and_bom_from_an_editor_are_read(self):
        sidecar = Sidecar.parse("﻿" + GOOD.replace("\n", "\r\n"), "c.md")
        self.assertEqual(sidecar.header.titel, "Brief")
        self.assertEqual(sidecar.text, "Hallo.\n")

    def test_strict_header_errors_name_file_and_key(self):
        cases = {
            'titel = "Brief"': ("titel = 3", "titel"),
            "eingang = 2026-11-29": ('eingang = "2026-11-29"', "eingang"),
            f'id = "{SHA}"': ('id = "abc"', "id"),
            'original = "Scan_0001.pdf"': ('original = "Scan_0001.pdf"\nfarbe = "blau"', "farbe"),
            'absender = ""\n': ("", "absender"),
            "tags = []": ('tags = ["--"]', "tags"),
            "akten = []": ('akten = ["Versicherung/X Y"]', "akten"),
            'quelle = "lokal"': ('quelle = "scanner"', "transkription.quelle"),
            "input_tokens = 0": ("input_tokens = -1", "transkription.input_tokens"),
            "output_tokens = 0": ('output_tokens = 0\n\n[transkription.stand]\ntitel = "xyz"', "transkription.stand.titel"),
        }
        for old, (new, key) in cases.items():
            with self.subTest(key=key):
                with self.assertRaises(SidecarError) as cm:
                    Sidecar.parse(GOOD.replace(old, new, 1), "2026-11-29_brief_abababab.md")
                self.assertIn("2026-11-29_brief_abababab.md", str(cm.exception))
                self.assertIn(repr(key), str(cm.exception))

    def test_datetime_is_not_a_date(self):
        with self.assertRaises(SidecarError):
            Sidecar.parse(GOOD.replace("eingang = 2026-11-29", "eingang = 2026-11-29T10:00:00"), "d.md")

    def test_missing_header_and_bad_toml(self):
        for content in ("Hallo ohne Kopf", "+++\nid = \n+++\n", "+++\nid = 1\n"):
            with self.assertRaises(SidecarError):
                Sidecar.parse(content, "e.md")

    def test_unreadable_bytes(self):
        path = self.tmp / "f.md"
        path.write_bytes(b"+++\n\xff\xfe\n+++\n")
        with self.assertRaisesRegex(SidecarError, "UTF-8"):
            Sidecar.read(path)


class FingerprintTest(unittest.TestCase):
    def sidecar(self, **kw) -> Sidecar:
        return Sidecar(header_for(b"x", titel="Rechnung", tags=("Rechnung", "haus"), **kw), "Text\n")

    def test_stamped_fields_are_model_owned(self):
        stamped = self.sidecar().stamped()
        self.assertEqual(stamped.model_owned_fields(), frozenset(FieldFingerprint.MODEL_FIELDS))
        self.assertEqual(set(stamped.header.transkription.stand), set(FieldFingerprint.MODEL_FIELDS))

    def test_hand_changes_are_detected_and_order_whitespace_are_not(self):
        stamped = self.sidecar().stamped()
        edited = Sidecar(stamped.header.replace(titel="Rechnung Strom", tags=("haus", "rechnung"),
                                                datum=dt.date(2026, 1, 2)), "\n\nText\n\n")
        owned = edited.model_owned_fields()
        self.assertNotIn("titel", owned)
        self.assertNotIn("datum", owned)
        self.assertNotIn("tags", owned, "a changed spelling is a hand change")
        self.assertIn("text", owned)
        reordered = Sidecar(stamped.header.replace(tags=("haus", "Rechnung")), "Text")
        self.assertIn("tags", reordered.model_owned_fields())

    def test_fingerprint_is_short_hex_and_null_for_absent(self):
        self.assertRegex(FieldFingerprint.of(None), "^[0-9a-f]{12}$")
        self.assertNotEqual(FieldFingerprint.of(None), FieldFingerprint.of(""))
        self.assertEqual(FieldFingerprint.of(dt.date(2026, 1, 2)), FieldFingerprint.of("2026-01-02"))

    def test_header_is_immutable(self):
        h = header_for(b"x")
        with self.assertRaises(Exception):
            h.titel = "x"
        self.assertIsInstance(h.replace(tags=["a"]).tags, tuple)
        self.assertIsInstance(h, DocumentHeader)


if __name__ == "__main__":
    unittest.main()
