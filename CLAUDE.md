# Regeln für Agenten in diesem Repo

Verbindlich: `docs/architecture.md`. Neues Modul/Kommando/Migration/Test: `docs/modules.md`.
Überblick und Kommandos: `README.md`.

## Harte Regeln

- **Nie committen:** Kontodaten, Kontoauszüge, Bankexporte, Datenbanken, Mails, Schlüssel,
  Zugangsdaten. Bankdaten liegen nur in `daten/` (gitignored), nirgends sonst im Repo.
- **Nie `git clean -x`** (auch nicht `-X`/`-fdx`) – es löscht `daten/` mit DB und Rohdateien.
- **Nie von Hand in `daten/` schreiben** (Datenbank, Rohdateien, `state.toml`): nur über `finanz`.
  Dateien in den Eingang `daten/inbox/` legen ist erlaubt.
- `settings.toml` bearbeitet nur Gunnar; Agenten schlagen Zeilen vor.
- Den Sicherungsschlüssel nie anzeigen, kopieren oder ausgeben.
- **Migrationen sind eingefroren**, sobald angewandt (Prüfsumme): Schemaänderung nur als neue Datei im
  Nummernbereich des Moduls (`docs/data_model.md`), nie eine alte ändern.
- Tests und Versuche nur mit temporären Verzeichnissen (`--data-dir`), nie mit dem echten `daten/`,
  nie mit `G:\`, nie mit dem echten Schlüssel in der Anmeldeinformationsverwaltung.
- Keine gefilterten Bankexporte importieren; Buchungen nur nach Gunnars Entscheidung zusammenführen.
- Keine Anlage- oder Rechtsberatung: Fakten, Beträge, Fristen nennen, die Entscheidung benennen.

## Wo was liegt

- `akten/<bereich>/<akte>/dokumente/` (`JJJJ-MM-TT_<art>_<kurztitel>.pdf`) und `akte.toml`: committet.
- `regeln/kategorien.toml`, `regeln/regeln.toml`: committet, Wahrheit für Kategorien (manuelle
  Zuordnungen `categorize --set` liegen dagegen in der DB und werden nie überschrieben).
- `src/finanzanalyse/<modul>/`, Tests `tests/<modul>/`, Doku `docs/`, Skills `.claude/skills/`.
- Committete Dokumente nur unter `akten/`; PDFs/CSVs im Repo-Wurzelverzeichnis ignoriert Git.

## Skills

- `/kontoauszuege` – Routine „Konten prüfen“ (Import, Status, Fälle, Analyse, Fristen, Sicherung, Bericht).
- `/mails` – Finanzpost in Thunderbird.

## Code

- Tests: `.venv\Scripts\python -m unittest discover -s tests`; nur erfundene Daten (keine echten Namen,
  IBANs, Beträge).
- Python: eine Klasse pro Datei, `FinanzError`-Unterklassen statt Loggen-und-Weitermachen,
  `logging` statt `print`, Benutzertexte über `ctx.output` (deutsch, Anrede Gunnar), Dateien über
  `AtomicWriter`; Bezeichner englisch, Doku und CLI-Text deutsch. Wiederverwendbares zentral
  (`Money`, `FileHash`, `Config`, `Database`), nichts kopieren.
- Ein Modul ändert keine Dateien eines anderen Moduls; Zugriff nur über dessen Klassen.
- Quelldateien nie `temp_*` nennen (`.gitignore` sperrt das Präfix der atomaren Zwischendateien).
- Neue oder geänderte Kommandos: im README (Kommandotabelle) und in der Modul-Doku nachziehen.
