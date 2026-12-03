# Analyse (`analysis`)

Das Modul `analysis` kategorisiert die Buchungen, erkennt wiederkehrende Zahlungen, findet Auffälligkeiten,
rechnet die Finanzlage und schreibt daraus einen HTML-Bericht. Code: `src/papierkram/analysis/`, Regeln:
`regeln/`, Migration `0300_analysis_categories.sql`, Tests: `tests/analysis/`. Befehle: `papierkram categorize`,
`papierkram report`, `papierkram findings`, `papierkram recurring`. Die Grundsätze (Text ist Wahrheit, DB ist Index) stehen in
`docs/architecture.md`, die Akten in `docs/akten.md`, die Buchungen in `docs/banking.md`.

## Zweck

Gunnar will unnötige oder unnötig teure Ausgaben finden und wissen, wie es um seine finanzielle Sicherheit steht,
ohne selbst etwas zu pflegen. Das System findet, nennt die Belege (Buchungen mit Datum und Betrag) und stellt kurze,
konkrete Fragen („Nutzt du X noch?“, „Wofür war diese Zahlung?“). Es gibt keine allgemeinen Spartipps und keine
Wertung: nur, was die Daten zeigen. Geschäftlich wirkende Buchungen auf dem Privatkonto (Gärtnerei) werden
markiert, nicht beurteilt. Jede Zahl nennt ihren Zeitraum und sagt, was in den Daten fehlt (andere Konten, Bargeld,
Lücken in den Auszügen).

## Ablauf

```
Ledger (Buchungen)  ->  CounterpartyResolver  ->  Regeln/Kategorien  ->  RecurringDetector
                                                          |                     |
                                          Akten-Verknüpfung (ContractMatcher) <-+
                                                          |
                              FindingEngine · PositionCalculator · InsuranceOverview  ->  ReportBuilder -> HTML/JSON
```

1. **Ledger** liest alle Buchungen aller Konten (`bank_transaction`) samt Konto-Art und Gegenkonto; Abdeckung,
   Salden und Konten kommen aus `banking` (`StatusService`).
2. **CounterpartyResolver** gibt jeder Buchung eine stabile Gegenpartei (Abschnitt Gegenpartei).
3. **Regeln** (`regeln/regeln.toml`) ordnen jeder Buchung eine Kategorie zu; ohne Treffer gilt die Kategorie mit
   Rolle `unklar`.
4. **RecurringDetector** findet aus allen Buchungen die wiederkehrenden Zahlungen (Serien).
5. **Akten**: der `ContractMatcher` verknüpft Buchungen über die `[[zahlungsempfaenger]]` der Akten mit dem Vertrag.
6. **Auffälligkeiten, Finanzlage, Versicherungsübersicht** werden aus diesem Lauf (`AnalysisRun`) berechnet und
   vom `ReportBuilder` zu einem Datensatz zusammengesetzt, den `HtmlReport` rendert oder `--json` ausgibt.

Jeder Befehl beginnt gleich: `findings` und `recurring` gleichen zuerst den Akten-Index ab (`akten sync`),
dann `AnalysisService.refresh` (kategorisieren, automatische Akten-Verknüpfungen speichern), danach genau ein
`AnalysisService.run` (`RefreshedRun`). `categorize` kategorisiert nur; `report` ruft `refresh` und `run` selbst auf
(ohne vorherigen Akten-Abgleich, siehe Abweichungen).

**Gespeichert wird**, was Wahrheit ist oder sonst teuer zu erraten wäre:

| Was | Tabelle | Art |
|---|---|---|
| Kategorien und Regeln | `category`, `category_rule` | Index von `regeln/`, bei jedem Lauf abgeglichen (Ids bleiben stabil) |
| Zuordnung per Regel | `transaction_category`, `assigned_by = 'rule'` | abgeleitet, bei jedem Lauf ersetzt |
| Zuordnung von Hand | `transaction_category`, `assigned_by = 'manual'` | Wahrheit, ein Lauf fasst sie nie an |
| Automatische Akten-Verknüpfung | `contract_transaction`, `linked_by = 'auto'` | abgeleitet, wird nachgeführt |
| Entscheidungen zu Auffälligkeiten | `finding_decision` | Wahrheit |

**Bei jedem Lauf neu berechnet** werden Gegenparteien, Serien, Auffälligkeiten, Finanzlage und Bericht. Sie hängen
von der gesamten Buchungsmenge ab (ein neuer Import kann zwei Schreibweisen zu einer Gegenpartei vereinen, eine
Serie verlängern oder beenden) und hätten als gespeicherte Werte keine eigene Wahrheit, die man pflegen müsste. Damit
Entscheidungen und manuelle Zuordnungen trotzdem halten, haben Gegenparteien und Auffälligkeiten stabile Schlüssel
mit Aliasen (siehe unten). Wiederholte Läufe ohne neue Daten schreiben nichts: jede Schreibmethode schreibt nur, was
sich unterscheidet.

## Gegenpartei

`Counterparty.key` ist die Identität des Gegenübers einer Buchung, unabhängig davon, wie die Bank es schreibt.
Er wird bei jedem Lauf berechnet und nicht gespeichert. Die erste Regel, die zutrifft, entscheidet
(`BookingClassifier`, danach `PayeeGrouping`):

| Reihenfolge | Fall | Schlüssel | `basis` |
|---|---|---|---|
| 1 | Umbuchung zu oder von einem eigenen Konto (`transfer_account_id` gesetzt) | `own:<Konto-Id>` | `own_account` |
| 2 | Wertpapierbuchung ohne Gegenpartei, Verwendungszweck nennt eine WKN | `wkn:<WKN>` | `security` |
| 3 | weder Name noch gültige IBAN: die Bank selbst (Entgelte, Zinsen) | `bank:<Buchungstext>` | `bank` |
| 4 | Zahlungsdienst aus `intermediaries.toml`, Händler lesbar | `via:<Dienst>:<Händler>` | `intermediary` |
| 4b | Zahlungsdienst, Händler nicht lesbar | `int:<Dienst>` (`resolved = False`) | `intermediary` |
| 5 | gewöhnlicher Empfänger: Gläubiger-ID vor IBAN vor normalisiertem Namen | `cid:…`, `iban:…`, `name:…` | `creditor_id`, `iban`, `name` |

Alle schwächeren Merkmale derselben Gegenpartei stehen in `aliases`; `Counterparty.matches(key)` trifft auch sie.
Eine Entscheidung zu einer Auffälligkeit, die unter einem alten Schlüssel gespeichert wurde, gilt deshalb weiter,
wenn der Empfänger später mit IBAN statt nur mit Namen auftaucht.

