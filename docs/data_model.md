# Datenmodell

Beschreibt jede Tabelle und Spalte der SQLite-Datenbank `daten/finanz.db`. Quelle der Wahrheit ist
das SQL in `src/papierkram/db/migrations/`; Layout und Hintergründe stehen in `docs/architecture.md`.

## Konventionen

- **Geld:** ganze Cent als `INTEGER` (`*_cents`). Negativ = Belastung, positiv = Gutschrift. Jede `*_cents`-Spalte hat `CHECK (typeof(x) = 'integer')` (bei `min`/`max`: Integer oder NULL), weil eine INTEGER-Spalte in SQLite sonst `12.5` oder `'abc'` unverändert speichern würde.
- **Daten:** ISO-Text `YYYY-MM-DD`, per `CHECK (date(x) IS x)` erzwungen (`IS` statt `=`, weil `date()` bei Unsinn NULL liefert und ein NULL-CHECK sonst durchginge).
- **Zeitstempel:** ISO-Text in UTC, `YYYY-MM-DDTHH:MM:SSZ` (Default `strftime(...,'now')`).
- **Booleans:** `INTEGER` 0/1 mit `CHECK (x IN (0, 1))`.
- **Pflicht:** "ja" = `NOT NULL` (ggf. mit Default), "nein" = darf `NULL` sein.

### Migrationen

Schemaänderungen nur über `src/papierkram/db/migrations/NNNN_name.sql`. Nummernbereiche:

| Bereich | Modul |
|---|---|
| 0001-0099 | Fundament (Kerntabellen) |
| 0100-0199 | banking |
| 0200-0299 | documents (`0200` Dokumentenarchiv, `0201` Herkunft, Textabdruck, Fassungen, `0202` nicht aufgenommen, bezahlt gescheitert, gemessene Kosten je Abschrift, `0203` Bereich (Trennzettel) und Herkunft `scan`, `0204` Einstufung: Wichtigkeit und Kategorie) |
| 0300-0399 | analysis |
| 0400-0499 | contracts |
| 0500-0599 | depot |
| 0600-0699 | mail |
| 0700-0799 | automation |

Die Tabelle `schema_migration` (`filename`, `applied_at`, `checksum`) führt der MigrationRunner selbst
(sie steht nicht in `0001`). `applied_at` ist UTC im Format `YYYY-MM-DDTHH:MM:SSZ`. Die Prüfsumme wird über den
Text ohne BOM und mit LF-Zeilenenden gebildet (ein CRLF-Checkout ändert sie nicht; `.gitattributes` setzt `*.sql` auf LF).
Bereits angewandte Dateien werden nie geändert; Korrekturen kommen als neue Datei.

## Wahrheitstabellen und Index-Tabellen

| Art | Tabellen | Eigenschaft |
|---|---|---|
| Wahrheitstabellen | `account`, `account_iban`, `import_file`, `bank_transaction`, `transaction_source`, `balance_checkpoint`, `transaction_category` (nur Zeilen `assigned_by = 'manual'`), `finding_decision`, `document_link`, `contract_transaction`, `security`, `depot_snapshot`, `depot_position` | Hier steht die Information zuerst; Verlust ist nur über das Backup behebbar. Die Depottabellen lassen sich nicht aus Rohdateien zurückholen, wenn die archivierten Exporte fehlen; jeder Snapshot ist eine Momentaufnahme. `document_link` und `contract_transaction` sind für Gunnars Verknüpfungen und Ablehnungen gedacht, aber noch schreibt kein Kommando eine solche Zeile: `document_link` füllt bisher niemand (der Code hängt vorhandene Zeilen nur um, verschiebt sie beim Zusammenführen und löscht sie mit `dokumente entfernen --ja`), in `contract_transaction` schreibt nur die Analyse Zeilen `linked_by = 'auto'` (`ContractLinkStore`). |
| Index-Tabellen (Analyse) | `category`, `category_rule`, Zeilen `assigned_by = 'rule'` von `transaction_category` | Abgeleitet aus `regeln/kategorien.toml` und `regeln/regeln.toml`; `papierkram categorize` gleicht sie bei jedem Lauf ab (Ids bleiben stabil) und ersetzt die Regelzeilen (`CategoryStore`). |
| Index-Tabellen (Akten) | `contract`, `contract_payee`, `contract_premium`, `contract_note` | Spiegel von `akten/` (Ordnerbaum plus `akte.toml`). Jederzeit leerbar; `papierkram akten sync` baut sie neu auf. |
| Index-Tabellen (Archiv) | `document`, `document_tag`, `document_akte`, `document_reference`, `document_fts`, `document_origin`, `document_distinct` | Spiegel der Begleitdateien in `daten/dokumente/` (Original plus `.md`). Jederzeit leerbar; `papierkram dokumente reindex` baut sie neu auf, jeder lesende Befehl frischt sie vorher auf. |
| Gedächtnis-Tabellen (Archiv) | `document_paid_failure`, `document_not_filed` | Kein Spiegel: sie betreffen Dateien, die **nicht** im Archiv liegen, und haben keine Begleitdatei. Nur in der DB, von `reindex` unberührt, ohne Fremdschlüssel auf `document`. `document_not_filed` stellt ein Lauf oder eine Vorschau über dieselben Quellen wieder her; `document_paid_failure` ist bezahltes Geld und wird nie automatisch gelöscht. |
| Index-Tabelle (banking) | `booking_acknowledgement` | Angewandte Form der Entscheidungen aus `state.toml` (`[[banking.decisions]]`); wird bei jedem Import und von `papierkram booking derive` komplett neu aufgebaut. |

Damit eine Neuaufbau der Index-Tabellen nichts zerstört, verweist **keine Wahrheitstabelle per Fremdschlüssel
oder Zeilen-`id` auf eine Index-Zeile**. Die Verknüpfungen `document_link` und `contract_transaction`
nutzen stabile Schlüssel: `akte_key` (`<bereich>/<akte>`, kommt aus dem Pfad) beziehungsweise
Dokumentpfad plus SHA-256 (fehlt der Pfad, hängt der Index den Link über den Hash wieder an).
Würden sie per FK auf `contract`/`document` zeigen, löschte `ON DELETE CASCADE` beim Leeren der Index-Tabellen
die Verknüpfungen mit (manuelle Zeilen schreibt bisher kein Kommando, siehe oben).

Buchungen werden von keinem Importer gelöscht. Alles, was an einer Buchung hängt (`transaction_source`,
`transaction_category`, `document_link`, `contract_transaction`), verweist **ohne `ON DELETE`** auf sie:
Das Löschen einer Buchung mit Herkunft, Kategorie oder Verknüpfung schlägt fehl, statt die Handarbeit still
mitzunehmen. Einzige Ausnahme ist die Index-Tabelle `contract_premium` (`ON DELETE SET NULL`).

## Banking

### account

