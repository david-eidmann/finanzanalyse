"""papierkram init: create the data dir, settings.toml (commented defaults) and the database.
Idempotent: on an existing data dir it only applies pending migrations.

settings.toml is Gunnar's file: init writes it from the template on the first run only. For
--cloud-dir on an existing settings.toml init changes nothing and prints the exact line to put
there (editing a hand-kept TOML file in place cannot be made safe in general); the stored cloud
id notices the new folder by itself (see CloudIdentity).

When finanz.db is missing but backups exist (local, or in the cloud folder from settings.toml or
--cloud-dir), init refuses and shows how to restore: a lost database must not be replaced by an
empty one without a word. --new-db creates the empty database anyway."""
from __future__ import annotations

import argparse
import os

from ...backup.backup_inventory import BackupInventory
from ...backup.backup_service import BackupService
from ...backup.mirrored_tree import MirroredTree
from ...core.config import Config
from ...core.log_setup import LogSetup
from ...core.toml_writer import TomlWriter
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
        if args.cloud_dir is not None and data_dir.settings_path.is_file():
            if not self._cloud_dir_matches(args, data_dir):
                return self._tell_to_edit(args, ctx)
        existed = data_dir.is_initialized()
        data_dir.create()
        LogSetup.configure(data_dir.log_path)
        if args.cloud_dir is not None and not data_dir.settings_path.exists():
            config = Config()
            config.set_cloud_dir(args.cloud_dir)
            config.save(data_dir.settings_path)  # first init: the template with this cloud_dir
        else:
            Config.load_or_create(data_dir.settings_path)
        ctx.reload_config()
        ctx.open_database()
        out = ctx.output
        out.info(f"Gunnar, das Datenverzeichnis {data_dir.root} ist "
                 + ("aktuell." if existed else "angelegt."))
        out.lines([f"Einstellungen: {data_dir.settings_path}", f"Datenbank:     {data_dir.db_path}"])
        if not ctx.config.backup_cloud_dir:
            out.warn("Keine Cloud-Sicherung eingerichtet - 'papierkram init --cloud-dir <Ordner>' "
                     "(z. B. G:\\My Drive\\backups\\finanzanalyse).")
        elif not ctx.key_store.get():
            out.warn("Noch kein Sicherungsschlüssel - 'papierkram backup key create' (neu) oder "
                     "'papierkram backup key import' (vorhandener aus dem Passwortmanager).")
        return 0

    @staticmethod
    def _cloud_dir_matches(args, data_dir) -> bool:
        wanted = Config.absolute_cloud_dir(args.cloud_dir)
        return os.path.normcase(wanted) == os.path.normcase(Config.load(data_dir.settings_path).backup_cloud_dir)

    @staticmethod
    def _tell_to_edit(args, ctx) -> int:
        out = ctx.output
        wanted = Config.absolute_cloud_dir(args.cloud_dir)
        line = f"cloud_dir = {TomlWriter.value(wanted)}"
        out.info(f"Gunnar, {ctx.data_dir.settings_path} gibt es schon und gehört dir - das Programm ändert sie nicht.")
        out.info("Bitte diese Zeile im Abschnitt [backup] eintragen bzw. ersetzen:")
        out.lines([line])
        out.error("Nichts geändert. Danach den neuen Ordner mit 'papierkram backup run' anlegen bzw. prüfen "
                  "(ein anderer Ordner als bisher wird neu gelernt).")
        return 1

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
        out.info("Zurückholen (danach 'papierkram backup verify'):")
        flags = " ".join(t.restore_flag for t in MirroredTree.for_data_dir(ctx.data_dir))
        out.lines(["papierkram backup restore   neuester lokaler Stand",
                   f"papierkram backup restore --source cloud --settings {flags}   aus der Cloud "
                   "(--cloud-dir <Ordner>, falls settings.toml fehlt)"])
        out.error("Keine leere Datenbank angelegt. Wirklich ohne die alten Daten neu anfangen: "
                  "'papierkram init --new-db'.")
        return 1
