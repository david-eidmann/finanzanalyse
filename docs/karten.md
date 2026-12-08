# Karten für Personen und Konten

Code: `src/papierkram/cards/`, Kommando `papierkram karten …`. Vorgabe: `docs/architecture.md`.

## Wozu

Stammdaten der Familie und der eigenen Konten **einmal** pflegen und dann direkt verwenden: ein Formular
ausfüllen (Geburtsdatum des Vaters als `TT.MM.JJJJ`, aktuelle IBAN in Vierergruppen, amtlicher Bankname, BIC)
oder in einem Text (Mail, Abschrift) erkennen, welche Person und welches Konto darin vorkommt, und ein PDF-Formular
mit einem Kommando aus den Karten ausfüllen, auf ausdrückliches Wort auch mit Gunnars eigener Unterschrift
(Abschnitte „Formulare“ und „Unterschrift“).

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
daten/karten/unterschriften/<kürzel>/<nr>.png      nur für die Karte mit rolle = ich
daten/karten/unterschriften/<kürzel>/index.toml    Nummer, Stift, Herkunft, Maße, angelegt, unsicher
```

Eine TOML-Datei je Karte; **die Datei ist die Wahrheit**, es gibt keine Datenbanktabelle. Jedes Kommando liest
und prüft alle Karten neu; ein Fehler nennt Datei und Feld, z. B.
`Fehler: …\karten\konten\giro.toml, Feld 'iban': IBAN 'DE00…' ist ungültig (Form oder Prüfsumme)`.
Geschrieben wird atomar (`temp_<name>` und Umbenennen). Kommentare (`# …`) bleiben beim Schreiben erhalten,
wandern aber an den Anfang der Datei.

**Kürzel:** Kleinbuchstaben `a-z`, Ziffern und `_`, höchstens 40 Zeichen; es ist der Dateiname. Umbenennen mit
`papierkram karten umbenennen ALT NEU` (Datei, Kürzel, `inhaber`-Verweise der Kontokarten, Unterschriften-Ordner). Personen und Konten teilen sich die Kürzel: jedes gibt es
nur einmal. Statt des Kürzels nehmen `zeigen` und `setzen` auch die **Rolle** einer Person (`vater`), wenn genau
eine Person sie hat. Eine IBAN (aktuelle oder frühere) darf nur auf einer Karte stehen.

## Felder

Bekannte Felder werden geprüft und vereinheitlicht; **jedes andere Feld** ist ein freies Zusatzfeld: es bleibt
unverändert erhalten und wird angezeigt (auch Tabellen wie `[rente]`).

**Person:** `kuerzel`, `rolle` (ich, ehefrau, vater, mutter, kind, … frei), `anrede`, `titel`, `vorname`,
`weitere_vornamen`, `nachname`, `geburtsname`, `geburtsdatum` (Datum), `geburtsort`, `staatsangehoerigkeit`,
`strasse`, `hausnummer`, `plz`, `ort`, `land` (leer = Deutschland), `telefon`, `mail` (Form geprüft),
`steuer_id` (11 Ziffern), `aliase` (Liste weiterer Schreibweisen fürs Matchen), `notiz`.

**Konto:** `kuerzel`, `bank` (amtlicher Name), `bank_formular` (Kurzform des amtlichen Namens für Formularfelder mit
wenig Platz, z. B. „Spk Erfundenland“), `bank_kurz`, `inhaber` (Liste von Personen-Kürzeln; beim Schreiben
geprüft), `iban` (Prüfsumme mod 97, ohne Leerzeichen gespeichert), `bic` (Form `AAAABBCC[DDD]`), `kontonummer`,
`blz` (8 Ziffern), `art` (`giro`, `sparen`, `depot`, `darlehen`, `kreditkarte`, `verrechnung`, `sonst`), `zweck`, `alte_iban`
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
papierkram karten umbenennen giro_eltern sparkasse_eltern [--dry-run]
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
| abgeleitet, Person | `name` (Vorname Nachname), `name_voll` (Titel, alle Vornamen), `name_komma` (Nachname, Vorname), `strasse_nr` (Straße Nr), `land_kurz` („D“ bei leerem `land` oder Deutschland, sonst `land`), `anschrift_zeile` (Straße Nr, PLZ Ort[, Land]), `anschrift` (drei Zeilen) |
| abgeleitet, Konto | `inhaber_namen` (Namen aus den Personenkarten) |

Mit `--feld` steht nur der Wert auf der Ausgabe (zum Einfügen); ein leeres Feld ist ein Fehler (Exit 1).

### `entfernen`

