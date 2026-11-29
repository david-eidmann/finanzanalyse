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
Datum oder eine `id` ohne 64 Hex-Zeichen ergibt einen Fehler mit Datei und Schlüssel. Eine unlesbare
Begleitdatei schreibt das Programm nie um. Optionale Schlüssel (`datum`, `betrag_cent`, `faellig`, `frist`,
`seiten`, `nur_lokal`, `referenzen`, `stand`) fehlen, wenn sie leer sind. Geschrieben wird kanonisch
(feste Reihenfolge, Datei als `temp_<name>` und atomar umbenannt): Lesen und Schreiben einer unberührten
Begleitdatei ändert kein Byte. Von Hand darf sie in jedem Editor geändert werden; der nächste lesende
Befehl nimmt die Änderung auf.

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
auf; beide Wege ergeben dieselben Tabellen. `reindex` meldet und läuft weiter bei: unlesbarer
Begleitdatei, Begleitdatei ohne Original, Original ohne Begleitdatei, Datei außerhalb des Namensschemas,
`id` abweichend vom Hash im Namen, zwei Begleitdateien mit derselben `id`, Verweis auf eine Akte, die es
nicht gibt, Verknüpfung ins Leere. Mit `--pruefen` wird zusätzlich jedes Original neu gehasht und mit
seiner `id` verglichen. Zeigt ein `document_link` auf einen Pfad, den es nicht mehr gibt, hängt der Index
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
  `gaertnerei` sind ein Schlagwort (Schlüssel: Unicode-normalisiert, kleingeschrieben, ä/ö/ü/ß als
  ae/oe/ue/ss, andere Akzente weg, Leerzeichen und `_` als `-`, nur `a-z0-9-`). Gespeichert wird immer
  eine **Anzeigeform**: der Katalogname, sonst die im Archiv am häufigsten benutzte Schreibweise, sonst
  die Eingabe in Kleinbuchstaben.
- **Neue Schlagwörter** werden sofort angenommen und in `finanz dokumente tags` als `neu` gezeigt. Wer sie
  behalten will, trägt sie mit Beschreibung in `regeln/tags.toml` ein. `finanz dokumente tags umbenennen
  <alt> <neu>` ersetzt ein Schlagwort in allen Begleitdateien und führt damit Dubletten zusammen.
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
   Begleitdatei schreiben und **zurücklesen**, den Index auffrischen. Liegt nach einem Absturz schon ein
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
fehlen.

## Suche

`finanz dokumente suche <wörter…> [--tag T]… [--json]`: Schlagwörter plus Volltext (FTS5 über Titel,
Absender, Zusammenfassung, Schlagwörter, Referenzen und Abschrift; Umlaute und Akzente zählen nicht;
ein `*` am Wortende sucht den Wortanfang). Mehrere `--tag` müssen alle passen und schließen ihre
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
  `handlungsbedarf`. Liegt die `frist` vor dem `eingang` des Dokuments (altes Papier, später abgelegt),
  zählt sie nicht als offen.
- **Handlungsbedarf** ohne Frist: `handlungsbedarf` nicht leer und kein `erledigt`; ohne Datum. Auch bei
  einer Frist vor dem Eingang bleibt ein nicht leerer `handlungsbedarf` offen.
- **Fällig:** `faellig` gesetzt und weder `bezahlt` noch `erledigt`; „zahlen“ mit Betrag. Ein `faellig` vor
  dem `eingang` zählt wie die Frist nicht als offen.

`--alle` zeigt auch Erledigtes und Bezahltes. Die Fristen der Verträge (Kündigung, Ablauf) berechnet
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
| `dokumente reindex [--pruefen] [--json]` | Index aus den Begleitdateien neu aufbauen, Unstimmigkeiten melden |
| `akten add <datei> --akte K\|_unsortiert [--art A] [--datum D] [--titel T] [--from-inbox] [--verschieben] [--lokal] [--modell ID]` | wie `intake` für eine Datei, mit Akte (`docs/akten.md`) |
| `backup restore --dokumente` | fehlende Archivdateien aus der Cloud zurückholen (`docs/backup.md`) |