**Zwischenhändler** (`intermediaries.toml`, allgemeines Wissen, keine persönlichen Daten): Je Eintrag `key`,
`label`, ein Muster auf den Namen, optional Gläubiger-IDs, Buchungstext und Muster, die den Händler aus dem Namen
(`name_merchant`) oder dem Verwendungszweck (`purpose_merchant`) lesen, feste `services` und ein `fallback`.
Reihenfolge der Händlersuche: `services`, Name, Verwendungszweck, Fallback; der erste passende Eintrag gilt.
Enthalten sind PayPal, Klarna, Amazon, SumUp, Mollie, Adyen, Worldline, Visa und „Kartenzahlung (Händler
unbekannt)“. Die Datei wird streng gelesen (unbekannter Schlüssel oder ungültiger Ausdruck ist ein Fehler). Regeln
können über `ueber` auf den Dienst zielen (`Counterparty.via`).

**Zusammenführen** (`PayeeGrouping`): Namen mit denselben Buchstaben (Leerzeichen ignoriert) sind ein Knoten; ein
durch den Export beschädigter Name (U+FFFD statt Umlaut) wird als der eine unbeschädigte Name gelesen, auf den er
passen kann. Gläubiger-ID und IBAN verbinden alle Namen, die mit ihnen vorkommen. Der Schlüssel der Gruppe ist ihr
stärkstes Merkmal, die übrigen werden Aliase. Das Ergebnis hängt nicht von der Reihenfolge der Buchungen ab.

**Sammelkonten**: Fallen die Namen hinter einer Gläubiger-ID oder IBAN in zwei oder mehr Gruppen
unverwandter Namen (`NameSimilarity`: gleiche Buchstaben, ähnliche Schreibung ab 0,85, enthaltene Wörter, gemeinsame
Wörter, Akronym), ist das Konto geteilt (Konto eines Kartenabwicklers, Sammel-Gläubiger-ID) und verbindet nur die
verwandten Namen untereinander. `papierkram categorize --explain` nennt das.

**Grenzen**: Der Name der Gegenpartei ist nur so gut wie der Export. Buchungen, bei denen der Empfänger nur im
Anfang des Verwendungszwecks steht (ältere PDF-Kontoauszüge), haben keinen Namen und keine IBAN und werden zu
`bank:<Buchungstext>`; solche Zahlungen teilen sich dann eine Gegenpartei und eine Serie wird an der Formatgrenze
getrennt. Ein neues Mandat oder eine neue IBAN spaltet einen Vertrag in zwei Gegenparteien (die
Fortsetzungs-Prüfung für „neu“ und „beendet“ fängt das teilweise ab, siehe Auffälligkeiten).

## Kategorien und Regeln

**Wo und warum.** `regeln/kategorien.toml` (Taxonomie) und `regeln/regeln.toml` (geordnete Regeln) sind
committierte Textdateien und die Wahrheit: man sieht in `git log`, warum eine Buchung wo steht, und eine Regel
gilt für alle Buchungen, auch künftige. Die Tabellen `category` und `category_rule` sind ihr Index; ihn gleicht jeder
Lauf ab. Von Hand gesetzte Zuordnungen gehören nicht in eine Datei, sondern als `assigned_by = 'manual'` in die DB
(Einzelfälle). Ort der Dateien: `<Repo>/regeln`; für Tests oder eine zweite Arbeitskopie `settings.toml` →
`[analysis] regeln = "<vollständiger Pfad>"`.

Beide Dateien werden streng gelesen (`RuleFiles`): unbekannter Schlüssel oder Wert, Unterkategorie vor ihrer
Oberkategorie, doppelter Name, ungültiger regulärer Ausdruck, unbekannte Kategorie in einer Regel, fehlende oder
mehrfache Kategorie mit Rolle `unklar` sind Fehler mit Datei, Eintrag und Schlüssel.

### `kategorien.toml`

Je Eintrag `[[kategorie]]`:

```toml
[[kategorie]]
name = "Versicherung"               # 'Oberkategorie' oder 'Oberkategorie/Unterkategorie', höchstens zwei Ebenen
art = "ausgabe"                     # ausgabe | einnahme | umbuchung | neutral
rolle = "versicherung"              # feste Bedeutung (Tabelle unten)
fix = true                          # Fixkosten (vertraglich, wiederkehrend); Standard false
[[kategorie]]
name = "Versicherung/Kfz"           # erbt art, rolle und fix von der Oberkategorie
versicherungsart = "kfz"            # nur bei Rolle 'versicherung'
```

Der Name ist die Identität (Pfad); umbenennen heißt löschen und neu anlegen. Fällt eine Kategorie aus der Datei,
die noch manuelle Zuordnungen trägt, verweigert der Lauf das mit einer Meldung (erst `--set` umhängen oder
`--unset`). `versicherungsart`: `kfz`, `haftpflicht`, `hausrat`, `wohngebaeude`, `rechtsschutz`, `bu`,
`risikoleben`, `leben`, `kranken`, `unfall`, `reise`, `tier`.

Auswertungen wählen Kategorien nach **Rolle**, nicht nach Namen; die Namen darf Gunnar frei ändern. Die Rollen
(`Category.ROLES`) und wofür der Code sie braucht:

| Rolle | Verwendung |
|---|---|
| `einkommen`, `kapitalertrag`, `privat`, `geschaeft` | Teile der Einnahmen in der Finanzlage; `geschaeft` auch Auffälligkeit „geschäftlich“; `privat`/`haendler_unbekannt`/`unklar` machen eine große Einzelzahlung zur Frage |
| `darlehen_rate` | Rate vom Girokonto an das Darlehenskonto (Umbuchung): Fixkostenquote, Darlehensbelastung, Liquidität, Fehlliste |
| `darlehen_zins` | Zinsen auf dem Darlehenskonto: Ausgabe, Darlehens-Auffälligkeit und -Übersicht |
| `abo` | Auffälligkeit „Abo“; `neu` meldet sie nicht doppelt |
| `versicherung` | Versicherungsübersicht, doppelte Versicherung (mit `versicherungsart`), Fehlliste |
| `energie`, `telekom` | Fehlliste; ein Jahresbetrag der Energie gilt als Abrechnung, nicht als Preis |
| `bankgebuehr`, `sollzins`, `inkasso`, `bargeld` | je eine eigene Auffälligkeit; vom Trend ausgenommen |
| `sparen` | Wertpapierkäufe und Sparpläne: Geldanlage, keine Ausgabe |
| `umbuchung` | Umbuchung zwischen eigenen Konten |
| `kreditkarte` | Sammelbuchung anderer Ausgaben: die Auffälligkeiten rechnen sie nicht als Ausgabe (Trend, große Einzelzahlung); die Finanzlage zählt sie als Ausgabe ihrer Kategorie |
| `unklar` | genau eine Kategorie; alles ohne Regel; zählt nach Vorzeichen (Abgang Ausgabe, Eingang Einnahme) |
| `wohnen`, `hausbau`, `mobilitaet`, `lebensmittel`, `freizeit`, `konsum`, `gesundheit`, `kinder`, `steuern`, `spenden`, `haendler_unbekannt`, `sonstiges` | Ausgabekategorien ohne eigene Auswertung; sie unterscheiden die Posten in den Tabellen des Berichts |

