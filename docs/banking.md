# Banking

Das Modul `banking` liest Kontoexporte der Banken ein und legt daraus Buchungen (`bank_transaction`) ab.
Tabellen: siehe `docs/data_model.md`. Befehle: `papierkram import`, `papierkram status`, `papierkram booking cases|merge|confirm|derive`,
`papierkram konto schliessen|oeffnen`.

## Formate

Das Format wird aus der Kopfzeile erkannt, nie geraten. Jede Datei passt zu genau einem Format.

| Kennung (`import_file.format`) | Quelle | Hinweis |
|---|---|---|
| `sparkasse_camt_csv` | Sparkasse, CSV-CAMT, 17 oder 18 Spalten | Vollständigstes Format (Referenzen, Gläubiger-ID, Mandat). Rang 30. |
| `sparkasse_short_csv` | Sparkasse, kurzes CSV, 12 Spalten mit IBAN | Weniger Felder, oft gefiltert exportiert (siehe unten). Rang 20. |
| `consorsbank_umsatz_csv` | Consorsbank, Umsatzübersicht (CSV) | Abschnitte "Allgemeine Informationen", "Kontostand", "Kontoumsätze". Rang 30. |
| `sparkasse_pdf_statement` | Sparkasse, PDF-Kontoauszug (ePostfach, Text-PDF) | Auszug je Monat bzw. Jahreskontoauszug (Darlehen); Details unten. Rang 10. |

- Das alte Sparkasse-Format mit 11 Spalten (Kontonummer/BLZ statt IBAN) wird abgelehnt, mit dem Hinweis, als
  "CSV-CAMT" neu zu exportieren.
- Unbekannte Dateien führen zu einem Fehler mit der Liste der unterstützten Formate. Beim Import aus dem Eingang
  bleiben sie dort liegen.
- Kodierung: Sparkasse-Dateien sind cp1252; eine Datei, die gültiges UTF-8 mit Umlauten ist oder eine UTF-8-BOM
  hat, wird als UTF-8 gelesen. Consorsbank: ohne Anführungszeichen; eine Zeile, deren Anführungszeichen das
  CSV-Quoting anders läse, wird abgelehnt.
- Ein Buchungstag vor 1990 oder mehr als 7 Tage in der Zukunft lehnt die Datei ab (zweistellige Jahre werden als
  20yy gelesen).
- Eine Sparkasse-Datei muss genau ein Konto enthalten. Vorgemerkte Umsätze ("Umsatz vorgemerkt") werden gezählt,
  aber nie gespeichert.
- Ein PDF ohne Auszugstitel (Schreiben, Preisinformation) ist keine Bankdatei: `papierkram import` meldet es als
  "übersprungen" (kein Fehler), siehe "Ablage der Rohdateien und Eingang".

## PDF-Kontoauszüge

Kennung `sparkasse_pdf_statement` (Rang 10, Quelle `pdf`), Code in `banking/pdf/`. Gelesen werden
Sparkasse-Kontoauszüge aus dem ePostfach (Text-PDF, keine Scans):

| Layout | Dokument | Merkmale |
|---|---|---|
| A | Girokonto bis Auszug 10/2021 | Spalten Datum, Wert, Erläuterung, Betrag; Vorzeichen hinten (`62,63-`) |
| B | Girokonto ab Auszug 11/2021 | Spalten Datum, Erläuterung, Betrag; Vorzeichen vorn; Valuta nur wenn abweichend (`/ Wert: 30.05.2025`), sonst = Buchungstag |
| C | Darlehen, Jahreskontoauszug | eine Zeile je Buchung, Kontostand zu Beginn und Ende des Zeitraums |

- **Erkennung am Inhalt**, nie am Dateinamen: Titel (`Kontoauszug 8/2020 Seite …` bzw.
  `Jahreskontoauszug für den Zeitraum …`) und Spaltenkopf. Ein PDF ohne Auszugstitel (Schreiben, AGB,
  Informationen) oder ganz ohne Text wird mit „kein Kontoauszug … übersprungen“ abgewiesen und nicht gelesen.
  Ein Auszug mit unbekanntem Spaltenkopf wird abgelehnt.
- **Spalten nach Position**: Der Text wird mit Wortpositionen gelesen (pdfplumber). Eine Zeile, die links
  der Spalte „Erläuterung“ beginnt, ist eine Buchung (sonst endet die Tabelle der Seite: Fußzeile); Zeilen
  darunter sind Verwendungszweck, auch über einen Seitenwechsel hinweg. Jedes Wort in der Betragsspalte muss
  ein Betrag im Format des Layouts sein, jede Buchung hat genau einen. Falzmarken am Rand werden ignoriert.
