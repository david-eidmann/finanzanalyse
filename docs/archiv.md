# Dokumentenarchiv (`daten/dokumente/`)

Gunnar führt keine Ablage. Das Archiv ist der eine Ort für seine Papiere: Versicherung, KfW,
Grundsteuer, Rechnungen, Abwasserbescheide, Behördenbriefe, Vereinspost, Unterlagen der Gärtnerei und
von CORAmaps. Er legt Dateien in einen Eingangsordner; jede wird **einmal** von der Claude-API
vollständig abgeschrieben, bekommt Titel, Absender, Schlagwörter und eine Zusammenfassung und wird
daraufhin beurteilt: Ist sie wichtig, muss Gunnar etwas tun, bis wann? Die Abschrift liegt als Textdatei
neben dem Original und ist durchsuchbar. Gesucht und gelesen wird später in der Abschrift, das Original
bleibt unverändert daneben. Das gilt für PDF, Bilder und `.txt`; Office-Dateien, Tabellen, Webseiten und
einige andere Typen liest ein Programm lokal, die API füllt dann nur den Kopf (Abschnitt „Andere Dateitypen“).
Code: `src/papierkram/documents/` (`archive/`, `intake/`, `transcription/`, `filetypes/`, `localtext/`,
`mailsource/`, `versions/`, `notfiled/`, `removal/`, `scan/`, `commands/`); gescannte Stapel: `docs/scan.md`; die Verbindung zu den Akten steht in `docs/akten.md`.

## Grundsätze

- **Dokumente liegen nicht in git.** Der ganze Bestand liegt unter `daten/dokumente/` (gitignored) und geht
  nur verschlüsselt in die Cloud (`docs/backup.md`). Committet werden Code, Doku, `regeln/tags.toml` und
  die Akten (`akte.toml`, Notizen), keine Dokumente.
- **Dateien sind die Wahrheit, die Datenbank ist ein neu aufbaubarer Index.** Original und Begleitdatei
  (Kopf plus Abschrift) enthalten alles über ein Dokument, auch Schlagwörter und Aktenzuordnung. Die
  Tabellen `document*` in `finanz.db` sind ein Spiegel davon (`papierkram dokumente reindex` baut sie neu auf).
  Ausnahmen, die nur in der DB stehen und jeden Neuaufbau überleben: `document_link` (Dokument <-> Buchung,
  Gunnars Entscheidungen) sowie `document_not_filed` und `document_paid_failure` (was nicht im Archiv liegt,
  siehe „Nicht aufgenommen“).
- **Die Cloud bekommt nur verschlüsselte Dateien** (age, wie bei den Bankdateien). Lokal ist nichts
  verschlüsselt; das ist Sache der Festplattenverschlüsselung (BitLocker).
- **Nichts wird still verändert oder verworfen.** Originale werden nie überschrieben und nie nebenbei gelöscht
  (die einzige Ausnahme ist Gunnars ausdrückliches `papierkram dokumente entfernen --ja` mit Grund, siehe „Entfernen“); was
  nicht abgelegt werden kann, bleibt mit benanntem Grund liegen. Jede Quelle, die ein Lauf prüfte und nicht
  ablegte, steht danach auf der Liste „nicht aufgenommen“; die wenigen Ausnahmen, die nur gezählt werden oder ohne Zeile
  bleiben, nennt der Abschnitt „Nicht aufgenommen“ einzeln.

## Ablage und Namen

```
inbox/                            schneller Eingang für alles (Repo-Ordner, gitignored): `papierkram eingang`
inbox/lokal/                      darin Vertrauliches (jede Tiefe): nie an die API
daten/inbox/dokumente/            Eingang: Dateien hierhin, die API darf sie lesen
daten/inbox/dokumente/lokal/      Eingang für Vertrauliches: nie an die API
daten/inbox/mail/_archivlauf/     Zwischenablagen von `dokumente mails` (je Lauf ein Ordner, danach weg)
daten/inbox/_entpackt/            entpackte ZIP-Archive eines Laufs (je Lauf ein Ordner, danach weg)
daten/scan/                       Scan-Stapel: Rohstapel, Seitenspeicher, Plan, Prüfseite (`docs/scan.md`)
daten/archivlauf.lock             Laufsperre eines schreibenden Archivlaufs (nur während des Laufs)
daten/dokumente/<jahr>/           das Archiv
  2026-11-14_beispielwerke-jahresabrechnung-strom_a3f9c2e1.pdf   Original, byte-identisch
  2026-11-14_beispielwerke-jahresabrechnung-strom_a3f9c2e1.md    Begleitdatei: Kopf und Abschrift
daten/dokumente/entfernt.toml     Vermerk der entfernten Dokumente (`dokumente entfernen`, siehe „Entfernen“)
daten/dokumente/ausgeschlossen.toml  Vermerk der ausgeschlossenen Quellen (`dokumente ausschliessen`, siehe „Ausschließen“)
regeln/tags.toml                  Schlagwort-Katalog (committet)
regeln/archivquellen.toml         Quellen-Regeln: Bankordner, Ausschlüsse, Mail-Absender (committet)
```

- Name: `<datum>_<kurzname>_<hash8>.<endung>`. `datum` ist das Dokumentdatum, ist es unbekannt, der Tag des
  Eingangs; `<jahr>` ist das Jahr dieses Datums. `kurzname` bildet `TitleSlug` aus Absender und Titel
  (`a-z`, `0-9`, `-`, höchstens 60 Zeichen). `hash8` sind die ersten 8 Hex-Zeichen des SHA-256 des
  Originals. Die Endung steht klein.
- **Der Name wird beim Eingang einmal vergeben und nie geändert.** Ein später korrigiertes `datum` im Kopf
  verschiebt die Datei nicht; so bleiben Pfade, Verknüpfungen und das Backup-Verzeichnis stabil. Der Kopf
  gilt, nicht der Name.
- Zulässige Originale: jeder Typ, den die Typentabelle als Dokument führt (PDF, JPG/PNG, `.txt` und die lokal
  gelesenen Typen, Abschnitt „Andere Dateitypen“); das Original bleibt immer unverändert. Eine Endung `.md` ist
  verboten (die Begleitdatei hieße genauso).
- Pfad im Index und in Verknüpfungen: relativ zum Datenverzeichnis, mit `/` (`dokumente/2026/<datei>`).
- Ignoriert im Archiv: `temp_*` (Zwischendateien des atomaren Schreibens), Punktdateien, `desktop.ini`,
  `Thumbs.db`.
- Ein eigener Unterordner des Eingangs statt `daten/inbox/` selbst: `papierkram import --inbox` nimmt nur
  Dateien direkt in `daten/inbox/`, `papierkram mail extract` schreibt nach `daten/inbox/mail/<ID>/`. Der
  gemeinsame Eingang ist `inbox/` im Repo-Ordner, den nur `papierkram eingang` liest: Er prüft jede Datei zuerst auf
  Bankdaten (Abschnitt „Der Eingang für alles“), sodass ein Kontoauszug nie bei der API landet.
  Den Eingang `inbox/dokumente/` legt der erste `intake`-Lauf ohne Pfade an (`papierkram init` nicht), `inbox/lokal/`
  und `daten/inbox/dokumente/lokal/` ein echter `eingang`-Lauf.

## Begleitdatei (`<name>.md`)

UTF-8, LF. Erste Zeile `+++`, der TOML-Kopf, eine Zeile `+++`, eine Leerzeile, dann die Abschrift als
Markdown. Beispiel (erfundene Angaben):

```toml
+++
id = "a3f9c2e1…64 Hex-Zeichen…"
original = "Scan_0012.pdf"
eingang = 2026-11-29
datum = 2026-11-14
absender = "Beispielwerke GmbH"
titel = "Jahresabrechnung Strom 2026"
zusammenfassung = "Abrechnung für 2026 mit Nachzahlung. Neuer Abschlag ab Januar."
tags = ["rechnung", "ausstehend", "haus"]
akten = ["haus/beispiel_strom"]
betrag_cent = 12345
faellig = 2026-12-01
frist = 2026-12-15
frist_text = "Widerspruch bis 15.12.2026"
handlungsbedarf = "Abschlag prüfen"
wichtigkeit = 7
kategorie = "wohnen"
unterkategorie = "versorgung"
seiten = 3
textabdruck = "9c1e…64 Hex-Zeichen…"

[[referenzen]]
art = "Kundennummer"
wert = "K-000123"

[[herkunft]]
art = "eingang"
pfad = "Scan_0012.pdf"
geaendert = 2026-11-29T08:15:00

[transkription]
quelle = "api"
modell = "claude-sonnet-5-5"
prompt_version = 3
datum = 2026-11-29
input_tokens = 1234
output_tokens = 2345

[transkription.stand]
titel = "1a2b3c4d5e6f"

[einstufung]
quelle = "api"
modell = "claude-haiku-5-5"
datum = 2026-12-02
kosten_usd = "0.000412"

[einstufung.stand]
wichtigkeit = "4d5e6f1a2b3c"
kategorie = "7a8b9c0d1e2f"
unterkategorie = "3c4d5e6f7a8b"
+++

<!-- Seite 1 -->
Beispielwerke GmbH …
```

| Schlüssel | Bedeutung |
|---|---|
| `id` | Pflicht. Vollständiger SHA-256 des Originals (64 Hex-Zeichen, klein): Identität und Dublettenerkennung. |
| `original` | Pflicht. Dateiname, wie geliefert (`akte.toml` kann ihn als `quelle` nennen). |
| `eingang` | Pflicht. Tag des Eingangs (TOML-Datum). |
| `datum` | Dokumentdatum; fehlt der Schlüssel, ist es unbekannt. |
| `absender`, `titel`, `zusammenfassung` | Pflicht (Text, `""` wenn unbekannt). Die Zusammenfassung hat 2 bis 3 Sätze und ist vom Volltext getrennt. |
| `tags` | Pflicht. Schlagwörter in der Anzeigeform (siehe unten). |
| `akten` | Pflicht. Akten dieses Dokuments als `<bereich>/<akte>`; nie vom Modell vergeben, nur von Voreinstellungen, Vertragsnummer-Erkennung und `dokumente akte`. |
| `bereich`, `bereich_text` | Nur bei einem Scan-Stapel: Kürzel und Text des Trennzettels, der den Haufen benennt („V1“, „Vogler Ordner“; `docs/scan.md`). Setzen oder ändern: `dokumente bereich`. |
| `bereich_offen` | Nur wenn `true`: der Trennzettel ist noch nicht gescannt; nie zugleich mit `bereich` oder `bereich_text` (Fehler). Ein späterer `scan lauf` trägt den Bereich nach. |
| `betrag_cent` | Betrag des Papiers in Cent (ohne Schlüssel: keiner). |
| `faellig` | Datum, an dem eine Zahlung fällig ist. |
| `frist` | Datum, bis zu dem Gunnar etwas tun muss. |
| `frist_text` | Pflicht (Text). Worin die Frist besteht, z. B. „Widerspruch bis 15.12.2026“. |
| `handlungsbedarf` | Pflicht (Text). Was Gunnar tun muss, `""` = nichts. |
| `wichtigkeit` | Wichtigkeit 1 bis 10 (ganze Zahl; Maßstab: `[wichtigkeit] regel` in `regeln/einstufung.toml`, Abschnitt „Einstufung“); fehlt, solange das Papier nicht eingestuft ist. |
| `kategorie`, `unterkategorie` | Schlüssel aus dem Katalog `regeln/einstufung.toml` (a-z, 0-9, `_`); jedes Papier hat genau ein Paar, eine Unterkategorie nur zusammen mit der Kategorie. Der Leser prüft nur die Form; ob das Paar im Katalog steht, prüfen `dokumente einstufung` und die Filter. |
| `seiten` | Seitenzahl (lokal gezählt); fehlt bei unbekannter Zahl. |
| `scan_hinweis` | Nur bei einem Scan-Stapel: Text zu fehlenden Seiten, unsicherer Gruppierung oder widersprüchlichen Lesungen. |
| `nur_lokal` | Nur wenn `true`: diese Datei darf nie an die API (siehe „Der API-Schlüssel“). |
| `textabdruck` | Fingerabdruck der lokalen Textebene des Originals (SHA-256, 64 Hex-Zeichen): Text ohne Seitenmarken, NFKC, kleingeschrieben, ohne jeden Leerraum. Fehlt bei weniger als 200 Zeichen Text (ein Scan ohne Textebene), das beweist keine Gleichheit. Gehört nie dem Modell: eine Neu-Transkription behält ihn. |
| `fassung_von` | `id` (64 Hex-Zeichen) des Hauptdokuments: diese Datei ist eine weitere Fassung desselben Papiers (siehe „Fassungen“). Nie die eigene `id`. |
| `nicht_fassung_von` | Liste von `id`s: Gunnar hat entschieden, dass es nicht dasselbe Papier ist (`dubletten trennen`); der Abgleich (`dubletten`, `dubletten suchen`, Eingang) schlägt das Paar nie wieder vor. |
| `[[referenzen]]` | `art` und `wert`: Rechnungsnummer, Kundennummer, Aktenzeichen, Vertragsnummer, was auf dem Papier steht. |
| `[[herkunft]]` | Wo die Datei gefunden wurde, eine Tabelle je Fundort (siehe „Quellen“): `art` = `mail`, `datei`, `eingang` oder `scan`. Bei `mail`: `datum`, `absender`, `betreff`, `anhang` (Name in der Mail), `message_id` (Message-ID ohne `<>`, überlebt einen Neuaufbau des Mail-Index), `mail_id` (Nummer im Mail-Index, nur Bequemlichkeit). Bei `datei` und `eingang`: `pfad` (Pflicht; bei `eingang` der Name im Eingang) und `geaendert` (Änderungszeit, Ortszeit, Sekunden). Bei `scan` (Dokument aus einem Scan-Stapel): `pfad` (Name des Rohstapels in `daten/scan/roh/`), `seiten` (Seiten dieses Stapels in Lesereihenfolge, z. B. `3-5,7`) und `geaendert` (Scanzeit); ein Dokument über zwei Stapel hat zwei Einträge. Jede andere Angabe für die `art` ist ein Fehler. |
| `[transkription]` | `quelle` (`api` oder `lokal`), `modell` (`""` bei lokal; `"ohne Abschrift: <Grund>"` bei einer lokalen Ablage ohne Text, siehe „Lokal ohne Abschrift“), `prompt_version` (0 bei lokal), `datum`, `input_tokens`, `output_tokens`, optional `kosten_usd` (Dezimaltext in USD, z. B. `"0.123456"`: die gemessenen Kosten aller Aufrufe dieser Abschrift, jeder zu Modell- und Cache-Preis; nur bei neuen API-Abschriften, ältere Begleitdateien ohne den Schlüssel bleiben gültig und byteidentisch). Bei einem langen PDF in mehreren Aufrufen stehen hier die Summen aller Aufrufe. |
| `[transkription.stand]` | Fingerabdrücke der zuletzt vom Modell geschriebenen Felder (siehe „Neu transkribieren“); Gunnar fasst die Tabelle nicht an. |
| `[einstufung]` | Wer `wichtigkeit`, `kategorie` und `unterkategorie` gesetzt hat (siehe „Einstufung“): `quelle` (`api`: ein Modell; `geschaetzt`: die Schätztabelle, kein Aufruf), `modell` (`""` bei geschätzt), `datum`, optional `kosten_usd` (Dezimaltext: gemessene Kosten eines eigenen Einstufungsaufrufs; fehlt, wenn die Einstufung mit der Abschrift kam, deren Kosten stehen in `[transkription]`) und `[einstufung.stand]`, die Fingerabdrücke (12 Hex-Zeichen) der drei Felder, wie das Programm sie schrieb. Ein Feld ohne passenden Fingerabdruck gilt als von Hand gesetzt; ohne die Tabelle ist jeder vorhandene Wert von Hand. Gunnar fasst die Tabelle nicht an. |

Der Kopf wird streng gelesen wie `akte.toml`: unbekannter oder fehlender Schlüssel, falscher Typ, ungültiges
Datum, eine ganze Zahl außerhalb von 64 Bit (was der Index fassen kann) oder eine `id` ohne 64 Hex-Zeichen
ergibt einen Fehler mit Datei und Schlüssel (bei `[[herkunft]]` mit Stelle, z. B. `herkunft[2].pfad`;
`fassung_von` und `nicht_fassung_von` brauchen 64 kleine Hex-Zeichen, nie die eigene `id`). Eine unlesbare
Begleitdatei schreibt das Programm nie um. Optionale Schlüssel (`datum`, `bereich`, `bereich_text`, `bereich_offen`, `betrag_cent`, `faellig`, `frist`,
`seiten`, `scan_hinweis`, `nur_lokal`, `textabdruck`, `fassung_von`, `nicht_fassung_von`, `referenzen`, `herkunft`, `stand`,
`kosten_usd`, `wichtigkeit`, `kategorie`, `unterkategorie`, `einstufung`)
fehlen, wenn sie leer sind; eine ältere Begleitdatei ohne sie bleibt beim Lesen und Schreiben byteidentisch. Geschrieben wird kanonisch
(feste Reihenfolge, Datei als `temp_<name>` und atomar umbenannt): Lesen und Schreiben einer unberührten
Begleitdatei ändert kein Byte. Jeder Text wird mit allen Escapes geschrieben, die TOML verlangt
(Steuerzeichen, DEL); was sich gar nicht speichern lässt (ein einzelnes Ersatzzeichen/Surrogat), ist ein
benannter Fehler. Bevor die neue Fassung die alte ersetzt, wird sie als `temp_<name>` geschrieben, mit dem
echten Leser zurückgelesen und verglichen; scheitert das, bleibt die alte Begleitdatei unberührt (beim
Eingang wird dann auch das Original nicht abgelegt). Von Hand darf sie in jedem Editor geändert werden; der
nächste lesende Befehl nimmt die Änderung auf. **Kommentare** (`# …`, auf eigener Zeile oder hinter einem
Wert) gehen beim nächsten Schreiben durch das Programm nicht verloren: sie stehen danach als eigene Zeilen
oben im Kopf, direkt unter dem ersten `+++`.

### Die Abschrift

Der gesamte Text, Seite für Seite, jede Seite beginnt mit `<!-- Seite N -->`. Tabellen stehen als
Markdown-Tabellen, Beträge und Daten genau wie gedruckt, Handschrift ist als solche markiert, Unleserliches
steht als `[unleserlich]`. Nichts wird zusammengefasst, verbessert oder erfunden; was nicht auf dem Papier
steht, steht nicht in der Abschrift. Ein lokal abgelegtes Dokument (`quelle = "lokal"`) hat nur die
Textebene des PDFs, ein Scan ohne Textebene hat eine leere Abschrift.

## Wahrheit und Index

| Was | Wahrheit | Index (`finanz.db`) |
|---|---|---|
| Original, Abschrift, Kopf, Schlagwörter, Aktenzuordnung, Herkunft, Fassungen | Dateien in `daten/dokumente/` | `document`, `document_tag`, `document_akte`, `document_reference`, `document_fts`, `document_origin`, `document_distinct` |
| Verknüpfung Dokument <-> Buchung | `document_link` (nur DB, Backup) | – |
| Quellen, die nicht im Archiv liegen, und was die API dafür kostete | `document_not_filed`, `document_paid_failure` (nur DB; die Quellen selbst bleiben unverändert) | – (kein Spiegel: `reindex` rührt beide nicht an, siehe „Nicht aufgenommen“) |
| Entfernte Dokumente (wer, wann, warum; hält sie vom Eingang fern) | `daten/dokumente/entfernt.toml` | – (zur Laufzeit gelesen, siehe „Entfernen“) |
| Ausgeschlossene Quellen der Liste „nicht aufgenommen“ (wer, wann, warum; hält sie von jedem Lauf fern) | `daten/dokumente/ausgeschlossen.toml` | – (zur Laufzeit gelesen, siehe „Ausschließen“) |
| Tag-Katalog, Beschreibungen, Beziehungen | `regeln/tags.toml` | zur Laufzeit gelesen |
| Akten (Stammdaten) | `akten/**/akte.toml` | `contract*` |

Jeder lesende Befehl frischt den Index vorher selbst auf (`refresh`: nur neue oder geänderte
Begleitdateien werden gelesen, verschwundene fallen heraus). `papierkram dokumente reindex` baut ihn ganz neu
auf; beide Wege ergeben dieselben Tabellen. Nach dem Ablegen oder Umschreiben eines Dokuments wird nur
dieses eine in den Index aufgenommen (`ArchiveIndex.index_document`).

Ein Dokument, das nicht in den Index kommt (unlesbare Begleitdatei, ein Wert, den der Index ablehnt, Kennung,
doppelt, Name, Original ohne Begleitdatei oder Begleitdatei ohne Original), **fehlt nie still**: jeder Befehl, der Dokumente oder Fristen zeigt (`liste`, `suche`, `fristen`, `zeige`,
`tag`, `akte`, `akten list`, …), nennt die Datei und den Grund, jede Art einzeln; bei `--json` auf stderr, damit die
JSON-Ausgabe lesbar bleibt. Probleme, die kein Dokument aus dem Index halten (Inhalt, Akte, Verknüpfung, Fassung,
Zwischendatei), erscheinen weiter nur in `reindex` und in der Ansicht „Nicht aufgenommen“. `zeige`/`tag`/`akte` mit seiner id (über den Hash im Dateinamen, bei längerer
id über das Original) oder seinem Dateinamen nennen die zu reparierende Begleitdatei statt „Kein Dokument“.
Jedes Dokument wird einzeln eingefügt: Eines, das der Index ablehnt, nimmt keinem anderen den Platz. `reindex` meldet und läuft weiter bei: unlesbarer
Begleitdatei, Begleitdatei ohne Original, Original ohne Begleitdatei, Datei außerhalb des Namensschemas,
`id` abweichend vom Hash im Namen, zwei Begleitdateien mit derselben `id`, Verweis auf eine Akte, die es
nicht gibt, Verknüpfung ins Leere, ein `fassung_von`, das ins Leere oder auf eine weitere Fassung zeigt (Art
`fassung`; das Dokument erscheint dann einzeln), liegengebliebene Zwischendatei `temp_*` (nach einem abgebrochenen
Schreiben; prüfen und von Hand löschen). Mit `--pruefen` wird zusätzlich jedes Original neu gehasht und mit
seiner `id` verglichen, und der Exit-Code ist 1, sobald irgendein Problem gemeldet wird. Zeigt ein `document_link` auf einen Pfad, den es nicht mehr gibt, hängt der Index
ihn über den SHA-256 an die Datei mit gleichem Inhalt.

## Schlagwörter

Schlagwörter sind bewusst **offen und flach**: kein geschlossenes Vokabular, keine getrennten Felder für
Art, Zustand und Thema. Das Modell vergibt auch neue.

- **Katalog** `regeln/tags.toml` (committet, Ort wie die Regeln der Analyse: `<Repo>/regeln` oder
  `settings.toml` `[analysis] regeln`). Je Schlagwort `name`, eine Zeile `beschreibung` (geht in den
  Prompt, damit das Modell einheitlich verschlagwortet), optional `umfasst` und `verwandt`:

  ```toml
  [[tag]]
  name = "arbeit"
  beschreibung = "Berufliches allgemein (die eigene Gärtnerei und CORAmaps eingeschlossen)"
  umfasst = ["gärtnerei", "coramaps"]
  ```

  Gelesen wird streng: unbekannter Schlüssel, doppeltes Schlagwort, Verweis auf ein Schlagwort, das nicht
  im Katalog steht, oder ein Kreis in `umfasst` ist ein Fehler (`TagCatalogError`).
- **Gleichsetzung:** Groß-/Kleinschreibung und Umlaute zählen nicht. `Gärtnerei`, `gärtnerei` und
  `gaertnerei` sind ein Schlagwort (Schlüssel: die deutsche Faltung `core/text_folding.py`, dieselbe wie
  in der Volltextsuche: ä/ö/ü/ß als ae/oe/ue/ss, æ/œ/ø als ae/oe/oe, ł als l, andere Akzente weg;
  kleingeschrieben, Leerzeichen und `_` als `-`, nur `a-z0-9-`). Gespeichert wird immer
  eine **Anzeigeform**: der Katalogname, sonst die im Archiv am häufigsten benutzte Schreibweise, sonst
  die Eingabe in Kleinbuchstaben.
- **Neue Schlagwörter** werden sofort angenommen und in `papierkram dokumente tags` als `neu` gezeigt. Wer sie
  behalten will, trägt sie mit Beschreibung in `regeln/tags.toml` ein. `papierkram dokumente tags umbenennen
  <alt> <neu>` ersetzt ein Schlagwort in allen Begleitdateien und führt damit Dubletten zusammen.
  `erledigt` und `bezahlt` werden nie umbenannt (das öffnete oder schlösse Fristen still). Steht `<alt>` im
  Katalog, erinnert der Befehl daran, ihn in `regeln/tags.toml` von Hand nachzuziehen.
- **`umfasst`** ist eine Hierarchie (transitiv): Ein Filter auf ein Schlagwort schließt die umfassten
  immer ein, `--tag arbeit` findet also auch eine Gärtnerei-Rechnung. Die Ausgabe nennt das
  (`arbeit (mit gärtnerei, coramaps)`).
- **`verwandt`** gilt in beiden Richtungen. Die Suche weitet nur darauf aus, wenn sonst nichts gefunden
  wird (Schritt 3, siehe „Suche“).
- **Zustandsschlagwörter:** `erledigt` schließt `frist` und `handlungsbedarf`, `bezahlt` schließt `faellig`.
  `papierkram dokumente tag add <ref> erledigt` hakt etwas ab. Das Modell vergibt `erledigt` nie und `bezahlt`
  und `ausstehend` nur, wenn das Papier es selbst zeigt.
- Seeds sind u. a. `rechnung` (jede Rechnung, ob vorausbezahlt, offen oder bezahlt), `bezahlt`,
  `ausstehend`, `mahnung`, `deadline`, `wichtig` (Übersehen hätte Folgen), `erledigt`, `vertrag`, `police`,
  `bedingungen`, `angebot`, `antrag`, `kündigung`, `versicherung`, `kfz`, `kfw`, `haus`, `grundstueck`,
  `grundsteuer`, `abwasser`, `steuern`, `steuererklärung`, `finanzamt`, `amtliches`, `finanzen`, `privat`,
  `verein`, `arbeit`, `gärtnerei`, `coramaps`. Die Fehlliste der Akten stützt sich auf `police`,
  `vertrag`, `rechnung`, `bedingungen` (`docs/akten.md`): diese Namen nicht umbenennen.

## Eingang (`papierkram dokumente intake`)

Gunnar legt Dateien in `daten/inbox/dokumente/` (für die API) oder in `daten/inbox/dokumente/lokal/`
(nie an die API). Dann `papierkram dokumente intake`, ohne Pfade der ganze Eingang, oder mit Pfaden einzelne
Dateien oder Ordner. Alle Wege laufen durch **eine** Pipeline: Eingang, Dateien und Ordnerbäume,
`--akte`-Voreinstellung, `akten add`, Anhänge aus dem Mail-Modul (auch `dokumente mails`), Übernahme der
alten Akten-Dokumente.

**Quellen** (ausführlich im Abschnitt „Quellen und Herkunft“).
- Eingangsordner und `lokal/`: nur die Dateien direkt darin werden gelesen und **verschoben**. Andere Unterordner
  (auch Unterordner von `lokal/`) werden nicht gelesen, sondern als
  Hinweis genannt und stehen als `ordnermuster` auf der Liste „nicht aufgenommen“. `temp_*` und Punktnamen (Dateien
  und Ordner) werden nicht gelesen und stehen als `ordnermuster` auf der Liste (umbenennen, dann nimmt der nächste Lauf sie mit);
  `desktop.ini`, `Thumbs.db`, `.gitkeep` und `.DS_Store` werden still übergangen.
- Ausdrückliche Dateien: werden **kopiert**, die Quelle bleibt. Liegt sie im Eingangsordner, wird sie wie
  dort verschoben.
- Ein ausdrücklicher Ordner wird durchlaufen; seine Dateien werden gelesen, **nie verschoben oder geändert**.
- Anhang des Mail-Moduls (`daten/inbox/mail/<ID>/<Datei>` mit JSON daneben, `docs/mail.md`): Datum und
  Titelvorschlag kommen als Hinweis aus dem JSON; die Datei wird verschoben, das JSON danach entfernt.
- `--lokal`: gilt wie ein Ablegen in `lokal/`.

## Der Eingang für alles (`papierkram eingang`)

Gunnar wirft alles in **einen** Ordner: `inbox/` im Repo-Ordner (gitignored). `papierkram eingang` sortiert es: Bankdateien
werden importiert, alles andere läuft durch die Pipeline von `dokumente intake`. Das Kommando gehört dem Modul `automation`
(`InboxSorter`); der Pfad kommt von der Kernklasse `QuickInbox` (`ctx.quick_inbox`), `documents` kennt ihn nur, um `inbox/lokal/`
als lokal zu behandeln und abgelegte Dateien daraus entfernen zu dürfen.

- **Ort:** Einstellung `[eingang] ordner` (voller Pfad, `""` schaltet ihn ab). Ohne Einstellung `<Repo>/inbox`, aber nur, wenn das
  Datenverzeichnis das Standardverzeichnis `<Repo>/daten` ist; mit `--data-dir` oder `PAPIERKRAM_DATA_DIR` gibt es keinen
  schnellen Eingang, solange er nicht eingestellt ist. Er darf das Datenverzeichnis weder enthalten noch darin liegen.
- **Was gelesen wird:** Dateien direkt in `inbox/`; jede Datei unter `inbox/lokal/` in jeder Tiefe (nie an die API, auch am
  letzten Tor des Eingangs noch einmal geprüft). Andere Unterordner von `inbox/` und jede Verknüpfung (Symlink, Junction)
  werden genannt und nicht gelesen (Liste „nicht aufgenommen“, `ordnermuster`); ein Ordner `lokal` an anderer Stelle
  (`inbox/x/lokal/`) ist nur ein ungelesener Unterordner. Dazu, damit es eine Routine gibt: Dateien direkt in `daten/inbox/`
  und der Eingang `daten/inbox/dokumente/` mit `lokal/` (Regeln unverändert). `daten/inbox/mail/` und Laufordner bleiben
  unberührt. Ein echter Lauf legt `inbox/lokal/` und `daten/inbox/dokumente/lokal/` an.
- **Weg je Datei, Banking zuerst:** `BankFileRecognition` (CSV-Importer-Erkennung, alter Sparkasse-Kopf, Layout eines
  PDF-Kontoauszugs). Eine importierbare Bankdatei geht in den Bankimport (`InboxImport.import_one`); sie wird erst aus dem
  Eingang entfernt, nachdem der Import festgeschrieben ist und das Rohdatei-Archiv dieselben Bytes hält (schon importiert:
  ebenfalls entfernt). Bankdateien in `lokal/` werden ebenso importiert (so oder so keine API). Eine Bankdatei, die Banking
  nicht importieren kann (alte 11-Spalten-CSV, mehrere Formate, Kontoauszug in unbekanntem Layout, Import lehnt ab), bleibt
  liegen, wird genannt, kommt nie ins Archiv und macht den Exit-Code 1. Eine nicht lesbare Datei bleibt liegen. Alles andere
  geht durch `dokumente intake` mit allen seinen Regeln (Bankregel, auch für Tabellen, Freigabeliste, Beipack, private Namen
  nur lokal, ZIP, Typen, Budget, Liste „nicht aufgenommen“) und wird erst entfernt, nachdem `SourceRelease` das gespeicherte
  Original geprüft hat; was der Eingang nicht ablegt, bleibt liegen (auch „bewusst ausgelassen“). Eine Bankdatei in einem
  ZIP wird nicht importiert: der Eingang lehnt sie als Bankunterlage ab, das ZIP bleibt.
