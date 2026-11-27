# Architektur

Privates Langzeit-Repo für Gunnars Finanzen. Ziel: unnötige oder unnötig teure Ausgaben finden und
finanzielle Sicherheit gewährleisten. Dieses Dokument ist die verbindliche Vorgabe für Layout,
Datenhaltung und Modulgrenzen.

## Grundsätze

1. **Alles an einem Ort, zwei Schutzklassen.** Das Repo ist privat (GitHub).
   - `akten/` wird committet: Vertragsunterlagen, Policen, Rechnungen, Schriftverkehr, Stammdaten
     und Notizen je Vertrag. Git ist dafür Versionierung und Sicherung zugleich.
   - `daten/` ist per `.gitignore` gesperrt: Kontodaten, Kontoauszüge, die Datenbank, der
     Mail-Index, Einstellungen. Gesichert wird dieser Ordner verschlüsselt in die Cloud.
   - Schlüssel und Zugangsdaten liegen nie im Repo. `.gitignore` sperrt zusätzlich `/*.csv`,
     `/*.CSV`, `*.db`, `*.eml`, `*.age` und `temp_*`.
2. **Klare Wahrheitsquellen.** Für Buchungen ist es die Datenbank; jede Auswertung liest aus ihr,
   nie direkt aus Exportdateien, und die Rohdateien bleiben unverändert liegen, damit sich die DB
   neu aufbauen lässt. Für Verträge und Dokumente ist es der Ordnerbaum `akten/` (Dateien plus
   `akte.toml`); die DB führt darüber nur einen Index, den `finanz akten sync` neu aufbaut.
3. **Module mit klaren Grenzen.** Jedes Fachgebiet ist ein Unterpaket mit eigenen Tabellen, eigenen
   Kommandos und eigenen Tests. Ein Modul greift auf ein anderes nur über dessen Klassen zu, nicht
   über dessen Tabellen.
4. **Importe sind idempotent.** Dieselbe Datei oder derselbe Zeitraum zweimal importiert ändert nichts.
5. **Das System sucht, Gunnar liefert nur gezielt nach.** Gunnar führt keine Ablage. Verträge und
   Versicherungen werden deshalb aus wiederkehrenden Buchungen und aus den Mails erkannt, Dokumente
   aus Mail-Anhängen gezogen. Was dann noch fehlt, steht in einer kurzen, nach Nutzen sortierten
   Fehlliste (`finanz akten missing`): welches Dokument, wozu es gebraucht wird, wo es
   vermutlich liegt. Gescannte Unterlagen kommen über `daten/inbox/` in die passende Akte.
6. **Python-Regeln:** objektbasiert, eine Klasse pro Datei, Exceptions mit knapper Fallinfo statt
   Loggen-und-Weitermachen, `logging` statt `print`, Dateien als `temp_<name>` schreiben und atomar
   umbenennen. Bezeichner im Code englisch; CLI-Ausgaben, Doku und Skills deutsch. Anrede: Gunnar.

## Repo-Layout

```
finanzanalyse/
  README.md                  Zweck, Schnellstart, Verweis auf docs/
  CLAUDE.md                  Regeln für Agenten in diesem Repo
  pyproject.toml             Paket `finanzanalyse`, Kommando `finanz`, Python >= 3.13
  .gitignore
  .claude/skills/
    kontoauszuege/SKILL.md   /kontoauszuege: neue Exporte importieren, Vollständigkeit, Auffälligkeiten
    mails/SKILL.md           /mails: Finanzpost in Thunderbird finden, Anhänge ablegen, Fristen
  src/finanzanalyse/
    cli/                     Kommando-Rahmen (argparse), Registry
    core/                    Config, Datenverzeichnis, Logging, atomares Schreiben, Geldbetrag
    db/                      Database, MigrationRunner, migrations/NNNN_name.sql
    backup/                  Snapshot, Rotation, Verschlüsselung, Wiederherstellung
    banking/                 Konten, Buchungen, Importer (CSV, PDF-Auszug), Dedup, Saldenabgleich
    documents/               Akten: Ordnerbaum lesen, Dokumente einsortieren, Index in der DB
    mail/                    Thunderbird-Profil, mbox-Index, Suche, Anhang-Extraktion
    contracts/               Verträge und Versicherungen, Beitragshistorie, Kündigungsfristen
    depot/                   Wertpapiere: Bestand, Käufe und Verkäufe, Kosten (Consorsbank-Depot)
    analysis/                Kategorien, Regeln, wiederkehrende Zahlungen, Berichte
    automation/              Bankabruf (FinTS o. ä.), Eingangsordner-Überwachung
  tests/                     unittest, je Modul ein Ordner, fixtures/ nur mit erfundenen Daten
  docs/                      architecture.md, data_model.md, automation.md, backup.md
  akten/                     committet: eine Akte je Vertrag oder Thema (siehe unten)
  daten/                     gitignored: Datenverzeichnis (siehe unten)
```

