# Dokumentenarchiv (`daten/dokumente/`)

Gunnar führt keine Ablage. Das Archiv ist der eine Ort für seine Papiere: Versicherung, KfW,
Grundsteuer, Rechnungen, Abwasserbescheide, Behördenbriefe, Vereinspost, Unterlagen der Gärtnerei und
von CORAmaps. Er legt Dateien in einen Eingangsordner; jede wird **einmal** von der Claude-API
vollständig abgeschrieben, bekommt Titel, Absender, Schlagwörter und eine Zusammenfassung und wird
daraufhin beurteilt: Ist sie wichtig, muss Gunnar etwas tun, bis wann? Die Abschrift liegt als Textdatei
neben dem Original und ist durchsuchbar. Gesucht und gelesen wird später in der Abschrift, das Original
bleibt unverändert daneben. Code: `src/finanzanalyse/documents/` (`archive/`, `intake/`,
`transcription/`, `commands/`); die Verbindung zu den Akten steht in `docs/akten.md`.

## Grundsätze

- **Dokumente liegen nicht in git.** Der ganze Bestand liegt unter `daten/dokumente/` (gitignored) und geht
  nur verschlüsselt in die Cloud (`docs/backup.md`). Committet werden Code, Doku, `regeln/tags.toml` und
  die Akten (`akte.toml`, Notizen), keine Dokumente.
- **Dateien sind die Wahrheit, die Datenbank ist ein neu aufbaubarer Index.** Original und Begleitdatei
  (Kopf plus Abschrift) enthalten alles über ein Dokument, auch Schlagwörter und Aktenzuordnung. Die
  Tabellen `document*` in `finanz.db` sind ein Spiegel davon (`finanz dokumente reindex` baut sie neu auf).
  Einzige Ausnahme: `document_link` (Dokument <-> Buchung, Gunnars Entscheidungen) steht nur in der DB und
  überlebt jeden Neuaufbau.
- **Die Cloud bekommt nur verschlüsselte Dateien** (age, wie bei den Bankdateien). Lokal ist nichts
  verschlüsselt; das ist Sache der Festplattenverschlüsselung (BitLocker).
- **Nichts wird still verändert oder verworfen.** Originale werden nie überschrieben oder gelöscht; was
  nicht abgelegt werden kann, bleibt mit benanntem Grund liegen.

## Ablage und Namen

```
daten/inbox/dokumente/            Eingang: Dateien hierhin, die API darf sie lesen
daten/inbox/dokumente/lokal/      Eingang für Vertrauliches: nie an die API
daten/dokumente/<jahr>/           das Archiv
  2026-11-14_beispielwerke-jahresabrechnung-strom_a3f9c2e1.pdf   Original, byte-identisch
  2026-11-14_beispielwerke-jahresabrechnung-strom_a3f9c2e1.md    Begleitdatei: Kopf und Abschrift
regeln/tags.toml                  Schlagwort-Katalog (committet)
```

- Name: `<datum>_<kurzname>_<hash8>.<endung>`. `datum` ist das Dokumentdatum, ist es unbekannt, der Tag des
  Eingangs; `<jahr>` ist das Jahr dieses Datums. `kurzname` bildet `TitleSlug` aus Absender und Titel
  (`a-z`, `0-9`, `-`, höchstens 60 Zeichen). `hash8` sind die ersten 8 Hex-Zeichen des SHA-256 des
  Originals. Die Endung steht klein.
- **Der Name wird beim Eingang einmal vergeben und nie geändert.** Ein später korrigiertes `datum` im Kopf
  verschiebt die Datei nicht; so bleiben Pfade, Verknüpfungen und das Backup-Verzeichnis stabil. Der Kopf
  gilt, nicht der Name.
- Zulässige Originale: `.pdf`, `.jpg`/`.jpeg`, `.png`, `.txt`. Eine Endung `.md` ist verboten (die
  Begleitdatei hieße genauso).
- Pfad im Index und in Verknüpfungen: relativ zum Datenverzeichnis, mit `/` (`dokumente/2026/<datei>`).
- Ignoriert im Archiv: `temp_*` (Zwischendateien des atomaren Schreibens), Punktdateien, `desktop.ini`,
  `Thumbs.db`.
