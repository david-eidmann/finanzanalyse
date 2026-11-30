"""ZipStaging: the run's folder for ZIP members lies in the data dir outside the drop zone and is gone
when the run ends - also when the run fails, also with a read-only file in it."""
import os
import stat

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.intake.zip_staging import ZipStaging
from support.scratch_dirs import TempDirTestCase


class ZipStagingTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.data = DataDir(self.tmp / "daten")
        self.data.root.mkdir()

    def test_gone_after_the_run_and_never_in_the_drop_zone(self):
        zone_file = self.data.documents_inbox / "brief.pdf"
        zone_file.parent.mkdir(parents=True)
        zone_file.write_bytes(b"x")
        with ZipStaging(self.data) as staging:
            folder = staging.folder()
            (folder / "a.pdf").write_bytes(b"a")
            os.chmod(folder / "a.pdf", stat.S_IREAD)        # read-only attribute on Windows
            self.assertIn(self.data.root, staging.path.parents)
            self.assertNotIn(self.data.documents_inbox, staging.path.parents)
            self.assertEqual(list(self.data.documents_inbox.iterdir()), [zone_file])
        self.assertFalse(staging.path.exists())
        self.assertFalse((self.data.inbox / ZipStaging.NAME).exists())
        self.assertTrue(zone_file.is_file())

    def test_gone_when_the_run_fails(self):
        with self.assertRaises(KeyboardInterrupt):
            with ZipStaging(self.data) as staging:
                (staging.folder() / "a.pdf").write_bytes(b"a")
                raise KeyboardInterrupt
        self.assertFalse(staging.path.exists())
        self.assertEqual(list(self.data.root.iterdir()), [])     # inbox/ was created by the run: gone too
