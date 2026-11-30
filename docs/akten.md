# Akten (`akten/`)

Gunnar führt keine Ablage. Damit Verträge und Versicherungen trotzdem geordnet sind, gibt es im Repo
den Ordnerbaum `akten/`: eine Akte je Vertrag oder Thema mit einer `akte.toml` (Stammdaten) und Notizen.
**Die Dokumente liegen nicht mehr in der Akte**, sondern im Dokumentenarchiv `daten/dokumente/`
(`docs/archiv.md`); jedes Dokument nennt in seiner Begleitdatei die Akten, zu denen es gehört, und
„Dokumente der Akte“ heißt: die Archivdokumente, die sie nennen. `akte.toml` und Notizen sind die Wahrheit
und werden committet; die DB-Tabellen `contract`, `contract_payee`, `contract_premium` und `contract_note`
sind nur ein Index, den `papierkram akten sync` jederzeit neu aufbaut (Grundsätze 1, 2 und 5 in
`docs/architecture.md`). Code: `src/papierkram/documents/` (Baum lesen, Index, Anlegen, Verbindung zum
Archiv) und `src/papierkram/contracts/` (`akte.toml`, Fristen, Beiträge, Fehlliste).

## Baum

```
akten/
  <bereich>/                 versicherung, bank, haus, fahrzeug, steuer, arbeit, abo, sonstiges
    <akte>/                  Kleinbuchstaben, Ziffern, _ und -  (z. B. versicherung/generali_kfz)
      akte.toml              Stammdaten (Format unten)
      notizen.md             Analyse, Entscheidungen, offene Punkte (weitere *.md erlaubt)
```

Alles andere meldet `papierkram akten sync` als Problem: fremde Ordner, Dateien, die weder `akte.toml` noch
`*.md` sind, und Unterordner in einer Akte (Dateien gehören ins Archiv: `papierkram dokumente intake <Datei>
--akte <bereich/akte>`). Ignoriert werden `.gitkeep`, `desktop.ini`, `Thumbs.db`, Punktdateien und halb
geschriebene `temp_*`. Der Ort des Baums ist `<Repo>/akten`; für Tests oder eine zweite Arbeitskopie:
`settings.toml` → `[akten] verzeichnis = "<vollständiger Pfad>"`.

### Altbestand: `dokumente/` und `_unsortiert/`

Solange die früheren Ordner `akten/<bereich>/<akte>/dokumente/` und `akten/_unsortiert/` noch in git
liegen, sind sie **kein Fehler**. `papierkram akten sync` zeigt je Ordner einen Hinweis:

- `<Ordner>: N Datei(en) noch nicht im Archiv - 'papierkram dokumente uebernehmen'`
- `<Ordner>: N Datei(en) schon im Archiv - kann aus git entfernt werden` (gleicher SHA-256)

Der Altbestand wird nie indiziert und nie vom Programm gelöscht; `papierkram dokumente uebernehmen` holt ihn
ins Archiv (Akte und Art als Voreinstellung, `docs/archiv.md`), das Entfernen aus git macht Gunnar.
`papierkram akten new` legt `dokumente/` nicht mehr an.

## Dokumente einer Akte und `quelle`

Eine Akte hat die Dokumente, deren Begleitdatei sie in `akten = ["<bereich>/<akte>"]` nennt. Zugeordnet
wird beim Eingang (`papierkram dokumente intake <Datei> --akte K`, `papierkram akten add`), automatisch über die
Vertragsnummer (steht eine `referenzen`-Angabe des Papiers gleich der `vertragsnummer` einer Akte), oder
nachträglich mit `papierkram dokumente akte <ref> <bereich/akte>` (`--entfernen` löst sie).

`quelle` in `akte.toml` (`[[beitrag]]`, `[[termin]]`) benennt ein Dokument **dieser Akte** im Archiv, und
zwar entweder mit dem gespeicherten Dateinamen (`2026-11-14_beispielwerke-beitrag_a3f9c2e1.pdf`) oder mit
dem Originalnamen, wie er geliefert wurde (`Beitragsrechnung_2026.pdf`; so stehen die alten Zeilen). Groß-
und Kleinschreibung zählen nicht, ein Pfadanteil davor wird ignoriert; der gespeicherte Name gewinnt vor
dem Originalnamen. Der Index speichert den Text so, wie er in `akte.toml` steht (`document_path`). Eine
`quelle` ohne passendes Dokument der Akte meldet der Sync als Problem `verweis` und führt die Fehlliste als
fehlende Datei.

