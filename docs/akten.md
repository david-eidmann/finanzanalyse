# Akten (`akten/`)

Gunnar führt keine Ablage. Damit Verträge und Versicherungen trotzdem geordnet sind, gibt es im Repo
den Ordnerbaum `akten/`: eine Akte je Vertrag oder Thema, darin die Dokumente unter einem festen
Namensschema und eine `akte.toml` mit den Stammdaten. Der Baum ist die Wahrheit und wird committet;
die DB-Tabellen `contract`, `contract_payee`, `contract_premium`, `contract_note` und `document` sind
nur ein Index, den `finanz akten sync` jederzeit neu aufbaut (Grundsätze 1, 2 und 5 in
`docs/architecture.md`). Code: `src/finanzanalyse/documents/` (Dateien, Namen, Einsortieren, Index)
und `src/finanzanalyse/contracts/` (`akte.toml`, Fristen, Beiträge, Fehlliste).

## Baum

```
akten/
  <bereich>/                 versicherung, bank, haus, fahrzeug, steuer, arbeit, abo, sonstiges
    <akte>/                  Kleinbuchstaben, Ziffern, _ und -  (z. B. versicherung/generali_kfz)
      akte.toml              Stammdaten (Format unten)
      notizen.md             Analyse, Entscheidungen, offene Punkte (weitere *.md erlaubt)
      dokumente/             flach, nur Dateien nach dem Namensschema
  _unsortiert/               Dokumente ohne erkennbare Akte
```

Alles andere meldet `finanz akten sync` als Problem: fremde Ordner, Dateien außerhalb von
`dokumente/`, Unterordner in `dokumente/`. Ignoriert werden `.gitkeep`, `desktop.ini`, `Thumbs.db`,
Punktdateien und halb geschriebene `temp_*`. Der Ort des Baums ist `<Repo>/akten`; für Tests oder
eine zweite Arbeitskopie: `settings.toml` → `[akten] verzeichnis = "<vollständiger Pfad>"`.

## Dateinamen

`JJJJ-MM-TT_<art>_<kurztitel>.<endung>`, z. B. `2026-11-26_rechnung_beitrag-2027.pdf`.

- **Datum:** Briefdatum des Dokuments, ohne eines der Tag des Eingangs (Mail-Datum).
- **Art** (feste Liste): `police` (Police, Versicherungsschein, Vertrag, Nachtrag), `rechnung`
  (Beitragsrechnung, Abrechnung), `angebot`, `antrag`, `schreiben` (sonstiger Schriftverkehr),
  `kuendigung` (Kündigung und Bestätigung), `bedingungen` (AVB, AGB, Produktinformationen),
  `sonstiges`.
- **Kurztitel:** nur `a-z`, `0-9` und einzelne `-`, höchstens 60 Zeichen. `finanz akten add` bildet
  ihn aus beliebigem Text: ä/ö/ü → ae/oe/ue, ß → ss, andere Akzente fallen weg, alles andere
  (Leerzeichen, Klammern, `_`) wird zu einem `-`, zu lange Titel werden an einem `-` gekürzt.
  „Beitragsrechnung 2027 (Kfz) – Änderung“ → `beitragsrechnung-2027-kfz-aenderung`.
- **Endung:** klein, 1–5 Zeichen.
- Gibt es den Namen schon (anderer Inhalt), hängt `akten add` `-2`, `-3`, … an den Titel. Gleicher
  Inhalt (SHA-256) irgendwo im Baum wird abgelehnt; der Sync meldet Duplikate.

Dateien mit verletztem Namen bleiben liegen, werden gemeldet und nicht indiziert.

## `akte.toml`

Von Hand und von Agenten editierbar, beim Lesen streng geprüft: jeder Fehler nennt Datei und
Schlüssel (`…\akte.toml [laufzeit] kuendigungsfrist: '3 Quartale' ist keine Dauer …`), unbekannte
Schlüssel sind Fehler (ein Tippfehler soll keine Angabe verschlucken). Ein leerer Text `""` heißt
„unbekannt“; was fehlt, erscheint in `finanz akten missing`. `finanz akten new` legt diese Vorlage an
(Quelle: `src/finanzanalyse/contracts/akte_template.toml`, ein Test hält beide gleich):

