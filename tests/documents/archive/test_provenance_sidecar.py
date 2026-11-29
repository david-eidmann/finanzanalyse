"""The new sidecar keys textabdruck, fassung_von, nicht_fassung_von and [[herkunft]]: canonical
round trips (byte-identical), TOML escaping, comments, strict reading with file and key."""
import datetime as dt

from documents.archive.archive_case import full_header
from documents.archive.test_sidecar import GOOD, SHA
from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.archive.sidecar_error import SidecarError
from support.scratch_dirs import TempDirTestCase

FP = "f0" * 32
MAIN = "cd" * 32
OTHER = "ef" * 32
ODD = 'Ihre "Rechnung" \\ Nr.\t7\nzweite Zeile \x01 \u2028 Ä €'

WITH_ORIGIN = f"""+++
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
textabdruck = "{FP}"
fassung_von = "{MAIN}"
nicht_fassung_von = ["{OTHER}"]

[[referenzen]]
art = "Kundennummer"
wert = "K-1"

[[herkunft]]
art = "mail"
datum = 2026-11-26
absender = "Beispiel Service <service@beispiel.example>"
betreff = "Ihre Rechnung"
anhang = "Rechnung_2027.pdf"
message_id = "abc@beispiel.example"
mail_id = 4711

[[herkunft]]
art = "datei"
pfad = "D:\\\\ablage\\\\haus\\\\rechnung.pdf"
geaendert = 2023-05-01T12:00:00

[[herkunft]]
art = "eingang"
pfad = "Scan_0012.pdf"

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


class ProvenanceSidecarTest(TempDirTestCase):
    def roundtrip(self, sidecar: Sidecar) -> bytes:
        path = self.tmp / "a.md"
        sidecar.write(path)
        first = path.read_bytes()
        again = Sidecar.read(path)
        self.assertEqual(again, sidecar)
        again.write(path)
        self.assertEqual(path.read_bytes(), first)
        return first

    def test_hand_written_canonical_file_survives_read_write(self):
        path = self.tmp / "b.md"
        path.write_bytes(WITH_ORIGIN.encode("utf-8"))
        sidecar = Sidecar.read(path)
        h = sidecar.header
        self.assertEqual((h.textabdruck, h.fassung_von, h.nicht_fassung_von), (FP, MAIN, (OTHER,)))
        self.assertEqual([p.art for p in h.herkunft], ["mail", "datei", "eingang"])
        self.assertEqual(h.herkunft[1].pfad, "D:\\ablage\\haus\\rechnung.pdf")
        self.assertEqual(h.herkunft[1].geaendert, dt.datetime(2023, 5, 1, 12, 0))
        self.assertEqual((h.herkunft[0].mail_id, h.herkunft[0].datum), (4711, dt.date(2026, 11, 26)))
        sidecar.write(path)
        self.assertEqual(path.read_bytes().decode("utf-8"), WITH_ORIGIN)

    def test_old_sidecar_stays_byte_identical(self):
        path = self.tmp / "c.md"
        path.write_bytes(GOOD.encode("utf-8"))
        sidecar = Sidecar.read(path)
        self.assertEqual((sidecar.header.herkunft, sidecar.header.textabdruck, sidecar.header.fassung_von,
                          sidecar.header.nicht_fassung_von), ((), "", "", ()))
        sidecar.write(path)
        self.assertEqual(path.read_bytes().decode("utf-8"), GOOD)

    def test_full_header_with_odd_characters_is_byte_identical(self):
        origins = (
            Provenance.mail(datum=None, absender=f"{ODD} <a@b.example>", betreff=ODD, anhang=f"{ODD}.pdf",
                            message_id='x"y\\z@beispiel.example', mail_id=0),
            Provenance(Provenance.FILE, pfad="C:\\Users\\beispiel\\Ablage\\\"quote\"\\Ä r.pdf",
                       geaendert=dt.datetime(2026, 2, 3, 4, 5, 6)),
            Provenance(Provenance.FILE, pfad="\\\\server\\freigabe\\x.pdf"),
            Provenance(Provenance.INBOX, pfad=f"{ODD}.pdf", geaendert=dt.datetime(2026, 11, 29, 8, 15)),
        )
        header = full_header(b"%PDF strom").replace(textabdruck=FP, fassung_von=MAIN, nicht_fassung_von=(OTHER, FP),
                                                    herkunft=origins)
        first = self.roundtrip(Sidecar(header, "Text\n")).decode("utf-8")
        order = [first.index(k) for k in ("\nnur_lokal = true", "\ntextabdruck =", "\nfassung_von =",
                                         "\nnicht_fassung_von =", "\n[[referenzen]]", "\n[[herkunft]]",
                                         "\n[transkription]")]
        self.assertEqual(order, sorted(order), "canonical key order")
        self.assertIn('pfad = "C:\\\\Users\\\\beispiel', first)
        self.assertIn("geaendert = 2026-02-03T04:05:06", first)
        self.assertIn("mail_id = 0", first)
        self.assertNotIn("\ndatum = None", first)

    def test_empty_values_are_omitted(self):
        header = full_header(b"x").replace(herkunft=(Provenance.mail(datum=None, absender="", betreff="", anhang="",
                                                                      message_id=""),))
        text = Sidecar(header, "").render()
        block = text.split("[[herkunft]]\n")[1].split("\n\n")[0]
        self.assertEqual(block, 'art = "mail"')
        for key in ("textabdruck", "fassung_von", "nicht_fassung_von"):
            self.assertNotIn(key, text)
        self.roundtrip(Sidecar(header, ""))

    def test_comments_in_origin_tables_survive(self):
        text = WITH_ORIGIN.replace('art = "datei"\n', 'art = "datei"\n# von Gunnar: alter Ordner\n').replace(
            'mail_id = 4711', 'mail_id = 4711   # Nummer im Mail-Index')
        sidecar = Sidecar.parse(text, "d.md")
        self.assertEqual(sidecar.header.kommentare, ("# Nummer im Mail-Index", "# von Gunnar: alter Ordner"))
        rendered = sidecar.render()
        self.assertTrue(rendered.startswith("+++\n# Nummer im Mail-Index\n# von Gunnar: alter Ordner\nid = "))
        self.assertEqual(len(sidecar.header.herkunft), 3)
        self.roundtrip(sidecar)

    def test_empty_strings_and_lists_read_as_absent(self):
        text = (WITH_ORIGIN.replace(f'textabdruck = "{FP}"', 'textabdruck = ""')
                .replace(f'fassung_von = "{MAIN}"', 'fassung_von = ""')
                .replace(f'nicht_fassung_von = ["{OTHER}"]', "nicht_fassung_von = []"))
        h = Sidecar.parse(text, "e.md").header
        self.assertEqual((h.textabdruck, h.fassung_von, h.nicht_fassung_von), ("", "", ()))

    def test_strict_errors_name_file_and_key(self):
        name = "2026-11-29_brief_abababab.md"
        cases = [
            (f'textabdruck = "{FP}"', 'textabdruck = "ABC"', "textabdruck"),
            (f'textabdruck = "{FP}"', "textabdruck = 5", "textabdruck"),
            (f'fassung_von = "{MAIN}"', f'fassung_von = "{SHA}"', "fassung_von"),
            (f'fassung_von = "{MAIN}"', f'fassung_von = "{MAIN.upper()}"', "fassung_von"),
            (f'nicht_fassung_von = ["{OTHER}"]', f'nicht_fassung_von = ["{SHA}"]', "nicht_fassung_von"),
            (f'nicht_fassung_von = ["{OTHER}"]', f'nicht_fassung_von = ["{OTHER}", "{OTHER}"]', "nicht_fassung_von"),
            (f'nicht_fassung_von = ["{OTHER}"]', f'nicht_fassung_von = ["{MAIN}"]', "nicht_fassung_von"),
            (f'nicht_fassung_von = ["{OTHER}"]', f'nicht_fassung_von = "{OTHER}"', "nicht_fassung_von"),
            ('art = "eingang"\npfad = "Scan_0012.pdf"', 'art = "eingang"', "herkunft[3].pfad"),
            ('art = "eingang"\npfad = "Scan_0012.pdf"', 'art = "eingang"\npfad = ""', "herkunft[3].pfad"),
            ('art = "eingang"\n', 'art = "brief"\n', "herkunft[3].art"),
            ('art = "eingang"\n', "", "herkunft[3].art"),
            ("geaendert = 2023-05-01T12:00:00", 'geaendert = "2023-05-01T12:00:00"', "herkunft[2].geaendert"),
            ("geaendert = 2023-05-01T12:00:00", "geaendert = 2023-05-01", "herkunft[2].geaendert"),
            ("geaendert = 2023-05-01T12:00:00", "geaendert = 2023-05-01T12:00:00Z", "herkunft[2].geaendert"),
            ("geaendert = 2023-05-01T12:00:00", "geaendert = 2023-05-01T12:00:00.5", "herkunft[2].geaendert"),
            ("geaendert = 2023-05-01T12:00:00", 'geaendert = 2023-05-01T12:00:00\nbetreff = "x"', "herkunft[2].betreff"),
            ("mail_id = 4711", "mail_id = -1", "herkunft[1].mail_id"),
            ("mail_id = 4711", 'mail_id = "4711"', "herkunft[1].mail_id"),
            ("mail_id = 4711", 'mail_id = 4711\npfad = "x"', "herkunft[1].pfad"),
            ("datum = 2026-11-26", "datum = 2026-11-26T10:00:00", "herkunft[1].datum"),
            ('betreff = "Ihre Rechnung"', "betreff = 1", "herkunft[1].betreff"),
        ]
        for old, new, key in cases:
            with self.subTest(new=new):
                self.assertIn(old, WITH_ORIGIN)
                self.check_error(WITH_ORIGIN.replace(old, new, 1), name, key)
        for value in ('"mail"', '["x"]', "[1]"):
            with self.subTest(herkunft=value):
                self.check_error(GOOD.replace('handlungsbedarf = ""', f'handlungsbedarf = ""\nherkunft = {value}'),
                                 name, "herkunft")

    def check_error(self, text: str, name: str, key: str):
        with self.assertRaises(SidecarError) as cm:
            Sidecar.parse(text, name)
        self.assertIn(name, str(cm.exception))
        self.assertIn(repr(key), str(cm.exception))
