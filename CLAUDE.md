# Regeln für Agenten in diesem Repo

Verbindlich: `docs/architecture.md`. Neues Modul/Kommando/Migration/Test: `docs/modules.md`.
Scan-Stapel (`scan lauf`): `docs/scan.md`. Überblick und Kommandos: `README.md`. Browser-Ansicht `papierkram ui`: `docs/ui.md`. Stammdaten-Karten `papierkram karten` (Personen, Konten): `docs/karten.md`.
Das Programm heißt Papierkram, das Kommando `papierkram`; `finanz` ist ein gleichwertiger Alias (der
Repo-Ordner behält seinen alten Namen).

**Name:** Der Nutzer heißt David Eidmann. „Gunnar“ ist nur die Anrede zwischen ihm und der KI (Chat, CLI-Texte, Notizen im
Repo) und kein Name aus seinen Papieren: in Unterlagen für Dritte, Formularen, Mailentwürfen, Karten (`papierkram karten`),
Suchbegriffen und beim Zuordnen von Dokumenten immer David Eidmann, nie „Gunnar“ (seine Vorgabe vom 08.12.2026).

## Harte Regeln

- **Nie committen:** Kontodaten, Kontoauszüge, Bankexporte, Datenbanken, Mails, Schlüssel,
  Zugangsdaten, **Dokumente** (Originale und Abschriften). Bankdaten und Dokumente liegen nur in
  `daten/` (gitignored), nirgends sonst im Repo. Einzige Ausnahme (Gunnars Entscheidung vom 03.12.2026): die
  Kontonummer in `vertragsnummer` einer Akte unter `akten/bank/`; IBAN und Kartennummern stehen auch dort nicht.
- **Nie `git clean -x`** (auch nicht `-X`/`-fdx`) – es löscht `daten/` mit DB und Rohdateien.
- **Nie von Hand in `daten/` schreiben** (Datenbank, Rohdateien, `state.toml`): nur über `papierkram`.
  Dateien in den Eingang `daten/inbox/` (auch `inbox/dokumente/`) und in den schnellen Eingang `inbox/` im Repo-Ordner (auch `inbox/lokal/`) legen ist erlaubt, daraus löschen nie (das tut nur `papierkram eingang` nach der Ablage). Unter
  `daten/dokumente/` ändern Agenten nichts von Hand: Originale nie, Begleitdateien (`.md`) nur über
  `papierkram` (`dokumente tag|akte|transkribieren`); Gunnar darf sie im Editor ändern (`docs/archiv.md`).
- **API-Schlüssel** (`CLAUDE_API_KEY`, `.env`): nie lesen, anzeigen, kopieren oder ausgeben.
- **Echte API-Aufrufe** (`eingang` ohne `--dry-run`/`--lokal`, `dokumente intake`, `dokumente mails`, `dokumente mailtexte`, `dokumente transkribieren`, `dokumente uebernehmen`,
  `akten add` - jeweils ohne `--lokal` -, `dokumente einstufen` und `dokumente mailtexte --namen-nachholen` ohne `--dry-run`, `scan lauf` siehe unten) nur auf Gunnars Anweisung: jeder kostet Geld und schickt das
  Dokument an die API. Dateien in `inbox/dokumente/lokal/` und `inbox/lokal/` (jede Tiefe) gehen nie an die API.
  Bankunterlagen gehen nie an die API; `[freigabe] bankunterlagen_sha256` in `regeln/archivquellen.toml`
  ergänzen Agenten nur auf Gunnars ausdrückliche Anweisung für benannte Dateien (`docs/archiv.md`). Reine Textaufrufe gehen pseudonymisiert an die API (`[pseudonym]` in `settings.toml`, `docs/archiv.md`); die Begriffsliste und den Schalter `familiengespraeche_zur_api` setzt nur Gunnar.
- **`scan lauf` ohne `--dry-run`** (`docs/scan.md`) ist ein echter API-Aufruf: er sendet jedes Seitenbild an die API und kostet Geld (auch `--batch` reicht die Seitenbilder ein und kostet Geld; `scan stand` fragt offene Batches ab und holt Ergebnisse, kostet nichts, sendet nichts Neues),
  nur auf Gunnars Anweisung (erst `--dry-run`, Schätzung nennen). `inbox/lokal/` und `--lokal` gehen nie an die API.
- **Nie von Hand in `daten/scan/`** (Rohstapel, Seitenspeicher, Plan, Kostenbuch, Batch-Buch): nur über `papierkram`. `scan trennen|verbinden|seite|trenner`
  ändern den Plan und ersetzen ein schon abgelegtes Dokument im Archiv: nur auf Gunnars Wort, nie ein Gruppieren von sich aus.
  `scan anmerkungen anwenden --ja` ändert den Plan genauso; Gunnars auf der Prüfseite gespeicherte Anmerkungen gelten als sein
  Wort (seine Entscheidung vom 09.12.2026): nach `einlesen` die Vorschau `scan anmerkungen plan` zeigen und die eindeutigen
  Schritte ausführen; bei Konflikten fragen, nicht raten. `nochmal_lesen` ist eine neue Lesung (API-Kosten, Regel oben).
- **`dokumente entfernen --ja`** (löscht Original und Begleitdatei aus dem Archiv) nur auf Gunnars ausdrückliche
  Anweisung für benannte Dokumente oder eine benannte Auswahl; vorher die Vorschau (ohne `--ja`) zeigen.