- **Harte Regel:** erst Banking, und was Banking nicht erkennt, durchläuft trotzdem die Bankregel des Eingangs; ein Bankexport,
  ein erkannter Auszug und etwas Ähnliches gehen also nie an die API. Die **Grenzen** sind dieselben wie bei
  `inbox/dokumente/` (Abschnitt „Kontoauszüge gehen nie an die API“): Scans ohne Textschicht und fremde Layouts, die zu keinem
  Stichwort passen, kann keine Regel erkennen; dafür gehört Vertrauliches nach `lokal/`.
- **Vorschau `--dry-run`:** je Datei der Weg (Bankimport / ins Archiv über die API, mit Kostenschätzung / ins Archiv ohne API
  (lokal) / schon im Archiv / wartet / bleibt liegen mit Grund). Nichts wird importiert, verschoben oder gesendet; nur die Liste
  „nicht aufgenommen“ wird wie bei `dokumente intake --dry-run` aufgefrischt.
- **Optionen:** `--dry-run` und die unverändert durchgereichten Optionen von `intake`: `--lokal`, `--budget`, `--limit`,
  `--parallel`, `--modell`, `--nochmal`, `--ausfuehrlich`, `--json` (der JSON-Block von `intake` plus der Schlüssel `eingang` mit
  `dateien` (je Datei `datei`, `weg`, `grund`, `geschaetzt_usd`, `entfernt`) und `bank`). Nicht angeboten: `--akte`, `--tag`,
  `--ohne`, `--mit-beipack` (gemischter Eingang; ein Eingang filtert nie Beipack).
- **Sperre und Sicherung:** ein echter Lauf nimmt die Laufsperre (`ArchiveRunLock`) einmal für den ganzen Lauf, bevor irgendetwas
  gesammelt wird; danach läuft die Sicherung, falls etwas importiert oder abgelegt wurde.
- **Scanner-Einzüge** (Name nach `[scan] muster`, jede Seite genau ein Bild) legt `eingang` **nicht** als ein Dokument ab: er nennt sie als
  eigenen Weg „Scan-Stapel - wird von 'papierkram scan lauf' verarbeitet“ und lässt sie liegen. Sie gehören zu `scan lauf`
  (`docs/scan.md`), das aus dem Stapel einzelne Dokumente macht.
- Eine Quelle kann ihr **fertiges Ergebnis** mitbringen (`IntakeSource.prepared`, so legt `scan lauf` ab): Der Eingang macht dann keinen
  Aufruf, braucht keinen Schlüssel und zählt weder Budget noch `--limit`, wendet aber jedes andere Tor an (schon im Archiv, früher
  entfernt, Zwilling, Liste „nicht aufgenommen“); nie die Abkürzung über die Textfassung. Ein mitgebrachtes API-Ergebnis für eine lokale
  Quelle (`lokal/`, privater Name) lehnt er ab. Der Hinweis der Zeile lautet „Abschrift mitgebracht (kein Aufruf)“.
- `import --inbox` und `dokumente intake` bleiben unverändert.

**Lokal ohne Abschrift.** Mit `--lokal` (und in `lokal/`, auch bei `dokumente mails --lokal`) wird auch eine
Datei abgelegt, von der es keinen lokalen Text gibt: ein Scan ohne Textschicht, ein Bild (Foto eines
Papiers), ein PDF, das der lokale Leser nicht öffnet, ein PDF mit Passwortschutz, eine beschädigte Datei. Das
sind gerade die Papiere, die nie an die API sollen (Steuerbescheide von Angehörigen, Urkunden), aber ins Archiv
gehören: Original unverändert, Begleitdatei ohne Abschrift, Titel aus dem Dateinamen (die Suche findet ihn),
Datum wie bei jeder lokalen Ablage (bei einem Mail-Anhang das Mail-Datum, sonst keines: Name und Jahresordner
nach dem Eingangstag, die Änderungszeit der Datei steht in der Herkunft), Herkunft vollständig, Akte und Schlagwörter wie sonst; die Ansicht zeigt das Original. Kein API-Aufruf, auch nicht für
die Grenzen der API (Seiten, Bytes gelten für eine lokale Ablage nicht). Kenntlich in `[transkription]`:
`quelle = "lokal"`, `modell = "ohne Abschrift: <Grund>"` mit dem Grund „Scan ohne Textschicht“, „Bild“, „PDF
lokal nicht lesbar“, „passwortgeschützt“ oder „nicht lesbar oder beschädigt“ (`transcription/no_transcript.py`);
der Index führt das in `transcription_model` (Liste: `transcription_model LIKE 'ohne Abschrift:%'`), keine neue
Spalte. Die Vorschau zählt sie als Gruppe „nur lokal ohne Abschrift abgelegt“ (mit Grund je Datei; JSON:
`ohne_abschrift`, je Datei `ohne_abschrift`); von der Liste „nicht aufgenommen“ verschwindet die Datei, sobald sie
abgelegt ist. Gibt Gunnar so ein Papier später frei, füllt `papierkram dokumente transkribieren <id> --api-erlauben`
die Abschrift nach (ein Scan, ein Bild, ein lokal unlesbares PDF; ein geschütztes oder beschädigtes nicht) - die
Markierung ist danach weg. Ohne `--lokal` ändert sich nichts.

- Eine Datei im Archiv (`daten/dokumente/`) wird abgelehnt („liegt schon im Archiv“ - zuordnen mit
  `dokumente akte`, `dokumente tag`); das abgelegte Original selbst wird nie gelöscht.
- Ein unerwarteter Fehler bei einer Datei (beschädigtes PDF, Abbruch der Verbindung) ist ein benannter
  Fehler dieser Datei mit Typ und Meldung (Einzelheiten im Protokoll); der Lauf geht weiter, berichtet je
  Datei, nennt die Kosten und endet mit Code 1.
- Dublette: nur die Vorgaben dieses Befehls (`--akte`, `--tag`) werden ergänzt; die Übernahme
  (`uebernehmen`) ändert eine vorhandene Begleitdatei nie - Gunnars Korrekturen bleiben, kein API-Aufruf.
  Liegt dieselbe Datei in zwei Akten-Ordnern, bekommt das in diesem Lauf neu abgelegte Dokument alle diese
  Akten (ein Aufruf). Eine Akte, die erst nach der Übernahme eine Kopie bekommt, ordnet Gunnar mit
  `dokumente akte <id> <bereich/akte>` zu.
- Lehnt die API den Schlüssel ab (401) oder verweigert sie mit ihm den Zugriff (403), **bricht der Lauf sofort
  ab**: kein weiterer Aufruf, schon abgelegte Dateien bleiben abgelegt, der Rest bleibt liegen („nicht
  versucht“), Code 1. Die Meldung nennt, wo der Schlüssel erwartet wird (`CLAUDE_API_KEY` in `<Repo>/.env`
  bzw. die Umgebungsvariable) - nie den Schlüssel oder einen Teil davon. JSON: `abgebrochen`.

**Ablauf je Datei** (zuerst ein reiner Lesedurchgang, dann je Datei der Schreibdurchgang):
1. SHA-256 bilden; liegt der Hash schon im Archiv, ist es eine **Dublette** (siehe unten). Bei einer Datei für die
   API folgt die **Bankregel**: Bankordner und Kopie einer Bankdatei vor dem Lesen, der Inhalt gleich nach dem Lesen
   (Schritt 2); eine Datei, die ein Kontoauszug ist oder in einem Bankordner liegt, wird hier abgelehnt (siehe
   „Kontoauszüge gehen nie an die API“), vor dem Textabdruck, den Grenzen der API und `--limit`. Danach, noch vor
   jedem API-Aufruf, der Textabdruck: hat ein archiviertes Dokument denselben, wird die Datei als **Fassung**
   abgelegt (siehe „Dubletten und Fassungen“).
2. Typ, Größe, Seitenzahl und Textebene prüfen. Der Typ (Typentabelle `FileTypes`) entscheidet den Weg: PDF, Bild
   und `.txt` gehen an die API; ein lokal gelesener Typ wird auf diesem Rechner gelesen und kennt weder die Grenzen
   der API noch `zu_lang` (Abschnitt „Andere Dateitypen“); ein ZIP wird entpackt, jedes Mitglied durchläuft diese
   Schritte einzeln; andere Typen stehen mit Grund auf der Liste „nicht aufgenommen“. Für die API gelten ihre Grenzen, vorher lokal geprüft: PDF
   höchstens 600 Seiten und etwa 23,6 MB (Anfrage 32 MB, Base64 wächst um ein Drittel), Bild höchstens
   7,5 MB und 8000 Pixel je Kante. Zu groß heißt: verkleinern oder `--lokal`.
   **Lange PDFs in Seitenbereichen:** die Abschrift eines Aufrufs darf höchstens die Ausgabegrenze des Modells
   haben (64.000 Tokens); geschätzt werden 1.600 Tokens je Seite bzw. die Länge der Textebene (dichter Text mehr),
   mit 4.000 Tokens Reserve (bei 64.000 also höchstens 37 Seiten in **einem** Aufruf, wie bisher). Ein längeres
   PDF wird in die wenigsten zusammenhängenden **Seitenbereiche** geteilt, deren geschätzte Abschrift höchstens
   80 % der Grenze abzüglich der Reserve füllt (bei 64.000: 47.200 Tokens, rund 29 dünne Seiten je Aufruf), und
   gleichmäßig verteilt: 40 Seiten in 2 Aufrufen, 44 in 2, 83 in 3, 130 in 5, 600 in 21. **Ein** Dokument, **eine**
   Begleitdatei: jeder Aufruf bekommt das ganze PDF und die Anweisung, nur seine Seiten abzuschreiben; die
   Seitenmarken zählen durchgehend (absolute Seitennummern), die Kopffelder (Datum, Absender, Titel,
   Zusammenfassung, Schlagwörter, Frist …) beschreiben das ganze Dokument und stammen aus dem ersten Aufruf,
   `modell` und `datum` ebenso; die Tokens sind die Summe. Die Bereiche laufen nacheinander (das PDF steht beim
   ersten Aufruf im 1-Stunden-Cache der API, die weiteren lesen es dort), mehrere Dokumente weiter parallel. Eine
   Wiederholung bei Überlastung wiederholt nur den einen Aufruf. **Scheitert irgendein Bereich** (abgelehnt, an der
   Grenze abgeschnitten, Antwort unlesbar, Seiten fehlen, Budget), wird **nichts gespeichert**: das ist ein
   bezahlter Fehlschlag mit den Kosten und der Zahl **aller** Aufrufe bisher (siehe „Bezahlt und gescheitert“), der
   nächste Lauf sendet den Inhalt nicht noch einmal ohne `--nochmal` (bei einem abgeschnittenen Aufruf auch, wenn
   `[dokumente] max_output_tokens` inzwischen höher liegt). Seiten außerhalb des eigenen Bereichs in der Antwort werden
   verworfen, fehlende Seiten des Bereichs sind ein Fehlschlag. **Zu lang für einen Aufruf** bleibt nur, was sich
   nicht teilen lässt: eine lange `.txt` und ein PDF, dessen einzelne Seite allein über der Grenze eines Aufrufs liegt
   (**lokal abgelehnt, ohne API-Aufruf**, Liste `zu_lang`; `[dokumente] max_output_tokens` erhöhen, höchstens 128000,
   oder `--lokal`). Die Grenzen der API bleiben (mehr als 600 Seiten oder über 23,6 MB: `zu_gross`). Ein PDF, dessen
   Seitenzahl nicht bekannt ist (siehe unten), geht in **einem** Aufruf und kann an der Grenze abgeschnitten werden
   (einmal bezahlt, danach gesperrt). Dasselbe Gespann (Bereiche, Wiederholung) nutzt `dokumente transkribieren`.
   **PDF, das der lokale Leser nicht öffnet:** schlägt pdfplumber (pdfminer) fehl, schaut ein zweiter Leser (PDFium,
   `pypdfium2`) nach. Ein PDF mit **Passwortschutz** wird nie gesendet (Liste `passwort`: Gunnar entfernt den Schutz
   und legt die Datei in den Eingang); ein beschädigtes oder gar kein PDF wird nie gesendet (Liste `nicht_lesbar`).
   Beides steht auch in der Vorschau fest. Kann PDFium die Datei öffnen, geht sie ohne Textebene an die API: die
   Seitenzahl kommt von PDFium, sonst ist sie unbekannt (ein Aufruf, die Kosten werden aus der Dateigröße geschätzt,
   eine Seite je 50 kB, bewusst hoch, und die Vorschau sagt es). Der Inhalt lässt sich dann nicht auf Bankunterlage
   prüfen (Ordner-, Datei-Name und gleiche Bytes gelten weiter; Vorschau-Gruppe „ohne Textschicht - nicht auf
   Bankunterlage prüfbar“). Mit `--lokal` oder in `lokal/` wird so eine Datei **ohne Abschrift** abgelegt (siehe
   unten „Lokal ohne Abschrift“), ebenso ein PDF mit Passwortschutz oder ein beschädigtes. Lehnt
   die API so ein PDF mit 400 ab (nichts berechnet), steht es als `nicht_lesbar` da, ohne bezahlten Fehlschlag, und
   zählt nicht zu den fünf API-Fehlern in Folge.
3. `--limit N`: höchstens N Transkriptionen, der Rest steht als „wartet“ für den nächsten Lauf; jeder Lauf hat
   einen Kostendeckel, ohne `--budget USD` 10 USD (siehe „Kosten, Budget, parallele Aufrufe“).
   `--dry-run` hört hier auf: kein API-Aufruf, nichts abgelegt (geschrieben wird nur die Liste „nicht
   aufgenommen“, siehe dort); je Datei Typ, Größe, Seiten,
   Dublette, Route (`api` oder `lokal`) und ob sie scheitern würde, dazu die Kostenschätzung. Würde im echten
   Lauf mindestens eine Datei scheitern, endet die Vorschau mit Exit-Code 1 und der Zeile „im echten Lauf
   würden N Datei(en) scheitern“ (JSON `wuerde_scheitern`).
4. Fehlt der API-Schlüssel und braucht mindestens eine Datei die API, bricht der Lauf **vor der ersten
   Datei** ab.
5. Transkribieren (ein API-Aufruf je Datei, bei `lokal` nur die Textebene; bei einem lokal gelesenen Typ ein kurzer
   Aufruf nur für den Kopf, bei `lokal` keiner; mehrere Aufrufe laufen
   gleichzeitig, geschrieben wird immer eine Datei nach der anderen).
6. Kopf bauen: erst die Werte des Modells samt Fingerabdrücken, **danach** die Voreinstellungen
   (`--akte`, `--tag`, `--datum`, `--titel`, Hinweise); diese zählen als von Hand gesetzt. Dazu kommen
   `textabdruck` (wenn es eine Textebene gibt) und `[[herkunft]]`.
7. Akte erkennen: entspricht ein Wert in `referenzen` der `vertragsnummer` einer Akte (ohne Leerzeichen und
   `-./`, ohne Groß-/Kleinschreibung, mindestens 5 Zeichen), kommt die Akte dazu; die Ausgabe sagt es.
8. **Ablegen in sicherer Reihenfolge:** das Original als `temp_<name>` kopieren und atomar umbenennen, die
   abgelegte Kopie neu hashen und mit der `id` vergleichen (Abweichung: Kopie entfernen, Fehler), die
   Begleitdatei schreiben und **zurücklesen**, das Dokument in den Index aufnehmen. Liegt nach einem Absturz schon ein
   Original mit demselben Hash unter dem Namen, wird es weiterverwendet; eine andere Datei unter diesem
   Namen ist ein Fehler. Das Archiv löscht oder überschreibt nie ein Original.
9. **Erst jetzt** wird die Quelle gelöscht (nur bei verschobenen Quellen): Original im Archiv noch einmal
   gehasht, Begleitdatei gelesen und mit gleicher `id`, Dokument im Index, Quelle seit dem Start
   unverändert. Stimmt etwas nicht, bleibt die Quelle liegen; der nächste Lauf erkennt das Dokument als
   schon abgelegt und versucht es erneut.

**Dubletten.** Ein Hash, der schon im Archiv liegt, wird nicht noch einmal transkribiert. Voreinstellungen
(Akte, Schlagwörter) werden in die vorhandene Begleitdatei eingearbeitet, eine Quelle im Eingang wird nach
der Prüfung entfernt, die Zeile heißt „schon da“. Das ist kein Fehler. Der Fundort wird als `[[herkunft]]`
nachgetragen, wenn die Begleitdatei ihn noch nicht nennt (ohne dass ein Handeintrag oder Kommentar
verloren geht); ein Zwilling im selben Lauf wird genauso behandelt. Die Übernahme alter Akten ändert eine
vorhandene Begleitdatei auch dann nicht. Die beiden weiteren Stufen (gleicher Text, gleiches Papier) stehen
unter „Dubletten und Fassungen“.

**Bewusst ausgelassen** (`keine_unterlage`, `bild`, Art `ausgelassen`) ist kein Fehler: der Exit-Code bleibt 0, der
Bericht zählt „N bewusst ausgelassen (keine Unterlage)“, je Datei „ausgelassen <Quelle> - <Grund>“, die Vorschau
führt sie als „bewusst ausgelassen (keine Unterlage), kein Fehler“. JSON: je Datei `ausgelassen` (bool), `abschrift`
(`api` oder `lokal`: wer die Abschrift schrieb) und `nur_kopf_api` (bool), in `vorschau` ein Schlüssel `ausgelassen`.

**Fehler** sind je Datei benannt und deutsch: nicht unterstützter Typ, zu groß, nicht lesbar,
API verweigert die Abschrift, zu lang für einen Aufruf (nicht teilbar), Passwortschutz, nicht lesbares PDF, Antwort wegen Ausgabegrenze abgeschnitten (es wird
nichts gespeichert, der Hash wird als bezahlter Fehlschlag vermerkt, siehe oben), schon einmal bezahlt und
gescheitert (nichts gesendet, siehe „Bezahlt und gescheitert“), API-
oder Netzfehler, fehlender Schlüssel, Dateifehler, unlesbare Begleitdatei eines schon abgelegten Dokuments. Die Datei bleibt, wo
sie ist, nichts ist halb abgelegt, der Lauf geht mit den anderen weiter, der Exit-Code ist 1. Jede Quelle, die nicht abgelegt wurde, steht
danach auf der Liste „nicht aufgenommen“. Bricht der Befehl ab, bevor er etwas ansieht (Laufsperre belegt, ein Pfad
abgelehnt: `intake`, `uebernehmen` und `akten add` prüfen alle Pfade und nehmen die Sperre, bevor der erste Ordner
durchlaufen wird), schreibt er keine Zeile; es wurde nichts gesammelt, das verloren gehen könnte.

**Ausgabe am Ende:** eine Zeile je Datei (abgelegter Name, Titel, Schlagwörter, Akten), dann **Zu tun**
(offene Fristen, Fälligkeiten und Handlungsbedarf der neuen Dokumente, Überfälliges markiert), dann die
**Kostenzeile** (Tokens und geschätzte Kosten in USD, aus den Preisen des Modells; Cache-Tokens zum
Eingabepreis gerechnet, also eine Schätzung, die etwas zu hoch liegt), dann die Fehler. Gemessen (Probe mit
61 Seiten, Sonnet 5.5): etwa 3.850 Eingabe- und 1.420 Ausgabe-Tokens je Seite, das sind rund 0,02 USD je
Seite. Danach läuft die Sicherung, wenn sie fällig
ist. Bei mehr als 40 Dateien ist der Text kompakt (Zahlen, Fehler, Zu tun gekürzt); `--ausfuehrlich` nennt
jede Datei. Die letzte Zeile nennt die Liste: „Nicht aufgenommen: N gescheitert, M ausgelassen - zeigen mit
'papierkram dokumente nicht-aufgenommen'.“ (in der Vorschau mit dem Zusatz „nur diese Liste aufgefrischt“). Konnte
ein echter Lauf die Liste nicht schreiben, ist das ein Fehler mit Exit-Code 1. Während ein echter Lauf arbeitet, erscheint je Datei eine Fortschrittszeile (nicht mit `--json`),
z. B. `[12/1021] neu Rechnung.pdf 2 S. 0,04 USD (Summe 1,23 USD)`; die „Summe“ kann bei mehreren
gleichzeitigen Aufrufen etwas vorauslaufen. `--json` liefert dasselbe maschinenlesbar; neu sind
`budget_usd`, `budget_standard` (kein `--budget` angegeben), `budget_stopp`, `geschaetzt_usd`,
`archiv_bisher_usd`, `archiv_bisher_gescheitert_usd` (nur im Probelauf: davon bezahlte Aufrufe, deren Datei nicht im
Archiv liegt), `wiederholungen`, `fassungen`, `nicht_aufgenommen` (`aufgefrischt`, `eintraege`, `auf_der_liste` mit
`gescheitert` und `ausgelassen`, `nicht_aufgefrischt_weil`, `befehl`), `vorschau` (nur im Probelauf: Anzahl je Vorschau-Ergebnis,
sonst `null`), `wuerde_scheitern` (nur im Probelauf: Zahl der Dateien, die im echten Lauf scheitern würden,
Kontoauszüge, „zu lang“ und „schon bezahlt und gescheitert“ eingeschlossen; sonst `null`), `zu_lang`, `ohne_textschicht` (Pfade),
`aus_gemischtem_bankordner` (Pfade der Dateien, die ein gemischter Bankordner für die API freigibt) und je Datei
`wartet_wegen`, `hinweis`, `fassung_von`, `kontoauszug_abgelehnt`, `bezahlt_gescheitert`, `aufrufe` (geplante API-Aufrufe, mehr als 1 bei einem langen PDF in
Seitenbereichen; `null`, wo kein Aufruf geplant ist), `schaetzung_aus_groesse` (Seitenzahl unbekannt, Kosten aus der
Dateigröße geschätzt), `seiten_ohne_text`, `gemischter_bankordner` (Muster des gemischten Bankordners, der die
Datei freigab, sonst `null`), `geschaetzt_usd`,
`vorschau` (nur im Probelauf: `neu`, `schon im Archiv`, `doppelt im Lauf`, `Fassung`, `würde scheitern`,
`zu lang für einen Aufruf`, `schon bezahlt und gescheitert` oder `wartet`; im Probelauf ist `status` „geprüft“ und `fehlgeschlagen` 0 -
maßgeblich sind `wuerde_scheitern` und der Exit-Code, der Grund steht in `grund`) (`herkunft` je Datei ist
die Art der Quelle, nicht der Eintrag `[[herkunft]]`).

## Quellen und Herkunft

Dateien kommen aus fünf Quellen. Jede läuft durch dieselbe Pipeline (`Intake`); die Quelle bestimmt nur, was
mit der Ausgangsdatei geschieht.

| Quelle | Aufruf | Ausgangsdatei | `[[herkunft]]` |
|---|---|---|---|
| Eingang | `intake` ohne Pfade (`inbox/dokumente/`, `lokal/`); `eingang` (zusätzlich `inbox/`, `inbox/lokal/`, `daten/inbox/`) | wird nach der Prüfung **verschoben** | `art = "eingang"`, `pfad` = Name im Eingang |
| Dateien | `intake <datei>…` | bleibt unverändert (liegt sie im Eingang, wird sie verschoben) | `art = "datei"`, `pfad` wie angegeben (nicht aufgelöst) |
| Ordnerbäume | `intake <ordner>…` | bleibt **immer** unverändert | `art = "datei"` |
| Mail-Anhänge | `dokumente mails` (oder `mail extract` und `intake <pfad>`) | die Kopie in der Zwischenablage wird entfernt, die Mail bleibt in Thunderbird | `art = "mail"` |
| Scan-Stapel | `scan lauf` (`docs/scan.md`) | der Rohstapel liegt unverändert in `daten/scan/roh/`; abgelegt wird ein aus ihm zusammengesetztes PDF (eine Zwischendatei in `daten/scan/ablage/`, die der Lauf selbst aufräumt) | `art = "scan"`, `pfad` = Name des Rohstapels, `seiten` |

**Ordnerbäume.** `papierkram dokumente intake <ordner>…` läuft durch den Baum; Verknüpfungen und Junctions werden
nicht verfolgt (je eine Zeile `ordnermuster`, Typ `ordner`: „Verknüpfung nicht verfolgt“, dazu das Ziel angeben), `temp_*`
und Punktdateien als `ordnermuster` ausgelassen, `desktop.ini` und `Thumbs.db` still übergangen. Dateien eines
Dokumenttyps (Typentabelle, Abschnitt „Andere Dateitypen“: auch die lokal gelesenen Typen, dazu `.zip`) werden
Quellen. Alles andere wird je Endung gezählt und steht einzeln (mit Hash, wenn lesbar) auf der Liste „nicht
aufgenommen“: Dateien, die nie eine Unterlage sind (Code, Konfiguration, Programme, Schriften, Signaturen, Geodaten),
als `keine_unterlage`, GIF und ICO als `bild` (beide ausgelassen, kein Fehler), Typen, die eine Unterlage sein
könnten und die hier niemand liest (`.rtf`, `.tiff`, `.eml` …), als `dateityp` mit dem Hinweis, wie sie hineinkommen. Ordner und Dateien lassen sich auslassen: mit `--ohne MUSTER` (mehrfach, Muster wie
`*_alt`) und mit `[ordner] ausschluss` in `regeln/archivquellen.toml` (siehe unten); verglichen wird mit
jedem Pfadteil und mit dem relativen Pfad, ein ausgeschlossener Ordner wird gar nicht betreten (er steht einmal als `ordnermuster` auf der Liste). Ein Ordner im
Datenverzeichnis (Eingang, Archiv, Bankdateien) wird abgelehnt: der Eingang hat seinen eigenen Weg, und was
schon im Archiv liegt, wird nicht zweimal aufgenommen. **Beipack** (AGB, Widerruf, Datenschutz nach
Dateinamen, `[beipack]` in `regeln/archivquellen.toml`, siehe dort) wird beim Durchlaufen ausgelassen, als
eigene Gruppe gemeldet und steht als `beipack` auf der Liste „nicht aufgenommen“; `--mit-beipack` nimmt es in diesem Lauf mit. Eine ausdrücklich genannte Datei und der
Eingang `daten/inbox/dokumente/` werden nie danach gefiltert: was Gunnar selbst übergibt, wird genommen.

**Garantie (getestet):** eine Quelle außerhalb von `daten/inbox/` und des schnellen Eingangs `inbox/` (Repo-Ordner, `papierkram eingang`) wird nie verschoben, geändert oder gelöscht,
weder im Probelauf noch im echten Lauf, weder bei Erfolg noch bei Dublette, Fehler oder Budgetstopp: danach
haben alle Dateien des Quellbaums dieselben Bytes und dieselbe Änderungszeit, und es ist keine Datei
hinzugekommen. Die Löschung nach dem Ablegen (`SourceRelease`) verweigert alles, was nicht unter
`daten/inbox/` oder dem schnellen Eingang `inbox/` liegt, es sei denn, Gunnar hat es mit `akten add --verschieben`
ausdrücklich verlangt (die einzige Ausnahme).

**Herkunft.** Jede abgelegte Datei trägt ihren Fundort als `[[herkunft]]` im Kopf: wo Gunnar sie gefunden
hat, auch Jahre später (`dokumente zeige` nennt es als Zeile „Herkunft:“). Eine Mail-Herkunft nennt Datum,
Absender, Betreff, Anhangname und die Message-ID; die Message-ID überlebt einen Neuaufbau des Mail-Index, die
Nummer im Index (`mail_id`) nicht unbedingt. Ist die Datei schon im Archiv (gleicher Hash), kommt der neue
Fundort als weiterer Eintrag dazu, außer er steht schon da: gleicher Ort heißt bei einer Mail gleiche
Message-ID und gleicher Anhang, bei `datei` derselbe Pfad (Groß-/Kleinschreibung unter Windows egal), bei
`eingang` derselbe Name mit derselben Änderungszeit. Der Index spiegelt die Einträge in `document_origin`.

## Andere Dateitypen: lokal gelesen, nur der Kopf über die API

**Die Typentabelle** ist `src/papierkram/documents/filetypes/file_types.py` (`FileTypes.of(name)`); jede
Entscheidung nach der Endung im Archiv, im Eingang, bei Mail-Anhängen und in `papierkram ui` geht durch sie. Hier
stehen nur die Kategorien, die Endungen nennt allein die Tabelle (eine unbekannte Endung ist „nicht unterstützt“,
nichts fällt still weg):

| Kategorie | Typen | Weg |
|---|---|---|
| von der API abgeschrieben | PDF, JPG/PNG, `.txt` | wie bisher: die API schreibt vollständig ab |
| lokal gelesen, nur der Kopf über die API | Word, Excel, PowerPoint (auch die alten Formate `.doc`, `.xls`, `.ppt`), OpenDocument, CSV, HTML, XML, Kalendereinträge (`.ics`), Wallet-Karten (`.pkpass`) | ein Leser auf diesem Rechner schreibt die Abschrift, die API füllt nur den Kopf |
| lokal gelesen, nur der Kopf über die API | Mail-Schriftwechsel (`.mailtext`) | nur von `dokumente mailtexte` erzeugt (nie von Hand abgelegt, eine `.eml` bleibt „nicht unterstützt“); der Leser macht aus dem Gespräch die Lesefassung (Abschnitt „Mail-Texte als Dokumente“) |
| Archiv | `.zip` | wird entpackt, jedes Mitglied ist eine Quelle für sich (unten) |
| bewusst ausgelassen | ausführbare Dateien (`.exe`, `.scr`, `.com`, `.pif`, `.msi`, `.bat`, `.cmd`, `.ps1`, `.vbs`, `.js`, `.wsf`, `.hta`, `.jar`, `.lnk` …, maßgeblich ist die letzte Endung: `Rechnung.pdf.exe`, Punkte und Leerzeichen am Ende zählen nicht; Text „keine Unterlage (ausführbare Datei)“, nie geöffnet, nie aus einem ZIP entpackt, nie gesendet), Code, Konfiguration, Programme, Schriften, Verknüpfungen, Signaturen (`.p7s`), Kontaktkarten, Geodaten; GIF und ICO | Liste „nicht aufgenommen“, Art `ausgelassen`, Grund `keine_unterlage` (GIF/ICO: `bild`), kein Fehler, Exit-Code 0 |
| nicht unterstützt | weitere Bildformate (TIFF, BMP, WebP, HEIC, SVG), RTF, Markdown, Mails (`.eml`, `.msg`), `winmail.dat`, 7z/RAR/TAR, Apple-Formate, `.xlsb`, alles Unbekannte | Liste „nicht aufgenommen“, Art `gescheitert`, Grund `dateityp`; der Text nennt, wie die Datei hineinkommt (meist: als PDF speichern oder drucken) |

In „bewusst ausgelassen“ steht nur, was nie eine Unterlage für sich ist; im Zweifel ist ein Typ „nicht
unterstützt“, damit Gunnar es sieht.

Der Kopf-Aufruf für einen lokal gelesenen Typ und die Abschrift einer `.txt` gehen **pseudonymisiert** an die API (Abschnitt „Pseudonymisierte Textaufrufe“); PDF und Bilder nicht.

