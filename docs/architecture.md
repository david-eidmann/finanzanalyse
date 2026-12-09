# Architektur

Privates Langzeit-Repo für Gunnars gesamten Papierkram (Post, Dokumente, Akten, Verträge, Konten). Ziel:
kein Papier geht verloren, keine Frist wird verpasst, unnötige oder unnötig teure Ausgaben fallen auf.
Dieses Dokument ist die verbindliche Vorgabe für Layout,
Datenhaltung und Modulgrenzen.

## Grundsätze

1. **Alles an einem Ort, zwei Schutzklassen.** Das Repo ist privat (GitHub).
   - Committet werden Code, Doku, Regeln (`regeln/`) und die Akten (`akten/`: `akte.toml` und Notizen je
     Vertrag oder Thema). **Dokumente verlassen git**: Policen, Rechnungen, Bescheide und Schriftverkehr
     liegen im Dokumentenarchiv unter `daten/dokumente/`.
   - `daten/` ist per `.gitignore` gesperrt: Kontodaten, Kontoauszüge, das Dokumentenarchiv, die
     Datenbank, der Mail-Index, Einstellungen. Gesichert wird dieser Ordner **nur verschlüsselt** in die
     Cloud; lokal ist nichts verschlüsselt (Festplattenverschlüsselung ist Gunnars Sache).
   - Schlüssel und Zugangsdaten liegen nie im Repo. `.gitignore` sperrt zusätzlich `/*.csv`,
     `/*.CSV`, `*.db`, `*.eml`, `*.age`, `.env` und `temp_*`.
2. **Klare Wahrheitsquellen.** Für Buchungen ist es die Datenbank; jede Auswertung liest aus ihr,
   nie direkt aus Exportdateien, und die Rohdateien bleiben unverändert liegen, damit sich die DB
   neu aufbauen lässt. Für Verträge ist es der Ordnerbaum `akten/` (`akte.toml`), für Dokumente das
   Archiv `daten/dokumente/` (Original plus Begleitdatei mit Kopf und Abschrift): **Dateien sind die
   Wahrheit, die DB führt darüber nur einen neu aufbaubaren Index** (`papierkram akten sync`, `papierkram
   dokumente reindex`). Nur in der DB steht die Wahrheit der Verknüpfungen (`document_link`,
   `contract_transaction`) und das Gedächtnis des Eingangs über Dateien, die nicht im Archiv liegen
   (`document_not_filed`, `document_paid_failure`).
3. **Module mit klaren Grenzen.** Jedes Fachgebiet ist ein Unterpaket mit eigenen Tabellen, eigenen
   Kommandos und eigenen Tests. Ein Modul greift auf ein anderes nur über dessen Klassen zu, nicht
   über dessen Tabellen.
