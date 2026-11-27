# Regeln für Agenten in diesem Repo

Verbindlich: `docs/architecture.md`. Neues Modul/Kommando/Migration/Test: `docs/modules.md`.

- **Nie committen:** Kontodaten, Kontoauszüge, Bankexporte, Datenbanken, Mails, Schlüssel,
  Zugangsdaten. Bankdaten liegen nur in `daten/` (gitignored), nirgends sonst im Repo.
- **Nie `git clean -x`** (auch nicht `-X`/`-fdx`) – es löscht `daten/` mit DB und Rohdateien.
- Vertragsunterlagen und Dokumente gehören nach `akten/<bereich>/<akte>/dokumente/`
  (`JJJJ-MM-TT_<art>_<kurztitel>.pdf`), sie werden committet.
- Tests und Versuche nur mit temporären Verzeichnissen (`--data-dir`), nie mit dem echten `daten/`,
  nie mit `G:\`, nie mit dem echten Schlüssel in der Anmeldeinformationsverwaltung.
- Tests: `.venv\Scripts\python -m unittest discover -s tests`; nur erfundene Daten.
- Python: eine Klasse pro Datei, `FinanzError`-Unterklassen statt Loggen-und-Weitermachen,
  `logging` statt `print`, Benutzertexte über `ctx.output` (deutsch, Anrede Gunnar), Dateien über
  `AtomicWriter`, Schemaänderungen nur als neue Migration im Nummernbereich des Moduls.
- Quelldateien nie `temp_*` nennen (`.gitignore` sperrt das Präfix der atomaren Zwischendateien).
- Committete Dokumente nur unter `akten/`; PDFs/CSVs im Repo-Wurzelverzeichnis ignoriert Git.