`fix = true` kennzeichnet Fixkosten (Fixkostenquote, Preiserhöhung, Fehlliste). `art = "umbuchung"` ist weder
Einnahme noch Ausgabe.

### `regeln.toml`

Eine Regel ist ein `[[regel]]`; **alle** angegebenen Bedingungen müssen passen, mindestens eine außer `richtung`;
die **erste** passende Regel in Dateireihenfolge gewinnt. Deshalb stehen oben die strukturellen Regeln (Darlehen,
eigene Konten, Wertpapiere, Bank), dann Empfänger vom speziellen zum allgemeinen, zuletzt Auffangregeln.

| Schlüssel | Bedeutung |
|---|---|
| `name` | eindeutig und stabil (steht bei der Zuordnung) |
| `kategorie` | Pfad aus `kategorien.toml` |
| `gegenpartei` | regulärer Ausdruck (Groß/Klein egal, irgendwo im Text) auf den erkannten **und** den rohen Namen |
| `ueber` | Ausdruck auf den Zahlungsdienst (`Counterparty.via`) |
| `zweck`, `buchungstext` | Ausdruck auf Verwendungszweck / Buchungstext der Bank |
| `glaeubiger_id`, `iban`, `mandat` | exakter Vergleich (ohne Leerzeichen, groß); IBAN nur von Firmen |
| `richtung` | `soll` (Abgang) oder `haben` (Eingang) |
| `konto_art` | Art des Kontos der Buchung: `giro`, `loan`, `clearing`, `savings`, `depot`, `credit_card`, `other` |
| `eigenes_gegenkonto` | Umbuchung mit einem eigenen Konto dieser Art, `beliebig` = jedes |
| `betrag_min`, `betrag_max` | auf den vorzeichenbehafteten Betrag, deutscher Text, z. B. `"-50,00"` |

```toml
[[regel]]
name = "Streaming: Beispieldienst"
kategorie = "Abos & Mitgliedschaften/Streaming & Medien"
gegenpartei = 'beispieldienst'
richtung = "soll"
```

**Erklärbar**: `papierkram categorize --explain <Buchungs-Id>` zeigt die Buchung, die Herleitung der Gegenpartei, die
gewinnende Regel mit ihren Bedingungen und spätere Regeln, die ebenfalls passen würden (Überschneidungen). **Von
Hand gewinnt**: `--set <Id> "<Pfad>"` legt eine manuelle Zuordnung an, die jede Regel übersteuert (`--explain`
nennt dann beide); `--unset <Id>` entfernt sie. **Idempotent**: derselbe Stand von Dateien und Buchungen ergibt
dieselben Zuordnungen und keinen Schreibzugriff.

**Neue Regel (Ablauf für einen Agenten)**:

1. `papierkram categorize --unclear` zeigt die größten unklaren Buchungen (Id, Datum, Betrag, Gegenpartei, Zweck).
2. Je Gegenpartei `--explain <Id>` lesen: was weiß das System, welche Merkmale sind stabil (Gegenpartei, Gläubiger-ID,
   Zweck-Stamm)?
3. Eine Regel in `regeln/regeln.toml` an der richtigen Stelle einfügen (vor allgemeineren Regeln), möglichst
   über `gegenpartei` oder `glaeubiger_id`, nur bei Bedarf über `zweck`. Kurze Wortstämme nutzen: PDF-Umbrüche
   setzen Leerzeichen in Wörter.
4. Fehlt eine Kategorie, sie in `kategorien.toml` mit Rolle anlegen; Unklares nicht raten, sondern Gunnar fragen.
5. `papierkram categorize` erneut laufen lassen: Anteil unklar (nach Anzahl und Umsatz) und „Regeln ohne Treffer“ prüfen.
   Einzelfälle mit `--set`, nicht mit einer zu breiten Regel lösen.

## Wiederkehrende Zahlungen

Der `RecurringDetector` sucht je Gegenpartei und Richtung (Abgang/Eingang) und, wo eine Gegenpartei mehrere
SEPA-Mandate mit je mindestens zwei Zahlungen nutzt, je Mandat (`StreamSplitter`) nach Serien; eine Serie braucht
mindestens zwei oder drei Zahlungen (Tabelle). Zahlungen von 0 € zählen nicht.

- **Buchungen ohne Mandat** (ältere Exporte, PDF-Auszüge) heißen „unbekannt“, nicht „anderer Vertrag“: eine solche
  Buchung vor der ersten Buchung mit Mandat schließt sich beim Aufteilen dem Mandat an, dessen Rhythmus sie fortsetzt
  (sie liegt in der Toleranz eines Termins im Rhythmus seiner Zahlungen; passen mehrere, entscheidet der deutlich
  nächste Betrag, sonst bleibt sie im Rest). So reicht eine Jahresprämie, die erst seit Kurzem ein Mandat trägt, bis
  zu ihren ersten Zahlungen zurück. Buchungen ohne Mandat zwischen Mandatsbuchungen bleiben im Rest.
- In einem Strom eines Mandats sprechen die übrigen Buchungen **desselben Mandats** (z. B. eine Nachbelastung neben
  der Jahresprämie) nicht gegen eine Serie (`FitJudge`): sie gehören zum selben Vertrag. Angeschlossene Buchungen
  ohne Mandat zählen wie sonst.

| Intervall | Toleranz um den erwarteten Tag | fehlende Termine in Folge | Mindestzahl Zahlungen | volle Sicherheit ab |
|---|---|---|---|---|
| monatlich | 6 Tage | 2 | 3 | 8 |
| zweimonatlich | 9 Tage | 1 | 3 | 6 |
| vierteljährlich | 12 Tage | 1 | 3 | 5 |
| halbjährlich | 18 Tage | 1 | 3 | 4 |
| jährlich | 25 Tage | 1 | 2 | 4 |

- **Termine** sind Anker plus k Perioden (Tag am Monatsende gekürzt), sodass Schwankungen um den Tag sich nicht
  summieren; der Anker wandert mit dem Median der Abweichungen. Je Termin zählt eine Zahlung (die nächste am Termin).
  Ausgelassene Termine in der Serie stehen in `skipped`; mehr fehlende Termine in Folge als erlaubt trennen die
  Serie. Mindestens 60 % der Termine müssen belegt sein.
