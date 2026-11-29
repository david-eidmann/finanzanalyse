"""The commands of docs/architecture.md, pre-registered by path so a module's worker only has to
create the class at exactly this place. Modules add further commands without touching this file
through their own <module>/cli_commands.py (see docs/modules.md)."""

C = "finanzanalyse"

COMMANDS: list[tuple[str, str, str]] = [
    # core
    ("init", f"{C}.cli.commands.init_command:InitCommand",
     "Datenverzeichnis, Einstellungen und Datenbank anlegen"),
    # backup
    ("backup run", f"{C}.backup.commands.backup_run_command:BackupRunCommand",
     "Sicherung jetzt erstellen (lokal und verschlüsselt in die Cloud)"),
    ("backup verify", f"{C}.backup.commands.backup_verify_command:BackupVerifyCommand",
     "neueste Sicherungen probeweise entschlüsseln und prüfen"),
    ("backup restore", f"{C}.backup.commands.backup_restore_command:BackupRestoreCommand",
     "Datenbank (und Einstellungen, Bankdateien, Dokumentenarchiv) aus einer Sicherung zurückholen"),
    ("backup key create", f"{C}.backup.commands.backup_key_create_command:BackupKeyCreateCommand",
     "neuen Sicherungsschlüssel erzeugen und einmal anzeigen"),
    ("backup key show", f"{C}.backup.commands.backup_key_show_command:BackupKeyShowCommand",
     "Sicherungsschlüssel anzeigen (für den Passwortmanager)"),
    ("backup key import", f"{C}.backup.commands.backup_key_import_command:BackupKeyImportCommand",
     "Sicherungsschlüssel aus dem Passwortmanager übernehmen (neuer Rechner)"),
    # banking
    ("import", f"{C}.banking.commands.import_command:ImportCommand",
     "Bankdateien importieren und ablegen (Dateien oder --inbox)"),
    ("status", f"{C}.banking.commands.status_command:StatusCommand",
     "Konten, abgedeckte Zeiträume, Lücken, Saldenabgleich"),
    # mail
    ("mail index", f"{C}.mail.commands.mail_index_command:MailIndexCommand",
     "Thunderbird-Postfächer indexieren"),
    ("mail search", f"{C}.mail.commands.mail_search_command:MailSearchCommand",
     "Mails durchsuchen"),
    ("mail extract", f"{C}.mail.commands.mail_extract_command:MailExtractCommand",
     "Mails und Anhänge nach inbox/mail/ herausschreiben"),
    # analysis
    ("categorize", f"{C}.analysis.commands.categorize_command:CategorizeCommand",
     "Buchungen Kategorien zuordnen"),
    ("report", f"{C}.analysis.commands.report_command:ReportCommand",
     "Berichte erzeugen"),
    # documents / contracts (akten)
    ("akten sync", f"{C}.documents.commands.akten_sync_command:AktenSyncCommand",
     "Akten (akte.toml) indexieren, Dokumentenarchiv auffrischen, Probleme zeigen"),
    ("akten list", f"{C}.documents.commands.akten_list_command:AktenListCommand",
     "Akten mit Fristen, Beitrag und Dokumentzahl auflisten"),
    ("akten add", f"{C}.documents.commands.akten_add_command:AktenAddCommand",
     "Dokument ins Archiv aufnehmen und einer Akte zuordnen"),
    ("akten missing", f"{C}.contracts.commands.akten_missing_command:AktenMissingCommand",
     "Fehlliste: welche Unterlagen fehlen, wozu, wo sie vermutlich liegen"),
]
