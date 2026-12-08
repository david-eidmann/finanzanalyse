# Karten für Personen und Konten

Code: `src/papierkram/cards/`, Kommando `papierkram karten …`. Vorgabe: `docs/architecture.md`.

## Wozu

Stammdaten der Familie und der eigenen Konten **einmal** pflegen und dann direkt verwenden: ein Formular
ausfüllen (Geburtsdatum des Vaters als `TT.MM.JJJJ`, aktuelle IBAN in Vierergruppen, amtlicher Bankname, BIC)
oder in einem Text (Mail, Abschrift) erkennen, welche Person und welches Konto darin vorkommt. Formulare
automatisch ausfüllen gehört nicht dazu (geplant als Phase 2).

## Datenschutz

- Die Karten liegen nur in `daten/karten/` (gitignored), **nie in git** – IBANs, Geburtsdaten, Steuer-IDs.
- Sie gehen nie an die API; kein Kommando ruft das Netz.
- Gesichert werden sie verschlüsselt mit der Cloud-Sicherung (gespiegelter Baum `karten`, `docs/backup.md`);
  `papierkram backup restore --source cloud --karten` holt fehlende Karten zurück.
- Agenten ändern Karten nur über `papierkram karten`; Gunnar darf die Dateien im Editor ändern.

## Ablage

```
daten/karten/personen/<kürzel>.toml
daten/karten/konten/<kürzel>.toml
```

Eine TOML-Datei je Karte; **die Datei ist die Wahrheit**, es gibt keine Datenbanktabelle. Jedes Kommando liest
und prüft alle Karten neu; ein Fehler nennt Datei und Feld, z. B.
`Fehler: …\karten\konten\giro.toml, Feld 'iban': IBAN 'DE00…' ist ungültig (Form oder Prüfsumme)`.
Geschrieben wird atomar (`temp_<name>` und Umbenennen). Kommentare (`# …`) bleiben beim Schreiben erhalten,
wandern aber an den Anfang der Datei.

**Kürzel:** Kleinbuchstaben `a-z`, Ziffern und `_`, höchstens 40 Zeichen; es ist der Dateiname und lässt sich
nicht umbenennen (neue Karte anlegen, alte entfernen). Personen und Konten teilen sich die Kürzel: jedes gibt es
nur einmal. Statt des Kürzels nehmen `zeigen` und `setzen` auch die **Rolle** einer Person (`vater`), wenn genau
eine Person sie hat. Eine IBAN (aktuelle oder frühere) darf nur auf einer Karte stehen.

## Felder

Bekannte Felder werden geprüft und vereinheitlicht; **jedes andere Feld** ist ein freies Zusatzfeld: es bleibt
unverändert erhalten und wird angezeigt (auch Tabellen wie `[rente]`).

**Person:** `kuerzel`, `rolle` (ich, ehefrau, vater, mutter, kind, … frei), `anrede`, `titel`, `vorname`,
`weitere_vornamen`, `nachname`, `geburtsname`, `geburtsdatum` (Datum), `geburtsort`, `staatsangehoerigkeit`,
`strasse`, `hausnummer`, `plz`, `ort`, `land` (leer = Deutschland), `telefon`, `mail` (Form geprüft),
`steuer_id` (11 Ziffern), `aliase` (Liste weiterer Schreibweisen fürs Matchen), `notiz`.

**Konto:** `kuerzel`, `bank` (amtlicher Name), `bank_kurz`, `inhaber` (Liste von Personen-Kürzeln; beim Schreiben
geprüft), `iban` (Prüfsumme mod 97, ohne Leerzeichen gespeichert), `bic` (Form `AAAABBCC[DDD]`), `kontonummer`,
`blz` (8 Ziffern), `art` (`giro`, `sparen`, `depot`, `darlehen`, `kreditkarte`, `sonst`), `zweck`, `alte_iban`
(Liste, z. B. nach einer Fusion; die aktuelle IBAN wird dort nie geführt), `gueltig_ab`, `geschlossen_am`,
`db_konto` (Verweis auf `account.storage_key` der Datenbank, z. B. `sparkasse/4711`), `notiz`.

Daten werden als `JJJJ-MM-TT` oder `TT.MM.JJJJ` angenommen und als TOML-Datum gespeichert.

## Kommandos

Alle Beispiele mit erfundenen Daten.

```text
papierkram karten neu person vater vorname=Hans nachname=Muster rolle=vater geburtsdatum=01.03.1950 "aliase=H. Muster,Hansi"
papierkram karten neu konto giro_eltern "bank=Sparkasse Erfundenland" iban=DE14123456780000004711 inhaber=vater,mutter
papierkram karten setzen vater mail=hans@example.org notiz=
papierkram karten liste [--art person|konto] [--json]
papierkram karten zeigen vater [--json]
papierkram karten zeigen vater --feld geburtsdatum --format tt.mm.jjjj        -> 01.03.1950
papierkram karten zeigen giro_eltern --feld iban --format gruppen             -> DE14 1234 5678 0000 0047 11
papierkram karten zeigen giro_eltern --feld inhaber_namen                     -> Hans Muster, Erika Muster
papierkram karten entfernen giro_eltern [--ja]
papierkram karten konten-abgleich [--dry-run] [--json]
papierkram karten suche "Sehr geehrter Herr Muster, Ihre IBAN DE14 1234 …" [--json]
papierkram karten suche --datei daten\inbox\mail\123\mail.txt
```