- **Betragsstufen**: `fixed` (ein Betrag), `stepped` (wenige dauerhafte Stufen; Toleranz 2,5 %, grob 15 %) oder
  `variable`. Eine Stufe muss mindestens zwei Zahlungen halten (halbjährlich und jährlich: eine); es gibt höchstens
  ein Drittel so viele Stufen wie Zahlungen (mindestens zwei). Halbjährlich und jährlich darf jede Zahlung eine neue Stufe sein, solange keine
  frühere Stufe wiederkehrt: eine Jahresprämie, die sich jedes Jahr ändert, ist gestuft mit allen Preisschritten,
  zwei sich abwechselnde Beträge sind variabel. Eine solche Serie mit mehr Stufen als einem Drittel der Zahlungen
  gilt bei der Prüfung wie eine variable (Betragsstabilität = Streuung der Beträge, Belegregel unten). Einzelne Ausreißer
  (Nachbelastung, anteiliger Beginn, Übergang) zählen weder als Stufe noch als Preisschritt. Jeder dauerhafte Wechsel
  ist ein `PriceStep` mit alt, neu, Prozent und Prozent pro Jahr (nur wenn der alte Preis mindestens 30 Tage galt;
  `held_days` unbekannt, wenn die Serie am Anfang der Daten beginnt).
- **Doppelte Zahlungen**: eine weitere Zahlung desselben Betrags im selben Termin ist ein Paar in `double_payments`,
  aber nur wenige. Eine zweite Zahlung in den meisten Terminen ist eine zweite Serie.
- **Gemischte Ströme**: Zahlungen eines Händlers, in dem ein Abo zwischen Einkäufen steckt, findet der betragsgeführte
  Fit (er braucht vier Zahlungen, sein Betrag darf sich nicht oft ändern, und er muss den Strom erklären). Was
  keine Serie wird und mindestens sechs Zahlungen im letzten Jahr hat, ist eine unregelmäßige Gewohnheit
  (`interval_months = 0`, Sicherheit 0,5 bis 1). Seltene Einkäufe bleiben außen vor.
- **Betrag und Jahreskosten**: `annual_cents` bei fest und gestuft = aktueller Betrag × 12 ÷ Intervall; variabel =
  Mittel der Zahlungen des letzten Jahres × 12 ÷ Intervall; unregelmäßig = Summe der letzten 365 Tage.
- **Status** gegenüber dem Datenhorizont des Kontos (letzter Tag, den die Daten erreichen): `ended` (überfällig um
  mehr als ein ganzes Intervall, jährlich 60 Tage), `overdue` (über die Toleranz, noch nicht beendet), `new` (erste
  Zahlung in den letzten 100 Tagen und später als Datenbeginn plus ein Intervall; eine Serie, die mit den Daten
  beginnt, ist nicht neu), sonst `active` (angezeigt als läuft, neu, überfällig, beendet). Liegt eine Serie nur auf
  geschlossenen Konten (`papierkram konto schliessen`, `docs/banking.md`) und fiele ihre nächste Zahlung nach dem
  Schließungstag, ist sie `ended` (eine unregelmäßige Serie solcher Konten ebenso); sie zählt nicht zu den laufenden Kosten.
- **Schlüssel**: `<Gegenparteischlüssel>|<Richtung>|<Intervall in Monaten>|<Unterscheider>`; der Unterscheider
  hängt nur an der ersten Zahlung, damit neue Zahlungen ihn nicht ändern: `m:<Mandat>`, `irr` (unregelmäßig) oder
  `a<Cent>` (Betrag der ersten Zahlung). Zwei Serien mit gleichem Schlüssel bekommen die Phase angehängt (`-dNN`
  monatlich, `-mNN` länger).
- **Sicherheit** (`confidence`, 0 bis 1) = Mengenfaktor × (0,4 + 0,6 × Mittel aus Belegungsgrad, Terminregelmäßigkeit
  und Betragsstabilität). Der Mengenfaktor steigt von 0,5 bei der Mindestzahl Zahlungen auf 1 bei „voller Sicherheit“:
  zwei Jahreszahlungen gleichen Betrags ergeben 0,5.

**Grenzen**: Eine Abrechnung alle vier Wochen ist kein Intervall und zerfällt in kurze monatliche Serien. Ein
Wechsel von Mandat oder IBAN spaltet einen Vertrag; `SeriesContinuation` erkennt eine Fortsetzung (gleiche Richtung
und Intervall, Betrag bis 20 % Abweichung, nahtlos anschließend) nur für die Auffälligkeiten „neu“, „beendet“ und
„ausgeblieben“. Variable (oder fast jede Zahlung neu gestufte) Beträge sind nur bei regelmäßigen Terminen ein
Beleg.

## Auffälligkeiten

Eine `Finding` hat einen stabilen Schlüssel `<Art>:<Gegenstand>`, einen deutschen Titel, die Belege in Worten, die
**Jahreswirkung** (Euro pro Jahr, einmalige Beträge einmal, nie negativ), die **Sicherheit** (0 bis 1), genau eine
Frage oder Aktion und die Belegbuchungen (neueste zuerst). **Rang = Jahreswirkung × Sicherheit**, absteigend, dann
nach Schlüssel. Zeiträume enden am Datenhorizont (nicht an „heute“); Fristen werden gegen heute geprüft. Eigene
Umbuchungen sind nie Gegenstand. Schwellen sind Klassenkonstanten der Detektoren.

