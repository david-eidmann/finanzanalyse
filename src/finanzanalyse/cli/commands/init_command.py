"""finanz init: create the data dir, settings.toml (commented defaults) and the database.
Idempotent: on an existing data dir it only applies pending migrations."""
from __future__ import annotations

import argparse

from ...core.config import Config
from ...core.log_setup import LogSetup
from ..command import Command


class InitCommand(Command):
    requires_init = False

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--cloud-dir", help="Cloud-Ordner für die verschlüsselte Sicherung "
                                                "in settings.toml eintragen")

    def run(self, args, ctx) -> int:
        data_dir = ctx.data_dir
        existed = data_dir.is_initialized()
        data_dir.create()
        LogSetup.configure(data_dir.log_path)
        config = Config.load_or_create(data_dir.settings_path)
        if args.cloud_dir is not None:
            config.backup_cloud_dir = args.cloud_dir.strip()
            config.save(data_dir.settings_path)
        ctx.reload_config()
        ctx.open_database()
        out = ctx.output
        out.info(f"Gunnar, das Datenverzeichnis {data_dir.root} ist "
                 + ("aktuell." if existed else "angelegt."))
        out.lines([f"Einstellungen: {data_dir.settings_path}", f"Datenbank:     {data_dir.db_path}"])
        if not ctx.config.backup_cloud_dir:
            out.warn("Keine Cloud-Sicherung eingerichtet - 'finanz init --cloud-dir <Ordner>' "
                     "(z. B. G:\\My Drive\\backups\\finanzanalyse).")
        elif not ctx.key_store.get():
            out.warn("Noch kein Sicherungsschlüssel - 'finanz backup key create' (neu) oder "
                     "'finanz backup key import' (vorhandener aus dem Passwortmanager).")
        return 0
