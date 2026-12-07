"""Folder trees into the archive (design 'Quellen' 2.3, 2.4): regeln/archivquellen.toml read strictly,
only document types read, exclusions, no links followed, the data dir never entered - and the
guarantee: a source outside daten/inbox/ is never moved, changed or deleted, whatever the run does
(dry, real, success, duplicate, failure, budget stop). Invented data only."""
import os
import tomllib
from pathlib import Path

from documents.intake.intake_case import IntakeCase
from documents.intake.test_source_location import junction
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.intake.intake_error import IntakeError
from papierkram.documents.intake.source_rules import SourceRules
from papierkram.documents.transcription.errors import TranscriptionRefusedError

REPO = Path(__file__).resolve().parents[3]


class SourceRulesTest(IntakeCase):
    def test_the_committed_file(self):
        rules = SourceRules.from_file(REPO / "regeln" / SourceRules.FILE_NAME)
        self.assertEqual(rules.bank_folders, ("bankenscheiße",))
        self.assertEqual(rules.mixed_bank_folders, ("*kontoausz*",))
        self.assertEqual(rules.excluded_folders, (".git", ".venv", "venv", "__pycache__", "site-packages",
                                                  "node_modules", "*_files", "*.files"))
        self.assertEqual(rules.excluded_senders, ())
        for sha in rules.released_bank_files:  # Gunnar's explicit releases: content hashes, nothing else
            self.assertRegex(sha, r"^[0-9a-f]{64}$")

    MIXED = {"bankunterlagen_gemischt": []}
    FREE = {"freigabe": {"bankunterlagen_sha256": []}}
    FULL = {"mail": {"ohne_absender": [], "ohne_adresse": [], "ohne_ordner": []},
            "ordner": {"bankunterlagen": ["bank"], **MIXED, "ausschluss": []}, **FREE}

    def test_fails_closed_missing_file_missing_key_or_an_empty_bank_list_is_an_error(self):
        with self.assertRaisesRegex(IntakeError, "fehlt - ohne die Regeln"):
            SourceRules.from_file(self.tmp / "fehlt.toml")
        with self.assertRaisesRegex(IntakeError, "nicht lesbar"):
            SourceRules.from_file(self.tmp)          # a folder: unreadable as a file
        mixed = self.MIXED
        for data, fragment in (({}, "[mail] ohne_absender fehlt"),
                               ({"mail": {"ohne_absender": [], "ohne_adresse": [], "ohne_ordner": []}, "ordner": {**mixed, "ausschluss": []}},
                                "[ordner] bankunterlagen fehlt"),
                               ({"mail": {"ohne_absender": [], "ohne_adresse": [], "ohne_ordner": []}, "ordner": {"bankunterlagen": ["b"], "ausschluss": []}},
                                "[ordner] bankunterlagen_gemischt fehlt"),
                               ({"mail": {"ohne_absender": [], "ohne_adresse": [], "ohne_ordner": []}, "ordner": {"bankunterlagen": ["b"], **mixed}},
                                "[ordner] ausschluss fehlt"),
                               ({**self.FULL, "freigabe": {}}, "[freigabe] bankunterlagen_sha256 fehlt"),
                               ({k: v for k, v in self.FULL.items() if k != "freigabe"},
                                "[freigabe] bankunterlagen_sha256 fehlt"),
                               ({**self.FULL, "freigabe": {"bankunterlagen_sha256": ["ab" * 31]}},
                                f"'{'ab' * 31}' ist keine sha256"),
                               ({**self.FULL, "freigabe": {"bankunterlagen_sha256": ["g" * 64]}},
                                "ist keine sha256 .64 Hex-Zeichen erwartet"),
                               ({**self.FULL, "freigabe": {"bankunterlagen_sha256": "ab"}}, "Liste von Texten"),
                               ({**self.FULL, "ordner": {"bankunterlagen": [], **mixed, "ausschluss": []}},
                                "bankunterlagen ist leer"),
                               ({**self.FULL, "ordner": {"bankunterlagen": ["b"], **mixed, "ausschluss": [],
                                                         "keine_bankunterlagen": True}}, "eines von beiden"),
                               ({**self.FULL, "ordner": {"bankunterlagen": [], **mixed, "ausschluss": [],
                                                         "keine_bankunterlagen": "ja"}}, "true oder false"),
                               ({**self.FULL, "ordner": {"bankunterlagen": ["b"], "bankunterlagen_gemischt": "x",
                                                         "ausschluss": []}}, "Liste von Texten")):
            with self.subTest(data=data), self.assertRaisesRegex(IntakeError, fragment.replace("[", r"\[")
                                                                 .replace("]", r"\]")):
                SourceRules.from_data(data)
        rules = SourceRules.from_data({**self.FULL, "ordner": {"bankunterlagen": [], **mixed, "ausschluss": [],
                                                               "keine_bankunterlagen": True}})
        self.assertEqual(rules.bank_folders, (), "an empty bank list said on purpose is allowed")
        self.assertEqual(SourceRules.from_data(self.FULL).bank_folders, ("bank",))
        self.assertEqual(SourceRules.from_data(self.FULL).mixed_bank_folders, (), "an empty mixed list is allowed")
        released = SourceRules.from_data({**self.FULL, "freigabe": {"bankunterlagen_sha256": ["AB" * 32, "ab" * 32]}})
        self.assertEqual(released.released_bank_files, ("ab" * 32,), "lower case, once")

    def test_a_run_without_the_rules_file_stops_before_anything_is_sent(self):
        rules_dir = self.tmp / "regeln_ohne"
        rules_dir.mkdir()
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes()
                             + f'\n[analysis]\nregeln = "{rules_dir.as_posix()}"\n'.encode())
        self.put(self.outside / "bankenscheiße" / "brief.txt", "Erfundener Brief.\n")
        code, out, err = self.cli("dokumente", "intake", str(self.outside))
        self.assertNotEqual(code, 0)
        self.assertIn("archivquellen.toml: fehlt", out + err)
        self.assertEqual(self.api_names(), [])

    def test_a_present_file_is_strict(self):
        for data, fragment in (({"post": {}}, "unbekannte Tabelle [post]"),
                               ({"ordner": {"bank": []}}, "[ordner] bank: unbekannter Schlüssel"),
                               ({"ordner": {"ausschluss": "x"}}, "[ordner] ausschluss: Liste von Texten"),
                               ({"mail": {"ohne_absender": [1]}}, "[mail] ohne_absender: Liste von Texten"),
                               ({"mail": []}, "[mail] muss eine Tabelle sein")):
            with self.subTest(data=data), self.assertRaisesRegex(IntakeError, fragment.replace("[", r"\[")
                                                                 .replace("]", r"\]")):
                SourceRules.from_data(data)
        bad = self.put(self.tmp / "kaputt.toml", "[ordner\n")
        with self.assertRaisesRegex(IntakeError, "kein gültiges TOML"):
            SourceRules.from_file(bad)

    def test_matching(self):
        rules = SourceRules(excluded_folders=("*_files", "venv"))
        self.assertEqual(rules.is_excluded("a/Seite_FILES/b.pdf"), "*_files")
        self.assertEqual(rules.is_excluded("projekt/VENV/x.pdf"), "venv")
        self.assertIsNone(rules.is_excluded("projekt/venv2/x.pdf"))
        self.assertEqual(rules.is_excluded("a/b.pdf", extra=("a/*.pdf",)), "a/*.pdf", "the relative path counts")
        self.assertEqual(SourceRules.matches("STRASSE", ["straße"]), "straße")