Ein Bankkonto (Giro, Darlehen, Verrechnungskonto, Depot, ...).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| bank | TEXT | ja | Bankname, z. B. `Musterbank Nord`. |
| account_number | TEXT | ja | Kontonummer der Bank ohne führende Nullen. |
| iban | TEXT | nein | Großbuchstaben, ohne Leerzeichen; `NULL` wenn unbekannt. |
| bic | TEXT | nein | BIC der Bank. |
| kind | TEXT | ja | `giro`, `loan`, `clearing`, `savings`, `depot`, `credit_card`, `other`. |
| name | TEXT | ja | Eigene Bezeichnung, z. B. `Girokonto`. |
| owner | TEXT | nein | Kontoinhaber. |
| currency | TEXT | ja | Währungscode, 3 Zeichen, Default `EUR`. |
| storage_key | TEXT | ja | Ordner unter `daten/bank/`, Form `<bank>/<konto>`; dort liegen die Rohdateien. |
| opened_on | TEXT | nein | Eröffnungsdatum (noch von keinem Code gelesen oder geschrieben). |
| closed_on | TEXT | nein | Tag der Schließung: angewandte Form von `[[banking.closed_accounts]]` in `state.toml` (Bank, Kontonummer, Tag; geschrieben von `papierkram konto schliessen`/`oeffnen`, wieder angewandt bei jedem Import und von `booking derive`, übersteht so einen Neuaufbau); nie vor der letzten Buchung. `status` wartet dann nicht mehr auf Dateien, der Import lehnt Buchungen danach ab (`docs/banking.md`, „Konten“). |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (iban)`, `UNIQUE (storage_key)`, `UNIQUE (bank, account_number)`.
- `CHECK`: IBAN ist groß geschrieben und ohne Leerzeichen; Datumsfelder ISO.
- `storage_key` ist die Brücke zum Dateisystem: Importer legen Rohdateien unter `bank/<bank>/<konto>/` ab.
- Ein Konto wird über `(bank, account_number)` erkannt, nicht über die IBAN: Nach einer Sparkassen-Fusion
  bekam das Girokonto eine neue IBAN bei gleicher Kontonummer. `iban` ist die aktuelle IBAN (aus der Datei mit
  dem jüngsten Zeitraum); alle je gesehenen stehen in `account_iban`.

### account_iban

Jede IBAN, unter der ein eigenes Konto je geführt wurde (inklusive der aktuellen). Grundlage der Erkennung
von Umbuchungen zwischen eigenen Konten (`bank_transaction.transfer_account_id`), auch für alte Buchungen,
die noch die frühere IBAN nennen.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| iban | TEXT PK | ja | Großbuchstaben, ohne Leerzeichen, mindestens 15 Zeichen. |
| account_id | INTEGER FK | ja | Konto (`account.id`). |
| first_seen | TEXT | nein | Frühester Buchungstag einer Datei, die das Konto unter dieser IBAN nennt. |
| last_seen | TEXT | nein | Spätester Buchungstag einer solchen Datei. |

- `CHECK`: `first_seen <= last_seen`. Index `(account_id)`.

### import_file

Eine importierte Rohdatei (CSV-Export oder PDF-Auszug); Grundlage der Idempotenz auf Dateiebene.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| sha256 | TEXT | ja | Hash des Dateiinhalts, 64 Zeichen. |
| account_id | INTEGER FK | ja | Konto, zu dem die Datei gehört (`account.id`). |
| format | TEXT | ja | Importer-Kennung, z. B. `sparkasse_camt_csv` (Liste in `docs/banking.md`). |
| original_name | TEXT | ja | Dateiname wie geliefert. |
| stored_path | TEXT | ja | Ablageort, relativ zum Datenverzeichnis, mit `/`, unter `bank/<bank>/<konto>/`. |
| size_bytes | INTEGER | ja | Dateigröße, >= 0. |
| period_start | TEXT | nein | Erster Tag des abgedeckten Zeitraums. |
| period_end | TEXT | nein | Letzter Tag des Zeitraums. |
| row_count | INTEGER | ja | Gebuchte Umsätze in der Datei (ohne vorgemerkte), >= 0. |
| inserted_count | INTEGER | ja | Davon neu eingefügt (Default 0). |
| skipped_pending | INTEGER | ja | Übersprungene vorgemerkte Umsätze (Default 0). |
| content_filter | TEXT | ja | `none` (Default), `debits_only` oder `credits_only`: der Export war gefiltert (z. B. nur Belastungen); sein Zeitraum ist dann nicht vollständig abgedeckt. Der Importer setzt beide Werte (ab 20 Zeilen ohne Gutschrift bzw. ohne Belastung). |
| exported_at | TEXT | nein | Exportzeitpunkt laut Datei, falls angegeben. |
| statement_year | INTEGER | nein | Bei Kontoauszügen: Jahr der Auszugsnummer (`Auszug 7/2020` -> 2020). |
| statement_no | INTEGER | nein | Bei Kontoauszügen: laufende Nummer im Jahr (-> 7), >= 1. Grundlage der Lückenprüfung und der Dedup-Regel: verschiedene Auszüge desselben Formats teilen sich nie eine Buchung. |
| imported_at | TEXT | ja | Importzeitpunkt (UTC). |

- `UNIQUE (sha256)`, `UNIQUE (stored_path)`: dieselbe Datei wird nie zweimal importiert.
- `CHECK`: `period_start <= period_end`, wenn beide gesetzt; `statement_year` und `statement_no` nur gemeinsam.
- Index `ix_import_file_account (account_id, period_start)`: Zeitraumabdeckung und Lücken je Konto;
  partiell `ix_import_file_statement (account_id, statement_year, statement_no)` für fehlende Auszugsnummern.

### bank_transaction

Eine gebuchte Kontobewegung, genau eine Zeile je echter Buchung, gleich aus wie vielen Dateien sie kam.
Vorgemerkte Umsätze werden nicht gespeichert. Die Felder stammen aus der besten Quelle (CSV vor PDF);
welche Dateizeilen die Buchung geliefert oder bestätigt haben, steht in `transaction_source`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| account_id | INTEGER FK | ja | Konto (`account.id`). |
| booking_date | TEXT | ja | Buchungstag. |
| value_date | TEXT | nein | Valuta; `NULL`, wenn nicht geliefert oder kein gültiges Datum. |
| value_date_raw | TEXT | nein | Gelieferter Valuta-Text, der kein Datum ist (z. B. `30.02.26`, Zinsmonat der Bank); sonst `NULL`. |
| amount_cents | INTEGER | ja | Betrag in Cent, negativ = Belastung. |
| currency | TEXT | ja | 3 Zeichen, Default `EUR`. |
| booking_text | TEXT | ja | Buchungstext, z. B. `FOLGELASTSCHRIFT` (Default leer). |
| purpose | TEXT | ja | Verwendungszweck, getrimmt (Default leer). |
| counterparty_name | TEXT | nein | Name der Gegenpartei. |
| counterparty_iban | TEXT | nein | Gegenpartei-IBAN wie geliefert; nicht immer eine echte IBAN. |
| counterparty_bic | TEXT | nein | Gegenpartei-BIC. |
| creditor_id | TEXT | nein | Gläubiger-ID. |
| mandate_reference | TEXT | nein | Mandatsreferenz. |
| end_to_end_reference | TEXT | nein | Kundenreferenz (End-to-End). |
| collector_reference | TEXT | nein | Sammlerreferenz. |
| bank_category | TEXT | nein | Eigene Kategorie der Bank, nur ein Hinweis. |
| source | TEXT | ja | Art der Quelle, aus der die Felder stammen: `csv`, `pdf`, `fints` oder `manual`. |
| import_file_id | INTEGER FK | nein | Datei, aus der die Felder stammen (`import_file.id`). Liefert später eine CSV dieselbe Buchung, die bisher nur aus einem PDF kam, übernimmt die Buchung deren Felder und zeigt auf die CSV. |
| dedup_key | TEXT | ja | Platz der Buchung: `v1:<Buchungstag>:<Betrag in Cent>:<n>`, n = 1, 2, ..., k lückenlos unter den Buchungen des Kontos mit diesem Tag und Betrag, kanonisch sortiert (Text-Fingerabdruck, Inhalt, Dateizeilen), also unabhängig von der Import-Reihenfolge; ein späterer Import kann die Gruppe umnummerieren. Verweise in der DB nur über `id`; der Schlüssel ist die Identität über einen Neuaufbau aus den Rohdateien. Regel in `docs/banking.md`. |
| transfer_account_id | INTEGER FK | nein | Gesetzt, wenn die Gegenpartei ein eigenes Konto ist (`account.id`). |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (account_id, dedup_key)`: eine Buchung je Konto, Tag, Betrag und laufender Nummer; ein Import fügt nur ein,
  was die Datei für einen Tag und Betrag mehr enthält als die DB. Je Gruppe hält die DB `max(meiste Zeilen eines
  Exports, Summe der Zeilen aller Kontoauszüge)`; Regel und Grenzen in `docs/banking.md`.
- `dedup_key` enthält keinen Text: CSV- und PDF-Fassung derselben Buchung (anders formatierter Verwendungszweck) und
  Exporte mit leicht geändertem Text landen auf demselben Platz. Das Präfix `v1:` versioniert die Regel.
- `CHECK`: `dedup_key` nicht leer; `amount_cents` typeof-geprüft (nur Integer); `source` in (`manual`, `fints`) oder
  `import_file_id` gesetzt; `transfer_account_id <> account_id`; `value_date_raw` nur bei `value_date IS NULL`.
- Umbuchungen zwischen eigenen Konten (z. B. Giro -> Darlehen) tragen `transfer_account_id` und
  sollten in Auswertungen nicht als Ausgabe zählen.
- Indizes: `(account_id, booking_date, amount_cents)` (Abgleich beim Import), `(booking_date)`, `(import_file_id)`; partiell
  `(counterparty_iban) WHERE counterparty_iban IS NOT NULL` und
  `(creditor_id, mandate_reference) WHERE creditor_id IS NOT NULL` (Vertragszuordnung, wiederkehrende Zahlungen).
