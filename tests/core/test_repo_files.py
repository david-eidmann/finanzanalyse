"""Guards against source files that never reach the repo: .gitignore blocks temp_* (atomic
writes), which also matched tests/support/temp_dirs.py - a fresh clone could not run the tests."""
import shutil
import subprocess
import unittest

from finanzanalyse.core.data_dir import DataDir


class RepoFilesTest(unittest.TestCase):
    SUFFIXES = (".py", ".sql", ".md", ".toml")

    def test_no_source_file_is_gitignored(self):
        root = DataDir.repo_root()
        if shutil.which("git") is None or not (root / ".git").exists():
            self.skipTest("kein Git-Checkout")
        files = [p.relative_to(root).as_posix()
                 for folder in ("src", "tests", "docs")
                 for p in (root / folder).rglob("*")
                 if p.is_file() and p.suffix in self.SUFFIXES and "__pycache__" not in p.parts]
        self.assertGreater(len(files), 30)
        result = subprocess.run(["git", "-C", str(root), "check-ignore", "--stdin"],
                                input="\n".join(files), capture_output=True, text=True, encoding="utf-8")
        # a temp_<name> of an atomic write that is in flight right now is gone a moment later
        ignored = [f for f in result.stdout.split("\n") if f and (root / f).exists()]
        self.assertEqual(ignored, [], "diese Dateien sperrt .gitignore - sie fehlen in jedem Clone")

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