class FolderIntakeTest(IntakeCase):
    def setUp(self):
        super().setUp()
        root = self.outside
        self.rechnung = self.put(root / "haus" / "rechnung.txt", "Erfundene Rechnung.\n")
        self.pdf(root / "haus" / "brief.pdf", "Erfundener Brief")
        self.put(root / "haus" / "skript.py", "print(1)\n")
        self.put(root / "haus" / "daten.rtf", "x")     # a type that is not supported
        self.put(root / "haus" / "__pycache__" / "x.txt", "Cache.\n")
        self.put(root / "projekt" / "venv" / "lizenz.txt", "Lizenz.\n")
        self.put(root / "web" / "Seite_files" / "bild.png", b"\x89PNG")
        self.put(root / "alt" / "notiz.txt", "Erfundene Notiz.\n")
        self.put(root / ".versteckt" / "x.txt", "Versteckt.\n")
        self.put(root / "temp_halb.txt", "halb")

    def test_only_document_types_are_read_and_the_rest_is_counted(self):
        out = self.run_ok("dokumente", "intake", str(self.outside), "--ohne", "ALT")
        self.assertEqual(sorted(self.api_names()), ["brief.pdf", "rechnung.txt"])
        self.assertIn("1 Datei(en) bewusst ausgelassen (keine Unterlage): .py 1", out)
        self.assertIn("1 Datei(en) nicht unterstützt (wie sie hineinkommen: 'papierkram dokumente nicht-aufgenommen'): .rtf 1", out)
        self.assertIn("6 Datei(en) ausgelassen (", out)
        for pattern in ("__pycache__: 1 Ordner, 1 Datei(en)", "venv: 1 Ordner, 1 Datei(en)",
                        "*_files: 1 Ordner, 1 Datei(en)", "ALT: 1 Ordner, 1 Datei(en)",
                        "ignoriert (versteckt, temp_*, desktop.ini): 1 Ordner, 2 Datei(en)"):
            self.assertIn(pattern, out)
        header = self.sidecar(self.sha(self.rechnung)).header
        self.assertEqual(header.herkunft, (Provenance.file(self.rechnung),))
        self.assertEqual(header.herkunft[0].art, "datei")
        self.assertEqual(header.herkunft[0].pfad, str(self.rechnung.absolute()))

    def test_left_out_folders_count_their_files(self):
        """MINOR 33/34: a '.venv' and a '*_files' folder with many files are counted with all of them"""
        for n in range(5):
            self.put(self.outside / "projekt" / ".venv" / "lib" / f"m{n}.txt", "x")
            self.put(self.outside / "web" / "Seite_files" / f"b{n}.png", b"\x89PNG")
        self.put(self.outside / "haus" / "desktop.ini", "x")
        out = self.run_ok("dokumente", "intake", str(self.outside), "--ohne", "alt", "--dry-run")
        self.assertIn(".venv: 1 Ordner, 5 Datei(en)", out)
        self.assertIn("*_files: 1 Ordner, 6 Datei(en)", out)
        self.assertIn("ignoriert (versteckt, temp_*, desktop.ini): 1 Ordner, 3 Datei(en)", out)

    def test_links_are_not_followed(self):
        target = self.tmp / "anderswo"
        self.put(target / "fremd.txt", "Erfundenes Fremdes.\n")
        if not junction(self.outside / "verknuepft", target):
            self.skipTest("no junction on this system")
        out = self.run_ok("dokumente", "intake", str(self.outside), "--ohne", "alt")
        self.assertNotIn("fremd.txt", self.api_names())
        self.assertIn("1 Verknüpfung(en) nicht verfolgt", out)

    def test_the_data_dir_is_never_entered_and_folders_inside_it_are_refused(self):
        os.makedirs(self.data / "bank", exist_ok=True)
        self.put(self.data / "bank" / "umsatz.txt", "Erfundene Bankdatei.\n")
        out = self.run_ok("dokumente", "intake", str(self.tmp), "--ohne", "quelle", "--ohne", "anderswo")
        self.assertNotIn("umsatz.txt", self.api_names())
        self.assertIn("der Datenordner wird nie gelesen", out)
        for folder in (self.zone, self.data / "dokumente", self.data / "bank", self.data):
            folder.mkdir(parents=True, exist_ok=True)
            with self.subTest(folder=folder.name):
                code, out, err = self.cli("dokumente", "intake", str(folder))
                self.assertNotEqual(code, 0)
                self.assertIn("als Ordner nicht einlesbar", out + err)

    def test_a_missing_or_existing_file_next_to_a_folder(self):
        out = self.run_ok("dokumente", "intake", str(self.outside / "alt"), str(self.rechnung))
        self.assertEqual(sorted(self.api_names()), ["notiz.txt", "rechnung.txt"])
        self.assertIn("Ordner", out)