- Fremdschlüssel ohne `ON DELETE`: Konten und Importdateien lassen sich nicht löschen, solange Buchungen daran hängen.

### transaction_source

Herkunft: jede Dateizeile (CSV-Zeile, Block eines PDF-Auszugs), die eine Buchung geliefert oder bestätigt hat.
Eine Buchung aus zwei überlappenden Exporten und einem Kontoauszug hat hier drei Zeilen.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| import_file_id | INTEGER FK | ja | Datei (`import_file.id`). |
| source_line | INTEGER | ja | CSV: Zeilennummer in der Datei (1 = erste Zeile); PDF: laufende Blocknummer im Auszug; >= 1. |
| source_page | INTEGER | nein | PDF: Seite des Blocks; CSV: `NULL`. |
| transaction_id | INTEGER FK | ja | Buchung (`bank_transaction.id`). |
| match_kind | TEXT | ja | `new` (diese Zeile hat die Buchung angelegt), `same_text` (gleicher Inhalt wie die vorhandene Buchung), `same_amount` (gleicher Tag und Betrag, Text abweichend, z. B. PDF gegen CSV). |
| raw | TEXT | ja | Originalzeile beziehungsweise Auszugsblock, unverändert. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `PRIMARY KEY (import_file_id, source_line)`: jede Dateizeile bestätigt höchstens eine Buchung. Unique-Index
  `ux_transaction_source_transaction_file (transaction_id, import_file_id)`: eine Datei bestätigt eine Buchung mit
  höchstens einer Zeile.
- Fremdschlüssel ohne `ON DELETE`.

### balance_checkpoint