**Lokal gelesen.** Das Original wird unverändert abgelegt. Die Abschrift in der Begleitdatei ist der Text, den ein
Leser aus `src/papierkram/documents/localtext/` mit der Standardbibliothek herausholt: vollständig,
deterministisch, kostenlos; Tabellen als Markdown-Tabellen, Tabellenblätter und Folien mit den Marken
`<!-- Blatt N: Name -->` und `<!-- Folie N -->` (keine Seitenmarken, `seiten` ist leer). Bis 1.000.000 Zeichen;
ein längerer Text wird gekürzt und trägt am Anfang `> Hinweis: Abschrift gekürzt: die ersten X von Y Zeichen; das
Original ist vollständig abgelegt`. Eine Datei über 60 MB oder mit einem inneren Teil über 120 MB (entpackt, nach
den tatsächlich gelesenen Bytes gezählt) liest niemand (`zu_gross`); die Grenzen stehen in `LocalTextLimits`.
Beschädigt oder ohne lesbaren Text: `nicht_lesbar`, mit Passwort: `passwort` (Gunnar entfernt den Schutz).

Die API bekommt **nie die Datei**, nur Text: **ein** Aufruf auf den ersten 60.000 Zeichen (am Zeilenende
geschnitten; bei einem Mail-Gespräch die letzten, siehe „Mail-Texte“) füllt den Kopf mit denselben Feldern wie bei einem PDF (Datum, Absender, Titel, Zusammenfassung,
Schlagwörter, Frist, Betrag …). Sah der Aufruf nur einen Teil, sagt es ein `> Hinweis:` vor der Abschrift. Die Kosten
liegen bei etwa 0,03 bis 0,08 USD je Dokument mit dem Standardmodell (die Vorschau nennt die Schätzung je Datei
und für alle zusammen). `prompt_version = 102` in `[transkription]` kennzeichnet einen solchen Aufruf (`HeaderPrompt.VERSION`). Der
Aufruf läuft im selben Gespann wie jeder andere (Budget, `--parallel`, Wiederholung, bezahlter Fehlschlag), hat aber keine
Seitenbereiche und kein `zu_lang`. Mit `--lokal` und in `lokal/` wird der gelesene Text ohne Aufruf abgelegt, der
Kopf kommt dann nur aus den Hinweisen. Dubletten und Fassungen gelten wie bei einem PDF (der Textabdruck stammt
aus dem gelesenen Text); `dokumente transkribieren` liest das abgelegte Original neu und fragt noch einmal nur den
Kopf.

**HTML: Unterlage oder Dekoration** entscheidet das Programm lokal, die API wird nicht gefragt: Dateien nach
`[beipack]` (dort jetzt auch „terms of service“ und „terms and conditions“; es gilt wie bisher nur in Ordnerläufen und
Mails) bleiben Beipack, gleiche Hashes sind „schon da“, und eine Seite mit weniger als 40 sichtbaren Zeichen ist
Dekoration (`LocalTextLimits.MIN_HTML_CHARS`): sie steht als `keine_unterlage` auf der Liste; eine kurze Seite mit
echtem Text ist ein Dokument.

**Alte Binärformate** (`.xls`, `.doc`, `.ppt`) liest je ein eigener Minimalleser (BIFF8, Word-97-Stücktabelle,
PowerPoint-Textatome) auf einem eigenen Leser für OLE2-Container. Sie verweigern, was sie nicht sicher verstehen
(Excel älter als 97, Passwort, beschädigte Struktur), mit dem Hinweis, als `.xlsx`/`.docx`/`.pptx` zu speichern.
Zu den Lesern allgemein: verbundene Zellen liegen auf dem echten Raster, eine Formel ohne gespeicherten Wert steht als
„[Formel ohne gespeicherten Wert]“ mit einem Hinweis, Dauern wie `[h]:mm` werden als Dauer gelesen, bei einem ganztägigen
Kalendereintrag ist das Ende der letzte Tag, Tabellen in `.doc` sind Markdown-Tabellen, Tabellen in `.ppt` kommen als einfache
Zeilen ohne Struktur.

**Kontoumsätze (Bankregel für diese Typen).** Vor dem bestehenden Wächter (Abschnitt „Kontoauszüge gehen nie an die
API“) prüft `BankRule` (`intake/bank_rule.py`, schließt im Zweifel aus): ein Export, den die Importer von `banking`
erkennen (auch als Tabelle gespeichert, etwa als `.xlsx`; auch verschachtelte Tabellen werden geprüft), eine Tabelle, die nach
Umsätzen aussieht (Kopfzeile mit Datum und Betrag und Konto- oder Vorgangsspalte, oder Datum und Saldo; mindestens drei Zeilen mit
IBAN, Datum und Betrag), camt-/MT940-/OFX-/QIF-Kennungen in XML oder Text, ein Datei- oder ZIP-Name mit „umsatz“,
„kontoauszug“ … Auch eine `.txt` bekommt diese Prüfungen (Export, Tabelle, Kennungen), nicht dagegen ein PDF oder Bild. Die Datei wird **lokal abgelehnt**
(`bankunterlage`, nichts gesendet) und lässt sich mit `--lokal` ablegen; wo der Inhalt nicht gelesen wurde, gilt sie als
nicht prüfbar und wird abgelehnt. Die Regeln im Einzelnen: Kopfdocstrings von `intake/bank_rule.py` und
`intake/table_turnover_check.py`.
**Zu eifrig:** jede Tabelle „Datum | Empfänger/Sender/Konto/Verwendungszweck | Betrag“ (Spendenliste, eigene
Zahlungsliste, Buchhaltung „Datum | Konto | Gegenkonto | Betrag“, DATEV-Journale), eigene Rechnungslisten mit Spalte „Status“,
„Name“ oder „Währung“, Kontoblätter eines Vermieters oder Versicherers mit „Saldo“, Stundenlisten „Datum | Name | Stunden |
Betrag“, Haushaltsbücher mit „Buchung“, Listen von drei oder mehr
Zahlungsempfängern mit IBAN, Datum und Zahl, Dateinamen mit „umsatz“ („Jahresumsatz“), „camt“, „ofx“, „qif“ und
`pain.001`-Überweisungsdateien. **Kann durchrutschen:** Datum und Betrag mit nur Beschreibungs- oder Notizspalten („Datum |
Beschreibung | Betrag“); eine Tabelle ohne Datumsspalte; eine Kopfzeile über zwei Zeilen oder mit
Zusatztext („Tag der Buchung“); ein Export, dessen Kopf unter der 40. Zeile steht; Kontoformate außer ISO 20022,
MT940, OFX und QIF (DATEV, FinTS-Abzüge). Die Textregel sieht nur den gelesenen Text und die ersten 8 KB der Datei.
Die Namensregel gilt auch für den Namen des ZIP-Archivs, aus dem eine Datei stammt.
In einem **gemischten Bankordner** (`[ordner] bankunterlagen_gemischt`) kommt es darauf nicht an: dort werden diese
Typen und ZIP-Archive ohne Lesen abgelehnt, nur ein prüfbares Text-PDF geht durch (Regel 4 unten).

**ZIP-Archive.** Ein Archiv wird selbst nie abgelegt, sondern vor der Planung in `daten/inbox/_entpackt/<Lauf>/`
entpackt (je Lauf ein Ordner, am Ende des Laufs weg, auch nach einer Vorschau oder einem Abbruch). Jedes Mitglied ist
eine Quelle für sich und durchläuft alle Regeln (Hash-Dubletten, Bankregel, Grenzen); Hinweise, `lokal`
und Voreinstellungen (`--akte`, `--tag`) erbt es vom Archiv, ein lokales Archiv wird entpackt und seine Mitglieder
bleiben lokal. Sicherheit durch Bauart: der Pfad eines Mitglieds wird nie als Dateipfad benutzt (erzeugter Ordner,
bereinigter Dateiname), die Bytes werden mit Zähler gelesen (die angegebene Größe gilt nichts), geschrieben wird nur
in den Zwischenordner. Grenzen (`ZipLimits`): höchstens 2.000 Einträge im ganzen Baum eines äußeren Archivs (verschachtelte Mitglieder eingerechnet), 200 MB je Mitglied, 1 GB entpackt
insgesamt (verschachtelte Archive eingerechnet), ein Mitglied mit mehr als 10 MB und mehr als dem 200-fachen seiner
gepackten Größe ist eine ZIP-Bombe, Verschachtelung bis 2 Ebenen (eine dritte Ebene steht als `dateityp`, „zu tief
verschachtelt“). **Ein Archiv, das als Ganzes abgelehnt wird** (über einer Grenze: `zu_gross`; kaputt: `nicht_lesbar`; verschlüsselt,
Archiv oder Mitglied: `passwort`; liegt unter einem Bankordner, ganz gesperrt oder gemischt: `bankunterlage`), ist **ein** gescheitertes Ergebnis des
Laufs (Exit-Code 1, in der Vorschau „würde scheitern“) mit **einer** Zeile auf der Liste; nichts davon wird genommen. Ein
kaputtes oder verschlüsseltes Archiv **in** einem Archiv bekommt nur seine eigene Zeile, der Rest des äußeren wird genommen.
Je Mitglied, in dieser Reihenfolge: Ordner, `__MACOSX/._*`, `.DS_Store`, `desktop.ini` und `Thumbs.db` still übergangen
(jede andere Punktdatei ist ein gewöhnliches Mitglied); Bankordner: jedes Mitglied wird mit der Bankordner-Regel unter
`<Pfad des Archivs>/<Pfad des Mitglieds>` geprüft (jeder Ordner des Pfads zählt, auf jeder Verschachtelungsebene; nicht bei einem
lokalen Archiv), ein Mitglied unter einem Bankordner steht als `bankunterlage` auf der Liste und erreicht die API nie
(unter einem gemischten Bankordner im Archiv jedes Mitglied, auch ein PDF - Regel 4 im Abschnitt „Kontoauszüge“);
Ausschlussmuster (`--ohne`, `[ordner] ausschluss`, gelten für die Mitglieder **jedes** Archivs, auch aus dem Eingang und aus Mails)
`ordnermuster`; Beipack nach Namen, nur für Archive aus Ordnerläufen und Mails, `beipack`;
dann die Typentabelle (ausgelassen: ihr Grund, auch eine ausführbare Datei, die so nie auf die Platte kommt; nicht unterstützt: `dateityp`, ein ZIP darin: eine Ebene tiefer, ein
Mitglied, das kein einfacher Datei-Eintrag ist, etwa eine Verknüpfung: `dateityp`). Ein Mitglied, das so nicht zur Quelle
wird, hat seine eigene Zeile mit seiner Herkunft und ist im Bericht eine Dateizeile wie eine lose Datei: gescheiterte oder
als Bankunterlage abgelehnte zählen als Fehler (Exit-Code 1), bewusst ausgelassene stehen als „ausgelassen“ (Exit-Code 0);
dazu fasst eine Zeile „aus ZIP-Archiven: N Datei(en) bewusst ausgelassen, M nicht aufgenommen“ zusammen. Berichte nennen ein Mitglied als `<Archiv>!/<Mitglied>`. Herkunft ohne neue Art: Ordnerlauf/Datei
`pfad = "<Pfad des Archivs>!/<Mitglied>"`, Eingang
`pfad = "<Archivname>!/<Mitglied>"`, Mail `anhang = "<Archivname>!/<Mitglied>"`. Das Archiv selbst wird erst nach dem
Lauf gelöscht (und seine Mail-Zwischenablage mit dem JSON), wenn **jede** Datei darin, auf jeder Verschachtelungsebene, als Dokument abgelegt oder schon da (Zwillinge zählen) oder als
Beipack ausgelassen ist **und** die üblichen Bedingungen fürs Löschen einer Quelle gelten (liegt unter `daten/inbox/`, Bytes seit
dem Entpacken unverändert). Jedes andere Ergebnis (bewusst ausgelassen, durch Muster ausgeschlossen, nicht unterstützt,
gescheitert, abgelehnt, wartet) lässt das Archiv liegen; der Bericht sagt „bleibt liegen - N Datei(en) darin nicht abgelegt“. Ein Archiv aus einem Ordnerlauf
wird nie gelöscht. Ein älterer Eintrag des Archivs selbst (etwa `dateityp` von früher) verschwindet, sobald ein echter Lauf es entpackt.

**Grenzen.** Die Leser sind gegen echte Office-Dateien geprüft (30.11.2026, Microsoft Office auf diesem Rechner als
unabhängiger Leser): alle 79 damals abgelegten Office-Dokumente (xls, xlsx, ods, doc, docx, odt, pptx) Zelle für Zelle
bzw. Wort für Wort, dazu von Office selbst geschriebene `.xls`, `.doc` und `.ppt` (mit Fußnoten, Endnoten, Textfeldern
im Text und in der Kopfzeile, Kommentar, Sprechernotizen). Was bleibt: Zellwerte stehen als gespeicherter Rohwert
(Datum ISO, ohne Währungszeichen und Rundung der Anzeige; eine Formel mit ihrem zuletzt gespeicherten Ergebnis, etwa
`=HEUTE()` mit dem Tag des Speicherns), eine `.ods` dagegen mit dem angezeigten Text; eine 0 in einer Datumszelle
erscheint als `00:00`. Textfelder einer `.doc` stehen gesammelt unter „Textfelder:“ hinter dem Text, nicht an ihrer
Stelle. Nicht gelesen werden, **ohne** dass die Abschrift es sagt: Kommentare und Textfelder auf Tabellenblättern
(xls, xlsx), in `.ppt` Diagramme, SmartArt und Mastertexte (Tabellen einer `.ppt` nur als einfache Zeilen); Kommentare
einer `.doc` fehlen mit einem Hinweis (wie in docx und odt nicht abgeschrieben). Das Original liegt immer
vollständig im Archiv. Der Kopf entsteht aus den ersten 60.000 Zeichen (bei einem Mail-Gespräch aus den letzten); was
außerhalb steht, kennt er nicht. Die Kosten
je Dokument (0,03 bis 0,08 USD) sind eine Schätzung; die Konstanten (`HeaderPrompt`) sind noch nicht an einem echten
Lauf nachgemessen.

## Nicht aufgenommen

Was ein Lauf von `intake`, `mails`, `mailtexte`, `uebernehmen` oder `akten add` geprüft und nicht abgelegt hat, steht
auf der **Liste „nicht aufgenommen“** (die wenigen Ausnahmen ohne Zeile stehen unter der Tabelle) (Tabelle `document_not_filed`, Code
`documents/notfiled/`), je Quelle eine Zeile. `papierkram dokumente nicht-aufgenommen [--art gescheitert|ausgelassen]
[--grund CODE] [--quelle mail|datei|eingang] [--json]` zeigt sie (Zahlen je Art und Grund; die gescheiterten
einzeln, die ausgelassenen einzeln bei einem Filter oder bis 20 Stück), die Ansicht „Nicht aufgenommen“ der Seite
`papierkram ui` ebenso (`docs/ui.md`). Der Befehl frischt vorher den Index auf, damit Abgelegtes nicht mehr erscheint.

**Zwei Arten, ein Grundcode je Zeile:**

| Art | Code | Bedeutung |
|---|---|---|
| `gescheitert` (Gunnar wollte es ablegen, es ging nicht) | `zu_lang` | nicht teilbar: eine lange `.txt` oder eine einzelne Seite, die allein über der Ausgabegrenze eines Aufrufs liegt (siehe „Eingang“, Schritt 2) |
| | `zu_gross` | über den Grenzen der API (600 Seiten, etwa 23,6 MB, Bildgröße), über den Grenzen der lokalen Leser (60 MB) oder ein ZIP-Archiv über den Grenzen von `ZipLimits` (ein Eintrag für das Archiv) |
| | `nicht_lesbar` | Datei kaputt (auch PDFium kann sie nicht öffnen, nicht gesendet; mit `--lokal` wird sie ohne Abschrift abgelegt), von der API mit 400 abgelehntes PDF (nichts berechnet), Mail oder Ordner nicht lesbar (dann wurden seine Dateien nicht gesehen), ein Anhang, den der Mail-Index nennt, die Mail aber nicht mehr enthält („nicht in der Mail gefunden - die Mail hat sich seit dem Mail-Index geändert“: `papierkram mail index` ausführen und erneut starten), ein Mail-Gespräch, das `mailtexte` nicht lesen kann (auch bei der Namensprüfung: bleibt es unlesbar, steht es hier, siehe „Private Namen“) |
| | `passwort` | PDF mit Passwortschutz (erkannt von PDFium, siehe „Eingang“, Schritt 2), Office-Datei oder ZIP-Archiv mit Passwort; wird nie gesendet; Gunnar entfernt den Schutz und legt die Datei in den Eingang, oder legt sie mit `--lokal` ohne Abschrift ab |
| | `dateityp` | Typ wird hier nicht gelesen (`.rtf`, `.tiff`, `.eml`, `.7z`, `.xlsb`, Unbekanntes …; Abschnitt „Andere Dateitypen“); der Text der Zeile nennt, wie die Datei hineinkommt; aus Ordnern, Mail-Anhängen und ZIP-Mitgliedern |
| | `api_fehler` | nach einem bezahlten Aufruf gescheitert, oder wegen eines solchen früher nicht erneut gesendet (siehe „Bezahlt und gescheitert“) |
| | `bankunterlage` | als Bankunterlage abgelehnt, geht nie an die API; auch eine Tabelle, die nach Kontoumsätzen aussieht (nur mit `--lokal` ablegen, und nur auf Gunnars Wort) |
| | `nicht_versucht` | in einem echten Lauf nicht an die Reihe gekommen: Budgetstopp, `--limit` (bei `intake`, `mails` und `mailtexte`: „nicht versucht - --limit N erreicht“; eine Vorschau schreibt diese Zeilen nicht), Abbruch, wartet auf einen Zwilling, der scheiterte |
| | `fehler` | alles andere: Dateifehler, Ablagefehler ohne Zahlung, Unerwartetes (der Text nennt es); auch ein Dateifehler beim Bereitstellen einer Mail („Mail nicht bereitgestellt (…)“) oder eines Gesprächs („Gespräch nicht bereitgestellt (…)“): das ist die Zeile dieser einen Mail, der Lauf geht weiter |
| `ausgelassen` (eine Regel hat es mit Absicht ausgelassen) | `beipack` | AGB, Widerruf, Datenschutz nach Dateinamen (`[beipack]`); `--mit-beipack` nimmt es mit |
| | `absender` | Mail-Anhang eines ausgeschlossenen Absenders (`--ohne-absender`, `[mail] ohne_absender`) |
| | `zurueckgehalten` | von Gunnar zurückgehalten: ein Mail-Gespräch (`dokumente mailtexte`: `--ohne-id`, `--ohne-betreff`, `--ohne-absender`, `--ohne-konto` oder `[zurueckhalten]` in `regeln/mailtexte.toml`; die ganze Unterhaltung, nie an die API, lokal ablegbar mit `--nur-zurueckgehaltene --lokal`, ausgenommen ein Gespräch mit Mail eines gemeinsamen Postfachs, Griff `adresse`) oder ein Mail-Anhang, den `--ohne-anhang`/`--nur-anhang` ausließ |
| | `bild` | Mail-Bild, das nicht verlangt (`--bilder`: „Bild (nur mit --bilder)“) oder zu klein (`--bild-min-kb`) war; GIF und ICO (fast immer Logo oder Mail-Dekoration). Ein nicht verlangtes Bild ab `--bild-min-kb` wählt seine Mail aus, die Zeile kommt dann aus dem Mail-Index, die Mail wird nicht gelesen; kleinere Bilder und GIF/ICO wählen keine Mail aus |
| | `keine_unterlage` | Datei, die nie eine Unterlage ist (Code, Konfiguration, Programm, Schriftart, Signatur `.p7s`, Kontaktkarte, Geodaten) oder eine HTML-Seite mit weniger als 40 sichtbaren Zeichen; braucht nichts von Gunnar, kein Fehler, Exit-Code 0 (Abschnitt „Andere Dateitypen“) |
| | `entfernt` | von Gunnar entfernt: der SHA-256 steht im Vermerk `entfernt.toml` (Abschnitt „Entfernen“); nichts gelesen, nichts gesendet, kein Fehler; der Text nennt Tag, Grund und den Befehl zum Wiederzulassen |
| | `ausgeschlossen` | von Gunnar ausgeschlossen: der Ort (oder der Inhalt) steht im Vermerk `ausgeschlossen.toml` (Abschnitt „Ausschließen“); nicht geöffnet, nicht entpackt, nicht gesendet, nie erneut versucht (auch nicht mit `--nochmal`), kein Fehler; Text „von Gunnar ausgeschlossen am …: <Grund> - wieder zulassen: …“ |
| | `ordnermuster` | ein ausgeschlossener Ordner (`--ohne`, `[ordner] ausschluss`; **eine** Zeile je Ordner, Typ `ordner`, mit der Zahl der Dateien darin, die nicht gelesen wurden), eine ausgeschlossene oder ignorierte Datei (`temp_*` oder Punktname, auch im Eingang und in `lokal/`: „ignoriert (versteckt oder temp_*)“, einzeln, nicht gelesen; Ordner: eine Zeile), ein Unterordner des Eingangs, eine Verknüpfung oder Junction, die ein Ordnerlauf nicht verfolgt („Verknüpfung nicht verfolgt (Ziel …) - das Ziel selbst angeben“, Typ `ordner`), oder bei `uebernehmen` alles, was die Übernahme übergeht: ignorierte Namen und Unterordner in `akten/<bereich>/<akte>/dokumente/` und `_unsortiert/` (je Unterordner eine Zeile), der `dokumente/`-Ordner einer Akte mit ungültigem Schlüssel (eine Zeile), eine Datei direkt in `akten/<bereich>/` und eine Datei oder ein Ordner neben `dokumente/` außer `akte.toml` und `*.md` |

**Ohne Zeile bleiben nur diese Ausnahmen:**
- das Datenverzeichnis in einem Ordnerlauf: nur die Notiz im Bericht (gewollt, es wird nie gelesen);
- Hilfsdateien `desktop.ini`, `Thumbs.db`, `.gitkeep`, `.DS_Store`: im Eingang, in `lokal/`, bei `uebernehmen` still
  übergangen, in einem ZIP `.DS_Store`, `desktop.ini`, `Thumbs.db` und `__MACOSX/._*` (ein Ordnerlauf listet sie wie jeden ignorierten Namen als `ordnermuster`);
- bei `mails`: Bilder unter `--bild-min-kb`, GIF/ICO sowie Signaturen und Kontaktkarten in einer Mail, in der sonst
  nichts verlangt ist (nicht bei einer mit `--ids` genannten Mail);
- bei `mailtexte`: nicht ausgewählte Mails (z. B. `keine_regel`, Werbung, Massenabsender). Sie werden gezählt, nie als
  Zeile geführt, aber einzeln einsehbar: `papierkram dokumente mailtexte --nicht-ausgewaehlt [--grund CODE]` (siehe
  „Mail-Texte als Dokumente“); die Zählung steht am Ende von `nicht-aufgenommen` (JSON `mailtexte_nicht_ausgewaehlt`);
- im Archiv-Index: zwei Anhänge gleichen Namens **und** gleicher Größe in derselben Mail (die Restlücke unten);
- ein Lauf, der abbricht, bevor er etwas ansieht (Laufsperre belegt, Pfad abgelehnt, kein Mail-Index): keine Zeile,
  es wurde nichts gesammelt.

Wird ein Lauf mitten im Bereitstellen abgebrochen (Strg+C oder ein Fehler außerhalb einer einzelnen Mail), schreibt er
vorher, was er gesammelt hat; die bereitgestellten Quellen stehen als `nicht_versucht` auf der Liste, dann geht der Fehler weiter.

**Was eine Zeile enthält:** Name, Größe, Typ (Endung oder `ordner`), Art, Grund mit dem Text des Laufs, Fundort
(wie `[[herkunft]]`: bei einer Mail Datum, Absender, Betreff, Anhang, Message-ID, Nummer im Mail-Index; sonst Pfad und
Änderungszeit), erstes und letztes Sehen, die Zahl der **Versuche** (echte Läufe, die die Quelle unabgelegt sahen;
Vorschauen zählen nicht), die `id` (SHA-256, nur wenn die Datei gelesen wurde: ausgelassene und nie gezogene
Mail-Anhänge haben keine; Name und Größe kommen dann aus dem Mail-Index), den `eintrag` (SHA-256 des Schlüssels
unten: jede Zeile hat einen, derselbe Ort immer denselben; im Text die ersten 8 Zeichen, für `dokumente
ausschliessen`) und, was die API für denselben Inhalt
schon gekostet hat (Aufrufe und USD aus dem Gedächtnis „Bezahlt und gescheitert“, über den SHA-256). Eine Zeile steht
für einen Ort, nicht für einen Inhalt: der Schlüssel ist bei einer Mail `mail:<Message-ID>:<Anhang>` (ohne Message-ID
`#<Mail-Nr>`), bei einer Datei `datei:<Pfad>`, im Eingang `eingang:<Pfad>`; bei **jeder** Art bekommt ein zweiter
Ort gleichen Namens (zweiter Anhang gleichen Namens in derselben Mail nach der Reihenfolge im Mail-Index, ZIP-Mitglieder
gleichen Pfads oder nur in Groß-/Kleinschreibung verschieden) `#2` usw.; die erste Zeile bleibt ohne Suffix. Derselbe Ort ist immer dieselbe Zeile.

**Wie sie sich füllt:** am Ende jedes Laufs (auch eines abgebrochenen: das Aufschreiben steht in einem `finally`),
in einer Transaktion. Ein **echter Lauf** schreibt jede Quelle, die er prüfte oder vorab mit Grund ausließ und nicht ablegte, auch die nicht an die
Reihe gekommenen (`nicht_versucht`), und zählt einen Versuch. Eine **Vorschau** (`--dry-run`) schreibt nur, was auch
ohne Versuch feststeht: alle ausgelassenen Quellen und die Fehlschläge `zu_lang`, `zu_gross`, `nicht_lesbar`,
`passwort`, `dateityp`, `bankunterlage`, `api_fehler`; nie „wäre neu“, „wartet auf das Budget“ oder „Schlüssel
fehlt“, und sie zählt keinen Versuch. Es ist das **Einzige**, was eine Vorschau schreibt; sie nimmt dafür die
Laufsperre nur für den Moment des Schreibens. Ist sie belegt (ein anderer Archivlauf) oder die Datenbank belegt,
bleibt die Liste, wie sie war, und die Vorschau sagt es („Liste nicht aufgefrischt (…)“, JSON
`nicht_aufgefrischt_weil`); sie läuft weiter. Was eine Quelle vor dem Lauf auslässt (Ordnerlauf, Eingang,
Mail-Auswahl), reicht sie als Zeilen an `Intake.run` (`left_out`); die Ergebnisse je Datei kommen aus dem Lauf
selbst, der Grund einer Datei aus **einer** Zuordnung nach dem Typ der Ausnahme (`FailureReason`), nie nach dem
Wortlaut.

**Wie sie sich leert:** eine Zeile verschwindet, wenn die Quelle später abgelegt wird, auf jedem Weg: der Lauf sah sie
abgelegt (neu, „schon da“, Fassung), oder ihr SHA-256 liegt im Archiv, oder (ohne SHA-256, etwa ein nie gezogener
Mail-Anhang oder eine ausgeschlossene Datei) ihr Ort ist die Herkunft eines abgelegten Dokuments - bei einer
Mail und bei einer Datei nur, wenn der Schlüssel der einfache ist
(kein `#2` usw.) **und** die Größe gleich der des abgelegten Dokuments ist; eine Zeile ohne Größe bleibt sichtbar
(lieber eine Zeile zu viel als eine zu wenig). Restlücke: zwei Anhänge gleichen Namens **und** gleicher Größe in
derselben Mail; wird der zweite (`#2`) abgelegt, wird eine Zeile ohne SHA-256 des ersten mit ausgeblendet (umgekehrt
nicht). Beim Schreiben löscht ein Lauf nur nach genauem Schlüssel (was er selbst ablegte) und nach SHA-256; das
Ausblenden nach dem Ort geschieht nur beim Lesen (die Zeile bleibt in der Tabelle). So zeigt die Liste nie, was schon
im Archiv liegt. **Veraltete Zeilen bleiben:** eine gelöschte oder umbenannte Datei oder ein
Ordner, dessen Ausschluss entfernt wurde, steht weiter da, bis die Quelle abgelegt wird; es gibt keinen Befehl, der
eine Zeile von Hand entfernt. Was Gunnar nie haben will (etwa Anhänge von Phishing-Mails), schließt
`dokumente ausschliessen` aus: die Zeile bleibt, aber als `ausgeschlossen` (ausgelassen, kein Fehler; Abschnitt „Ausschließen“). Eine Zeile einer früheren Regel (etwa `dateityp` „anderer Typ“ für einen Mail-Anhang aus der
Zeit, als `mails` nur PDF und Bilder nahm) bekommt den heutigen Grund, sobald ein Lauf denselben Ort wieder ansieht; für
Mails geht das gezielt mit `dokumente mails --ids <Nummern>` (die Nummern stehen in `nicht-aufgenommen --json` unter
`herkunft.mail_id`): eine Vorschau macht aus Signaturen, Kontaktkarten und GIFs `ausgelassen`, ein echter Lauf legt die
heute lesbaren Typen ab.

**Nicht aus den Begleitdateien herstellbar:** was nicht im Archiv liegt, hat keine Begleitdatei, die Liste ist also
kein Spiegel, und `reindex` lässt sie unberührt. Sie stellt sich aber wieder her, weil die Quellen nie verändert werden
(außerhalb von `daten/inbox/` nie, im Eingang nur nach dem Ablegen): ein Lauf oder eine Vorschau über dieselben
Quellen erzeugt dieselben Zeilen neu - nur erstes Sehen, Versuche und der bezahlte Teil (`document_paid_failure`)
gehen mit der Datenbank verloren. Eine Datenbank, die noch nicht auf Migration 0202 steht, meldet „Tabelle fehlt“
(`NotFiledTableError`); die Seite zeigt dann „nicht verfügbar“.

### Bezahlt und gescheitert

Jeder Fehlschlag **nach einem bezahlten Aufruf** wird sofort je SHA-256 vermerkt (`document_paid_failure`): abgelehnt
(`abgelehnt`), an der Ausgabegrenze abgeschnitten (`abgeschnitten`), Antwort nicht lesbar (`antwort_unlesbar`),
Seiten fehlen (`unvollstaendig`), Ablage nach guter Antwort gescheitert (`ablage`), ein langes Dokument zwischen
zwei Aufrufen wegen des Budgets angehalten (`budget`, siehe „Kosten, Budget, parallele Aufrufe“) oder wegen eines
abgebrochenen Laufs (`abbruch`, siehe dort, „Abbruch des Laufs“), anderer Fehler nach
dem Aufruf (`sonstiges`). Bei mehreren Aufrufen für ein Dokument zählen die Aufrufe und Kosten aller. Gespeichert werden Grund und
Text, die Ausgabegrenze des letzten Aufrufs, die Zahl der bezahlten Aufrufe, die Summe der Kosten und erster und
letzter Fehlschlag. Nie für Dateien, die lokal bleiben.

- **Nicht erneut gesendet:** ein späterer Lauf sendet denselben Inhalt nicht noch einmal von selbst; die Datei steht
  als Fehler da („schon einmal an die API geschickt und bezahlt … nichts gesendet“), in der Vorschau unter „schon
  bezahlt und gescheitert“ (JSON `bezahlt_gescheitert`, zählt in `wuerde_scheitern`), auf der Liste als `api_fehler`.
  Ausnahme: ein **abgeschnittener** Aufruf wird von selbst wiederholt, sobald `[dokumente] max_output_tokens` über der
  Grenze liegt, die ihn abgeschnitten hat. Ein `budget`- oder `abbruch`-Halt wird nur mit `--nochmal` wiederholt (und höherem
  `--budget`).
- **`--nochmal`** (`intake`, `mails`, `uebernehmen`) sendet solche Inhalte mit Absicht wieder und **kostet wieder
  Geld**: wie jeder echte API-Aufruf nur auf Gunnars Anweisung. `dokumente transkribieren` ist ein ausdrücklicher
  Aufruf und fragt das Gedächtnis nicht.