- **Harte Prüfung je Auszug**: Anfangssaldo + Summe der Buchungen = Endsaldo, auf den Cent. Stimmt das
  nicht, wird der Auszug nicht importiert (keine Teilübernahme). Zusätzlich muss der Anfangssaldo von
  Auszug n „Auszug Nr. n-1“ nennen.
- **Kontostände**: Anfangs- und Endsaldo werden `balance_checkpoint`s (Tagesendstand). Der Anfangssaldo
  steht auf dem Tag des vorigen Endsaldos; beim Jahresauszug gilt „Kontostand am 01.01.“ als Stand am
  31.12. des Vorjahres. Ein Jahresauszug ohne Buchungen nennt nur den Endsaldo, der Anfangssaldo ist dann
  derselbe. Folgt ein Auszug nicht lückenlos auf den vorigen, zeigt `papierkram status` das als Abweichung im
  Saldenabgleich und als fehlende Auszugsnummer.
- **Nummer und Zeitraum**: `statement_year`/`statement_no` aus dem Titel (Nummern zählen Auszüge, nicht
  Monate; 2019 und 2022 haben 13). Zeitraum = Tag nach dem Anfangssaldo bis Tag des Endsaldos. Der
  Jahresauszug bekommt keine Nummer: er nimmt am Abgleich teil wie ein Export.
- **Felder**: Buchungstag, Valuta (ungültige wie `30.02.2024` als Text), Betrag, Buchungstext, Verwendungszweck
  (Zeilen mit Leerzeichen verbunden; Leerzeichen mitten im Wort wie „Gross-Ums tadt“ stehen so im PDF und
  bleiben), Gläubiger-ID wenn gedruckt, bei Kartenzahlungen der Händler vor `//` als Gegenpartei.
  Name und IBAN der Gegenseite sind im PDF nicht abgrenzbar.
- **Zusammenspiel mit CSV**: Der Buchungstag des Auszugs ist der „Buchungstag“ der CSV (geprüft an 2.056
  gemeinsamen Buchungen, Valuta ebenfalls gleich). Eine Auszugsbuchung bestätigt die CSV-Buchung mit gleichem
  Tag und Betrag (Herkunft in `transaction_source`); die CSV liefert die Felder, das PDF füllt nur leere
  (z. B. Gläubiger-ID). Hat der Auszug in einer Gruppe mehr Buchungen, sind die übrigen neu mit Quelle `pdf`.
- Ablage wie CSV: `daten/bank/sparkasse/<konto>/<JJJJ>-<NN>_auszug_<von>_<bis>.pdf`, Jahresauszug
  `<von>_<bis>_sparkasse_pdf_statement.pdf`.

### Gefilterte Exporte

Hat eine Sparkasse-Datei mindestens 20 Zeilen und keine einzige Gutschrift, gilt sie als "nur Belastungen"
(`content_filter = debits_only`) und der Import warnt. Ebenso "nur Gutschriften" (`credits_only`): mindestens 20
Zeilen und keine Belastung. Eine Zeile mit 0,00 zählt als keins von beidem. Das kurze 12-Spalten-Format ist oft so gefiltert, weil der
Export einen Filter auf die Umsatzart erlaubt. Solche Zeiträume gelten später als nicht vollständig abgedeckt.

## Konten

- Ein Konto wird beim ersten Import einer Datei angelegt und danach über **Bank + Kontonummer** erkannt, nicht über
  die IBAN. Grund: Die Sparkassen-Fusion hat die Giro-IBAN geändert, die Kontonummer blieb gleich.
- `account_iban` hält alle IBANs, unter denen ein Konto je auftrat (erstmals/zuletzt gesehen); `account.iban` ist
  die mit dem jüngsten Datum. `papierkram status` zeigt frühere IBANs an. Gehört eine IBAN schon zu einem anderen
  Konto, wird die Datei abgelehnt.
- Art (`account.kind`):
  - `giro`: Sparkasse-Konto ohne Darlehensmerkmale. Eine Datei ohne Darlehensmerkmale ist nur der Standard "giro":
    existiert das Konto schon mit anderer Art, wird die Datei angenommen (ein Darlehensexport ohne Rate). Zeigt
    eine Datei dagegen eindeutig ein Darlehen für ein als giro angelegtes Konto, wird sie weiter abgelehnt.
  - `loan`: Sparkasse-Konto, in dem `DARLEHENSZINSEN` gebucht wird oder dessen Verwendungszweck
    "Darl.-Leistung <eigene Nummer>" nennt.
  - `clearing`: Consorsbank-Verrechnungskonto. Die IBAN wird aus Bankleitzahl und Kontonummer berechnet, weil die
    Datei keine nennt.
  Passt die Art einer neuen Datei nicht zum angelegten Konto, wird sie abgelehnt.
