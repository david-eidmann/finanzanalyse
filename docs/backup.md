# Sicherung und Wiederherstellung

Code: `src/finanzanalyse/backup/`. Vorgabe: `docs/architecture.md`, Abschnitt „Backup und Verschlüsselung“.

## Was gesichert wird

| Was | Lokal (`daten\backups`, unverschlüsselt) | Cloud (`[backup] cloud_dir`, nur verschlüsselt) |
|---|---|---|
| Datenbank `finanz.db` | `finanz-JJJJ-MM-TT.db` | `db\finanz-JJJJ-MM-TT.db.age` |
| `settings.toml` | `settings-JJJJ-MM-TT.toml` | `db\settings-JJJJ-MM-TT.toml.age` |
| Rohdateien `daten\bank\…` | – (liegen ja schon in `daten\`) | `bank\<SHA-256>.age`, je Inhalt einmal |
| Verzeichnis der Rohdateien | – | `bank_manifest.json.age` (Pfad → SHA-256, Größe, Datum) |
| öffentlicher Schlüssel | – | `recipient.txt` (nicht geheim) |

Nicht gesichert: `mail_index.db` (Cache, neu aufbaubar), das Log, `inbox\`. `akten\` sichert Git.

- **Snapshot** über die SQLite-Backup-API (konsistent, auch während die DB offen ist), geschrieben als
  `temp_<name>` und atomar umbenannt – ein Sync-Client sieht nie eine halbe Datei. Die Kopie wird mit
  `PRAGMA integrity_check` geprüft, bevor sie die Tagesdatei ersetzt; eine beschädigte Datenbank ergibt einen
  Fehler, die älteren Sicherungen bleiben, die Rotation entfällt.
- **Tagesdateien:** ein zweiter Lauf am selben Tag ersetzt den Stand des Tages.
- **Rotation** (lokal und Cloud getrennt): die neuesten `keep_days` (Standard 10) Tagesstände bleiben,
  von jedem älteren Monat nur der neueste.
- **Rohdateien** gehen unter ihrem SHA-256 in die Cloud, damit Dateinamen (Kontonummern) dort nicht
  lesbar sind. Was schon da ist, wird nicht erneut hochgeladen. Das Manifest wächst nur: eine lokal
  gelöschte Datei behält ihren Eintrag (`missing_since`) und lässt sich zurückholen. Ändert eine Rohdatei ihren Inhalt, warnt der Lauf, das Manifest behält den SHA-256
  des früheren Inhalts in `replaced`, und die frühere Kopie bleibt in der Cloud.
- **Sicherheitskopien:** vor jeder Schema-Migration einer bestehenden DB
  (`finanz-before-migration-…db`) und vor jedem Restore (`finanz-before-restore-…db`), je die neuesten 5. Dazu `finanz-before-damaged-…db`:
  Bytekopie einer Datenbank, die beim Restore nicht mehr lesbar war und ersetzt wurde (nie rotiert).
- **Automatik:** `BackupService.run_if_due()` sichert, wenn der neueste lokale Stand älter als
  `auto_after_hours` (Standard 6) ist; die Importer rufen `ctx.backup_if_due()` nach jedem Import auf (umhüllt
  `BackupService.run_if_due()` und zeigt fehlgeschlagene Ziele als `Achtung: Sicherung …`).
- Jedes Ziel wird für sich behandelt: fehlt das Cloud-Laufwerk oder der Schlüssel, entsteht trotzdem
  die lokale Sicherung, und `finanz backup run` endet mit Fehlercode 1 und nennt den Grund.

## Verschlüsselung

Format **age** (<https://age-encryption.org/v1>), X25519-Schlüssel, erzeugt mit `pyrage`. Jede
`.age`-Datei lässt sich ohne diesen Code mit dem Standardwerkzeug `age` entschlüsseln.

- Der geheime Schlüssel (`AGE-SECRET-KEY-1…`) liegt in der Windows-Anmeldeinformationsverwaltung,
  Eintrag `[backup] keyring_service` (Standard `finanzanalyse`), Benutzer `backup-age-identity`.
- `finanz backup key create` erzeugt ihn und zeigt ihn **einmal** an → sofort in den Passwortmanager.
  `finanz backup key show` zeigt ihn erneut, `--public` nur den öffentlichen Teil (`age1…`).
- Ein Cloud-Ordner gehört zu genau einem Schlüssel (`recipient.txt`); ein anderer Schlüssel wird
  abgewiesen, statt Sicherungen mit zwei Schlüsseln zu mischen.
- age verschlüsselt an einen öffentlichen Schlüssel: Die Cloud-Kopie ist vertraulich, aber nicht manipulationssicher – wer in den Cloud-Ordner schreiben kann, kann Dateien ablegen. Restore prüft deshalb das Manifest (nur relative Pfade, Hex-Hashes) und die Datenbank, bevor etwas ersetzt wird.
- `finanz backup key import` nimmt den Schlüssel eingefügt oder per Pipe (Anführungszeichen, Leerzeichen und eine PowerShell-Bytereihenfolge-Marke werden ignoriert).
- **Ohne den Schlüssel ist die Cloud-Sicherung wertlos.**

## Kommandos

```
finanz init --cloud-dir "G:\My Drive\backups\finanzanalyse"   Cloud-Ziel eintragen
finanz backup key create                                     Schlüssel erzeugen (einmal anzeigen)
finanz backup run                                            jetzt sichern
finanz backup verify [--full]                                prüfen (--full: jede Bankdatei entschlüsseln)
finanz backup restore [--source local|cloud] [--date JJJJ-MM-TT | --file PFAD]
                      [--settings] [--bank] [--cloud-dir PFAD]
```

`[backup] cloud_dir` muss ein absoluter Pfad sein (ein relativer in `settings.toml` wird abgewiesen; `--cloud-dir` auf der Kommandozeile wird absolut gemacht).

`verify` prüft den neuesten lokalen Stand (`PRAGMA integrity_check`, Fremdschlüssel, `schema_migration`),
entschlüsselt den neuesten Cloud-Stand in einen temporären Ordner unter `daten\` und prüft ihn ebenso,
liest die Cloud-Einstellungen und kontrolliert, dass jede Datei in `daten\bank` gesichert ist. Ein Cloud-Stand, der älter ist als der neueste lokale,
wird als Problem gemeldet (das Cloud-Ziel schlägt fehl); jeder Teil wird für sich geprüft.

`restore` entpackt den gewählten Stand zuerst nach `temp_restore_finanz.db` und prüft ihn. Nur ein
heiler Stand ersetzt die DB; die bisherige wird vorher als `finanz-before-restore-…db` gesichert. Restore weigert sich, solange ein anderes Programm die Datenbank offen
hat; eine nicht mehr lesbare Datenbank blockiert ihn nicht (sie bleibt als `finanz-before-damaged-…` erhalten).

## Neuer Rechner (mit diesem Code)

```powershell
git clone <repo> finanzanalyse; cd finanzanalyse
py -3 -m venv .venv; .venv\Scripts\pip install -e .
.venv\Scripts\finanz backup key import          # Schlüssel aus dem Passwortmanager einfügen
.venv\Scripts\finanz backup restore --source cloud --cloud-dir "G:\My Drive\backups\finanzanalyse" --settings --bank
.venv\Scripts\finanz backup run                 # erster lokaler Stand
.venv\Scripts\finanz backup verify
```

## Von Hand, ohne diesen Code

Werkzeug: `age` (<https://github.com/FiloSottile/age/releases>, eine einzelne `age.exe`).

1. Schlüssel aus dem Passwortmanager in eine Datei `key.txt` schreiben (eine Zeile
   `AGE-SECRET-KEY-1…`). Die Datei **außerhalb** des Repo-Ordners anlegen (in `.gitignore` steht sie nur als Sicherheitsnetz) und nach Gebrauch löschen.
2. Datenbank: `age -d -i key.txt -o finanz.db "G:\My Drive\backups\finanzanalyse\db\finanz-JJJJ-MM-TT.db.age"`
   – das Ergebnis ist eine normale SQLite-Datei (z. B. mit `sqlite3` oder DB Browser öffnen).
3. Einstellungen genauso: `age -d -i key.txt -o settings.toml …\db\settings-JJJJ-MM-TT.toml.age`.
4. Rohdateien: `age -d -i key.txt -o manifest.json …\bank_manifest.json.age`. Das JSON hat die Form
   `{"version": 1, "files": {"<bank>/<konto>/<datei>": {"sha256": "…", "size": …, "added": "…",
   "missing_since": null, "replaced": []}}}`. Für jeden Eintrag:
   `age -d -i key.txt -o "daten\bank\<pfad>" "…\bank\<sha256>.age"`.
   Zur Kontrolle: `certutil -hashfile <datei> SHA256` muss den Wert aus dem Manifest ergeben.
