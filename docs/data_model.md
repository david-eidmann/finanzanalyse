# Datenmodell

Beschreibt jede Tabelle und Spalte der SQLite-Datenbank `daten/finanz.db`. Quelle der Wahrheit ist
das SQL in `src/finanzanalyse/db/migrations/`; Layout und Hintergründe stehen in `docs/architecture.md`.

## Konventionen

- **Geld:** ganze Cent als `INTEGER` (`*_cents`). Negativ = Belastung, positiv = Gutschrift. Jede `*_cents`-Spalte hat `CHECK (typeof(x) = 'integer')` (bei `min`/`max`: Integer oder NULL), weil eine INTEGER-Spalte in SQLite sonst `12.5` oder `'abc'` unverändert speichern würde.
- **Daten:** ISO-Text `YYYY-MM-DD`, per `CHECK (date(x) IS x)` erzwungen (`IS` statt `=`, weil `date()` bei Unsinn NULL liefert und ein NULL-CHECK sonst durchginge).
- **Zeitstempel:** ISO-Text in UTC, `YYYY-MM-DDTHH:MM:SSZ` (Default `strftime(...,'now')`).
- **Booleans:** `INTEGER` 0/1 mit `CHECK (x IN (0, 1))`.
- **Pflicht:** "ja" = `NOT NULL` (ggf. mit Default), "nein" = darf `NULL` sein.

### Migrationen

Schemaänderungen nur über `src/finanzanalyse/db/migrations/NNNN_name.sql`. Nummernbereiche:

| Bereich | Modul |
|---|---|
| 0001-0099 | Fundament (Kerntabellen) |
| 0100 | banking |
| 0200 | documents |
| 0300 | analysis |
| 0400 | contracts |
| 0500 | depot |
| 0600 | mail |
| 0700 | automation |

Die Tabelle `schema_migration` (`filename`, `applied_at`, `checksum`) führt der MigrationRunner selbst
(sie steht nicht in `0001`). `applied_at` ist UTC im Format `YYYY-MM-DDTHH:MM:SSZ`. Die Prüfsumme wird über den
Text ohne BOM und mit LF-Zeilenenden gebildet (ein CRLF-Checkout ändert sie nicht; `.gitattributes` setzt `*.sql` auf LF).
Bereits angewandte Dateien werden nie geändert; Korrekturen kommen als neue Datei.

## Wahrheitstabellen und Index-Tabellen

| Art | Tabellen | Eigenschaft |
|---|---|---|
| Wahrheitstabellen | `account`, `import_file`, `bank_transaction`, `balance_checkpoint`, `category`, `category_rule`, `transaction_category`, `document_link`, `contract_transaction` | Hier steht die Information zuerst; Verlust ist nur über das Backup behebbar. |
| Index-Tabellen | `contract`, `contract_payee`, `contract_premium`, `document` | Spiegel von `akten/` (Ordnerbaum plus `akte.toml`). Jederzeit leerbar; `finanz akten sync` baut sie neu auf. |