4. **Importe sind idempotent.** Dieselbe Datei oder derselbe Zeitraum zweimal importiert ändert nichts.
5. **Das System sucht, Gunnar liefert nur gezielt nach.** Gunnar führt keine Ablage. Verträge und
   Versicherungen werden deshalb aus wiederkehrenden Buchungen und aus den Mails erkannt, Dokumente
   aus Mail-Anhängen gezogen (`papierkram dokumente mails`: Mails wählen, Anhänge ziehen und ins Archiv
   ablegen in einem Schritt; ein Kostendeckel und eine Vorschau schützen vor Überraschungen; den Schriftwechsel selbst legt
   `papierkram dokumente mailtexte` als ein Dokument je Gespräch ab). Was dann noch fehlt, steht in einer kurzen, nach Nutzen sortierten
   Fehlliste (`papierkram akten missing`): welches Dokument, wozu es gebraucht wird, wo es
   vermutlich liegt. Rohe Scanner-Einzüge (Stapel ohne Textebene mit Trennzetteln) laufen über `papierkram scan lauf`: jede Seite wird einmal gelesen und hat am Ende genau einen Verbleib, abgelegt wird über denselben Eingang (`docs/scan.md`). Gescannte Unterlagen und Anhänge kommen über den Eingang
   `daten/inbox/dokumente/` oder den schnellen Eingang `inbox/` (`papierkram eingang`: Bankdateien zuerst zum Import, nie zur API) ins Archiv; dort wird jedes Papier einmal von der Claude-API abgeschrieben,
   verschlagwortet und auf Handlungsbedarf und Frist geprüft (`docs/archiv.md`); bei Office-Dateien, Tabellen,
   Webseiten und ähnlichen Typen liest ein Programm den Text lokal und die API sieht **nur diesen Text** (höchstens die
   ersten 60.000 Zeichen, bei einem Mail-Gespräch die letzten, für den Kopf), nie die Datei. Welcher Typ welchen Weg geht, steht an einer Stelle
   (`documents/filetypes/`). Die API sieht nur, was
   ausdrücklich zu ihr geht: `lokal/` und `--lokal` bleiben auf dem Rechner, Kontoauszüge und Bankexporte nie, auch
   nicht als Tabelle oder in einem ZIP-Archiv (`docs/archiv.md`; ein ZIP wird entpackt, jedes Mitglied ist eine eigene Quelle). Dieselbe Datei wird nie zweimal abgeschrieben (gleicher Hash, gleicher Text); ein Inhalt, für den die API schon
   bezahlt wurde und der nicht abgelegt werden konnte, wird nicht von selbst noch einmal gesendet (`--nochmal`
   auf Gunnars Wort). **Was ein Lauf prüfte und nicht ablegte, steht mit Grund auf der Liste – nur wenige Ausnahmen:** was ohne Zeile bleibt (etwa nicht ausgewählte Mailtexte, Hilfsdateien wie `desktop.ini`), zählt `docs/archiv.md`, „Nicht aufgenommen“, einzeln auf; was ins Archiv nicht kam, steht sonst mit Grund
   auf der Liste „nicht aufgenommen“ (`papierkram dokumente nicht-aufgenommen`, gescheitert oder bewusst
   ausgelassen). Endpunkt fest
   `https://api.anthropic.com`, nur über die optionale Einstellung `[dokumente] api_url` änderbar.
6. **Python-Regeln:** objektbasiert, eine Klasse pro Datei, Exceptions mit knapper Fallinfo statt
   Loggen-und-Weitermachen, `logging` statt `print`, Dateien als `temp_<name>` schreiben und atomar
   umbenennen. Bezeichner im Code englisch; CLI-Ausgaben, Doku und Skills deutsch. Anrede: Gunnar.

## Repo-Layout

```
finanzanalyse/
  README.md                  Zweck, Schnellstart, Verweis auf docs/
  CLAUDE.md                  Regeln für Agenten in diesem Repo
  pyproject.toml             Paket `papierkram`, Kommando `papierkram` (Alias `finanz`), Python >= 3.13
  unterlagen.cmd             Starter für `papierkram ui` (Ziel der Desktop-Verknüpfung)
  .gitignore
  .claude/skills/
    kontoauszuege/SKILL.md   /kontoauszuege: neue Exporte importieren, Vollständigkeit, Auffälligkeiten
    mails/SKILL.md           /mails: Finanzpost in Thunderbird finden, Anhänge ablegen, Fristen
    dokumente/SKILL.md       /dokumente: neue Post ins Archiv, Handlungsbedarf und Fristen melden
    steuererklaerungs-dokumente/   /steuererklaerungs-dokumente: Steuermappe eines Jahres (SKILL.md, vorlagen/, scripts/build_html.py)
  src/papierkram/
    cli/                     Kommando-Rahmen (argparse), Registry
    core/                    Config, Datenverzeichnis, Logging, atomares Schreiben, Geldbetrag
    db/                      Database, MigrationRunner, migrations/NNNN_name.sql
    backup/                  Snapshot, Rotation, Verschlüsselung, Wiederherstellung
    banking/                 Konten, Buchungen, Importer (CSV, PDF-Auszug), Dedup, Saldenabgleich
    documents/               Akten (Ordnerbaum, Index) und Dokumentenarchiv: archive/ (Ablage, Begleitdatei,
                             Schlagwörter, Herkunft, Index, Suche, Fristen), intake/ (Eingang, Ordnerbäume,
                             Budget, Kontoauszugsschutz, ZIP-Entpacken), mailsource/ (`dokumente mails`: Mail-Anhänge),
                             versions/ (Fassungen, `dokumente dubletten`), transcription/ (Claude-API),
                             filetypes/ (die Typentabelle), localtext/ (lokale Leser für Office, Tabellen, HTML …),
                             scan/ (`scan lauf`: Scan-Stapel zu Dokumenten, mit local/, ai/, grouping/, filing/, review/),
                             batch/ (Batch-API, allgemein: Buch, Eingang, Schalter; von `scan lauf --batch` genutzt)
    ui/                      `papierkram ui`: lokale, nur lesende Webseite „Unterlagen“ (Server, Routen, page.html)
    mail/                    Thunderbird-Profil, mbox-Index, Suche, Anhang-Extraktion, Entwürfe (drafts/)
    contracts/               Verträge und Versicherungen, Beitragshistorie, Kündigungsfristen
    depot/                   Wertpapiere: Bestand, Käufe und Verkäufe, Kosten (Consorsbank-Depot)
    analysis/                Kategorien, Regeln, wiederkehrende Zahlungen, Berichte
    cards/                   `papierkram karten`: Karten für Personen und Konten (TOML in daten/karten/, Formularschreibweisen, Suche im Text),
                             forms/ (PDF-Formulare füllen, Vorlagen), signature/ (Gunnars Unterschriften: Blatt zerlegen, Varianten)
    automation/              `papierkram eingang`: der Sortierer für den schnellen Eingang `inbox/` (Bankdateien importieren, Dokumente ablegen); Bankabruf (FinTS o. ä.) bleibt geplant
  tests/                     unittest, je Modul ein Ordner, fixtures/ nur mit erfundenen Daten
  docs/                      architecture.md, archiv.md, data_model.md, automation.md, backup.md, …
  regeln/                    committet: Kategorien, Regeln, Schlagwort-Katalog (tags.toml),
                             Quellen-Regeln des Archivs (archivquellen.toml), Auswahl der Mail-Texte (mailtexte.toml),
                             Formular-Vorlagen (formulare/<name>.toml: nur Feldnamen, Platzhalter, Positionen)
  akten/                     committet: eine Akte je Vertrag oder Thema (siehe unten)
  inbox/                     gitignored: schneller Eingang für alles (`papierkram eingang`), darin `inbox/lokal/` (nie an die API)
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
      notizen.md             Analyse, Entscheidungen, offene Punkte
```