- Die Zeilen sind bezahltes Geld und werden **nie automatisch gelöscht** (auch nicht, wenn die Datei später gelingt;
  dann verschwindet nur ihre Zeile auf der Liste) und nicht von `reindex` geleert. „Archiv bisher“ (Vorschau) rechnet
  sie ein und nennt den Anteil (JSON `archiv_bisher_gescheitert_usd`). Gelingt das Vermerken nicht, nennt der Bericht
  das mit „ACHTUNG“ (ein nächster Lauf würde die Datei noch einmal senden).

## Scan-Stapel (`papierkram scan lauf`)

Rohe Scanner-Einzüge (Seiten ohne Textebene, durcheinander, mit Trennzetteln zwischen den Haufen) verarbeitet die eigene Pipeline
`scan lauf`; sie ist in `docs/scan.md` beschrieben. Für das Archiv heißt das: Die Dokumente kommen über denselben Eingang
(`Intake`, mit mitgebrachter Abschrift, siehe „Der Eingang für alles“), tragen `art = "scan"` in `[[herkunft]]` und, wenn ein
Trennzettel bekannt ist, `bereich` und `bereich_text` (sonst `bereich_offen = true`, bis ein späterer Lauf den Zettel aufnimmt),
bei Auffälligkeiten einen `scan_hinweis`. Den Bereich zeigt `zeige`, filtern lassen sich `liste` und `suche` (`--bereich`,
`--bereich-offen`), von Hand ändert ihn `dokumente bereich`. Die Rohstapel bleiben in `daten/scan/roh/`.

## Kosten, Budget, parallele Aufrufe

Gilt für `intake`, `uebernehmen` und `mails`.

- **Vorschau:** `--dry-run` sendet nichts und legt nichts ab; geschrieben wird nur die Liste „nicht aufgenommen“
  (sichere Zustände, siehe dort). Sie nennt: Dateien, schon im Archiv, doppelt in
  diesem Lauf (gleicher Inhalt wie eine frühere Datei des Laufs: wird beim echten Lauf als `[[herkunft]]` am
  Dokument der ersten vermerkt), gleicher Text (als Fassung ohne API), neu mit Seiten und geschätzten Kosten, mit
  dem Budget wie viele hineinpassen (übersteigt die Schätzung den Deckel, sagt sie es und nennt `--budget USD`),
  Dateien, die scheitern würden (mit Grund; Exit-Code 1), schon bezahlt gescheiterte Dateien (nichts gesendet),
  als Kontoauszug abgelehnte Dateien, Dateien
  „ohne Textschicht - nicht auf Bankunterlage prüfbar“ (Anzahl und Seiten, Pfade mit `--ausfuehrlich`
  oder in JSON `ohne_textschicht`; siehe „Kontoauszüge gehen nie an die API“, Grenzen), die Dateien, die ein
  gemischter Bankordner „für die API freigegeben“ hat (Anzahl, je Datei mit `--ausfuehrlich`, JSON
  `aus_gemischtem_bankordner`; ebenda, Regel 4), übergangene Typen,
  ausgelassene Ordner je Muster mit Zahl der Ordner und Dateien (auch die übergangenen Punktordner wie
  `.venv`), das ausgelassene Beipack („Ausgelassen: Beipack (AGB, Widerruf, Datenschutz): N Datei(en)“, auch
  im echten Lauf; Namen mit `--ausfuehrlich`, in JSON `beipack_ausgelassen`; kein Fehler, Exit-Code
  unverändert). Dazu die Zeile „Archiv bisher: höchstens X USD“: die **gemessenen** Kosten aus den
  Begleitdateien (`[transkription] kosten_usd`, im Index `document.transcription_cost_usd`); nur bei API-Abschriften
  ohne diesen Schlüssel (ältere Begleitdateien) wird aus den Tokens gerechnet, die keine Cache-Anteile kennen, also
  Cache-Lesen zum vollen Eingabepreis (dort eine Obergrenze, etwa 20-25 % über der Rechnung); dazu die bezahlten
  Aufrufe, deren Datei nicht im Archiv liegt (die Zeile nennt den Anteil, JSON `archiv_bisher_gescheitert_usd`). Bei einem Ordnerbaum oder dem Mail-
  Rückstau **immer zuerst die Vorschau**.
- **Schätzung:** je Seite 3.850 Eingabe- und 1.420 Ausgabe-Tokens zum Preis des Modells (die gemessene
  61-Seiten-Probe). Ein langes PDF in `k` Aufrufen: jeder Aufruf sendet das ganze PDF, der erste schreibt es in den
  1-Stunden-Cache (doppelter Eingabepreis), die weiteren lesen es (Sonnet 5.5: ein Zwanzigstel), die Ausgabe fällt
  einmal an: Eingabe einer Kopie x (2 + Leseanteil x (k - 1)) plus Ausgabe (`ModelCatalog.ranged_cost`). Beispiele
  Sonnet 5.5: 40 Seiten in 2 Aufrufen 1,20 USD, 44 in 2 1,32, 83 in 3 2,52, 130 in 5 4,05 (Opus 5.5: 2,40 / 2,64 /
  5,04 / 8,10); die Vorschau nennt „geschätzt X USD in N Aufrufen (Seitenbereiche)“, dazu die Zeile „davon in
  Seitenbereichen …: N mit zusammen M Aufrufen, geschätzt X“ und, wo die Seitenzahl unbekannt ist, „Seitenzahl
  unbekannt, Kosten aus der Dateigröße geschätzt“; eine Datei zählt mindestens eine Seite, eine `.txt` nach Zeichen (3.000 je Seite). Sobald
  Aufrufe des Laufs gemessen sind, gilt je Seite der größere Wert aus Standard und beobachtetem Mittel.
  **Lokal gelesene Typen:** ein Aufruf nur für den Kopf, geschätzt aus einem festen Aufwand plus der Länge des
  gesendeten Texts (höchstens 60.000 Zeichen) und einer festen Ausgabe (`CostEstimate.header`, Konstanten in
  `HeaderPrompt`), mit dem Standardmodell etwa 0,03 bis 0,08 USD. Die Vorschau nennt je Datei „lokal gelesen, nur der Kopf
  über die API, geschätzt X USD“ und in der Summe „davon M lokal gelesen, nur der Kopf über die API …, geschätzt Y“;
  diese Aufrufe fließen nicht in den beobachteten Seitenpreis ein.
- **Budget:** kein Lauf ohne Deckel: ohne `--budget USD` gilt **10 USD je Lauf** (`RunBudget.DEFAULT_USD`,
  auch für `akten add`); mehr nur mit ausdrücklichem `--budget`. Vor jeder Datei muss gelten: gemessene Kosten
  plus reservierte Kosten der laufenden Aufrufe plus Schätzung der nächsten Datei <= Budget; sonst werden keine
  Dateien mehr abgeschickt, die laufenden Aufrufe werden abgewartet und abgelegt, und jede weitere Datei für die
  API steht als „wartet (Budget)“ da. Der Bericht sagt, wie weit der Lauf kam (JSON `budget_stopp`). Auch
  fehlgeschlagene Aufrufe kosten und zählen. Dubletten, Fassungen und lokale Dateien gehen auch nach dem Stopp
  noch ein. **Lange PDFs in mehreren Aufrufen:** die Schätzung des ganzen Dokuments wird vor dem ersten Aufruf
  reserviert; zwischen zwei Aufrufen fragt der Lauf: gemessen + reserviert für die anderen Dokumente + das größere
  von (Reservierung dieses Dokuments, bisher ausgegeben + Schätzung der restlichen Aufrufe) <= Budget. Ein
  Dokument, dessen Aufrufe so viel kosten wie geschätzt, läuft also immer durch; ein „Nein“ hält **dieses Dokument**
  an (bezahlter Fehlschlag `budget`, nichts gespeichert, nur mit `--nochmal` und höherem `--budget` erneut gesendet)
  und der Lauf sendet nichts mehr (JSON `budget_stopp`: „Budget X erreicht: <Datei> nach k Teilaufruf(en) für Y
  angehalten …“); der Rest wartet. Der nächste Lauf findet das Abgelegte über den Hash und macht weiter. Der Stopp liegt bei jedem
  `--parallel` auf derselben Datei. Überschreiten kann der Lauf den Deckel nur um die Abweichung der schon
  laufenden Aufrufe von ihrer Schätzung (gemessen bis etwa 2 USD bei `--parallel 3`, bis 5 USD bei 8): den
  Deckel ein paar USD unter die echte Grenze legen.
- **Parallel:** `--parallel N` (1 bis 8, Standard 3) gleichzeitige API-Aufrufe. Nur der Aufruf läuft in den
  Arbeitern; Ablegen, Begleitdatei, Index, Löschen der Quelle und DB laufen auf dem Hauptfaden, eine Datei nach
  der anderen, der Bericht in geplanter Reihenfolge. Derselbe Hash ist nie zweimal unterwegs (ein Zwilling
  wartet auf seinen Vorgänger; scheitert der, steht er als „wartet (auf eine andere Datei)“ da).
- **Wiederholung bei Überlastung:** Antwortet die API mit 429, 5xx/529 oder bricht die Verbindung ab, wird der
  Aufruf bis zu fünfmal wiederholt, mit wachsender Pause (2 s, verdoppelt, höchstens 60 s, mit Zufallsanteil);
  nach einem 429 pausieren alle Arbeiter gemeinsam. JSON: `wiederholungen`.
- **Abbruch des Laufs:** 401/403 (Schlüssel), fünf API-Fehler in Folge (Guthaben aufgebraucht, Ausfall; nur
  Dateien für die API zählen, jede andere Antwort setzt die Reihe zurück) und Strg+C. Die laufenden Aufrufe
  werden trotzdem eingesammelt und abgelegt; alles Unfertige steht als „nicht versucht“ (auch auf der Liste „nicht aufgenommen“), Exit-Code 1.
  Ein langes Dokument in Seitenbereichen beendet den Aufruf, den es gerade macht (bezahlt, nie abgeschnitten), und
  hält dann an: nichts gespeichert, die Quelle bleibt, die bezahlten Aufrufe werden vermerkt (bezahlter Fehlschlag
  `abbruch`), erneut gesendet wird nur mit `--nochmal`. Ein **zweites** Strg+C beendet den Lauf erst, wenn die noch
  laufenden Aufrufe geantwortet haben (sie sind bezahlt und nicht abbrechbar): jede Antwort wird normal abgelegt oder
  als bezahlter Fehlschlag vermerkt, kein bezahlter Aufruf geht verloren und keiner wird doppelt bezahlt; weitere
  Strg+C währenddessen zählen nicht. Der Laufbericht wird dann nicht mehr gedruckt (Protokoll und die Liste „nicht
  aufgenommen“ zeigen den Stand).
- Die Grenzen der API (Größe, Seiten) werden nur für Dateien geprüft, die wirklich gesendet werden: eine zu
  große Datei mit gleichem Text wie ein Archivdokument ist als Fassung kein Fehler.

## Kontoauszüge gehen nie an die API

Der Eingang des Archivs ist von dem der Bankimporte getrennt; trotzdem können Kontoauszüge in Ordnerbäumen
und Mail-Anhängen stecken. Fünf Regeln (und eine ausdrückliche Ausnahme, siehe unten) halten sie von der API fern (`intake/bank_statement_guard.py`,
`intake/bank_copies.py`); für die lokal gelesenen Typen (Tabellen, Office, XML …) und ZIP-Mitglieder kommt davor
`BankRule` (`intake/bank_rule.py`, Abschnitt „Andere Dateitypen“): eine abgelehnte Datei heißt ebenfalls `bankunterlage`
und geht nur mit `--lokal`. `BankRule` steht überall dort, wo der Wächter steht (Planer, letztes Tor, Neu-Transkription, Übernahme).

1. **Bankordner (ganz gesperrt):** die Datei liegt unter einem Ordner, dessen Name zu `[ordner] bankunterlagen`
   in `regeln/archivquellen.toml` passt (jeder Pfadteil des angegebenen und des aufgelösten Pfads; NFC,
   Groß-/Kleinschreibung egal, `fnmatch` mit `*` und `?`). Abgelehnt ohne Lesen, Grund „liegt unter dem
   Bankordner '…' (ganz gesperrt …)“. Für Ordner, in denen nur Auszüge liegen.
2. **Banking erkennt ihn:** nur über die Klassen von `banking`. Ein PDF mit Textebene: `LayoutDetector` findet
   einen Parser, oder er meldet einen Auszug in unbekanntem Layout (beides: Kontoauszug); „kein Kontoauszug“
   lässt die Datei durch; jeder andere Fehler beim Prüfen lehnt ab (im Zweifel gesperrt, mit Fehlertext). Eine
   `.txt`: ein CSV-Importer erkennt sie, oder die erste Zeile ist der alte Sparkasse-Kopf.
3. **Verdacht (`StatementSuspicion`)** für Banken, die `banking` nicht kennt, und für Scans ohne Textebene:
   - **Dateiname:** der Name der Datei (bei einem Mail-Anhang auch der Anhangname; Groß-/Kleinschreibung egal,
     Umlaute auch als ae/oe/ue, Leerzeichen, `_`, `-`, `.` zählen nicht) enthält „Kontoauszug“, „Kontoauszüge“,
     „Kontoabschluss“, „Rechnungsabschluss“, „Umsatzübersicht“, „Umsatzliste“, „Umsatzanzeige“, „Umsätze“,
     „Kontoübersicht“, „Finanzstatus“, „Finanzreport“, „Depotauszug“, „Depotübersicht“, „Depotaufstellung“,
     „Kreditkartenabrechnung“, „Account Statement“, „Bank Statement“ oder „Statement of Account“;
   - **Textebene, alle Seiten** (nicht nur die erste - ein Auszug hinter einem Anschreiben oder einer leeren
     Seite): ein Titel („Kontoauszug“, „Umsatzübersicht“, „Kontoumsätze“, „Depotauszug“, „Finanzstatus“,
     „Rechnungsabschluss“, „Kontoabschluss“, „Kreditkartenabrechnung“, „account statement“ …) **und** ein Konto
     (IBAN, „Konto-Nr“, „Kontonummer“, „Depotnummer“, „Kartennummer“, „Darlehensnummer“, „account number“ …)
     **und** ein Stand („Kontostand“, „Saldo“, „Kurswert“, „Depotwert“, „Restschuld“, „balance“ …).
   Die Meldung heißt „sieht nach einem Kontoauszug aus (Grund) - geht nie an die API; nur mit --lokal
   ablegen“. Ein Fehler beim Prüfen lehnt ebenso ab. Ein Bankbrief oder eine Rechnung, die nur eines davon
   nennt (etwa die IBAN des Absenders in der Fußzeile), geht durch.
4. **Gemischter Bankordner:** die Datei liegt unter einem Ordner, dessen Name zu `[ordner]
   bankunterlagen_gemischt` passt (gleicher Vergleich wie Regel 1): Auszüge **und** andere Papiere
   (Bankbriefe, Finanzierungsangebote, Rechnungen). Jede Datei wird am Inhalt geprüft - die Regeln 2 und 3
   wie überall, dazu: **was sich nicht prüfen lässt, wird abgelehnt** (Grund „liegt im gemischten Bankordner
   '…' … und lässt sich nicht als Kontoauszug ausschließen (…)“): jeder Typ außer PDF (Bilder, `.txt`/CSV,
   Tabellen, Office-Dateien, HTML, XML, ZIP-Archive, alles andere; ohne Lesen - die lokal gelesenen Typen
   gehen dort also auch nicht mit `BankRule` durch), ein PDF, das der lokale Leser nicht öffnet, ein PDF mit
   einer Seite ohne Textebene (eine wirklich leere Seite - kein Text, kein Bild, keine Zeichnung - ist kein Grund), ein PDF mit
   einer **Scan-Seite** mit weniger als 40 Wörtern Textebene (`PaperShape.MIN_WORDS_PER_PAGE`; Grund „Seite N
   ist ein Scan mit zu wenig Text zum Prüfen“ - etwa nur die Fußzeile der Scan-App), ein unlesbares oder
   passwortgeschütztes PDF. Scan-Seite heißt: Rasterbilder bedecken mindestens **die Hälfte** der Seitenfläche
   (`ScanPageProbe.MIN_COVERAGE` = 0,5; Bildflächen auf die Seite beschnitten und addiert). Eine digital
   erzeugte Seite mit wenig Text (kurzes Anschreiben, zweite Seite eines Angebots) ist prüfbar: ihre Textebene
   ist alles, was sie zeigt. Lassen sich die Bilder einer Seite nicht lesen, wird die Datei abgelehnt. Nur ein Text-PDF, das die Prüfung besteht, geht wie
   jedes andere Dokument an die API. Das Muster `*kontoausz*` ist absichtlich weit (echte Ordner heißen
   „kontoauszügge matchen“ u. ä.). Liegt eine Datei unter Ordnern beider Listen, gilt Regel 1. Liegt
   **in einem ZIP-Archiv** ein Mitglied unter einem Ordner, der zu `bankunterlagen_gemischt` passt, wird es
   abgelehnt, welcher Typ es auch ist (auch ein PDF): entpackt liegt es nicht mehr in dem Ordner, den die
   Prüfung je Datei braucht.
5. **Gleiche Bytes:** geprüft wird der Inhalt, nicht nur der Pfad. Bei einem Ordnerlauf werden zuerst alle
   Dateien bestimmt, die als Bankunterlage abgelehnt werden (jede Datei unter einem ganz gesperrten
   Bankordner; aus einem gemischten Bankordner die abgelehnten - dafür werden sie vorab gelesen), und
   gehasht; eine Datei anderswo mit demselben SHA-256 wird abgelehnt („Kopie einer Bankunterlage“). Eine
   Kopie einer Datei, die ein gemischter Ordner freigibt, wird **nicht** abgelehnt. Ebenso abgelehnt wird jede
   Quelle (Ordner, Eingang, Mail-Anhang), deren SHA-256 der einer Datei ist, die der Bankimport gespeichert hat
   (über `BankingRepository.import_file_by_sha`).

Geprüft wird im ersten Durchgang für jede Quelle, die an die API ginge (alle Wege), ein zweites Mal im
letzten Tor (`Intake.transcriber_for`) und bei `dokumente transkribieren`. Eine abgelehnte Datei ist ein
benannter Fehler dieser Datei (`kontoauszug_abgelehnt`; in der Vorschau „würde scheitern“), der Lauf geht
weiter; sie lässt sich nur mit `--lokal` ablegen (Textebene, sonst ohne Abschrift) - oder Gunnar gibt sie
ausdrücklich frei (siehe „Ausnahme“ unten). Auf der Liste „nicht aufgenommen“ steht sie
mit Grund `bankunterlage`; der Text nennt, welche Regel griff (ganz gesperrter Bankordner, als Kontoauszug
erkannt, gemischter Bankordner nicht prüfbar, Kopie).

**Was ein gemischter Ordner freigibt**, nennt die Vorschau als eigene Gruppe „aus gemischten Bankordnern für
die API freigegeben“ mit Zahl und - mit `--ausfuehrlich` oder bis 40 Dateien - jeder Datei einzeln; JSON:
`aus_gemischtem_bankordner` (Liste der Quellen) und je Datei `gemischter_bankordner` (das Muster). Diese Liste
vor dem echten Lauf lesen.

**Ausnahme: von Gunnar freigegebene Bankunterlagen.** In `regeln/archivquellen.toml` steht der Pflichtschlüssel
`[freigabe] bankunterlagen_sha256` (die leere Liste ist der Normalfall). Eine Datei, deren SHA-256 dort steht,
lehnt **keine** Bankregel ab - Bankordner, gemischter Bankordner, vom Bankimport erkannt, sieht aus wie ein
Auszug, Kopie (auch einer vom Bankimport abgelegten Datei), `BankRule` für Tabellen und Exporte -, sie geht den
normalen Weg; Budget, Grenzen, Beipack und alles andere gelten wie sonst. Es zählt nur der Inhalt, nie Name oder
Ordner: jede Kopie mit denselben Bytes ist ebenso freigegeben, und eine freigegebene Datei macht ihre Kopien
anderswo nicht zu „Kopien einer Bankunterlage“. Entschieden wird an **einer** Stelle (`BankRule._decide` fragt
`intake/bank_release.py`), nicht in jeder Regel; ein ZIP-Mitglied unter einem Bankordner **im** Archiv lässt sich
vor dem Entpacken nicht hashen und bleibt abgelehnt (erst entpacken). Vorschau und Lauf nennen jede solche Datei
mit Pfad als eigene Gruppe „von Gunnar freigegebene Bankunterlage“ (JSON: `freigegebene_bankunterlagen`, je Datei
`freigegebene_bankunterlage`); ihre Begleitdatei bekommt oben die Kommentarzeile `# von Gunnar freigegebene
Bankunterlage: trotz Bankregel an die API (…), <Datum>` (auch bei `dokumente transkribieren`). Ein Eintrag, der
keine 64 Hex-Zeichen hat, oder ein fehlender Schlüssel hält jeden Lauf an. **Eintragen:** die SHA-256 der Datei
bilden (PowerShell `Get-FileHash <datei>`), als Text in die Liste schreiben, dahinter als Kommentar Datum und
Anlass, dann `papierkram dokumente intake <datei> --dry-run --ausfuehrlich` (die Gruppe muss sie nennen) und erst
dann ohne `--dry-run`. **Agenten tragen nur auf Gunnars ausdrückliche Anweisung für benannte Dateien ein** - nie
eine Datei, weil sie abgelehnt wurde, nie einen ganzen Ordner.

**Grenzen:** `banking` kennt nur Sparkasse-Layouts; für andere Banken trägt allein die Regel 3, ein reines
Stichwortverfahren (ein Fehlalarm lässt sich mit `--lokal` ablegen). Ein **Scan ohne Textebene** ist am
Inhalt nicht erkennbar: für ihn zählen nur der Ordnername, der Dateiname und die gleichen Bytes (Regeln 1, 3,
4 und 5; im gemischten Bankordner wird er abgelehnt). Ebenso ein **PDF, das der lokale Leser nicht öffnet**, aber
an die API gehen darf (siehe „Eingang“, Schritt 2): Regel 2 entfällt für es, es wird außerhalb gemischter
Bankordner nicht abgelehnt, nur weil sich sein Inhalt nicht prüfen lässt; die Regeln 1, 3, 4 und 5 gelten.
Ein Scan, dessen Textebene nur eine Fußzeile der Scan-App ist, hat zwar Text auf jeder Seite, doch Regel 3
sieht nur diese Fußzeile: außerhalb gemischter Bankordner geht er wie bisher durch; in einem gemischten
Bankordner wird er abgelehnt, wenn das Seitenbild mindestens die Hälfte der Seite bedeckt (Regel 4, „Seite N
ist ein Scan mit zu wenig Text zum Prüfen“). Ein kleineres Bild mit wenig Text gilt als digital erzeugte Seite
und geht durch. Die Vorschau führt
solche Dateien als eigene Gruppe „ohne Textschicht - nicht auf Bankunterlage prüfbar“ (PDFs mit mindestens einer
Seite ohne Textebene, PDFs, die der lokale Leser nicht öffnet, Bilder; mit Zahl, Seiten und Pfaden): Gunnar sieht vor dem echten Lauf, was davon an die
API ginge. Bankordner gehören deshalb in `regeln/archivquellen.toml`.

## Dubletten und Fassungen

Drei Stufen, immer in dieser Reihenfolge, die ersten beiden vor dem ersten API-Aufruf:

1. **Gleicher Hash** (`sha256`): schon im Archiv, nur der Fundort kommt dazu (siehe „Herkunft“).
2. **Gleicher Text:** `TextFingerprint.of` bildet aus der lokalen Textebene (ohne Seitenmarken, NFKC,
   kleingeschrieben, ohne jeden Leerraum, damit Zeilenumbrüche und Silbentrennung nichts ändern) einen
   SHA-256, wenn mindestens 200 Zeichen bleiben. Hat ein archiviertes Dokument (oder eine frühere Datei
   desselben Laufs) denselben `textabdruck` **und ist es sicher dasselbe Papier**, geht **kein API-Aufruf**
   raus: die Datei wird als Fassung abgelegt. Sicher heißt: gleiche Seitenzahl, **jede** Seite beider Dateien
   hat eine Textebene, die Textebene beider ist **gehaltvoll** (im Mittel mindestens 40 Wörter je Seite,
   `PaperShape.MIN_WORDS_PER_PAGE`, Seitenmarken nicht gezählt - eine bloße Fußzeile der Scan-App auf jeder
   Seite beweist nichts), gleiche Anmerkungen und Formularfeldwerte, und kein `nicht_fassung_von` trennt die
   Datei vom Treffer oder von einem Dokument seiner Gruppe. Sonst (ausgefülltes Formular, Brief plus
   Bildseiten, Scan mit Fußzeile der Scan-App, …) geht sie den normalen Weg über die API; der Hinweis nennt
   den Grund („gleicher Text wie …, aber … - normaler Weg“). Die Abschrift der Fassung ist die lokale
   Textebene (`quelle = "lokal"`); vom Hauptdokument übernommen werden nur die beschreibenden Felder
   (`datum`, `absender`, `titel`, `zusammenfassung`, `betrag_cent`, `referenzen`), **nicht** Schlagwörter,
   Akten, Fristen, Fälligkeit, Handlungsbedarf oder Erledigt/Bezahlt (Listen zeigen die Gruppe beim Lesen
   zusammen, siehe „Fassung“), dazu `fassung_von`, `textabdruck`, `herkunft`. Ist eine der beiden Dateien
   `nur_lokal`, ist es auch die Fassung. Ist der Treffer selbst eine
   Fassung, gilt sein Hauptdokument; ist das Hauptdokument in diesem Lauf nicht abgelegt worden (Fehler,
   Budget), wartet die Datei. Der Bericht nennt es „als Fassung abgelegt“ (JSON `fassung_von`).
3. **Dasselbe Papier, anderer Text** (Scan neben dem PDF-Original, neu gedruckt, anders gespeichert): der
   Abgleich `VersionMatcher`. Nach dem Ablegen wird nur **aufgelistet**; verknüpft wird nur von Hand
   (`dubletten verknuepfen`, siehe unten). Auch `dubletten suchen` listet nur.

**Fassung.** Das Dokument, das `fassung_von` nennt, ist eine Fassung des Hauptdokuments. Eine Verknüpfung ist
**nur ein Zeiger**: gespeichert wird `fassung_von` in der Begleitdatei der Fassung (und `nicht_fassung_von`, wo
Gunnar „nicht dasselbe“ entschieden hat). Nichts wird zwischen den Begleitdateien kopiert, nichts gelöscht: jede
Datei behält ihre Schlagwörter, Akten, Fristen, ihren Handlungsbedarf und ihr `erledigt`/`bezahlt`. Was die
Listen für das Papier zeigen, wird beim Lesen berechnet; `trennen` stellt daher den Zustand vor dem Verknüpfen
genau wieder her (nur `nicht_fassung_von` kommt dazu).

- **Hauptdokument:** ein Original mit Textebene (hat einen `textabdruck`) geht vor einem Scan; bei Gleichstand
  das früher eingegangene, dann die kleinere `id`. Ein vorhandenes Hauptdokument bleibt, außer es ist ein Scan
  und ein Original kommt dazu. Von Hand bleibt das genannte Hauptdokument. Eine Fassung zeigt nie auf eine
  Fassung: Ketten werden beim Verknüpfen verflacht. Die Begleitdatei des Hauptdokuments wird nur geschrieben,
  wenn es selbst ein `fassung_von` verliert (oder mit `--trotzdem` ein `nicht_fassung_von`).
- **Gezeigt wird das Papier einmal**, über das Hauptdokument mit „(+N Fassung/en)“: `liste`, `suche`,
  `liste --offen`, `fristen`, die Zahlen und Fristen von `akten list` und die Fehlliste der Akten.
  - **Schlagwörter und Akten** sind die Vereinigung aller Dateien des Papiers: ein Schlagwort oder eine Akte
    einer Fassung findet das Papier in `liste --tag/--akte`, `suche --tag` und den Akten; die Listenzeile zeigt
    alle Schlagwörter (JSON `papier_tags`, `papier_akten`; `tags`, `akten` sind die der Datei).
  - **Fristen:** jede Datei hat ihre eigenen Einträge mit ihrem eigenen `erledigt`/`bezahlt`. Je Art (Frist,
    zu tun, fällig) zeigt `fristen` den offenen Eintrag mit dem frühesten Datum aus allen Dateien des Papiers
    und nennt die Datei, die ihn trägt (bei einer Fassung „(Fassung von …)“, JSON `hauptdokument`) - dort wird
    er abgehakt. `erledigt` oder `bezahlt` auf einer Datei schließt **nie** den offenen Eintrag einer anderen;
    ist danach noch einer offen, erscheint er. Ist nichts offen, zeigt `--alle` den Eintrag des Hauptdokuments.
    Das Papier ist offen (`liste --offen`), solange eine seiner Dateien offen ist. Die Zu-tun-Liste des
    Eingangs nennt, was jede abgelegte Datei selbst trägt.
  - Ein Treffer in der Abschrift einer Fassung zeigt das Hauptdokument (`gefunden_in_fassung` in JSON).
    `--mit-fassungen` bei `liste` und `suche` zeigt und filtert jede Datei für sich.
  - `zeige` und Nachschlagen über `id` oder Dateiname finden auch Fassungen. `tag` und `akte` wirken immer
    auf die genannte Datei, auch auf eine Fassung; fehlt beim Entfernen ein Schlagwort oder eine Akte, das nur
    eine andere Datei des Papiers trägt, nennt die Ausgabe diese Datei.
- **Ungültige Verweise:** ein `fassung_von`, das auf kein indiziertes Dokument oder auf eine weitere Fassung
  zeigt, ist ein Problem von `reindex` (Art `fassung`); das Dokument erscheint dann einzeln.

**Abgleich (`VersionMatcher`)**, bewusst vorsichtig. **Sicher dasselbe Papier** (so gelistet, mit dem Befehl zum
Verknüpfen; verknüpft wird nur von Hand) ist ein Paar nur, wenn **alles** gilt:
- die Abschriften sind fast gleich: Wortähnlichkeit (Dice) >= 0,95, jede hat mindestens 40 Wörter, und kein
  Wort ist **ersetzt** - Wörter nur auf einer Seite (Eingangsstempel, handschriftliche Notiz) sind erlaubt, ein
  Wort auf jeder Seite, das kein Lesefehler des anderen ist, nicht (Lesefehler: höchstens ein Zeichen je
  angefangene 8 Buchstaben, „Kundenserv1ce“ = „Kundenservice“; Zahlen nie) - etwa ein anderer Empfänger oder
  „Zahlungserinnerung“ statt „Rechnung“;
- die Zahlen stimmen: alle Zahlen der einen Abschrift stehen in der anderen (Zahl = Ziffernfolge mit inneren
  Trennzeichen, ab 2 Ziffern: volle Daten wie `01.10.2026`, Beträge wie `39,99`, Rechnungsnummern), und
  mindestens 3 sind gemeinsam;
- nichts, was beide angeben, widerspricht sich: Absender (gefaltet ohne Rechtsform; gleich oder ein Name ganz
  im anderen), Dokumentdatum, Betrag, `faellig`, `frist`, Seitenzahl (`seiten`, sonst die Seitenmarken der
  Abschrift; unbekannt auf einer Seite = nicht sicher), die Art aus Titel und ersten Zeilen (Mahnung,
  Erinnerung, Gutschrift, Korrektur, Storno), und jede Referenz jeder Seite steht in den Referenzen oder im
  Text der anderen;