Ohne `--ja` nur die Vorschau. Eine Person, die noch auf einer Kontokarte als `inhaber` steht, wird nicht
entfernt (auch die Vorschau meldet das). Frühere Stände bleiben in der Cloud-Sicherung.

### `konten-abgleich`

Legt für jedes Konto der Datenbank (`account`, `account_iban`; nur lesend über das Banking-Modul) eine
Kontokarte an oder führt sie nach. Die Karte gehört zum Konto über `db_konto`, sonst über eine IBAN, die beide
kennen. Neue Karten heißen `<bank>_<art>` (z. B. `sparkasse_giro`, `consors_bank_verrechnung`), bei einem zweiten
gleichen Konto mit angehängter Kontonummer.

- **Folgt der Datenbank** (aus den Bankdateien belegt): `iban` (die aktuelle), `alte_iban` (alle anderen IBANs
  des Kontos; von Hand ergänzte bleiben), `kontonummer`, `blz` (aus einer deutschen IBAN), `db_konto`.
  Ausnahme: nennt die Karte eine IBAN, die die Datenbank noch nicht kennt (nach einer Fusion vor der ersten neuen
  Datei), bleibt sie, und die IBANs der Datenbank werden frühere; der Lauf gibt einen Hinweis.
- **Nur gefüllt, wenn leer:** `bank_kurz`, `bic`, `art` (giro→giro, savings→sparen, depot→depot, loan→darlehen,
  credit_card→kreditkarte, Verrechnungskonto→verrechnung, sonstige→sonst), `geschlossen_am`. Weicht die Karte ab,
  bleibt ihr Wert und der Lauf nennt die Abweichung (eine ältere Karte mit `art = "sonst"` für ein Verrechnungskonto
  bleibt gültig; der Hinweis nennt `karten setzen … art=verrechnung`).
- **`gueltig_ab`:** nur gefüllt, wenn leer – mit dem ersten Buchungstag der Dateien, die die aktuelle IBAN nennen
  (`BankingRepository.iban_first_seen`; ohne frühere IBAN ist das nur „frühestens belegt“). Wechselt die IBAN und
  steht noch genau der erste Tag der früheren IBAN darin (von einem früheren Lauf), rückt er auf den der neuen vor;
  jeder andere Wert bleibt.
- **Nie berührt:** `bank` (amtlicher Name), `bank_formular`, `inhaber`, `zweck`, `notiz`, Zusatzfelder.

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

## Formulare

Code: `src/papierkram/cards/forms/`. Ein PDF-Formular (AcroForm) wird aus den Karten ausgefüllt; das Original bleibt
unverändert, das Ergebnis ist eine Kopie. Alle Beispiele mit erfundenen Daten.

```text
papierkram karten formular felder mandat.pdf [--json]
papierkram karten formular fuellen mandat.pdf --nach C:\Users\…\Downloads\mandat_ausgefuellt.pdf ^
    konto=sparkasse_giro Vertrags_Nr=12345678 [versicherungsnehmer=vater] ["Weitere_Angaben={ich.name}"] ^
    [--vorlage generali_sepa_mandat] [--datum 08.12.2026] [--dry-run] [--ersetzen] [--json] ^
    [--unterschrift [--stift kuli|filzstift|alle] [--unterschrift-nr N] [--unterschrift-bei 1,362,176,180,34]]
```

- **`felder`** listet Name, Art (text, ankreuzfeld, optionsfeld, auswahl, signaturfeld …), aktuellen Wert (eine IBAN
  maskiert), Höchstlänge, Zustände der Ankreuzfelder (`/Ja /Off`), Seite und Rechteck (PDF-Punkte, Ursprung unten
  links) und die passende Vorlage.
- **Werte:** Literal oder Platzhalter `{rolle.feld}` bzw. `{rolle.feld:format}` mit den Feldern und Formaten von
  `karten zeigen` (auch abgeleitete: `name_komma`, `strasse_nr`, `land_kurz` …), dazu `{heute}` /
  `{heute:ttmmjjjj}` (das Datum des Formulars, `--datum`). Auf der Kommandozeile darf statt einer Rolle auch ein Kürzel
  oder die Rolle einer Person stehen (`{ich.name}`). `{{` und `}}` sind Klammern als Text. Ein leerer Platzhalter macht
  den ganzen Wert leer (aus `D-{x.plz}` wird nie `D-`).
- **Kandidaten:** Eine Vorlage nennt je Feld mehrere Werte in Vorzugsreihenfolge; der erste, dessen Platzhalter alle
  gefüllt sind und der in die Höchstlänge (`/MaxLen`) passt, gilt (Ausgabe: „statt … zu lang“). Passt keiner, ist das
  ein Fehler mit Feld, Länge und Werten – **nie wird abgeschnitten**. Ohne Wert ist es ein Fehler, außer das Feld ist
  `optional` (es bleibt dann, wie es ist).