- **Geschlossene Konten** (`account.closed_on`, Code `AccountClosing`):
  - `papierkram konto schliessen <KONTO> --am DATUM [--bank BANK] [--json]` trägt ein, dass das Konto an diesem Tag
    geschlossen wurde; `papierkram konto oeffnen <KONTO> [--bank BANK] [--json]` nimmt das zurück. `KONTO` ist die
    Kontonummer, wie `status` sie zeigt (führende Nullen egal), oder eine IBAN, die das Konto je hatte; `--bank`
    wählt, wenn es die Nummer bei mehreren Banken gibt. `DATUM` als `JJJJ-MM-TT` oder `TT.MM.JJJJ`. Ein zweites
    `schliessen` ersetzt den Tag. Depots sind ausgenommen (Depot-Modul).
  - Gespeichert wie die Entscheidungen in `state.toml` als `[[banking.closed_accounts]]` (Bank, Kontonummer, Tag;
    `AccountClosings`), nach der Transaktion der Datenbank; `account.closed_on` ist die angewandte Form und wird bei
    jedem Import und von `papierkram booking derive` neu gesetzt – ein Neuaufbau der Datenbank verliert ihn nicht.
  - Der Tag darf nicht vor der **letzten Buchung** liegen (Fehler nennt deren Tag) und nicht in der Zukunft.
    Dateizeiträume begrenzen ihn nicht: ein Auszug darf über den letzten Tag hinausreichen (Jahreskontoauszug bis
    31.12.), und der Import prüft dieselbe Regel – so widersprechen sich Schließen, Import und erneutes Schließen nie.
  - **Import**: Eine Datei eines geschlossenen Kontos mit Buchungen *nach* dem Schließungstag wird abgelehnt
    (Konto, Schließungstag, Zahl und Tage der späteren Buchungen, Ausweg `papierkram konto oeffnen <Nummer>`);
    `import --inbox` und `eingang` lassen sie im Eingang liegen. Ältere Dateien des Kontos werden wie immer importiert.
  - Wahrheit: `closed_on` sagt, bis wann das Programm Buchungen des Kontos erwartet; das Vertragsende in der Akte
    (`akten/bank/<akte>/akte.toml`, `[laufzeit] ende`, `status`) ist die Wahrheit über den Vertrag mit der Bank.
    Beide werden von Hand gepflegt und im Code nicht gekoppelt (Kündigung und letzte Buchung liegen oft auseinander).
- **Darlehen**: Aus dem Verwendungszweck der Ratenbuchung wird "Saldo" gelesen (wird ein `balance_checkpoint`).
  Zinsen und Tilgung jeder Rate stehen in `loan_payment` (Migrationen 0100/0101, `LoanPaymentDeriver`): eine Zeile
  für **jede** Rate, die sich aufteilen lässt. Eine Rate ist eine Gutschrift auf dem Darlehenskonto, deren
  Verwendungszweck "Darl.-Leistung" nennt (CSV) bzw. deren Buchungstext "Darlehensleistung" lautet (PDF).
  Reihenfolge der Quellen je Zahl:
  - Zinsen: "Zinsen x" im Verwendungszweck (`text`), sonst die eine Zinsbuchung (`DARLEHENSZINS...`) desselben Tages
    (`interest_booking`, mit `interest_transaction_id`), sonst Rate minus "Tilgung x" (`difference`).
  - Tilgung: "Tilgung x" im Verwendungszweck (`text`), sonst Rate minus Zinsen (`difference`).
  Die Herkunft jeder Zahl steht in `principal_source`/`interest_source`. Nennen Text und Zinsbuchung verschiedene
  Zinsen, gilt der Text; der Widerspruch wird gemeldet (ebenso Tilgung + Zinsen ungleich Rate oder Zinsen größer
  als die Rate). Nicht aufteilbar ist eine Rate ohne Zahlen im Text und mit keiner oder mehreren Zinsbuchungen am
  selben Tag: dann gibt es keine Zeile, und der Fall wird gemeldet. Die Tabelle wird je Darlehenskonto nach jeder
  importierten Datei und durch `papierkram booking derive` (für eine vorhandene Datenbank, ohne Neuimport) komplett
  neu berechnet. Die Zinsbuchungen laufen zu einem Bank-Zinskonto und werden nicht als Umbuchung verknüpft.
  Auf den realen Daten sind alle Raten aufteilbar; wo beide Quellen vorliegen, ist der Zins gleich der Zinsbuchung
  desselben Tages.

## Dedup-Regel und Herkunft

Dieselbe Buchung kommt aus mehreren, sich überlappenden Dateien. Sie darf nur einmal gespeichert werden, und zwar
unabhängig von der Import-Reihenfolge.