Damit eine Neuaufbau der Index-Tabellen nichts zerstört, verweist **keine Wahrheitstabelle per Fremdschlüssel
oder Zeilen-`id` auf eine Index-Zeile**. Die Verknüpfungen `document_link` und `contract_transaction`
nutzen stabile Schlüssel: `akte_key` (`<bereich>/<akte>`, kommt aus dem Pfad) beziehungsweise
Dokumentpfad plus SHA-256 (wird ein Dokument umbenannt, hängt der Sync den Link über den Hash wieder an).
Würden sie per FK auf `contract`/`document` zeigen, löschte `ON DELETE CASCADE` beim Leeren der Index-Tabellen
die manuellen Verknüpfungen mit.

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
| opened_on | TEXT | nein | Eröffnungsdatum. |
| closed_on | TEXT | nein | Auflösungsdatum. |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (iban)`, `UNIQUE (storage_key)`, `UNIQUE (bank, account_number)`.
- `CHECK`: IBAN ist groß geschrieben und ohne Leerzeichen; Datumsfelder ISO.
- `storage_key` ist die Brücke zum Dateisystem: Importer legen Rohdateien unter `bank/<bank>/<konto>/` ab.

### import_file

Eine importierte Rohdatei (CSV-Export oder PDF-Auszug); Grundlage der Idempotenz auf Dateiebene.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| sha256 | TEXT | ja | Hash des Dateiinhalts, 64 Zeichen. |
| account_id | INTEGER FK | ja | Konto, zu dem die Datei gehört (`account.id`). |
| format | TEXT | ja | Importer-Kennung, z. B. `beispiel_csv18`. |
| original_name | TEXT | ja | Dateiname wie geliefert. |
| stored_path | TEXT | ja | Ablageort, relativ zum Datenverzeichnis, mit `/`, unter `bank/<bank>/<konto>/`. |
| size_bytes | INTEGER | ja | Dateigröße, >= 0. |
| period_start | TEXT | nein | Erster Tag des abgedeckten Zeitraums. |
| period_end | TEXT | nein | Letzter Tag des Zeitraums. |
| row_count | INTEGER | ja | Gefundene Buchungen in der Datei, >= 0. |
| inserted_count | INTEGER | ja | Davon neu eingefügt (Default 0). |
| skipped_pending | INTEGER | ja | Übersprungene vorgemerkte Umsätze (Default 0). |
| exported_at | TEXT | nein | Exportzeitpunkt laut Datei, falls angegeben. |
| imported_at | TEXT | ja | Importzeitpunkt (UTC). |

- `UNIQUE (sha256)`, `UNIQUE (stored_path)`: dieselbe Datei wird nie zweimal importiert.
- `CHECK`: `period_start <= period_end`, wenn beide gesetzt.
- Index `ix_import_file_account (account_id, period_start)`: Zeitraumabdeckung und Lücken je Konto.

### bank_transaction

Eine gebuchte Kontobewegung. Vorgemerkte Umsätze werden nicht gespeichert.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| account_id | INTEGER FK | ja | Konto (`account.id`). |
| booking_date | TEXT | ja | Buchungstag. |
| value_date | TEXT | nein | Valuta. |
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
| source | TEXT | ja | `csv`, `pdf` oder `manual`. |
| import_file_id | INTEGER FK | nein | Datei, die die Buchung zuerst lieferte (`import_file.id`). |
| source_line | INTEGER | nein | Zeilen-/Blocknummer in dieser Datei. |
| dedup_key | TEXT | ja | Hash-Schlüssel, siehe `architecture.md` "Dedup". |
| raw | TEXT | ja | Originalzeile beziehungsweise Auszugsblock. |
| transfer_account_id | INTEGER FK | nein | Gesetzt, wenn die Gegenpartei ein eigenes Konto ist (`account.id`). |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (account_id, dedup_key)`: macht jeden Import idempotent; eingefügt wird nur, was die Datei mehr enthält als die DB.
- `dedup_key` darf nicht leer sein (`CHECK (dedup_key <> '')`); `amount_cents` ist typeof-geprüft (nur Integer).
- `CHECK`: `source = 'manual'` oder `import_file_id` gesetzt; `transfer_account_id <> account_id`.
- Umbuchungen zwischen eigenen Konten (z. B. Giro -> Darlehen) tragen `transfer_account_id` und
  sollten in Auswertungen nicht als Ausgabe zählen.
- Indizes: `(account_id, booking_date)`, `(booking_date)`, `(import_file_id)`; partiell
  `(counterparty_iban) WHERE counterparty_iban IS NOT NULL` und
  `(creditor_id, mandate_reference) WHERE creditor_id IS NOT NULL` (Vertragszuordnung, wiederkehrende Zahlungen).
- Fremdschlüssel ohne `ON DELETE`: Konten und Importdateien lassen sich nicht löschen, solange Buchungen daran hängen.

### balance_checkpoint