| Art | Auslöser | Jahreswirkung | Sicherheit | Aktion |
|---|---|---|---|---|
| `abo` | laufende periodische Abbuchungsserie in einer Kategorie mit Rolle `abo` | Jahreskosten der Serie | der Serie | „Nutzt du X noch?“, nennt Frist der Akte |
| `versicherung_doppelt` | mindestens zwei laufende Serien gleicher `versicherungsart` bei verschiedenen Gegenparteien | kleinere Jahresprämie | 0,5 | beide dasselbe Risiko? sonst „gewollt“ |
| `preiserhoehung` | Preiserhöhung (Stufe nach oben) in den letzten 18 Monaten bei einer laufenden Serie einer Fixkostenkategorie; jährliche Energie ausgenommen (Abrechnung) | (neu − alt) × 12 ÷ Intervall | 0,9 | Frist der Akte, sonst Schreiben suchen / Sonderkündigung eintragen |
| `kuendigungsfrist` | aktive Akte, deren nächste reguläre Kündigungsfrist oder `[[termin]]` (`sonderkuendigung`, `frist`) in den nächsten 90 Tagen liegt | Jahresbeitrag (aus Serien, sonst aus der Akte) | 0,9 | „Behalten oder kündigen?“ |
| `bankgebuehr` | Summe der Rolle `bankgebuehr` in 12 Monaten, ab 10 € | Summe | 0,6 | so vereinbart? sonst prüfen |
| `sollzins` | Summe der Rolle `sollzins` in 12 Monaten | Summe | 0,9 | wann im Minus? Puffer? |
| `darlehen` | je Darlehenskonto Zinsen und Tilgung der letzten 12 Monate, Restschuld | Zinsen pro Jahr | 1,0 | fehlende Angaben erfragen (Zinsbindung, Sondertilgung) oder Akte nennen |
| `inkasso` | Rolle `inkasso` oder Zweck/Buchungstext mit „mahn“, „inkasso“, „rücklastschrift“ in 24 Monaten (Entgelte und Sollzinsen ausgenommen), je Gegenpartei | Summe der letzten 12 Monate | 0,8 | Forderung erledigt? |
| `bargeld` | Bargeldabhebungen der letzten 12 Monate | Summe | 0,2 | Wofür ging das Bargeld? |
| `einmalzahlung` | Abgang ab 1.000 € in 12 Monaten, in keiner Serie, keine Umbuchung | der Betrag | 0,4 bei Rolle `unklar`, `privat`, `haendler_unbekannt` (Frage „Wofür?“), sonst 0,1 | bekannt und einmalig? |
| `trend` | Ausgaben an eine Gegenpartei in 12 Monaten um mindestens 30 % und 300 € über den 12 Monaten davor (davor mindestens 100 €; braucht 24 Monate vollständige Giro-Daten); ohne Serien, Großzahlungen und Rollen mit eigener Auffälligkeit | der Anstieg | 0,5 | mehr gekauft oder teurer? |
| `doppelzahlung` | Paar in `double_payments` einer Abbuchungsserie in 24 Monaten, gleicher Betrag, höchstens zwei Paare je Serie | der doppelt gezahlte Betrag | 0,6 | Erstattung anfordern (Lastschrift 8 Wochen rückholbar) |
| `ausgeblieben` | Serie `overdue` (ohne Nachfolger); Abgang ist Information, Eingang fehlendes Einkommen | Jahresbetrag | 0,4 | Vertrag beendet? bzw. beim Zahler nachfragen |
| `neu` | periodische Abbuchungsserie mit Status `new`, nicht `abo`, keine Fortsetzung | Jahreskosten | der Serie | bewusst abgeschlossen? Akte anlegen |
| `beendet` | Serie `ended` in den letzten 6 Monaten, keine Fortsetzung | 0 | der Serie | gekündigt? |
| `geschaeftlich` | Rolle `geschaeft` in 12 Monaten (Ausgaben und Einnahmen genannt) | Ausgaben | 0,5 | gehört das zur Gärtnerei? |
| `unklar` | ein Eintrag für alle Buchungen ohne Kategorie der letzten 12 Monate (Anzahl, Umsatz, größte Gegenparteien) | 0 | 1,0 | `papierkram categorize --unclear` |

**Entscheidungen**: Gunnar antwortet mit `papierkram findings <Nr. oder Schlüssel> --decide gewollt|erledigt|falsch
[--note TEXT]` (`offen` nimmt die Antwort zurück). `gewollt` heißt: so beabsichtigt; `erledigt`: gekündigt oder
geklärt; `falsch`: die Erkennung irrt. Die Antwort steht in `finding_decision` (Schlüssel, Entscheidung, Notiz,
Zeitpunkt). Eine entschiedene Auffälligkeit bleibt sichtbar, steht aber hinter allen offenen (`--all` zeigt
sie). Eine Entscheidung gilt auch unter den Aliasschlüsseln der Gegenpartei (`Finding.alt_keys`); Preiserhöhungen
tragen ihr Monat im Schlüssel (`…@2026-03`), damit die nächste Erhöhung eine neue Auffälligkeit ist.

## Finanzlage

**Wirtschaftliche Sicht.** Umbuchungen zwischen eigenen Konten (Kategorie-Art `umbuchung`) sind weder Einnahme noch
Ausgabe. Die Darlehensrate (Abgang vom Girokonto an das Darlehenskonto, Rolle `darlehen_rate`) ist eine Umbuchung; die
Ausgabe sind die **Zinsen**, gebucht auf dem Darlehenskonto (`darlehen_zins`); **Tilgung = erhaltene Raten − Zinsen**
ist Vermögensaufbau und wird getrennt gezeigt. Wertpapierkäufe auf dem Verrechnungskonto (Rolle `sparen`) sind
Geldanlage, keine Ausgabe. Unklare Buchungen zählen nach Vorzeichen (Abgang Ausgabe, Eingang Einnahme); der Text der
Zahl sagt das. Erstattungen werden mit den Ausgaben verrechnet. Ausgaben gelten je Oberkategorie.

**Zeitraum** (`PositionPeriod`): die letzten bis zu 12 vollen Kalendermonate, die **jedes** Girokonto vollständig
abdeckt (mit 3 Tagen Toleranz an den Monatsrändern; abgebrochen wird an der ersten Lücke nach dem ersten
vollständigen Monat). Ein geschlossenes Girokonto muss nur bis zu seinem Schließungstag abgedeckt sein (danach kann
nichts fehlen); ebenso in der Monatsvollständigkeit des Kategorieberichts, und die Datenabdeckung nennt „geschlossen am“. Sind es weniger, nennt der Text warum und ab wann die Daten vollständig sind. Ohne vollständigen
Monat sind die Zahlen „nicht berechenbar“ mit Grund. Jede Zahl nennt Zeitraum und Konten und was fehlt (andere Konten
mit Lücken, Konten ohne bekannten Saldo, eigene Konten außerhalb der Daten).

| Zahl (`key`) | Formel | Hinweis im Text |
|---|---|---|
| Einnahmen pro Monat (`income`) | Summe der Einnahmen ÷ Monate; Teile: Gehalt und Regelmäßiges (Rolle `einkommen`), Privat, Geschäftlich, Kapitalerträge, Unklar | unklare Gutschriften sind als Einnahmen gezählt |
| Ausgaben pro Monat (`spending`) | Ausgaben (Kategorie-Art `ausgabe`, Erstattungen verrechnet, unklare Abgänge) ÷ Monate; enthält Darlehenszinsen; Teile: größter Posten, davon Hausbau & Sanierung (Rolle `hausbau`) und laufende Ausgaben ohne Hausbau (nur wenn es Hausbau-Ausgaben gibt), Zinsen, unklare Lastschriften | Wertpapierkäufe, Tilgung, eigene Umbuchungen nicht enthalten |
| Sparquote (`savings_rate`) | (Einnahmen − Ausgaben) ÷ Einnahmen; Teile: Tilgung, Wertpapierkäufe, Rest, bei Hausbau-Ausgaben die Quote ohne sie, (Einnahmen − (Ausgaben − Hausbau)) ÷ Einnahmen | Tilgung und Wertpapierkäufe zählen als gespart, der Rest sind Kontostände, Bargeld, eigene Konten außerhalb der Daten |
| Fixkostenquote (`fixed_cost_ratio`) | (Ausgaben der Kategorien mit `fix = true` ohne Darlehenszinsen + Darlehensraten) ÷ Einnahmen | die Zinsen stecken in der Rate |
| Liquiditätsreserve (`liquidity_runway`) | bekannte Salden der Giro-, Verrechnungs- und Sparkonten ÷ monatlicher Abfluss (Ausgaben + Tilgung + Rate ungeklärter Aufteilung), in Monaten | Saldo = letzter Auszugssaldo, mit späteren Buchungen fortgeschrieben; nennt Konten ohne Saldo; Depot nicht eingerechnet |
| Darlehensbelastung (`loan_burden`) | Rate ÷ Einnahmen; Teil: Restschuld je Darlehenskonto mit Datum | Rate = Abgänge an das Darlehenskonto |
| Depot (`depot`) | Kurswert des letzten Exports; Teil: größte Position, Anteile je Klasse | siehe unten |

