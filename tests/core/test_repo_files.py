"""Guards for .gitignore: no source file may be ignored (temp_* of the atomic writes once matched a
test helper - a fresh clone could not run the tests), documents under akten/ stay committable, and
data dropped into the repo root or into daten/ stays out."""
import shutil
import subprocess
import unittest

from finanzanalyse.core.data_dir import DataDir


class RepoFilesTest(unittest.TestCase):
    SUFFIXES = (".py", ".sql", ".md", ".toml")

    def ignored(self, paths, *options) -> set[str]:
        """the paths .gitignore excludes; NUL-separated, so Windows text mode cannot append a CR"""
        root = DataDir.repo_root()
        if shutil.which("git") is None or not (root / ".git").exists():
            self.skipTest("kein Git-Checkout")
        result = subprocess.run(["git", "-C", str(root), "check-ignore", "-z", "--stdin", *options],
                                input="\0".join(paths).encode("utf-8"), capture_output=True)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        return {p for p in result.stdout.decode("utf-8").split("\0") if p}

    def test_no_source_file_is_gitignored(self):
        root = DataDir.repo_root()
        files = [p.relative_to(root).as_posix()
                 for folder in ("src", "tests", "docs")
                 for p in (root / folder).rglob("*")
                 if p.is_file() and p.suffix in self.SUFFIXES and "__pycache__" not in p.parts]
        self.assertGreater(len(files), 30)
        # a temp_<name> of an atomic write that is in flight right now is gone a moment later
        ignored = sorted(f for f in self.ignored(files) if (root / f).exists())
        self.assertEqual(ignored, [], "diese Dateien sperrt .gitignore - sie fehlen in jedem Clone")

    def test_documents_are_never_committed_and_akte_toml_is(self):
        expected = {"akten/x/y/dokumente/2026-01-01_police_test.pdf": True,
                    "akten/x/y/dokumente/2026-01-01_police_test.PDF": True,
                    "akten/x/y/dokumente/scan.jpg": True, "akten/x/y/dokumente/scan.JPEG": True,
                    "akten/x/y/dokumente/scan.png": True, "akten/x/y/dokumente/scan.Tif": True,
                    "akten/x/y/dokumente/scan.tiff": True,
                    "akten/_unsortiert/2026-01-01_schreiben_test.pdf": True,
                    "akten/_unsortiert/scan.png": True,
                    "akten/x/y/akte.toml": False, "akten/x/y/notizen.md": False,
                    "daten/anything": True, "daten/bank/b/k/auszug.pdf": True,
                    "x.csv": True, "x.CSV": True, "x.pdf": True, "x.PDF": True}
        # --no-index: the rules alone decide, whether a path is tracked or exists does not matter
        ignored = self.ignored(expected, "--no-index")
        self.assertEqual({path: path in ignored for path in expected}, expected)

    def test_migrations_are_pinned_to_lf(self):
        root = DataDir.repo_root()
        if shutil.which("git") is None or not (root / ".git").exists():
            self.skipTest("kein Git-Checkout")
        result = subprocess.run(["git", "-C", str(root), "check-attr", "eol", "--",
                                 "src/finanzanalyse/db/migrations/0001_core_tables.sql"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertIn("eol: lf", result.stdout)

    def test_non_python_files_are_declared_as_package_data(self):
        """a file read at runtime that pyproject.toml does not ship works only in an editable install"""
        import fnmatch
        import tomllib
        root = DataDir.repo_root()
        with open(root / "pyproject.toml", "rb") as f:
            declared = tomllib.load(f)["tool"]["setuptools"]["package-data"]
        src = root / "src"
        missing = []
        for path in (src / "finanzanalyse").rglob("*"):
            if not path.is_file() or path.suffix in (".py", ".pyc") or path.name.startswith("temp_"):
                continue
            package = ".".join(path.parent.relative_to(src).parts)
            while not (src / package.replace(".", "/") / "__init__.py").is_file():
                package = package.rpartition(".")[0]  # a data folder like db/migrations
            rel = path.relative_to(src / package.replace(".", "/")).as_posix()
            patterns = declared.get(package, []) + declared.get("*", [])
            if not any(fnmatch.fnmatch(rel, pattern) for pattern in patterns):
                missing.append(f"{package}: {rel}")
        self.assertEqual(missing, [])

    def test_packaged_data_is_found_through_importlib(self):
        from importlib import resources
        migrations = resources.files("finanzanalyse.db") / "migrations"
        self.assertTrue((migrations / "0001_core_tables.sql").is_file())


if __name__ == "__main__":
    unittest.main()
