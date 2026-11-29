"""'finanz ui': the start sequence (refresh, close the command's connection, serve, browser), stop from a thread
and by Ctrl+C, the token kept out of the log file, port errors, --verknuepfung with a fake runner."""
import _thread
import argparse
import http.client
import io
import json
import socket
import sqlite3
import subprocess
import threading
import time
import unittest
import webbrowser
from pathlib import Path
from unittest import mock

from documents.archive.archive_case import ArchiveCase
from finanzanalyse.app_context import AppContext
from finanzanalyse.cli.output import Output
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.intake.archive_run_lock import ArchiveRunLock
from finanzanalyse.ui.browser_opener import BrowserOpener
from finanzanalyse.ui.commands.ui_command import UiCommand
from finanzanalyse.ui.desktop_shortcut import DesktopShortcut
from finanzanalyse.ui.local_server import LocalServer
from finanzanalyse.ui.page import Page
from ui.ui_case import STAND_IN_PAGE, TODAY


def fetch(server: LocalServer, path: str, token: bool = True):
    """(status, body) of a GET with the right Host header; token from the server's settings"""
    if token:
        path += "?" + server.settings.token_query()
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


class UiCommandTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.page_patch = mock.patch.object(Page, "load", return_value=Page(STAND_IN_PAGE))
        self.page_patch.start()
        self.addCleanup(self.page_patch.stop)
        self.seen = {}

    def serving(self, client):
        """patch LocalServer.serve: start client(server) in a thread, then serve for real; client must stop it"""
        original = LocalServer.serve
        failures = []

        def run_client(server):
            try:
                client(server)
            except BaseException as e:  # noqa: BLE001 - reported to the test below
                failures.append(e)
            finally:
                server.stop()

        def serve(server):
            self.seen["thread"] = threading.Thread(target=run_client, args=(server,), daemon=True)
            self.seen["thread"].start()
            return original(server)
        self.addCleanup(lambda: failures and self.fail(f"client failed: {failures[0]!r}"))
        self.failures = failures
        return mock.patch.object(LocalServer, "serve", serve)

    def check_failures(self):
        if self.failures:
            raise self.failures[0]

    # --- the whole command through the CLI -------------------------------------------------------------
    def test_start_serves_the_archive_and_stops_cleanly(self):
        doc = self.put(b"erfunden, kommt erst durch den Start in den Index", name="Scan.pdf")
        self.ctx.close()

        def client(server):
            status, body = fetch(server, "/api/app")
            self.seen["app"] = (status, json.loads(body))
            self.seen["forbidden"] = fetch(server, "/api/app", token=False)[0]
            self.seen["original"] = fetch(server, f"/original/{doc.sha256}")
            writer = sqlite3.connect(self.ctx.data_dir.db_path, timeout=0, isolation_level=None)
            try:
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("COMMIT")
                self.seen["checkpoint_busy"] = writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            finally:
                writer.close()

        with self.serving(client), mock.patch.object(webbrowser, "open", side_effect=AssertionError("browser")):
            code, out, err = self.finanz("ui", "--kein-browser")
        self.check_failures()
        self.assertEqual(code, 0, err)
        status, app = self.seen["app"]
        self.assertEqual(status, 200)
        self.assertEqual(app["titel"], "Unterlagen")
        self.assertIsNotNone(app["index"]["aufgefrischt"])
        self.assertIsNone(app["index"]["archivlauf"])
        self.assertEqual(self.seen["forbidden"], 403)
        self.assertEqual(self.seen["original"][0], 200, "the start refreshed the index")
        self.assertEqual(self.seen["checkpoint_busy"], 0)
        self.assertIn("http://127.0.0.1:", out)
        self.assertIn("?t=", out)
        self.assertIn("beendet", out)
        # the token is on the console, never in the log file
        token = out.split("?t=", 1)[1].split()[0]
        self.assertGreaterEqual(len(token), 40)
        log_text = self.ctx.data_dir.log_path.read_text(encoding="utf-8")
        self.assertIn("UiCommand", log_text)
        self.assertNotIn(token, log_text)
        self.assertNotIn(token[:10], log_text)

    def test_browser_gets_the_url_with_token(self):
        with self.serving(lambda server: None), mock.patch.object(webbrowser, "open", return_value=True) as opened:
            code, out, err = self.finanz("ui")
        self.assertEqual(code, 0, err)
        url = opened.call_args.args[0]
        self.assertRegex(url, r"^http://127\.0\.0\.1:\d+/\?t=[A-Za-z0-9_-]{43}$")
        self.assertIn(url, out)

    def test_a_browser_that_does_not_start_is_no_failure(self):
        with self.serving(lambda server: None), mock.patch.object(webbrowser, "open", side_effect=OSError("kaputt")):
            code, out, err = self.finanz("ui")
        self.assertEqual(code, 0, err)
        self.assertIn("http://127.0.0.1:", out)

    def test_each_start_has_its_own_token(self):
        urls = []
        for _ in range(2):
            with self.serving(lambda server: urls.append(server.url)):
                self.assertEqual(self.finanz("ui", "--kein-browser")[0], 0)
        self.assertNotEqual(urls[0], urls[1])

    def test_archive_run_live_means_no_refresh_and_a_note(self):
        doc = self.put(b"erfunden, waehrend des Laufs abgelegt", name="Scan.pdf")
        self.ctx.close()

        def client(server):
            self.seen["app"] = json.loads(fetch(server, "/api/app")[1])
            self.seen["original"] = fetch(server, f"/original/{doc.sha256}")[0]

        with ArchiveRunLock(DataDir(self.data), "finanz dokumente intake"), self.serving(client):
            code, out, err = self.finanz("ui", "--kein-browser")
        self.assertEqual(code, 0, err)
        self.assertIn("Archivlauf", out)
        self.assertIn("finanz dokumente intake", self.seen["app"]["index"]["archivlauf"])
        self.assertIsNone(self.seen["app"]["index"]["aufgefrischt"])
        self.assertEqual(self.seen["original"], 404, "not refreshed: the document is not in the index yet")

    # --- the command object directly -------------------------------------------------------------------
    def command_run(self, argv, **hooks):
        command = UiCommand(page=Page(STAND_IN_PAGE), today=lambda: TODAY, **hooks)
        parser = argparse.ArgumentParser()
        command.configure(parser)
        out = io.StringIO()
        ctx = AppContext(DataDir(self.data), Output(out, io.StringIO()), key_backend=self.keyring)
        self.addCleanup(ctx.close)
        return command.run(parser.parse_args(argv), ctx), out.getvalue(), ctx

    def test_the_command_connection_is_closed_before_serving(self):
        def on_started(server, ctx):
            self.seen["database"] = ctx._database
            threading.Thread(target=server.stop, daemon=True).start()
        code, _, _ = self.command_run(["--kein-browser"], on_started=on_started)
        self.assertEqual(code, 0)
        self.assertIn("database", self.seen)
        self.assertIsNone(self.seen["database"])

    def test_ctrl_c_stops_promptly_with_exit_code_0(self):
        def on_started(server, ctx):
            def interrupt():
                self.seen["status"] = fetch(server, "/api/app")[0]   # answered: serve_forever is running
                self.seen["sent"] = time.monotonic()
                _thread.interrupt_main()                              # what Ctrl+C does
            threading.Thread(target=interrupt, daemon=True).start()
        browser = BrowserOpener(lambda url: True)
        code, out, _ = self.command_run([], on_started=on_started, browser=browser)
        took = time.monotonic() - self.seen["sent"]
        self.assertEqual(code, 0)
        self.assertEqual(self.seen["status"], 200)
        self.assertLess(took, 2.0)
        self.assertIn("beendet", out)

    def test_port_taken_is_an_error_for_gunnar(self):
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(blocker.close)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        port = blocker.getsockname()[1]
        code, out, err = self.finanz("ui", "--kein-browser", "--port", str(port))
        self.assertEqual(code, 1)
        self.assertIn(f"Port {port}", err)

    def test_port_out_of_range(self):
        code, _, err = self.finanz("ui", "--kein-browser", "--port", "70000")
        self.assertEqual(code, 1)
        self.assertIn("70000", err)

    def test_fixed_port_is_used(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        with self.serving(lambda server: self.seen.setdefault("port", server.port)):
            code, out, err = self.finanz("ui", "--kein-browser", "--port", str(port))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.seen["port"], port)

    def test_command_is_registered(self):
        code, out, _ = self.finanz("--help")
        self.assertEqual(code, 0)
        self.assertIn("ui ", out)

    def test_needs_an_initialised_data_dir(self):
        out, err = io.StringIO(), io.StringIO()
        from finanzanalyse.cli.main import Cli
        code = Cli(Output(out, err), key_backend=self.keyring).run(["--data-dir", str(self.tmp / "leer"), "ui"])
        self.assertEqual(code, 1)
        self.assertIn("finanz init", err.getvalue())

    # --- --verknuepfung --------------------------------------------------------------------------------
    def test_shortcut_with_fake_runner_does_not_start_the_server(self):
        folder = self.tmp / "schreibtisch"
        folder.mkdir()
        launcher = self.tmp / "unterlagen.cmd"
        launcher.write_text("@echo off\r\n", encoding="ascii")
        calls = []

        def runner(args):
            calls.append(args)
            link = folder / DesktopShortcut.LINK_NAME
            link.write_bytes(b"erfundene Verknuepfung")
            return subprocess.CompletedProcess(args, 0, stdout=str(link), stderr="")

        shortcut = DesktopShortcut(runner=runner, launcher=launcher, platform="win32")
        with mock.patch.object(LocalServer, "__init__", side_effect=AssertionError("server started")):
            code, out, _ = self.command_run(["--verknuepfung", "--verknuepfung-ordner", str(folder)],
                                            shortcut=shortcut)
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        self.assertIn(str(folder / "Unterlagen.lnk"), out)

    def test_shortcut_through_the_cli_uses_the_repo_launcher(self):
        folder = self.tmp / "ordner"
        folder.mkdir()
        scripts = []

        def runner(self_, args):
            scripts.append(args)
            link = folder / DesktopShortcut.LINK_NAME
            link.write_bytes(b"x")
            return subprocess.CompletedProcess(args, 0, stdout=str(link), stderr="")

        with mock.patch.object(DesktopShortcut, "_run_powershell", runner), \
                mock.patch.object(DesktopShortcut, "__init__", wraps_init(platform="win32")):
            code, out, err = self.finanz("ui", "--verknuepfung", "--verknuepfung-ordner", str(folder))
        self.assertEqual(code, 0, err)
        script = DesktopShortcut(runner=lambda a: None).script(folder)
        self.assertIn(str(DataDir.repo_root() / "unterlagen.cmd").replace("'", "''"), script)
        self.assertEqual(len(scripts), 1)

    def test_shortcut_folder_without_shortcut_flag_is_an_error(self):
        code, _, err = self.finanz("ui", "--verknuepfung-ordner", str(self.tmp))
        self.assertEqual(code, 1)
        self.assertIn("--verknuepfung", err)


def wraps_init(**forced):
    """DesktopShortcut.__init__ with some keyword arguments forced (platform: tests also run elsewhere)"""
    original = DesktopShortcut.__init__

    def init(self, *args, **kwargs):
        kwargs.update(forced)
        original(self, *args, **kwargs)
    return init


if __name__ == "__main__":
    unittest.main()
