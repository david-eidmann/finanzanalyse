"""Test base for the intake: an initialised data dir and an akten/ tree below the temp dir (never the
real daten/), TranscriberFactory.create patched - an API FakeTranscriber for local=False and a
recording LocalTranscriber for local=True - so no test reaches the network. No test reads a real key
either: the preview asks TranscriberFactory.key_source() directly (not through create), and that is
answered with an invented key by KeyIsolation (installed by TempDirTestCase). The back-off of
RetryingTranscriber records its sleeps instead of waiting."""
import datetime as dt
import hashlib
from pathlib import Path
from unittest import mock

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from finanzanalyse.db.database import Database
from finanzanalyse.documents.archive.document_store import DocumentStore
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.intake.retrying_transcriber import RetryingTranscriber
from finanzanalyse.documents.transcription.transcriber_factory import TranscriberFactory
from finanzanalyse.core.data_dir import DataDir
from documents.intake.recording_local_transcriber import RecordingLocalTranscriber
from support.cli_case import CliCase
from support.fake_transcriber import FakeTranscriber

TODAY = dt.date.today()


class IntakeCase(CliCase):
    def setUp(self):
        super().setUp()
        code, _, err = self.finanz("init")
        self.assertEqual(code, 0, err)
        self.akten = self.tmp / "akten"
        self.akten.mkdir()
        settings = self.data / "settings.toml"
        root = str(self.akten).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[akten]\nverzeichnis = "{root}"\n'.encode())
        self.api = FakeTranscriber()
        self.local = RecordingLocalTranscriber()
        self.create_calls: list[tuple] = []
        patcher = mock.patch.object(TranscriberFactory, "create", side_effect=self._create)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sleeps: list[float] = []       # the back-off never waits in a test: a fake clock it advances
        self.clock = [1000.0]
        for name, fake in (("wait", self._sleep), ("now", lambda: self.clock[0])):
            patcher = mock.patch.object(RetryingTranscriber, name, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.zone = self.data / "inbox" / "dokumente"
        self.local_zone = self.zone / "lokal"
        self.outside = self.tmp / "quelle"
        self.outside.mkdir()

    def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.clock[0] += seconds

    def _create(self, ctx, model, local):
        self.create_calls.append((model, local))
        return self.local if local else self.api

    # --- files ---------------------------------------------------------------------------------------
    @staticmethod
    def put(path: Path, data: bytes | str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return path

    def drop(self, name: str, data: bytes | str, local: bool = False) -> Path:
        return self.put((self.local_zone if local else self.zone) / name, data)

    def pdf(self, path: Path, *lines: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        return StatementPdfWriter().write(path, [[(50, 50 + 20 * i, t) for i, t in enumerate(lines)]])

    @staticmethod
    def sha(path_or_bytes) -> str:
        data = path_or_bytes if isinstance(path_or_bytes, bytes) else Path(path_or_bytes).read_bytes()
        return hashlib.sha256(data).hexdigest()

    @property
    def store(self) -> DocumentStore:
        return DocumentStore(DataDir(self.data))

    def store_files(self) -> list[str]:
        root = self.data / "dokumente"
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())

    def sidecar(self, sha: str) -> Sidecar:
        doc = self.store.find(sha)
        self.assertIsNotNone(doc, f"{sha[:8]} not in the store")
        return doc.sidecar

    def rows(self, sql: str, params=()) -> list:
        db = Database(self.data / "finanz.db")
        try:
            return [tuple(r) for r in db.query(sql, params)]
        finally:
            db.close()

    def indexed(self) -> list[str]:
        return [r[0] for r in self.rows("SELECT sha256 FROM document ORDER BY sha256")]

    def tree(self) -> dict[str, bytes]:
        """every file below the data dir except the log and the DB files (dry-run: nothing written)"""
        return {p.relative_to(self.data).as_posix(): p.read_bytes() for p in sorted(self.data.rglob("*"))
                if p.is_file() and not p.name.startswith(("finanzanalyse.log", "finanz.db"))}

    def api_names(self) -> list[str]:
        return [r.file_name for r in self.api.requests]

    def akte(self, key: str, contract_number: str | None = None) -> None:
        """an Akte folder; with a contract number also its contract index row (as 'akten sync' writes it)"""
        (self.akten / key).mkdir(parents=True, exist_ok=True)
        if contract_number:
            db = Database(self.data / "finanz.db")
            try:
                db.execute("INSERT INTO contract (akte_key, area, title, contract_number) VALUES (?, ?, ?, ?)",
                           (key, key.split("/")[0], "Erfundener Vertrag", contract_number))
            finally:
                db.close()

    def run_ok(self, *argv) -> str:
        code, out, err = self.finanz(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def run_fails(self, *argv) -> tuple[str, str]:
        code, out, err = self.finanz(*argv)
        self.assertEqual(code, 1, out + err)
        return out, err