- **Ankreuzfelder:** Zustand „an“ ist der eine Zustand außer `/Off` (z. B. `/Ja`); im Aufruf `"Check Box1=ja"` oder
  `=nein`.
- **Vorhandene Werte** bleiben, wenn weder Vorlage noch Aufruf das Feld setzen (`bleibt`); die Ausgabe zeigt je Feld
  `neu`, `geaendert` (alt -> neu), `gleich`, `bleibt`, `ausgelassen` (Rolle offen). IBAN, Kontonummer, BLZ, Steuer-ID
  und Geburtsdatum erscheinen maskiert, auch in `--json`.
- **Anzeige:** pypdf erzeugt die Darstellung der Textfelder und setzt `NeedAppearances` – Betrachter, die die
  Darstellung neu aufbauen, und solche, die das nicht tun, zeigen beide die Werte (geprüft mit pypdfium2, Formulare
  gezeichnet: `tests/cards/test_form_fill.py`).
- **Ziel (`--nach`):** nie das Original, nie unter dem Datenverzeichnis, nie in einer von git verfolgten Stelle des
  Repos (innerhalb des Repos nur, wo `git check-ignore` den Pfad als ignoriert bestätigt) – ausgefüllte Formulare
  enthalten persönliche Daten. Ein vorhandenes Ziel nur mit `--ersetzen`. Erst wird alles geplant und geprüft, dann
  atomar geschrieben: ein Fehler hinterlässt keine halb gefüllte Datei.

### Vorlagen (`regeln/formulare/<name>.toml`, committet)

Eine Datei je Formularart; sie enthält **nur Feldnamen, Platzhalter und Positionen, nie Werte**. Gelesen wird streng
(unbekannter Schlüssel, nicht erklärte Rolle, Feld, das die Kartenart nicht hat, unpassendes Format: Fehler mit Datei
und Eintrag). Eine Vorlage erkennt ihr Formular an den Feldnamen: alle Felder, die sie nennt, muss es geben. Ohne
`--vorlage` gilt die eine passende; passen mehrere, ist `--vorlage` Pflicht; passt keine, füllt nur der Aufruf.

```toml
[vorlage]
titel = "Beispiel-Mandat"
pflicht = ["Vertrags_Nr"]                  # muss der Aufruf setzen: Vertrags_Nr=…

[rollen.konto]
art = "konto"
[rollen.kontoinhaber]
art = "person"
vorgabe = "konto.inhaber"                  # ohne Angabe: der einzige Inhaber des Kontos
[rollen.versicherungsnehmer]
art = "person"
optional = true
nur_wenn_anders_als = "kontoinhaber"       # dieselbe Karte wie kontoinhaber: Rolle gilt als offen

[felder]
Name = "{kontoinhaber.name_komma}"
Bank = ["{konto.bank}", "{konto.bank_formular}", "{konto.bank_kurz}"]
Datum = "{heute:ttmmjjjj}"
Hinweis = { werte = ["{kontoinhaber.notiz}"], optional = true }

[ankreuzen]
"Nur einmalig" = false
"Herr" = { wenn = "kontoinhaber.anrede", ist = ["Herr"] }

[unterschrift]
person = "kontoinhaber"                    # wer unterschreibt; muss die Karte mit rolle = ich sein
seite = 1
x = 362
y = 176
breite = 180
hoehe = 34                                 # Fläche in PDF-Punkten, Ursprung unten links; das Bild bleibt maßstäblich
```

Rollen werden beim Aufruf mit `ROLLE=kuerzel` belegt (auch `ROLLE=ich`). Eine offene Rolle (optional, nicht
angegeben oder gleich einer anderen) lässt ihre Felder und Ankreuzfelder, wie sie sind. Vorhanden:
`generali_sepa_mandat` (SEPA-Lastschriftmandat der Generali, „SEPA1_Mandat 0719 GEDV“).

## Unterschrift

Code: `src/papierkram/cards/signature/`. **Nur für die Personenkarte mit `rolle = ich`** – für jede andere Karte
verweigert das Programm das Ablegen und das Einsetzen (fremde Unterschriften setzt es nie ein). Je Person viele
Varianten mit Nummer und Stift (`kuli`, `filzstift`, `unbekannt`); sie liegen unter `daten/karten/unterschriften/`
und sind damit Teil der verschlüsselten Cloud-Sicherung (Baum `karten`).