- **`dokumente ausschliessen --ja`** (hält eine Quelle der Liste „nicht aufgenommen“ für immer fern) nur auf Gunnars
  ausdrückliche Anweisung für benannte Einträge; vorher die Vorschau (ohne `--ja`) zeigen.
- `settings.toml` bearbeitet nur Gunnar; Agenten schlagen Zeilen vor.
- **Karten** (`daten/karten/`: Personen und Konten mit Geburtsdaten, Anschriften, IBAN) nie ins Repo, auch nicht in Berichte,
  Akten oder Übersichten; ändern nur über `papierkram karten`. `karten entfernen --ja` nur auf Gunnars Wort.
- **Unterschreiben** (`karten formular fuellen --unterschrift`) nur auf Gunnars ausdrückliche Anweisung je Dokument, vorher
  `--dry-run`; nur seine eigene Unterschrift (Karte mit `rolle = ich`). Ausgefüllte Formulare und Kontaktbögen nie ins Repo
  oder nach `daten/` (Ziel z. B. der Download-Ordner). `karten unterschrift entfernen --ja` nur auf Gunnars Wort.
- **Mailentwürfe** (`mail entwurf speichern`, `docs/mail.md`) öffnen ein Thunderbird-Fenster und legen einen Entwurf in Gunnars
  Postfach, den kein Agent löschen kann: nur auf Gunnars Wort je Entwurf, vorher ankündigen. Vor jedem Überarbeiten
  `mail entwurf stand` (hat Gunnar den letzten Entwurf bearbeitet?), nie die ganze Mail dafür laden. Verschicken tut nur Gunnar.
- Den Sicherungsschlüssel nie anzeigen, kopieren oder ausgeben.
- **Migrationen sind eingefroren**, sobald angewandt (Prüfsumme): Schemaänderung nur als neue Datei im
  Nummernbereich des Moduls (`docs/data_model.md`), nie eine alte ändern.
- Tests und Versuche nur mit temporären Verzeichnissen (`--data-dir`), nie mit dem echten `daten/`,
  nie mit `G:\`, nie mit dem echten Schlüssel in der Anmeldeinformationsverwaltung.
- `papierkram ui` startet Gunnar; Agenten starten es nie gegen das echte `daten/` und legen nie die Desktop-Verknüpfung
  (`--verknuepfung`) an. Versuche nur mit `--data-dir` auf ein temporäres Archiv (`tests/ui/demo_archive.py`).
- Keine gefilterten Bankexporte importieren; Buchungen nur nach Gunnars Entscheidung zusammenführen.
- Keine Anlage- oder Rechtsberatung: Fakten, Beträge, Fristen nennen, die Entscheidung benennen.

## Wo was liegt

- `daten/dokumente/<jahr>/` (Original + Begleitdatei `.md`, die Begleitdatei ist die Wahrheit): gitignored,
  nie in git. `akten/<bereich>/<akte>/` enthält nur `akte.toml` und Notizen: committet. Die alten
  `akten/**/dokumente/*.pdf` entfernt Gunnar selbst aus git.
- `regeln/einstufung.toml` (Wichtigkeits-Maßstab, Katalog Kategorie/Unterkategorie der Papiere, Schätztabelle; `docs/archiv.md` „Einstufung“): committet, nur Gunnar ändert.
- `regeln/tags.toml` (Schlagwort-Katalog), `regeln/kategorien.toml`, `regeln/regeln.toml`: committet.
  Wahrheit für Kategorien (manuelle
  Zuordnungen `categorize --set` liegen dagegen in der DB und werden nie überschrieben).
- `inbox/` (Repo-Ordner, gitignored): Gunnars schneller Eingang für alles, sortiert von `papierkram eingang` (`docs/archiv.md`).
- `src/papierkram/<modul>/`, Tests `tests/<modul>/`, Doku `docs/`, Skills `.claude/skills/`.
- PDFs/CSVs im Repo-Wurzelverzeichnis ignoriert Git.

## Skills

- `/kontoauszuege` – Routine „Konten prüfen“ (Import, Status, Fälle, Analyse, Fristen, Sicherung, Bericht).
- `/mails` – Finanzpost in Thunderbird.
- `/dokumente` – neue Post und Unterlagen (Archiv, Fristen, Akten).
- `/steuererklaerungs-dokumente` – Steuermappe eines Jahres für den Steuerberater (Nachweise, Zusammenfassung, Kurzfassung, HTML).

## Code

- Tests: `.venv\Scripts\python -m unittest discover -s tests`; nur erfundene Daten (keine echten Namen,
  IBANs, Beträge).
- Python: eine Klasse pro Datei, `UserError`-Unterklassen statt Loggen-und-Weitermachen,
  `logging` statt `print`, Benutzertexte über `ctx.output` (deutsch, Anrede Gunnar), Dateien über
  `AtomicWriter`; Bezeichner englisch, Doku und CLI-Text deutsch. Wiederverwendbares zentral
  (`Money`, `FileHash`, `Config`, `Database`), nichts kopieren.
- Ein Modul ändert keine Dateien eines anderen Moduls; Zugriff nur über dessen Klassen.
- Quelldateien nie `temp_*` nennen (`.gitignore` sperrt das Präfix der atomaren Zwischendateien).
- Neue oder geänderte Kommandos: im README (Kommandotabelle) und in der Modul-Doku nachziehen.