## `akte.toml`

Von Hand und von Agenten editierbar, beim Lesen streng geprüft: jeder Fehler nennt Datei und
Schlüssel (`…\akte.toml [laufzeit] kuendigungsfrist: '3 Quartale' ist keine Dauer …`), unbekannte
Schlüssel sind Fehler (ein Tippfehler soll keine Angabe verschlucken). Ein leerer Text `""` heißt
„unbekannt“; was fehlt, erscheint in `papierkram akten missing`. `papierkram akten new` legt diese Vorlage an
(Quelle: `src/papierkram/contracts/akte_template.toml`, ein Test hält beide gleich):

```toml
# Stammdaten dieser Akte (Format: docs/akten.md). Leerer Text "" = unbekannt; was fehlt, zeigt
# 'papierkram akten missing'. Nach jeder Änderung: 'papierkram akten sync'.
titel = "__TITEL__"
anbieter = ""                 # Vertragspartner, z. B. "Musterversicherung AG"
art = ""                      # kurz, klein, mit _: kfz_haftpflicht, hausrat, strom, girokonto, ...
vertragsnummer = ""           # Versicherungsschein-/Vertrags-/Kundennummer
status = "aktiv"              # aktiv | gekündigt | beendet | thema (keine Vertragsakte)
notizen = "notizen.md"        # freie Notizen, relativ zu diesem Ordner

[laufzeit]
beginn = ""                   # erster Vertragstag, JJJJ-MM-TT (ohne Anführungszeichen) oder ""
erstes_ende = ""              # letzter Tag der ersten Laufzeit ("Ablauf 01.01. 0 Uhr" = 31.12.)
dauer = ""                    # statt erstes_ende: "24 Monate" ab beginn
verlaengerung = ""            # "12 Monate" | "unbefristet" (danach jederzeit kündbar) | "keine"
kuendigungsfrist = ""         # vor Ablauf: "1 Monat", "3 Monate", "6 Wochen", "14 Tage"
kuendigungsfrist_text = ""    # Klausel im Wortlaut, wenn sie nicht in dieses Schema passt
ende = ""                     # nur bei gekündigt/beendet: letzter Vertragstag

[zahlung]
intervall = ""                # monatlich | zweimonatlich | vierteljährlich | halbjährlich | jährlich

# Woran die Buchungen dieser Akte zu erkennen sind (mehrere Blöcke erlaubt, je mind. ein Feld):
# [[zahlungsempfaenger]]
# name_muster = "musterversicherung"   # regulärer Ausdruck auf den Namen, Groß/Klein egal
# iban = ""                            # Konto des Anbieters (Leerzeichen egal, Prüfziffer wird geprüft)
# glaeubiger_id = ""                   # Gläubiger-ID der Lastschrift, z. B. DE98ZZZ09999999999
# mandatsreferenz = ""

# Beiträge laut Unterlagen, ein Block je Änderung (Betrag je Zahlungsintervall, als Text):
# [[beitrag]]
# ab = 2026-01-01
# betrag = "123,45"
# intervall = ""                       # nur wenn abweichend von [zahlung]
# festgesetzt = 2025-11-20             # Datum des Schreibens; ein späteres ersetzt einen Beitrag mit gleichem ab
# quelle = "Beitragsrechnung_2026.pdf"   # Dokument dieser Akte im Archiv: Dateiname oder Originalname
# notiz = ""

# Datierte Fristen und Hinweise (Sonderkündigungsrecht, Rückmeldefristen, ...); werden nicht berechnet:
# [[termin]]
# datum = 2026-12-31
# art = "sonderkuendigung"             # sonderkuendigung | frist | hinweis
# text = "Sonderkündigungsrecht wegen Beitragserhöhung, Eingang beim Anbieter"
# quelle = ""
```