## Der API-Schlüssel und was an die API geht

- Der Schlüssel steht als Zeile `CLAUDE_API_KEY=<Schlüssel>` in `<Repo>/.env` (von git ausgenommen) oder in
  der Umgebungsvariablen `CLAUDE_API_KEY`; die Umgebung hat Vorrang. Das SDK würde `ANTHROPIC_API_KEY`
  lesen, deshalb übergibt das Programm den Schlüssel ausdrücklich.
- **Er erscheint nie** in Ausgabe, Log, Fehlermeldung oder Test; ein kaputtes `.env` wird nur mit
  Zeilennummer gemeldet. Fehlt er, sagt der Fehler, wohin er gehört. Agenten zeigen, lesen oder kopieren
  `.env` nie.
- An die API gehen nur Dateien, die der Eingang oder ein ausdrücklicher Pfad zur API schickt: das
  Dokument selbst (PDF, Bild; eine `.txt` als Text), der Katalog der Schlagwörter mit Beschreibungen, das
  heutige Datum und Hinweise (Datum, Titel, Absender, Schlagwörter, eine Notiz). **Nie** an die API gehen
  Dateien in `daten/inbox/dokumente/lokal/`, Dateien mit `--lokal` und Dokumente mit `nur_lokal = true`
  (Textebene lokal, keine Metadaten geraten). Der Eingang des Archivs ist vom Eingang der Bankimporte
  getrennt, damit ein Kontoauszug nicht aus Versehen bei der API landet. Antwortet wegen einer
  Verweigerung ein Ersatzmodell der API, steht dieses in `[transkription] modell`.
- Echte API-Aufrufe gibt es nur auf Gunnars Anweisung; Tests laufen ohne Netz (`FakeTranscriber`).
- Modelle: Standard `claude-sonnet-5-5`, `claude-opus-5-5` wählbar (`--modell`, Handschrift, schlechte
  Scans). Alle anderen werden abgelehnt.

## Einstellungen (`settings.toml`, nur Gunnar)

| Schlüssel | Bedeutung |
|---|---|
| `[dokumente] modell` | Standardmodell (`claude-sonnet-5-5` oder `claude-opus-5-5`); `--modell` gilt vorrangig |
| `[dokumente] max_output_tokens` | Obergrenze der Antwort, 1024 bis 128000, Standard 64000 |
| `[analysis] regeln` | Ordner der Regeln, in dem auch `tags.toml` liegt (sonst `<Repo>/regeln`) |
| `[akten] verzeichnis` | Ort von `akten/` (für die Übernahme und die Akten-Prüfung) |

Alle Schlüssel sind optional; Standardwerte stehen im Code.

## Sicherung

`daten/dokumente/` ist ein zweiter gespiegelter Baum der Cloud-Sicherung: je Datei einmal, verschlüsselt,
unter dem SHA-256. Eine geänderte Begleitdatei (Schlagwort, Neu-Transkription) wird erneut hochgeladen;
der frühere Stand bleibt in der Cloud. Einzelheiten und Wiederherstellung: `docs/backup.md`.

## Grenzen

- Die Sicherung hasht bei jedem Lauf das ganze Archiv neu; bei sehr vielen Dokumenten wird das spürbar.
- Der Index wird nach jeder abgelegten Datei vollständig aufgefrischt; für einen großen Rückstau wäre ein
  Einzelzeilen-Update nötig. Ein Stapellauf (Batch-API) für einen Rückstau ist noch nicht gebaut.
- `bezahlt` setzt nur Gunnar (oder das Papier selbst); ein Abgleich mit Buchungen gibt es nicht.
- Fremde `temp_*`-Dateien im Archiv werden ignoriert, aber nie aufgeräumt.
- `dokumente tags umbenennen` überspringt Begleitdateien, die lesbar, aber nicht im Index sind
  (Dubletten).