**Regel**: Je (Konto, Tag, Betrag) hält die Datenbank `max(meiste Zeilen eines Exports, Summe der Zeilen aller
Kontoauszüge)`.
- Zwei Zeilen derselben Datei sind nie dieselbe Buchung (ein Unique-Index erzwingt das).
- Zeilen zweier verschiedener Kontoauszüge desselben Formats (anderes Jahr/andere Nummer) sind nie dieselbe
  Buchung: Kontoauszüge teilen die Buchungen untereinander auf (ein Auszug kann mitten in einem Buchungstag enden).
- Eine zweite Datei desselben Kontoauszugs bestätigt die Buchungen der ersten.

**Schlüssel**: `v1:<Buchungstag>:<Cent>:<n>`. Die Buchungen eines Kontos mit gleichem Tag und gleichem Betrag
belegen die Plätze n = 1, 2, ..., k (immer lückenlos; eine Lücke oder ein doppelter Platz bricht den Import mit
Fehler ab, statt still repariert zu werden). Es steht **kein Text** im Schlüssel. Eindeutig ist (Konto, Schlüssel).
Die Plätze werden nach jedem Import einer Gruppe **kanonisch** neu vergeben (`SlotOrder`), abhängig nur vom
Endzustand der Gruppe, nie von der Ankunftsreihenfolge der Dateien. Sortiert wird nach (1) Text-Fingerabdruck des
getragenen Inhalts (wie beim Paaren: nur Buchstaben/Ziffern, klein), (2) dem vollständigen getragenen Inhalt,
(3) den verknüpften Dateizeilen (SHA-256 der Datei, Zeile), aufsteigend. (1) zuerst, weil der Fingerabdruck stabil
bleibt, wenn später der CSV-Text den PDF-Text einer Buchung ersetzt; (3) unterscheidet Buchungen mit gleichem Inhalt,
denn zwei Buchungen teilen nie eine Dateizeile. Nur Buchungen ganz ohne Dateizeile (manuell, FinTS) mit gleichem
Inhalt wären ununterscheidbar; das wird als Fehler gemeldet. Folge: Dieselben Dateien ergeben in jeder Reihenfolge
für jede Buchung denselben Schlüssel. Eine spätere Datei, die der Gruppe eine Buchung hinzufügt oder ihren Inhalt
ändert, kann die Gruppe **umnummerieren** - mit demselben Ergebnis, das jede andere Reihenfolge der vergrößerten
Dateimenge ergibt. Deshalb verweist innerhalb der Datenbank alles über `transaction_id` (Fremdschlüssel), nie über
den Schlüssel; (Konto, `dedup_key`) ist nur die Identität über einen Neuaufbau der Datenbank aus den Rohdateien
hinweg (z. B. um Kategorien und Verknüpfungen wieder anzuhängen).

**Warum kein Text**: Reale Exporte desselben Kontos zeigten:
- Die Referenzspalten wechseln zwischen Exporten: Die Bank hat Werte von der Kundenreferenz in die Sammlerreferenz
  verschoben (hunderte Zeilen), BIC-Felder wurden leer, und einzelne Verwendungszwecke und IBANs sind später anders
  formatiert. Ein Textschlüssel hätte dieselbe Buchung doppelt angelegt.
- Vorgemerkte Umsätze erscheinen 1 bis 7 Tage später endgültig, aber mit **späterem Buchungstag**. Deshalb werden
  sie nie gespeichert; es entsteht keine Dublette mit falschem Datum.
- Umgekehrt fehlte in keinem neueren Export eine Buchung eines älteren.

**Zuordnung beim Import** (`BookingMatcher`): Die Zeilen einer Datei werden je (Tag, Betrag) mit den vorhandenen
Buchungen dieser Gruppe 1:1 gepaart:
1. gleicher Text (Fingerabdruck aus Buchungstext, Verwendungszweck, Name und IBAN der Gegenseite, nur
   Buchstaben/Ziffern, klein),
2. sonst nach größter Textähnlichkeit (Art `same_amount`),
3. der Rest sind neue Buchungen; danach werden die Plätze der Gruppe kanonisch vergeben (siehe **Schlüssel**).

Jede Dateizeile, die eine Buchung geliefert oder bestätigt hat, steht in `transaction_source` (mit Rohtext und
Art `new`/`same_text`/`same_amount`). So bleibt die Herkunft nachvollziehbar.

**Was der Text entscheidet**: Der Text entscheidet nur, *welche* Buchung einer Gruppe eine Zeile bestätigt, nie
*ob*. Auf den realen Daten sind zwei verschiedene Buchungen eines Tages oft einander ähnlicher als zwei Exporte
derselben Buchung; deshalb gibt es keine Ähnlichkeitsschwelle.

**Grenzen**: siehe Abschnitt "Grenzen" unten.