Deckt kein Darlehenskonto einen Monat ab, ist die Aufteilung der Rate in diesem Monat unbekannt: sie steht getrennt
als „Darlehensrate (Aufteilung unbekannt)“, ihr Zinsanteil fehlt in den Ausgaben und die Sparquote ist dann zu hoch
(der Text sagt es). Eigene Umbuchungen auf Konten außerhalb der importierten Daten stehen im „Rest“. Neben den Zahlen
liefert die Finanzlage die Monate (Einnahmen, Ausgaben, Tilgung, Wertpapierkäufe), die Kategorien mit Summe, Monatsmittel
und Anteil, das Darlehen und das Depot.

**Darlehen** (`LoanSummary`) je Darlehenskonto und Jahr: Zinsen = Buchungen mit Rolle `darlehen_zins` auf dem Konto,
Tilgung = eingegangene Raten (und Sondertilgungen) minus Zinsen, Zinsanteil, Monate mit vollständigen Daten, Restschuld
mit Datum. Quelle sind die Buchungen des Darlehenskontos, nicht die Tabelle `loan_payment`; der Text nennt, für wie
viele Ratengutschriften die Bank Tilgung und Zins einzeln ausweist.

**Depot** (`DepotSummary`, aus `depot.repository`): jeweils der letzte Export je Depot; Kurswert, größte Position
und ihr Anteil, Anteile nach Klasse (Gattung laut Export: „ETFs“, „Einzelaktien“, sonst „Sonstige“). Der Text weist
darauf hin, dass „ETF“ nichts über die Streuung sagt (ein Branchen- oder Länder-ETF ist schmal).

**Versicherungen** (`InsuranceOverview`, `InsuranceChecklist`): Verträge sind die Abbuchungsserien der Rolle
`versicherung` (nicht beendet) plus aktive Akten des Bereichs `versicherung` ohne Serie; je Vertrag Art, Jahresbeitrag,
Intervall, zuletzt bezahlt, Akte und nächste Frist (regulär oder `[[termin]]`). Die Checkliste (Privathaftpflicht,
Berufsunfähigkeit, Hausrat, Wohngebäude, Risikoleben, Kfz, Rechtsschutz, Kranken-Zusatz, Unfall) sagt je Art
**erkannt** (eine Serie mit dieser `versicherungsart` oder eine aktive Akte, deren `art` mit dem Stamm der Art beginnt,
z. B. `kfz_haftpflicht`) oder **nicht erkannt**. Das ist eine Aussage über die Daten, keine Beratung: Policen, die von
einem anderen Konto oder vom Arbeitgeber bezahlt werden, sind nicht zu sehen; der Bericht sagt das.

## Verknüpfung mit den Akten

Der `ContractMatcher` ordnet Buchungen über die `[[zahlungsempfaenger]]` der Akten (`AkteRecord.payees`, Format in
`docs/akten.md`) einem Vertrag zu. Je Block entscheidet das **stärkste Merkmal, das beide Seiten haben**:
Gläubiger-ID (gleich = Treffer, verschieden = kein Treffer) vor IBAN vor Mandat vor Namensmuster (regulärer
Ausdruck, Groß/Klein egal, im Namen der Bank und im erkannten Namen). Ein Namenstreffer übersteuert damit keine
abweichende Gläubiger-ID oder IBAN (zwei Gesellschaften eines Konzerns teilen den Namensstamm). Nennt der Block ein
Mandat und trägt die Buchung eines, müssen sie gleich sein. Passen mehrere Akten, gewinnt das stärkere Merkmal, dann der
Aktenschlüssel. Ein ungültiges Namensmuster ist ein Fehler. Ein Namenstreffer allein (Buchung und ihre Gegenpartei
ohne Gläubiger-ID und IBAN) verknüpft nicht, wenn der Block eine Gläubiger-ID oder IBAN nennt und sein Muster auch auf
eine andere Gegenpartei mit ausschließlich abweichenden IDs passt: dann trennt der Name die beiden Empfänger nicht, und
keine Verknüpfung ist besser als eine falsche.

`ContractLinkStore` ist der einzige Code mit SQL auf `contract_transaction` (der Wahrheitstabelle der Verknüpfungen):

- Zeilen mit `linked_by = 'auto'` sind abgeleitet: fehlende werden angelegt, veraltete (nicht mehr passend) gelöscht.
- Eine **abgelehnte** automatische Zeile (`rejected = 1`, „gehört nicht dorthin“) wird nie neu angelegt, nie gelöscht
  und nie als Verknüpfung geliefert.
- Zeilen mit `linked_by = 'manual'` gehören Gunnar und bleiben unberührt; bei einer Buchung mit beiden Arten gilt die
  manuelle.

Lesende Aufrufer (Fehlliste) schreiben nichts: `AnalysisService.run(akten=…)` gleicht Buchungen ohne gespeicherte
Verknüpfung im Speicher ab.

**Fehlliste** (`UnlinkedPaymentProvider`, eingetragen in `analysis/missing_providers.py`, erscheint in
`papierkram akten missing`), zwei Arten:

| Eintrag | Bedingung | Priorität |
|---|---|---|
| „wiederkehrende Zahlung von X €/Jahr an Y ohne Akte“ | laufende periodische Abbuchungsserie, Jahreskosten ab 50 €, ohne Akte, mit Kategorie der Rollen `versicherung`, `energie`, `telekom`, `abo`, `darlehen_rate` oder mit `fix = true` (keine Umbuchung; Zinsen, die der Darlehensgeber selbst bucht, ausgenommen) | 60 bis 85, steigend mit den Jahreskosten (ab 1.000 € 85) |
| „keine Buchung passt zur Akte seit MM/JJJJ“ | aktive Akte mit `[[zahlungsempfaenger]]` und keiner verknüpften Buchung in den letzten 14 Monaten | 58 |

Der erste Eintrag schlägt `papierkram akten new <bereich>/<kurzname>` und eine Mailsuche vor, der zweite, die
Zahlungsempfänger in `akte.toml` mit einer Abbuchung zu vergleichen oder die Akte auf `beendet` zu setzen.

## Bericht und Kommandos