- beide haben Absender und Dokumentdatum - außer der `textabdruck` ist gleich (dann zählen auch weniger als 3
  gemeinsame Zahlen nicht als Zweifel).

Gegen die Gegenbeispiele der Prüfung getestet (zwei Bestellungen eines Tages, Zahlungserinnerung zur Rechnung,
Gutschrift, Rechnungskorrektur, Jahresrechnungen mit gleichem `datum`, zwei Verträge eines Versicherers, ein
Brief an zwei Personen, zwei Fahrkarten, zwei Kassenbons): keines gilt als sicher. Scan gegen Original (Tests;
Probelauf: Text 98-100 %, Zahlen 100 %) gilt als sicher; ebenso ein Scan mit handschriftlicher Notiz.

**Mögliche Dublette** (nur gelistet): gleicher Absender, gemeinsame Referenz oder gleicher
`textabdruck`, **kein** nachgewiesener Unterschied (zwei verschiedene Daten, zwei verschiedene Beträge,
widersprüchliche Referenz), Wortähnlichkeit und Zahlenähnlichkeit (Jaccard) je >= 0,80, aber eine Bedingung
von „sicher“ fehlt - der Grund steht dabei („andere Zahlen (…)“, „nur eines ist erinnerung“, „Datum fehlt“, …).
Monatsrechnungen mit gleichem Layout (anderes Datum, andere Nummer) werden nie vorgeschlagen (getestet). Paare in derselben Gruppe oder mit `nicht_fassung_von` werden nie verglichen. Gemessen mit 2.050
erfundenen Dokumenten: Auflistung 4,3 s (davon 1,5 s Indexauffrischung), `suchen` 6,4 s.

**Befehle** (`papierkram dokumente dubletten`):
- `[liste] [--json]`: verknüpfte Gruppen, sichere noch nicht verknüpfte und mögliche Paare, je Paar mit den Befehlen.
- `suchen [--dry-run] [--json]`: das ganze Archiv; ergänzt fehlende `textabdruck` aus den Originalen (nur
  Originale, ein Scan ohne Textebene wird bei jedem Lauf neu gelesen; das ist das Einzige, was es schreibt) und
  listet sichere und mögliche Paare, je mit dem Befehl `papierkram dokumente dubletten verknuepfen <haupt> <fassung>`
  und `trennen <a> <b>` (das Hauptdokument ist gewählt wie unter „Hauptdokument“); **verknüpft nichts**.
  `--dry-run` schreibt auch keinen Textabdruck. Exit-Code 0. Verknüpft wird nur mit `verknuepfen` (und im Eingang
  für textgleiche Dateien, Stufe 2).
- `verknuepfen <haupt> <fassung> [--trotzdem]`: von Hand verknüpfen; `--trotzdem` auch ein Paar, das als
  verschieden vermerkt ist (die Einträge zwischen den Gruppenmitgliedern werden dann entfernt).
- `trennen <a> <b>`: ein verknüpftes Paar lösen und „nicht dasselbe“ in `nicht_fassung_von` der Fassung
  vermerken; bei einem noch nicht verknüpften Paar wird nur das vermerkt (in der Begleitdatei von `a`). Zwei
  Fassungen desselben Hauptdokuments ergeben einen benannten Fehler.

Am Ende jedes echten Eingangs (auch `mails` und Ordnerläufe) läuft der Abgleich für die neu abgelegten
Dokumente (`VersionLinker.after_intake`) und **listet nur**: der Bericht nennt sichere und mögliche Paare als
Hinweis (JSON `fassungen`: `hinweis`, `sicher_noch_nicht_verknuepft`, `moegliche_dubletten`, je Paar `befehle` mit
`verknuepfen` und `trennen`; ein Schlüssel `verknuepft` gibt es nicht), geschrieben wird nichts. `dubletten --json`
hat dieselbe Form. Ein Fehler dabei wird eine Zeile im Bericht (`fassungen.fehlgeschlagen`), der Bericht
des Laufs geht nie verloren. `zeige --json` hat `fassungen` (ids) und `verknuepfungen`; `liste`/`suche` in JSON
haben `herkunft`, `textabdruck`, `fassung_von`, `nicht_fassung_von`, `hauptdokument`, `anzahl_fassungen`,
`papier_tags`, `papier_akten`; `fristen --json` hat `hauptdokument` (die id des Hauptdokuments, wenn der Eintrag
von einer Fassung stammt).

`VersionListing` (aus `VersionLinker.listing`, auch die Seite `papierkram ui` nutzt es) liest, was `dubletten liste` zeigt, aus
dem Index allein und schreibt nichts: `groups()` (Hauptdokument mit gültigen Fassungen), `invalid()` und `report()`
mit den Paaren über das ganze Archiv. `report(progress)` ruft `progress(erledigt, gesamt)` auf: erst mit `gesamt = None` für
die vorgeprüften Paare (alle 2000), dann für die verglichenen Texte (alle 25); löst der Aufruf eine Ausnahme aus, bricht
die Berechnung ab (so hält die Seite eine laufende Berechnung beim Beenden an).

## Mail-Anhänge ablegen (`papierkram dokumente mails`)

Ein Schritt statt `mail extract` plus `intake`: wählt Mails im Mail-Index, zieht ihre Dokument-Anhänge und legt
sie durch dieselbe Pipeline ins Archiv.

```
papierkram dokumente mails [wörter…] [--fts X] [--from TEIL] [--subject TEIL] [--since D] [--until D]
  [--account A] [--folder F] [--class K] [--level hoch|mittel] [--alle-mails] [--ids ID…] [--bilder]
  [--bild-min-kb N] [--ohne-absender TEIL]… [--ohne-anhang MUSTER]… | [--nur-anhang MUSTER]… [--mit-beipack] [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N]
  [--budget USD] [--parallel N] [--dry-run] [--ausfuehrlich] [--json]
```

- **Auswahl:** Standard sind die Dokument-Anhänge der finanzrelevanten Mails (Vorfilter wie `mail search --finance`,
  `docs/mail.md`): PDF, `.txt`, alle lokal gelesenen Typen und ZIP-Archive (Typentabelle, Abschnitt „Andere
  Dateitypen“). Eine Mail wird gewählt, wenn ein Anhang gewollt ist, Beipack ist oder von einem nicht unterstützten oder
  unbekannten Typ (er steht dann mit dem Hinweis als `dateityp` auf der Liste, aus dem Index), oder ein Bild, das nicht
  verlangt ist (kein `--bilder`), aber mindestens `--bild-min-kb` groß ist (Zeile `bild`, ebenfalls aus dem Index, die Mail wird
  nicht gelesen), auch mit `--ids`; Mails, deren Anhänge alle bewusst ausgelassen sind (Logos, Signaturen, Kontaktkarten),
  nur kleine Bilder oder nur GIF/ICO haben, werden nicht gelesen und hinterlassen keine Zeilen auf der Liste - außer
  einer mit `--ids` genannten Mail: sie wird mit jedem Anhang beurteilt, die ausgelassenen bekommen ihre Zeile mit dem
  heutigen Grund (nichts davon wird gelesen). So frischt `--ids` auch Zeilen einer früheren Regel auf (Abschnitt
  „Nicht aufgenommen“, „Veraltete Zeilen“). Ein
  gewollter Anhang, den der Mail-Index nennt und die Mail nicht mehr enthält, steht als `nicht_lesbar`
  auf der Liste. `--alle-mails` hebt den Vorfilter auf. Die Filter (Wörter, `--fts`, `--from`, `--subject`,
  `--since`, `--until`, `--account`, `--folder`, `--class`, `--level`) gelten wie bei `mail search`. `--ids`
  nimmt genau diese Mails (IDs aus `papierkram mail search`) und erlaubt keinen weiteren Suchfilter. Gelöschte
  Mails nimmt die Suche nie, `--ids` nimmt sie. `--bilder` nimmt auch JPEG und PNG ab `--bild-min-kb` (Standard
  30, 1 kB = 1000 Byte; kleinere sind meist Logos). Ein Anhang ohne bekannte Endung, aber mit bekanntem Inhaltstyp
  (PDF, JPEG, PNG, Office, OpenDocument, CSV, HTML, ICS, ZIP …; `FileTypes.CONTENT_TYPES`) bekommt die Endung in der
  Zwischenablage. Ausgelassene Anhänge stehen in den Gruppen „keine Unterlage“ (Code, Signaturen …; `keine_unterlage`),
  „Grafik (Logo, Dekoration)“ (GIF/ICO; `bild`), „anderer Typ“ (`dateityp`, mit dem Hinweis der Tabelle), „Bild (nur mit
  --bilder)“ und „kleines Bild“. Ein ZIP-Anhang wird beim Lauf entpackt (Abschnitt „Andere Dateitypen“); die Herkunft
  seiner Mitglieder ist `anhang = "<Archiv>!/<Mitglied>"`.
- **Absender auslassen:** `--ohne-absender TEIL` (mehrfach) und `[mail] ohne_absender` in
  `regeln/archivquellen.toml`: Teil der Adresse (nie des Anzeigenamens, Groß-/Kleinschreibung egal), gilt
  auch mit `--ids`. Das sind Firmenadressen, nie Privatpersonen; deren Anhänge werden nicht einmal gelesen (sie stehen als `absender` auf der Liste „nicht aufgenommen“).
- **Adressen auslassen:** Mails von oder an eine Adresse aus `[mail] ohne_adresse` (`regeln/archivquellen.toml`: ganze
  Adressen gemeinsamer Firmenpostfächer) werden wie ein ausgeschlossener Absender übergangen (gezählt, `mails_adresse_ausgeschlossen`;
  die gewollten Anhänge stehen als `absender` auf der Liste, der Text nennt die Adresse) - auch mit `--lokal` und `--ids`;
  nie archiviert, nie gesendet. Maßgeblich sind Absender, An und Cc, wie der Mail-Index sie hält (dieselbe Adressabfrage wie
  `dokumente entfernen --mail-adresse`); Bcc ist nicht im Index, ein Empfänger nur in Bcc wird nicht erkannt. `dokumente mailtexte` wendet dieselbe Regel an.
- **Ordner ohne Post:** eine Mail, deren **jede** lebende Kopie in einem Ordner aus `[mail] ohne_ordner`
  (`regeln/archivquellen.toml`: Entwürfe, Vorlagen, Postausgang) liegt, ist keine gesendete oder empfangene Post - der
  Webmailer speichert beim Schreiben Zwischenstände als eigene Mails (eigene Message-ID, gleicher Betreff wie die später
  gesendete). Sie wird nicht gelesen, gezählt (`mails_ordner_ausgeschlossen`, Kopfzeile „… nur in Ordnern ohne Post …“) und
  steht nicht auf der Liste „nicht aufgenommen“ - auch mit `--ids` und `--lokal`. Eine Kopie in einem anderen Ordner
  (`Sent`, `INBOX`, Archiv, Papierkorb) hält die Mail drin. `dokumente mailtexte` wendet dieselbe Regel an.
- **Anhänge nach Namen:** `--ohne-anhang MUSTER` (mehrfach) lässt Anhänge aus, deren Name auf das Muster passt, `--nur-anhang MUSTER`
  (mehrfach) ist das Gegenstück: nur Anhänge, die auf ein Muster passen (Platzhalter `*` und `?`, Groß-/Kleinschreibung egal,
  `fnmatch`); beide zusammen sind ein Fehler. So nimmt ein zweiter Lauf mit `--nur-anhang` genau, was der erste mit
  `--ohne-anhang` ausließ. Beurteilt wird vor dem Ziehen; ein so ausgelassener Anhang wird nicht gelesen, steht mit dem Grund
  `zurueckgehalten` (Text nennt Schalter und Muster) auf der Liste „nicht aufgenommen“ und als eigene Gruppe „zurückgehalten
  (--ohne-anhang/--nur-anhang)“ im Bericht und in `anhaenge_ausgelassen`.
  Die Dateien in einem ZIP-Anhang sieht das Muster nie: `--ohne-anhang` lässt jeden ZIP-Anhang ganz aus (von Hand entpacken oder ohne den Schalter aufnehmen; Grund `zurueckgehalten`, „ZIP-Inhalt nicht prüfbar“), `--nur-anhang` beurteilt ein ZIP nur nach seinem eigenen Namen: passt er, kommen alle seine Dateien hinein (Absicht).
- **Beipack auslassen:** Anhänge, deren Name nach `[beipack]` in `regeln/archivquellen.toml` AGB, Widerruf,
  Rücksendeformular oder Datenschutz ist (z. B. `Widerrufsbelehrung.pdf`, `PEARL_AGB.pdf`, `Terms_of_Service_de_de.html`;
  für jeden gewollten Typ), werden nicht
  genommen - auch mit `--ids`. Sie stehen als eigene Gruppe in Vorschau und Bericht („Ausgelassen: Beipack
  (AGB, Widerruf, Datenschutz): N Datei(en)“), mit `--ausfuehrlich` und in JSON (`beipack_ausgelassen`,
  „Name (Mail ID)“) mit Namen und als `beipack` auf der Liste „nicht aufgenommen“; kein Fehler. `--mit-beipack`
  nimmt sie in diesem Lauf mit.
- **Ablauf:** nur über die Klassen des Mail-Moduls (`docs/mail.md`); der Index muss existieren (sonst Fehler
  des Mail-Moduls, es wird nichts angelegt). Die Anhänge liegen für den Lauf in
  `daten/inbox/mail/_archivlauf/lauf-<Rechner>-<Prozess>-<Zeit>-<Zufall>/<ID>/` (mit JSON daneben): jeder
  Lauf, auch `--dry-run`, hat seinen eigenen Ordner und rührt den eines anderen nie an; am Ende wird er
  entfernt. Beim Start werden nur Reste abgestürzter Läufe dieses Rechners entfernt (deren Prozess nicht mehr
  läuft). Ein echter Lauf nimmt vor der Zwischenablage die Laufsperre (siehe „Laufsperre“). Alle gewählten Anhänge werden
  vor dem Lauf auf die Platte gezogen (damit Dubletten, Budget und Bericht über alle Quellen planen können;
  beim ganzen Rückstau etwa 310 MB), eine Mail nach der anderen. Danach läuft **ein** `Intake` (Budget,
  parallele Aufrufe, Kontoauszugsregeln, Fassungen wie oben). Die Herkunft jedes Dokuments ist die Mail. Die
  Berichtszeilen nennen den Pfad in der Zwischenablage, der nach dem Lauf nicht mehr existiert.
- **Vorschau:** `--dry-run` nennt die gewählten Mails und Anhänge, die ausgelassenen (keine Unterlage, Grafik, anderer Typ, kleines Bild,
  ausgeschlossener Absender), die Vorschau des Eingangs und die häufigsten Absender-Domains mit Zahl, Seiten
  und geschätzten Kosten (Grundlage für `--ohne-absender`). Wie jede Vorschau frischt sie die Liste „nicht
  aufgenommen“ auf: jeder ausgelassene Anhang wird eine Zeile, aus den Angaben des Mail-Index (Name, Größe, Mail),
  ohne dass er gezogen wird und ohne `id`. Die Domaintabelle steht im Text nur in der
  Vorschau oder mit `--ausfuehrlich`, in `--json` immer.
- **Fehler:** eine Mail, die sich nicht lesen lässt, ist ein benannter Fehler dieser Mail, ihre gewählten Anhänge stehen als `nicht_lesbar` auf der Liste „nicht
  aufgenommen“, der Lauf geht weiter;
  Exit-Code 1, wenn eine Datei oder Mail scheiterte.
- **JSON:** Schlüssel `mails` (`auswahl`, `mails_gefunden`, `mails_gelesen`, `mails_ohne_passenden_anhang`,
  `mails_absender_ausgeschlossen`, `mails_adresse_ausgeschlossen`, `anhaenge_ausgewaehlt`, `anhaenge_ausgelassen`, `mails_nicht_lesbar`,
  `absender_domains`) neben den Schlüsseln des Eingangs (darunter `beipack_ausgelassen` und `nicht_aufgenommen`).
- **Kosten:** wie `intake`: ein echter Lauf schickt die Dokumente an die API und kostet Geld, nur auf Gunnars
  Anweisung, davor `--dry-run`. Mit `--lokal` geht nichts an die API.

## Mail-Texte als Dokumente (`papierkram dokumente mailtexte`)

Wozu: Vieles steht nur im Mailtext, nicht im Anhang (Kündigungsbestätigung, Antwort eines Versicherers, Absprache
per Mail). `dokumente mails` legt Anhänge ab, dieses Kommando den **Schriftwechsel**: ein Gespräch (siehe unten)
wird **ein Dokument** mit Abschrift, Kopf, Frist und Handlungsbedarf wie jedes andere Papier. Es ist ein eigenes
Kommando, kein Schalter von `dokumente mails`.

```
papierkram dokumente mailtexte [--since D] [--until D] [--ids ID…] [--ohne-id ID…] [--ohne-betreff MUSTER]…
  [--ohne-absender TEIL]… [--ohne-konto TEIL]… [--ohne-inhalt MUSTER]… [--nur-zurueckgehaltene] [--nur-einordnen]
  [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--dry-run] [--ausfuehrlich] [--json] [--nochmal]
papierkram dokumente mailtexte --namen-nachholen [--dry-run] [--budget USD] [--limit N] [--parallel N] [--modell ID] [--ausfuehrlich] [--json]
papierkram dokumente mailtexte --nicht-ausgewaehlt [--grund CODE] [--since JJJJ-MM-TT] [--until JJJJ-MM-TT] [--ausfuehrlich] [--json]
```

- **Ablauf:** Mail-Index ganz lesen (`MailCatalog`, `docs/mail.md`), auswählen, zu Gesprächen gruppieren, Zurückgehaltene
  abtrennen, bekannte erkennen, dann **ein** `Intake` für alle neuen oder gewachsenen Gespräche (Budget, parallele Aufrufe,
  Dubletten wie oben); ein echter Lauf steht unter der Laufsperre. Der Mail-Index wird nur gelesen.
- **Auswahl** (`regeln/mailtexte.toml`, committet und **Pflicht**, streng gelesen wie `archivquellen.toml`: fehlende
  Tabelle oder fehlender Schlüssel, unbekannter Schlüssel oder ein kaputter regulärer Ausdruck bricht ab, `[]` heißt
  „keine“). Eine Mail wird **ausgewählt** (Saat), wenn sie nicht gelöscht ist, kein Anhang von ihr schon im Archiv liegt
  (der Anhang ist dann das Dokument) und die Regeln sie behalten. Jede andere Mail bekommt **einen** Grund, den die
  Vorschau zählt (`werbung`, der Name der Art, `massenabsender`, `anhang_im_archiv`, `geloescht`,
  `adresse_ausgeschlossen`, `ordner_ausgeschlossen` (jede Kopie in einem Ordner ohne Post: Entwurf, Vorlage,
  Postausgang - `[mail] ohne_ordner`, siehe `archivquellen.toml`; weder Saat noch Begleitmail), `keine_regel`); die Kopfzeile nennt sie als „Nicht ausgewählt (nur gezählt): …“ mit dem Weg
  zur Einzelansicht (nächster Punkt). Die Tabellen der Datei (ihr Kopfkommentar erklärt Reihenfolge und Format):
  - `[eigene_mails] ordner`: Teile von Ordnernamen; liegt eine Kopie in so einem Ordner (`sent`, `gesendet`), hat Gunnar
    die Mail geschrieben.
  - `[werbung]`: `betreff` (Stichwörter), `absender_muster` (Werbe-Unterdomains wie `news`), `absender` (ganze Domains):
    Werbung kommt nicht hinein; ein Werbeabsender schlägt jede Art außer den „starken“ (nie aber Gunnars eigene Mails).
  - `[massenabsender] domains`: Shops und Plattformen (auch deren Unterdomains), deren Rechnungen und
    Bestellbestätigungen nicht aufgenommen werden; die Zahlung steht ohnehin auf dem Konto.
  - `[[art]]`, von oben nach unten, die erste passende gilt: `name`, `betreff` (Bruchstücke regulärer Ausdrücke, ohne
    Groß-/Kleinschreibung, am Wortanfang, auf den Betreff ohne `Re:`/`AW:`/`WG:`), `aufnehmen` (`true`: wird Dokument,
    `false`: bleibt draußen, z. B. Versand, Konto-Sicherheit), `massenabsender` (`"auch"` oder `"nicht"`),
    `nur_finanzmails`, `stark`.
  - `[korrespondenz] aufnehmen`: Finanzmails ohne passende Art, die Gunnar geschrieben hat oder die Antworten sind.
    Der Vorfilter des Mail-Index bewertet nur den Absender, bei Gunnars eigener Mail also sein eigenes Postfach. Darum
    gilt eine **eigene** Mail auch dann als Finanzmail (für `korrespondenz` und die Arten mit `nur_finanzmails`), wenn
    ein Empfänger (An, Cc) eine Domain hat, die allein schon eine Finanzmail macht: dieselbe Regel, die der Vorfilter
    auf den Absender anwendet (`FinanceRuleSet.domain_class` im Mail-Modul, Klassen mit `domain_weight` ≥ `min_score`;
    Händler und Plattformen der Klasse `vertrag` zählen nicht, ausgeschlossene Domains nie). Eingehende Mails berührt
    das nicht. Die Spalte „Finanz“ von `mail search` bleibt dabei unverändert (`docs/mail.md`, „Grenzen“).
  - `[korrespondenten] adressen`: Gegenseiten, deren Mails **immer** aufgenommen werden, egal was im Betreff steht – hier
    nur, was für jeden gleich ist (Behörden, Förderstellen wie `bafa.de`, `kfw.de`, `elster.de`). Gunnars persönliche
    Gegenseiten (Ingenieure, Handwerker, Bankberater) stehen in seiner `settings.toml`, nie im Repository:
    `[mailtexte] korrespondenten = ["name@firma.de", "firma.de", "!newsletter@firma.de"]` (fehlt die Tabelle oder der
    Schlüssel: leere Liste; ein anderer Schlüssel oder ein falscher Eintrag bricht ab; Agenten schlagen Zeilen nur vor).
    Ein Eintrag ist eine ganze Adresse oder eine Domain (samt Unterdomains, `@firma.de` gilt wie `firma.de`); `!` davor:
    diese Adresse oder Domain zählt nie (Newsletter, Umfragen derselben Firma). Geprüft wird **jede** Adresse der Mail
    (Absender, An, Cc): auch Gunnars eigene Mail an eine solche Gegenseite wird aufgenommen, egal ob sie Finanzmail ist.
    `von:` vor dem Eintrag (`von:buero@firma.de`, `von:firma.de`) zählt nur den **Absender** (From): so kommt alles,
    was Gunnar aus einem eigenen Postfach geschrieben hat, ins Archiv, nicht aber, was dort nur ankam (Adresse nur in
    An oder Cc); Regel `korrespondent_privat_von` bzw. `korrespondent_von`. `!` gilt weiter für jede Adresse der Mail
    und schlägt alle Arten von Einträgen (`!von:` gibt es nicht).
    `an:` vor dem Eintrag (`an:generali.com`, `an:berater@firma.de`) zählt nur als **Empfänger (An, Cc) einer Mail, die
    Gunnar geschrieben hat** (Kopie in einem Ordner aus `[eigene_mails]`): alles, was er an diese Gegenseite schreibt,
    kommt ins Archiv, ihre eingehenden Mails werden weiter nur nach dem Betreff beurteilt (auch eine eingehende Mail, in
    deren An/Cc die Adresse steht, zählt nicht); Regel `korrespondent_privat_an` bzw. `korrespondent_an` (`!an:` gibt es
    nicht).
    Die Liste greift, wo der Betreff die Mail **nicht** aufnehmen würde (Werbewort, Art mit `aufnehmen = false`, keine
    Regel, Massenabsender); eine Art, die aufnimmt, behält ihren Namen. Nie gilt sie für eine Mail von einem
    Werbeabsender (`[werbung] absender_muster`/`absender`, außer Gunnar hat sie geschrieben). Gelöschte Mails, Mails mit
    archiviertem Anhang, gemeinsame Postfächer (`[mail] ohne_adresse`), das Zurückhalten, die privaten Namen, die
    Bankregel und das Budget gelten danach wie immer.
  - `[gespraech]`: `pause_tage` und `postfach_domains` (siehe „Gespräche“).
  - `[zurueckhalten]`: `message_ids`, `betreff`, `absender`, `konten` (siehe „Zurückhalten“).

  Gunnar bearbeitet die Datei im Editor (Agenten schlagen Zeilen vor); nach einer Änderung zeigt `--dry-run` sofort,
  was sich ändert. Die Vorschau nennt auch die Zahl der Dokumente nach der Regel der ersten Studie (Vergleich).
  **Welche Regel genommen hat:** Jede ausgewählte Mail trägt die Regel, die sie aufnahm (Name der Art, `korrespondenz`,
  `korrespondent` für `[korrespondenten]`, `korrespondent_privat` für Gunnars Liste, je mit `_von` für einen `von:`-Eintrag). Der Kopf nennt „Ausgewählt je
  Regel: …“ (JSON `mailtexte.auswahl.regeln`), jede Gesprächszeile „Regel …“ (JSON je Gespräch `regeln`). In der
  Begleitdatei des Dokuments steht die Regel nicht.
- **Nicht ausgewählte Mails ansehen** (`--nicht-ausgewaehlt`): nicht ausgewählte Mails werden gezählt und nie als Zeile der
  Liste „nicht aufgenommen“ geführt, sind aber einzeln einsehbar. `papierkram dokumente mailtexte --nicht-ausgewaehlt
  [--grund CODE] [--since JJJJ-MM-TT] [--until JJJJ-MM-TT] [--ausfuehrlich] [--json]` liest nur (Mail-Index,
  `regeln/mailtexte.toml`, `[mail] ohne_adresse`, archivierte Anhänge), schreibt nichts, nimmt keine Sperre und ruft keine
  API. Es zeigt die Zahl je Grund (`keine_regel`, `werbung`, `massenabsender`, `korrespondenz`, `anhang_im_archiv`,
  `adresse_ausgeschlossen`, `geloescht`, eine Art mit `aufnehmen = false` …) und die Mails **eines** Grundes (Standard
  `keine_regel`), neueste zuerst: Datum, Mail-Index-ID, Absender, Betreff. Der Text zeigt die neuesten 100, `--ausfuehrlich`
  und `--json` alle. Nicht erneut aufgelistet werden Mails, die zu einem Gespräch gehören (Begleitmail einer ausgewählten
  Mail, im Dokument oder zurückgehalten; gezählt als `im_gespraech`) und bei `keine_regel` die Domains aus
  `[massenabsender]` (gezählt als `massenabsender`). JSON: Schlüssel `nicht_ausgewaehlt` mit `gruende`, `grund`, `seit`,
  `bis`, `im_gespraech`, `massenabsender` und `mails[]` (`id`, `datum`, `absender`, `betreff`, `konto`, `grund`).
  `--grund` ohne `--nicht-ausgewaehlt` ist ein Fehler. Steht dort ein echter Brief: seine Anhänge über
  `papierkram dokumente mails --ids ID`, sein Text erst, wenn eine `[[art]]` in `regeln/mailtexte.toml` auf den Betreff
  passt oder die Gegenseite auf einer Korrespondentenliste steht (einen Weg, den Text einer einzelnen nicht ausgewählten Mail zu nehmen, gibt es nicht). `papierkram dokumente
  nicht-aufgenommen` endet (mit Mail-Index) mit „Mailtexte nicht ausgewählt (nur gezählt, nicht auf dieser Liste): …“
  und dem gleichen Hinweis, JSON `mailtexte_nicht_ausgewaehlt` (Zahl je Grund, `null` ohne Mail-Index).
- **Gespräche:** Gleicher Betreff (ohne `Re:`/`AW:`/`WG:`, Groß-/Kleinschreibung egal) mit derselben **Gegenseite**
  (Absender, bei eigenen Mails der erste Empfänger), nach Datum geordnet. Die Gegenseite ist die Domain ohne
  Unterdomain, bei privaten Postfächern (`[gespraech] postfach_domains`: web.de, gmx.de, gmail.com …) aber die ganze
  Adresse (zwei Privatpersonen bei web.de sind zwei Gespräche); ein leerer Betreff wird nie gruppiert. Nach mehr als
  `pause_tage` (120) ohne Mail beginnt ein neues Gespräch. Zwei Unterschiede zur Studie: **eine Mail ohne
  Antwort-/Weiterleitungspräfix beginnt ein neues Gespräch** (sonst klebten 25 monatliche „Neue Mobilfunkrechnung“ plus
  eine Antwort zu einem Dokument zusammen; zu wenig Verbinden ist die harmlose Seite, denn jede ausgewählte Mail wird
  trotzdem Teil eines Dokuments), und die Gegenseite bei Freemail-Anbietern zählt nach Adresse. Zum Gespräch gehören die
  Saaten und **Begleitmails**: nicht ausgewählte, nicht gelöschte Mails mit derselben Message-ID im Gespräch (die Mail
  des Shops, auf die Gunnar antwortete; eine Mail, deren Anhang schon im Archiv liegt). Ein Gespräch braucht mindestens
  eine Saat. Mails von oder an gemeinsame Postfächer (`[mail] ohne_adresse`, siehe unten) und Mails nur in Ordnern ohne
  Post (`[mail] ohne_ordner`: Entwürfe, Vorlagen, Postausgang) fallen vorher heraus.
- **Das Original (`.mailtext`) und die Lesefassung:** Ein Gespräch wird eine erzeugte Textdatei, `Schriftwechsel
  <Betreff>.mailtext`: jede Mail **vollständig und unverändert** (Message-ID, Datum, Von, An, Betreff, Richtung
  gesendet oder empfangen, Anhangnamen, Zeilenzahl, dann genau diese Zeilen). Gleiche Mails ergeben gleiche Bytes (keine
  Index-ID, keine Laufzeit), so erkennt der Eingang ein unverändertes Gespräch am SHA-256. Das ist das Original im
  Archiv und in der UI als Text zu sehen. Ein lokaler Leser macht daraus die **Lesefassung** (die Abschrift): die Mails
  in Datumsreihenfolge, je Mail eine Überschrift (`## Mail 2 von 4 - 03.11.2025 14:02`), Von/An/Betreff/Anhänge,
  „Von Gunnar gesendet.“ bei eigenen Mails. **Wiederholter Text wird nach genau einer Regel ausgelassen:** ein Lauf von Zeilen
  fällt weg, wenn er von einer nicht leeren Zeile bis zum **Ende** der Mail reicht, mindestens 3 nicht leere Zeilen und
  200 Zeichen hat und sein Text (ohne `>` und Leerraum, also auch neu umbrochene Zitate) in **einer** früheren Mail
  desselben Dokuments steht, an einem Zeilenanfang beginnend und an einem Zeilenende endend; ein Bruchstück einer
  längeren früheren Zeile fällt nie weg. Eine Zeile im Text sagt, wie viele Zeilen fehlen („[… N Zeilen ausgelassen: stehen
  wörtlich schon weiter oben in diesem Schriftwechsel]“). Keine Signaturerkennung, kein Raten: was nicht nachweislich weiter
  oben steht, bleibt (Weiterleitungen, Zitate von Mails, die nicht im Dokument sind, Antworten zwischen den Zeilen, eine
  einzelne Mail). Gekürzt ist nur die Lesefassung (Abschrift, Suche, Kopf-Aufruf); das Original `.mailtext` behält jede Mail
  vollständig. Zusicherung (getestet): jede Zeile jeder Mail steht in der Lesefassung oder wörtlich in einer früheren Mail;
  auch bei einem Fehler der Regel geht nichts verloren. Eine von Hand geänderte `.mailtext` lehnt der
  Leser ab, statt zu raten; eine echte `.eml` bleibt „nicht unterstützt“.