**Rang und Vorrang** (`ContentRank`): Welche Datei die Feldwerte einer Buchung liefert, entscheidet ein Rang aus
(1) Quellenart: manuell vor CSV-CAMT/Consorsbank (30) vor Sparkasse kurz (20) vor PDF (10), dann (2) **neuere
Datei gewinnt** (späteres Periodenende, dann späteres Exportdatum), zuletzt (3) Datei-Hash. Das ist eine
Gesamtordnung. **Reihenfolge-Unabhängigkeit**: Anzahl, Tage, Beträge und Summen sind von der Import-Reihenfolge
unabhängig (bewiesen, in jeder Reihenfolge getestet). Die Hauptfelder stammen aus der bestplatzierten Datei und sind
unabhängig, sofern diese Datei alle Buchungen der Gruppe aufführt (bei vollständigen Exporten der Fall). Felder, die
nur eine ältere oder schwächere Datei hat (Lückenfüllen), hängen an der Buchung, mit der die Zeile dieser Datei
gepaart wurde; in einer Gruppe mehrerer Buchungen mit drei oder mehr unterschiedlich formulierten Quellen kann diese
Paarung von der Reihenfolge abhängen. Die Schlüssel (`dedup_key`) sind unabhängig, sobald es die Paarung und der
Inhalt sind (kanonische Plätze, siehe **Schlüssel**); hängt die Paarung in diesem Grenzfall von der Reihenfolge ab,
dann unterscheiden sich die Buchungen selbst (andere Dateizeilen, ggf. andere Lückenfelder), und ihre Schlüssel
folgen dem jeweiligen Endzustand. An den realen Dateien ergaben acht Reihenfolgen ein identisches Ergebnis; ein
zweiter Durchlauf ändert nichts. Die Darlehenswerte (`loan_payment`) folgen der Datei, deren Inhalt die Buchung
trägt.
- Hat die neue Datei höheren Rang: Ihre nicht leeren Felder ersetzen die gespeicherten, `source` und
  `import_file_id` wandern mit.
- Sonst füllt sie nur leere Felder (**Lückenfüllen**).
- Dieselbe Datei (gleicher SHA-256) erneut importieren ändert nichts; fehlt nur die Archivkopie, wird sie
  wiederhergestellt.

## Grenzen

- **Keine gefilterten Exporte importieren** (weder nach Text noch nach Umsatzart gefiltert). Zwei Teilexporte, die je
  eine *andere* Zahlung desselben Tages und Betrags zeigen, werden zu einer Buchung verschmolzen, weil der Text
  sie nicht unterscheiden kann (zwei Exporte derselben Buchung sind einander oft unähnlicher als zwei verschiedene
  Buchungen eines Tages). Ein vollständiger Export dieses Tages repariert das: Er zeigt beide, die Anzahl steigt auf 2.
- **Festgehaltene Grenze (Reihenfolge)**: In einer Gruppe mehrerer Buchungen mit gleichem Tag und Betrag und drei
  oder mehr unterschiedlich formulierten Quellen (z. B. zwei CSV-Formate plus PDF) kann davon, mit welcher Buchung
  eine Zeile einer schwächeren oder älteren Datei gepaart wird, von der Import-Reihenfolge abhängen. Das betrifft
  nur die per Lückenfüllen ergänzten Nebenfelder (z. B. eine Referenz, die nur die alte Datei hat) und den Platz im
  `dedup_key`. Hauptfelder, Anzahlen, Tage, Beträge und Summen sind unabhängig. Auf den realen Daten trat das nicht
  auf (identische Ergebnisse in allen getesteten Reihenfolgen). Einzelheiten: "Rang und Vorrang".
- Eine Buchung, die die Bank zwischen zwei Exporten umdatiert, wird unter beiden Tagen gespeichert und gemeldet
  (siehe `papierkram status`, "Nicht bestätigte Buchungen"); es wird nichts automatisch gelöscht oder zusammengeführt.
  Gunnar klärt solche Fälle mit `papierkram booking` (nächster Abschnitt).

## Gemeldete Buchungen klären

Zwei Arten von Fällen warten auf eine Entscheidung (`papierkram booking cases [--json]`, `BookingCases`):
- **unconfirmed**: eine Buchung, die ein Export nicht aufführt, obwohl er ihren Tag abdeckt (umdatiert, storniert
  oder gefilterter Export). Dazu Zusammenführ-Kandidaten: Buchungen desselben Kontos und Betrags binnen 10 Tagen,
  die keine Datei zusammen mit ihr aufführt.
- **undecided**: zwei Buchungen desselben Kontos, Tages und Betrags, die keine einzelne Datei zusammen aufführt;
  dass es zwei sind, beruht nur auf der Regel "Kontoauszüge addieren sich" (ein Auszug endet mitten am Tag).

Je Fall zeigt der Befehl die Felder beider Seiten und jede Dateizeile (Datei, Format, Zeitraum, Zeile, Rohtext).
Ein Fall verschwindet, sobald er entschieden ist.