| Kommando | Optionen | Wirkung |
|---|---|---|
| `papierkram categorize` | `--explain ID`, `--set ID "Pfad"`, `--unset ID`, `--unclear [N]` (Standard 30), `--json` | Regeln anwenden und zusammenfassen (Anzahl per Regel, manuell, unklar nach Anzahl und Umsatz, größte unklare Gegenparteien, Regeln ohne Treffer); die Optionen schließen sich gegenseitig aus |
| `papierkram report` | `--json`, `--stichtag JJJJ-MM-TT`, `--kategorie NAME` | wie `findings` zuerst Akten-Index abgleichen, kategorisieren und verknüpfen; Bericht berechnen; HTML schreiben oder die Daten als JSON ausgeben; mit `--kategorie` den Kategoriebericht einer Oberkategorie (siehe Kategoriebericht) |
| `papierkram findings` | `[SCHLÜSSEL oder NR]`, `--json`, `--all`, `--decide gewollt/erledigt/falsch/offen`, `--note TEXT` | ohne Schlüssel die offenen Auffälligkeiten nach Rang, mit Schlüssel (auch Nummer oder eindeutiges Präfix) Detail und alle Belegbuchungen, `--decide` hält die Antwort fest |
| `papierkram recurring` | `--json`, `--all`, `--key SCHLÜSSEL oder NR` | laufende Serien, Abbuchungen zuerst (`--all` auch beendete); mit `--key` Buchungen, Preisstufen, Doppelzahlungen und ausgelassene Termine einer Serie |

Das HTML liegt als eine eigenständige Datei in `<Datenverzeichnis>/reports/finanzbericht_<JJJJ-MM-TT>.html`
(atomar geschrieben, der Pfad wird ausgegeben). Es steht **nicht in Git**, weil es Bankdaten enthält. `--stichtag`
setzt „heute“ für Fristen und Dateinamen. Der Bericht zeigt Zusammenfassung, Auffälligkeiten, wiederkehrende Zahlungen,
Versicherungen, Finanzlage und Datenabdeckung.

`--json` ist für Agenten: Es gibt es bei `categorize`, `report`, `findings` und `recurring`, und der Inhalt ist
dieselbe Datenstruktur wie im HTML. Oberste Ebene von `papierkram report --json`:

| Schlüssel | Inhalt |
|---|---|
| `title`, `generated_at`, `today` | Titel, Erzeugungszeitpunkt, Stichtag |
| `summary` | Anzahl Auffälligkeiten, Summe der Jahreswirkung der offenen, Zahl und Jahreskosten der laufenden Abbuchungsserien, Anteil unklar nach Anzahl und Umsatz |
| `findings` | je Auffälligkeit Schlüssel, Art, Titel, Details, Jahreswirkung, Sicherheit, Rang-Wert, Aktion, Gegenpartei, Akte, Entscheidung, bis zu 8 Belege |
| `recurring` | die periodischen Serien (laufende und im letzten Jahr beendete) mit Intervall, Beträgen, Status, Kategorie, Akte, Preisstufen |
| `insurance` | `annual_total_cents`, `contracts`, `checklist`, `note` |
| `position` | `period`, `figures` (Schlüssel, Bezeichnung, Wert, Zeitraum, Deckungstext, Teile), `months`, `categories`, `loan`, `depot` |
| `coverage` | je Konto Zeitraum, Vollständigkeit, Saldo, Lücken; `categorized` (Anzahlen und Anteile unklar); `notes` |

`papierkram findings --json` liefert eine Liste (mit `rank`, `booking_ids`, `alt_keys`, `note`; mit Schlüssel zusätzlich
`evidence`), `papierkram recurring --json` eine Liste von Serien.

### Kategoriebericht

`papierkram report --kategorie Lebensmittel` zeigt eine Oberkategorie aus `kategorien.toml` über den ganzen Datenzeitraum
(Name ohne Rücksicht auf Groß/Klein; ein unbekannter Name oder eine Unterkategorie ist ein Fehler, der die möglichen
Namen nennt; der Name wird vor dem Lauf geprüft). Das HTML liegt in
`<Datenverzeichnis>/reports/kategorie_<name>_<JJJJ-MM-TT>.html` (Name klein, Umlaute umschrieben, z. B.
`kategorie_haendler_unbekannt_…`), `--json` gibt die Daten aus. Code: `CategoryChoice` (Name), `CategorySpending`
(Summen je Monat und Teil), `MonthCompleteness`, `CategoryCounterparties`, `CategoryOutside`, `CategoryReportBuilder`;
Darstellung `CategoryHtmlReport` mit `CategoryChart`, `CategoryDetailSection`, `CategoryOutsideSection` und dem
gemeinsamen Seitenrahmen `HtmlPage`.

- **Beträge** sind Ausgaben abzüglich Erstattungen und Gutschriften in der Kategorie (ein Monat kann negativ sein); die
  Seite nennt Anzahl und Summe der Gutschriften. **Teile** sind die Unterkategorien in Dateireihenfolge, dazu „<Name>
  (ohne Unterkategorie)“ für Buchungen direkt auf der Oberkategorie; nur Teile mit Buchungen erscheinen.
- **Zeitraum und vollständige Monate** (`MonthCompleteness`): betrachtet werden die Konten, auf denen die Kategorie
  Buchungen hat (ohne solche: die Girokonten). Der Zeitraum reicht vom Monat des ersten bis zum Monat des letzten
  Datentags dieser Konten; jeder Monat steht in der Liste, auch ohne Ausgaben. Vollständig ist ein Monat, wenn jedes
  dieser Konten ihn abdeckt (`PositionPeriod.covers`) und seine Daten nicht in ihm beginnen oder enden; damit sind der
  erste und der laufende Monat unvollständig (blass im Diagramm, mit Grund). Unvollständige Monate zählen in den
  Summen, nicht in den Mittelwerten.
- **Inhalt**: Säulen je Monat nach Teil (inline SVG, Tooltip per eingebettetem Skript, Werte als Tabelle); je Jahr
  Summe, Monate (vollständig), Mittel pro vollständigem Monat und Veränderung dieses Mittels zum Vorjahr, je Teil
  Summe und Mittel; die letzten 12 vollständigen Monate gegen die 12 davor (je Teil, „nicht voll vergleichbar“, wenn
  einer der Monate unvollständig ist oder vor den Daten liegt); Gegenparteien (Summe, Anteil, Zahlungen, Mittel der
  Abbuchungen, erste und letzte Buchung) über den ganzen Zeitraum und die letzten 12 Monate, die 15 größten, der
  Rest in einer Zeile; die 15 größten Abbuchungen mit Id.
- **Nicht enthalten** (`CategoryOutside`): Töpfe, deren Zweck die Daten nicht zeigen, für dieselben Zeiträume (gesamt,
  je Jahr, letzte 12 Monate), ohne geschätzten Anteil: Rolle `haendler_unbekannt`, `bargeld`, `kreditkarte`, `unklar`
  (nur Abgänge) und die Kategorie `Konsum/Onlinehandel`. Ein Topf, der zur gewählten Kategorie gehört, entfällt.