Bekannter Kontostand am Ende eines Tages, Grundlage des Saldenabgleichs.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| account_id | INTEGER FK | ja | Konto (`account.id`). |
| balance_date | TEXT | ja | Tag; der Saldo gilt am Ende dieses Tages. |
| balance_cents | INTEGER | ja | Kontostand in Cent. |
| source | TEXT | ja | `pdf`, `csv`, `fints` oder `manual`. |
| import_file_id | INTEGER FK | nein | Quelldatei (`import_file.id`); `NULL` bei `manual`, bei `fints` optional. |
| statement_ref | TEXT | nein | z. B. `Auszug 7/2020`. |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (account_id, balance_date, import_file_id)`: ein Saldo je Datei und Tag. Mehrere Dateien dürfen für denselben Tag einen Saldo nennen (Schlusssaldo von Auszug n = Anfangssaldo von Auszug n+1; zwei Exporte desselben Tages); alle bleiben erhalten, abweichende Werte sind ein Befund des Saldenabgleichs, kein Constraint-Verstoß.
- `CHECK`: `manual` genau ohne Datei, `csv`/`pdf` genau mit Datei, `fints` mit oder ohne.
- Partieller Unique-Index `ux_balance_checkpoint_manual (account_id, balance_date) WHERE import_file_id IS NULL AND source = 'manual'`: ein manueller Saldo je Konto und Tag. Index `ix_balance_checkpoint_import_file (import_file_id)`.
- Saldenabgleich: Summe der Buchungen zwischen zwei Checkpoints muss der Saldodifferenz entsprechen.

### loan_payment (Migrationen 0100 und 0101, banking)

Zins- und Tilgungsanteil der Ratenbuchungen eines Darlehenskontos. Abgeleitet (`LoanPaymentDeriver`), jederzeit neu
aufbaubar (`papierkram booking derive`); Regeln und Reihenfolge der Quellen in `docs/banking.md`, "Darlehen". Der im
Verwendungszweck genannte Restsaldo (`Saldo: 127.155,39-`) steht nicht hier, sondern als `balance_checkpoint`
der Datei. Migration 0101 baut die Tabelle neu auf (Name und alte Spalten bleiben); vorhandene Zeilen gelten
als `text`, bis `papierkram booking derive` läuft.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| transaction_id | INTEGER PK/FK | ja | Ratenbuchung (`bank_transaction.id`), ohne `ON DELETE`. |
| period_start | TEXT | nein | Beginn des Leistungszeitraums laut Text (nur wenn der Text ihn nennt). |
| period_end | TEXT | nein | Ende des Leistungszeitraums laut Text. |
| principal_cents | INTEGER | nein | Tilgungsanteil. |
| interest_cents | INTEGER | nein | Zinsanteil. |
| principal_source | TEXT | nein | Herkunft der Tilgung: `text` (Verwendungszweck der Rate) oder `difference` (Rate minus Zinsen). |
| interest_source | TEXT | nein | Herkunft der Zinsen: `text`, `interest_booking` (Zinsbuchung desselben Tages) oder `difference` (Rate minus Tilgung laut Text). |
| interest_transaction_id | INTEGER FK | nein | Die Zinsbuchung (`bank_transaction.id`), wenn `interest_source = 'interest_booking'`; sonst `NULL`. |

- Eine Zeile je **aufteilbarer** Rate (auf den realen Daten alle); eine Rate, die weder Text noch genau eine
  Zinsbuchung am selben Tag aufteilt, bekommt keine Zeile und wird gemeldet.
- `CHECK`: Tilgung oder Zinsen gesetzt; Beträge typeof-geprüft; `principal_source` genau dann gesetzt, wenn
  `principal_cents` gesetzt ist, ebenso `interest_source`/`interest_cents`; `interest_transaction_id` genau dann
  gesetzt, wenn `interest_source = 'interest_booking'`. Partieller Index `ix_loan_payment_interest
  (interest_transaction_id)`.
- Die Werte folgen der Buchung und ihren Quellen, nicht der Import-Reihenfolge.

### booking_acknowledgement (Migration 0101, banking)

Angewandte Entscheidungen von `papierkram booking confirm`. **Index-Tabelle**: die Entscheidungen selbst stehen in
`state.toml` (`[[banking.decisions]]`), geschlüsselt auf Dateizeilen `<sha256>:<Zeile>`, und werden nach jedem Import
und von `papierkram booking derive` angewandt; die Tabelle wird dabei komplett neu aufgebaut. Sie enthält nur die Arten
`real` und `distinct` (eine Zusammenführung wirkt direkt auf `bank_transaction`).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| kind | TEXT | ja | `real`: die Buchung ist echt, obwohl der Export `import_file_id` sie nicht aufführt. `distinct`: zwei verschiedene Zahlungen. |
| transaction_id | INTEGER FK | ja | Buchung (`bank_transaction.id`); bei `distinct` die mit der kleineren Id. |
| other_transaction_id | INTEGER FK | nein | Bei `distinct` die zweite Buchung (größere Id), sonst `NULL`. |
| import_file_id | INTEGER FK | nein | Bei `real` der Export (`import_file.id`), sonst `NULL`. |

- `CHECK`: `real` genau mit `import_file_id` und ohne zweite Buchung, `distinct` genau umgekehrt;
  `other_transaction_id > transaction_id`. Unique-Index `ux_booking_acknowledgement` über (Art, Buchung, zweite
  Buchung, Datei); partieller Index auf `other_transaction_id`.
- Fremdschlüssel ohne `ON DELETE`. `BankingRepository.unconfirmed` lässt bestätigte (Buchung, Export)-Paare aus.

## Kategorien

### category

Kategorienbaum (ein Elternknoten pro Kategorie).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| name | TEXT | ja | Name, nicht leer. |
| parent_id | INTEGER FK | nein | Oberkategorie (`category.id`); `NULL` = Wurzel. |
| kind | TEXT | ja | `expense`, `income`, `transfer`, `neutral`. |
| note | TEXT | nein | Freitext. |

- Eindeutig ist `(ifnull(parent_id, 0), name)` (`ux_category_parent_name`): gleicher Name nur unter verschiedenen Eltern, auch bei Wurzeln.
- `CHECK`: `parent_id <> id`.

### category_rule

Automatische Zuordnungsregel. Alle gesetzten Bedingungen müssen passen (UND); Muster sind Regex ohne
Groß/Klein-Unterscheidung; bei mehreren Treffern gewinnt die kleinste `priority`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| category_id | INTEGER FK | ja | Zielkategorie (`category.id`). |
| name | TEXT | ja | Warum es die Regel gibt. |
| priority | INTEGER | ja | Kleiner gewinnt, Default 100. |
| active | INTEGER | ja | 0/1, Default 1. |
| account_id | INTEGER FK | nein | Nur für dieses Konto (`account.id`). |
| direction | TEXT | nein | `debit` oder `credit`. |
| counterparty_pattern | TEXT | nein | Regex auf den Namen der Gegenpartei. |
| purpose_pattern | TEXT | nein | Regex auf den Verwendungszweck. |
| booking_text_pattern | TEXT | nein | Regex auf den Buchungstext. |
| counterparty_iban | TEXT | nein | Exakte Gegenpartei-IBAN. |
| creditor_id | TEXT | nein | Exakte Gläubiger-ID. |
| mandate_reference | TEXT | nein | Exakte Mandatsreferenz. |
| amount_min_cents | INTEGER | nein | Untergrenze auf den vorzeichenbehafteten Betrag. |
| amount_max_cents | INTEGER | nein | Obergrenze, ebenso. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `ON DELETE CASCADE` auf `category_id` und `account_id`: wird die Kategorie oder das Konto gelöscht, verschwindet die Regel.
- `CHECK`: mindestens ein Muster/IBAN/Gläubiger-ID/Mandat oder eine Betragsgrenze (keine Regel, die alles trifft); `amount_min_cents <= amount_max_cents`.
- Index `(active, priority)` für die Auswertung in Prioritätsreihenfolge.

### transaction_category

Zuordnung Buchung -> Kategorie: höchstens eine Regelzuordnung und eine manuelle Zuordnung je Buchung.
Beide dürfen nebeneinander bestehen; **die manuelle gewinnt** (die Regelzeile zeigt, was die Regel vorschlagen würde).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| transaction_id | INTEGER PK/FK | ja | Buchung (`bank_transaction.id`). |
| category_id | INTEGER FK | ja | Kategorie (`category.id`). |
| rule_id | INTEGER FK | nein | Auslösende Regel (`category_rule.id`). |
| assigned_by | TEXT PK | ja | `rule` oder `manual`. |
| assigned_at | TEXT | ja | Zeitpunkt der Zuordnung (UTC). |

- `PRIMARY KEY (transaction_id, assigned_by)`. Wirksame Kategorie: `ORDER BY assigned_by = 'manual' DESC LIMIT 1`.
- `CHECK ((assigned_by = 'rule') = (rule_id IS NOT NULL))`: Regelzuordnung hat eine Regel, manuelle keine.
- Auf die Buchung **ohne `ON DELETE`** (eine manuelle Zuordnung verschwindet nie still); auf die Regel
  `ON DELETE CASCADE`: wird eine Regel gelöscht, fallen ihre Zuordnungen weg und werden beim nächsten Lauf neu bewertet.
- Index `(category_id)` für Summen je Kategorie.

## Analyse (Migration 0300, analysis)

`category` und `category_rule` (oben) sind seit 0300 der Index der Dateien `regeln/kategorien.toml` und
`regeln/regeln.toml`; jeder Lauf von `papierkram categorize` baut sie daraus neu auf (Wahrheit sind die Dateien,
siehe `docs/analysis.md`). Neu ist außerdem `finding_decision`.

### category (zusätzliche Spalten)

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| path | TEXT | nein | Pfad der Dateikategorie, z. B. `Versicherung/Kfz`; ihre Identität. `NULL` bei Kategorien ohne Datei. |
| role | TEXT | nein | Maschinenlesbare Bedeutung (`Category.ROLES`), z. B. `versicherung`, `unklar`. |
| fixed | INTEGER | ja | 0/1, Default 0: Fixkosten (vertraglich, wiederkehrend). |
| insurance_kind | TEXT | nein | Versicherungsart, nur unterhalb der Rolle `versicherung`. |

- Unique-Index `ux_category_path` auf `path` (nur wo `path` nicht `NULL` ist).

### category_rule (neu aufgebaut)

SQLite kann ein `CHECK` nicht ändern; 0300 legt die Tabelle neu an (anlegen, kopieren, ersetzen, Indizes
neu). Alle Spalten wie oben, dazu:

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| account_kind | TEXT | nein | Art des Kontos der Buchung (`account.kind`). |
| own_account_kind | TEXT | nein | Umbuchung von/zu einem eigenen Konto dieser Art, oder `any`. |
| via_pattern | TEXT | nein | Regex auf den Zwischenhändler (`Counterparty.via`, z. B. Zahlungsdienst). |

- `name` ist jetzt eindeutig (`ux_category_rule_name`); doppelte Namen älterer Regeln behalten ihre Zeile
  und erhalten ` (#<id>)` angehängt.
- `CHECK`: mindestens ein Muster/IBAN/Gläubiger-ID/Mandat, `account_kind`, `own_account_kind`, `via_pattern`
  **oder** eine Betragsgrenze (strukturelle Bedingungen allein genügen jetzt); `amount_min_cents <= amount_max_cents`.
- Index `ix_category_rule_priority` auf `(active, priority)` bleibt; `priority` ist die Position in `regeln.toml`.

### finding_decision

Gunnars Entscheidung zu einer Auffälligkeit der Analyse (Wahrheit, nicht abgeleitet; überlebt jeden Lauf).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| finding_key | TEXT PK | ja | Stabiler Schlüssel der Auffälligkeit. |
| decision | TEXT | ja | `gewollt`, `erledigt` oder `falsch`. |
| note | TEXT | nein | Notiz zur Entscheidung. |
| decided_at | TEXT | ja | Zeitpunkt (UTC). |

- Kein Fremdschlüssel: der Schlüssel ist stabil über Neuberechnungen. `papierkram findings <Schlüssel> --decide offen`
  entfernt die Zeile.

## Akten-Index (aus `akten/` aufgebaut, leerbar)

### contract

Eine Akte (Vertrag oder Thema), gelesen aus `akte.toml`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| akte_key | TEXT PK | ja | `<bereich>/<akte>`, z. B. `versicherung/beispiel_kfz`. |
| area | TEXT | ja | Bereich: `versicherung`, `bank`, `haus`, ... |
| title | TEXT | ja | Titel. |
| provider | TEXT | nein | Anbieter. |
| kind | TEXT | nein | Art, z. B. `kfz_haftpflicht`, `strom`. |
| contract_number | TEXT | nein | Vertragsnummer. |
| start_date | TEXT | nein | Vertragsbeginn. |
| end_date | TEXT | nein | Vertragsende. |
| term_months | INTEGER | nein | Laufzeit in Monaten, > 0. |
| notice_period_months | INTEGER | nein | Kündigungsfrist in Monaten, >= 0. |
| notice_text | TEXT | nein | Klausel im Wortlaut, falls unregelmäßig. |
| payment_interval_months | INTEGER | nein | Zahlweise: 1, 2, 3, 6 oder 12 Monate. |
| status | TEXT | ja | `active` (Default), `cancelled`, `ended`, `topic`. |
| akte_toml_sha256 | TEXT | nein | Hash der `akte.toml`, Änderungserkennung für den Sync. |
| indexed_at | TEXT | ja | Zeitpunkt der Indizierung (UTC). |
| first_term_end | TEXT | nein | Letzter Tag der ersten Laufzeit, einschließlich (Migration `0400`). |
| renewal_kind | TEXT | nein | `verlaengerung`, `unbefristet` oder `keine`; `NULL` = unbekannt (`0400`). |
| renewal_months | INTEGER | nein | Verlängerung in Monaten bei `verlaengerung`, > 0 (`0400`). |
| notice_period_days | INTEGER | nein | Kündigungsfrist, wenn in Tagen/Wochen angegeben (Wochen × 7), >= 0; sonst `notice_period_months` (`0400`). |

- `CHECK`: `akte_key` beginnt mit `area || '/'` und hat dahinter einen Akten-Namen.
- `akte_toml_sha256 IS NULL`: Ordner der Akte ohne `akte.toml` (Titel = Ordnername).
- `term_months` ist die Länge der ersten Laufzeit, wenn sie ganze Monate ab `start_date` ist.
  Fristberechnung: `docs/akten.md`, „Fristen“.

### contract_note

Datierte Fristen und Hinweise einer Akte (`[[termin]]` in `akte.toml`), z. B. ein
Sonderkündigungsrecht nach Beitragserhöhung. Index-Tabelle, Migration `0400`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| akte_key | TEXT FK | ja | Akte (`contract.akte_key`). |
| note_date | TEXT | ja | Datum der Frist bzw. des Hinweises. |
| kind | TEXT | ja | `sonderkuendigung`, `frist`, `hinweis`. |
| text | TEXT | ja | Beschreibung, nicht leer. |
| document_path | TEXT | nein | `quelle` der `[[termin]]`-Angabe **so, wie sie in `akte.toml` steht** (Dateiname oder Originalname eines Dokuments dieser Akte im Archiv), kein Archivpfad. |

- `ON DELETE CASCADE ON UPDATE CASCADE` auf `akte_key`. Index `(akte_key, note_date)`.

### contract_payee

Woran sich die Buchungen einer Akte erkennen lassen (Zahlungsempfänger-Merkmale).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| akte_key | TEXT FK | ja | Akte (`contract.akte_key`). |
| iban | TEXT | nein | IBAN des Anbieters. |
| creditor_id | TEXT | nein | Gläubiger-ID. |
| mandate_reference | TEXT | nein | Mandatsreferenz. |
| counterparty_pattern | TEXT | nein | Regex (ohne Groß/Klein) auf den Namen. |

- `ON DELETE CASCADE ON UPDATE CASCADE` auf `akte_key`; `CHECK`: mindestens ein Merkmal gesetzt. Index `(akte_key)`.

### contract_premium

Beitragsverlauf einer Akte, aus zwei Quellen.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| akte_key | TEXT FK | ja | Akte (`contract.akte_key`). |
| valid_from | TEXT | ja | Gültig ab. |
| valid_to | TEXT | nein | Gültig bis (`NULL` = offen). |
| amount_cents | INTEGER | ja | Betrag je Zahlungsintervall, positiv. |
| interval_months | INTEGER | ja | 1, 2, 3, 6 oder 12. |
| source | TEXT | ja | `akte` = laut Unterlagen, `buchung` = aus Buchungen abgeleitet. |
| document_path | TEXT | nein | Beleg bei `akte`: die `quelle` der `[[beitrag]]`-Angabe **so, wie sie in `akte.toml` steht** (Dateiname oder Originalname eines Dokuments dieser Akte im Archiv), kein Archivpfad. |
| transaction_id | INTEGER FK | nein | Beleg bei `buchung` (`bank_transaction.id`). |
| note | TEXT | nein | Freitext. |

- `UNIQUE (akte_key, valid_from, source)`; `CHECK`: `valid_from <= valid_to`.
- `ON DELETE CASCADE ON UPDATE CASCADE` auf `akte_key`; `ON DELETE SET NULL` auf `transaction_id`.
- Der Vergleich `akte` gegen `buchung` deckt Beitragserhöhungen und Abweichungen zu den Unterlagen auf.

## Dokumentenarchiv-Index (aus den Begleitdateien aufgebaut, Migrationen `0200` bis `0204`, leerbar)

Die Wahrheit liegt in den Dateien unter `daten/dokumente/` (`docs/archiv.md`): je Dokument das Original und
die Begleitdatei `<name>.md` mit TOML-Kopf und Abschrift. Diese Tabellen sind nur ein Index davon;
`papierkram dokumente reindex` leert und füllt sie, jeder lesende Befehl frischt sie auf (neue oder geänderte
Begleitdateien lesen, verschwundene entfernen). Die Migration `0200` hat die alte Tabelle `document` (Index
der Dateien in `akten/`) gelöscht und neu angelegt: ein Index, es ging nichts verloren. Die Migration `0201`
(nach `0200`) ergänzt zwei Spalten von `document` und die Tabellen `document_origin` und `document_distinct`;
auch sie sind nur ein Spiegel der Begleitdateien (`[[herkunft]]`, `textabdruck`, `fassung_von`,
`nicht_fassung_von`). Die Migration `0202` bringt `document_paid_failure` und `document_not_filed` - kein Spiegel, sondern das
Gedächtnis des Eingangs (siehe dort); sie ergänzt `document.transcription_cost_usd`; `document_paid_failure` ersetzt die Tabelle `document_truncated_call` aus
`0201` (die Zeilen werden mit Grund `abgeschnitten` übernommen, die alte Tabelle gelöscht). Die Migration `0203`
ergänzt die Spalten des Bereichs (`chunk`, `chunk_text`, `chunk_open`, `scan_note`: Kopfschlüssel `bereich`,
`bereich_text`, `bereich_offen`, `scan_hinweis`) und lässt die Herkunftsart `scan` zu: `document_origin` und
`document_not_filed` werden dafür neu aufgebaut (die `CHECK`-Bedingung von `kind`/`origin_kind` lässt sich in SQLite
nicht ändern), jede Zeile bleibt erhalten. Ein vor `0203` indiziertes Dokument kann die neuen Schlüssel nicht haben
(der Leser hätte sie als unbekannt abgelehnt und die Datei nicht indiziert, das nächste Auffrischen liest sie): die
Vorgaben `''`/`0` sind seine richtigen Werte, nichts muss neu gelesen werden. Ebenso die Migration `0204`: sie ergänzt `document` um die Spalten der
Einstufung (Kopfschlüssel `wichtigkeit`, `kategorie`, `unterkategorie` und Tabelle `[einstufung]`, `docs/archiv.md` „Einstufung“); eine Begleitdatei mit
den Schlüsseln konnte vorher nicht indiziert werden, die Vorgaben sind die richtigen Werte aller vorhandenen Zeilen.

### document

Ein Dokument je Zeile. Die Spalten entsprechen den Kopfschlüsseln der Begleitdatei.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT PK | ja | Hash des Originals, 64 Hex-Zeichen klein (`id` im Kopf). |
| path | TEXT UNIQUE | ja | Pfad des Originals relativ zum Datenverzeichnis, mit `/`: `dokumente/<jahr>/<datei>`. |
| sidecar_sha256 | TEXT | ja | Hash der Begleitdatei (erkennt Änderungen beim Auffrischen), 64 Zeichen. |
| original_name | TEXT | ja | Dateiname, wie geliefert (`original`). |
| received_on | TEXT | ja | Tag des Eingangs (`eingang`). |
| document_date | TEXT | nein | Dokumentdatum (`datum`); `NULL` = unbekannt. |
| sender | TEXT | ja | Absender (`absender`), `''` wenn unbekannt. |
| title | TEXT | ja | Titel (`titel`). |
| summary | TEXT | ja | Zusammenfassung (`zusammenfassung`). |
| amount_cents | INTEGER | nein | Betrag in Cent (`betrag_cent`); typeof-geprüft. |
| due_date | TEXT | nein | Zahlung fällig am (`faellig`). |
| deadline | TEXT | nein | Frist für eine Handlung (`frist`). |
| deadline_text | TEXT | ja | Beschreibung der Frist (`frist_text`), `''` ohne. |
| action | TEXT | ja | Was Gunnar tun muss (`handlungsbedarf`); `''` = nichts. |
| pages | INTEGER | nein | Seitenzahl (`seiten`), >= 0. |
| size_bytes | INTEGER | ja | Größe des Originals, >= 0. |
| local_only | INTEGER | ja | 0/1, Default 0: `nur_lokal`, nie an die API. |
| transcription_source | TEXT | ja | `api` oder `lokal` (`[transkription] quelle`). |
| transcription_model | TEXT | ja | Modell (`modell`), `''` bei `lokal`. |
| prompt_version | INTEGER | ja | Version des Prompts, 0 bei `lokal`, >= 0. |
| transcribed_on | TEXT | ja | Tag der Transkription (`[transkription] datum`). |
| input_tokens | INTEGER | ja | Eingabe-Tokens, >= 0. |
| output_tokens | INTEGER | ja | Ausgabe-Tokens, >= 0. |
| transcription_cost_usd | TEXT | nein | Gemessene Kosten aller API-Aufrufe der Abschrift in USD als Dezimaltext (`[transkription] kosten_usd`; Migration `0202`, `ALTER TABLE`); `NULL` bei `lokal`, ohne bekannten Preis und bei Begleitdateien, die vor dem Schlüssel geschrieben wurden. `ArchiveCost` summiert die Spalte und rechnet nur für API-Dokumente ohne Wert aus den Tokens. Index-Spalte: `reindex` füllt sie neu. |
| indexed_at | TEXT | ja | Zeitpunkt der Indizierung (UTC). |
| text_fingerprint | TEXT | ja | `textabdruck`: Fingerabdruck der lokalen Textebene (64 Hex-Zeichen), `''` = keiner (Migration `0201`, Default `''`). |
| version_of | TEXT | ja | `fassung_von`, wie die Begleitdatei es nennt: `id` des Hauptdokuments, `''` = kein Verweis (Migration `0201`, Default `''`). |
| chunk | TEXT | ja | `bereich`: Kürzel des Trennzettels, wie geschrieben (`V1`), `''` = keiner (Migration `0203`, Default `''`). Filter (`PaperFilter.chunk`, `--bereich`) vergleichen ohne Groß-/Kleinschreibung. |
| chunk_text | TEXT | ja | `bereich_text`: Text des Trennzettels (`Vogler Ordner`), `''` = keiner (Migration `0203`). |
| chunk_open | INTEGER | ja | 0/1, Default 0: `bereich_offen` - aus einem Scan-Stapel, dessen Trennzettel noch nicht gescannt ist; nie zusammen mit einem `chunk` (`CHECK`). |
| scan_note | TEXT | ja | `scan_hinweis`: fehlende Seiten, unsichere Gruppierung, `''` = keiner (Migration `0203`). |
| importance | INTEGER | nein | `wichtigkeit` 1 bis 10 (`CHECK`), `NULL` = nicht eingestuft (Migration `0204`). Teilindex `ix_document_importance`. Filter `PaperFilter.importance_from`, Sortierung `ArchiveRepository` `importance_desc`. |
| category | TEXT | ja | `kategorie`: Schlüssel aus `regeln/einstufung.toml`, `''` = keiner (Migration `0204`, Default `''`). Ob der Schlüssel im Katalog steht, prüft der Index nicht. |
| subcategory | TEXT | ja | `unterkategorie`, `''` = keine (Migration `0204`). Teilindex `ix_document_category` auf `(category, subcategory)`. Filter `PaperFilter.category` (`haupt` oder `haupt/unter`). |
| classification_source | TEXT | ja | `[einstufung] quelle`: `''` (keine Tabelle), `api` oder `geschaetzt` (`CHECK`; Migration `0204`). |
| classification_hand | TEXT | ja | die Felder, die von Hand gesetzt sind (ohne passenden Fingerabdruck in `[einstufung.stand]`), kommagetrennt (`wichtigkeit,kategorie`), `''` = keines (Migration `0204`). |

- `CHECK`: Länge und Zeichen von `sha256` (Hex), Datumsspalten per `date(x) IS x`, Zahlenspalten typeof-geprüft;
  `text_fingerprint` und `version_of` sind `''` oder 64 kleine Hex-Zeichen.
- Index `(document_date)`; Teilindizes `ix_document_text_fingerprint` (`text_fingerprint`),
  `ix_document_version_of` (`version_of`) und `ix_document_chunk` (`chunk`), je nur für nicht leere Werte.
- `version_of` ist der Verweis, wie die Begleitdatei ihn sagt, nicht geprüft: ob er gilt (Ziel im Index, selbst
  keine Fassung), wertet die Leseseite aus (`docs/archiv.md`, „Fassungen“).

### document_tag

Schlagwörter eines Dokuments (`tags` im Kopf).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT FK | ja | Dokument (`document.sha256`). |
| tag_key | TEXT | ja | Schlüssel des Schlagworts (klein, nur `a-z0-9-`; `Gärtnerei` = `gaertnerei`). |
| tag | TEXT | ja | Schreibweise, wie sie in der Begleitdatei steht. |

- PK `(sha256, tag_key)`; `ON DELETE CASCADE`. Index `(tag_key)`.

### document_akte

Akten eines Dokuments (`akten` im Kopf). **Kein Fremdschlüssel auf `contract`:** `contract` ist selbst ein
Index (`papierkram akten sync`), ein Verweis auf eine Akte, die es nicht gibt, wird gemeldet, nicht gelöscht.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT FK | ja | Dokument. |
| akte_key | TEXT | ja | `<bereich>/<akte>`. |

- PK `(sha256, akte_key)`; `ON DELETE CASCADE` auf `sha256`. Index `(akte_key)`.

### document_reference

Referenzen, die auf dem Papier stehen (`[[referenzen]]`): Rechnungsnummer, Kundennummer, Aktenzeichen,
Vertragsnummer.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT FK | ja | Dokument. |
| position | INTEGER | ja | Reihenfolge im Kopf, >= 1. |
| kind | TEXT | ja | Art der Angabe (`art`), z. B. `Kundennummer`. |
| value | TEXT | ja | Wert (`wert`). |

- PK `(sha256, position)`; `ON DELETE CASCADE`. Index `(value)`.

### document_fts

Virtuelle FTS5-Tabelle für die Volltextsuche (`unicode61` mit `remove_diacritics 2`): Spalten `sha256`
(`UNINDEXED`), `title`, `sender`, `summary`, `tags`, `refs`, `body` (die Abschrift) und `folded`: alle
diese Texte noch einmal in der deutschen Faltung von `core/text_folding.py` (`Müller` -> `Mueller`,
`Straße` -> `Strasse`, Groß-/Kleinschreibung bleibt), leer, wenn die Faltung nichts ändert. Die Suche
fragt jedes Wort wie getippt und gefaltet ab, so finden sich `müller`/`mueller` und `straße`/`strasse`
gegenseitig. Wird mit dem Rest des Index gefüllt.

### document_origin

Fundorte eines Dokuments (`[[herkunft]]`): eine Zeile je Eintrag, in der Reihenfolge der Begleitdatei. Die Spalten
der jeweils anderen Art bleiben `''` bzw. `NULL`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT FK | ja | Dokument (`document.sha256`). |
| position | INTEGER | ja | Reihenfolge im Kopf, >= 1. |
| kind | TEXT | ja | `art`: `mail`, `datei`, `eingang` oder `scan` (Seiten aus einem Scanner-Rohstapel, Migration `0203`). |
| mail_date | TEXT | nein | Bei `mail`: Tag der Mail (`datum`); `NULL` = unbekannt. |
| sender | TEXT | ja | Bei `mail`: Absender (`absender`), sonst `''`. |
| subject | TEXT | ja | Bei `mail`: Betreff (`betreff`), sonst `''`. |
| attachment | TEXT | ja | Bei `mail`: Name des Anhangs in der Mail (`anhang`); bei `scan`: die Seiten des Rohstapels in diesem Dokument (`seiten`, `3-5,7`) - der Teil der Quelle, wie ein Anhang der Teil einer Mail ist (bewusste Doppelnutzung statt einer weiteren Spalte in zwei Tabellen; `Provenance.columns`/`of_columns` bilden sie nach `kind` ab); sonst `''`. |
| message_key | TEXT | ja | Bei `mail`: Message-ID ohne `<>` (`message_id`; gleich dem `message_key` des Mail-Index, überlebt dessen Neuaufbau), sonst `''`. |
| mail_id | INTEGER | nein | Bei `mail`: Nummer im Mail-Index (`mail_id`); nur Bequemlichkeit, `NULL` = unbekannt, >= 0. |
| path | TEXT | ja | Bei `datei`: Pfad, wie angegeben (`pfad`); bei `eingang`: Name im Eingang; bei `scan`: Name des Rohstapels in `daten/scan/roh/`; sonst `''`. |
| modified_at | TEXT | nein | Bei `datei` und `eingang`: Änderungszeit der Datei (`geaendert`, Ortszeit, `YYYY-MM-DDTHH:MM:SS`); bei `scan`: Zeit des Scans; sonst `NULL`. |

- PK `(sha256, position)`; `ON DELETE CASCADE`. Teilindex `ix_document_origin_message` (`message_key`) für nicht leere Werte.
- **Mail-Text (`dokumente mailtexte`), keine Migration:** Eine Zeile mit `kind = 'mail'` und leerem `attachment` ist der **Text dieser
  Mail**; ein Dokument, das ein Mail-Gespräch ist, hat eine solche Zeile je Mail (Message-ID in `message_key`), ein Anhang-Dokument
  Zeilen mit nicht leerem `attachment`. Daran erkennt `ConversationArchive` bekannte und gewachsene Gespräche, und beide Arten
  hängen über denselben `message_key` zusammen („Gehört zusammen“).
- `CHECK`: `kind` in den vier Werten, `mail_date` per `date(x) IS x`, `modified_at` als Zeitstempel ohne Zone, `mail_id` Integer.

### document_distinct

Entscheidungen „nicht dasselbe Papier“ (`nicht_fassung_von`): eine Zeile je Eintrag. Der Abgleich (`dubletten`,
`dubletten suchen`, Eingang) schlägt ein solches Paar nie vor.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT FK | ja | Dokument, dessen Begleitdatei die Entscheidung enthält (`document.sha256`). |
| other_sha256 | TEXT | ja | `id` des anderen Dokuments, 64 kleine Hex-Zeichen, nicht gleich `sha256`. |

- PK `(sha256, other_sha256)`; `ON DELETE CASCADE` auf `sha256`. **Kein FK auf `other_sha256`:** das andere
  Dokument kann fehlen.

### document_paid_failure

Was die API für eine Datei berechnet hat, die **nicht** im Archiv liegt: jeder Fehlschlag nach einem bezahlten
Aufruf (abgelehnt, an der Ausgabegrenze abgeschnitten, Antwort nicht lesbar, Seiten fehlen, Ablage nach guter Antwort
gescheitert, Budgetstopp nach bezahlten Aufrufen). Der nächste Eingang sendet den Inhalt nicht noch einmal, außer mit
`--nochmal` (bei einem abgeschnittenen Aufruf auch, sobald die Ausgabegrenze über der vermerkten liegt;
`notfiled/paid_failures.py`, `docs/archiv.md` „Bezahlt und gescheitert“). **Nur in der DB** (die Datei ist ja nicht im
Archiv), von `reindex` unberührt, Zeilen werden nie automatisch gelöscht; `ArchiveCost` zählt sie zu den Kosten. Eine
verlorene Zeile kostet höchstens einen Aufruf je Datei noch einmal. Ersetzt `document_truncated_call` (`0201`).

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| sha256 | TEXT PK | ja | SHA-256 der Quelldatei, 64 kleine Hex-Zeichen. Kein FK: die Datei ist nicht im Archiv. |
| reason | TEXT | ja | `abgeschnitten`, `abgelehnt`, `antwort_unlesbar`, `unvollstaendig`, `ablage`, `budget`, `abbruch` oder `sonstiges` (der letzte Fehlschlag). |
| reason_text | TEXT | ja | Text des letzten Fehlschlags. |
| max_tokens | INTEGER | ja | Ausgabegrenze des letzten fehlgeschlagenen Aufrufs, > 0. |
| calls | INTEGER | ja | Bezahlte Aufrufe bisher, alle Fehlschläge zusammen, >= 1. |
| cost_usd | TEXT | nein | Summe der Kosten als Dezimaltext; `NULL` = nichts bepreist (Modell ohne Preis). |
| first_failed | TEXT | ja | Tag des ersten Fehlschlags (`date(x) IS x`). |
| last_failed | TEXT | ja | Tag des letzten Fehlschlags (`date(x) IS x`). |

- `CHECK`: `sha256` 64 kleine Hex-Zeichen, `reason` in den acht Werten, `max_tokens` und `calls` Integer.

### document_not_filed

Die Liste „nicht aufgenommen“ (`docs/archiv.md`): eine Zeile je Quelle (Ort), die ein Lauf von `intake`, `mails`, `mailtexte`,
`uebernehmen` oder `akten add` geprüft oder vorab mit Grund ausgelassen und nicht abgelegt hat (die wenigen Ausnahmen ohne Zeile: `docs/archiv.md`, „Nicht aufgenommen“). **Nur in der DB**, kein FK auf `document`
(`reindex` leert `document`), von `reindex` unberührt; ein Lauf oder eine Vorschau über dieselben Quellen füllt sie
neu. Gelesen wird sie nur über `NotFiledListing`, das Zeilen ausblendet, deren Inhalt oder Ort inzwischen im Archiv
liegt; `NotFiledList` entfernt sie beim Schreiben ebenso.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| source_key | TEXT | ja | Der Ort, eindeutig: `mail:<Message-ID>:<Anhang>` (ohne Message-ID `#<Mail-Nr>`, ohne beides `?<Datum>\|<Absender>\|<Betreff>`), `datei:<absoluter Pfad, Windows-Schreibweise klein>` oder `eingang:<absoluter Pfad, klein>`; bei jeder Art bekommt ein weiterer Ort gleichen Namens (zweiter Anhang gleichen Namens in derselben Mail, ZIP-Mitglieder gleichen Pfads oder nur in Groß-/Kleinschreibung verschieden) ein angehängtes `#2`, `#3` …. Nicht leer. |
| sha256 | TEXT | ja | SHA-256 der Datei, wenn sie gelesen wurde, sonst `''` (ausgelassen, nie gezogener Mail-Anhang, unlesbar); Vorgabe `''`. Verbindet mit `document_paid_failure`. |
| name | TEXT | ja | Dateiname bzw. Anhangname bzw. Ordnername. |
| size_bytes | INTEGER | nein | Größe; `NULL` = unbekannt, >= 0. |
| file_type | TEXT | ja | Endung klein mit Punkt (`.xlsx`), `''` ohne Endung, `ordner` für einen ausgelassenen Ordner. |
| kind | TEXT | ja | `gescheitert` oder `ausgelassen`. |
| reason | TEXT | ja | Grundcode (`zu_lang`, `zu_gross`, `nicht_lesbar`, `passwort`, `dateityp`, `api_fehler`, `bankunterlage`, `nicht_versucht`, `fehler`, `beipack`, `absender`, `bild`, `ordnermuster`, `zurueckgehalten` (Art `ausgelassen`: ein von Gunnar zurückgehaltenes Mail-Gespräch oder ein mit `--ohne-anhang`/`--nur-anhang` ausgelassener Anhang), `keine_unterlage` (Art `ausgelassen`: Datei, die nie eine Unterlage ist, oder dekorative HTML-Seite), `entfernt` (Art `ausgelassen`: der Inhalt steht im Vermerk `dokumente/entfernt.toml`, `dokumente entfernen`); Bedeutung in `docs/archiv.md`). Nur `<> ''` geprüft: die Liste der Codes steht im Code (`NotFiledReason`), neue Codes brauchen keine Migration. |
| reason_text | TEXT | ja | Text des Laufs zu diesem Grund. |
| origin_kind, mail_date, sender, subject, attachment, message_key, mail_id, path, modified_at | | | Fundort, genau wie `document_origin` (`kind` heißt hier `origin_kind`; bei `eingang` ist `path` der Name im Eingang, der volle Pfad steht nur im `source_key`). |
| first_seen | TEXT | ja | Tag, an dem ein Lauf oder eine Vorschau die Quelle zuerst sah (`date(x) IS x`). |
| last_seen | TEXT | ja | Tag, an dem zuletzt (`date(x) IS x`). |
| tries | INTEGER | ja | Echte Läufe, die die Quelle unabgelegt sahen (Vorschauen zählen nicht), >= 0; Vorgabe 0. |

- `UNIQUE (source_key)`. Teilindex `ix_document_not_filed_sha` (`sha256`) für nicht leere Werte, Index
  `ix_document_not_filed_reason` (`kind`, `reason`).
- `CHECK`: `kind` in den zwei Werten, `origin_kind` in den vier Werten (`scan` seit `0203`; Schlüssel `scan:<rohstapel>:<seiten>`), `sha256` leer oder 64 kleine Hex-Zeichen,
  `mail_date` und `modified_at` wie in `document_origin`, `size_bytes`, `mail_id`, `tries` Integer >= 0.

## Verknüpfungen (überleben einen Index-Neuaufbau)

### document_link

Dokument <-> Buchung, z. B. Rechnung zur Abbuchung. **Wahrheitstabelle, nur in der DB** (Begleitdateien
wissen nichts davon; `reindex` lässt sie unberührt, gesichert wird sie mit der DB). Bewusst ohne FK auf `document`.
Noch legt kein Kommando eine Zeile an (weder `manual` noch `auto`); der Code hängt vorhandene Zeilen nur über den
SHA-256 um, verschiebt sie beim Zusammenführen von Buchungen und löscht sie mit dem Dokument.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| document_path | TEXT | ja | Wie `document.path` (Archivpfad `dokumente/<jahr>/<datei>`). |
| document_sha256 | TEXT | ja | Hash des Dokuments; hängt den Link wieder an, wenn der Pfad nicht mehr existiert (der Index sucht die Datei mit gleichem Inhalt). Zeigt auch der Hash ins Leere, meldet `reindex` die Verknüpfung. |
| transaction_id | INTEGER FK | ja | Buchung (`bank_transaction.id`). |
| linked_by | TEXT | ja | `manual` oder `auto`. |
| rejected | INTEGER | ja | 0/1, Default 0. 1 = Gunnar hat die automatische Verknüpfung abgelehnt; die Zeile bleibt, damit der nächste Lauf sie nicht wieder vorschlägt. |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (document_path, transaction_id)`; `CHECK (rejected = 0 OR linked_by = 'auto')`; auf die Buchung ohne `ON DELETE`. Indizes `(transaction_id)`, `(document_sha256)`.
- Gelöscht werden Zeilen nur mit ihrem Dokument (`papierkram dokumente entfernen --ja`): vorher stehen sie im Vermerk
  `daten/dokumente/entfernt.toml` (`buchungen`, `docs/archiv.md`, „Entfernen“).

### contract_transaction

Akte <-> Buchung (welche Buchung gehört zu welchem Vertrag). Bewusst ohne FK auf `contract`. Geschrieben werden bisher
nur Zeilen `linked_by = 'auto'` von der Analyse (`ContractLinkStore`, mit den Treffern abgeglichen); Zeilen `manual` und
`rejected = 1` schreibt noch kein Kommando, die Analyse lässt sie aber unberührt.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| akte_key | TEXT | ja | Wie `contract.akte_key`. |
| transaction_id | INTEGER FK | ja | Buchung (`bank_transaction.id`). |
| linked_by | TEXT | ja | `manual` oder `auto` (über `contract_payee`). |
| rejected | INTEGER | ja | 0/1, Default 0. 1 = automatische Verknüpfung abgelehnt (bleibt als Sperre stehen). |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (akte_key, transaction_id)`; `CHECK (rejected = 0 OR linked_by = 'auto')`; auf die Buchung ohne `ON DELETE`. Index `(transaction_id)`.
- Ein `akte_key` ohne passende Akte ist erlaubt (verwaist), wenn die Akte entfernt oder umbenannt wurde; der Sync sollte das melden.

## Depot

Modul `depot` (Migration `0500`, Beschreibung in `docs/depot.md`). Das Depot selbst ist eine Zeile in `account`
(`kind = 'depot'`), jeder Export eine Zeile in `import_file` (`format = consorsbank_depot_kompakt`). Der Export ist
eine Momentaufnahme des Bestands; die Werte stehen so, wie die Bank sie nennt (Prozentwerte werden nicht
gespeichert). Stückpreise stehen exakt als Integer in Millionstel Euro (`*_micro`), Stückzahlen als exakter
Dezimaltext. Zeiten (`exported_at`, `price_at`) sind Ortszeit aus der Datei, `YYYY-MM-DDTHH:MM:SS` ohne Zone
(`created_at` ist dagegen UTC).

### security

Ein Wertpapier, über die WKN erkannt.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| wkn | TEXT | ja | Wertpapierkennnummer, nicht leer. |
| isin | TEXT | nein | ISIN, 12 Zeichen, Großbuchstaben; `NULL`, weil der Export keine liefert. |
| name | TEXT | ja | Name wie zuerst geliefert, nicht leer. |
| kind | TEXT | ja | Gattung wie geliefert (`Aktie`, `ETF`, `Zertifikat`, ...), nicht leer. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (wkn)`, `UNIQUE (isin)`.

### depot_snapshot

Ein Stand des Depots, genau einer je Export.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| account_id | INTEGER FK | ja | Depot (`account.id`). |
| import_file_id | INTEGER FK | ja | Exportdatei (`import_file.id`). |
| exported_at | TEXT | ja | Exportzeit laut Datei (Ortszeit, 19 Zeichen). |
| total_value_cents | INTEGER | ja | Gesamtwert des Depots in Cent. |
| total_gain_cents | INTEGER | ja | Entwicklung seit Kauf in Cent, wie genannt. |
| total_today_cents | INTEGER | ja | Entwicklung heute in Cent, wie genannt. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (import_file_id)`, `UNIQUE (account_id, exported_at)`: eine andere Datei mit gleicher Depotnummer und
  Exportzeit wird abgelehnt.
- `CHECK`: `exported_at` ist ein gültiger Zeitstempel mit 19 Zeichen; die `*_cents`-Spalten sind typeof-geprüft.
- Fremdschlüssel ohne `ON DELETE`.

### depot_position

Eine Position eines Standes: ein Wertpapier in einem Snapshot.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| snapshot_id | INTEGER FK | ja | Stand (`depot_snapshot.id`), `ON DELETE CASCADE`. |
| security_id | INTEGER FK | ja | Wertpapier (`security.id`). |
| quantity | TEXT | ja | Stück bzw. Nominal als exakter Dezimaltext mit Punkt (`"102.38333"`), nicht leer. |
| cost_price_micro | INTEGER | ja | Einstandskurs je Stück inklusive Nebenkosten, in Millionstel Euro. |
| cost_value_cents | INTEGER | ja | Einstandswert in Cent. |
| price_micro | INTEGER | ja | Kurs je Stück in Millionstel Euro. |
| price_at | TEXT | ja | Zeitpunkt des Kurses (Ortszeit, 19 Zeichen). |
| venue | TEXT | ja | Handelsplatz des Kurses. |
| value_cents | INTEGER | ja | Gesamtwert der Position in Cent. |
| today_change_cents | INTEGER | ja | Entwicklung heute in Cent. |
| gain_cents | INTEGER | ja | Entwicklung seit Kauf in Cent, wie genannt. |

- `UNIQUE (snapshot_id, security_id)`; Index `ix_depot_position_security (security_id, snapshot_id)` (Verlauf eines
  Wertpapiers über die Stände).
- `CHECK`: `quantity` ist Text, `price_at` ein gültiger Zeitstempel mit 19 Zeichen; `*_cents` und `*_micro`
  typeof-geprüft.
- `security_id` ohne `ON DELETE`: ein Wertpapier mit Positionen lässt sich nicht löschen.

## Beziehungsübersicht

```mermaid
erDiagram
    account ||--o{ import_file : "account_id"
    account ||--o{ account_iban : "account_id"
    account ||--o{ bank_transaction : "account_id"
    account |o--o{ bank_transaction : "transfer_account_id"
    account ||--o{ balance_checkpoint : "account_id"
    import_file |o--o{ bank_transaction : "import_file_id"
    import_file ||--o{ transaction_source : "import_file_id"
    bank_transaction ||--o{ transaction_source : "transaction_id"
    bank_transaction ||--o| loan_payment : "transaction_id"
    bank_transaction |o--o{ loan_payment : "interest_transaction_id"
    bank_transaction ||--o{ booking_acknowledgement : "transaction_id"
    bank_transaction |o--o{ booking_acknowledgement : "other_transaction_id"
    import_file |o--o{ booking_acknowledgement : "import_file_id"
    import_file |o--o{ balance_checkpoint : "import_file_id"
    category |o--o{ category : "parent_id"
    category ||--o{ category_rule : "category_id"
    category ||--o{ transaction_category : "category_id"
    category_rule |o--o{ transaction_category : "rule_id"
    bank_transaction ||--o{ transaction_category : "transaction_id"
    bank_transaction ||--o{ document_link : "transaction_id"
    bank_transaction ||--o{ contract_transaction : "transaction_id"
    bank_transaction |o--o{ contract_premium : "transaction_id (SET NULL)"
    contract ||--o{ contract_payee : "akte_key"
    contract ||--o{ contract_premium : "akte_key"
    document ||--o{ document_tag : "sha256 (CASCADE)"
    document ||--o{ document_akte : "sha256 (CASCADE)"
    document ||--o{ document_reference : "sha256 (CASCADE)"
    document ||--o{ document_origin : "sha256 (CASCADE)"
    document ||--o{ document_distinct : "sha256 (CASCADE)"
    account ||--o{ depot_snapshot : "account_id"
    import_file ||--o| depot_snapshot : "import_file_id"
    depot_snapshot ||--o{ depot_position : "snapshot_id (CASCADE)"
    security ||--o{ depot_position : "security_id"
```

Nicht als FK, sondern über stabile Schlüssel (gestrichelt gedacht):
`contract_transaction.akte_key` ~ `contract.akte_key` und
`document_link.document_path` / `document_sha256` ~ `document.path` / `document.sha256`,
`document_akte.akte_key` ~ `contract.akte_key` (kein FK: ein unbekannter Akten-Schlüssel wird gemeldet) und
`document_fts.sha256` ~ `document.sha256` (virtuelle Tabelle, ohne FK), `document.version_of` und
`document_distinct.other_sha256` ~ `document.sha256` (kein FK: das Ziel kann fehlen; ein `version_of` ohne Ziel
meldet `reindex` als Problem `fassung`).