- `papierkram booking merge <id> <id>`: dieselbe Zahlung, zusammenführen. Überlebende ist die Buchung der besseren
  Quelle (`ContentRank`); die andere füllt nur leere Felder, der Tag ist der der überlebenden Buchung. Die
  schwächere wird **gelöscht**, nachdem Dateizeilen (`transaction_source`), Kategorien, Dokument- und
  Aktenverknüpfungen und `contract_premium`-Verweise auf die überlebende gewandert sind. Eine Regelkategorie, die
  beide haben, entfällt für die schwächere; eine gleiche Verknüpfung bleibt einmal. Danach werden die Plätze
  (`dedup_key`) neu vergeben und `loan_payment` neu berechnet. Abgelehnt (nichts wird geschrieben) wird, wenn
  eine Datei beide Buchungen aufführt (zwei Zeilen einer Datei sind nie dieselbe Buchung), Konto oder Betrag
  verschieden sind, beide verschiedene manuelle Kategorien oder verschieden verknüpfte Dokumente/Akten haben, oder
  eine dem Code unbekannte Tabelle Einträge der zu löschenden Buchung hält.
- `papierkram booking confirm <id>`: die Buchung ist **echt**, obwohl ein Export sie nicht aufführt; `status` und
  `cases` melden sie für diese Exporte nicht mehr. `papierkram booking confirm <id> <id>`: **verschiedene Zahlungen**;
  das Paar ist kein Kandidat und kein offener Fall mehr. Beide Ids müssen zu demselben Konto und Betrag gehören.
- `--json` liefert das Ergebnis maschinenlesbar (für Agenten); `merge` und `confirm` melden dabei auch Probleme
  älterer Entscheidungen, die sich nicht mehr anwenden ließen.

**Entscheidungen** stehen in `state.toml` als `[[banking.decisions]]` (`BookingDecision`, mit Notiz und Zeitpunkt
zum Lesen), nicht über Buchungs-Ids, sondern über Dateizeilen `<sha256 der Datei>:<Zeile>`, die die Buchung
aufführen. Dadurch überstehen sie einen Neuaufbau der Datenbank aus den Rohdateien. Der `DecisionApplier` wendet
sie nach jeder importierten Datei und durch `papierkram booking derive` erneut an; `booking_acknowledgement` wird dabei
als Ganzes neu aufgebaut. Eine Zusammenführung, deren Datei noch nicht importiert ist, wartet und greift beim Import
dieser Datei. Eine Zusammenführung, die jetzt abgelehnt würde (z. B. widersprüchliche manuelle Kategorien), bleibt
ungetan und wird als Problem gemeldet; der Import läuft weiter. Entscheidung und Änderung der Datenbank erfolgen in
einer Transaktion; `state.toml` wird zuletzt geschrieben.

`papierkram booking derive [--json]` berechnet die abgeleiteten Tabellen der vorhandenen Datenbank neu (Darlehensraten,
Umbuchungsverknüpfungen, Entscheidungen, Schließungstage der Konten), z. B. nach einem Update ohne Neuimport, und meldet nicht aufteilbare
Raten und Widersprüche.

## Umbuchungen eigener Konten

Nach jedem Import verknüpft der `TransferLinker` Buchungen mit eigenen Konten (`transfer_account_id`), damit
Auswertungen sie nicht als Einnahme oder Ausgabe zählen. Eine Gegenseite gilt als eigenes Konto, wenn

- ihre IBAN eine bekannte IBAN eines eigenen Kontos ist (auch frühere), oder
- sie eine gültige deutsche IBAN mit Nummer eines eigenen Kontos und einer Bankleitzahl ist, unter der die Bank
  sonst bekannt ist (z. B. die alte Darlehens-IBAN vor der Fusion), oder
- sie nur eine Kontonummer nennt (Darlehensauszahlung: Nummer, Bankleitzahl in der BIC-Spalte oder gar nicht): dann
  zählt sie bei passender Bankleitzahl bzw. beim gleichen Institut.

Bereits verknüpfte Buchungen werden nicht überschrieben. Bei jedem Import werden auch ältere Buchungen
nachträglich verknüpft.

## Ablage der Rohdateien und Eingang

- Jede importierte Datei wird byteidentisch archiviert: `daten/bank/<bank>/<konto>/<von>_<bis>_<format>.csv`
  bzw. `.pdf`; ein nummerierter PDF-Auszug heißt `<JJJJ>-<NN>_auszug_<von>_<bis>.pdf` (bei Namenskollision `_2`, `_3`, ...). Original und Kopie werden nie verändert.