- Ein eigener Unterordner des Eingangs statt `daten/inbox/` selbst: `finanz import --inbox` nimmt nur
  Dateien direkt in `daten/inbox/`, `finanz mail extract` schreibt nach `daten/inbox/mail/<ID>/`. Ein
  gemeinsamer Eingang ließe sich nicht so bauen, dass ein nicht erkannter Kontoauszug nie bei der API landet.
  Den Eingang legt der erste `intake`-Lauf ohne Pfade an (`finanz init` nicht).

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
seiten = 3

[[referenzen]]
art = "Kundennummer"
wert = "K-000123"

[transkription]
quelle = "api"
modell = "claude-sonnet-5-5"
prompt_version = 3
datum = 2026-11-29
input_tokens = 1234
output_tokens = 2345

[transkription.stand]
titel = "1a2b3c4d5e6f"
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
| `betrag_cent` | Betrag des Papiers in Cent (ohne Schlüssel: keiner). |
| `faellig` | Datum, an dem eine Zahlung fällig ist. |
| `frist` | Datum, bis zu dem Gunnar etwas tun muss. |
| `frist_text` | Pflicht (Text). Worin die Frist besteht, z. B. „Widerspruch bis 15.12.2026“. |
| `handlungsbedarf` | Pflicht (Text). Was Gunnar tun muss, `""` = nichts. |
| `seiten` | Seitenzahl (lokal gezählt); fehlt bei unbekannter Zahl. |
| `nur_lokal` | Nur wenn `true`: diese Datei darf nie an die API (siehe „Der API-Schlüssel“). |
| `[[referenzen]]` | `art` und `wert`: Rechnungsnummer, Kundennummer, Aktenzeichen, Vertragsnummer, was auf dem Papier steht. |
| `[transkription]` | `quelle` (`api` oder `lokal`), `modell` (`""` bei lokal), `prompt_version` (0 bei lokal), `datum`, `input_tokens`, `output_tokens`. |
| `[transkription.stand]` | Fingerabdrücke der zuletzt vom Modell geschriebenen Felder (siehe „Neu transkribieren“); Gunnar fasst die Tabelle nicht an. |

Der Kopf wird streng gelesen wie `akte.toml`: unbekannter oder fehlender Schlüssel, falscher Typ, ungültiges
Datum, eine ganze Zahl außerhalb von 64 Bit (was der Index fassen kann) oder eine `id` ohne 64 Hex-Zeichen
ergibt einen Fehler mit Datei und Schlüssel. Eine unlesbare Begleitdatei schreibt das Programm nie um. Optionale Schlüssel (`datum`, `betrag_cent`, `faellig`, `frist`,
`seiten`, `nur_lokal`, `referenzen`, `stand`) fehlen, wenn sie leer sind. Geschrieben wird kanonisch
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
| Original, Abschrift, Kopf, Schlagwörter, Aktenzuordnung | Dateien in `daten/dokumente/` | `document`, `document_tag`, `document_akte`, `document_reference`, `document_fts` |
| Verknüpfung Dokument <-> Buchung | `document_link` (nur DB, Backup) | – |
| Tag-Katalog, Beschreibungen, Beziehungen | `regeln/tags.toml` | zur Laufzeit gelesen |
| Akten (Stammdaten) | `akten/**/akte.toml` | `contract*` |

Jeder lesende Befehl frischt den Index vorher selbst auf (`refresh`: nur neue oder geänderte
Begleitdateien werden gelesen, verschwundene fallen heraus). `finanz dokumente reindex` baut ihn ganz neu
auf; beide Wege ergeben dieselben Tabellen. Nach dem Ablegen oder Umschreiben eines Dokuments wird nur
dieses eine in den Index aufgenommen (`ArchiveIndex.index_document`).