| Schlüssel | Bedeutung |
|---|---|
| `titel` | Pflicht. Anzeigename der Akte. |
| `anbieter`, `art`, `vertragsnummer` | Vertragspartner; Art als kurzer Schlüssel (`kfz_haftpflicht`, `strom`); Vertrags-/Versicherungsnummer. |
| `status` | `aktiv` (Standard), `gekündigt`, `beendet` (beide brauchen `[laufzeit] ende`), `thema` (keine Vertragsakte, z. B. Steuer). Im Index: `active`, `cancelled`, `ended`, `topic`. |
| `notizen` | Verweis auf die freien Notizen, relativ zur Akte. |
| `[laufzeit] beginn` | Erster Vertragstag. Datum als TOML-Datum `2026-01-01` oder Text `"2026-01-01"`. |
| `[laufzeit] erstes_ende` / `dauer` | Letzter Tag der ersten Laufzeit, einschließlich („Ablauf 01.01.2022 0 Uhr“ = `2021-12-31`) – oder `dauer` ab `beginn`. Beide zugleich nur, wenn sie übereinstimmen. |
| `[laufzeit] verlaengerung` | `"12 Monate"` (verlängert sich um so viel), `"unbefristet"` (danach jederzeit mit Frist kündbar), `"keine"` (endet von selbst). |
| `[laufzeit] kuendigungsfrist` | Frist vor Ablauf: `"1 Monat"`, `"3 Monate"`, `"6 Wochen"`, `"14 Tage"`. |
| `[laufzeit] kuendigungsfrist_text` | Klausel im Wortlaut, wenn sie nicht ins Schema passt. |
| `[laufzeit] ende` | Letzter Vertragstag bei `gekündigt`/`beendet`. |
| `[zahlung] intervall` | `monatlich`, `zweimonatlich`, `vierteljährlich`, `halbjährlich`, `jährlich`. |
| `[[zahlungsempfaenger]]` | Verknüpft die Akte mit Buchungen: `name_muster` (regulärer Ausdruck, Groß/Klein egal), `iban` (Prüfziffer wird geprüft, Leerzeichen egal), `glaeubiger_id`, `mandatsreferenz`; je Block mindestens eins. |
| `[[beitrag]]` | Beitrag laut Unterlagen: `ab`, `betrag` (Text im deutschen Format, je Zahlungsintervall), optional `intervall`, `festgesetzt` (Datum des Schreibens), `quelle` (Dokument der Akte im Archiv, siehe oben), `notiz`. Zwei Blöcke mit gleichem `ab` sind erlaubt, wenn `festgesetzt` verschieden ist: der spätere gilt (z. B. Neueinstufung im Mai rückwirkend zum 1.1.), der ersetzte steht im Index in der Notiz. |
| `[[termin]]` | Datierte Frist oder Hinweis: `datum`, `art` (`sonderkuendigung`, `frist`, `hinweis`), `text`, `quelle`. |

## Fristen

`DeadlineCalculator` (`contracts/deadline_calculator.py`) berechnet aus `[laufzeit]` den nächsten
regulären Kündigungstermin und den letzten Tag, an dem die Kündigung eingegangen sein muss:

- Laufzeitenden: `erstes_ende`, danach je `verlaengerung` weiter (immer vom ersten Ende aus gerechnet,
  damit Monatsenden nicht wandern).
- Letzter Tag = (Laufzeitende + 1 Tag) − Kündigungsfrist − 1 Tag. „1 Monat zum 31.12.“ → 30.11.,
  „3 Monate zum 31.12.“ → 30.09. (rückwärts gezählt wie § 188 BGB; Monatsarithmetik kappt auf den
  Monatsletzten).
- Maßgeblich ist das erste Laufzeitende, dessen letzter Tag heute oder später ist.
- `unbefristet`: nach der ersten Laufzeit jederzeit; Ende = Kündigungstag + Frist.
- `keine`: nur das erste Ende zählt.

Sonderkündigungsrechte (z. B. nach einer Beitragserhöhung „innerhalb eines Monats nach Erhalt“)
werden **nicht berechnet**, sondern als `[[termin]]` mit Datum eingetragen: ihr Auslöser ist ein
Brief, nicht die Laufzeit. `papierkram akten list` zeigt alle kommenden Fristen, die früheste zuerst.