- Befehle:
  - `papierkram import <Datei> [<Datei> ...]`: einzelne Dateien.
  - `papierkram import --inbox`: alle Dateien direkt in `daten/inbox/`. Erfolgreich importierte Dateien werden dort
    gelöscht, aber erst nachdem die archivierte Kopie byteweise (Hash) verglichen wurde; weicht sie ab, stoppt der
    Befehl und die Datei bleibt liegen. Abgelehnte Dateien bleiben liegen und werden gemeldet. Ein PDF, das kein Kontoauszug ist
    (Schreiben, Text-loses PDF), wird als "übersprungen" gemeldet und bleibt unverändert im Eingang (es gehört
    zum Akten-Modul); es ist kein Fehler, der Rückgabewert bleibt 0.
  - `papierkram eingang`: nimmt Bankdateien aus `inbox/` (Repo-Ordner, schneller Eingang, auch `inbox/lokal/`), aus `daten/inbox/` und
    aus den Eingängen des Dokumentenarchivs genauso an wie `import --inbox` (Erkennung `BankFileRecognition`, Import
    `InboxImport.import_one`, Entfernen erst nach dem Hashvergleich der Archivkopie); alles andere geht ins Dokumentenarchiv
    (`docs/archiv.md`, „Der Eingang für alles“). Eine Bankdatei, die Banking nicht importieren kann, bleibt liegen und geht nie dorthin.
  - Entweder Dateien oder `--inbox`, nicht beides.
  - `--json`: Ergebnis maschinenlesbar (für Agenten).
- Pro Datei wird gemeldet: Format, Konto, Zeilen, neue Buchungen, bereits bekannte, vorgemerkte (übersprungen),
  Warnungen, "übersprungen - keine Bankdatei" bei einem PDF ohne Kontoauszug. Rückgabewert 1, wenn eine Datei
  abgelehnt wurde; übersprungene Dateien zählen nicht als abgelehnt. Die Sicherung hängt nur an importierten Dateien.
- Jede Datei wird in einer Transaktion importiert: bei einem Fehler bleibt die Datenbank unverändert und die
  Archivkopie wird wieder entfernt.
- Nach einem Import neuer Dateien läuft die Sicherung, falls fällig.

## Export-Anleitung

Die genauen Menünamen können sich je nach Online-Banking-Version unterscheiden; sinngemäß:

**Sparkasse** (Online-Banking, Umsätze des Kontos):
1. Konto öffnen, Umsätze anzeigen, Export wählen.
2. Format "CSV-CAMT" wählen (nicht "CSV-MT940", nicht PDF). Das 12-Spalten-Kurzformat wird ebenfalls gelesen, ist
   aber ärmer.
3. **Keinen Filter auf die Umsatzart** setzen (sonst fehlen z. B. alle Gutschriften).
4. Einen **möglichst langen Zeitraum** wählen. Überlappung ist unproblematisch.
5. Datei nach `daten/inbox/` legen und `papierkram import --inbox` ausführen.

**Consorsbank** (Verrechnungskonto):
1. Verrechnungskonto öffnen, Umsätze, Zeitraum wählen, Export als CSV "Umsatzübersicht".
2. Wieder in den Eingang legen und importieren.
3. Der Kontostand in der Datei gilt nur für das Exportdatum; für den Saldenabgleich braucht es Exporte an
   verschiedenen Tagen.

Darlehenskonten der Sparkasse werden wie Girokonten exportiert (CSV-CAMT); der Saldo steckt im Verwendungszweck
der Raten.

## Was `papierkram status` meldet

Je Konto (Depots gehören zum Depot-Modul und fehlen hier); `--json` liefert dieselben Angaben maschinenlesbar,
zusätzlich die Dateien im Eingang (`inbox`, alle; `inbox_bank_files` = noch zu importieren, `inbox_documents` =
PDFs, die kein Kontoauszug sind).

- **Buchungen**: Zeitraum (erste bis letzte Buchung), Anzahl, Zahl der Dateien, Zeitpunkt des letzten Imports,
  frühere IBANs.
- **Überlappung**: Dateizeilen, die als bereits bekannt erkannt wurden, davon mit abweichendem Text. Hohe Werte
  sind normal, wenn sich Exporte überschneiden.
- **Umbuchungen** mit eigenen Konten (Anzahl).
- **Abdeckung** aus den Dateizeiträumen:
  - "Vollständig abgedeckt": Zeiträume ungefilterter Dateien.
  - "Mögliche Lücke": zwischen zwei vollständigen Zeiträumen hat keine Datei Buchungen; entweder fehlt ein Export
    oder es gab keine Umsätze.
  - "nur aus gefiltertem Export": je Seite benannt (nur Belastungen bzw. nur Gutschriften), die andere Seite
    fehlt; Kontoauszüge (PDF) bzw. ein ungefilterter Export ergänzen.
