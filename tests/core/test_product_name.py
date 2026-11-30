"""Guards for the product name Papierkram (formerly finanzanalyse): the package, the command and its alias
'finanz', the data directory variable with its former name, and no forgotten old name in code, tests, docs,
skills and rules. What keeps the old name on purpose is listed in KEPT (names on Gunnar's machine)."""
import os
import re
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import papierkram
from papierkram.cli.main import Cli
from papierkram.core.config import Config
from papierkram.core.data_dir import DataDir


class ProductNameTest(unittest.TestCase):
    ROOT = DataDir.repo_root()
    FOLDERS = ("src", "tests", "docs", ".claude/skills", "akten", "regeln")
    FILES = ("README.md", "CLAUDE.md", "pyproject.toml", "unterlagen.cmd")
    SUFFIXES = (".py", ".md", ".toml", ".html", ".cmd", ".txt", ".json")
    FROZEN = "src/papierkram/db/migrations/"   # applied migrations are checksummed: never edited
    # the old name stays here: real places and identifiers outside the program
    KEPT = re.compile(r"backups(\\+|/)finanzanalyse|code(\\+|/)finanzanalyse|keyring_service|"
                      r"git clone <repo> finanzanalyse|Standard `finanzanalyse`|^finanzanalyse/\s*$|"
                      r"bis zur Umbenennung finanzanalyse\.log|Paket `finanzanalyse`\)|uninstall -y finanzanalyse")
    OLD_COMMAND = re.compile(r"\bfinanz\b(?![.-])")

    @staticmethod
    def generated(path: Path) -> bool:
        """build leftovers, not sources: byte code and what 'pip install -e .' writes (it lists the alias)"""
        return any(part == "__pycache__" or part.endswith(".egg-info") for part in path.parts)

    def texts(self):
        paths = [self.ROOT / f for f in self.FILES]
        paths += [p for folder in self.FOLDERS for p in (self.ROOT / folder).rglob("*")
                  if p.is_file() and p.suffix in self.SUFFIXES and not self.generated(p)]
        for path in paths:
            rel = path.relative_to(self.ROOT).as_posix()
            if path.is_file() and not rel.startswith(self.FROZEN) and path != Path(__file__).resolve():
                yield rel, path.read_text(encoding="utf-8")

    def test_no_forgotten_old_name(self):
        found = []
        for rel, text in self.texts():
            for number, line in enumerate(text.splitlines(), 1):
                if "finanzanalyse" in line and not self.KEPT.search(line):
                    found.append(f"{rel}:{number}: {line.strip()}")
                if self.OLD_COMMAND.search(line) and "alias" not in line.lower() and "FINANZ_DATA_DIR" not in line:
                    found.append(f"{rel}:{number}: {line.strip()}")
        self.assertEqual([], found)

    def test_command_and_alias_run_the_same_function(self):
        scripts = tomllib.loads((self.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
        self.assertEqual({"papierkram": "papierkram.cli.main:main", "finanz": "papierkram.cli.main:main"}, scripts)
        self.assertEqual("papierkram", Cli.PROG)
        self.assertEqual("papierkram", papierkram.__name__)

    def test_keyring_service_keeps_the_former_name(self):
        # renaming it would orphan the backup key in the credential manager (docs/backup.md)
        self.assertEqual("finanzanalyse", Config().backup_keyring_service)

    def test_data_dir_variable_new_name_wins_old_name_still_read(self):
        new, old = str(self.ROOT / "neu"), str(self.ROOT / "alt")
        with mock.patch.dict(os.environ, {"PAPIERKRAM_DATA_DIR": new, "FINANZ_DATA_DIR": old}):
            self.assertEqual(Path(new).resolve(), DataDir.resolve().root)
        with mock.patch.dict(os.environ, {"FINANZ_DATA_DIR": old}):
            os.environ.pop("PAPIERKRAM_DATA_DIR", None)
            self.assertEqual(Path(old).resolve(), DataDir.resolve().root)

    def test_log_file_and_database_names(self):
        data = DataDir(self.ROOT / "daten-beispiel")
        self.assertEqual("papierkram.log", data.log_path.name)
        self.assertEqual("finanz.db", data.db_path.name)   # the live database keeps its name


if __name__ == "__main__":
    unittest.main()