Eine Akte besteht nur noch aus `akte.toml` und Notizen. **Dokumente verweisen auf Akten, nicht umgekehrt:**
Die Begleitdatei eines Dokuments im Archiv nennt in `akten = [...]` seine Akte(n); die Dokumente einer
Akte sind die Archivdokumente, die sie nennen. `quelle`-Angaben in `akte.toml` benennen ein Dokument der
Akte im Archiv (`docs/akten.md`). Die früheren Ordner `dokumente/` und `_unsortiert/` gelten, solange
sie noch in git liegen, als Altbestand: `papierkram dokumente uebernehmen` holt ihn ins Archiv.

## Dokumentenarchiv (`daten/dokumente/`, gitignored)

```
daten/dokumente/<jahr>/<datum>_<kurzname>_<hash8>.<endung>   Original, byte-identisch
daten/dokumente/<jahr>/<datum>_<kurzname>_<hash8>.md         Begleitdatei: TOML-Kopf plus Abschrift
```

Die Begleitdatei ist die Wahrheit für alles über das Dokument (Titel, Absender, Datum, Schlagwörter,
Akten, Betrag, Frist, Handlungsbedarf, Abschrift). Die Tabellen `document*` der DB sind ein Index, den
jeder lesende Befehl auffrischt und `papierkram dokumente reindex` neu aufbaut. Schlagwörter sind offen und
flach; der Katalog `regeln/tags.toml` gibt ihnen Beschreibungen und Beziehungen. Format, Eingang,
Suche und Fristen: `docs/archiv.md`; Ansicht im Browser: `docs/ui.md`.

## Datenverzeichnis (`daten/`, gitignored)

Standard ist `<Repo>/daten`, überschreibbar mit `--data-dir` oder der Umgebungsvariable
`PAPIERKRAM_DATA_DIR` (ist sie nicht gesetzt, gilt der frühere Name `FINANZ_DATA_DIR`). Der schnelle Eingang `<Repo>/inbox`
(Einstellung `[eingang] ordner`) liegt bewusst außerhalb von `daten/` und nur beim Standard-Datenverzeichnis; er gehört dem Modul `automation`,
den Pfad liefert die Kernklasse `QuickInbox`.

