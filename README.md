# Finanzanalyse

Gunnars privates Langzeit-Repo für die eigenen Finanzen: Kontoumsätze, Verträge, Dokumente,
Auswertungen. Ziel: unnötige oder unnötig teure Ausgaben finden und finanzielle Sicherheit wahren.

**Harte Regel:** Kontodaten, Kontoauszüge, Datenbank, Mails und Schlüssel werden nie committet.
Sie liegen in `daten/` (gitignored). Committet werden nur Code, Doku und die Akten in `akten/`.

## Schnellstart (Windows, PowerShell)

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\finanz init --cloud-dir "G:\My Drive\backups\finanzanalyse"
.venv\Scripts\finanz backup key create      # Schlüssel sofort in den Passwortmanager
.venv\Scripts\finanz backup run
.venv\Scripts\finanz --help                 # alle Kommandos
```

Gibt es schon Sicherungen (neuer Rechner, verlorene Datenbank), legt `init` keine leere Datenbank an,
sondern zeigt, wie `finanz backup restore` sie zurückholt – siehe `docs/backup.md`.

## Wo was liegt

- `daten/` (Standard; sonst `--data-dir` oder `FINANZ_DATA_DIR`): `finanz.db`, `settings.toml`,
  Log, `inbox/`, `bank/<bank>/<konto>/` (Rohdateien), `backups/`.
- `akten/<bereich>/<akte>/`: Vertragsunterlagen und Notizen (committet).
- Sicherung: lokal in `daten/backups`, verschlüsselt (age) im Cloud-Ordner – siehe `docs/backup.md`.

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

## Doku

`docs/architecture.md` (verbindlich), `docs/data_model.md`, `docs/backup.md`, `docs/modules.md`
(neues Modul, Kommando, Migration, Tests).