## Index

`papierkram akten sync` liest den Baum, prüft jede `akte.toml` und schreibt in **einer** Transaktion den
Index neu: `contract` (dazu `first_term_end`, `renewal_kind`, `renewal_months`, `notice_period_days`
aus Migration `0400`), `contract_payee`, `contract_premium` (Quelle `akte`, je `ab` der gültige
Beitrag) und `contract_note` (die `[[termin]]`-Einträge, Migration `0400`). Danach frischt er den
Dokumentenindex auf (`document*`, aus den Begleitdateien; `docs/archiv.md`). Eine Akte ohne `akte.toml`
steht mit dem Ordnernamen als Titel und `akte_toml_sha256 = NULL` im Index.

Die Zusammenfassung lautet z. B. `3 Akten (2 mit akte.toml), 13 Dokument(e) im Archiv (davon 13 in
Akten), 0 Probleme`.

- **Neuaufbau-Garantie:** Der Index hängt nur von `akten/` und den Begleitdateien ab. Tabellen leeren und
  erneut syncen ergibt denselben Index; die Wahrheitstabellen `document_link` und `contract_transaction`
  werden nie geleert.
- **Umbenennen:** zeigt eine `document_link`-Zeile auf einen Pfad, den es nicht mehr gibt, hängt der
  Sync sie über den SHA-256 an die Datei mit gleichem Inhalt.
- **Gemeldet** (Sync läuft weiter): Akten ohne `akte.toml`, falsch abgelegte Dateien und Ordner in
  `akten/`, `quelle`-Angaben ohne Dokument der Akte (`verweis`), Dokumente im Archiv, die eine Akte
  nennen, die es nicht gibt (`akte`), Verknüpfungen ins Leere (Dokument verschwunden, Buchungen an einer
  Akte, die es nicht mehr gibt), dazu weitere Unstimmigkeiten des Archivs (Zahl; Einzelheiten zeigt
  `papierkram dokumente reindex`). Der Altbestand ist nur ein Hinweis (siehe oben).
- **Abbruch:** eine fehlerhafte `akte.toml` (Meldung mit Datei und Schlüssel); der alte Index bleibt.

`akten list`, `akten add`, `akten new` und `akten missing` syncen vorher selbst; Probleme zeigen sie
nur als eine Zeile an.

## Kommandos

| Kommando | Zweck |
|---|---|
| `papierkram akten sync` | Akten indexieren, Dokumentenarchiv auffrischen, alle Probleme und Altbestand-Hinweise auflisten |
| `papierkram akten list [--json] [--stichtag JJJJ-MM-TT]` | Akten mit Status, Dokumentzahl, aktuellem Beitrag, kommenden Vertragsfristen, offenen Dokumentfristen und angekündigtem Beitrag |
| `papierkram akten new <bereich/akte> [--titel …]` | Ordner, Vorlage `akte.toml`, `notizen.md` (kein `dokumente/`) |
| `papierkram akten add <datei> --akte <bereich/akte> [--art <art>] [--datum …] [--titel …] [--verschieben] [--lokal] [--modell ID]` | Datei durch den Eingang ins Archiv aufnehmen und der Akte zuordnen |
| `papierkram akten add <ID>[/<datei>] --from-inbox --akte …` | Anhang aus `<Datenverzeichnis>/inbox/mail/<ID>/` (von `papierkram mail extract`) auf demselben Weg |
| `papierkram akten missing [--akte …] [--json] [--stichtag …]` | die Fehlliste |