```
finanz.db            die Datenbank
mail_index.db        Mail-Index, reiner Cache, jederzeit neu aufbaubar, nicht im Backup
mail_entwuerfe/      Entwurfsbuch von `papierkram mail entwurf`: buch.json, texte/<nr>_eingabe.txt und <nr>_entwurf.txt
                     (`docs/mail.md`, „Entwürfe“); in der Cloud-Sicherung als gespiegelter Baum `mail_entwuerfe`
settings.toml        Einstellungen (Backup-Ziele, Thunderbird-Profil); nur Gunnar ändert sie
state.toml           vom Programm geschriebener Zustand (Cloud-Kennung, Entscheidungen zu
                     Buchungsfällen); mit im Backup
papierkram.log       rotierendes Log (bis zur Umbenennung finanzanalyse.log; die alte Datei bleibt liegen)
inbox/               Eingang der Bankexporte (nur Dateien direkt hier); `papierkram import --inbox` sortiert ein
inbox/dokumente/     Eingang des Dokumentenarchivs (API erlaubt); `papierkram dokumente intake` legt ab
inbox/dokumente/lokal/  Eingang für Vertrauliches: nie an die API
inbox/mail/<ID>/     Mails und Anhänge aus `papierkram mail extract`
inbox/mail/_archivlauf/  Zwischenablage von `papierkram dokumente mails`: nur während des Laufs, danach entfernt
inbox/_entpackt/     entpackte ZIP-Archive eines Archivlaufs: nur während des Laufs, danach entfernt
bank/<bank>/<konto>/ importierte Rohdateien (CSV-Exporte, PDF-Kontoauszüge), unverändert
dokumente/<jahr>/    das Dokumentenarchiv: Originale mit Begleitdatei (`docs/archiv.md`)
karten/              Karten für Personen und Konten: personen/<kürzel>.toml, konten/<kürzel>.toml (Datei = Wahrheit, keine DB; `docs/karten.md`),
                     unterschriften/<kürzel>/ (nur rolle = ich: <nr>.png, index.toml); mit in der Cloud-Sicherung
scan/                Scan-Stapel: roh/ (Rohstapel), seiten/ (Seitenspeicher), stapel.json (Plan), fenster/, koepfe/,
                     kosten.jsonl, batch.json und batch/ (Batch-Buch und -Eingang), pruefung.html, anmerkungen.json (`docs/scan.md`)
backups/             lokale Sicherungen der DB
```

Der API-Schlüssel für die Transkription steht nicht in `daten/`, sondern in `<Repo>/.env` (gitignored)
oder in der Umgebungsvariablen `CLAUDE_API_KEY`.

Achtung: `git clean -x` löscht gitignorierte Ordner, also auch `daten/` (und `.env`). Das Netz dagegen ist die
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
| `document` | Index des Dokumentenarchivs (aus den Begleitdateien): SHA-256, Pfad, Absender, Titel, Datum, Betrag, Frist, Handlungsbedarf, Transkriptionsangaben, Textabdruck, Hauptdokument (`version_of`) |
| `document_tag`, `document_akte`, `document_reference`, `document_fts` | Index: Schlagwörter, Akten, Referenzen (Rechnungs-, Kundennummer, …), Volltext (FTS5) |
| `document_origin`, `document_distinct` | Index: Fundorte eines Dokuments (Mail, Datei, Eingang) und „nicht dasselbe Papier“-Entscheidungen |
| `document_link` | Wahrheit (nur DB): Dokument <-> Buchung, Gunnars Entscheidungen (noch legt kein Kommando eine Zeile an) |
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

- `daten/` liegt unverschlüsselt auf dem BitLocker-geschützten Laufwerk C:. `akten/` und `regeln/` sichert Git.
- Sicherung nach dem Muster der Stechuhr: Snapshot über die SQLite-Backup-API, `temp_<name>` und atomares
  Umbenennen, Tagesdateien, Rotation (10 Tage plus neueste Datei jedes älteren Monats).
- Ziele: `<Datenverzeichnis>\backups` (unverschlüsselt, lokal) und ein Cloud-Ordner
  (`G:\My Drive\backups\finanzanalyse`). **In den Cloud-Ordner gehen nur verschlüsselte Dateien**:
  DB-Snapshots, `settings.toml`, `state.toml` und vier gespiegelte Bäume, je Datei einmal mit Manifest: die
  Rohdateien aus `daten/bank/` (unveränderlich), das Dokumentenarchiv `daten/dokumente/` (veränderlich:
  eine geänderte Begleitdatei wird neu hochgeladen) die Karten `daten/karten/` (veränderlich) und das Entwurfsbuch `daten/mail_entwuerfe/`
  (veränderlich).