Jedes Fachmodul hat denselben Aufbau: Domänenklassen (eine pro Datei), ein `repository`-Objekt für
den DB-Zugriff, `commands/` mit seinen CLI-Kommandos.

## Akten (`akten/`, committet)

```
akten/
  <bereich>/                 versicherung, bank, haus, fahrzeug, steuer, arbeit, abo, sonstiges
    <akte>/                  z. B. versicherung/generali_kfz
      akte.toml              Stammdaten: Anbieter, Art, Vertragsnummer, Beginn, Laufzeit,
                             Kündigungsfrist, Zahlweise, Beiträge laut Unterlagen, IBAN/Gläubiger-ID
                             des Anbieters (verknüpft die Akte mit den Buchungen)
      dokumente/             JJJJ-MM-TT_<art>_<kurztitel>.pdf  (art: police, rechnung, angebot,
                             antrag, schreiben, kuendigung, bedingungen, sonstiges)
      notizen.md             Analyse, Entscheidungen, offene Punkte
```

Datum, Art und Titel eines Dokuments stehen im Dateinamen, Bereich und Akte im Pfad. Mehr Metadaten
braucht es nicht; die DB-Tabelle `document` wird daraus aufgebaut (Pfad, SHA-256, Datum, Art, Akte).
Dokumente ohne erkennbare Akte landen in `akten/_unsortiert/`.

## Datenverzeichnis (`daten/`, gitignored)

Standard ist `<Repo>/daten`, überschreibbar mit `--data-dir` oder der Umgebungsvariable
`FINANZ_DATA_DIR`.

```
finanz.db            die Datenbank
mail_index.db        Mail-Index, reiner Cache, jederzeit neu aufbaubar, nicht im Backup
settings.toml        Einstellungen (Backup-Ziele, Thunderbird-Profil); nur Gunnar ändert sie
state.toml           vom Programm geschriebener Zustand (Cloud-Kennung, Entscheidungen zu
                     Buchungsfällen); mit im Backup
finanzanalyse.log    rotierendes Log
inbox/               Eingang: neue Bankexporte und Scans; `finanz import --inbox` sortiert ein
bank/<bank>/<konto>/ importierte Rohdateien (CSV-Exporte, PDF-Kontoauszüge), unverändert
backups/             lokale Sicherungen der DB
```

Achtung: `git clean -x` löscht gitignorierte Ordner, also auch `daten/`. Das Netz dagegen ist die
verschlüsselte Cloud-Sicherung; `CLAUDE.md` verbietet `git clean -x` in diesem Repo.

## Datenbank

SQLite über die Standardbibliothek, rohes SQL, Fremdschlüssel an, WAL. Schemaänderungen nur über
nummerierte SQL-Dateien in `db/migrations/`; angewandte Dateien stehen in der Tabelle
`schema_migration` (Dateiname, Zeitpunkt). Vor jeder Migration entsteht automatisch eine Sicherung.

Geldbeträge sind ganze Cent (`amount_cents INTEGER`), Daten ISO-Text (`YYYY-MM-DD`).

Kerntabellen (Details in `docs/data_model.md`):

| Tabelle | Inhalt |
|---|---|
| `account` | Bank, IBAN/Kontonummer, Art (Giro, Darlehen, Verrechnungskonto, …), Bezeichnung |
| `import_file` | jede importierte Datei: SHA-256, Format, Konto, Zeitraum, Zeilenzahl, Archivpfad |
| `bank_transaction` | Buchung: Konto, Buchungstag, Valuta, Betrag, Buchungstext, Verwendungszweck, Gegenpartei (Name, IBAN, BIC), Gläubiger-ID, Mandatsreferenz, Bankkategorie, Quelle, Dedup-Schlüssel, Rohzeile |
| `balance_checkpoint` | bekannter Kontostand an einem Tag (aus Auszug oder Export) für den Saldenabgleich |
| `category`, `category_rule`, `transaction_category` | Kategorien, Zuordnungsregeln, Zuordnung (Regel oder von Hand) |
| `document` | Index der Dokumente in `akten/`: Pfad, SHA-256, Art, Datum, Akte, optional Buchung |
| `contract`, `contract_premium` | Index der Akten (aus `akte.toml`) und Beitragsverlauf (laut Unterlagen und laut Buchungen) |