```toml
# Stammdaten dieser Akte (Format: docs/akten.md). Leerer Text "" = unbekannt; was fehlt, zeigt
# 'finanz akten missing'. Nach jeder Änderung: 'finanz akten sync'.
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
# quelle = "2025-11-20_rechnung_beitrag-2026.pdf"   # Datei in dokumente/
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
| `[[beitrag]]` | Beitrag laut Unterlagen: `ab`, `betrag` (Text im deutschen Format, je Zahlungsintervall), optional `intervall`, `festgesetzt` (Datum des Schreibens), `quelle` (Datei in `dokumente/`), `notiz`. Zwei Blöcke mit gleichem `ab` sind erlaubt, wenn `festgesetzt` verschieden ist: der spätere gilt (z. B. Neueinstufung im Mai rückwirkend zum 1.1.), der ersetzte steht im Index in der Notiz. |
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
Brief, nicht die Laufzeit. `finanz akten list` zeigt alle kommenden Fristen, die früheste zuerst.

## Index

`finanz akten sync` liest den Baum, prüft jede `akte.toml` und schreibt in **einer** Transaktion den
Index neu: `contract` (dazu `first_term_end`, `renewal_kind`, `renewal_months`, `notice_period_days`
aus Migration `0400`), `contract_payee`, `contract_premium` (Quelle `akte`, je `ab` der gültige
Beitrag), `contract_note` (die `[[termin]]`-Einträge, Migration `0400`) und `document` (Pfad
`akten/<bereich>/<akte>/dokumente/<datei>`, SHA-256, Datum, Art, Titel, Akte; in `_unsortiert/` ohne
Akte). Eine Akte ohne `akte.toml` steht mit dem Ordnernamen als Titel und `akte_toml_sha256 = NULL`
im Index.

- **Neuaufbau-Garantie:** Der Index hängt nur vom Baum ab. Tabellen leeren und erneut syncen ergibt
  denselben Index; die Wahrheitstabellen `document_link` und `contract_transaction` werden nie geleert.
- **Umbenennen:** zeigt eine `document_link`-Zeile auf einen Pfad, den es nicht mehr gibt, hängt der
  Sync sie über den SHA-256 an die Datei mit gleichem Inhalt.
- **Gemeldet** (Sync läuft weiter): verletzte Dateinamen, gleicher Inhalt mehrfach, Akten ohne
  `akte.toml`, falsch abgelegte Dateien und Ordner, `quelle`-Angaben ohne Datei, Verknüpfungen ins
  Leere (Dokument verschwunden, Buchungen an einer Akte, die es nicht mehr gibt).
- **Abbruch:** eine fehlerhafte `akte.toml` (Meldung mit Datei und Schlüssel); der alte Index bleibt.

`akten list`, `akten add`, `akten new` und `akten missing` syncen vorher selbst; Probleme zeigen sie
nur als eine Zeile an.

## Kommandos

| Kommando | Zweck |
|---|---|
| `finanz akten sync` | Index neu aufbauen, alle Probleme auflisten |
| `finanz akten list [--json] [--stichtag JJJJ-MM-TT]` | Akten mit Status, Dokumentzahl, aktuellem Beitrag, kommenden Fristen und angekündigtem Beitrag |
| `finanz akten new <bereich/akte> [--titel …]` | Ordner, `dokumente/`, Vorlage `akte.toml`, `notizen.md` |
| `finanz akten add <datei> --akte <bereich/akte> --art <art> [--datum …] [--titel …] [--verschieben]` | Datei unter dem Schemanamen nach `dokumente/` kopieren (mit `--verschieben`: verschieben); `--akte _unsortiert` geht auch |
| `finanz akten add <ID>[/<datei>] --from-inbox --akte … --art …` | Anhang aus `<Datenverzeichnis>/inbox/mail/<ID>/` (von `finanz mail extract`): Datum und Titelvorschlag aus der JSON-Begleitdatei (`date`, `original_name`, sonst `subject`), SHA-256 wird geprüft; die Datei wird verschoben, die Begleitdatei gelöscht, `message.eml` bleibt |
| `finanz akten missing [--akte …] [--json] [--stichtag …]` | die Fehlliste |

## Fehlliste (`finanz akten missing`)

Je Eintrag: was fehlt, **wozu** es gut ist, **wo** es vermutlich liegt (oft mit passender
`finanz mail search`), nach Nutzen sortiert (Priorität 0–100). Quellen heute:

- `contracts.AkteMissingProvider` (Stammdaten): `akte.toml` fehlt (100), Anbieter (95),
  Kündigungsfrist (90), Laufzeit (88), Verlängerung (86), Vertragsnummer (75), Zahlungsempfänger
  (70), Beitrag (65), Zahlweise (60), Beginn (55), fehlende Beitragsjahre bei jährlicher
  Verlängerung (30).
- `documents.DocumentMissingProvider` (Dokumente): Police (80), Beleg für den aktuellen Beitrag (78;
  erfüllt durch die `quelle` des aktuellen Beitrags oder eine Rechnung/Police der letzten 400 Tage),
  Vertragsbedingungen (50), Dokumente in `_unsortiert/` (45), `quelle`-Dateien, die fehlen (40).

Gekündigte Akten werden nur auf Stammdaten ohne Laufzeitfragen und auf Dokumente geprüft, beendete
und Themen-Akten gar nicht.

**Weitere Quellen** (z. B. „wiederkehrende Zahlung ohne Akte“ aus dem Analyse-Modul) docken an,
ohne `contracts` zu ändern: Unterklasse von `contracts.missing_provider.MissingProvider` mit
Konstruktor ohne Argumente und `items(context) -> list[MissingItem]`, eingetragen in
`src/finanzanalyse/<modul>/missing_providers.py`:

```python
PROVIDERS = ["finanzanalyse.analysis.unlinked_payment_provider:UnlinkedPaymentProvider"]
```

`context` (`MissingContext`) bringt `database`, `today` und die indizierten Akten (`akten`). Einträge
ohne Akte haben `akte_key = None`. Doppelte Einträge (gleiche Akte, gleicher Text) zeigt die Liste
einmal.