- Der Schlüssel liegt in der Windows-Anmeldeinformationsverwaltung (`keyring`) und wird einmal
  ausgegeben, damit Gunnar ihn im Passwortmanager ablegt. Ohne ihn ist die Cloud-Sicherung wertlos.
- `papierkram backup run`, `papierkram backup verify` (entschlüsselt die neueste Sicherung probeweise und
  prüft die DB; kontrolliert, dass Bank- und Archivdateien gesichert sind), `papierkram backup restore`
  (`--bank`, `--dokumente` holen fehlende Dateien zurück). Einzelheiten: `docs/backup.md`.
- Eine Sicherung läuft automatisch, wenn die letzte älter als 6 Stunden ist (`[backup] auto_after_hours`): nach jedem
  Import (`import`, `depot import`), nach jedem Archivlauf, der etwas abgelegt hat (`dokumente intake`, `uebernehmen`,
  `mails`, `mailtexte`, `akten add`), und nach `dokumente transkribieren`.

## Kommandos (`papierkram …`)

| Kommando | Modul | Zweck |
|---|---|---|
| `init` | core | Datenverzeichnis, Einstellungen und DB anlegen |
| `eingang` | automation | alles aus `inbox/` einsortieren: Bankdateien importieren (Banking erkennt zuerst), Dokumente ins Archiv (`--dry-run` zuerst) |
| `import <Dateien>` / `import --inbox` | banking | Bankdateien importieren und archivieren |
| `status` | banking | Konten, abgedeckte Zeiträume, Lücken, Saldenabgleich |
| `booking cases`, `merge`, `confirm`, `derive` | banking | gemeldete Dublettenfälle auflösen, abgeleitete Tabellen neu berechnen |
| `depot import`, `depot status` | depot | Depotübersicht importieren, Bestand und Entwicklung |
| `backup run`, `verify`, `restore`, `key` | backup | Sicherungen (Datenbank, Einstellungen, Bankdateien, Dokumentenarchiv) |
| `mail index`, `search`, `show`, `extract`, `status`, `checked` | mail | Thunderbird durchsuchen, Anhänge nach `daten/inbox/mail/` |
| `mail entwurf speichern`, `stand`, `liste` | mail | Mailentwürfe über Thunderbirds Verfassen-Fenster speichern (nie senden), im Entwurfsbuch verfolgen: bearbeitet, gesendet; alte Entwürfe im Entwurfsordner melden (`docs/mail.md`, „Entwürfe“) |
| `categorize`, `report` | analysis | Kategorien zuordnen, Berichte erzeugen (`report --kategorie NAME`: Kategoriebericht) |
| `recurring` | analysis | wiederkehrende Zahlungen: Intervall, Betrag, Jahreskosten, Preisstufen |
| `findings` | analysis | Auffälligkeiten nach Jahreswirkung; Belege, Entscheidung festhalten |
| `akten sync`, `list`, `new`, `missing` | documents, contracts | Akten indexieren und auflisten (`list --json`: `nicht_uebernommen`), Akte anlegen, Fehlliste |
| `akten add` | documents | Dokument ins Archiv aufnehmen und einer Akte zuordnen (wie `dokumente intake`) |
| `dokumente intake`, `uebernehmen` | documents | Eingang, Dateien, Ordnerbäume bzw. alte Akten-Dokumente transkribieren (PDF, Bild, `.txt`) oder lokal lesen (Office, Tabellen, HTML …; die API füllt nur den Kopf) und ablegen (`--dry-run` Vorschau: nichts gesendet, nichts abgelegt, nur die Liste „nicht aufgenommen“ wird aufgefrischt; `--budget`, `--parallel`, `--nochmal`) |
| `dokumente mails` | documents | Dokument-Anhänge ausgewählter Mails über den Mail-Index ins Archiv legen (Vorschau mit `--dry-run`) |
| `dokumente mailtexte` | documents | Mail-Schriftwechsel (Text der Mails nach `regeln/mailtexte.toml`) als Dokumente ins Archiv legen, ein Gespräch je Dokument (Vorschau, Zurückhalten) |
| `dokumente nicht-aufgenommen` | documents | was ein Lauf ansah und nicht ablegte: gescheiterte und bewusst ausgelassene Quellen mit Grund, Fundort, Versuchen und bezahlten Aufrufen |
| `dokumente dubletten` | documents | dasselbe Papier in zwei Dateien (Fassungen) zeigen, `suchen` (listet nur), von Hand verknüpfen, trennen |
| `dokumente transkribieren` | documents | ein Dokument neu transkribieren (bei lokal gelesenen Typen: den Kopf neu erstellen), Handänderungen bleiben |
| `dokumente einstufen`, `einstufung` | documents | Wichtigkeit (1 bis 10) und Kategorie der archivierten Dokumente: `einstufen` ein kleiner pseudonymisierter Textaufruf je Dokument (Vorschau `--dry-run`, `--budget`, `--parallel`), ohne Aufruf nach Schätztabelle; `einstufung` zeigt oder setzt von Hand |
| `dokumente liste`, `zeige`, `suche`, `fristen` | documents | Dokumente auflisten, zeigen, suchen (`--mit-fassungen`); offene Fristen (`fristen --alle`: auch erledigt, bezahlt und „bei Eingang verstrichen“ = mehr als 90 Tage vor dem Eingang abgelaufen) |
| `dokumente tag`, `tags`, `akte` | documents | Schlagwörter und Aktenzuordnung ändern, Schlagwörter auflisten und zusammenführen |
| `dokumente reindex` | documents | Dokumentenindex aus den Begleitdateien neu aufbauen |
| `dokumente entfernen` | documents | Dokumente wieder aus dem Archiv nehmen (Vorschau, `--ja --grund`), Vermerk `entfernt.toml` hält sie vom Eingang fern (`--wiederzulassen`) |
| `scan lauf`, `scan stand` | documents | Scan-Stapel (Scanner-Einzüge) zu einzelnen Dokumenten ablegen (`--dry-run` zuerst; `--batch` über die Batch-API zum Batch-Preis, alle bezahlten Stufen), Seitenbilanz (holt offene Batches ab, `--batch-verwerfen`) (`docs/scan.md`) |
| `scan trennen`, `verbinden`, `seite`, `trenner` | documents | Gruppierung eines Scan-Stapels von Hand korrigieren |
| `scan anmerkungen einlesen`, `liste`, `plan`, `anwenden`, `erledigt` | documents | Gunnars Markierungen von der Prüfseite einlesen, auflisten, in Korrekturen übersetzen und ausführen, abhaken (`docs/scan.md`) |
| `dokumente bereich` | documents | Bereich (Trennzettel) eines Dokuments zeigen, setzen oder entfernen |
| `karten liste`, `zeigen`, `neu`, `setzen`, `umbenennen`, `entfernen`, `konten-abgleich`, `suche` | cards | Karten für Personen und Konten: Stammdaten einmal pflegen, in Formularschreibweise ausgeben, Kontokarten aus der DB nachführen (nur lesend), Personen und Konten in einem Text finden (`docs/karten.md`) |
| `karten formular felder`, `fuellen` | cards | PDF-Formular aus den Karten füllen (Vorlagen `regeln/formulare/`, Kopie nie im Datenverzeichnis oder in git; `--unterschrift` nur auf Gunnars Wort) |
| `karten unterschrift blatt`, `setzen`, `liste`, `zeigen`, `stift`, `entfernen` | cards | Gunnars eigene Unterschriften (nur `rolle = ich`): Blatt zerlegen, Varianten mit Stift, Kontaktbogen |
| `ui` | ui | Unterlagen im Browser ansehen: lokale Seite über das Archiv, nur lesen (`--verknuepfung` legt eine Desktop-Verknüpfung an) |

Das Modul `ui` ist eine reine Ansicht: Es liest das Archiv nur über Klassen von `documents` (je Anfrage eine nur
lesende Verbindung), hat keine eigenen Tabellen und keinen Migrationsbereich; geschrieben wird nur beim Start, wenn
es wie jedes lesende Archivkommando den Index (`document*` in `finanz.db`) aus den Begleitdateien auffrischt. Es lauscht nur auf
`127.0.0.1` und verlangt je Start einen Token (`docs/ui.md`).

Die Registry in `cli/` nennt Kommandos als Zeichenkette `modul:Klasse` und lädt sie erst beim
Aufruf. Ein Modul liefert seine Kommandos mit, ohne dass andere Module angefasst werden.