Oberste Ebene von `papierkram report --kategorie NAME --json`: `title`, `kind` (`category`), `generated_at`, `today`,
`category` (`name`, `role`, `parts`), `summary` (Zeitraum, Monate, vollständige Monate, Summe, Abbuchungen,
Gutschriften, Mittel, unvollständige Monate mit Grund), `accounts`, `months` (je Monat `complete`, `reason`,
`total_cents`, `parts`, `bookings`), `years`, `comparison` (`recent`, `before`, `rows`, `comparable`),
`counterparties` (`all`, `recent`), `largest`, `outside` (`periods`, `category`, `rows`).

## Tabellen

Migration `0300_analysis_categories.sql` (eingespielt, unveränderlich; weitere Änderungen kommen in `0301_…`):

- **`category`** (aus `0001`) bekommt die Spalten der Taxonomie: `path` (Identität, z. B. `Versicherung/Kfz`, unique
  wo gesetzt), `role`, `fixed` (0/1), `insurance_kind`.
- **`category_rule`** wird neu aufgebaut (SQLite kann ein `CHECK` nicht ändern), damit auch strukturelle Bedingungen
  allein eine Regel ergeben: neue Spalten `account_kind`, `own_account_kind`, `via_pattern`; `name` ist jetzt eindeutig
  (ein Duplikat einer älteren Regel behält seine Zeilen und bekommt ` (#<id>)` angehängt); Index auf
  `(active, priority)`; `priority` ist die Position in `regeln.toml`.
- **`finding_decision`** ist neu: `finding_key` (Primärschlüssel), `decision` (`gewollt`, `erledigt`, `falsch`),
  `note`, `decided_at`.

| Tabelle | Index oder Wahrheit |
|---|---|
| `category`, `category_rule` | Index von `regeln/kategorien.toml` und `regeln/regeln.toml` (bei jedem Lauf abgeglichen) |
| `transaction_category`, `assigned_by = 'rule'` | abgeleitet |
| `transaction_category`, `assigned_by = 'manual'` | Wahrheit |
| `contract_transaction`, `linked_by = 'auto'` | abgeleitet (Kerntabelle; SQL nur in `ContractLinkStore`) |
| `contract_transaction`, `linked_by = 'manual'` und `rejected` | Wahrheit |
| `finding_decision` | Wahrheit |

Gegenparteien, Serien, Auffälligkeiten, Finanzlage und Bericht haben keine Tabelle.

## Einsatz eines Sprachmodells

Nichts im Modul braucht einen Schlüssel oder einen Netzaufruf; Kategorisierung, Serien und Auffälligkeiten sind
deterministisch und erklärbar. Die Abwägung, ob ein Sprachmodell einen Teil davon übernehmen soll:

- **Regeln plus ein Agent, der den unklaren Rest durcharbeitet, genügen.** Der Rest nach den Regeln ist klein (in der
  letzten Messung wenige Prozent der Buchungen und des Umsatzes). Der Agent arbeitet `papierkram categorize --unclear` mit
  `--explain` ab, schlägt Regeln vor und Gunnar bestätigt. Jede Antwort wird dabei zur Regel in `regeln.toml` und gilt
  damit für alle späteren Buchungen, ohne dass ein weiterer Aufruf nötig ist. Das ist im Alltag günstiger und besser
  nachvollziehbar als eine Klassifizierung je Buchung.
- **Eine Stapelklassifizierung über die Claude-API lohnt sich nur beim ersten Durchgang eines neuen Kontos**, wenn
  Hunderte unbekannter Empfänger auf einmal anfallen und der interaktive Weg zu langsam wäre. Danach bleibt der Rest
  wieder klein.
- **Bedingungen, falls das je ergänzt wird:** nur normalisierte Empfängernamen senden, keine Beträge, IBANs oder
  Verwendungszwecke; Antworten nicht direkt als Kategorie schreiben, sondern als **vorgeschlagene Regeln** in
  `regeln/regeln.toml` ablegen, die Gunnar prüft und committet; der Schlüssel kommt aus der Konfiguration (nicht
  aus dem Repo); der Aufruf ist ein eigener, ausdrücklicher Befehl und läuft nie als Teil von `categorize`, `report`
  oder `findings`.

## Abweichungen und offene Punkte

**Abweichungen**

- `analysis/ledger.py` liest `bank_transaction` und `loan_payment` direkt per SQL, weil `banking` keine Lese-API
  dafür anbietet. Alles andere läuft über die Klassen der anderen Module (`StatusService`, `BankingRepository`,
  `ContractRepository`, `DeadlineCalculator`, `DepotRepository`). Besser wäre eine Lese-API in `banking`.
- Die Wahrheitstabelle `contract_transaction` (Kern) wird von genau einer Klasse des Moduls beschrieben
  (`ContractLinkStore`).
- Der Kategoriebericht findet Onlinehandel über den Pfad `Konsum/Onlinehandel` statt über eine Rolle, weil die
  Taxonomie dafür keine Rolle hat; benennt Gunnar die Kategorie um, steht der Topf als „keine Kategorie“ da. Sauberer
  wäre eine Rolle `onlinehandel` (neue Rolle in `Category.ROLES` und `kategorien.toml`).
- `docs/data_model.md` muss die Objekte aus `0300` beschreiben (Spalten von `category`, die neue `category_rule`,
  `finding_decision`); das ist noch nicht geschehen.

**Bekannte Schwächen**

- 4-Wochen-Abrechnung ist kein Intervall (siehe Wiederkehrende Zahlungen).
- Gegenparteien von Buchungen aus PDF-Kontoauszügen ohne Namen und IBAN sind nur `bank:<Buchungstext>`; Serien und
  Auffälligkeiten pro Gegenpartei sind dort unscharf (siehe Gegenpartei).
- Ein neues Mandat oder eine neue IBAN spaltet einen Vertrag in zwei Serien; `neu`, `beendet`, `ausgeblieben` fangen
  das ab, die Preisgeschichte bleibt getrennt.
- „Hausbau & Sanierung“ (Rolle `hausbau`) zählt als Ausgabe und drückt die Sparquote, auch wenn das Vorhaben über
  das Darlehen finanziert ist und Vermögen schafft; Ausgaben und Sparquote weisen den Anteil und die Quote ohne ihn
  als Teile aus, der Wert selbst bleibt gleich den Monatszahlen.
- Der Saldo für die Liquiditätsreserve ist der letzte Auszugssaldo, mit den späteren Buchungen fortgeschrieben; eigene
  Konten außerhalb der Daten, Bargeld und Depot fehlen in der Reserve.
- Die Analyse sieht nur die importierten Konten: Zahlungen von anderen Konten, Karten oder bar fehlen (der Bericht
  sagt das in der Abdeckung).
- Die Rolle `kreditkarte` wird in den Auffälligkeiten ausgeschlossen, in der Finanzlage nicht; würden die Einzelumsätze
  der Karte importiert, zählten sie dort doppelt.
