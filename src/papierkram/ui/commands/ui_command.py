"""papierkram ui [--port N] [--kein-browser] [--verknuepfung] [--verknuepfung-ordner DIR]: the Unterlagen page in the
browser (read-only). Start (design section 2): refresh the archive index once unless an archive run holds the run
lock, close the command's database connection (from then on one short-lived read-only connection per request),
serve on 127.0.0.1 with a fresh token, open the browser, run until Ctrl+C. --verknuepfung only writes the desktop
shortcut to the launcher unterlagen.cmd and does not start the server.

The constructor takes test hooks (the registry calls it without arguments): a BrowserOpener, a DesktopShortcut,
the clock and on_started(server, ctx), called once the server listens, before it serves."""
from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Callable

from ...cli.command import Command
from ...documents.archive.tag_catalog import TagCatalog
from ...documents.classification.classification_rules import ClassificationRules
from ..browser_opener import BrowserOpener
from ..desktop_shortcut import DesktopShortcut
from ..index_state import IndexState
from ..local_server import LocalServer
from ..page import Page
from ..server_settings import ServerSettings
from ..ui_error import UiError
from ..ui_services import UiServices
from ..ui_site import UiSite

log = logging.getLogger("papierkram.ui")


class UiCommand(Command):
    requires_init = True

    def __init__(self, browser: BrowserOpener | None = None, shortcut: DesktopShortcut | None = None,
                 page: Page | None = None, today: Callable[[], dt.date] = dt.date.today,
                 on_started: Callable[[LocalServer, object], None] | None = None):
        self.browser = browser
        self.shortcut = shortcut
        self.page = page
        self.today = today
        self.on_started = on_started

    def configure(self, parser):
        parser.add_argument("--port", type=int, default=0, help="fester Port (Standard: ein freier)")
        parser.add_argument("--kein-browser", action="store_true", help="den Browser nicht öffnen, nur die Adresse nennen")
        parser.add_argument("--verknuepfung", action="store_true",
                            help="Verknüpfung 'Unterlagen' auf dem Desktop anlegen (startet unterlagen.cmd), dann Ende")
        parser.add_argument("--verknuepfung-ordner", metavar="ORDNER",
                            help="mit --verknuepfung: die Verknüpfung in diesen Ordner statt auf den Desktop")

    def run(self, args, ctx) -> int:
        if args.verknuepfung_ordner and not args.verknuepfung:
            raise UiError("--verknuepfung-ordner gilt nur zusammen mit --verknuepfung.")
        if args.verknuepfung:
            return self._shortcut(args, ctx)
        settings = ServerSettings(port=args.port)
        page = self.page or Page.load()
        ClassificationRules.load(ctx)   # the same for regeln/einstufung.toml
        TagCatalog.load(ctx)            # a broken catalogue stops here, with its message, not at the first request
        state = IndexState.at_start(ctx)
        ctx.close()                     # from here on: one read-only connection per request, nothing held
        services = UiServices(ctx.data_dir, state, lambda: TagCatalog.load(ctx), self.today,
                               classification=lambda: ClassificationRules.load(ctx))
        server = LocalServer(settings, UiSite(services, page).router())
        out = ctx.output
        try:
            if state.note:
                out.warn(state.note)
            out.info(f"Gunnar, die Unterlagen sind unter {server.url} erreichbar (nur auf diesem Rechner).")
            if not args.kein_browser:
                (self.browser or BrowserOpener()).open(server.url)
            out.info("Beenden mit Strg+C oder durch Schließen dieses Fensters.")
            log.info("ui serving on 127.0.0.1:%s", server.port)
            if self.on_started is not None:
                self.on_started(server, ctx)
            server.serve()
        finally:
            server.server_close()
            services.duplicates.cancel()
        out.info("Gunnar, die Unterlagen-Seite ist beendet.")
        return 0

    def _shortcut(self, args, ctx) -> int:
        folder = Path(args.verknuepfung_ordner) if args.verknuepfung_ordner else None
        link = (self.shortcut or DesktopShortcut()).create(folder)
        ctx.output.info(f"Gunnar, die Verknüpfung liegt in {link} - ein Doppelklick öffnet deine Unterlagen.")
        return 0