### `neu` und `setzen`: Syntax `feld=wert`

- Ein leerer Wert (`notiz=`) löscht das Feld (bei `neu`: lässt es weg).
- **Listenfelder** (`aliase`, `inhaber`, `alte_iban`): Einträge mit Komma getrennt (`inhaber=vater,mutter`);
  dasselbe Listenfeld mehrfach angegeben sammelt weitere Einträge (`aliase=H. Muster aliase=Hansi`). Die
  angegebenen Einträge **ersetzen** die bisherige Liste. Doppelte Einträge fallen weg.
- Ein Textfeld zweimal ist ein Fehler. Das Kürzel lässt sich nicht setzen.
- Unbekannte Feldnamen (`a-z`, `0-9`, `_`) werden Zusatzfelder (Text).

### `zeigen`: Formularschreibweisen

| Feld | `--format` |
|---|---|
| Datum (`geburtsdatum`, `gueltig_ab`, `geschlossen_am`) | `iso` (Standard), `tt.mm.jjjj`, `ttmmjjjj` |
| IBAN (`iban`, jede von `alte_iban`) | `kompakt` (Standard), `gruppen`, `maskiert` (`DE14 **** **** **** **47 11`) |
| abgeleitet, Person | `name` (Vorname Nachname), `name_voll` (Titel, alle Vornamen), `name_komma` (Nachname, Vorname), `anschrift_zeile` (Straße Nr, PLZ Ort[, Land]), `anschrift` (drei Zeilen) |
| abgeleitet, Konto | `inhaber_namen` (Namen aus den Personenkarten) |

Mit `--feld` steht nur der Wert auf der Ausgabe (zum Einfügen); ein leeres Feld ist ein Fehler (Exit 1).

### `entfernen`

Ohne `--ja` nur die Vorschau. Eine Person, die noch auf einer Kontokarte als `inhaber` steht, wird nicht
entfernt (auch die Vorschau meldet das). Frühere Stände bleiben in der Cloud-Sicherung.

### `konten-abgleich`

Legt für jedes Konto der Datenbank (`account`, `account_iban`; nur lesend über das Banking-Modul) eine
Kontokarte an oder führt sie nach. Die Karte gehört zum Konto über `db_konto`, sonst über eine IBAN, die beide
kennen. Neue Karten heißen `<bank>_<art>` (z. B. `sparkasse_giro`), bei einem zweiten gleichen Konto mit
angehängter Kontonummer.

- **Folgt der Datenbank** (aus den Bankdateien belegt): `iban` (die aktuelle), `alte_iban` (alle anderen IBANs
  des Kontos; von Hand ergänzte bleiben), `kontonummer`, `blz` (aus einer deutschen IBAN), `db_konto`.
  Ausnahme: nennt die Karte eine IBAN, die die Datenbank noch nicht kennt (nach einer Fusion vor der ersten neuen
  Datei), bleibt sie, und die IBANs der Datenbank werden frühere; der Lauf gibt einen Hinweis.
- **Nur gefüllt, wenn leer:** `bank_kurz`, `bic`, `art` (giro→giro, savings→sparen, depot→depot, loan→darlehen,
  credit_card→kreditkarte, Verrechnungskonto und sonstige→sonst), `geschlossen_am`. Weicht die Karte ab, bleibt
  ihr Wert und der Lauf nennt die Abweichung.
- **Nie berührt:** `bank` (amtlicher Name), `inhaber`, `zweck`, `notiz`, `gueltig_ab`, Zusatzfelder.

Ausgabe je Konto `neu` / `geaendert` / `unveraendert` mit den geänderten Feldern; Karten, deren `db_konto` es in
der Datenbank nicht gibt, werden genannt. Alle Karten werden zusammen geprüft, bevor die erste geschrieben wird.

### `suche`: Matchen

Text als Argumente und/oder `--datei` (UTF-8). Je Karte ein Treffer mit dem stärksten Grund:

| Stärke | Grund |
|---|---|
| stark | Vorname und Nachname in beiden Reihenfolgen (auch mit weiteren Vornamen, „Muster, Hans Peter“), Vorname mit Geburtsname, ein Alias |
| stark | aktuelle oder alte IBAN irgendwo im Text (Leerzeichen und Groß-/Kleinschreibung egal), Kontonummer zusammen mit BLZ (auch aus einer deutschen IBAN der Karte abgeleitet) |
| schwach | nur der Vorname; nur die Kontonummer (ab 5 Ziffern) |

Namen werden als ganze Wörter verglichen, ohne Groß-/Kleinschreibung und mit Umlaut-Umschrift (`Müller` =
`Mueller`, `ß` = `ss`); Bindestriche trennen Wörter. **Namensgleichheit:** passen dieselben Wörter auf mehrere
Karten (zwei Personen gleichen Namens), erscheinen beide, als `mehrdeutig` markiert. Andere Module nutzen
`CardSearch(CardStore.of(data_dir).all()).find(text)` und erhalten `CardMatch` (Karte, Grund, Stärke, Fund,
mehrdeutig).