class SourceGuaranteeTest(IntakeCase):
    """every file of the source tree keeps its bytes and mtime, and no file is added"""

    def snapshot(self) -> dict:
        return {p.relative_to(self.outside).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(self.outside.rglob("*")) if p.is_file()}

    def test_dry_and_real_with_success_duplicate_failure_and_budget_stop(self):
        for n in range(4):
            self.put(self.outside / "a" / f"brief{n}.txt", f"Erfundener Brief {n}.\n")
        self.put(self.outside / "a" / "zweimal.txt", "Erfundener Brief 0.\n")       # duplicate of brief0
        self.put(self.outside / "b" / "abgelehnt.txt", "Erfundene Ablehnung.\n")
        self.put(self.outside / "b" / "tabelle.xlsx", "x")
        self.pdf(self.outside / "b" / "kaputt.pdf", "x")
        (self.outside / "b" / "kaputt.pdf").write_bytes(b"%PDF-1.4 kein echtes pdf")
        self.api.results["abgelehnt.txt"] = TranscriptionRefusedError("abgelehnt.txt: abgelehnt")
        before = self.snapshot()
        runs = [("--dry-run",), ("--dry-run", "--budget", "0.03"), ("--budget", "0.03"), (), ()]
        for extra in runs:
            with self.subTest(run=extra):
                self.cli("dokumente", "intake", str(self.outside), *extra)
                self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.indexed()), 4, "brief0..3 stored once each, the twin recorded")
        doc = self.sidecar(self.sha(b"Erfundener Brief 0.\n"))
        self.assertEqual(sorted(Path(p.pfad).name for p in doc.header.herkunft), ["brief0.txt", "zweimal.txt"])

    def test_release_refuses_outside_the_inbox_without_an_explicit_move(self):
        from papierkram.documents.intake.intake_source import IntakeSource
        from papierkram.documents.intake.source_location import SourceLocation
        location = SourceLocation(DataDir(self.data))
        inside = self.drop("x.txt", "x")
        outside = self.put(self.outside / "y.txt", "y")
        self.assertTrue(location.in_inbox(inside))
        self.assertFalse(location.in_inbox(outside))
        source = IntakeSource(outside, IntakeSource.FILE, remove_after=True)     # a future caller's mistake
        self.assertFalse(source.explicit_move)
        self.run_ok("dokumente", "intake", str(outside))
        self.assertTrue(outside.is_file())

    def test_a_future_caller_asking_to_remove_an_outside_file_is_refused(self):
        from unittest import mock
        from papierkram.documents.intake.intake_source import IntakeSource
        from papierkram.documents.intake.source_collector import SourceCollector
        outside = self.put(self.outside / "y.txt", "Erfundenes Y.\n")
        wrong = IntakeSource(outside, IntakeSource.FILE, remove_after=True)
        with mock.patch.object(SourceCollector, "files", return_value=[wrong]):
            out, _ = self.run_fails("dokumente", "intake", str(outside))
        self.assertIn("y.txt: liegt nicht im Eingang daten/inbox/ - wird nicht gelöscht", out)
        self.assertTrue(outside.is_file())

    def test_akten_add_verschieben_still_moves(self):
        self.akte("haus/beispiel")
        outside = self.put(self.outside / "z.txt", "Erfundenes Z.\n")
        self.run_ok("akten", "add", str(outside), "--akte", "haus/beispiel", "--verschieben")
        self.assertFalse(outside.exists())
        self.assertEqual(len(self.indexed()), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