- **Was an die API geht:** nur der Kopf-Aufruf wie bei den lokal gelesenen Typen (Abschnitt „Andere Dateitypen“): die
  **Lesefassung**, höchstens 60.000 Zeichen, mit dem Dateinamen „Schriftwechsel <Betreff>.mailtext“, der Typbezeichnung,
  dem heutigen Datum und den Hinweisen unten, nie das Original, nie ein Anhang (dazu für Gespräche mit einem privaten Namen
  der Einordnungsaufruf, siehe „Private Namen im Gespräch“). Ist sie länger, sieht der Aufruf den
  **neuesten** Teil, nicht den Anfang: die letzten 60.000 Zeichen ab einer Mail-Überschrift, davor die Zeile „[… gekürzt:
  die letzten N von M Zeichen]“; die Begleitdatei vermerkt „Kopfdaten (...) aus den letzten N von M Zeichen erstellt.“
  (andere Dateitypen senden weiter die ersten 60.000). Der Text geht **pseudonymisiert** hinaus (Namen, Adressen, Nummern als Platzhalter, die Antwort wird vor dem Speichern zurückübersetzt; Abschnitt „Pseudonymisierte Textaufrufe“). Der Aufruf sagt dem Modell, dass
  es ein Mailgespräch in Datumsreihenfolge ist, welche Zeilen von Gunnar stammen und dass Datum, Titel, Zusammenfassung,
  Frist und Handlungsbedarf den **Stand nach der letzten Mail** beschreiben sollen. Hinweise des Laufs: Datum = letzte
  Mail, Titel = Betreff, Absender = Gegenseite; sie stehen auch mit `--lokal` (kein Aufruf) im Kopf. `--lokal` legt ein
  Gespräch mit seinem vollen Text ab (es wird lokal gelesen), nie als „ohne Abschrift“. Eine `.mailtext` prüft die
  Bankregel wie jede lokal gelesene Datei, am erfundenen Dateinamen „Schriftwechsel <Betreff>.mailtext“ und am ganzen Text:
  ein Betreff mit „Kontoauszug“ (oder einem anderen Auszugswort) oder ein Text mit Auszugswort, IBAN/Kontonummer und
  „Saldo“/„Kontostand“ wird abgelehnt (`bankunterlage`, Liste „nicht aufgenommen“, Exit-Code 1) und geht nur mit `--lokal`
  (mit Text) und auf Gunnars Wort hinein. Auch gewöhnlicher Schriftwechsel mit einer Bank über einen Kontoauszug wird so
  heute abgelehnt; ob die Regel dafür gelockert wird, ist offen (Gunnar entscheidet).
- **Bekannt, gewachsen, Fassung:** Das Archiv merkt sich je Dokument, welche Mails (Message-IDs) es enthält
  (`[[herkunft]]` ohne Anhang, `docs/data_model.md`). Ein Gespräch, dessen Mails **alle** im Text irgendeines archivierten
  Gesprächsdokuments stehen (auch verteilt auf mehrere: eine neue Gruppierung ohne neue Mail kostet nichts), ist
  **bekannt**: es wird weder gelesen noch gesendet noch bezahlt, auch wenn seine Bytes heute anders wären.
  Sonst ist es neu; hat es mindestens eine Mail außerhalb jedes archivierten Dokuments und teilt Mails mit archivierten
  Dokumenten, ist es **gewachsen** (die archivierten sind seine Vorgänger). Ein Gespräch, das eine Mail mit einem von
  Gunnar entfernten Dokument teilt (dieselben Mails oder gewachsen), ist **entfernt**: nicht gelesen, nicht gesendet, nie
  abgelegt, auch nicht mit `--lokal` oder `--nur-zurueckgehaltene --lokal`; es steht einmal als `entfernt` auf der Liste
  „nicht aufgenommen“ mit dem Hinweis `papierkram dokumente entfernen --wiederzulassen <id>`, der Kopf der Vorschau zählt es
  („N von Gunnar entfernt“, JSON `anzahl.entfernt`). Nach `--wiederzulassen` geht es normal hinein (ein gewachsenes als ein
  neues Dokument). Gewachsen kostet einen neuen Kopf-Aufruf auf dem neuen Stand (wenige Cent), damit Zusammenfassung, Frist und
  Handlungsbedarf zum Stand nach der letzten Mail passen; die Akten der Vorgänger werden vorbelegt. Nach dem Eingang
  verknüpft der Lauf: enthält ein Dokument alle Mails eines anderen, ist das größere das **Hauptdokument** und das
  kleinere bekommt `fassung_von` (Grund „Schriftwechsel fortgesetzt“; nur ein Zeiger, nichts wird zusammengelegt oder
  ausgeblendet; `dubletten trennen` wird beachtet, sonst ein Hinweis im Bericht). Das läuft bei jedem Lauf über alle
  gewählten Gespräche, ein Abbruch zwischen Ablegen und Verknüpfen heilt beim nächsten. Der Block „Mögliche Dubletten“
  des Eingangs nennt das Paar eines gewachsenen Gesprächs schon vor der Verknüpfung als „nur aufgelistet“; der Schluss
  des Laufs sagt dann, dass es verknüpft wurde.
- **Zurückhalten** (Sicherheitsnetz, fail closed): Trifft ein Griff **eine** Mail eines Gesprächs (Saat oder Begleitmail),
  bleibt das **ganze Gespräch** zurück: Antworten zitieren und besprechen die ausgeschlossene Mail, ein halbes Gespräch
  wäre nicht sicher. Das gilt auch für jedes Gespräch **mit gleichem Betreff** (ohne `Re:`/`AW:`/`WG:`/`Fwd:`, Groß-/Kleinschreibung
  egal), das die zurückgehaltene Mail weiterträgt: ab der zurückgehaltenen Mail und höchstens `pause_tage` danach, und
  entweder eine Weiterleitung (WG/Fw/Fwd/Wtr) von Gunnar, von einer Partei der zurückgehaltenen Mail oder (bei einer Mail
  eines gemeinsamen Postfachs) von jemandem der Domain dieses Postfachs, oder eine Antwort, in deren Parteien eine Partei der
  zurückgehaltenen Mail außer deren eigenem Absender steht; das setzt sich fort (transitiv). Die Vorschau nennt solche Gespräche
  „(über den gleichen Betreff)“, JSON `zurueckgehalten[].gleicher_betreff`. Ein allgemeiner Betreff mit einem anderen Shop
  wird nicht erfasst. Die Griffe werden über **alle** Gespräche beurteilt, bevor `--since`/`--until`/`--ids` das Fenster
  schneiden. Trifft ein Griff nach Mail (`--ohne-id`, `message_ids`) keine Mail irgendeines Gesprächs, meldet der Lauf es
  („Achtung: Zurückhalten nach Mail '<id>' ... hält in diesem Lauf nichts zurück“; JSON `mailtexte.haelt_nichts_zurueck[]`).
  Zurückgehaltene werden nicht gelesen, nicht gesendet und nicht abgelegt; sie stehen mit dem Grund
  `zurueckgehalten` (Art `ausgelassen`, der Text nennt Griff und Muster) auf der Liste „nicht aufgenommen“. Die Griffe, auf
  der Kommandozeile und in `[zurueckhalten]` der Regeldatei:

  | Aufruf | Regeldatei | Bedeutung |
  |---|---|---|
  | `--ohne-id ID…` | `message_ids` (Message-IDs ohne `<>`, überstehen einen Neuaufbau des Index) | Gespräche mit dieser Mail |
  | `--ohne-betreff MUSTER` | `betreff` | Muster mit `*` und `?` auf den Betreff ohne `Re:`, Groß-/Kleinschreibung egal |
  | `--ohne-absender TEIL` | `absender` | Teil **irgendeiner** Adresse der Mail (Absender oder Empfänger); `[mail] ohne_absender` der `archivquellen.toml` gilt zusätzlich |
  | `--ohne-konto TEIL` | `konten` | Teil des Mailkontos (z. B. `imap.strato.de`) |

  Die Regeldatei enthält schon Muster für Lohn, Gehalt, Steuerbescheid, Geburtsurkunde, Ausweis, Krankmeldung,
  Arbeitsunfähigkeit, Befund und Diagnose (`*lohn*` trifft auch Lohnabrechnung und Lohnsteuer, `*gehalt*` auch
  „eingehalten“: absichtlich weit); Umlaute stehen als `ä` und als `ae`. Kein Konto ist ausgeschlossen (auch die
  Firmenkonten nicht), `--ohne-konto` und `konten` stehen bereit. Die Vorschau zählt je Muster, wie viele Gespräche es
  zurückhält, mit den Betreffs. **Lokal ablegen geht trotzdem:** `papierkram dokumente mailtexte --nur-zurueckgehaltene
  --lokal` nimmt genau die zurückgehaltenen Gespräche und legt sie als `nur_lokal` ab (nichts wird gesendet);
  `--nur-zurueckgehaltene` ohne `--lokal` ist ein Fehler, bevor etwas gelesen wird. Ein so abgelegtes Gespräch steht
  danach nicht mehr auf der Liste (die Vorschau vermerkt „lokal im Archiv“). Reines `--lokal` legt die freien Gespräche
  lokal ab, wie überall.
- **Private Namen im Gespräch** (`[privat] nur_lokal`, siehe „Private Namen“; getrennt vom Zurückhalten): Vor dem
  Ablegen entscheidet der Lauf je neuem oder gewachsenem Gespräch in drei Schritten, ob ein Name aus Gunnars Liste vorkommt
  (Text, Betreff, Namen, Adressen, Anhangnamen aller Mails):
  1. **eindeutig, lokal, kein Aufruf:** Vorname neben dem Familiennamen („Tilda Beispielmann“, „Beispielmann, Tilda“,
     `tilda.beispielmann@`) oder ein Muster, das den Familiennamen enthält;
  2. **unklar, ein Einordnungsaufruf:** ein Vorname ohne Familienname („Tilda“ allein; „Tom“ kann auch ein Kunde sein). Die
     API bekommt den **Betreff**, die **Beteiligten** (Absender in Datumsfolge, Name, sonst Adresse), die getroffenen
     **Vornamen** aus Gunnars Liste, den **Familiennamen** (falls angegeben) und **Ausschnitte um den Namen**: je Treffer die
     Zeile (höchstens 300 Zeichen; eine längere Zeile wird auf 300 Zeichen um den Treffer gekürzt, dann ohne Nachbarn) mit
     bis zu 150 Zeichen der Zeile davor und 150 der Zeile danach, jeder Ausschnitt einmal, höchstens 8 je Gespräch
     (`NameExcerpts`, `NamePrompt`). Der Aufruf geht pseudonymisiert hinaus: Vornamen und Familienname als Platzhalter
     `[VORNAME-n]`/`[NACHNAME-n]`, dazu die Muster (Abschnitt „Pseudonymisierte Textaufrufe“). Das Gespräch selbst geht nicht hin. Die API antwortet `familie`, `unklar` oder
     `nicht_familie`. `familie`/`unklar`
     und jeder Fehlschlag (Aufruf gescheitert, verweigert, Budget leer, kein Schlüssel) heißen **lokal**; nur `nicht_familie`
     nimmt den normalen Weg. Ehrlich gesagt: diese Angaben gehen für die Entscheidung an die API, das ist Gunnars Wahl;
  3. **kein Treffer:** normaler Weg.

  **Nicht lesbar bei der Prüfung** (fail closed): Lassen sich die Mails eines Gesprächs bei der Namensprüfung nicht
  lesen, gilt das als Treffer (Griff `name`, Urteil `nicht_lesbar`, ungeprüft): das Gespräch geht den lokalen Weg und nie an
  die API, und es breitet sich wie jeder Treffer auf Gespräche gleichen Betreffs aus. Lässt es sich beim Bereitstellen
  doch lesen, wird es lokal abgelegt; bleibt es unlesbar, steht es als `nicht_lesbar` auf der Liste. Der Lauf nennt es in
  einer eigenen Zeile („nur lokal, weil bei der Namensprüfung nicht lesbar (ungeprüft, nie an die API; …)“).

  Eine Weiterleitung oder Antwort eines lokalen Gesprächs (gleicher Betreff, Regel wie beim Zurückhalten) ist ebenfalls
  lokal. Das Urteil merkt sich `daten/namen_einordnung.json` je Inhalt (kein Text, nur Urteil), ein zweiter Lauf fragt nicht
  noch einmal; es kommt nur über `papierkram` dorthin. `--ohne-inhalt MUSTER` (mehrfach) fügt für diesen Aufruf Muster hinzu
  (Herkunft „Aufruf“, derselbe Dreischritt). `--dry-run` ruft nichts auf und zeigt Unklare als „offen“ (bis dahin lokal) mit
  geschätzten Kosten; `--nur-einordnen` macht **nur** die Einordnungsaufrufe, legt nichts ab, speichert kein Gespräch und
  liefert die Zahlen vor dem großen Lauf. Das Budget (`--budget`) gilt für Einordnung und Lauf zusammen; bei Abbruch
  bleiben die übrigen Unklaren lokal. Ausgabe in vier Gruppen: **eindeutig** (Vorname mit Familienname), **nach Einordnung**
  (familie, unklar, gescheitert; je mit Urteil), **ungeprüft** (bei der Prüfung nicht lesbar, lokal) und **offen** (nur Vorschau), dazu „nach Einordnung nicht Familie“ und eine
  Kostenzeile der Einordnung. JSON `mailtexte`: `nur_lokal_wegen_name` mit `sicher[]`, `eingeordnet[]`, `ungeprueft[]`, `offen[]` (je
  `muster`, `herkunft`, `einordnung`, `betreff`, `gleicher_betreff`), `freigegeben_nach_einordnung[]` (`muster`, `vorname`,
  `betreff`), `einordnung` (`aufrufe`, `kosten_usd`, `geschaetzt_offen_usd`, `gestoppt`, `nur_einordnen`) und in `anzahl`
  `nur_lokal_wegen_name`, `auf_namen_gelesen`, `einordnungen`. Das Zurückhalten (`[zurueckhalten]`, `--ohne-*`,
  `--nur-zurueckgehaltene --lokal`) bleibt unverändert und ist ein anderer Griff.

  **Der Schalter `[pseudonym] familiengespraeche_zur_api`** (Standard `false`, nur Gunnar): Ist er an, wird ein Gespräch mit
  einem Treffer aus `[privat]` (eindeutig oder unklar) **nicht** lokal abgelegt, sondern nimmt den normalen, pseudonymisierten
  Kopf-Aufruf; einen Einordnungsaufruf gibt es dann nicht mehr (er änderte nichts). Gruppe „mit Namen, pseudonymisiert über die
  API“ (JSON `mailtexte.pseudonymisiert_wegen_name[]`, `anzahl.pseudonymisiert_wegen_name`). Lokal bleiben weiter: bei der
  Prüfung nicht lesbare Gespräche, Treffer von `--ohne-inhalt`, zurückgehaltene Gespräche, `--lokal`, Dateinamen-Treffer von
  Dokumentdateien; nie gehen Bilder oder `lokal/`-Ordner an die API. Schon lokal abgelegte Gespräche holt
  `papierkram dokumente mailtexte --namen-nachholen` nach (ein pseudonymisierter Kopf-Aufruf je Dokument, nur mit dem Schalter;
  Einzelheiten im Abschnitt „Pseudonymisierte Textaufrufe“). Ohne den Schalter ändert sich an dieser Regel nichts.
- **Gemeinsame Postfächer** (`[mail] ohne_adresse` in `regeln/archivquellen.toml`, siehe dort): Mails von oder an diese
  Adressen gibt es für beide Kommandos nicht (auch nicht mit `--lokal`). Bei `mailtexte` sind sie weder Saat noch
  Begleitmail, werden vor dem Gruppieren verworfen und gezählt (`adresse_ausgeschlossen`) und erscheinen nicht auf der
  Liste. Ein Gespräch, das eine solche Mail weiterträgt (Regel „gleicher Betreff“ unter „Zurückhalten“, z. B. Gunnar leitet
  sie weiter), wird mit dem Griff `adresse` („gemeinsames Postfach (nie archiviert)“) zurückgehalten und bleibt ganz
  draußen: `--nur-zurueckgehaltene --lokal` legt es **nicht** ab (alle anderen zurückgehaltenen schon).
- **Probe:** `--limit N` stellt nur die N **neuesten** neuen oder gewachsenen Gespräche (nach letzter Mail) bereit; die
  übrigen werden nicht angesehen; ein echter Lauf führt jedes so abgeschnittene Gespräch als `nicht_versucht` („nicht
  versucht - --limit N erreicht“) auf der Liste (eine Vorschau schreibt diese Zeilen nicht), sie verschwinden, wenn das
  Gespräch später abgelegt wird, ein späterer Lauf nimmt sie. Bekannte kosten nie etwas,
  ein zweiter Lauf setzt also fort. `--since`/`--until` begrenzen nach der letzten Mail, `--ids` nimmt die Gespräche
  dieser Mails (IDs aus `papierkram mail search`).
- **Vorschau und JSON:** `--dry-run` sendet nichts und legt nichts ab (die Liste „nicht aufgenommen“ wird aufgefrischt).
  Kopf: gewählte Mails, Begleitmails, Zahl nach der Studienregel, Gründe, Konten, gemeinsame Postfächer, Gespräche je
  Stand (schon im Archiv, neu, gewachsen, von Gunnar entfernt), zurückgehaltene je Muster mit Betreffs, was `--limit` übrig lässt; dann **eine
  Zeile je Gespräch** (Zeitraum, Gegenseite, Betreff, Mails, Zeichen, geschätzte Kosten, Stand: neu, gewachsen, würde
  scheitern + Grund). `--json`: Schlüssel `mailtexte` mit `auswahl`, `anzahl` (Gespräche, zurückgehalten, schon im
  Archiv, neu, gewachsen, entfernt, später, nicht lesbar), `zurueckgehalten[]` (Muster, Griff, Herkunft, Betreff, Mails, Zeitraum,
  `im_archiv`, `entfernt`, `gleicher_betreff`), `haelt_nichts_zurueck[]` (`muster`, `herkunft`), `gespraeche[]` (`von`, `bis`, `parteien`, `betreff`, `mails`, `zeichen`, `geschaetzt_usd`,
  `gemessen_usd`, `zustand`, `grund`, `id`, `mail_ids`, `message_ids`; nur neue, gewachsene und nicht lesbare, Bekannte
  nur als Zahl), `fassungen`, `hinweise`, `nur_zurueckgehaltene`, neben den Schlüsseln des Eingangs.
- **Kosten:** Ein echter Lauf schickt die Lesefassungen an die Claude-API und kostet Geld: nur auf Gunnars Anweisung,
  davor `--dry-run`; mit `--lokal` geht nichts an die API. Die Schätzung rechnet einen Kopf-Aufruf je Gespräch (etwa
  0,03 USD, bewusst hoch); der Standardkostendeckel von 10 USD reicht für den Rückstau (rund 1.100 Gespräche) nicht,
  dafür `--budget`. Der Bericht hat eine Kostenzeile mit Schätzung und gemessener Summe nebeneinander. Das erste Mal mit
  `--limit 20` und der Vorschau davor.
- **Anhang und Text gehören zusammen:** Beide Dokumente nennen dieselbe Message-ID in `[[herkunft]]`; der Eintrag des
  Textes hat keinen `anhang` (er ist „der Text dieser Mail“, ohne Migration), die Lesefassung nennt die Anhangnamen je
  Mail. `dokumente zeige` und die UI zeigen unter „Gehört zusammen“ (`zugehoerig` im JSON) die Dokumente, die über eine
  Mail zusammenhängen, in beide Richtungen, auch für einen später abgelegten Anhang.
- **Grenzen:** Die Auswahl geht nach dem **Betreff** und nach den Korrespondentenlisten: ein Brief ohne Stichwort im
  Betreff von einer Gegenseite, die auf keiner Liste steht, fehlt (nur Mails, die Gunnar geschrieben hat oder die
  Finanzmails und Antworten sind, kommen dann noch über `[korrespondenz]` hinein). Ein Gespräch, das wie
  ein Kontoauszug liest, wird abgelehnt und geht nur mit `--lokal` hinein (die Bankregel trifft heute auch gewöhnlichen
  Schriftwechsel mit einer Bank über einen Kontoauszug; siehe „Was an die API geht“). Signaturen werden nicht entfernt, nur
  nachweislich wiederholter Text. Eine Mail, die der Index nicht mehr lesen kann, lässt ihr Gespräch als `nicht_lesbar`
  scheitern (Exit-Code 1; `papierkram mail index`, dann erneut); ein Dateifehler beim Bereitstellen eines Gesprächs ist
  dessen Zeile (`fehler`, „Gespräch nicht bereitgestellt (…)“), der Lauf geht weiter (Exit-Code 1, Schlusshinweis
  „'papierkram mail index' ausführen“ auch dann); ein Abbruch beim Bereitstellen schreibt, was gesammelt war.

## Die Regeldatei `regeln/archivquellen.toml`

Committet und **Pflicht**: fehlt sie, ist sie unlesbar oder fehlt eine Tabelle oder ein Schlüssel, bricht jeder
Lauf, der sie braucht, mit Fehler ab - nie „keine Regel“. Streng gelesen (unbekannter Schlüssel ist ein
Fehler); Ort wie bei `tags.toml` (`<Repo>/regeln` oder `[analysis] regeln`). Eine leere Liste
`bankunterlagen = []` gilt nur zusammen mit `keine_bankunterlagen = true` in `[ordner]` (absichtlich ohne
Bankordner); `keine_bankunterlagen = true` mit nicht leerer Liste ist ein Fehler. `bankunterlagen_gemischt`
muss ebenfalls dastehen, eine leere Liste ist erlaubt (keine gemischten Ordner).

```toml
[mail]
ohne_absender = []       # Firmen-Domains, nie Privatpersonen: 'dokumente mails' nimmt deren Anhänge nie
ohne_adresse = ["it@firma.example"]   # ganze Adressen gemeinsamer Postfächer (PFLICHT, [] erlaubt): ihre Mails nie
ohne_ordner = ["drafts", "entwürfe", "templates", "vorlagen", "outbox", "postausgang"]   # Mail-Ordner ohne Post (PFLICHT)
[ordner]
bankunterlagen = ["Beispiel Bank"]           # Ordnernamen (Muster): nur Auszüge, der ganze Ordner geht nie an die API
bankunterlagen_gemischt = ["*kontoausz*"]    # Auszüge und andere Papiere: jede Datei wird am Inhalt geprüft
ausschluss = [".git", ".venv", "node_modules", "*_files"]   # Ordnernamen: nie gelesen
[freigabe]
bankunterlagen_sha256 = []   # SHA-256 von Bankunterlagen, die Gunnar ausdrücklich für die API freigegeben hat
```

`bankunterlagen`, `bankunterlagen_gemischt` und `ausschluss` sind Muster für einzelne Ordnernamen (NFC,
Groß-/Kleinschreibung egal, `fnmatch`), `ohne_absender` Teile einer Adresse. `[mail] ohne_adresse` ist ein **Pflicht-Schlüssel**
(fehlt er, bricht der Lauf ab; `[]` ist erlaubt): **ganze** Adressen gemeinsamer Postfächer (kein Teil, keine Domain), nach
Groß-/Kleinschreibung verglichen mit Absender und jedem Empfänger (An und Cc, wie der Mail-Index sie hält; Bcc steht nicht
darin). Eine Mail von oder an eine dieser Adressen
ist für `dokumente mails` und `dokumente mailtexte` nicht vorhanden (nie archiviert, nie gesendet, auch nicht mit `--lokal`).
`[mail] ohne_ordner` ist ebenfalls **Pflicht** (`[]` erlaubt): Namen von Mail-Ordnern ohne Post (Muster wie bei `[ordner]`,
geprüft gegen jede Ebene des Ordnerpfads im Mail-Index: `drafts` trifft `DRAFTS` und `INBOX/Drafts`, nie `Drafts-Alt`).
Eine Mail, deren **jede** lebende Kopie in so einem Ordner liegt, ist für beide Kommandos nicht vorhanden (`FolderExclusion`);
eine einzige Kopie anderswo hält sie drin, so fällt keine gesendete oder empfangene Mail heraus. Papierkorb und Spam
stehen bewusst nicht darin: im Papierkorb liegt empfangene und gesendete Post (am 07.12.2026 zwölf Dokumente nur von
dort). Schon abgelegte Entwürfe bleiben im Archiv, bis Gunnar sie mit `dokumente entfernen` herausnimmt. Was die beiden Bank-Listen
bewirken, steht unter „Kontoauszüge gehen nie an die API“ (Regeln 1, 4 und 5). `[freigabe]
bankunterlagen_sha256` ist Pflicht (leer ist der Normalfall), je Eintrag 64 Hex-Zeichen, dahinter als Kommentar
Datum und Anlass; was sie bewirkt, steht dort unter „Ausnahme“.

**`[beipack]`** (freiwillig: fehlt die Tabelle oder ein Schlüssel, gibt es keine Muster und alles geht hinein;
was dasteht, wird so streng geprüft wie der Rest): Dateinamen von Shop-Beipack, das nicht ins Archiv muss
(AGB, Widerrufsbelehrung/-formular/-recht, Rücksendeformular, Datenschutzerklärung/-hinweise, „terms of service“,
„terms and conditions“). Gilt für die Anhänge von `dokumente mails` (jeden gewollten Typ) und für Ordnerläufe, nie für
ausdrücklich genannte Dateien und den Eingang.

```toml
[beipack]
woerter = ["agb", "geschäftsbedingungen", "widerrufsbelehrung", "rücksende formular", ...]   # irgendwo im Namen
namen = ["datenschutz"]                                                                    # der ganze Name
```

Verglichen wird **nach ganzen Wörtern, nie als Teilzeichenkette**: der Name ohne Endung wird an allem, was kein
Buchstabe ist (Trenner, Ziffern), und an Binnenmajuskeln (`OnlineAGB` → `Online`, `AGB`) in Wörter geteilt, jedes
Wort gefaltet wie die Schlagwörter (NFC, Groß-/Kleinschreibung egal, ä/ö/ü/ß = ae/oe/ue/ss); ein Muster ebenso.
`woerter`: die Wörter des Musters stehen hintereinander irgendwo im Namen (`agb` trifft `Media_Markt_OnlineAGB.PDF`,
nicht `Auftragbestaetigung.pdf`); `namen`: sie sind der ganze Name (`datenschutz` trifft `Datenschutz.pdf`, nicht
`Datenschutz-Auskunft.pdf`). `Versicherungsbedingungen`, `Widerspruch` oder `Widerrufsbestaetigung` treffen
nichts. Im Zweifel ein Wort weglassen: eine Datei zu viel kostet Cent, eine verlorene mehr.

## Laufsperre

Zwei schreibende Archivläufe gleichzeitig zerstören sich gegenseitig (früher leerte z. B. ein zweiter
`dokumente mails` die Zwischenablage des laufenden). Deshalb hält jeder echte Lauf von `intake`, `mails`, `mailtexte` (auch `--namen-nachholen`),
`uebernehmen`, `akten add`, `eingang`, `einstufen` und `scan lauf` die Sperrdatei `daten/archivlauf.lock` (JSON: Prozess, Rechner, Befehl, seit),
exklusiv angelegt. Ein zweiter Lauf bricht vor dem ersten Schritt ab: „es läuft schon ein Archivlauf:
'papierkram dokumente mails' (Prozess N, seit …) - nichts getan“ (Exit-Code 1). Eine Sperre, deren Prozess auf
diesem Rechner nicht mehr läuft (Absturz), wird erkannt und übernommen. Eine Sperre eines anderen Rechners
oder mit unlesbarem Inhalt wird nie übernommen; läuft sicher kein Lauf mehr, löscht Gunnar die Datei. Eine
Vorschau (`--dry-run`) läuft auch neben einem echten Lauf und nimmt die Sperre nur für den Moment, in dem sie die
Liste „nicht aufgenommen“ schreibt; ist sie belegt, bleibt die Liste unverändert, die Vorschau sagt es und läuft
weiter. Dieselbe Sperre nehmen die
Befehle, die Begleitdateien umschreiben: `dokumente transkribieren`, `dubletten suchen` (ohne `--dry-run`; es
schreibt nur den Textabdruck),
`dubletten verknuepfen` und `dubletten trennen`, außerdem `scan trennen|verbinden|seite|trenner`, `entfernen --ja`,
`ausschliessen --ja` und bei beiden `--wiederzulassen`; läuft schon ein Archivlauf, brechen sie ebenso mit „es läuft
schon ein Archivlauf … - nichts getan“ ab. `dubletten` (`liste`) und `dubletten suchen --dry-run` lesen nur
und nehmen keine Sperre, ebenso die Vorschauen von `einstufen`, `mailtexte --namen-nachholen` und `scan lauf` (`--dry-run`)
und von `entfernen`/`ausschliessen` (ohne `--ja`). `tag` und `akte` nehmen sie (noch) nicht. `ArchiveRunLock.holder(daten)` fragt nur: es
liefert die Beschreibung des Laufs, der die Sperre hält (auch eine Sperre eines anderen Rechners oder mit unlesbarem
Inhalt, deren Besitzer man nicht beurteilen kann), sonst `None` (keine oder verwaiste Sperre), und entfernt, verschiebt
und schreibt nie etwas; `papierkram ui` entscheidet damit, ob es beim Start den Index auffrischt.

## Neu transkribieren und Handänderungen

`papierkram dokumente transkribieren <ref> [--modell ID] [--alles] [--api-erlauben]` transkribiert ein
archiviertes Dokument noch einmal, etwa mit `--modell claude-opus-5-5` bei Handschrift oder schlechtem
Scan. Bei einem lokal gelesenen Typ (Abschnitt „Andere Dateitypen“) liest es das abgelegte Original neu und fragt
noch einmal nur den Kopf (ein Aufruf; wie jeder reine Textaufruf pseudonymisiert, auch bei einer `.txt`, und mit dem Vermerk `# Pseudonymisiert: …` in der Begleitdatei). Es nutzt dasselbe Gespann wie der Eingang (lange PDFs in Seitenbereichen, Wiederholung bei Überlastung); die
Ausgabe nennt bei mehr als einem Aufruf „Kosten: X (k Aufrufe, Seitenbereiche)“, beim Fehlschlag „Kosten der k
fehlgeschlagenen Aufrufe: X“, JSON `aufrufe`. Handänderungen gehen dabei nicht verloren:

- Bei jeder Transkription steht in `[transkription.stand]` je Feld des Modells (`datum`, `absender`,
  `titel`, `zusammenfassung`, `tags`, `betrag_cent`, `faellig`, `frist`, `frist_text`, `handlungsbedarf`,
  `referenzen`, `text`) ein Fingerabdruck (12 Hex-Zeichen eines SHA-256 über den Wert).
- Ein Feld gehört dem Modell, solange sein heutiger Wert noch den Fingerabdruck hat. Eine neue
  Transkription ersetzt genau diese Felder und behält alle anderen; sie nennt, welche geblieben sind.
  `--alles` ersetzt alle.
- Niemand muss eine „von Hand geändert“-Liste führen: `tag add`, ein Editor, ein Agent und die
  Voreinstellungen beim Eingang werden gleich erkannt. `akten`, `id`, `original`, `eingang` und
  `nur_lokal` gehören dem Modell nie. Neu erkannte Akten (Vertragsnummer) kommen nur hinzu.
- Dasselbe Prinzip gilt für `wichtigkeit`, `kategorie` und `unterkategorie` mit `[einstufung.stand]` (Abschnitt „Einstufung“): eine Neu-Transkription ersetzt nur Werte, die noch ihren Fingerabdruck haben; von Hand Gesetztes bleibt.
- Ein nur lokal abgelegtes Dokument (`nur_lokal`) lehnt der Befehl ab; nur mit `--api-erlauben`, wenn
  Gunnar das ausdrücklich will. Ein Fehler lässt die Begleitdatei unberührt.

