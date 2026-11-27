"""finanz init: create the data dir, settings.toml (commented defaults) and the database.
Idempotent: on an existing data dir it only applies pending migrations.

When finanz.db is missing but backups exist (local, or in the cloud folder from settings.toml or
--cloud-dir), init refuses and shows how to restore: a lost database must not be replaced by an
empty one without a word. --new-db creates the empty database anyway."""
from __future__ import annotations

import argparse

from ...backup.backup_inventory import BackupInventory
from ...backup.backup_service import BackupService
from ...core.config import Config
from ...core.log_setup import LogSetup
from ..command import Command


class InitCommand(Command):
    requires_init = False

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--cloud-dir", help="Cloud-Ordner für die verschlüsselte Sicherung "
                                                "in settings.toml eintragen")
        parser.add_argument("--new-db", action="store_true",
                            help="leere Datenbank anlegen, obwohl Sicherungen einer früheren existieren")

    def run(self, args, ctx) -> int:
        data_dir = ctx.data_dir
        if not data_dir.db_path.exists() and not args.new_db:
            found = self._backups(args, ctx)
            if found:
                return self._refuse(found, ctx)
        existed = data_dir.is_initialized()
        data_dir.create()
        LogSetup.configure(data_dir.log_path)
        config = Config.load_or_create(data_dir.settings_path)
        if args.cloud_dir is not None:
            config.set_cloud_dir(args.cloud_dir)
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

    @staticmethod
    def _backups(args, ctx) -> list[str]:
        """backups of an earlier database, looked up without creating or changing anything"""
        path = ctx.data_dir.settings_path
        config = Config.load(path) if path.is_file() else Config()
        if args.cloud_dir is not None:
            config.set_cloud_dir(args.cloud_dir)
        return BackupInventory(BackupService(ctx.data_dir, config)).findings()

    @staticmethod
    def _refuse(found: list[str], ctx) -> int:
        out = ctx.output
        out.info(f"Gunnar, in {ctx.data_dir.root} gibt es keine Datenbank finanz.db, aber Sicherungen:")
        out.lines(found)
        out.info("Zurückholen (danach 'finanz backup verify'):")
        out.lines(["finanz backup restore                                  neuester lokaler Stand",
                   "finanz backup restore --source cloud --settings --bank  aus der Cloud "
                   "(--cloud-dir <Ordner>, falls settings.toml fehlt)"])
        out.error("Keine leere Datenbank angelegt. Wirklich ohne die alten Daten neu anfangen: "
                  "'finanz init --new-db'.")
        return 1
