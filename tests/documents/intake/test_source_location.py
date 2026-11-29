"""Re-check of the archive review (B1-rest): a file below lokal/ stays local whatever spelling
reaches it - the '\\\\?\\' prefix, a UNC path to the same folder, a junction inside lokal/ that points
elsewhere - and a place that cannot be told counts as local (fail closed)."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from documents.intake.intake_case import IntakeCase
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.intake.source_location import SourceLocation


def junction(link: Path, target: Path) -> bool:
    """a directory junction (no privilege needed); False where the OS refuses"""
    if sys.platform != "win32":
        return False
    import _winapi
    try:
        _winapi.CreateJunction(str(target), str(link))
    except OSError:
        return False
    return link.is_dir()


class LocalZoneSpellingTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.secret = self.put(self.local_zone / "sub" / "geheim.txt", "Erfundenes Geheimnis.\n")

    def assert_stays_local(self, given: str) -> None:
        self.run_ok("dokumente", "intake", given)
        self.assertEqual(self.api_names(), [])
        header = self.sidecar(self.sha(b"Erfundenes Geheimnis.\n")).header
        self.assertTrue(header.nur_lokal)
        self.assertEqual(header.transkription.quelle, "lokal")

    @unittest.skipUnless(sys.platform == "win32", "Windows path form")
    def test_extended_length_prefix(self):
        self.assert_stays_local("\\\\?\\" + str(self.secret.resolve()))

    @unittest.skipUnless(sys.platform == "win32", "Windows path form")
    def test_unc_path_to_the_same_folder(self):
        full = self.secret.resolve()
        unc = Path("\\\\localhost\\" + full.drive[0] + "$" + str(full)[2:])
        try:
            if not unc.is_file():
                self.skipTest("administrative share not reachable")
        except OSError:
            self.skipTest("administrative share not reachable")
        self.assert_stays_local(str(unc))

    def test_junction_inside_lokal_pointing_elsewhere(self):
        elsewhere = self.outside / "woanders"
        elsewhere.mkdir()
        if not junction(self.local_zone / "verknuepft", elsewhere):
            self.skipTest("no junction on this system")
        self.secret.unlink()
        self.put(elsewhere / "geheim.txt", "Erfundenes Geheimnis.\n")
        self.assert_stays_local(str(self.local_zone / "verknuepft" / "geheim.txt"))

    def test_junction_from_outside_into_lokal(self):
        if not junction(self.outside / "zu_lokal", self.local_zone):
            self.skipTest("no junction on this system")
        self.assert_stays_local(str(self.outside / "zu_lokal" / "sub" / "geheim.txt"))


class FailClosedTest(IntakeCase):
    def test_a_place_that_cannot_be_told_counts_as_local(self):
        brief = self.put(self.outside / "brief.txt", "Erfundener Brief.\n")
        self.local_zone.mkdir(parents=True)
        location = SourceLocation(DataDir(self.data))
        self.assertFalse(location.in_local_zone(brief))
        real_stat = os.stat
        zone = os.path.normcase(str(self.local_zone))

        def stat(path, *args, **kwargs):
            if os.path.normcase(str(path)) != zone:
                raise PermissionError(13, "Zugriff verweigert", str(path))
            return real_stat(path, *args, **kwargs)

        with mock.patch("finanzanalyse.documents.intake.source_location.os.stat", side_effect=stat):
            self.assertTrue(location.in_local_zone(brief))
            self.assertFalse(location.is_zone_child(brief))      # never moved on a guess

    def test_a_missing_ancestor_is_not_the_zone(self):
        self.local_zone.mkdir(parents=True)
        location = SourceLocation(DataDir(self.data))
        self.assertFalse(location.in_local_zone(self.outside / "fehlt" / "brief.txt"))
        self.assertTrue(location.in_local_zone(self.local_zone / "fehlt" / "brief.txt"))