## Übernahme der alten `akten/**/dokumente/`

Bis Gunnar sie aus git entfernt hat, liegen die früheren Dokumente noch unter
`akten/<bereich>/<akte>/dokumente/` und `akten/_unsortiert/`. `papierkram dokumente uebernehmen` nimmt sie
einmalig ins Archiv: Datum und Titel aus dem Schemanamen (`JJJJ-MM-TT_<art>_<kurztitel>.<endung>`) sind
Hinweise, die Akte ist voreingestellt, die `<art>` wird Schlagwort (außer `sonstiges`), `original` ist der
alte Dateiname (`quelle`-Angaben in `akte.toml` verweisen darauf). **Die Quellen werden nie gelöscht**; das
Entfernen aus git ist ein eigener Schritt. Der Befehl ist idempotent: ein zweiter Lauf meldet alles als
„schon da“. Optionen wie bei `intake` (`--lokal`, `--modell`, `--limit`, `--budget`, `--parallel`, `--dry-run`,
`--ausfuehrlich`, `--json`). Was die Übernahme übergeht, steht als `ordnermuster` auf der Liste „nicht aufgenommen“:
`temp_*` und Punktnamen in einem Dokumentordner (`desktop.ini`, `Thumbs.db`, `.gitkeep`, `.DS_Store` still), Unterordner (je eine Zeile), der `dokumente/`-Ordner einer Akte mit ungültigem Schlüssel, eine Datei
direkt in `akten/<bereich>/` und Dateien oder Ordner neben `dokumente/` außer `akte.toml` und `*.md` (ignorierte Namen
dort und auf Bereichsebene bleiben still). Der Befehl nimmt keine Pfade; die Laufsperre wird vor dem Sammeln genommen
(belegt: Abbruch, bevor etwas gesammelt ist).
`papierkram akten sync` zeigt je alter Ordner, wie viele Dateien schon im Archiv liegen und wie viele noch
fehlen; `papierkram akten list` nennt je Akte die noch nicht übernommenen Dateien (nicht mitgezählt), in `--json`
als Zahl `nicht_uebernommen`.

## Einstufung (`regeln/einstufung.toml`, `papierkram dokumente einstufen`)

Jedes Papier hat eine **Wichtigkeit** (1 bis 10: wie schlimm wäre es, wenn es verloren ginge) und genau eine
**Kategorie/Unterkategorie** (Lebensbereich). Damit lassen sich die wichtigsten Papiere zuerst zeigen und Anteile
je Bereich zählen (jedes Papier genau ein Paar, die Anteile ergeben zusammen 100 %). Code:
`src/papierkram/documents/classification/` (die Modul-Docstrings sind die Beschreibung).

- **Katalog** `regeln/einstufung.toml` (committet, Pflicht, streng gelesen von `ClassificationRules`; Format im Kopf der
  Datei, Gunnar darf alles ändern): `[wichtigkeit] regel` (der Maßstab als Text, geht wörtlich in den Prompt),
  `[[kategorie]]` mit `name`, `titel`, `beschreibung` und `unter` (Unterkategorien; jede Kategorie hat `sonstiges`;
  `sonstiges/sonstiges` heißt „nicht zu erkennen“), `[[schaetzung]]` und `[schaetzung_standard]` (die Schätztabelle,
  siehe unten). **Eigener Katalog, nicht `regeln/kategorien.toml`:** das ist die Taxonomie der Ausgaben der Bank
  (Lebensmittel/Supermarkt, Tanken, Kantine …) und kennt weder Steuer noch Behörde/Ausweis, Bildung oder
  Familie/Urkunden; Papiere brauchen Lebensbereiche. Wo sich beide überschneiden, heißen die Hauptkategorien ähnlich
  (Wohnen, Versicherung, Gesundheit). Einen Schlüssel umbenennen: bestehende Begleitdateien behalten den alten Wert,
  er gilt als unbekannt, bis `dokumente einstufen --nochmal` ihn ersetzt.
- **Wer setzt die Werte:** Jeder Aufruf, der einen Kopf erzeugt, füllt sie mit: der Abschrift-Prompt (`VERSION 4`) und
  der Kopf-Prompt (`VERSION 103`) tragen Maßstab und Katalog, wenn die Anfrage die Regeln hat (`intake`, `mails`,
  `mailtexte`, `transkribieren`, `mailtexte --namen-nachholen`, die Kopfstufe von `scan lauf`); das Antwortschema ist eine
  Aufzählung der Paare. Fehlen die zwei Schlüssel in der Antwort, wird das Dokument trotzdem abgelegt (Felder offen,
  `dokumente einstufen` holt sie nach); ein Wert außerhalb der Skala oder des Katalogs ist eine unbrauchbare, bezahlte
  Antwort (nichts gespeichert). Lokal abgelegte Dokumente bekommen beim Eingang keine Werte; `dokumente einstufen`
  schätzt sie.
- **Von Hand gesetzt:** `[einstufung.stand]` hält je Feld den Fingerabdruck des Wertes, den das Programm schrieb (wie
  `[transkription.stand]`). Ein Wert ohne passenden Fingerabdruck, auch jeder Wert ohne die Tabelle, gilt als von Hand
  gesetzt; kein Lauf überschreibt ihn. `kategorie` und `unterkategorie` gehören zusammen: eines von Hand hält beide.
  Gesetzt wird mit `dokumente einstufung` oder im Editor.
- **`papierkram dokumente einstufen [--dry-run] [--budget USD] [--parallel N] [--limit N] [--nochmal] [--modell ID] [--tag T] [--seit D] [--bis D] [--ausfuehrlich] [--json]`**
  stuft die schon archivierten Dokumente ein. **Echte API-Aufrufe: kostet Geld, nur auf Gunnars Anweisung, zuerst
  `--dry-run`** (Zahlen und geschätzte Kosten, nichts gesendet, nichts geändert). Je Dokument **ein kleiner
  pseudonymisierter Textaufruf** (Abschnitt „Pseudonymisierte Textaufrufe“; Aufwand `low`): Titel, Absender, Datum,
  Schlagwörter, Zusammenfassung und die ersten 3.000 Zeichen der Abschrift, nie die Datei; das Antwortschema ist die
  Aufzählung der Paare. Standardmodell `claude-haiku-5-5` (`--modell`), `--budget` Standard 10 USD (vor jedem Aufruf
  geprüft, mit der Schätzung der laufenden), `--parallel` 1 bis 8 (Standard 4), `--limit` nimmt die N neuesten Dokumente
  mit Aufruf, `--tag`, `--seit`, `--bis` schränken ein. **Setzt fort:** vollständig eingestufte Dokumente werden
  übersprungen; geschätzte Werte ersetzt ein Aufruf, sobald das Dokument einen bekommen darf; `--nochmal` stuft auch
  eingestufte neu ein; von Hand Gesetztes bleibt immer. Läuft unter der Laufsperre des Archivs, danach Sicherung, wenn
  fällig. Ein abgelehnter oder fehlender Schlüssel stoppt den Lauf, andere Fehler werden genannt (Exit-Code 1).
  JSON-Schlüssel `einstufen`.
- **Wer einen Aufruf bekommt** (`ClassificationEligibility`): ein Dokument, das nicht `nur_lokal` ist und dessen Kopf von
  der API kam (`[transkription] quelle = api`); dazu ein Mail-Gespräch (`.mailtext`) mit `nur_lokal` und API-Kopf, also
  ein von `mailtexte --namen-nachholen` nachgeholtes, aber nur solange `[pseudonym] familiengespraeche_zur_api` an ist.
  **Nie:** jedes andere `nur_lokal` (Ordner `lokal/`, `--lokal`, Zurückhalten, Namensregel im Dateinamen), `quelle lokal`
  und jedes Papier mit einer Mail-Herkunft, deren **Absender** ein gemeinsames Postfach ist (`[mail] ohne_adresse`; geprüft
  wird nur der Absender der Herkunft, nicht An/Cc). Diese bekommen die
  **Schätzung** ohne Aufruf (`quelle = "geschaetzt"`): je Feld die erste passende `[[schaetzung]]` (Schlagwörter,
  Absender, Titel), sonst `[schaetzung_standard]`.
- **Messung 2026-12-02** (20 erfundene Dokumente, 8 parallel): `claude-haiku-5-5` 0,0004 USD je Dokument kalt (0,00015 mit
  warmem Cache), etwa 1,5 s je Aufruf; Kategorie 20 von 20, Wichtigkeit genau 14 bis 15 von 20, höchstens eins daneben 19
  von 20. `claude-sonnet-5-5` 0,0074 USD je Dokument bei gleicher Güte. Hochgerechnet: 5.000 Dokumente etwa 2 USD und
  15 Minuten mit Haiku.
- **`papierkram dokumente einstufung <ref> [--wichtigkeit N] [--kategorie HAUPT[/UNTER]] [--weg wichtigkeit|kategorie|alles]`**
  zeigt oder setzt die Werte **eines** Dokuments von Hand (ohne `/UNTER`: `sonstiges`); ohne Optionen zeigt es Werte,
  Urheber und Katalogtitel. `--weg` leert ein Feld und gibt es dem Programm zurück (der nächste `einstufen` füllt es).
  Ein Wert außerhalb der Skala oder des Katalogs ist ein Fehler. Kein API-Aufruf.
- **Anzeige und Filter:** `dokumente liste` und `suche` nehmen `--wichtig-ab N`, `--kategorie HAUPT[/UNTER]` (die
  Hauptkategorie schließt ihre Unterkategorien ein) und `--nach-wichtigkeit` (die wichtigsten zuerst); eine Zeile endet
  mit ` W8`. `zeige` nennt Wichtigkeit und Kategorie mit Urheber (Modell, geschätzt, von Hand). Die Seite
  `papierkram ui`: `docs/ui.md`.
- **Index:** Spalten `importance`, `category`, `subcategory`, `classification_source`, `classification_hand` (Migration
  `0204`, `docs/data_model.md`); `reindex` baut sie aus den Begleitdateien neu. Eine ältere Begleitdatei ohne die
  Schlüssel bleibt gültig und byteidentisch.

## Suche

`papierkram dokumente suche <wörter…> [--tag T]… [--json]`: Schlagwörter plus Volltext (FTS5 über Titel,
Absender, Zusammenfassung, Schlagwörter, Referenzen und Abschrift; Akzente zählen nicht, deutsche
Schreibweisen sind gleich: `müller`/`mueller`, `straße`/`strasse`, `gärtnerei`/`gaertnerei` finden sich
gegenseitig (dieselbe Faltung wie bei den Schlagwörtern; der Index hält dafür eine gefaltete Kopie jedes
Textes); ein `*` am Wortende sucht den Wortanfang). Mehrere `--tag` müssen alle passen und schließen ihre
umfassten Schlagwörter ein. Findet ein Schritt nichts, geht die Suche zum nächsten; der erste Schritt mit
Treffern gewinnt und wird genannt:

1. Schlagwörter (mit `umfasst`) **und** alle Suchwörter;
2. Schlagwörter und **irgendein** Suchwort (als Wortanfang);
3. Schlagwörter, erweitert um die `verwandt`en, und irgendein Suchwort;
4. ohne Schlagwortfilter: die Schlagwörter als Text **zusammen mit allen** Suchwörtern.

Nicht anwendbare Schritte (kein Text, keine Schlagwörter) entfallen. Ohne Suchwörter und ohne `--tag` ist
es ein Fehler. `papierkram dokumente liste [--tag T]… [--akte K] [--offen]` listet statt zu suchen (`--offen`:
nur mit offener Frist, Zahlung oder offenem Handlungsbedarf); `zeige <ref> [--text]` zeigt ein Dokument
mit allen Angaben, Verknüpfungen und auf Wunsch der Abschrift. `<ref>` ist ein eindeutiger Anfang der
`id` (mindestens 4 Hex-Zeichen) oder der gespeicherte Dateiname.

Eine Suche hat höchstens **12 verschiedene Wörter** (`FtsExpression.MAX_WORDS`): Gezählt wird nach dem Zerlegen an
Leerraum, ohne `"`; ein Wort wiederholt sich ohne Rücksicht auf Groß-/Kleinschreibung und zählt einmal, ein bloßes `*`
zählt nicht. Mehr ist ein Fehler („eine Suche kann höchstens 12 verschiedene Wörter haben (gegeben: N)“); das gilt für
`dokumente suche` und für die Seite `papierkram ui` (dort 400).

**Bekannte Grenze der Ausschnitte:** SQLites `snippet()` lässt sich nicht unterbrechen und braucht Zeit im Quadrat der
Treffer je Spalte (ein Suchwort 20.000-mal in einer Abschrift: etwa 2 s für einen Ausschnitt). Deshalb wird die Zahl
der Treffer vorher gezählt (`SnippetCost`); über 10 Millionen Trefferpaare je Dokument (`SnippetCost.LIMIT`) bleibt der
Treffer **ohne Ausschnitt**. Die Seite gibt zusätzlich ein Zeitbudget für die Ausschnitte einer Seite
(`SnippetBudget`, 3 s): ist es verbraucht, kommen die übrigen Treffer ohne Ausschnitt. Das CLI hat kein Zeitbudget, nur
die Kostengrenze je Ausschnitt. Die Seitenmarken (`<!-- Seite N -->`) fehlen in den Ausschnitt-Stücken der Seite; die
Ausgabe des CLI bleibt unverändert.

**Papierlisten mit Filtern** (`PaperQuery`, die Abfrage der Seite `papierkram ui`, `docs/ui.md`): jedes Papier einmal, Treffer in
Fassungen zählen für das Hauptdokument. Die übrigen Filter (`PaperFilter`: Akte, Absender, Zeitraum, Herkunft,
Frist, Handlungsbedarf, Wichtigkeit ab, Kategorie, dazu der Status) gelten **in jedem Suchschritt** und schränken ihn vorab ein; ein Schritt ohne
Treffer geht wie oben zum nächsten. **Schlagwörter ohne Suchtext** sind ein einfacher Filter (UND, jedes mit den
umfassten). Sortierung: `relevanz` (nur mit Text, dessen Rang), `datum_ab`/`datum_auf` (Datum des Papiers: Datum des
Hauptdokuments, sonst Eingang), `eingang_ab`, `wichtigkeit_ab` (die wichtigsten zuerst); ohne Text ist `datum_ab` die Vorgabe. Der **Statusfilter** `offen` schließt
Überfälliges ein (`ueberfaellig` nur dieses, `erledigt`); entschieden wird von `DeadlineList` über `PaperDeadline`,
nicht vom SQL. Nur die Dokumente der angezeigten Seite und ihre Ausschnitte werden geladen. Die **Statistik**
(`ArchiveStatistics`) zählt Papiere: Fassungen sind in ihr Hauptdokument gefaltet, Schlagwörter, Akten und Herkunft
zählen, wenn eine Datei des Papiers sie hat, Jahr und Absender sind die des Hauptdokuments.

## Fristen

`papierkram dokumente fristen [--alle] [--stichtag JJJJ-MM-TT] [--json]` listet, was offen ist, nach Datum
sortiert, Überfälliges markiert, Ungedatiertes zuletzt:

- **Frist:** `frist` gesetzt und kein Schlagwort `erledigt`; der Text ist `frist_text` und
  `handlungsbedarf`.
- **Handlungsbedarf** ohne Frist: `handlungsbedarf` nicht leer und kein `erledigt`; ohne Datum. Auch bei
  einer bei Eingang verstrichenen Frist bleibt ein nicht leerer `handlungsbedarf` offen.
- **Fällig:** `faellig` gesetzt und weder `bezahlt` noch `erledigt`; „zahlen“ mit Betrag.

**Daten vor dem Eingang:** Eine `frist` oder ein `faellig` bis **90 Tage** vor dem `eingang` bleibt offen
und erscheint als **überfällig** - eine Mahnung, die nach ihrem Zahltag ankommt, darf nicht verschwinden
(`DeadlineList.INTAKE_GRACE_DAYS`). Ältere Daten waren schon Geschichte, als das Papier abgelegt wurde
(altes Papier, später übernommen): Zustand **„bei Eingang verstrichen“** - nicht offen, nie überfällig, nie
„erledigt“. Der Bericht des Eingangs nennt sie einmal eigens, `fristen --alle` listet sie.
**`erledigt`** setzt nur Gunnar (`tag add <id> erledigt`); ein `erledigt` aus der Antwort des Modells wird
verworfen.

`--alle` zeigt auch Erledigtes, Bezahltes und bei Eingang Verstrichenes (JSON: `status`, `erledigt`,
`bei_eingang_verstrichen`, `ueberfaellig`). Die Liste liest nur die Papiere, die irgendeine Frist, Fälligkeit oder
Handlungsbedarf haben (`ArchiveRepository.dated_papers`); das Ergebnis ist dasselbe. Die Fristen der Verträge (Kündigung, Ablauf) berechnet
weiter `akten list`; dort stehen die offenen Dokumentfristen einer Akte daneben (`docs/akten.md`).

## Entfernen (`papierkram dokumente entfernen`)

Ein Dokument wieder aus dem Archiv nehmen, z. B. Mails eines gemeinsamen Firmenpostfachs, die nicht Gunnars Papiere
sind. Code: `src/papierkram/documents/removal/`.

```
papierkram dokumente entfernen <ref>… [--mail-adresse ADRESSE]… [--ja --grund TEXT]
papierkram dokumente entfernen --liste
papierkram dokumente entfernen --wiederzulassen <id>
```

- **Auswahl:** `<ref>` wie bei `zeige` (id ab 4 Zeichen oder Dateiname). `--mail-adresse` (mehrfach, ganze Adresse,
  Groß-/Kleinschreibung egal) wählt jedes Dokument, dessen **jede** Herkunft eine Mail an oder von der Adresse ist.
  Eine Mail-Herkunft passt, wenn der Mail-Index die Mail (über die Message-ID) kennt und die Adresse ihr Absender oder
  ein Empfänger (An, Cc) ist, oder wenn der Absender in der Herkunft die Adresse ist (das geht auch ohne Mail-Index;
  fehlt er oder eine Mail darin, sagt die Ausgabe es). Ein Dokument mit einer weiteren Herkunft (andere Mail, Datei,
  Eingang) **bleibt** und steht als „bleibt: …, weil auch aus …“ da; ein Dokument ohne Herkunft wird nie über eine
  Adresse gewählt. Beides lässt sich kombinieren.
- **Vorschau zuerst:** ohne `--ja` wird nur gezeigt, was entfernt würde: id, Datum, Absender und Titel, Pfad, Herkunft,
  Akten, Fassungen (was mit ihnen geschieht), offene Fristen, Fälligkeiten und Handlungsbedarf (als „Achtung“, sie
  halten nichts auf) und Verknüpfungen mit Buchungen. Es wird nichts geändert. Die letzte Zeile nennt den Befehl.
- **`--ja` braucht `--grund TEXT`** (sonst Fehler, nichts geändert). Unter der Laufsperre, in dieser Reihenfolge:
  1. Der **Vermerk** `daten/dokumente/entfernt.toml` bekommt je Dokument einen Eintrag `[[entfernt]]`: `id` (SHA-256
     des Originals), `begleitdatei` (SHA-256 der Begleitdatei, wie sie entfernt wurde), `datei`, `original`, `titel`,
     `absender`, `datum`, `eingang`, `grund`, `entfernt_am`, `entfernt_von` (Windows-Benutzer), `akten`,
     `fassung_von`, `[[entfernt.herkunft]]` und `[[entfernt.buchungen]]` (gelöste Verknüpfungen mit Buchungen).
     Geschrieben über `AtomicWriter`, vor dem Ersetzen zurückgelesen.
  2. **Fassungen:** War das Dokument Hauptdokument, wird von den verbleibenden Fassungen die beste (Regel
     „Hauptdokument“) das neue Hauptdokument (ihr `fassung_von` fällt weg), die übrigen zeigen auf sie. War es selbst
     eine Fassung, bleibt das Hauptdokument unverändert (der Zeiger stand nur in der entfernten Begleitdatei). Ein
     `nicht_fassung_von` anderer Dokumente, das die entfernte id nennt, bleibt stehen: es ist eine Entscheidung, die
     nichts anzeigt und nach einem Wiederzulassen weiter gilt.
  3. Verknüpfungen mit Buchungen (`document_link`) werden gelöst, dann Begleitdatei und Original gelöscht (abgelehnt,
     wenn die Begleitdatei seit dem Lesen geändert wurde). Die **Aktenzuordnung** endet mit der Begleitdatei. Eine
     `quelle` in `akte.toml`, die das Dokument nennt, ändert das Programm nicht: `akten sync` meldet sie als `verweis`.
  4. Der Index wird aufgefrischt.
- **Es kommt nicht wieder:** der Eingang (alle Quellen: Eingang, Dateien, Ordner, ZIP-Mitglieder, Mail-Anhänge,
  `uebernehmen`, `akten add`) prüft nach „schon im Archiv“ den Vermerk; ein Inhalt darin wird nicht gelesen, nicht
  gesendet, nicht abgelegt und steht als `entfernt` (ausgelassen, kein Fehler) auf der Liste „nicht aufgenommen“. Eine
  Quelle im Eingang bleibt dort liegen. Ein entferntes Mail-Gespräch kommt auch über `dokumente mailtexte` nicht zurück:
  jedes Gespräch, das eine Mail mit dem entfernten Dokument teilt (dieselben Mails oder um eine neue Mail gewachsen), ist
  „entfernt“, nicht gelesen, nicht gesendet, auch nicht mit `--lokal` oder `--nur-zurueckgehaltene --lokal` (eine Zeile
  `entfernt` mit dem Hinweis `papierkram dokumente entfernen --wiederzulassen <id>`; Abschnitt „Mail-Texte als Dokumente“).
  Nach `--wiederzulassen` kommt es normal hinein (ein gewachsenes als ein neues Dokument). Ist der Vermerk unlesbar, scheitert jede Datei des Laufs (nichts wird abgelegt).
- **`--liste`** zeigt den Vermerk: was wann von wem warum entfernt wurde und ob es wieder zugelassen ist.
- **Weg zurück:** `--wiederzulassen <id>` (mindestens 8 Zeichen) markiert den Eintrag mit `wieder_zugelassen_am` und
  `_von`; er bleibt als Geschichte stehen, hält die Datei aber nicht mehr fern. Der nächste Eingang, der die Datei
  sieht, legt sie neu ab (mit neuer Abschrift und Herkunft; Schlagwörter, Akten und Verknüpfungen von früher stehen im
  Vermerk und werden nicht von selbst wiederhergestellt). Die Datei muss dafür noch irgendwo liegen (Mail, Ordner):
  die Cloud-Sicherung hat sie nach dem nächsten `backup run` nicht mehr.
- **Sicherung:** der Vermerk liegt im Archivordner und wird mitgesichert. Der nächste `backup run` löscht entfernte
  Dokumente auch aus der Cloud-Kopie (Manifest-Einträge und Blobs von Original und Begleitdatei; „N entfernte
  Dokumente aus der Sicherung gelöscht“), `backup verify` ist davor und danach stimmig, und `backup restore
  --dokumente` holt ein Dokument aus dem Vermerk nie zurück, auch nicht aus einem älteren Manifest (`docs/backup.md`).
  Bis zu diesem Lauf liegen sie noch in der Cloud.
- Agenten führen `--ja` nur auf Gunnars ausdrückliche Anweisung für benannte Dokumente oder eine benannte Auswahl aus
  (`CLAUDE.md`).

## Ausschließen (`papierkram dokumente ausschliessen`)

Eine Quelle der Liste „nicht aufgenommen“, die nie ins Archiv soll (z. B. ZIP-Anhänge von Phishing-Mails, keine
Unterlage), für immer ausschließen. `dokumente entfernen` kennt nur, was schon im Archiv lag; dies ist das
Gegenstück für Quellen, die nie hineinkamen. Code: `src/papierkram/documents/notfiled/` (`ExclusionRecord`,
`ExclusionEntry`, `ExcludedSources`), Befehl `documents/commands/dokumente_ausschliessen_command.py`.

```
papierkram dokumente ausschliessen <eintrag>… [--ja --grund TEXT]
papierkram dokumente ausschliessen --liste
papierkram dokumente ausschliessen --wiederzulassen <eintrag>
```

- **Auswahl:** `<eintrag>` ist der `eintrag` einer Zeile (`nicht-aufgenommen` zeigt die ersten 8 Zeichen, `--json`
  ihn ganz) oder ihre `id` (SHA-256, wenn die Bytes gelesen wurden), jeweils ab 8 Zeichen. Ein Eintrag, der nicht
  (mehr) auf der Liste steht, oder ein mehrdeutiger ist ein Fehler, der ihn nennt; dann wird nichts geändert. Eine
  schon ausgeschlossene Zeile wird genannt und übergangen.
- **Vorschau zuerst:** ohne `--ja` zeigt der Befehl je Zeile Eintrag, Name, Größe, Fundort und den bisherigen Grund;
  es wird nichts geändert. Die letzte Zeile nennt den Befehl.
- **`--ja` braucht `--grund TEXT`** (sonst Fehler, nichts geändert). Unter der Laufsperre:
  1. Der **Vermerk** `daten/dokumente/ausgeschlossen.toml` bekommt je Quelle einen Eintrag `[[ausgeschlossen]]`:
     `schluessel` (der Schlüssel der Zeile, also der Ort: `mail:<Message-ID>:<Anhang>`, `datei:<Pfad>`,
     `eingang:<Pfad>`, ein ZIP-Mitglied mit `!/<Pfad im Archiv>`), `id` (SHA-256, nur wenn die Liste ihn kannte),
     `name`, `groesse`, `fundort`, `grund`, `vorher_grund`, `vorher_text` (der Grund der Zeile davor),
     `ausgeschlossen_am`, `ausgeschlossen_von`. Geschrieben über `AtomicWriter`, vor dem Ersetzen zurückgelesen.
  2. Die Zeile steht sofort als `ausgeschlossen` (Art `ausgelassen`) auf der Liste.
  Beim Ausschließen wird von der Quelle nichts geöffnet, entpackt oder gesendet; ein nie gezogener Mail-Anhang
  wird auch nicht gezogen (der Schlüssel ist der Ort, nicht der Inhalt).
- **Es kommt nicht wieder:** jeder Lauf fragt den Vermerk, bevor er eine Quelle öffnet: `dokumente mails` je
  Anhang nach dem Ort (eine Mail, in der sonst nichts verlangt ist, wird gar nicht gelesen; wird sie für einen
  anderen Anhang gelesen, schreibt das Mail-Modul alle Anhänge in den Bereitstellungsordner, der ausgeschlossene
  wird ungelesen gelöscht wie jeder vom Index verworfene), ein ZIP-Archiv vor dem Entpacken (nach dem Ort, nach dem
  Hashen auch nach dem Inhalt), ein ZIP-Mitglied vor dem Schreiben, jede andere Quelle (Eingang, schneller Eingang,
  Dateien, Ordner, `uebernehmen`, `akten add`, Mail-Gespräche von `mailtexte` und Scans, soweit sie über den
  Eingang laufen) vor dem Hashen nach dem Ort und danach nach dem Inhalt (dieselben Bytes an einem anderen Ort
  bleiben auch draußen; schon Abgelegtes bleibt abgelegt). Sie steht dann als `ausgeschlossen` auf der Liste,
  ist kein Fehler (Exit-Code 0), wird nie erneut versucht, auch nicht mit `--nochmal`, und bleibt liegen, wo sie
  liegt. Ist der Vermerk unlesbar, bricht der Lauf ab (nichts wird aufgenommen).
- **Für einen Mail-Anhang** gilt der Ausschluss nur diesem Anhang, nicht der ganzen Mail (außer die Zeile ist ein
  Mail-Gespräch von `mailtexte`).
- **`--liste`** zeigt den Vermerk: was wann von wem warum ausgeschlossen wurde und ob es wieder zugelassen ist.
- **Weg zurück:** `--wiederzulassen <eintrag>` (ab 8 Zeichen) markiert den Eintrag mit `wieder_zugelassen_am` und
  `_von`; er bleibt als Geschichte stehen, hält die Quelle aber nicht mehr fern, und die Zeile bekommt ihren
  früheren Grund zurück. Der nächste Lauf, der die Quelle sieht, behandelt sie normal.
- **Sicherung:** der Vermerk liegt neben `entfernt.toml` im Archivordner und wird mit ihm gesichert
  (`backup run`, `docs/backup.md`); `DocumentStore` übergeht ihn beim Lesen der Jahresordner.
- Agenten führen `--ja` nur auf Gunnars ausdrückliche Anweisung für benannte Einträge aus (`CLAUDE.md`).

## Kommandos