- **Monate ohne Buchung** zwischen erster und letzter Buchung.
- **Geschlossenes Konto** (`konto schliessen`): Kopfzeile „… - geschlossen am TT.MM.JJJJ“; es wartet nicht mehr auf
  Dateien (kein Stille-Hinweis), Lücken innerhalb seiner Lebenszeit werden weiter gemeldet. Reicht keine Datei bis
  zum Schließungstag, steht „Lücke bis zur Schließung: keine Datei reicht über <Tag> hinaus, <von>-<bis> fehlt“
  (letzter Export bzw. Schlussauszug fehlt, oder es gab keine Umsätze mehr). JSON: `closed_on`, `data_until`
  (letzter Tag der Daten: letzte Buchung oder Ende des jüngsten Dateizeitraums), `missing_before_close`.
- **Stille** (nur offene Konten, ein Hinweis, kein Fehler): reicht `data_until` länger zurück als die Grenze der
  Kontoart, steht „Hinweis: seit <Tag> keine Datei/Buchung mehr … ist das Konto geschlossen: `papierkram konto
  schliessen <Nummer> --am JJJJ-MM-TT`“, am Ende eine Sammelzeile. JSON: `silent_since`, `silence_limit_days`.
  Grenze (`AccountSilence`, einzige Stelle) = üblicher längster Abstand zweier Buchungen der Art + 62 Tage (zwei
  Monate ohne Abruf): Giro und Kreditkarte 31 (mindestens monatlich Entgelt bzw. Abrechnung) → 93 Tage; Darlehen 92
  (Rate monatlich oder höchstens vierteljährlich) → 154; Verrechnungskonto 92 (Dividenden, Sparplan) → 154;
  Sparkonto 365 (Jahreszins) → 427; sonstige 92 → 154.
- **Fehlende Kontoauszüge**: Lücken in den Auszugsnummern (für PDF; eine fehlende Nummer 13 wird nie gemeldet).
- **Saldenabgleich**: Zwischen zwei bekannten Kontoständen müssen die Buchungen genau die Änderung ergeben. Das JSON
  hat `state` (`ok`/`deviation`/`unchecked`); `ok` ist nur wahr, wenn mindestens ein Abschnitt geprüft wurde.
  - "OK": alle Abschnitte stimmen auf den Cent; genannt wird, wie viele der Buchungen die geprüften Abschnitte
    enthalten und wie viele vor dem ersten bekannten Kontostand liegen.
  - "ABWEICHUNG": je Abschnitt erwartete Änderung, gebuchte Summe, Anzahl der Buchungen und Differenz; ebenso wenn
    am selben Tag verschiedene Kontostände vorliegen.
  - "NICHT GEPRÜFT" (JSON `state: unchecked`, `ok: false`): kein oder nur ein Kontostand bekannt (Sparkasse-
    Girokonten liefern in der CSV keinen Saldo; bei Darlehen kommt er aus den Raten, bei Consorsbank aus dem
    Exportkopf). Das ist kein Ergebnis "in Ordnung".
  - **Rechnerischer Kontostand** vor der ersten Buchung (aus einem Kontostand zurückgerechnet; mit Vorbehalt
    genannt, wenn die Abdeckung Lücken hat) und Zahl der Buchungen nach dem letzten bekannten Kontostand
    ("noch ungeprüft").
- **Nicht bestätigte Buchungen** ("ACHTUNG: ... fehlen in einem Export, der ihren Tag abdeckt"): Eine Buchung, die
  ein Export nicht aufführt, obwohl ihr Tag echt innerhalb seines Zeitraums liegt (erster und letzter Tag zählen
  nicht; ein gefilterter Export zählt nur für seine Seite). Die Bank hat sie umdatiert oder entfernt, oder ein
  Export ist gefiltert. Gezeigt je Buchung mit Id, Tag, Betrag und Datei; nach jedem Import erscheint dazu auch
  eine Warnzeile. Bestätigte (`papierkram booking confirm`) Paare aus Buchung und Export werden ausgelassen; der
  ACHTUNG-Hinweis verweist auf `papierkram booking cases`.
- **Eingang**: Bankdateien, die in `daten/inbox/` warten, mit Hinweis auf `papierkram import --inbox`. PDFs, die kein
  Kontoauszug sind (Schreiben, Informationen), stehen in einer eigenen Zeile als Dokumente, keine Importe, mit
  dem Hinweis `papierkram dokumente intake <Datei>` (oder die Datei nach `inbox/dokumente/` legen, `docs/archiv.md`). Ein unlesbares PDF oder eines mit
  unbekanntem Layout zählt weiter als Bankdatei (der Import nennt den Grund).

Am Ende des Befehls steht eine Zeile für Konten ohne Saldenabgleich sowie Warnungen bei Abweichungen und bei nicht
bestätigten Buchungen (Rückgabewert bleibt 0).