```text
papierkram karten unterschrift blatt ich scan.pdf [--seite 2 …] [--drehen 180] [--stift kuli|filzstift] [--dry-run] [--json]
papierkram karten unterschrift setzen ich --bild unterschrift.png [--stift kuli]
papierkram karten unterschrift setzen ich --aus-pdf brief.pdf --seite 1 --bereich 360,170,545,215 [--drehen 0]
papierkram karten unterschrift liste ich [--json]
papierkram karten unterschrift zeigen ich [--nr 3] [--uebersicht C:\Users\…\Downloads\unterschriften.png]
papierkram karten unterschrift stift ich --nr 3 filzstift [--sicher]
papierkram karten unterschrift entfernen ich [--nr 3 …] [--ja]
```

- **Aufbereitung:** Tinte gegen den örtlichen Papierton (grobes Maximum des Graubilds, folgt ungleichem Scanlicht);
  Papier, Grau und blasses Durchscheinen werden durchsichtig, die Striche behalten weiche Kanten und eine einheitliche
  Tintenfarbe; Ränder werden beschnitten. Über einem Formular bleiben Linien und Text darunter sichtbar.
- **`blatt`** zerlegt ein gescanntes Blatt selbsttätig: Tinte vom Papier trennen; Striche, die näher als etwa 7 mm
  beieinander liegen, bilden eine Unterschrift (Abstand zwischen Strichen, nicht Rechteck-Überlappung: ein langer
  Schlussstrich über den Anfang der Nachbarspalte zieht deren Tinte nicht mit); jede Unterschrift behält nur ihre
  eigenen Striche. Ausgelassen und genannt: **blass** (die kräftigste Tinte bleibt grau – Durchscheinen der Rückseite,
  Schatten) und **Punkte** (kleiner als 6 mm). **Unsicher** markiert (nie zufällig gezogen, in der Übersicht rot):
  deutlich größer als die übrigen (vielleicht zwei verschmolzen) oder dicht (unter etwa 11 mm) an einer anderen.
  `--drehen` dreht im Uhrzeigersinn vor dem Zerlegen (ein auf dem Kopf gescanntes Blatt: 180); gespeichert wird
  aufrecht. Der Stift wird aus Strichbreite und Farbe geschätzt (dünn oder blau: kuli; dick und schwarz:
  filzstift), `--stift` übersteuert, `stift --nr N` korrigiert, `--sicher` hebt „unsicher“ auf.
- **Grenzen:** Zwei Unterschriften, deren Striche sich berühren oder näher als 7 mm kommen, werden eine (unsicher nur,
  wenn sie deutlich größer ist); ein Teil einer Unterschrift, der weiter als 7 mm vom Rest steht, wird eine eigene;
  kräftige Tinte, die keine Unterschrift ist (Stempel, Druck, Linien), gilt als Unterschrift; die Stiftschätzung
  braucht die Auflösung (PDF: bekannt; Bild: angegeben, sonst als A4-Blatt angenommen, bei `setzen --bild` ohne
  Angabe „unbekannt“). Daher nach jedem Blatt die Übersicht ansehen.
- **`zeigen --uebersicht`** schreibt einen Kontaktbogen mit Nummern (Ziel wie bei Formularen: nicht im
  Datenverzeichnis, nicht in git-verfolgten Stellen, vorhanden nur mit `--ersetzen`). Ohne `--uebersicht` nur Maße und
  Pfad.
- **Einsetzen:** `karten formular fuellen … --unterschrift` – ohne den Schalter wird nie unterschrieben; die Ausgabe
  sagt `UNTERSCHRIEBEN mit Nr. N (kuli) …` oder `NICHT unterschrieben`. Gewählt wird zufällig eine sichere Variante mit
  Stift `kuli` (`--stift filzstift|alle`, `--unterschrift-nr N` für eine bestimmte; keine passende: Fehler). Die
  Stelle kommt aus `[unterschrift]` der Vorlage oder aus `--unterschrift-bei SEITE,x,y,breite[,hoehe]`; das Bild füllt
  die Breite, außer es würde höher als `hoehe`. Technik: Bild-XObject (RGB) mit Alphakanal als `/SMask`, über eine
  kleine Überlagerungsseite in die Seite gemischt (pypdf `merge_page`) – Transparenz bleibt, nichts wird weiß
  überdeckt. Ohne Formularfelder (gescanntes Formular) kann `fuellen` nur unterschreiben (`--unterschrift-bei`).
- **Agenten unterschreiben nur auf Gunnars ausdrückliche Anweisung je Dokument** (`CLAUDE.md`).