Ein Dokument, das nicht in den Index kommt (unlesbare Begleitdatei, oder ein Wert, den der Index ablehnt),
**fehlt nie still**: jeder Befehl, der Dokumente oder Fristen zeigt (`liste`, `suche`, `fristen`, `zeige`,
`tag`, `akte`, `akten list`, …), nennt die Datei und den Grund; bei `--json` auf stderr, damit die
JSON-Ausgabe lesbar bleibt. `zeige`/`tag`/`akte` mit seiner id (über den Hash im Dateinamen, bei längerer
id über das Original) oder seinem Dateinamen nennen die zu reparierende Begleitdatei statt „Kein Dokument“.
Jedes Dokument wird einzeln eingefügt: Eines, das der Index ablehnt, nimmt keinem anderen den Platz. `reindex` meldet und läuft weiter bei: unlesbarer
Begleitdatei, Begleitdatei ohne Original, Original ohne Begleitdatei, Datei außerhalb des Namensschemas,
`id` abweichend vom Hash im Namen, zwei Begleitdateien mit derselben `id`, Verweis auf eine Akte, die es
nicht gibt, Verknüpfung ins Leere, liegengebliebene Zwischendatei `temp_*` (nach einem abgebrochenen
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
- **Neue Schlagwörter** werden sofort angenommen und in `finanz dokumente tags` als `neu` gezeigt. Wer sie
  behalten will, trägt sie mit Beschreibung in `regeln/tags.toml` ein. `finanz dokumente tags umbenennen
  <alt> <neu>` ersetzt ein Schlagwort in allen Begleitdateien und führt damit Dubletten zusammen.
  `erledigt` und `bezahlt` werden nie umbenannt (das öffnete oder schlösse Fristen still). Steht `<alt>` im
  Katalog, erinnert der Befehl daran, ihn in `regeln/tags.toml` von Hand nachzuziehen.
- **`umfasst`** ist eine Hierarchie (transitiv): Ein Filter auf ein Schlagwort schließt die umfassten
  immer ein, `--tag arbeit` findet also auch eine Gärtnerei-Rechnung. Die Ausgabe nennt das
  (`arbeit (mit gärtnerei, coramaps)`).
- **`verwandt`** gilt in beiden Richtungen. Die Suche weitet nur darauf aus, wenn sonst nichts gefunden
  wird (Schritt 3, siehe „Suche“).
- **Zustandsschlagwörter:** `erledigt` schließt `frist` und `handlungsbedarf`, `bezahlt` schließt `faellig`.
  `finanz dokumente tag add <ref> erledigt` hakt etwas ab. Das Modell vergibt `erledigt` nie und `bezahlt`
  und `ausstehend` nur, wenn das Papier es selbst zeigt.
- Seeds sind u. a. `rechnung` (jede Rechnung, ob vorausbezahlt, offen oder bezahlt), `bezahlt`,
  `ausstehend`, `mahnung`, `deadline`, `wichtig` (Übersehen hätte Folgen), `erledigt`, `vertrag`, `police`,
  `bedingungen`, `angebot`, `antrag`, `kündigung`, `versicherung`, `kfz`, `kfw`, `haus`, `grundstueck`,
  `grundsteuer`, `abwasser`, `steuern`, `steuererklärung`, `finanzamt`, `amtliches`, `finanzen`, `privat`,
  `verein`, `arbeit`, `gärtnerei`, `coramaps`. Die Fehlliste der Akten stützt sich auf `police`,
  `vertrag`, `rechnung`, `bedingungen` (`docs/akten.md`): diese Namen nicht umbenennen.

## Eingang (`finanz dokumente intake`)

Gunnar legt Dateien in `daten/inbox/dokumente/` (für die API) oder in `daten/inbox/dokumente/lokal/`
(nie an die API). Dann `finanz dokumente intake`, ohne Pfade der ganze Eingang, oder mit Pfaden einzelne
Dateien. Alle Wege laufen durch **eine** Pipeline: Eingang, `--akte`-Voreinstellung, `akten add`, Anhänge
aus dem Mail-Modul, Übernahme der alten Akten-Dokumente.

**Quellen.**
- Eingangsordner und `lokal/`: werden **verschoben**. Andere Unterordner werden nicht gelesen, sondern als
  Hinweis genannt. `temp_*`, Punktdateien, `desktop.ini` und `Thumbs.db` werden übergangen.
- Ausdrückliche Pfade: werden **kopiert**, die Quelle bleibt. Liegt sie im Eingangsordner, wird sie wie
  dort verschoben.
- Anhang des Mail-Moduls (`daten/inbox/mail/<ID>/<Datei>` mit JSON daneben, `docs/mail.md`): Datum und
  Titelvorschlag kommen als Hinweis aus dem JSON; die Datei wird verschoben, das JSON danach entfernt.
- `--lokal`: gilt wie ein Ablegen in `lokal/`.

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
1. SHA-256 bilden; liegt der Hash schon im Archiv, ist es eine **Dublette** (siehe unten).
2. Typ, Größe, Seitenzahl und Textebene prüfen. Für die API gelten ihre Grenzen, vorher lokal geprüft: PDF
   höchstens 600 Seiten und etwa 23,6 MB (Anfrage 32 MB, Base64 wächst um ein Drittel), Bild höchstens
   7,5 MB und 8000 Pixel je Kante. Zu groß heißt: verkleinern oder `--lokal`.
3. `--limit N`: höchstens N Transkriptionen, der Rest steht als „wartet“ für den nächsten Lauf.
   `--dry-run` hört hier auf: kein API-Aufruf, nichts geschrieben; je Datei Typ, Größe, Seiten,
   Dublette, Route (`api` oder `lokal`) und ob sie scheitern würde.
4. Fehlt der API-Schlüssel und braucht mindestens eine Datei die API, bricht der Lauf **vor der ersten
   Datei** ab.
5. Transkribieren (ein API-Aufruf je Datei, bei `lokal` nur die Textebene).
6. Kopf bauen: erst die Werte des Modells samt Fingerabdrücken, **danach** die Voreinstellungen
   (`--akte`, `--tag`, `--datum`, `--titel`, Hinweise); diese zählen als von Hand gesetzt.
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
der Prüfung entfernt, die Zeile heißt „schon da“. Das ist kein Fehler.

**Fehler** sind je Datei benannt und deutsch: nicht unterstützter Typ, zu groß, nicht lesbar,
API verweigert die Abschrift, Antwort wegen Ausgabegrenze abgeschnitten (es wird nichts gespeichert), API-
oder Netzfehler, fehlender Schlüssel, Dateifehler, unlesbare Begleitdatei eines schon abgelegten Dokuments. Die Datei bleibt, wo
sie ist, nichts ist halb abgelegt, der Lauf geht mit den anderen weiter, der Exit-Code ist 1.

**Ausgabe am Ende:** eine Zeile je Datei (abgelegter Name, Titel, Schlagwörter, Akten), dann **Zu tun**
(offene Fristen, Fälligkeiten und Handlungsbedarf der neuen Dokumente, Überfälliges markiert), dann die
**Kostenzeile** (Tokens und geschätzte Kosten in USD, aus den Preisen des Modells; Cache-Tokens zum
Eingabepreis gerechnet, also eine Schätzung, die etwas zu hoch liegt), dann die Fehler. Gemessen (Probe mit
61 Seiten, Sonnet 5.5): etwa 3.850 Eingabe- und 1.420 Ausgabe-Tokens je Seite, das sind rund 0,02 USD je
Seite. Danach läuft die Sicherung, wenn sie fällig
ist. `--json` liefert dasselbe maschinenlesbar.

## Neu transkribieren und Handänderungen

`finanz dokumente transkribieren <ref> [--modell ID] [--alles] [--api-erlauben]` transkribiert ein
archiviertes Dokument noch einmal, etwa mit `--modell claude-opus-5-5` bei Handschrift oder schlechtem
Scan. Handänderungen gehen dabei nicht verloren:

- Bei jeder Transkription steht in `[transkription.stand]` je Feld des Modells (`datum`, `absender`,
  `titel`, `zusammenfassung`, `tags`, `betrag_cent`, `faellig`, `frist`, `frist_text`, `handlungsbedarf`,
  `referenzen`, `text`) ein Fingerabdruck (12 Hex-Zeichen eines SHA-256 über den Wert).
- Ein Feld gehört dem Modell, solange sein heutiger Wert noch den Fingerabdruck hat. Eine neue
  Transkription ersetzt genau diese Felder und behält alle anderen; sie nennt, welche geblieben sind.
  `--alles` ersetzt alle.
- Niemand muss eine „von Hand geändert“-Liste führen: `tag add`, ein Editor, ein Agent und die
  Voreinstellungen beim Eingang werden gleich erkannt. `akten`, `id`, `original`, `eingang` und
  `nur_lokal` gehören dem Modell nie. Neu erkannte Akten (Vertragsnummer) kommen nur hinzu.
- Ein nur lokal abgelegtes Dokument (`nur_lokal`) lehnt der Befehl ab; nur mit `--api-erlauben`, wenn
  Gunnar das ausdrücklich will. Ein Fehler lässt die Begleitdatei unberührt.

## Übernahme der alten `akten/**/dokumente/`

Bis Gunnar sie aus git entfernt hat, liegen die früheren Dokumente noch unter
`akten/<bereich>/<akte>/dokumente/` und `akten/_unsortiert/`. `finanz dokumente uebernehmen` nimmt sie
einmalig ins Archiv: Datum und Titel aus dem Schemanamen (`JJJJ-MM-TT_<art>_<kurztitel>.<endung>`) sind
Hinweise, die Akte ist voreingestellt, die `<art>` wird Schlagwort (außer `sonstiges`), `original` ist der
alte Dateiname (`quelle`-Angaben in `akte.toml` verweisen darauf). **Die Quellen werden nie gelöscht**; das
Entfernen aus git ist ein eigener Schritt. Der Befehl ist idempotent: ein zweiter Lauf meldet alles als
„schon da“. Optionen wie bei `intake` (`--lokal`, `--modell`, `--limit`, `--dry-run`, `--json`).
`finanz akten sync` zeigt je alter Ordner, wie viele Dateien schon im Archiv liegen und wie viele noch
fehlen; `finanz akten list` nennt je Akte die noch nicht übernommenen Dateien (nicht mitgezählt), in `--json`
als Zahl `nicht_uebernommen`.

## Suche

`finanz dokumente suche <wörter…> [--tag T]… [--json]`: Schlagwörter plus Volltext (FTS5 über Titel,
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
es ein Fehler. `finanz dokumente liste [--tag T]… [--akte K] [--offen]` listet statt zu suchen (`--offen`:
nur mit offener Frist, Zahlung oder offenem Handlungsbedarf); `zeige <ref> [--text]` zeigt ein Dokument
mit allen Angaben, Verknüpfungen und auf Wunsch der Abschrift. `<ref>` ist ein eindeutiger Anfang der
`id` (mindestens 4 Hex-Zeichen) oder der gespeicherte Dateiname.

## Fristen

`finanz dokumente fristen [--alle] [--stichtag JJJJ-MM-TT] [--json]` listet, was offen ist, nach Datum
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
`bei_eingang_verstrichen`, `ueberfaellig`). Die Fristen der Verträge (Kündigung, Ablauf) berechnet
weiter `akten list`; dort stehen die offenen Dokumentfristen einer Akte daneben (`docs/akten.md`).

## Kommandos

| Kommando | Zweck |
|---|---|
| `dokumente intake [pfade…] [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N] [--dry-run] [--json]` | Eingang (oder Dateien) transkribieren und ablegen |
| `dokumente transkribieren <ref> [--modell ID] [--alles] [--api-erlauben] [--json]` | neu transkribieren; Handänderungen bleiben |
| `dokumente uebernehmen [--lokal] [--modell ID] [--limit N] [--dry-run] [--json]` | alte `akten/**/dokumente/` einmalig übernehmen (Quellen bleiben) |
| `dokumente liste [--tag T]… [--akte K] [--offen] [--json]` | Dokumente auflisten |
| `dokumente zeige <ref> [--text] [--json]` | ein Dokument mit allen Angaben |
| `dokumente suche <wörter…> [--tag T]… [--json]` | Schlagwort- und Volltextsuche mit Erweiterung |
| `dokumente fristen [--alle] [--stichtag D] [--json]` | offene Fristen, Zahlungen, Handlungsbedarf |
| `dokumente tag add\|remove <ref> <tag>…` | Schlagwörter setzen oder entfernen (`erledigt`, `bezahlt`) |
| `dokumente tags [--json]` | alle Schlagwörter mit Anzahl, Beschreibung, `neu` |
| `dokumente tags umbenennen <alt> <neu>` | ein Schlagwort in allen Begleitdateien ersetzen (führt zusammen) |
| `dokumente akte <ref> <bereich/akte> [--entfernen]` | Dokument einer Akte zuordnen oder lösen; warnt bei unbekannter Akte |
| `dokumente reindex [--pruefen] [--json]` | Index aus den Begleitdateien neu aufbauen, Unstimmigkeiten melden; mit `--pruefen` Exit-Code 1 bei Problemen |
| `akten add <datei> --akte K\|_unsortiert [--art A] [--datum D] [--titel T] [--from-inbox] [--verschieben] [--lokal] [--modell ID]` | wie `intake` für eine Datei, mit Akte (`docs/akten.md`) |
| `backup restore --dokumente` | fehlende Archivdateien aus der Cloud zurückholen (`docs/backup.md`) |

## Der API-Schlüssel und was an die API geht

- Der Schlüssel steht als Zeile `CLAUDE_API_KEY=<Schlüssel>` in `<Repo>/.env` (von git ausgenommen) oder in
  der Umgebungsvariablen `CLAUDE_API_KEY`; die Umgebung hat Vorrang. Das SDK würde `ANTHROPIC_API_KEY`
  lesen, deshalb übergibt das Programm den Schlüssel ausdrücklich.
- **Er erscheint nie** in Ausgabe, Log, Fehlermeldung oder Test; ein kaputtes `.env` wird nur mit
  Zeilennummer gemeldet. Fehlt er, sagt der Fehler, wohin er gehört. Agenten zeigen, lesen oder kopieren
  `.env` nie.
- An die API gehen nur Dateien, die `dokumente intake`, `dokumente transkribieren`, `dokumente
  uebernehmen` oder `akten add` ohne `--lokal` zur API schicken: das
  Dokument selbst (PDF, Bild; eine `.txt` als Text), der Katalog der Schlagwörter mit Beschreibungen, das
  heutige Datum und Hinweise (Datum, Titel, Absender, Schlagwörter, eine Notiz). **Nie** an die API gehen
  Dateien in `daten/inbox/dokumente/lokal/` **in jeder Tiefe und auf jedem Weg** (Eingang, Pfad,
  `akten add`; vor der Wahl des Transkribierers ein zweites Mal geprüft), Dateien mit `--lokal` und
  Dokumente mit `nur_lokal = true`
  (Textebene lokal, keine Metadaten geraten). Entschieden wird nach der Identität der Ordner, nicht nach
  der Schreibweise: auch `\\?\C:\…`, ein UNC-Pfad auf denselben Ordner, eine Verknüpfung (Junction) in
  `lokal/` hinein oder aus `lokal/` heraus führen nicht an die API. Lässt sich der Ort nicht feststellen,
  gilt die Datei als lokal. Der Eingang des Archivs ist vom Eingang der Bankimporte
  getrennt, damit ein Kontoauszug nicht aus Versehen bei der API landet. Antwortet wegen einer
  Verweigerung ein Ersatzmodell der API, steht dieses in `[transkription] modell`.
- Echte API-Aufrufe gibt es nur auf Gunnars Anweisung; Tests laufen ohne Netz (`FakeTranscriber`).
- Der Client spricht immer `https://api.anthropic.com` an; `ANTHROPIC_BASE_URL` und `ANTHROPIC_API_KEY` aus
  der Umgebung zählen nicht. Nur `[dokumente] api_url` ändert den Endpunkt.
- Kosten: auch abgelehnte, abgeschnittene, unvollständige und unbrauchbare Antworten werden bezahlt und
  zählen in den Kosten der Datei und des Laufs (`dokumente transkribieren` zeigt sie beim Fehlschlag als
  „Kosten des fehlgeschlagenen Aufrufs“, in `--json` mit `fehler`); Cache-Schreiben zum 1,25-fachen Eingabepreis, Cache-Lesen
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
| `[dokumente] max_output_tokens` | Obergrenze der Antwort, 1024 bis 128000, Standard 64000 |
| `[dokumente] api_url` | Endpunkt der API (https), Standard `https://api.anthropic.com` |
| `[analysis] regeln` | Ordner der Regeln, in dem auch `tags.toml` liegt (sonst `<Repo>/regeln`) |
| `[akten] verzeichnis` | Ort von `akten/` (für die Übernahme und die Akten-Prüfung) |

Alle Schlüssel sind optional; Standardwerte stehen im Code.

## Sicherung

`daten/dokumente/` ist ein zweiter gespiegelter Baum der Cloud-Sicherung: je Datei einmal, verschlüsselt,
unter dem SHA-256. Eine geänderte Begleitdatei (Schlagwort, Neu-Transkription) wird erneut hochgeladen;
der frühere Stand bleibt in der Cloud. Einzelheiten und Wiederherstellung: `docs/backup.md`.

## Grenzen

- Die Sicherung hasht bei jedem Lauf das ganze Archiv neu; bei sehr vielen Dokumenten wird das spürbar.
- Ein Stapellauf (Batch-API) für einen Rückstau ist noch nicht gebaut.
- Frühere Stände geänderter Begleitdateien bleiben in der Cloud für immer liegen; ein Aufräumen alter
  Blobs gibt es noch nicht.
- Mail-Modul und Archiv haben je eine eigene FTS-Abfrage; eine gemeinsame Klasse für beide steht aus.
- `bezahlt` setzt nur Gunnar (oder das Papier selbst); ein Abgleich mit Buchungen gibt es nicht.
- Fremde `temp_*`-Dateien im Archiv werden ignoriert und nie aufgeräumt; `reindex` nennt sie.
- `dokumente tags umbenennen` überspringt Begleitdateien, die lesbar, aber nicht im Index sind
  (Dubletten).
