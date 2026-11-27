# Finanzanalyse

Gunnars privates Langzeit-Repo für die eigenen Finanzen: Kontoumsätze, Verträge, Dokumente,
Auswertungen. Ziel: unnötige oder unnötig teure Ausgaben finden und finanzielle Sicherheit wahren.
Gunnar führt keine Ablage; Agenten erledigen die Routine über Skills und melden sich kurz.

**Harte Regel:** Kontodaten, Kontoauszüge, Datenbank, Mails und Schlüssel werden nie committet.
Sie liegen in `daten/` (gitignored). Committet werden nur Code, Doku, Regeln und die Akten.

## Aufbau

| Ordner | Inhalt |
|---|---|
| `akten/` | committet: eine Akte je Vertrag oder Thema (Dokumente, `akte.toml`, Notizen) |
| `daten/` | gitignored: `finanz.db`, `settings.toml`, `state.toml`, Log, `inbox/` (Eingang), `bank/` (Rohdateien), `backups/`, Mail-Index |
| `regeln/` | committet: Kategorien und Zuordnungsregeln (`kategorien.toml`, `regeln.toml`) |
| `src/finanzanalyse/` | Code, ein Unterpaket je Modul (banking, depot, documents, analysis, backup, mail, …) |
| `tests/` | `unittest`, nur erfundene Daten |
| `docs/` | Doku je Modul, verbindlich: `architecture.md` |
| `.claude/skills/` | Agenten-Skills |

## Einrichten (neuer Rechner)

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\finanz init --cloud-dir "G:\My Drive\backups\finanzanalyse"
.venv\Scripts\finanz --help
```

Gibt es schon Sicherungen, legt `init` keine leere Datenbank an, sondern zeigt den Weg zurück: Schlüssel
aus dem Passwortmanager mit `finanz backup key import` übernehmen, dann `finanz backup restore`. Ganz neu:
`finanz backup key create` (Schlüssel sofort in den Passwortmanager). Einzelheiten: `docs/backup.md`.
`settings.toml` bearbeitet nur Gunnar.

## Skills (Claude Code)

- `/kontoauszuege` – Konten prüfen: neue Bankdateien importieren, Abdeckung, Saldenabgleich, offene
  Fälle, Kategorien, wiederkehrende Zahlungen, Auffälligkeiten, Fristen, Sicherung, Kurzbericht.
- `/mails` – Finanzpost in Thunderbird: Dokumente, Fristen, Preiserhöhungen.

## Kommandos

`finanz <kommando> --help` zeigt die Optionen. Global: `--data-dir PFAD` (sonst `daten/` bzw.
`FINANZ_DATA_DIR`), `-v`.

| Modul | Kommando | Zweck |
|---|---|---|
| Start | `init` | Datenverzeichnis, Einstellungen und Datenbank anlegen |
| Banking | `import` | Bankdateien importieren und ablegen (Dateien oder `--inbox`) |
| | `status` | Konten, abgedeckte Zeiträume, Lücken, Saldenabgleich |
| | `booking cases` | gemeldete Buchungen mit Belegen auflisten |
| | `booking confirm` | Buchung ist echt (eine Id) bzw. zwei verschiedene Zahlungen (zwei Ids) |
| | `booking merge` | zwei Buchungen sind dieselbe Zahlung: zusammenführen |
| | `booking derive` | abgeleitete Tabellen neu berechnen (Darlehensraten, Umbuchungen, Entscheidungen) |
| Depot | `depot import` | Depotübersicht (Consorsbank, Export „Kompakt“) importieren |
| | `depot status` | Positionen, Werte und Entwicklung des letzten Depotstands |
| Analyse | `categorize` | Buchungen Kategorien zuordnen (`--explain`, `--set`, `--unset`, `--unclear`) |
| | `recurring` | wiederkehrende Zahlungen: Intervall, Betrag, Jahreskosten, Preisstufen |
| | `findings` | Auffälligkeiten nach Jahreswirkung; Belege, Entscheidung festhalten |
| | `report` | Berichte erzeugen |
| Akten | `akten add` | Dokument in die passende Akte einsortieren |
| | `akten list` | Akten und Dokumente auflisten |
| | `akten missing` | Fehlliste: welche Unterlagen fehlen, wozu, wo sie vermutlich liegen |
| | `akten new` | neue Akte anlegen |
| | `akten sync` | Akten-Ordnerbaum in die Datenbank indexieren |
| Sicherung | `backup run` | Sicherung jetzt erstellen (lokal und verschlüsselt in die Cloud) |
| | `backup verify` | neueste Sicherungen probeweise entschlüsseln und prüfen |
| | `backup restore` | Datenbank (und Einstellungen, Bankdateien) aus einer Sicherung zurückholen |
| | `backup key create` | neuen Sicherungsschlüssel erzeugen und einmal anzeigen |
| | `backup key show` | Sicherungsschlüssel anzeigen (für den Passwortmanager) |
| | `backup key import` | Sicherungsschlüssel aus dem Passwortmanager übernehmen |
| Mail | `mail index` | Thunderbird-Postfächer indexieren |
| | `mail search` | Mails durchsuchen |
| | `mail show` | eine Mail lesbar anzeigen |
| | `mail extract` | Mails und Anhänge nach `inbox/mail/<ID>/` schreiben |
| | `mail checked` | Mails als geprüft vermerken |
| | `mail status` | Umfang des Mail-Index je Konto |

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

## Doku

`docs/architecture.md` (verbindlich), `docs/modules.md` (neues Modul, Kommando, Migration, Tests),
`docs/data_model.md`, `docs/banking.md`, `docs/depot.md`, `docs/akten.md`, `docs/analysis.md`,
`docs/mail.md`, `docs/backup.md`, `docs/automation.md`.