`akten add` ist `papierkram dokumente intake <datei> --akte …` mit festen Voreinstellungen: Die Akte muss
existieren (sonst „zuerst `papierkram akten new`“), `--akte _unsortiert` heißt „ohne Akte“ (Dokumente ohne
Akte sind normal). `--art` (`police`, `rechnung`, `angebot`, `antrag`, `schreiben`, `kuendigung`,
`bedingungen`, `sonstiges`) ist optional und wird als Schlagwort gesetzt, außer bei `sonstiges`; `--datum`
und `--titel` zählen als von Hand gesetzt. Die Datei wird kopiert (mit `--verschieben` nach der geprüften
Ablage gelöscht); bei `--from-inbox` liefert das JSON neben dem Anhang Datum und Titelvorschlag, die Datei
verlässt den Eingang und das JSON wird entfernt, `message.eml` bleibt. Ein schon archivierter Inhalt ist
keine Fehlermeldung: die Akte und Schlagwörter werden in das vorhandene Dokument eingearbeitet
(Exit-Code 0). Ablauf, Fehler und Kostenzeile: `docs/archiv.md`, „Eingang“.

## `akten list` und Dokumentfristen

`papierkram akten list` zeigt je Akte die Zahl der Archivdokumente und neben den Vertragsfristen die **offenen
Fristen der Dokumente** der Akte (`frist` gesetzt, kein Schlagwort `erledigt`; die Zeile heißt `Dokument <id8>: <Text>`, überfällige tragen `(überfällig)`).
In `--json` steht sie je Akte unter `dokument_fristen` (Liste mit `id`, `datei`, `art`, `datum`, `text`,
`erledigt`, `ueberfaellig`, `titel`, `absender`, `betrag_cent`); die übrigen Schlüssel sind unverändert.
`nicht_uebernommen` zählt die Dateien in `akten/<akte>/dokumente/`, die noch nicht ins Archiv übernommen sind
(`papierkram dokumente uebernehmen`); sie stecken nicht in `dokumente`.
Alle offenen Fristen, auch die ohne Akte: `papierkram dokumente fristen`.

## Fehlliste (`papierkram akten missing`)

Je Eintrag: was fehlt, **wozu** es gut ist, **wo** es vermutlich liegt (oft mit passender
`papierkram mail search`), nach Nutzen sortiert (Priorität 0–100). Quellen heute:

- `contracts.AkteMissingProvider` (Stammdaten): `akte.toml` fehlt (100), Anbieter (95),
  Kündigungsfrist (90), Laufzeit (88), Verlängerung (86), Vertragsnummer (75), Zahlungsempfänger
  (70), Beitrag (65), Zahlweise (60), Beginn (55), fehlende Beitragsjahre bei jährlicher
  Verlängerung (30).
- `documents.DocumentMissingProvider` (Dokumente, aus den **Schlagwörtern** der Archivdokumente der Akte):
  Police (80; ein Dokument mit `police` oder `vertrag`), Beleg für den aktuellen Beitrag (78; erfüllt
  durch die `quelle` des aktuellen Beitrags oder ein Dokument mit `rechnung` oder `police`, dessen
  Dokumentdatum höchstens 400 Tage zurückliegt; ohne Dokumentdatum zählt es nicht), Vertragsbedingungen
  (50; `bedingungen`), `quelle`-Dateien, die kein Dokument der Akte haben (40). Dokumente ohne Akte sind
  normal und stehen nicht in der Liste. Die Hinweise nennen `papierkram dokumente intake <Datei> --akte <key>`
  bzw. `papierkram dokumente akte <ref> <key>`. Deshalb dürfen die Schlagwörter `police`, `vertrag`,
  `rechnung` und `bedingungen` nicht umbenannt werden (`docs/archiv.md`).

Gekündigte Akten werden nur auf Stammdaten ohne Laufzeitfragen und auf Dokumente geprüft, beendete
und Themen-Akten gar nicht.

**Weitere Quellen** (z. B. „wiederkehrende Zahlung ohne Akte“ aus dem Analyse-Modul) docken an,
ohne `contracts` zu ändern: Unterklasse von `contracts.missing_provider.MissingProvider` mit
Konstruktor ohne Argumente und `items(context) -> list[MissingItem]`, eingetragen in
`src/papierkram/<modul>/missing_providers.py`:

```python
PROVIDERS = ["papierkram.analysis.unlinked_payment_provider:UnlinkedPaymentProvider"]
```

`context` (`MissingContext`) bringt `database`, `today` und die indizierten Akten (`akten`). Einträge
ohne Akte haben `akte_key = None`. Doppelte Einträge (gleiche Akte, gleicher Text) zeigt die Liste
einmal.