| Kommando | Zweck |
|---|---|
| `eingang [--dry-run] [--lokal] [--budget USD] [--limit N] [--parallel N] [--modell ID] [--nochmal] [--ausfuehrlich] [--json]` | alles aus `inbox/` einsortieren: Bankdateien importieren, Dokumente ablegen; zuerst `--dry-run` (Abschnitt „Der Eingang für alles“) |
| `dokumente intake [pfade…] [--akte K] [--tag T]… [--ohne MUSTER]… [--mit-beipack] [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--nochmal] [--dry-run] [--ausfuehrlich] [--json]` | Eingang, Dateien oder Ordnerbäume transkribieren und ablegen; Vorschau mit `--dry-run` (nichts gesendet, nichts abgelegt; nur die Liste „nicht aufgenommen“ wird aufgefrischt) |
| `dokumente mails [wörter…] [Filter] [--alle-mails] [--ids ID…] [--bilder] [--ohne-absender TEIL]… [--ohne-anhang MUSTER]… \| [--nur-anhang MUSTER]… [--mit-beipack] [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--nochmal] [--dry-run] [--ausfuehrlich] [--json]` | Dokument-Anhänge ausgewählter Mails ins Archiv (Filter wie `mail search`) |
| `dokumente mailtexte [--since D] [--until D] [--ids ID…] [--ohne-id ID…] [--ohne-betreff MUSTER]… [--ohne-absender TEIL]… [--ohne-konto TEIL]… [--nur-zurueckgehaltene] [--namen-nachholen] [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--nochmal] [--dry-run] [--ausfuehrlich] [--json]` | Mail-Schriftwechsel (der Text der Mails nach `regeln/mailtexte.toml`) als Dokumente, ein Gespräch je Dokument; Vorschau, Zurückhalten, `--limit` als Probe (Abschnitt „Mail-Texte als Dokumente“) |
| `dokumente mailtexte --nicht-ausgewaehlt [--grund CODE] [--since D] [--until D] [--ausfuehrlich] [--json]` | nicht ausgewählte Mails einsehen (Zahl je Grund, die Mails eines Grundes, Standard `keine_regel`, neueste zuerst); nur lesend, ohne Sperre und API |
| `dokumente nicht-aufgenommen [--art gescheitert\|ausgelassen] [--grund CODE] [--quelle mail\|datei\|eingang] [--json]` | was ein Lauf ansah und nicht ablegte: Liste „nicht aufgenommen“ mit Grund, Fundort, Versuchen und bezahlten Aufrufen |
| `dokumente dubletten [liste\|suchen\|verknuepfen <haupt> <fassung>\|trennen <a> <b>] [--dry-run] [--trotzdem] [--json]` | dasselbe Papier in zwei Dateien: Fassungen zeigen, `suchen` (listet nur, verknüpft nie), von Hand verknüpfen, trennen |
| `dokumente transkribieren <ref> [--modell ID] [--alles] [--api-erlauben] [--json]` | neu transkribieren; Handänderungen bleiben |
| `dokumente einstufen [--dry-run] [--budget USD] [--parallel N] [--limit N] [--nochmal] [--modell ID] [--tag T] [--seit D] [--bis D] [--ausfuehrlich] [--json]` | Wichtigkeit und Kategorie für archivierte Dokumente: ein kleiner pseudonymisierter Textaufruf je Dokument, das ihn bekommen darf, sonst Schätztabelle; **echter API-Aufruf**, zuerst `--dry-run` (Abschnitt „Einstufung“) |
| `dokumente einstufung <ref> [--wichtigkeit N] [--kategorie HAUPT[/UNTER]] [--weg wichtigkeit\|kategorie\|alles]` | Einstufung eines Dokuments zeigen, von Hand setzen oder dem Programm zurückgeben |
| `dokumente uebernehmen [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--nochmal] [--dry-run] [--ausfuehrlich] [--json]` | alte `akten/**/dokumente/` einmalig übernehmen (Quellen bleiben) |
| `dokumente liste [--tag T]… [--akte K] [--bereich KÜRZEL] [--bereich-offen] [--offen] [--wichtig-ab N] [--kategorie HAUPT[/UNTER]] [--nach-wichtigkeit] [--mit-fassungen] [--json]` | Dokumente auflisten (`--bereich`: Trennzettel-Kürzel eines Scan-Stapels, `--bereich-offen`: Zettel noch nicht gescannt; `--wichtig-ab`, `--kategorie`, `--nach-wichtigkeit`: Einstufung) |
| `dokumente zeige <ref> [--text] [--json]` | ein Dokument mit allen Angaben, Herkunft, Fassungen, Bereich, Scan-Hinweis, Wichtigkeit und Kategorie |
| `dokumente suche <wörter…> [--tag T]… [--bereich KÜRZEL] [--bereich-offen] [--wichtig-ab N] [--kategorie HAUPT[/UNTER]] [--nach-wichtigkeit] [--mit-fassungen] [--json]` | Schlagwort- und Volltextsuche mit Erweiterung |
| `dokumente fristen [--alle] [--stichtag D] [--json]` | offene Fristen, Zahlungen, Handlungsbedarf |
| `dokumente tag add\|remove <ref> <tag>…` | Schlagwörter setzen oder entfernen (`erledigt`, `bezahlt`) |
| `dokumente tags [--json]` | alle Schlagwörter mit Anzahl, Beschreibung, `neu` |
| `dokumente tags umbenennen <alt> <neu>` | ein Schlagwort in allen Begleitdateien ersetzen (führt zusammen) |
| `dokumente akte <ref> <bereich/akte> [--entfernen]` | Dokument einer Akte zuordnen oder lösen; warnt bei unbekannter Akte |
| `dokumente reindex [--pruefen] [--json]` | Index aus den Begleitdateien neu aufbauen, Unstimmigkeiten melden; mit `--pruefen` Exit-Code 1 bei Problemen |
| `dokumente entfernen <ref>… [--mail-adresse A]… [--ja --grund TEXT]`, `--liste`, `--wiederzulassen <id>` | Dokumente wieder aus dem Archiv nehmen (ohne `--ja` nur Vorschau), Vermerk `entfernt.toml` zeigen, wieder zulassen (siehe „Entfernen“) |
| `dokumente ausschliessen <eintrag>… [--ja --grund TEXT]`, `--liste`, `--wiederzulassen <eintrag>` | Quellen der Liste „nicht aufgenommen“ für immer ausschließen (ohne `--ja` nur Vorschau), Vermerk `ausgeschlossen.toml` zeigen, wieder zulassen (siehe „Ausschließen“) |
| `dokumente bereich <ref> [<kürzel> [text…]] [--offen \| --kein]` | Bereich (Trennzettel-Kürzel und Text) eines Dokuments zeigen, von Hand setzen, als offen markieren oder entfernen (`docs/scan.md`) |
| `scan lauf`, `scan stand`, `scan trennen\|verbinden\|seite\|trenner` | Scan-Stapel zu Dokumenten, Bilanz und Korrekturen (`docs/scan.md`, nicht hier) |
| `akten add <datei> --akte K\|_unsortiert [--art A] [--datum D] [--titel T] [--from-inbox] [--verschieben] [--lokal] [--modell ID]` | wie `intake` für eine Datei, mit Akte (`docs/akten.md`) |
| `backup restore --dokumente` | fehlende Archivdateien aus der Cloud zurückholen (`docs/backup.md`) |

## Der API-Schlüssel und was an die API geht

- Der Schlüssel steht als Zeile `CLAUDE_API_KEY=<Schlüssel>` in `<Repo>/.env` (von git ausgenommen) oder in
  der Umgebungsvariablen `CLAUDE_API_KEY`; die Umgebung hat Vorrang. Das SDK würde `ANTHROPIC_API_KEY`
  lesen, deshalb übergibt das Programm den Schlüssel ausdrücklich.
- **Er erscheint nie** in Ausgabe, Log, Fehlermeldung oder Test; ein kaputtes `.env` wird nur mit
  Zeilennummer gemeldet. Fehlt er, sagt der Fehler, wohin er gehört. Agenten zeigen, lesen oder kopieren
  `.env` nie.
- An die API gehen nur Dateien, die `dokumente intake`, `dokumente mails`, `dokumente mailtexte`,
  `dokumente transkribieren`, `dokumente uebernehmen`, `dokumente einstufen`, `dokumente mailtexte --namen-nachholen`,
  `scan lauf` (Seitenbilder, Abschriften fürs Ordnen, Kopf-Aufruf; `docs/scan.md`) oder `akten add` ohne `--lokal` zur API schicken (`einstufen` nur Titel, Absender, Datum, Schlagwörter, Zusammenfassung und die ersten 3.000 Zeichen der Abschrift, pseudonymisiert, nie die Datei; Wer einen Aufruf bekommt: Abschnitt „Einstufung“): das
  Dokument selbst (PDF, Bild; eine `.txt` als Text), bei einem lokal gelesenen Typ (Word, Excel, CSV, HTML …) **nur der
  lokal ausgelesene Text**, höchstens die ersten 60.000 Zeichen (bei einem Mail-Gespräch `.mailtext` die letzten
  60.000), nie die Datei, der Dateiname mit der Typbezeichnung (beim Abschreiben auch die Seitenzahl), der Katalog der
  Schlagwörter mit Beschreibungen, das heutige Datum und Hinweise (Datum, Titel, Absender, Schlagwörter, eine Notiz). Aufrufe, die **nur Text** senden (Kopf-Aufruf auf lokal gelesenem Text, `.txt`, Einordnung, Einstufung), gehen pseudonymisiert hinaus (Abschnitt „Pseudonymisierte Textaufrufe“); auch das Ordnen von `scan lauf` (nur Text) geht pseudonymisiert hinaus. **Nie** an die API gehen
  Dateien in `daten/inbox/dokumente/lokal/` **in jeder Tiefe und auf jedem Weg** (Eingang, Pfad,
  `akten add`; vor der Wahl des Transkribierers ein zweites Mal geprüft; der Eingangslauf liest nur die Dateien direkt
  in `lokal/`, eine tiefer liegende Datei kommt nur als ausdrücklicher Dateipfad hinein und ist dann immer lokal, ein
  Ordner unter `daten/inbox/` als Pfad wird abgelehnt), Dateien mit `--lokal` und
  Dokumente mit `nur_lokal = true`
  (Textebene lokal, keine Metadaten geraten), Dateien mit einem Namen aus `[privat] nur_lokal` im Dateinamen und
  Mail-Gespräche mit einem solchen Namen (siehe „Private Namen“; mit `[pseudonym] familiengespraeche_zur_api = true` gehen sie pseudonymisiert durch den Kopf-Aufruf, siehe „Pseudonymisierte Textaufrufe“; nur für unklare Gespräche gehen Betreff, Beteiligte,
  getroffene Vornamen, Familienname und Ausschnitte um den Namen pseudonymisiert an die API, die Namen als Platzhalter, um sie einzuordnen). Entschieden wird nach der Identität der Ordner, nicht nach
  der Schreibweise: auch `\\?\C:\…`, ein UNC-Pfad auf denselben Ordner, eine Verknüpfung (Junction) in
  `lokal/` hinein oder aus `lokal/` heraus führen nicht an die API. Lässt sich der Ort nicht feststellen,
  gilt die Datei als lokal. Der Eingang des Archivs ist vom Eingang der Bankimporte
  getrennt, damit ein Kontoauszug nicht aus Versehen bei der API landet; Kontoauszüge in Ordnerbäumen und
  Mail-Anhängen halten die Regeln aus „Kontoauszüge gehen nie an die API“ fern (für Tabellen und Office-Dateien samt
  ZIP-Mitgliedern auch `BankRule`). Ein ZIP-Archiv selbst geht nie an die API; jedes Mitglied durchläuft dieselben Regeln
  wie eine einzelne Datei, auch den Ordner `lokal/`: ein Archiv dort bleibt mit allen Mitgliedern lokal. Antwortet wegen einer
  Verweigerung ein Ersatzmodell der API, steht dieses in `[transkription] modell`.
- Echte API-Aufrufe gibt es nur auf Gunnars Anweisung; Tests laufen ohne Netz (`FakeTranscriber`).
- Der Client spricht immer `https://api.anthropic.com` an; `ANTHROPIC_BASE_URL` und `ANTHROPIC_API_KEY` aus
  der Umgebung zählen nicht. Nur `[dokumente] api_url` ändert den Endpunkt.
- Kosten: auch abgelehnte, abgeschnittene, unvollständige und unbrauchbare Antworten werden bezahlt, zählen in
  den Kosten der Datei und des Laufs und werden je Inhalt vermerkt (siehe „Bezahlt und gescheitert“) (`dokumente transkribieren` zeigt sie beim Fehlschlag als
  „Kosten des fehlgeschlagenen Aufrufs“, in `--json` mit `fehler`); Cache-Schreiben zum 1,25-fachen Eingabepreis (beim 1-Stunden-Cache langer PDFs zum doppelten), Cache-Lesen
  zum Lesepreis des Modells.
- Die Abschrift muss für jede Seite der Datei einen Marker `<!-- Seite N -->` haben (Groß-/Kleinschreibung,
  „Seite 1 von 3“, „Seite 1/3“, Leerraum und Text daneben in derselben Zeile sind gleichgültig; ein Bild oder
  eine einseitige Datei ganz ohne Marker ist vollständig); fehlen Seiten, wird nichts gespeichert („Abschrift unvollständig: Seite(n) … fehlen“), die Datei bleibt liegen - erneut versuchen,
  bei schwierigen Vorlagen mit `--modell claude-opus-5-5`.
- Modelle: Standard `claude-sonnet-5-5`, `claude-opus-5-5` wählbar (`--modell`, Handschrift, schlechte
  Scans). Alle anderen werden abgelehnt.

## Einstellungen (`settings.toml`, nur Gunnar)

| Schlüssel | Bedeutung |
|---|---|
| `[dokumente] modell` | Standardmodell (`claude-sonnet-5-5` oder `claude-opus-5-5`); `--modell` gilt vorrangig |
| `[dokumente] max_output_tokens` | Obergrenze der Antwort je Aufruf, 1024 bis 128000, Standard 64000; bestimmt, wie lange PDFs in Seitenbereiche geteilt werden |
| `[dokumente] api_url` | Endpunkt der API (https), Standard `https://api.anthropic.com` |
| `[analysis] regeln` | Ordner der Regeln, in dem auch `tags.toml` liegt (sonst `<Repo>/regeln`) |
| `[akten] verzeichnis` | Ort von `akten/` (für die Übernahme und die Akten-Prüfung) |
| `[eingang] ordner` | voller Pfad des schnellen Eingangs für `papierkram eingang` (`""` schaltet ihn ab); ohne Angabe `<Repo>/inbox`, nur beim Standard-Datenverzeichnis |
| `[privat] nur_lokal`, `familienname` | Namen, deren Träger nie an die API gehen (siehe „Private Namen“) |
| `[pseudonym] personen`, `orte`, `firmen`, `sonstiges` | Begriffe, die kein Textaufruf im Klartext zeigt (siehe „Pseudonymisierte Textaufrufe“) |
| `[pseudonym] familiengespraeche_zur_api` | Schalter, Standard `false`: Gespräche mit privatem Namen pseudonymisiert über die API statt nur lokal |
| `[mailtexte] korrespondenten` | Gunnars persönliche Gegenseiten (Adresse, Domain, `von:` = nur als Absender, `!` = Ausnahme), deren Mails `dokumente mailtexte` immer aufnimmt (siehe „Mail-Texte als Dokumente“, Auswahl) |

Alle Schlüssel sind optional; Standardwerte stehen im Code.

## Private Namen: nur lokal (`[privat]` in `settings.toml`)

Gunnar legt in **seiner** `settings.toml` (nie im Repo, nie committet) eine Liste von Namen an, die nicht an die API
sollen:

```
[privat]
nur_lokal = ["Vorname1", "Vorname2"]
familienname = "Nachname"
```

`nur_lokal` sind die Vornamen (oder ganze Namen) der Familie, `familienname` ist optional. Fehlt der Abschnitt, ist die
Liste leer und nichts ändert sich. Agenten schlagen die Zeilen nur vor, Gunnar trägt sie ein.

- **Regel des Treffers** (`documents/name_pattern.py`): ganze Wörter, ohne Groß-/Kleinschreibung, `ä` = `ae`, `ß` = `ss`,
  Akzente egal; `*` steht für beliebig viele Buchstaben oder Ziffern innerhalb eines Wortes, `?` für genau eines, Leerraum
  und Satzzeichen im Muster für beliebig viele Trennzeichen. „Tom“ trifft „Tom“ und „Tom Beispielmann“, nicht „Atomstrom“.
  In Dateinamen zählt der Name ohne Endung; `_`, `-`, `.` und Ziffern trennen Wörter („Tilda_Zeugnis2024.pdf“ trifft „Tilda“).
- **Dateinamen aller Quellen** (Eingang, Ordnerbaum, ZIP-Mitglieder nach Mitglieds- und Archivname, Mail-Anhänge von
  `dokumente mails`): ein Treffer macht die Quelle **im selben Lauf** zu `nur_lokal`, ohne Rückfrage und ohne zweiten
  Lauf. Vorschau, Lauf und JSON führen sie als eigene Gruppe („Nur lokal wegen Name im Dateinamen“, JSON
  `nur_lokal_wegen_name`, je Datei `muster` und Quelle). Der **Inhalt** von Dokumentdateien wird **nicht** geprüft: ein Scan
  lässt sich vorher nicht lesen, und Gunnars eigene Papiere nennen seine Familie ständig. `dokumente mails` kennt nur die
  Dateinamen-Regel.
- **Mail-Schriftwechsel** (`dokumente mailtexte`): siehe dort („Private Namen im Gespräch“). Lässt sich ein Gespräch bei
  der Prüfung nicht lesen, gilt es als Treffer (fail closed): lokal, nie an die API. Mit dem Schalter `[pseudonym] familiengespraeche_zur_api = true` geht ein Gespräch mit Treffer stattdessen pseudonymisiert durch den Kopf-Aufruf (siehe „Pseudonymisierte Textaufrufe“); unlesbare bleiben lokal.

## Pseudonymisierte Textaufrufe (`[pseudonym]` in `settings.toml`)

Die Textaufrufe des Archivs gehen pseudonymisiert hinaus: der Kopf-Aufruf auf lokal gelesenem Text (Office,
Tabellen, HTML, Mail-Gespräche `.mailtext`), die Abschrift einer `.txt`, der Einordnungsaufruf der privaten Namen, der Aufruf von `dokumente einstufen` und das **Ordnen** von `scan lauf` (jedes Fenster
und eine Klärung ohne Bild; die Antwort wird vor dem Zwischenspeichern und vor dem Plan zurückübersetzt, `docs/scan.md`).
**PDF- und Bild-Aufrufe nicht** (nicht Teil dieser Stufe; ihr Systemtext nennt weiter Gunnar), ebenso nicht die Bildaufrufe von
`scan lauf`: die Seitenaufrufe und die Klärung mit Bildern (`ordnen_klaeren`). Code:
`src/papierkram/documents/pseudonym/` (die Modul-Docstrings sind die Beschreibung).

- **Eine Schreibweise, ein Platzhalter:** jede Schreibweise eines Listenbegriffs ohne Joker (Groß-/Kleinschreibung, ä/ae, ß/ss,
  Musterstr./Musterstraße, Genitiv) bekommt je Aufruf **einen** Platzhalter und wird auf die zuerst gesehene Schreibweise
  zurückübersetzt (vorher bekamen „Konrad“ und „KONRAD“ zwei); Begriffe mit Joker behalten einen Platzhalter je Wort.
- **Ablauf:** Vor dem Aufruf werden empfindliche Zeichenfolgen zu Platzhaltern `[ART-n]`: `VORNAME`, `NACHNAME`, `PERSON`,
  `FIRMA`, `ORT`, `BEGRIFF` (aus der Liste), `MAIL`, `IBAN`, `BIC`, `TEL`, `STEUER`, `SVNR`, `KVNR`, `GEBURT`, `KFZ`,
  `NUMMER` (aus Mustern), `TEXT` (ein Platzhalter, der schon im Text stand). Die Nummerierung gilt **je Aufruf** (keine
  dauerhafte Tabelle: zwei Aufrufe lassen sich über keinen Platzhalter verbinden); dieselbe Zeichenfolge bekommt im Aufruf
  denselben Platzhalter. Das Modell bekommt einen Hinweis, Platzhalter wörtlich zu übernehmen und nie zu raten. Der
  Systemtext (Programmtext, Gunnars Name) wird nur mit den Begriffen der Liste maskiert. Die Antwort (alle Felder) wird
  vor dem Speichern zurückübersetzt: das Archiv hält immer den echten Text. Eine Antwort mit einem Platzhalter, den der
  Aufruf nie sandte, wird abgelehnt: nichts gespeichert, der Aufruf ist bezahlt (bezahlter Fehlschlag wie eine unbrauchbare
  Antwort). Nennt die Antwort einen geschützten Begriff, den die Anfrage nicht enthielt, ist das seit 2026-12-02 **ein Hinweis,
  kein Fehler** (gesendet wurde er nie): die Antwort wird gespeichert, der Lauf meldet je Art „Antwort nennt einen geschützten
  Begriff (Art …), der nicht gesendet wurde - mögliche Lücke der Maskierung oder vom Modell erschlossen“ mit der Zahl der
  Antworten (Eingang, `mailtexte`, `--namen-nachholen`, `transkribieren`, Scan-Kopf; bei Einordnung und `einstufen` nur im
  Log), nie den Begriff selbst. Kann der Pseudonymisierer nicht
  laufen (kaputte Tabelle `[pseudonym]`/`[privat]`, interner Fehler), geht der Textaufruf nicht hinaus und die Datei steht
  als gescheitert; PDF- und Bild-Aufrufe laufen weiter.
- **Begriffsliste** (nur in Gunnars `settings.toml`, nie im Repo; Agenten schlagen Zeilen nur vor):

  ```
  [pseudonym]
  personen  = ["Vorname", "Nachname"]
  orte      = ["Musterstraße", "12345", "Musterstadt"]
  firmen    = ["Arbeitgeber GmbH"]
  sonstiges = ["eigene-domain.de"]
  familiengespraeche_zur_api = false
  ```

  `[privat] nur_lokal` (als `VORNAME`) und `familienname` (als `NACHNAME`) zählen automatisch. **Treffer:** ganze Wörter,
  ohne Groß-/Kleinschreibung, `ä` = `ae`, `ö` = `oe`, `ü` = `ue`, `ß` = `ss`, Akzente egal; `*`/`?` wie bei `[privat]`;
  Leerraum, Satzzeichen und Zeilenumbruch in einem Begriff aus mehreren Wörtern treffen jede Folge davon; der Genitiv
  (`Eidmanns`, `Thomas'`, `Müller's`) wird gefunden, das `s` bleibt außerhalb des Platzhalters; ein Begriff auf `-straße`
  findet auch `-str.` und `-strasse` mit oder ohne Bindestrich. Jedes Wort eines Namens einzeln eintragen, dann sind auch
  `Nachname, Vorname` und `vorname.nachname@` gedeckt. Fehlt die Tabelle: keine eigenen Begriffe (nur die Muster); ein anderer
  Schlüssel oder ein falscher Typ: der Pseudonymisierer lehnt jeden Textaufruf ab (fail closed).
- **Muster ohne Liste** (`sensitive_patterns.py`): der lokale Teil jeder Mailadresse (die Domain bleibt lesbar), IBAN, BIC
  neben einer IBAN oder nach BIC/SWIFT, Telefonnummern, Steuernummer/Steuer-ID, SV- und KV-Nummer, das Datum nach
  geb./geboren/Geburtsdatum, Kfz-Kennzeichen, lange Kennungen (ab 6 Ziffern; Buchstaben mit mindestens 4 Ziffern und
  7 Zeichen; Ziffernblöcke ab 8 Ziffern; der Wert nach Kundennummer/Vertragsnr./Aktenzeichen u. ä. mit mindestens 3 Ziffern).
  Daten, Beträge, Prozente, Jahre und Jahresspannen bleiben lesbar.
- **Bericht:** Der Lauf nennt „Pseudonymisiert: N Textaufruf(e) mit zusammen M Ersetzung(en) …“ (JSON `pseudonymisiert` mit
  `aufrufe`, `ersetzungen`; je Datei `pseudonymisiert`), nie einen Begriff. `--dry-run` weist darauf hin, dass Textaufrufe
  pseudonymisiert hinausgehen, und wie viele Begriffe eingetragen sind (oder dass der Pseudonymisierer nicht laufen kann).
  Die Begleitdatei bekommt einen Kommentar `# Pseudonymisiert: Kopf aus pseudonymisiertem Text erstellt (N Ersetzungen),
  JJJJ-MM-TT` (jede Transkription erneuert ihn, eine nicht pseudonymisierte entfernt ihn). `prompt_version` bleibt
  (der Platzhalter-Hinweis ist ein eigener Block vor dem Text).
- **Der Schalter `familiengespraeche_zur_api`** (Standard `false`; Wirkung auf Gespräche mit privatem Namen: siehe „Mail-Texte
  als Dokumente“, „Private Namen im Gespräch“). Aus: an der Regel „privater Name = lokal“ ändert sich nichts.
- **Nachholen** (`papierkram dokumente mailtexte --namen-nachholen [--dry-run] [--budget USD] [--limit N] [--parallel N]
  [--modell ID] [--ausfuehrlich] [--json]`): nur mit dem Schalter (sonst Fehler, nichts gelesen oder gesendet); nicht
  kombinierbar mit `--lokal`, `--nur-zurueckgehaltene`, `--nur-einordnen`, `--ohne-inhalt`, `--ids`, `--since`, `--until`,
  `--akte`, `--tag`. Genommen werden archivierte Dokumente, deren Original eine `.mailtext` ist, mit `nur_lokal = true`,
  `[transkription] quelle = lokal`, ohne Fassung, deren Text einen Treffer in `[privat]` hat und von deren Mails keine zu einem
  heute zurückgehaltenen Gespräch gehört. Je Dokument **ein** pseudonymisierter Kopf-Aufruf (wie `dokumente transkribieren
  --api-erlauben`: Felder des Modells ersetzt, Handänderungen bleiben, alter Titel und Absender als Hinweis, Bankregel
  geprüft); nichts wird neu abgelegt, Datei, id, Text und Akten bleiben, `nur_lokal = true` bleibt (andere Wege behandeln es
  weiter als lokal; ein späteres `transkribieren` braucht weiter `--api-erlauben`). Neueste zuerst, `--limit` nimmt die N
  neuesten; das Budget wird vor jedem Aufruf geprüft (gemessen plus Schätzung der laufenden; Standarddeckel 10 USD);
  `--parallel` Aufrufe gleichzeitig; setzt fort (ein nachgeholtes Dokument hat `quelle` api). Die Vorschau zeigt Zahlen
  (lokale Gespräche ohne API-Kopf, davon ohne Namen = aus anderem Grund lokal, zurückgehalten) und die Schätzung. Ein
  abgelehnter oder fehlender Schlüssel stoppt den Lauf, andere Fehler werden genannt (Exit-Code 1). Echter Aufruf: kostet Geld,
  nur auf Gunnars Anweisung, zuerst `--dry-run`. Unter der Laufsperre; danach Sicherung, wenn fällig. JSON-Schlüssel
  `namen_nachholen`.

## Sicherung

`daten/dokumente/` ist ein zweiter gespiegelter Baum der Cloud-Sicherung: je Datei einmal, verschlüsselt,
unter dem SHA-256. Eine geänderte Begleitdatei (Schlagwort, Neu-Transkription) wird erneut hochgeladen;
der frühere Stand bleibt in der Cloud. Der Vermerk `entfernt.toml` wird mitgesichert; entfernte Dokumente löscht der
nächste Lauf auch aus der Cloud (siehe „Entfernen“). Einzelheiten und Wiederherstellung: `docs/backup.md`.

## Grenzen

- Die Sicherung hasht bei jedem Lauf das ganze Archiv neu; bei sehr vielen Dokumenten wird das spürbar.
- Ein Stapellauf (Batch-API) ist nur für `scan lauf --batch` gebaut (`docs/scan.md`, „Batch-Modus“); für den Eingang (`eingang`, `dokumente intake`) und `dokumente einstufen` nicht gebaut: ein Rückstau läuft dort über `--budget` und `--parallel`.
- Frühere Stände geänderter Begleitdateien bleiben in der Cloud für immer liegen; ein Aufräumen alter
  Blobs gibt es noch nicht.
- Mail-Modul und Archiv haben je eine eigene FTS-Abfrage; eine gemeinsame Klasse für beide steht aus.
- `bezahlt` setzt nur Gunnar (oder das Papier selbst); ein Abgleich mit Buchungen gibt es nicht.
- Fremde `temp_*`-Dateien im Archiv werden ignoriert und nie aufgeräumt; `reindex` nennt sie.
- `dokumente tags umbenennen` überspringt Begleitdateien, die lesbar, aber nicht im Index sind
  (Dubletten).
- Kontoauszüge: `banking` kennt nur Sparkasse-Layouts, andere Banken fängt nur der Stichwortverdacht; ein Scan
  ohne Textebene nur der Ordnername und die Vorschau (siehe „Kontoauszüge gehen nie an die API“).
- Ein Textabdruck braucht mindestens 200 Zeichen Textebene; Scan neben Original erkennt nur der
  `VersionMatcher`, der vorsichtig ist (verknüpft wird immer von Hand: `dubletten verknuepfen`). `dubletten suchen` liest
  Scans ohne Textebene bei jedem Lauf neu (es gibt keinen Negativ-Merker).
- `zeige` kennzeichnet ein ungültiges `fassung_von` nur als „(nicht im Archiv)“ bzw. mit dem Ziel; die
  Meldung steht in `reindex`.
- Strg+C im Lauf ist nur über einen im Arbeiter ausgelösten Abbruch getestet, nicht über eine echte Konsole.
- Seitenbereiche sind mit gefälschten Antworten getestet; **vor dem ersten echten Lauf wurde kein echter API-Aufruf
  mit dem Seitenbereich-Code gemacht.** Ungeprüft sind u. a., ob das Modell sich an „nur die Seiten a bis b“ hält und die
  Kopffelder des ganzen Dokuments im ersten Aufruf richtig schreibt, ob ein Ersatzmodell den Cache des Hauptmodells
  lesen kann (sonst voller Eingabepreis für diesen Teil; die Kosten werden aus der Nutzung gemessen) und ob die
  API 1-Stunden-Schreibvorgänge so meldet, wie die Preisrechnung annimmt.
- Ein sehr langes PDF (mehrere hundert Seiten, bei etwa 3.850 Eingabe-Tokens je Seite) kann das Kontextfenster des
  Modells überschreiten, obwohl es unter 600 Seiten liegt: die API lehnt es dann mit 400 ab (nichts berechnet; die
  Datei bleibt liegen, bei einem lokal nicht lesbaren PDF steht sie als `nicht_lesbar` auf der Liste). Eine lokale Prüfung
  dafür gibt es nicht.
- Ein PDF mit unbekannter Seitenzahl geht in einem Aufruf und kann abgeschnitten werden (einmal bezahlt, danach
  gesperrt, siehe „Bezahlt und gescheitert“); die Kostenschätzung ist dort grob (50 kB je Seite).
- Die Liste „nicht aufgenommen“ kennt nur, was ein Lauf angesehen hat, und wird nicht von selbst bereinigt: Zeilen
  gelöschter oder umbenannter Quellen bleiben, bis die Quelle abgelegt wird; ein Mail-Anhang, der nie gezogen wurde,
  hat keinen SHA-256, und ein zweiter Anhang gleichen Namens in derselben Mail wird mit dem ersten ausgeblendet,
  sobald einer von ihnen abgelegt ist.
- Die Seite `papierkram ui` (`docs/ui.md`) zeigt nur; Berechnung der Dubletten und Ergebnis liegen im Speicher.
- `dokumente mails` zieht vor dem Lauf alle gewählten Anhänge auf die Platte (beim ganzen Rückstau etwa 310 MB mit der alten Auswahl nur der
  PDF-Mails; mit der erweiterten Auswahl ist es mehr, nicht gemessen).
- Lokal gelesene Typen: Grenzen und Lücken der Leser (gegen echte Office-Dateien geprüft; Kommentare und Diagramme ungelesen, Kopf aus den
  ersten 60.000 Zeichen, Bankregel mit Fehlalarmen und Lücken) stehen im Abschnitt „Andere Dateitypen“.
- Pseudonymisierte Textaufrufe (Abschnitt „Pseudonymisierte Textaufrufe“) schützen nur, was auf der Liste steht oder ein Muster trifft:
  - Namen und Orte außerhalb der Liste bleiben lesbar (Gegenseiten, ein Spitzname, ein Tippfehler, eine nicht gelistete
    Straße, ein Ort nur als nicht gelistete Postleitzahl); Domains von Mailadressen bleiben lesbar (die eigene nur, wenn
    gelistet); der Dateiname `Schriftwechsel <Betreff>.mailtext` wird wie der Text maskiert, ein nicht gelistetes Wort im
    Betreff bleibt aber lesbar.
  - Thema, Beträge, Daten und seltene Gegenseiten können einen Fall erkennbar machen; Platzhalter verraten Aufbau (ein `VORNAME`
    neben `NACHNAME` ist ein Familienmitglied).
  - PDF- und Bild-Aufrufe sind nicht pseudonymisiert, und ihr Systemtext nennt weiter Gunnar; der Schlagwortkatalog
    (im Systemtext) wird in Textaufrufen nur mit den Begriffen der Liste maskiert, in PDF- und Bild-Aufrufen gar nicht; das
    Gunnars Vorname in den Programmtexten wird nur maskiert, wenn er unter `personen` steht.
  - Die Klärung mit Bildern (`ordnen_klaeren`) sendet die Abschriften neben den Seitenbildern unmaskiert (Maskieren neben den
    Bildern derselben Seiten schützt nichts).
  - Maskieren kann das Ordnen schwächen: eine Kennung, die auf zwei Seiten verschieden geschrieben ist („VS-2026-004711“ und
    „VS 2026 004711“), bekommt zwei Platzhalter; eine kurze Nummer, die nur mit Bezeichner maskiert wird („Kundennummer: 4711“ gegen
    bloße „4711“), ist auf einer Seite Platzhalter und auf der anderen lesbar; OCR-Fehlschreibungen eines Namens und ein durch
    Silbentrennung zerrissener Name werden gar nicht maskiert. Echter A/B-Vergleich (4 Fenster, 160 Seiten): 2 Fenster gleich, in
    2 Fenstern fasste der maskierte Aufruf Dokumente zusammen, die der unmaskierte getrennt hatte (3 zu 1, 2 zu 1; die getrennten
    waren „mittel“).
