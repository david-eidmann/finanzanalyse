"""The page generator of the skill steuererklaerungs-dokumente (.claude/skills/.../scripts/build_html.py, a stdlib
script outside the package): a tax folder made from the skill's own templates (invented data only) renders, links
resolve, an unknown id is marked, and every break of the form stops the run with file and line and writes nothing."""
import importlib.util
import re
import sys
import unittest
from unittest import mock

from papierkram.core.data_dir import DataDir
from support.scratch_dirs import TempDirTestCase

SKILL = DataDir.repo_root() / ".claude" / "skills" / "steuererklaerungs-dokumente"
YEAR = "2031"
VALUES = {"{JAHR}": YEAR, "{FOLGEJAHR}": "2032", "{VORJAHR}": "2030", "{STAND}": "10.02.2032",
          "{VORSTAND}": "01.02.2032"}
SUMMARY = f"00_Zusammenfassung_Steuer_{YEAR}.md"
SHORT = "01_Kurzfassung_Steuerberater.md"


def load_generator():
    name = "steuer_build_html"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, SKILL / "scripts" / "build_html.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # dataclasses look the module up while the file runs
        spec.loader.exec_module(module)
    return sys.modules[name]


class TaxFolderHtmlTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.gen = load_generator()
        self.root = self.tmp / f"Steuer {YEAR}"
        self.root.mkdir()
        (self.root / "Nachweise").mkdir()
        for template, target in (("00_Zusammenfassung_Steuer_JAHR.md", SUMMARY), ("01_Kurzfassung_Steuerberater.md", SHORT),
                                 ("Zahlungen_JAHR.md", f"Nachweise/Zahlungen_{YEAR}.md")):
            self.write(target, self.fill((SKILL / "vorlagen" / template).read_text(encoding="utf-8")))
        self.make_evidence()

    @staticmethod
    def fill(text: str) -> str:
        for key, value in VALUES.items():
            text = text.replace(key, value)
        return text

    def write(self, rel: str, text: str) -> None:
        (self.root / rel).write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def make_evidence(self) -> None:
        """per numbered section its folder and one invented file for every id the section names"""
        parts = re.split(r"^(?=## )", self.read(SUMMARY), flags=re.M)
        for part in parts:
            head = re.match(r"## \d\d .*`Nachweise\\(\d\d_\w+)\\`", part)
            if not head:
                continue
            folder = self.root / "Nachweise" / head.group(1)
            folder.mkdir()
            for archive_id, ext in dict(re.findall(r"`(?:…_)?([0-9a-f]{8})(\.\w+)?`", part)).items():
                (folder / f"{YEAR}-01-01_beleg_{archive_id}{ext or '.pdf'}").write_bytes(b"%PDF-1.4 erfunden")

    def build(self, *forbidden: str):
        return self.gen.TaxFolderBuild(self.root, list(forbidden)).run()

    def assert_stops(self, pattern: str, *forbidden: str) -> None:
        with self.assertRaises(self.gen.BuildError) as caught:
            self.build(*forbidden)
        self.assertRegex(str(caught.exception), pattern)
        self.assertEqual([], sorted(p.name for p in self.root.glob("*.html")), "bei einem Abbruch wird nichts geschrieben")

    def test_templates_render_both_pages_with_resolved_links(self):
        result = self.build("Gunnar")
        full = self.read(f"00_Zusammenfassung_Steuer_{YEAR}.html")
        short = self.read("01_Kurzfassung_Steuerberater.html")
        self.assertGreater(result.full.evidence_links, 5)
        self.assertEqual((result.full.evidence_links, []), (result.full.resolved, result.full.unresolved))
        self.assertEqual((result.short.evidence_links, []), (result.short.resolved, result.short.unresolved))
        self.assertGreater(result.checked, 5)
        self.assertEqual([], result.unmentioned)
        self.assertIn('href="Nachweise/01_Lohn_David/2031-01-01_beleg_a1b2c3d4.pdf"', full)
        self.assertIn("Alle Dateien im Ordner <code>08_Haus_gefoerdert_nicht_ansetzbar</code> (2)", full)
        self.assertIn('<tr data-status="nicht-ansetzbar"', full)
        self.assertIn('<span class="badge b-fehlt">fehlt</span> nur Buchung; <strong>Jahressteuerbescheinigung', short)
        self.assertIn(f'href="00_Zusammenfassung_Steuer_{YEAR}.html#zahlungen-06"', short)
        self.assertFalse(list(self.root.glob("temp_*")))

    def test_unknown_id_is_marked_not_linked(self):
        self.write(SUMMARY, self.read(SUMMARY).replace("Keine Abweichung.", "Keine Abweichung. Älteres Papier `0f1e2d3c`."))
        result = self.build()
        self.assertEqual(["0f1e2d3c"], result.full.unresolved)
        self.assertIn('<span class="fehlend"><code>0f1e2d3c</code> <span class="fehlend-text">(nicht in der Mappe)</span>',
                      self.read(f"00_Zusammenfassung_Steuer_{YEAR}.html"))

    def test_figure_only_in_short_version_stops(self):
        self.write(SHORT, self.read(SHORT).replace("| 77,70 |", "| 77,71 |"))
        self.assert_stops(r"01_Kurzfassung_Steuerberater\.md:\d+: Betrag 77,71 steht nicht in 00_Zusammenfassung_Steuer_2031\.md")

    def test_forbidden_word_stops(self):
        payments = f"Nachweise/Zahlungen_{YEAR}.md"
        self.write(payments, self.read(payments).replace("Ertragsgutschrift", "Gutschrift für Gunnar"))
        self.assert_stops(r"Zahlungen_2031\.md:\d+: verbotenes Wort „Gunnar“", "Gunnar")

    def test_unrenderable_markdown_stops_with_file_and_line(self):
        text = self.read(SUMMARY).replace("**Abgleich LStB", "```\ncode\n```\n\n**Abgleich LStB")
        self.write(SUMMARY, text)
        line = text.splitlines().index("```") + 1
        self.assert_stops(rf"00_Zusammenfassung_Steuer_2031\.md:{line}: Markdown-Konstrukt wird nicht unterstützt")

    def test_section_table_without_status_column_stops(self):
        text = self.read(SUMMARY).replace("| Grund (Fakt) | Status |", "| Grund (Fakt) |").replace(
            "|---:|---|---|---|\n| Grundsteuer", "|---:|---|---|\n| Grundsteuer").replace(
            "| Abgabe auf das selbst bewohnte Haus | nicht ansetzbar |", "| Abgabe auf das selbst bewohnte Haus |")
        self.write(SUMMARY, text)
        self.assert_stops(r"00_Zusammenfassung_Steuer_2031\.md:\d+: Tabelle in Abschnitt 09 ohne letzte Spalte „Status“")

    def test_command_line_exit_codes(self):
        argv = ["build_html.py", str(self.root), "--verboten", "Gunnar"]
        with mock.patch.object(self.gen.logging, "basicConfig"):  # the script's console setup stays out of the suite
            with self.assertLogs("build_html", level="INFO") as logs:
                self.assertEqual(0, self.gen.main(argv))
            self.assertIn("aufgelöst", "\n".join(logs.output))
            self.write(SHORT, self.read(SHORT) + "\nNeu: 99,99\n")
            with self.assertLogs("build_html", level="ERROR") as logs:
                self.assertEqual(1, self.gen.main(argv))
        self.assertIn("ABBRUCH, nichts geschrieben", logs.output[0])


if __name__ == "__main__":
    unittest.main()