### Dedup

Die Exporte enthalten keine Transaktions-ID. Schlüssel = Hash über Konto, Buchungstag, Valuta,
Betrag, Buchungstext, normalisierten Verwendungszweck, Gegenpartei-IBAN und -Name, plus laufende
Nummer für identische Buchungen am selben Tag. Beim Import gilt je Schlüssel: eingefügt wird nur,
was die Datei mehr enthält als die DB. Vorgemerkte Umsätze werden nicht gespeichert.

### Quellen und Vorrang

- CSV-Export ist die Hauptquelle (strukturierte Felder).
- PDF-Kontoauszüge füllen Zeiträume ohne CSV (Giro 2019-02 bis 2022-08) und liefern für alle
  Zeiträume Anfangs- und Endsalden als `balance_checkpoint`.
- Saldenabgleich: Summe der Buchungen zwischen zwei Checkpoints muss der Saldodifferenz entsprechen.
  Das ist die Vollständigkeitsprüfung von `/kontoauszuege`.
- Unterstützte Formate: Sparkasse CSV mit 18 Spalten, Consorsbank-Umsatzübersicht, Sparkasse
  PDF-Kontoauszug (Layout bis 2021/10 und ab 2021/11), Darlehens-Jahresauszug. Das alte
  11-Spalten-Format der Sparkasse wird mit klarer Fehlermeldung abgelehnt.

## Backup und Verschlüsselung

- `daten/` liegt unverschlüsselt auf dem BitLocker-geschützten Laufwerk C:. `akten/` sichert Git.
- Sicherung nach dem Muster der Stechuhr: Snapshot über die SQLite-Backup-API, `.part` und atomares
  Umbenennen, Tagesdateien, Rotation (10 Tage plus neueste Datei jedes älteren Monats).
- Ziele: `<Datenverzeichnis>\backups` (unverschlüsselt, lokal) und ein Cloud-Ordner
  (`G:\My Drive\backups\finanzanalyse`). **In den Cloud-Ordner gehen nur verschlüsselte Dateien**:
  DB-Snapshots, `settings.toml` und die Rohdateien aus `daten/bank/` (je Datei einmal, mit Manifest).
- Der Schlüssel liegt in der Windows-Anmeldeinformationsverwaltung (`keyring`) und wird einmal
  ausgegeben, damit Gunnar ihn im Passwortmanager ablegt. Ohne ihn ist die Cloud-Sicherung wertlos.
- `finanz backup run`, `finanz backup verify` (entschlüsselt die neueste Sicherung probeweise und
  prüft die DB), `finanz backup restore`.
- Eine Sicherung läuft automatisch nach jedem Import, wenn die letzte älter als 6 Stunden ist.

## Kommandos (`finanz …`)

| Kommando | Modul | Zweck |
|---|---|---|
| `init` | core | Datenverzeichnis, Einstellungen und DB anlegen |
| `import <Dateien>` / `import --inbox` | banking | Bankdateien importieren und archivieren |
| `status` | banking | Konten, abgedeckte Zeiträume, Lücken, Saldenabgleich |
| `booking cases`, `merge`, `confirm`, `derive` | banking | gemeldete Dublettenfälle auflösen, abgeleitete Tabellen neu berechnen |
| `depot import`, `depot status` | depot | Depotübersicht importieren, Bestand und Entwicklung |
| `backup run`, `verify`, `restore`, `key` | backup | Sicherungen |
| `mail index`, `search`, `show`, `extract`, `status`, `checked` | mail | Thunderbird durchsuchen, Anhänge nach `daten/inbox/mail/` |
| `categorize`, `report` | analysis | Kategorien zuordnen, Berichte erzeugen |
| `akten sync`, `list`, `new`, `add`, `missing` | documents, contracts | Akten indexieren, Dokument einsortieren, Fehlliste |

Die Registry in `cli/` nennt Kommandos als Zeichenkette `modul:Klasse` und lädt sie erst beim
Aufruf. Ein Modul liefert seine Kommandos mit, ohne dass andere Module angefasst werden.