Bekannter Kontostand am Ende eines Tages, Grundlage des Saldenabgleichs.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| account_id | INTEGER FK | ja | Konto (`account.id`). |
| balance_date | TEXT | ja | Tag; der Saldo gilt am Ende dieses Tages. |
| balance_cents | INTEGER | ja | Kontostand in Cent. |
| source | TEXT | ja | `pdf`, `csv` oder `manual`. |
| import_file_id | INTEGER FK | nein | Quelldatei (`import_file.id`); `NULL` genau bei `source = 'manual'`. |
| statement_ref | TEXT | nein | z. B. `Auszug 7/2020`. |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (account_id, balance_date, import_file_id)`: ein Saldo je Datei und Tag. Mehrere Dateien dürfen für denselben Tag einen Saldo nennen (Schlusssaldo von Auszug n = Anfangssaldo von Auszug n+1; zwei Exporte desselben Tages); alle bleiben erhalten, abweichende Werte sind ein Befund des Saldenabgleichs, kein Constraint-Verstoß.
- `CHECK ((source = 'manual') = (import_file_id IS NULL))`.
- Partieller Unique-Index `ux_balance_checkpoint_manual (account_id, balance_date) WHERE import_file_id IS NULL`: ein manueller Saldo je Konto und Tag. Index `ix_balance_checkpoint_import_file (import_file_id)`.
- Saldenabgleich: Summe der Buchungen zwischen zwei Checkpoints muss der Saldodifferenz entsprechen.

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

Zuordnung Buchung -> Kategorie, höchstens eine je Buchung.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| transaction_id | INTEGER PK/FK | ja | Buchung (`bank_transaction.id`). |
| category_id | INTEGER FK | ja | Kategorie (`category.id`). |
| rule_id | INTEGER FK | nein | Auslösende Regel (`category_rule.id`). |
| assigned_by | TEXT | ja | `rule` oder `manual`. |
| assigned_at | TEXT | ja | Zeitpunkt der Zuordnung (UTC). |

- `CHECK ((assigned_by = 'rule') = (rule_id IS NOT NULL))`: Regelzuordnung hat eine Regel, manuelle keine.
- `ON DELETE CASCADE` auf Buchung und Regel: wird eine Regel gelöscht, fallen ihre Zuordnungen weg und werden beim nächsten Lauf neu bewertet; manuelle Zuordnungen bleiben.
- Index `(category_id)` für Summen je Kategorie.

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

- `CHECK`: `akte_key` beginnt mit `area || '/'` und hat dahinter einen Akten-Namen.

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
| document_path | TEXT | nein | Beleg bei `akte` (Pfad des Dokuments). |
| transaction_id | INTEGER FK | nein | Beleg bei `buchung` (`bank_transaction.id`). |
| note | TEXT | nein | Freitext. |

- `UNIQUE (akte_key, valid_from, source)`; `CHECK`: `valid_from <= valid_to`.
- `ON DELETE CASCADE ON UPDATE CASCADE` auf `akte_key`; `ON DELETE SET NULL` auf `transaction_id`.
- Der Vergleich `akte` gegen `buchung` deckt Beitragserhöhungen und Abweichungen zu den Unterlagen auf.

### document

Index der Dateien in `akten/`; Datum, Art und Titel stammen aus dem Dateinamen `JJJJ-MM-TT_<art>_<kurztitel>.pdf`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| path | TEXT PK | ja | Pfad relativ zum Repo, mit `/`. |
| sha256 | TEXT | ja | Hash des Inhalts, 64 Zeichen. |
| akte_key | TEXT FK | nein | Akte (`contract.akte_key`); `NULL` bei fehlender Akte. |
| document_date | TEXT | nein | Dokumentdatum. |
| kind | TEXT | ja | `police`, `rechnung`, `angebot`, `antrag`, ... |
| title | TEXT | ja | Kurztitel. |
| size_bytes | INTEGER | ja | Dateigröße, >= 0. |
| indexed_at | TEXT | ja | Zeitpunkt der Indizierung (UTC). |

- `ON DELETE SET NULL ON UPDATE CASCADE` auf `akte_key`. Indizes `(sha256)`, `(akte_key, document_date)`.

## Verknüpfungen (überleben einen Index-Neuaufbau)

### document_link

Dokument <-> Buchung, z. B. Rechnung zur Abbuchung. Bewusst ohne FK auf `document`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| document_path | TEXT | ja | Wie `document.path`. |
| document_sha256 | TEXT | ja | Hash des Dokuments; stellt den Link nach Umbenennung wieder her. |
| transaction_id | INTEGER FK | ja | Buchung (`bank_transaction.id`). |
| linked_by | TEXT | ja | `manual` oder `auto`. |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (document_path, transaction_id)`; `ON DELETE CASCADE` auf die Buchung. Indizes `(transaction_id)`, `(document_sha256)`.

### contract_transaction

Akte <-> Buchung (welche Buchung gehört zu welchem Vertrag). Bewusst ohne FK auf `contract`.

| Spalte | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| id | INTEGER PK | ja | Technischer Schlüssel. |
| akte_key | TEXT | ja | Wie `contract.akte_key`. |
| transaction_id | INTEGER FK | ja | Buchung (`bank_transaction.id`). |
| linked_by | TEXT | ja | `manual` oder `auto` (über `contract_payee`). |
| note | TEXT | nein | Freitext. |
| created_at | TEXT | ja | Anlagezeitpunkt (UTC). |

- `UNIQUE (akte_key, transaction_id)`; `ON DELETE CASCADE` auf die Buchung. Index `(transaction_id)`.
- Ein `akte_key` ohne passende Akte ist erlaubt (verwaist), wenn die Akte entfernt oder umbenannt wurde; der Sync sollte das melden.

## Beziehungsübersicht

```mermaid
erDiagram
    account ||--o{ import_file : "account_id"
    account ||--o{ bank_transaction : "account_id"
    account |o--o{ bank_transaction : "transfer_account_id"
    account ||--o{ balance_checkpoint : "account_id"
    import_file |o--o{ bank_transaction : "import_file_id"
    import_file |o--o{ balance_checkpoint : "import_file_id"
    category |o--o{ category : "parent_id"
    category ||--o{ category_rule : "category_id"
    category ||--o{ transaction_category : "category_id"
    category_rule |o--o{ transaction_category : "rule_id"
    bank_transaction ||--o| transaction_category : "transaction_id"
    bank_transaction ||--o{ document_link : "transaction_id"
    bank_transaction ||--o{ contract_transaction : "transaction_id"
    bank_transaction |o--o{ contract_premium : "transaction_id (SET NULL)"
    contract ||--o{ contract_payee : "akte_key"
    contract ||--o{ contract_premium : "akte_key"
    contract |o--o{ document : "akte_key (SET NULL)"
```

Nicht als FK, sondern über stabile Schlüssel (gestrichelt gedacht):
`contract_transaction.akte_key` ~ `contract.akte_key` und
`document_link.document_path` / `document_sha256` ~ `document.path` / `document.sha256`.
