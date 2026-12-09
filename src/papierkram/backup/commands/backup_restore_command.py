"""papierkram backup restore [--source local|cloud] [--date JJJJ-MM-TT | --file PFAD]
[--settings] [--bank] [--dokumente] [--karten] [--mail-entwuerfe] [--cloud-dir PFAD] - works on an empty data dir
(new machine). One switch per mirrored tree, named MirroredTree.restore_flag."""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path

from ...cli.command import Command
from ...core.errors import BackupError
from ..backup_restorer import BackupRestorer
from ..backup_service import BackupService


class BackupRestoreCommand(Command):
    requires_init = False

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--source", choices=BackupRestorer.SOURCES, default="local",
                            help="local = <Datenverzeichnis>\\backups, cloud = verschlüsselter Cloud-Ordner")
        which = parser.add_mutually_exclusive_group()
        which.add_argument("--date", help="Stand dieses Tages (JJJJ-MM-TT), sonst der neueste")
        which.add_argument("--file", help="genau diese Sicherungsdatei (.db oder .db.age)")
        parser.add_argument("--settings", action="store_true", help="auch settings.toml und state.toml zurückholen")
        parser.add_argument("--bank", action="store_true",
                            help="fehlende Bankdateien aus der Cloud zurückholen")
        parser.add_argument("--dokumente", action="store_true",
                            help="fehlende Dateien des Dokumentenarchivs (Originale und Begleitdateien) "
                                 "aus der Cloud zurückholen; vorhandene werden nie überschrieben")
        parser.add_argument("--karten", action="store_true",
                            help="fehlende Karten (Personen, Konten; daten\\karten) aus der Cloud zurückholen; "
                                 "vorhandene werden nie überschrieben")
        parser.add_argument("--mail-entwuerfe", action="store_true",
                            help="fehlende Dateien des Entwurfsbuchs (daten\\mail_entwuerfe) aus der Cloud zurückholen; "
                                 "vorhandene werden nie überschrieben")
        parser.add_argument("--cloud-dir", help="Cloud-Ordner, falls settings.toml ihn (noch) nicht nennt")

    def run(self, args, ctx) -> int:
        day = None
        if args.date:
            try:
                day = datetime.date.fromisoformat(args.date)
            except ValueError:
                raise BackupError(f"--date {args.date!r}: Datum als JJJJ-MM-TT angeben") from None
        config = ctx.config
        if args.cloud_dir:
            config.set_cloud_dir(args.cloud_dir)
        service = BackupService(ctx.data_dir, config, ctx.key_store)
        report = BackupRestorer(service).restore(
            source=args.source, day=day, file=Path(args.file) if args.file else None,
            with_settings=args.settings,
            trees=[t.name for t in service.trees if getattr(args, t.name)])   # MirroredTree.restore_flag
        return ctx.output.report(report, "Gunnar, die Wiederherstellung ist fertig - "
                                         "'papierkram backup run' sichert den neuen Stand.",
                                 "Die Wiederherstellung ist nicht vollständig.")
