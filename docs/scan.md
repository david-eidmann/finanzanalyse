# Scan-Stapel (`papierkram scan …`)

Wie rohe Scanner-Einzüge aus dem schnellen Eingang `inbox/` zu einzelnen Dokumenten im Archiv (`docs/archiv.md`)
werden. Code: `src/papierkram/documents/scan/` (Unterpaket von `documents`: `local/`, `ai/`, `grouping/`, `filing/`,
`review/`), Kommandos in `documents/commands/scan_*_command.py`, Tests `tests/documents/scan/`.

## Wofür

Gunnar legt einen Papierstapel in den Einzug des Scanners und scannt, ohne vorher zu sortieren. Zwischen den Haufen
liegen von Hand beschriftete **Trennzettel** (schmales Format, ein Kürzel und ein Text, z. B. „V1 Vogler Ordner“).
Heraus kommen „nur Maschinenläufe“: Dateien `Scan<Datum>_<Zeit>.pdf`, jede Seite ein Bild ohne Textebene, und

- die Seiten sind durcheinander oder falsch herum (der ganze Stapel kann auf dem Kopf stehen),
- der Scanner lässt leere Rückseiten selbst weg: ungerade Seitenzahlen sind normal, „Seite 2k-1 und 2k sind ein Blatt“
  gilt **nicht** (Blattpaare sind nur ein schwacher Hinweis),
- es gibt leere Rückseiten, Durchscheinendes und das Sichtschutzmuster von Briefumschlägen,
- ein Dokument kann über zwei Dateien laufen, ein Trennzettel steht allein in seiner Datei.

Die Scan-Stapel-Pipeline macht daraus einzelne Dokumente (Seiten in Lesereihenfolge, aufrecht, ohne Leerseiten und Trennzettel),
legt sie über den **vorhandenen** Eingang ins Archiv und hängt jedem Dokument den **Bereich** an, also den Trennzettel des
Haufens (Kürzel und Text). Es gibt kein zweites Archiv: Das Ergebnis ist ein gewöhnliches Archivdokument mit Begleitdatei.

## Die Garantie: jede Seite hat genau einen Verbleib

Jede gescannte Seite steht nach einem Lauf in genau einem dieser Zustände (`scan stand` zählt sie, die Prüfseite zeigt sie):

| Status | Bedeutung |
|---|---|
| `dokument` | Seite n von Dokument `D12` (Lesereihenfolge, mit der Drehung, die sie aufrecht macht) |
| `leer` | leer (auch Durchscheinendes); wird nicht abgelegt |
| `sichtschutz` | Sichtschutzmuster eines Umschlags; wird nicht abgelegt |
| `trenner` | Trennzettel (oder seine zweite Seite); trägt das Kürzel des Haufens davor |
| `dublette` | dieselbe Seite nochmal (z. B. Kopie mit Stempel); nennt das Original |
| `unklar` | niemand kann sie sicher einordnen: für Gunnar auf der Prüfseite, **nie** stillschweigend verworfen |
| `entfernt` | Seite n von Dokument `D12`, das Gunnar selbst aus dem Archiv genommen hat (`dokumente entfernen`); kein Fehler |

**Von Gunnar entfernte Dokumente.** Nimmt Gunnar ein abgelegtes Scan-Dokument mit `papierkram dokumente entfernen` aus dem
Archiv, stehen seine Seiten danach als `entfernt` in der Bilanz: Sie zählen nicht unter „Dokumente“ und nicht als „abgelegt“,
nicht als „fehlt im Archiv“, nicht als Problem und ergeben keinen Fehler-Exitcode; die Summenzeile endet mit „+ r von Gunnar
entfernt“, `scan lauf` und `scan stand` nennen die Zahl und (JSON `von_gunnar_entfernt`) den Grund aus dem Vermerk, die Prüfseite
zeigt sie im eigenen Abschnitt „Von Gunnar entfernt“ mit Grund und dem Befehl zurück. Gespeichert wird dafür nichts: Bei jedem
Lauf vergleicht das Programm die Ablage im Plan (`sha256`) mit dem Vermerk des Archivs (`entfernt.toml`, über dessen Klasse
gelesen, `scan/grouping/removed_documents.py`). Ein solches Dokument bekommt nie einen Aufruf, wird nicht wieder abgelegt und
nicht neu gruppiert. **Zurück:** `papierkram dokumente entfernen --wiederzulassen <id>`; der nächste `scan lauf` legt es aus
Seitenspeicher und Kopf-Zwischenspeicher wieder ab, ohne Aufruf („wieder zugelassen“ in der Ablage).

Regeln dahinter: Eine Seite, die irgendeine Stufe als Inhalt gesehen hat, ist nie `leer` (der Fall „billiges Modell zweifelt,
Lesung und Prüflesung sagen leer“ zählt als leer). Inhalt ohne Dokument und ungelesener Inhalt werden `unklar`. Von Lesung und Prüflesung gilt die, die Inhalt oder einen Trennzettel sieht, wenn die andere das nicht tut (Inhalt gegen leer: Inhalt); `unklar` wird eine Seite, wenn die geltende Lesung leer (oder Sichtschutz) sagt und die andere nicht, etwa `unklar` (`scan/ai/page_verdict.py`), und wenn die einzige Lesung leer sagt, die billige Prüfung aber Inhalt sah.
Das Programm prüft die Bilanz (keine Seite in zwei Dokumenten, keine unbekannte Seite, keine fehlende); eine Verletzung steht
unter „Probleme“ in `scan stand`. Fehlende Seiten eines Dokuments (z. B. Seite 3 von 4 fehlt) stehen im `scan_hinweis` des Dokuments.
Seitenverweise für Gunnar und die Befehle: `<Stapel-Nr>.<Seite>` (z. B. `12.3`), Dokumente `D<Nr>` (Nummern werden nie wiederverwendet).

## Die Stufen

`papierkram scan lauf` führt sie der Reihe nach aus; jede ist einzeln fortsetzbar und ändert nichts, was schon da ist.

| Stufe | Was sie tut | Kosten, Modell |
|---|---|---|
| `aufnehmen` | jeden Stapel byte-genau nach `daten/scan/roh/` kopieren, neu hashen, erst dann aus dem Eingang entfernen; je Seite Hash, lokale Befunde (Klasse, Drehung, Fingerabdruck), Seitenakte schreiben | keine API |
| `lesen` | (1) **prüfen**: nur Seiten, die lokal „vielleicht leer“ oder Sichtschutz sind: leer, sichtschutz, inhalt oder unklar; (2) **lesen**: je Seite ein Aufruf mit dem Seitenbild (Art, Drehung, Dokumentart, Absender, Datum, Titel, Referenzen, Seite x von y, Anfang und Ende, Kürzel und Text beim Trennzettel, Abschrift); (3) **prüflesen**: eine zweite, frische und anders gefragte Lesung zweifelhafter Seiten (unklare Art, schlechte Lesbarkeit, Handschrift, Trennzettel, Widerspruch zur billigen Prüfung); sie ersetzt die erste nie, sondern steht daneben; (4) nur mit `--gruendlich` **drittlesen**: lesen Lesung und Prüflesung Zahlen verschieden, entscheidet eine Drittlesung jede strittige Stelle am Bild (siehe unten) | prüfen billig (`claude-haiku-5-5`), lesen `claude-opus-5-5` (Aufwand mittel, mit `--gruendlich` hoch), prüflesen `claude-opus-5-5` (Aufwand `xhigh`), drittlesen `claude-opus-5-5` (Aufwand `max`) |
| `ordnen` | nur Text, pseudonymisiert (wie jeder Textaufruf, `docs/archiv.md` „Pseudonymisierte Textaufrufe“; die Klärung mit Bildern nicht): über die gesamte Seitenfolge (Stapel in Scanreihenfolge, Fenster von 40 Seiten mit 6 Seiten Überlappung, auch über Dateigrenzen) entscheiden: Dokumente, Reihenfolge, fehlende Seiten, Dubletten, unklare Seiten. Zweifelsfälle (nicht eingeordnete Seiten, unsichere Dokumente, fehlende Seiten mit fernen Partnern im Stapel, typisch 0 bis 2 je Stapel): ein zweiter, frisch gefragter Aufruf **mit den Seitenbildern** | `claude-opus-5-5`, Aufwand hoch |
| `kopf` | je Dokument der vorhandene Kopf-Aufruf des Archivs (Titel, Absender, Datum, Zusammenfassung, Schlagwörter, Betrag, Frist, Handlungsbedarf, Referenzen) auf der zusammengesetzten Abschrift | ein kurzer Text-Aufruf je Dokument (rund 0,03 USD); Modell: `--modell`, sonst mit `--gruendlich` `claude-opus-5-5`, sonst `[dokumente] modell`; der Zwischenspeicher-Schlüssel enthält Seitenfolge, Abschrift, Prompt-Version und Modell |
| `ablegen` | je Dokument ein PDF aus den Rohstapeln (Original-JPEGs, Drehung gesetzt, Lesereihenfolge, Leer-, Sichtschutz- und Trennseiten weggelassen), über den vorhandenen Eingang mit fertiger Abschrift (kein Aufruf); alle Tore des Eingangs gelten (schon im Archiv, früher entfernt, Zwilling, Liste „nicht aufgenommen“) | keine API |
| `bereich` | Bereich je Dokument aus dem Trennzettel (siehe unten); offene Dokumente später nachtragen | keine API |
| `pruefseite` | `daten/scan/pruefung.html` schreiben | keine API |

Alle Stufen sind gebaut. Ein Lauf hält an, wenn eine Stufe scheitert, und nennt den Grund; `--bis seiten` hört nach `lesen` auf,
`--bis gruppen` nach `kopf`.

**Bankregel vor dem Kopf-Aufruf.** Bevor der Kopf eines Dokuments gesendet wird, prüft die Bankregel des Eingangs die Abschrift, die gesendet
würde. Sieht das Dokument wie ein Kontoauszug aus, gibt es **keinen** Kopf-Aufruf: es wird mit einem lokal gebauten Kopf und einem
Vermerk abgelegt. Die Seitenbilder wurden da aber schon gelesen: Bei einem Scan ohne Textebene ist vorher nichts über den Inhalt
bekannt, Vertrauliches gehört deshalb nach `inbox/lokal/` (siehe „Was nie an die API geht“).

**Private Namen vor dem Kopf-Aufruf.** Nennt die Abschrift jemanden aus `[privat]` (`nur_lokal`, `familienname`), gibt es bei
ausgeschaltetem Schalter `[pseudonym] familiengespraeche_zur_api` **keinen** Kopf-Aufruf: lokal gebauter Kopf (Titel, Absender,
Datum aus der Gruppierung, keine Zusammenfassung, keine Frist) und der Vermerk „nennt einen Namen der privaten Namensliste: Kopf
ohne API erstellt“. Die Namensliste wird dabei **vor** der Bankregel geprüft: trifft sie, gilt der Grund „privat“ und die Bankregel prüft dieses Dokument in diesem Lauf nicht mehr (`scan/filing/header_stage.py`). Mit **eingeschaltetem** Schalter (Gunnar 2026-12-02) sperrt ein Treffer nicht mehr: das Dokument bekommt den
normalen Kopf-Aufruf, der wie jeder reine Textaufruf **pseudonymisiert** hinausgeht (Begriffe aus `[pseudonym]` und `[privat]`
als Platzhalter, `docs/archiv.md` „Pseudonymisierte Textaufrufe“); die Bankregel prüft weiter davor. **Nachholen:** ein schon
abgelegtes Dokument, dessen Kopf wegen der Namensliste lokal gebaut wurde, bekommt beim nächsten `scan lauf` genau diesen
Kopf-Aufruf; danach schreibt `ablegen` den Kopf des abgelegten Dokuments **an Ort und Stelle** neu (gleiche PDF, gleiche id, kein
zweites Dokument, keine neue Lesung oder Gruppierung): Felder mit dem Fingerabdruck aus `[transkription.stand]` werden ersetzt,
von Hand geänderte bleiben (wie bei `dokumente transkribieren`), der Vermerk zur Namensliste fällt aus `scan_hinweis` weg, die
Begleitdatei bekommt die Zeile `# Pseudonymisiert: …`. Ein wegen der Bankregel lokal gebauter Kopf bleibt. `scan lauf --dry-run`
nennt die Zahl und die Kosten („Köpfe nachholen“, JSON `vorschau_daten.koepfe_nachholen`/`koepfe_nachholen_usd`); der Lauf zählt
„davon statt lokalem Kopf“ (kopf) und „Kopf ersetzt“ (ablegen). Der Kopf-Zwischenspeicher bekommt dafür zwei optionale
Schlüssel (`pseudonymisiert`, `statt_privat`); ältere Einträge bleiben gültig.

**Ordnen pseudonymisiert.** Jeder Textaufruf des Ordnens (jedes Fenster, eine Klärung ohne Bild) geht wie jeder Textaufruf
pseudonymisiert hinaus (Begriffe aus `[pseudonym]`/`[privat]` und die Muster als Platzhalter `[ART-n]`, je Aufruf nummeriert; der
Systemtext nur mit den Begriffen der Liste maskiert, der Platzhalter-Hinweis vor dem Fenstertext; `scan/grouping/grouping_call.py`).
Die Antwort wird **vor** dem Zwischenspeichern in `daten/scan/fenster/` und vor dem Schreiben des Plans zurückübersetzt: Speicher
und Plan halten echten Text. Der Schlüssel ist der Hash der **unmaskierten** Eingabe: alle bezahlten Einträge bleiben gültig, ein
Lauf über einen unveränderten Stapel zahlt nichts. Neuer optionaler Schlüssel `pseudonymisiert` im Eintrag: `ersetzungen`,
`nicht_gesendet` (Arten geschützter Begriffe, die die Antwort nannte, obwohl sie nie gesendet wurden: Hinweis „Antwort nennt einen
geschützten Begriff (Art …)“, die Antwort bleibt) und `unbekannt` (Platzhalter, die der Aufruf nie sandte: die Antwort ist wie jede
unbrauchbare Gruppierungsantwort unbrauchbar, bezahlt, in `kosten.jsonl`, zwischengespeichert, ihre Seiten bleiben der lokale
Vorschlag mit Sicherheit `niedrig`, ein neuer Lauf scheitert gleich, ohne zu zahlen). Ist die Tabelle `[pseudonym]`/`[privat]`
kaputt, scheitert die Stufe **vor** dem Senden (fail closed), der Plan wird nicht neu geschrieben; ein Lauf mit lauter
zwischengespeicherten Fenstern merkt nichts davon. Berichtszeile „Pseudonymisiert: N Textaufruf(e) mit zusammen M Ersetzung(en)“
(JSON Stufe `ordnen`: `pseudonymisiert` {`aufrufe`, `ersetzungen`}, `hinweise`). Die **Klärung mit Bildern** (`ordnen_klaeren`) ist
ein Bildaufruf und bleibt unmaskiert, auch die Abschriften darin: Maskieren neben den Bildern derselben Seiten schützt nichts, und
jedes Seitenbild ging schon in „lesen“ an die API. **Grenzen:** eine auf zwei Seiten verschieden geschriebene Kennung bekommt zwei
Platzhalter, eine nur mit Bezeichner maskierte kurze Nummer ist auf einer Seite Platzhalter und auf der anderen lesbar, OCR-Fehllesungen
und durch Silbentrennung zerrissene Namen werden nicht maskiert. Echter A/B-Vergleich (4 Fenster, 160 Seiten, 1,72 USD): 2 Fenster
gleich, in 2 fasste der maskierte Aufruf Dokumente zusammen, die der unmaskierte getrennt hatte (3 zu 1, 2 zu 1; die getrennten waren
„mittel“); Reihenfolge, fehlende Seiten, Dubletten und Unplatziertes sonst gleich.

**Abgelegtes Dokument, dessen Abschrift sich geändert hat** (z. B. eine Drittlesung hat eine Zahl entschieden): `kopf`
erkennt es daran, dass der Kopf aus einer anderen Abschrift gemacht wurde (`abschrift_sha256` des Zwischenspeichers ≠
Abschrift jetzt), prüft Bankregel und Namensliste wie immer und macht **einen** neuen Kopf-Aufruf (Eintrag mit
`abgelegt_erneuern`); `ablegen` schreibt dann Abschrift **und** Kopf der Begleitdatei an Ort und Stelle neu (gleiche PDF,
gleiche id; von Hand Geändertes bleibt nach `[transkription.stand]`, die Teile des `scan_hinweis`, die das Programm schreibt,
werden neu gebildet, andere bleiben) und nimmt die Marke weg - der nächste Lauf tut nichts. Gezählt als „abgelegt,
Abschrift geändert“ (kopf) und „Abschrift und Kopf erneuert“ (ablegen); die Vorschau nennt „Köpfe erneuern“ (nur für schon
gemachte Drittlesungen). Eine per Drittlesung geklärte Seite gilt nicht mehr als „Lesung unsicher“, der Hinweis sagt
„per Drittlesung geklärt: Seite …“. Ein von Gunnar entferntes Dokument bekommt nie einen Aufruf.

**Dubletten abgelegter Seiten bleiben Dubletten.** Eine Seite, die das Ordnen als Dublette einer Seite erkannt hat, deren
Dokument inzwischen abgelegt (oder von Hand entschieden) ist, wird nicht noch einmal angeboten: sie behält ihre Entscheidung
(im Fenster nur als Markierung). Vorher wurde sie neu gefragt, das Modell sah das Original nur noch als Markierung und machte
aus ihr ein eigenes Dokument (so erklärt sich der Lauf vom 2026-12-02, in dem 24 Dublettenseiten zu 19 neuen Dokumenten
wurden).

**Unklar bleibt unklar, bis etwas Neues kommt.** Ein Lauf, der nichts Neues bringt, bezahlt kein Ordnen und keine Klärung.
Das Ordnen merkt sich zu jeder Seite, die es `unklar` (oder Dublette) gelassen hat, die Grundlage seines Urteils (`grundlage`
im Seiten-Eintrag von `stapel.json`: Hash der Seite, wie das Modell sie sah, und der Modelle samt Aufwand). Sind in einem
Stapelteil (zwischen zwei Trennzetteln) alle noch anzubietenden Seiten solche Urteile mit unveränderter Grundlage, wird der
Teil nicht gefragt, die Urteile bleiben (Lauf-Bericht: „… nicht neu gefragt“). Neu gefragt wird erst, wenn im selben Teil
etwas Neues liegt: eine neu gescannte Seite, eine Seite, die von Hand aus einem Dokument genommen oder auf `--inhalt` gesetzt
wurde, eine geänderte Lesung oder ein anderes Ordnungs-/Klärmodell; dann wird der ganze Teil wie gewohnt in Fenstern gefragt
(unveränderte Fenster aus dem Zwischenspeicher). Gunnars Hebel für eine einzelne unklare Seite ist `scan seite … --nach/--neu`.
Nicht neu gefragt wird wegen abgelegter oder von Hand verbundener/getrennter Dokumente: sie ändern im Fenster nur
Markierungszeilen („gehört schon zu D12 (abgelegt)“), keine Seite, die das Modell einordnen könnte. Gemessen am Lauf vom
2026-12-02: `scan verbinden` hatte eine Seite von D426 zu D228 geholt; genau diese eine Markierungszeile änderte den
Zwischenspeicher-Schlüssel des Fensters 53.9..65.1 (zwei unklare Seiten) und seiner Klärung, beide wurden neu bezahlt
(0,08 USD). Ebenso fragte der Lauf nach dem Ablegen die unklaren Seiten erneut, weil ihre Nachbarn nun Markierungen waren.
Seiten-Einträge ohne `grundlage` (ältere Pläne) werden einmal wie bisher gefragt (unveränderte Fenster kosten nichts) und
bekommen sie dabei.

**Modelle und Einstellungen** (`[scan]` in `settings.toml`, alles optional, nur Gunnar ändert sie; ein unbekannter Schlüssel
oder falscher Typ ist ein Fehler mit dem Schlüsselnamen):

| Schlüssel | Standard | Wirkung |
|---|---|---|
| `muster` | `["Scan*.pdf"]` | Dateinamen der Scanner-Einzüge (ohne Groß-/Kleinschreibung) |
| `trenner` | `"danach"` | der Trennzettel steht **nach** seinem Haufen (`"danach"`) oder davor (`"davor"`) |
| `pruef_modell` | `claude-haiku-5-5` | billige Prüfung wahrscheinlich leerer Seiten |
| `lese_modell` | `claude-opus-5-5` | Leser, ein Aufruf je Seite |
| `ordnungs_modell` | `claude-opus-5-5` | Gruppierung (nur Text) |
| `klaer_modell` | `claude-opus-5-5` | zweite Lesung und unklare Fälle (mit Bildern); ein frischer Aufruf mit eigener Fragestellung, keine Kopie der ersten |
| `kante` | `2200` | lange Kante des gesendeten Bildes in Pixeln (500 bis 8000) |

Gunnars Entscheidung: In der ganzen Pipeline ist `claude-opus-5-5` das stärkste Modell. Widersprechen sich Lesung und Prüflesung
einer Seite (Art, Kürzel eines Trennzettels, Drehung, Zahlen in der Abschrift), entsteht ein **Zweifel**: Er steht mit dem Grund auf
der Prüfseite und im `scan_hinweis` des Dokuments. Eine Inhaltsseite bleibt in ihrem Dokument (auch wenn die Prüflesung „leer“ sagt),
und eine Seite fällt nie heraus; sieht eine Lesung Inhalt und die andere leer, gilt die Inhaltslesung. `unklar` wird die Seite, wenn die geltende Lesung leer sagt und die andere nicht leer (etwa `unklar`).

**Gründlich-Modus** (`--gruendlich`): Jede Seite, die nicht lokal sicher leer ist, wird auch vom Lesemodell gelesen (zweite
Meinung zur billigen Prüfung); sieht irgendeine Lesung Inhalt, ist die Seite nie leer. Der Aufwand des Lesers
ist dann hoch statt mittel. Für große, wichtige Stapel; kostet nach der Schätzung für den ersten Stapel rund 15 % mehr.

**Drittlesung** (Stichentscheid, nur mit `--gruendlich`, Gunnars Entscheidung vom 2.12.2026): Lesen Lesung und Prüflesung
einer Inhaltsseite Zahlen verschieden (eine Ziffer mehr oder weniger, „30.11.199“ gegen „30.11.1993“, eine Kennung mit oder ohne
Vorsatz; im echten Lauf 43 von 180 prüfgelesenen Seiten), bekommt die Seite einen dritten Aufruf: `claude-opus-5-5` mit Aufwand
`max`, die aufrecht gedrehte Seite in zwei überlappenden Hälften (obere 55 %, untere 55 %) mit 3000 px langer Kante gerendert
(eine ganze A4-Seite ist bei 2200 px schon an der Grenze dessen, was die API ohne Verkleinern nimmt; die Hälften zeigen die
Schrift rund 1,36-mal größer; Ausschnitte um die Zahlen gehen nicht, weil keine Lesung die Stelle auf der Seite kennt), dazu die
strittigen Stellen mit beiden Werten und der Zeile, in der sie stehen – neutral als A und B, ohne zu sagen, welche die erste Lesung
ist. Das Modell liest jede Stelle vom Bild ab: den Wert, „keine Zahl da“ oder „unleserlich“. Das Programm vergleicht den Wert
mit beiden Lesungen (Ziffern): gleich einer Lesung → deren Schreibweise, sonst gilt der dritte Wert. Die Drittlesung steht in der
Seitenakte unter `drittlesungen` (neben den Lesungen, keine ersetzt); sie gilt nur für genau die zwei Abschriften, für die sie
gemacht wurde, und wird nie zweimal bezahlt. Die **Abschrift der Seite** ist dann die der Lesung mit den entschiedenen Werten (fehlt
der Lesung eine Zahl, die nur die Prüflesung hat, die der Prüflesung). Sind alle Stellen entschieden, verliert die Seite den
Zweifel „Zahlen weichen ab“ und auf der Prüfseite „Lesung unsicher“ (auch wegen mittlerer Lesbarkeit) und trägt „per Drittlesung
geklärt“; unleserliche Stellen bleiben als „Drittlesung offen: Lesung '…', Prüflesung '…'“ markiert. Das Ordnen sieht weiter die
Abschrift ohne Drittlesung (sein Zwischenspeicher bleibt gültig, kein neues Ordnen); der Kopf-Zwischenspeicher hängt an der Abschrift,
darum bekommt genau ein noch nicht abgelegtes Dokument mit einer geänderten Seite beim nächsten Lauf einen neuen Kopf-Aufruf und wird
abgelegt. Ein schon abgelegtes Dokument mit einer so geänderten Seite wird ebenso behandelt: Prüfungen davor, ein neuer Kopf-Aufruf (oder der lokale Kopf), dann werden Abschrift und Kopf seiner Begleitdatei an Ort und Stelle erneuert (siehe oben). Kosten: geschätzt rund 0,2 USD je Seite (noch nicht
gemessen); Stufe `drittlesen` in `kosten.jsonl`, in `--dry-run` und `scan stand` gezählt.

## Was wo liegt (`daten/scan/`)

```
daten/scan/roh/<name>.pdf          der Rohstapel, byte-identisch (anderer Inhalt gleichen Namens: <stem>_<sha8>.pdf)
daten/scan/roh/<name>.json         Stapelakte: Nr (= Scanreihenfolge), SHA-256, Zeiten, gesperrt, Seitenhashes
daten/scan/seiten/<hh>/<hash>.json Seitenakte: lokale Befunde, Prüfung, alle Lesungen, Drittlesungen (Seitenspeicher, „Cache“)
daten/scan/stapel.json             der Plan: Dokumente, Trennzettel, Verbleib je Seite, Handentscheidungen
daten/scan/fenster/<key>.json      zwischengespeicherte Antworten der Gruppierung (Schlüssel = Hash der unmaskierten Eingabe)
daten/scan/koepfe/<key>.json       zwischengespeicherte Kopf-Aufrufe (Schlüssel = Hash aus Seitenfolge, Abschrift, Prompt-Version, Modell)
daten/scan/kosten.jsonl            Kostenbuch: eine Zeile je bezahltem Aufruf (Stufe, Modell, Tokens, USD, Schlüssel, Zeit; bei `--batch` Kennzeichen `batch`, `batch_id`, `anfrage`; geschrieben beim Abholen)
daten/scan/batch.json              Batch-Buch: offene Batches (laufende Nr. „B3“, zufällige Marke für die `custom_id`s, Stufe, Anfragen mit Gegenstand, Zähler), nur Hashes und Namen, keine Inhalte; nie von Hand ändern
daten/scan/batch/<key>.json        Batch-Eingang: je abgeholter Antwort eine Datei, bis die Stufe sie gespeichert hat; nie von Hand ändern
daten/scan/ablage/                 Zwischenablage zusammengesetzter PDFs, nur während des Laufs
daten/scan/vorschau/<hh>/...jpg     Vorschaubilder der Prüfseite (Cache, jederzeit neu erzeugbar)
daten/scan/pruefung.html           die Prüfseite
daten/scan/anmerkungen.json        Gunnars eingelesene Markierungen von der Prüfseite (Kennung A<Nr>, Herkunft, Zeit, Stand); nie von Hand ändern
```

**Wahrheit und Cache.** Wahrheit sind die Rohstapel (`roh/`, unveränderlich), das Archiv (abgelegte Dokumente samt
Begleitdatei) und die **Handentscheidungen** im Plan (`von_hand`). Alles andere lässt sich neu berechnen: Seitenakten und
Kopf-Cache sparen Geld (sie sind nur dann zu ersetzen, wenn Gunnar das Bezahlte noch einmal bezahlen will), der Plan ist
bis auf die Handentscheidungen ein Ergebnis der Gruppierung. Geschrieben wird alles atomar (`AtomicWriter`, JSON UTF-8,
sortierte Schlüssel). **Agenten schreiben nie von Hand in `daten/scan/`**, nur über `papierkram`.

Nichts unter `daten/scan/` ist in der Sicherung (die Cloud-Sicherung spiegelt nur `bank/` und `dokumente/`, `backup/backup_layout.py`).
Solange das so ist, gibt es Rohstapel, Seitenakten mit den bezahlten Lesungen, den Plan mit den Handentscheidungen und das Kostenbuch
nur auf diesem Rechner; die abgelegten Dokumente selbst sind gesichert. Vorschlag:
`scan/roh/` als dritten gespiegelten Baum aufnehmen (Entscheidung Gunnar, `docs/backup.md`).

## Cache, Wiederaufnahme, Kosten

- **Nichts wird doppelt bezahlt.** Jede Antwort wird in dem Moment in die Seitenakte geschrieben, in dem sie ankommt; ein
  zweiter Lauf desselben Stapels macht null Aufrufe (gemessen: 0 Aufrufe, 0,00 USD, unter 1 s). Dieselben Bytes unter anderem
  Namen sind derselbe Stapel (SHA-256); dieselbe Seite in zwei Stapeln (gleicher Seitenhash) wird einmal bezahlt.
- **Ein späterer Scan-Tag** nimmt nur das Neue: Neue Stapel kommen in den Plan, die Gruppierung bietet nur Seiten an, die noch
  in keinem abgelegten oder von Hand festgelegten Dokument sind (Dokumente mit `von_hand` oder schon abgelegt sind „eingefroren“
  und behalten ihre Nummer).
- **Ein neu gruppiertes Dokument** kostet einen kleinen Text-Aufruf (`kopf`), nie eine neue Abschrift: Der Kopf-Cache hängt an der
  geordneten Seitenfolge und der Abschrift; die Lesungen der Seiten bleiben.
- **Budget:** wie beim Eingang (Standard 10 USD je Lauf, `--budget USD`); der Lauf hält an, bevor der nächste Aufruf den Deckel
  überschritte, und ein neuer Lauf macht aus dem Cache weiter. Strg+C, ein 401/403 und drei Fehler hintereinander halten sauber
  an; alles Bezahlte steht schon im Seitenspeicher. `--parallel N` (1 bis 16, Standard 4) begrenzt die gleichzeitigen Aufrufe.
- **Vorschau zuerst:** `scan lauf --dry-run` kopiert nichts, sendet nichts und schreibt nichts; es nennt je Stapel die lokalen
  Befunde und schätzt die Kosten (ein Seitenspeicher-Treffer kostet nichts).
- **Gemessene Größenordnungen** (echte Seiten, erster Stapel; Preise ändern sich): Prüfung rund 0,0003 USD und 2 s je Seite;
  Lesen einer Inhaltsseite 0,05 bis 0,07 USD (Opus, 2200 px; die Kante 1568 statt 2200 spart 19 % bei gleichem Ergebnis; Aufwand
  niedrig, mittel und hoch geben fast gleiche Abschriften bei 0,052, 0,058 und 0,065 USD); Prüflesung einer zweifelhaften Seite 0,06 bis 0,18 USD (Mittel 0,095); Gruppierung 0,008 bis 0,011 USD je
  Seite; Kopf-Aufruf 0,02 bis 0,05 USD je Dokument (Mittel 0,03); ein Pilot mit 27 Seiten kostete mit `--gruendlich` rund 0,09 USD je Seite (147 s bei `--parallel 4`). Für 912 Seiten
  schätzte die Vorschau etwa 70 USD (normal) bzw. 81 USD (`--gruendlich`); bei `--parallel 8` dauert das gut 40 Minuten.

## Batch-Modus (`--batch`)

Standard bleibt der sofortige Lauf. `scan lauf --batch` ist eine ausdrückliche Wahl: **alle** bezahlten Stufen (Lesen, Ordnen, Dokumentköpfe)
gehen über die Batch-API von Anthropic (Batch-Preisfaktor, Ergebnis später, je Runde höchstens 24 h, meist unter 1 h). Sinnvoll bei einem großen
Rückstau, bei dem Gunnar nicht auf die Antworten wartet. Code: `documents/batch/` (allgemein, `docs/modules.md`) und `documents/scan/scan_batch.py`.

**Ablauf in Runden.** Ein Lauf fragt zuerst offene Batches ab und holt Fertiges in den lokalen Eingang `daten/scan/batch/`. Danach laufen die Stufen
der Reihe nach: Jede nimmt Abgeholtes (Seitenakte, `fenster/`, `koepfe/`, **wie beim sofortigen Lauf**), merkt den
nächsten Schritt vor, reicht **einen** Batch ein (ab 32 MB oder 1000 Anfragen mehrere, bei großem Rückstau schon während des Laufs: B1, B2 …) und meldet „wartet auf Batch“.
Die späteren bezahlten Stufen warten dann (wie bei einem Budget-Halt, der Lauf endet ohne Fehler). Von den freien Stufen läuft, solange noch Anfragen in einem offenen Batch stecken, nur `pruefseite`;
`ablegen` und `bereich` warten auf den Durchgang, in dem nichts mehr offen ist (abgelegt wird also erst am Ende, nicht Runde für Runde): ein vorzeitiges Ablegen würde die Fenster
des Ordnens ändern und denselben Stapelteil in der nächsten Runde neu bezahlen lassen. Ein Budget-Halt ohne offenen Batch bleibt wie bisher (die freien Stufen laufen).

Was Gunnar zwischen den Runden sieht: Ohne `--warten` endet der Lauf mit der Zeile „wartet auf Batch: N Anfrage(n) der Stufe … eingereicht (B3 …), geschätzt X - '<Kommando>'
holt ab und macht weiter“. Das gedruckte **Weiter-Kommando** nennt jede Option, die die Anfragen prägt (`--batch`, `--gruendlich` auch dann, wenn eine Drittlesung wartet oder schon abgeholt
ist, `--modell`); `--warten` und `--budget` gehören nicht dazu. Derselbe Befehl holt später ab und macht weiter. Mit `--warten` bleibt der Lauf stehen, zeigt jede
Minute den Stand und läuft Runde für Runde durch (Strg+C bricht sauber ab, alles steht im Batch-Buch); der Schlussbericht nennt jede Runde („Runde 1 (vor dem Warten auf den Batch)“, JSON `runden_vorher`).
Abgeholtes wird vor allem anderen verbucht: ein Budget-Halt verhindert das nie. Bei Budget-Halt und gleichzeitig Vorgemerktem nennt „Angehalten“ das Budget, das Warten steht im Abschnitt „Batch“ des Berichts.

| Runde | was eingereicht wird |
|---|---|
| 1 | `pruefen` (lokal „vielleicht leer“) und `lesen` (Inhaltsseiten, Trennzettel) |
| 2 | `lesen` der geprüften Seiten mit Inhalt und `klaeren` (Prüflesung) der zweifelhaften aus Runde 1 |
| 3 | `klaeren` der in Runde 2 gelesenen; mit `--gruendlich` `drittlesen` |
| (4) | `drittlesen`-Rest |
| danach | `ordnen`: je Runde ein Fenster je Stapelteil (40 Seiten, jedes Fenster braucht die Antwort des vorigen), dazu eine Runde `ordnen_klaeren` (Klärung mit Bildern) |
| letzte | `kopf`: alle Dokumente in einem Batch |

Mit Ordnen sind es typisch **5 bis 10 Runden** (Lesen 2 bis 3, Ordnen je nach größter Fensterzahl eines Stapelteils, Köpfe 1); `--batch-ordnen` gibt es nicht mehr, `--batch` schließt das Ordnen ein.

**`scan stand`.** Zeigt den Abschnitt „Batch“: offene Batches (Nummer „B3“, Stufe, Zahl der Anfragen, Einreichzeit, Ablauf, Schätzung, Zähler),
die Zahl der abgeholten, noch nicht genommenen Antworten und im Kostenbuch „davon über Batch: N Aufruf(e), X USD (Batch-Preis)“. Sind Batches offen, **holt `scan stand` immer ab**
(`--abholen` gibt es nicht mehr): es fragt sie bei Anthropic ab und holt Fertiges in den Eingang; das kostet nichts, sendet kein Dokument, braucht aber den Schlüssel und die Laufsperre; die
Kostenbuch-Zeile entsteht beim Abholen, die Stufen nehmen die Antworten beim nächsten `scan lauf`. Ohne Netz, ohne Schlüssel oder bei belegter Laufsperre (ein Lauf arbeitet gerade) steht
„Batch-Stand nicht abgefragt: …“ und darunter der lokale Stand, Exit-Code 0. Mit `--json` steht unter `abgeholt`
{`abgeholt`, `verloren`, `offen`, `hinweise`, `fehler`} (`null`, wenn nichts offen war; im Text „Gunnar, kein Batch offen - nichts abzuholen.“).

**`scan stand --batch-verwerfen <B-Nr|msgbatch_…> [--ja]`.** Ausweg, wenn ein Batch hängt oder nicht mehr gewollt ist. Ohne `--ja` nur die Vorschau (Stufe, Zahl der Anfragen, Schätzung,
Warnung; keine API, nichts geändert). Mit `--ja` (unter der Laufsperre) wird der Batch bei Anthropic abgebrochen (bestmöglich) und aus dem Buch genommen: was er schon verarbeitet hat, wird berechnet und
nie abgeholt; die Anfragen stellt der nächste Lauf neu. Nur auf Gunnars Wort. Unbekannte Nummer: Exit 1; `--ja` allein: Exit 2.

**Ein Gegenstand wartet (Slot).** Die Identität einer Anfrage ist ihr **Gegenstand**, nicht ihre Parameter: eine Seite je Stufe, ein Ordnen-Fenster (erste angebotene Seite), eine Klärung, ein Dokumentkopf
(geordnete Seitenhashes). Steckt ein Gegenstand in einem offenen Batch (oder ist seine Antwort abgeholt), wird dazu **nichts** noch einmal gesendet, auch nicht direkt - gleich mit welchen Parametern der nächste
Lauf kommt: anderer Tag (Kopf), `--modell`, Aufwand oder Modell aus `settings.toml`, Schlagwort-Katalog, vergessenes `--gruendlich` bei Zweit- und Prüflesung. Intern heißt eine Anfrage nach dem Hash ihres Gegenstands; im Batch trägt sie als `custom_id` zusätzlich die zufällige Marke ihres Eintrags (`<marke>_<hash>`, 64 Zeichen, wie die API es erlaubt) - ein älterer Batch desselben Gegenstands (etwa nach `--batch-verwerfen` eines unklaren Eintrags) wird so nie für einen neuen gehalten. Gleichzeitig gehört zu jeder Anfrage,
was gleich geblieben sein muss, damit die Antwort brauchbar ist (`compat`): fachlicher Inhalt wie Prompt-Version, Seitenkante, Drehung, Abschrift oder Fensterschlüssel; bei Textaufrufen zusätzlich der
**Fingerabdruck der Platzhalter-Tabelle** der Pseudonymisierung (die Tabelle selbst wird nie gespeichert; die Sitzung wird beim Abholen durch erneutes Maskieren neu gebildet).

**Veraltete Antwort.** Passt eine abgeholte, schon bezahlte Antwort nicht mehr zur Anfrage - geänderte Begriffsliste der Pseudonymisierung (anderer Fingerabdruck), geänderte Seitenkante, anderer Inhalt (neue Seiten,
Umgruppieren, neu gelesene Abschrift), Prompt-Version - gilt sie als „veraltet“: bezahlt und im Kostenbuch, aber verworfen (Hinweis „abgeholte Batch-Antwort passt nicht mehr zur Anfrage“), der Gegenstand wird neu gefragt.
Eine geänderte Aufwand-, Modell- oder Katalogeinstellung macht sie **nicht** veraltet: die Antwort wird genommen (der Kopf-Cache nennt dann das Modell, das wirklich geantwortet hat). Sie liegt aber im Zwischenspeicher unter dem Schlüssel des **aktuellen** Modells: ein späteres `--modell X` findet den Kopf dort und fragt X nicht neu; ebenso trägt das Ordnen Modell und Aufwand des Laufs in Fenster-Speicher und Bericht ein, nicht die des antwortenden Modells.
Abgeholte Antworten, die kein Lauf mehr braucht (z. B. ein umgruppiertes Dokument), entfernt die Stufe nach einem Lauf ohne Halt mit Hinweis („N abgeholte Antwort(en) der Stufe … wurden nicht mehr gebraucht - bezahlt und im Kostenbuch; entfernt“). Entfernt wird nur, was der Lauf mit seinen Optionen überhaupt hätte fragen können: eine abgeholte Drittlesung bleibt bei einem Lauf ohne `--gruendlich` liegen, bis ein Lauf mit `--gruendlich` sie nimmt (nichts doppelt bezahlt).

**Fehlerfälle.**

| Fall | Verhalten |
|---|---|
| Einreichen scheitert oder bleibt unklar | der Lauf endet mit Fehler „Batch einreichen: …“; ein unklares Einreichen bleibt als Vormerkung (`unklar`) im Buch, der nächste Lauf klärt es |
| Strg+C in der Lesestufe | reicht nichts ein: die Vormerkungen verfallen, der nächste Lauf merkt neu vor (schon Eingereichtes bleibt im Buch) |
| API-Fehler beim Abfragen | ein Hinweis, die anderen Einträge werden weiter abgefragt (die Anfragen warten weiter); mit `--warten` beim Warten ein Fehler des Laufs |
| Abbruch oder Absturz nach dem Einreichen | das Batch-Buch kennt den Batch; der nächste Lauf holt ab |
| Absturz oder Netzfehler **während** des Einreichens | Vormerkung `unklar`; der nächste Lauf sucht den Batch beim Konto (alle Batches seit Einreichzeit minus 1 h) und ordnet ihn über die `custom_id`s dem Eintrag zu, dem seine Anfragen gehören (auch bei mehreren unklaren Einträgen); ist kein Kandidat mehr übrig und keiner beendet: Vormerkung verworfen („kam nie an“). Ein Gegenstand wartet, solange sein Eintrag offen ist: kein zweites Einreichen derselben Gegenstände |
| Absturz beim Abholen | die Ergebnisse stehen einzeln im Eingang, der Batch bleibt im Buch, bis alle da sind; das Kostenbuch bucht je Anfrage nur einmal (`batch_id` + `anfrage`) |
| Absturz zwischen Auswerten und Speichern | die Eingangsdatei bleibt, bis die Stufe die Antwort gespeichert hat; der nächste Lauf nimmt sie noch einmal (keine zweite Kostenbuch-Zeile) |
| Batch abgelaufen, einzelne Anfragen `expired`, `errored` oder `canceled`; Batch bei Anthropic nicht mehr auffindbar oder Ergebnisse nicht abrufbar | nicht berechnet; der Gegenstand wird frei, neu vorgemerkt, nach 2 Fehlschlägen geht er direkt (dort zeigt sich ein echter Anfragefehler). Fehlt nach dem Ende eine Ergebniszeile, vergleicht das Programm mit den Zahlen des Batches und meldet die Abweichung; die Anfrage gilt als abgelaufen |
| unbrauchbare Antwort (kein JSON, Schema, abgeschnitten) | wie beim sofortigen Lauf ein bezahlter Fehlversuch, höchstens 2 je Stufe |
| Lauf ohne `--batch`, während ein Batch offen ist | nimmt Abgeholtes, sendet **nichts**, was im Batch steckt („wartet auf Batch“), alles andere direkt |
| Buch oder Eingangsdatei kaputt (auch ein Buch im alten Format) | Fehler mit Dateiname, der Lauf sendet nichts |

**Nie doppelt bezahlt, und warum.** Ein Gegenstand wartet, solange er in einem offenen Batch steckt oder seine Antwort im Eingang liegt (siehe „Ein Gegenstand wartet“): das gilt unabhängig von den Parametern des Folgelaufs.
Doppelt bezahlt wird nur in benannten Fällen: eine **veraltete** Antwort (Inhalt oder Begriffsliste geändert, siehe oben); eine **Ablehnung**, deren direkter zweiter Versuch ein eigener Aufruf ist; ein mit `--batch-verwerfen`
abgebrochener Batch, dessen schon verarbeitete Anfragen berechnet, aber nie abgeholt werden. Nicht berechnete Fehlschläge (abgelaufen, Fehler) kosten nichts.

**Geld.**

- **Budget:** `--budget` deckelt je Aufruf von `scan lauf` die Summe aus allem, was dieser Aufruf direkt bezahlt, und der Schätzung (zum
  Batch-Preis, mit dem schlechteren Wert) von allem, was er einreicht; geprüft vor dem Vormerken jeder Anfrage. Gedeckelt wird die Schätzung; die wirklichen Batch-Kosten werden nicht noch einmal gegen
  `--budget` geprüft. Abgeholte Antworten früher eingereichter Batches zählen nicht noch einmal.
- **Schätzung von/bis:** Ordnen und Köpfe kosten im Batch die Hälfte der sofortigen Schätzung (Batch-Preisfaktor). Beim Lesen rechnet die sofortige Schätzung den
  Systemtext (rund 6,1k von rund 10,5k Eingabe-Tokens) als Zwischenspeicher-Treffer; im Batch ist ein Treffer **nicht garantiert**
  (Anthropic: „best effort“, 30 bis 98 %). Darum gibt es zwei Werte: bestenfalls die Hälfte (Treffer wie sofort), schlimmstenfalls etwas mehr.
  Für eine Inhaltsseite (Opus 5.5): sofort 0,064 USD, im Batch 0,032 bis 0,047 USD; „halber Preis“ gilt also nur mit Treffern, sonst rund 27 % weniger.
  **Das Budget rechnet mit dem schlechten Wert.** `scan lauf --dry-run` nennt beide Preise (JSON `vorschau_daten.batch`).
- **Kostenbuch:** eine Zeile je bezahltem Aufruf mit den tatsächlichen Tokens, geschrieben **beim Abholen** (nicht erst, wenn eine Stufe die Antwort nimmt); `usd` ist der Batch-Preis, die Zeile trägt das
  Kennzeichen `"batch": true` sowie `batch_id` und `anfrage`. Alte Zeilen bleiben gültig; nicht berechnete Anfragen (abgelaufen, fehlgeschlagen) stehen nicht darin. Die Stufennamen bleiben `pruefen`, `lesen`,
  `klaeren` (Prüflesung), `drittlesen`, `ordnen`, `ordnen_klaeren`, `kopf`; das Kennzeichen steht auch in `usage`.
- **Ablehnung (`refusal`):** eine Ablehnung im Batch wird berechnet; der nächste Versuch geht direkt mit dem Ausweichmodell und wird noch einmal berechnet (im Batch gibt es keinen serverseitigen Ausweichweg).
- **Bericht:** Lauf-JSON `kosten_batch_usd`, die Kostenzeile endet mit „davon über Batch N Aufruf(e), X“. Lesestufe: JSON `lesen.anzahl` mit `eingereicht`,
  `wartet_auf_batch`, `aus_batch` und `batch_vorgemerkt_usd`; Köpfe zählen „eingereicht (Batch)“ und „wartet auf Batch“; Ordnen nennt „Batch: N Aufruf(e)
  eingereicht (geschätzt X), M wartend in einem offenen Batch“ (JSON `ordnen.batch` mit `eingereicht`, `geschaetzt_usd`, `wartet`). Die Vorschau hat die Zeile
  „Kostenschätzung über Batch (--batch): …“ mit beiden Preisen und der Rundenzahl, JSON `vorschau_daten.batch` mit `lesen_usd_von`, `lesen_usd_bis`, `ordnen_usd`, `ordnen_batch_usd`, `koepfe_usd`,
  `gesamt_usd_von`, `gesamt_usd_bis`, `runden`.

**Tore unverändert.** Der Batch-Weg setzt am selben Aufrufpunkt an wie der sofortige (`ClaudeTranscriber._call`): alle Tore (gesperrte Stapel,
`lokal/`, Bankregel, private Namen, Pseudonymisierung) liegen davor, alles Auswerten dahinter. Er kann deshalb nie etwas senden, was der
sofortige Weg nicht senden würde: dieselben Anfragen, dieselbe Maskierung (Tests für Lesen, Drittlesung, Ordnen, Klärung mit Bildern und Köpfe vergleichen beide Wege).

**Datenhaltung bei Anthropic.** Anders als beim sofortigen Aufruf liegen Anfragen (die Seitenbilder) und Antworten eines Batches bis zum Abholen
bei Anthropic, höchstens 29 Tage. Das Programm löscht jeden Batch nach dem Abholen (ein Fehler dabei ist nur ein Hinweis im Bericht); so hat Gunnar es am 05.12.2026 entschieden. Im Batch-Buch
stehen keine Inhalte (nur Hashes und Namen wie „Seite 3.2“), im Eingang die Antworten (Abschriften), wie im Seitenspeicher. Beide Zustandsdateien (`daten/scan/batch.json`, `daten/scan/batch/`) ändert nur `papierkram`, nie von Hand.

**Grenzen und offene Punkte.**

- Läuft der Folgelauf ohne `--gruendlich`, obwohl eine Drittlesung schon abgeholt ist, bleibt sie liegen (siehe oben) und die Seite ohne Stichentscheid, bis ein Lauf mit `--gruendlich` kommt; deshalb nennt das Weiter-Kommando `--gruendlich`, sobald eine Drittlesung wartet oder abgeholt ist.
- Ändert Gunnar zwischen Einreichen und Abholen den Plan (`scan trennen|verbinden|seite`), wird die Antwort zum geänderten Gegenstand veraltet (siehe oben); nicht mehr gebrauchte Antworten werden entfernt.
- Ein abgeholter Fehlversuch im Ordnen (z. B. eine Ablehnung) bricht die Ordnung ab wie beim sofortigen Lauf; der nächste Versuch geht direkt. Was andere Stapelteile in dieser Runde schon vorgemerkt haben, wird trotzdem eingereicht.
- Die Klärung des Ordnens rendert ihre Bilder vor der Abfrage lokal, auch wenn die Anfrage schon wartet (kostet nur Zeit); ihre `compat` hängt an den Bildverweisen, nicht an den JPEG-Bytes.
- Die Lesestufe hält die vorgemerkten Seitenbilder bis zum Einreichen im Speicher; ein Teil wird eingereicht, sobald er voll ist, bei großen Stapeln zusätzlich in Portionen arbeiten (über `--budget`).
- `--warten` hält die Laufsperre des Archivs, solange es wartet (kein `eingang` nebenher).
- **Agenten:** `scan lauf --batch` ist wie jeder echte Lauf ein API-Aufruf: reicht Seitenbilder ein, kostet Geld, nur auf
  Gunnars Anweisung (erst `--dry-run`). `scan stand` (fragt offene Batches ab und holt Ergebnisse) kostet nichts und sendet nichts Neues, braucht aber den Schlüssel. `scan stand --batch-verwerfen --ja` nur auf Gunnars Wort.

## Die lokalen Vorstufen (keine API)

Vor jedem bezahlten Aufruf wertet ein lokaler Teil jede Seite aus (Pillow und pypdfium2; je Seite ein Bild, kein Text):

| Befund | Zuverlässigkeit (erster echter Stapel: 70 Stapel, 581 Seiten, von Hand nachgesehen) |
|---|---|
| Seitenhash (SHA-256 über Seitenrahmen und Rohbild) | 1,4 ms je Seite, alle verschieden |
| Trennzettel (Format 240..285 x 550..600 pt, beschriebene Seite 90° gedreht) | 10 von 10 Seiten, 6 Zettel, jeder allein in seiner Datei |
| `leer_sicher` | 18 Seiten, 0 Inhaltsseiten darunter (alle 18 angesehen); wird **nie** gesendet |
| `leer_unsicher` | 86 Seiten (davon 50 Sichtschutzmuster, 30 von 30 Geprüften echt); der Rest enthält auch schwachen echten Inhalt, deshalb entscheidet die billige Prüfung |
| `inhalt` | 467 Seiten |
| Prüfung durch das billige Modell | 0 von 86 unsicheren Seiten fälschlich leer genannt (52 leer oder Sichtschutz, alle vom starken Leser bestätigt; 28 zu vorsichtig, meist gespiegeltes Durchscheinen) |
| Leserichtung mit Windows-OCR (optional) | 0 Fehler auf 60 geprüften Seiten, 0,6 bis 0,7 s je Seite, nur 18 Inhaltsseiten unentschieden |
| Leserichtung nur aus dem Tintenprofil (ohne OCR) | 78 %: nur ein Vorschlag, nie sicher |
| Dublettenvergleich über Bildähnlichkeit (dHash) | auf Formularen nutzlos (gleiches Formular, anderer Monat): nur ein Vorschlag, entschieden wird aus dem Text |

Der Stapel lief ganz auf dem Kopf (416 von 449 entschiedenen Inhaltsseiten brauchen 180°, 30 sind aufrecht, 3 brauchen 90°).
Die Drehung wird überall als **Grad im Uhrzeigersinn** geführt, die die gespeicherte Seite aufrecht machen (PDF `/Rotate`).

**Leserichtung und OCR.** Mit den optionalen Windows-OCR-Paketen steht die Drehung vor dem Senden fast immer fest; ohne sie
wird die Seite so gesendet, wie sie gescannt wurde, und der Leser meldet die Drehung (nur die lokale Vorab-Drehung fällt weg; die Vorschau braucht dann etwa 13 Sekunden statt gut einer Minute). Installation
(einmalig, im Hauptvenv):

```powershell
.venv\Scripts\pip install -e ".[scan-ocr]"
```

(die Gruppe `scan-ocr` in `pyproject.toml` nennt die sieben `winrt-*`-Pakete mit festen Versionen). Ohne die Pakete läuft alles weiter.
Trennzettel werden immer um 270° gedreht gesendet: ein falsch herum gesendeter Zettel wurde schon einmal falsch gelesen.

## Was nie an die API geht

Ein Stapel wird beim Aufnehmen **gesperrt** (`gesperrt` in seiner Akte, mit Grund), und keine seiner Seiten wird je gesendet,
wenn er (der erste zutreffende Grund gilt)

- unter `inbox/lokal/` oder `daten/inbox/dokumente/lokal/` liegt (oder unter `lokal/` eines genannten Ordners),
- mit `--lokal` aufgenommen wurde (das Sperren bleibt für immer: Sperren wachsen nur; `--lokal` also nicht zum Ausprobieren
  auf echten Stapeln benutzen),
- einen Namen aus `[privat] nur_lokal` im Dateinamen trägt,
- von der Bankregel abgelehnt wird (Ordner, Dateiname, gleiche Bytes wie eine bekannte Bankdatei; im Zweifel oder bei einem
  Fehler der Prüfung gesperrt).

Eine Seite wird auch dann nie gesendet, wenn sie in einem gesperrten Stapel **und** in einem anderen vorkommt (gleicher Hash).
Ein gesperrter Stapel wird nur lokal verarbeitet: Er wird je Stapel an den lokal erkannten Trennzetteln geteilt (leere Seiten
bleiben weg, die Drehung gilt nur, wo sie sicher ist), jeder Teil wird lokal ohne
Abschrift abgelegt (`scan_hinweis` „gesperrter Stapel“; seine Seiten sind im Plan verbucht) (`docs/archiv.md`, „Lokal ohne Abschrift“).

**Die ehrliche Grenze:** Ein Scan hat keine Textebene, sein Inhalt lässt sich vor dem Lesen nicht prüfen. Wie bei jedem Scan im
bestehenden Eingang (`docs/archiv.md`, „Kontoauszüge gehen nie an die API“) schützen deshalb nur Ordner, Dateiname und gleiche Bytes:
ein Bankstapel oder Vertrauliches im normalen Eingang geht an die API, wenn Gunnar es nicht nach `lokal/` legt. Gunnars Regel:
alles Vertrauliche nach `inbox/lokal/`, vor einem echten Lauf die Vorschau lesen.

## Der Bereich (Trennzettel)

Der Trennzettel steht **nach** seinem Haufen (Gunnar hat das bestätigt; `[scan] trenner = "davor"` kehrt es um). Der Bereich eines
Dokuments ist also der **nächste Trennzettel nach seiner letzten Seite** in Scanreihenfolge, über Dateigrenzen hinweg. Die Stufe
`bereich` schreibt ihn in die Begleitdatei:

- **Bereich bekannt:** `bereich = "V1"` (Kürzel) und `bereich_text = "Vogler Ordner"` (der Text des Zettels, falls einer
  draufsteht).
- **Noch kein Zettel gescannt:** `bereich_offen = true`. Ein späterer Lauf, der den Zettel aufnimmt, **vervollständigt** die offenen
  Dokumente im Nachhinein (Kopf neu schreiben, Index auffrischen, kein API-Aufruf).
- **Von Hand korrigieren:** ein Kürzel am Zettel ändern (die Dokumente folgen): `scan trenner`; ein einzelnes abgelegtes
  Dokument: `dokumente bereich` (beides unten).
- Kürzel und Text stehen auch im Index: `dokumente liste|suche --bereich V1`, `--bereich-offen`, `dokumente zeige`; die Seite
  `papierkram ui` zeigt und filtert den Bereich (`docs/ui.md`).

Alle Felder der Begleitdatei (Tabelle in `docs/archiv.md`, „Begleitdatei“):

| Schlüssel | Bedeutung |
|---|---|
| `bereich` | Kürzel des Zettels, wie geschrieben („V1“) |
| `bereich_text` | Text des Zettels („Vogler Ordner“) |
| `bereich_offen` | nur wenn `true`: der Zettel ist noch nicht gescannt; nie zusammen mit `bereich` oder `bereich_text` |
| `scan_hinweis` | Text: fehlende Seiten, unsichere Gruppierung, widersprüchliche Lesungen |
| `[[herkunft]]` `art = "scan"` | `pfad` = Name des Rohstapels in `daten/scan/roh/`, `seiten` = Seiten **dieses** Stapels in Lesereihenfolge („3-5,7“), `geaendert` = Scanzeit; ein Dokument über zwei Stapel hat zwei Einträge |

## Die Prüfseite und wie Gunnar prüft

`daten/scan/pruefung.html` ist eine eigenständige Seite (Doppelklick, ohne Netz): je Dokument seine Seiten als Vorschaubilder in
Lesereihenfolge mit Titel, Absender, Bereich und `scan_hinweis`; dazu die Trennzettel mit gelesenem Kürzel, die Leer-, Sichtschutz-
und Dublettenseiten, die von Gunnar entfernten Dokumente und vor allem alles `unklar` und alle Zweifel zwischen Lesung und Prüflesung; oben steht die Summenzeile „N Seiten
gescannt = a in Dokumenten + b leer + … “ (grün: jede Seite genau einmal). Zu jedem Fall steht der Befehl zum Kopieren. Die Seite ist
rund 8 KB je Seite groß (1000 Seiten etwa 8 MB), das erste Erzeugen dauert für 1000 Seiten gut eine Minute, danach Sekunden. `scan stand` schreibt sie neu, jeder
Lauf auch; die Seite ändert selbst nichts im Datenverzeichnis. Prüfen heißt: ein Blick auf Dokumente mit Hinweis, auf `unklar` und auf die Trennzettel (stimmt das Kürzel?). Wer
etwas findet, markiert es in der Seite (unten) oder korrigiert mit den Befehlen unten und startet `scan lauf` noch einmal.

### Markieren auf der Prüfseite

Gunnar tippt nichts im Terminal: Er markiert in der Seite, der Agent setzt um.

1. Mit der Maus über eine Seite fahren: an ihr erscheint **„markieren“** (an einem Dokument **„Anmerkung“**). Ein Klick öffnet
   rechts ein Feld mit den Marken (Erklärung beim Überfahren), bei Bedarf der Drehung, bei einem Trennblatt Kürzel und Text, und
   dem Freitext **„Anmerkung für die KI“**. Alles gilt sofort und wird im Browser gemerkt (`localStorage`; erlaubt der Browser das
   nicht, sagt die Seite es, dann vor dem Schließen speichern).
2. Die Leiste unten zählt „N Markierungen, davon M noch nicht gespeichert“ und filtert „nur Markiertes“ und „nur Unklares/Strittiges“.
3. **„Anmerkungen speichern“** lädt `scan_anmerkungen_<JJJJ-MM-TT>_<HHMM>.json` in den Download-Ordner; die Seite sagt den Satz für
   den Agenten („Lies meine Scan-Anmerkungen … aus dem Download-Ordner ein und setz sie um.“). Sonst schreibt die Seite nirgends hin.
4. Der Agent: `scan anmerkungen einlesen <datei>` → `plan` → `anwenden --ja` (mechanische Marken) → die übrigen selbst bearbeiten
   und `erledigt` abhaken; ein danach nötiger `scan lauf` wird nur genannt (er kostet Geld: nur auf Gunnars Wort).
5. Die neu geschriebene Seite zeigt die eingelesenen Marken an ihrer Seite bzw. ihrem Dokument: offen farbig, umgesetzt blass mit
   dem ausgeführten Befehl, verworfen durchgestrichen. Schon eingelesene Marken verschwinden aus dem Browser-Zwischenspeicher.

| Marke | Bedeutung | wird zu (`anwenden`) |
|---|---|---|
| `leer` | Seite ist leer | `scan seite R --leer` |
| `inhalt` | Seite ist doch nicht leer | `scan seite R --inhalt` (nur, wenn sie in keinem Dokument steht) |
| `neu` | hier beginnt ein neues Dokument | `scan trennen D R` (Seite in D, nicht die erste) bzw. `scan seite R --neu` (in keinem Dokument) |
| `zum_vorigen` | gehört zum Dokument davor | `scan verbinden C D` (erste Seite von D) bzw. `scan seite R --nach C`; C = Dokument der nächsten Seite davor in Scanreihenfolge (Dubletten zählen nicht) |
| `drehen` 90/180/270 | Seite steht falsch | `scan seite R --drehen N` |
| Trennblatt (Kürzel, Text) | Kürzel des Zettels berichtigen | `scan trenner R K "T"` |
| `dublette` | dieselbe Seite gibt es schon | für den Agenten |
| `nochmal_lesen` | Lesung falsch, bitte neu lesen | für den Agenten (neue Lesung kostet Geld: nur auf Gunnars Wort) |
| `ok` | geprüft, stimmt so | nichts; `anwenden` hakt sie ab |
| Anmerkung (Seite, Dokument) | Freitext | für den Agenten |

Der Satz der Marken steht an einer Stelle (`scan/annotations/annotation_marks.py`); die Seite baut ihre Knöpfe daraus. **Kennungen:**
eine Seite über ihren Hash und ihren Verweis `12.3` (Stapelnummer und Seite im Stapel ändern sich nie), ein Dokument über den Hash
seiner ersten Seite (die Anmerkung gilt dem Dokument, das diese Seite jetzt hält) - so überstehen Marken jedes Neuschreiben der Seite
und jede Korrektur. **Reihenfolge:** Verweise und Dokumentnummern verschieben sich in diesem Speicher nie; `plan` und `anwenden`
laufen in Scanreihenfolge, je Seite `inhalt`, `leer`, Trennblatt, `drehen`, `zum_vorigen`, `neu`, und jeder Schritt richtet sich nach
dem Plan, wie ihn die Schritte davor hinterlassen (`plan` rechnet auf einer Kopie und zeigt genau, was `anwenden --ja` tut). Was der
Plan schon sagt, ist „nichts zu tun“. **Konflikte** (auf einer Seite `leer` mit `inhalt`, `neu`, `zum_vorigen` oder Trennblatt;
`neu` mit `zum_vorigen`; Trennblatt mit `neu`/`zum_vorigen`; `ok` mit jeder mechanischen Marke; dieselbe Marke mit zwei Werten)
werden gemeldet, keine davon läuft; der Agent fragt Gunnar und verwirft die falsche (`erledigt … --verworfen`). Ein Schritt, den der
Plan-Editor ablehnt (z. B. `zum_vorigen` auf der ersten Seite), bleibt offen. Mehrfaches Einlesen derselben Marke ist folgenlos
(gleiche Seite, Marke, Wert, Text), auch aus einer späteren Datei.

Die Datei (Version 1; Vorlage `tests/documents/scan/annotations/browser_export.json`):

```json
{"format": "papierkram-scan-anmerkungen", "version": 1, "stapel": "<SHA-256 des ersten Stapels, 12 Zeichen>",
 "erstellt": "2026-12-08T21:10:33.120Z",
 "eintraege": [
  {"ziel": "seite", "seite": "<Seiten-Hash>", "ref": "1.4", "zeit": "…", "marken": {"inhalt": true, "drehen": 180},
   "trenner": {"kuerzel": "V2", "text": "Vogler Ordner"}, "anmerkung": "Rückseite mit Stempel"},
  {"ziel": "dokument", "seite": "<Hash der ersten Seite>", "dokument": 1, "zeit": "…", "anmerkung": "Titel stimmt nicht"}]}
```

Eine Datei eines anderen Scan-Speichers wird abgelehnt; unbekannte Seiten und fehlerhafte Einträge werden gemeldet, nicht still
verworfen. Die Markier-Oberfläche kostet die Seite rund 16 KB fest plus etwa 75 Byte je Seite und Dokument (1324 Seiten: rund 0,1 MB).

## Die Kommandos

`papierkram <kommando> --help` zeigt die Optionen. Vorschau zuerst, dann echt.

**`papierkram scan lauf [PFADE…] [--dry-run] [--bis seiten|gruppen] [--budget USD] [--parallel N] [--modell ID] [--gruendlich] [--lokal] [--batch] [--warten] [--json]`**
die ganze Pipeline.

- Ohne Pfade: die Scanner-Einzüge (PDF, Name nach `[scan] muster`, jede Seite genau ein Bild und sonst nichts) aus allen Eingängen,
  die auch `papierkram eingang` liest: dem schnellen Eingang `inbox/` (mit `lokal/`), `daten/inbox/` und `daten/inbox/dokumente/`
  (mit `lokal/`). Sie werden kopiert, neu gehasht und **erst dann** aus dem Eingang entfernt. Mit Pfaden (Dateien oder Ordner)
  wird **kopiert**, die Quelle bleibt; ein Pfad im Datenverzeichnis wird abgelehnt. Dieselben Bytes zweimal: einmal genommen.
- `--dry-run`: lokale Befunde und Kostenschätzung; nichts kopiert, nichts gesendet, kein Schlüssel nötig.
- `--bis seiten`: nach dem Lesen (dem teuren Teil) anhalten. `--bis gruppen`: nach dem Gruppieren und den Kopf-Aufrufen anhalten
  (alles Bezahlte ist erledigt; ansehen, dann ablegen).
- `--budget USD` (Standard 10), `--parallel N` (Standard 4), `--modell ID` (nur für die Dokumentköpfe; der Leser kommt aus `[scan] lese_modell`),
  `--gruendlich`, `--lokal` (nichts an die API, alles gesperrt), `--json` (für Agenten).
- `--batch`: alle bezahlten Stufen (Lesen, Ordnen, Köpfe) über die Batch-API (halber Preis bis etwas mehr, Ergebnis später, je Runde bis zu 24 h, typisch 5-10 Runden): der Lauf reicht ein und endet, derselbe
  Befehl holt ab und macht weiter. `--warten`: mit `--batch` stehen bleiben, den Stand jede Minute zeigen und Runde für Runde weitermachen (ohne `--batch` ein Fehler). Siehe „Batch-Modus“.
- Ein echter Lauf nimmt die Laufsperre des Archivs für den ganzen Lauf. **Kostet Geld und sendet jedes Seitenbild an die API**
  (mit `--batch` reicht er sie als Batch ein); Agenten starten ihn nur auf Gunnars Anweisung.

**`papierkram scan stand [--batch-verwerfen B-NR [--ja]] [--json]`** die Seitenbilanz (nur Cache, keine API): Stapel (gesperrte genannt), Seiten je Klasse,
gelesen und noch zu lesen, Seiten mit strittigen Zahlen (per Drittlesung geklärt, offen, ausstehend), Kosten je Stufe und Modell, Dokumente und Bilanz (offene Bereiche, fehlende Seiten, `unklar`, Probleme);
schreibt die Prüfseite neu. Dazu der Abschnitt „Batch“ (offene Batches, abgeholte Antworten). Sind Batches offen, fragt es sie immer ab und holt Fertiges
in den Eingang (sendet kein Dokument, kostet nichts, braucht den Schlüssel und die Laufsperre; Kostenbuch-Zeile beim Abholen; ohne Netz/Schlüssel/bei belegter Sperre Meldung und lokaler Stand).
`--batch-verwerfen B3` (oder `msgbatch_…`) zeigt ohne `--ja` die Vorschau, mit `--ja` bricht es den Batch bei Anthropic ab und nimmt ihn aus dem Buch (nur auf Gunnars Wort).

**Korrekturen.** Sie ändern den Plan aus dem Seitenspeicher (kein neues Lesen); ein geändertes Dokument braucht beim nächsten
`scan lauf` einen kleinen Kopf-Aufruf. Was Gunnar so festlegt, ist `von_hand` und wird nie von einer neuen Gruppierung überstimmt.
Betrifft es ein **schon abgelegtes** Dokument, **ersetzt** der nächste `scan lauf` es im Archiv (das alte wird mit Vermerk in
`entfernt.toml` mit dem Vermerk „Scan-Stapel neu gruppiert“ entfernt; `docs/archiv.md`, „Entfernen“). Nur auf Gunnars Wort.

```powershell
papierkram scan trennen D12 12.5                  # ab Seite 12.5 beginnt ein neues Dokument
papierkram scan verbinden D12 D13                 # D12 und D13 sind ein Dokument (zwei oder mehr, die erste Nummer bleibt)
papierkram scan seite 12.5 --nach D13 --position 2   # Seite 12.5 gehört als zweite Seite zu D13
papierkram scan seite 12.5 --neu                  # Seite 12.5 wird ein eigenes Dokument
papierkram scan seite 12.5 --leer                 # ... ist leer (auch --sichtschutz; --inhalt holt sie zurück, bleibt `unklar`, bis --nach oder --neu folgt)
papierkram scan seite 12.5 --drehen 90            # ... mit dieser Drehung im Uhrzeigersinn aufrichten
papierkram scan trenner 9.2 V1 "Vogler Ordner"    # der Zettel auf Seite 9.2 heißt V1; die Bereiche seiner Dokumente folgen beim nächsten scan lauf
papierkram dokumente bereich a3f9c2e1 V1 Vogler Ordner   # ein abgelegtes Dokument von Hand umbeschriften
```

**Markierungen von der Prüfseite** (`scan anmerkungen …`, siehe „Markieren auf der Prüfseite“; kein API-Aufruf, schreibt die Prüfseite neu):

```powershell
papierkram scan anmerkungen einlesen $env:USERPROFILE\Downloads\scan_anmerkungen_2026-12-08_2210.json   # --dry-run: nur prüfen
papierkram scan anmerkungen liste                 # offene als Arbeitsliste (--alle, --json mit Stapel, Seite, Dokument, Titel)
papierkram scan anmerkungen plan                  # Vorschau der Schritte, Konflikte, „für den Agenten“ (--json)
papierkram scan anmerkungen anwenden --ja         # mechanische Marken ausführen (ohne --ja Vorschau; --nur A3 A7)
papierkram scan anmerkungen erledigt A5 --notiz "Titel im Archiv berichtigt"   # abhaken (--verworfen)
```

`anwenden --ja` nimmt die Laufsperre, ändert den Plan über dieselben Klassen wie `scan seite|trennen|verbinden|trenner` (also
`von_hand`; ein schon abgelegtes Dokument ersetzt der nächste `scan lauf`) und vermerkt je Marke „umgesetzt“ mit dem Befehl.

`dokumente bereich <id> [<kürzel> [text…]] [--offen | --kein]`: ohne Kürzel zeigt es den Bereich; `--offen` markiert „Zettel noch nicht
gescannt“, `--kein` entfernt den Bereich. Die Begleitdatei wird über das Archiv umgeschrieben (eine Handänderung geht nicht verloren),
immer nur die genannte Datei.

## Der Eingang für alles und die Scan-Stapel

`papierkram eingang` erkennt Scanner-Einzüge (Name nach `[scan] muster`, nur ganzseitige Bilder) und **lässt sie liegen**: eigener
Weg „Scan-Stapel - wird von 'papierkram scan lauf' verarbeitet“. Ein roher Einzug wird nie als ein einzelnes Dokument abgelegt.
Alle anderen Dateien gehen wie bisher durch den Eingang (`docs/archiv.md`).

## Die Routine

1. Stapel scannen (Trennzettel nach jedem Haufen; Vertrauliches nach `inbox/lokal/`).
2. `papierkram scan lauf --dry-run`: Stapel, Seiten, Sperren, geschätzte Kosten ansehen.
3. `papierkram scan lauf` (auf Gunnars Wort; bei großen Stapeln `--budget`, `--parallel 8`, `--gruendlich`).
4. `daten/scan/pruefung.html` ansehen: Hinweise, `unklar`, Trennzettel; Fehler in der Seite markieren, „Anmerkungen speichern“.
5. Bei Fehlern korrigieren (`scan anmerkungen einlesen|plan|anwenden`, sonst `scan trennen|verbinden|seite|trenner`, `dokumente bereich`), dann `papierkram scan lauf` noch einmal.
   Bei großem Rückstau und ohne Eile: `scan lauf --batch` (auf Gunnars Wort) zum Batch-Preis; derselbe Befehl holt später ab, `scan stand` zeigt den Stand (siehe „Batch-Modus“).
6. `papierkram scan stand` zeigt die Bilanz; Fristen wie gewohnt mit `papierkram dokumente fristen`.

## Grenzen und offene Punkte

- Nichts unter `daten/scan/` ist in der Sicherung, auch nicht die Rohstapel und der Plan mit den Handentscheidungen (siehe oben).
- Der Trennzettel bestimmt den Bereich nur über die Scanreihenfolge; wird ein Haufen in mehreren Durchgängen gescannt, entscheidet
  der nächste Zettel danach (bis dahin `bereich_offen`).
- Eine Seite hat genau einen Verbleib; ein Papier, das über zwei Haufen liegt, ist ein Fall für `scan seite … --nach`.
- Die Prüfung der Bankregel kann bei einem Scan nur Ordner, Name und Bytes sehen (siehe „Was nie an die API geht“).
- Gemessen ist nur der erste echte Stapel (581 Seiten); die Zahlen sind Größenordnungen, keine Zusagen.
- **Dateiformate:** `scan/roh/*.json`, `scan/seiten/**.json` und `kosten.jsonl` sind stabil; Dateien einer früheren Programmversion bleiben lesbar.
- Der Kopf-Zwischenspeicher hängt an der Abschrift: Wird eine Seite später neu gelesen, ändert sich der Schlüssel und das Dokument
  bekommt beim nächsten Lauf einen neuen Kopf-Aufruf.
- Nicht gebaut oder gekürzt: nachträgliches Umordnen einzelner Seiten eines abgelegten Dokuments ohne Ersetzen; Anzeige der Rohseiten in `papierkram ui` (nur Bereich und Hinweis); `scan seite --unklar` (nur `--inhalt`).
- Markieren auf der Prüfseite: Dieselben Bytes an zwei Stellen (Dublette mit gleichem Hash) teilen sich im Plan eine Entscheidung,
  eine Marke `leer`/`drehen` auf der einen gilt also für beide. Eine im Browser zurückgenommene Marke, die schon eingelesen ist,
  bleibt im Speicher (der Agent verwirft sie mit `erledigt --verworfen`). `nochmal_lesen` hat keinen mechanischen Schritt (eine neue
  Lesung kostet Geld). Getestet ohne Browser (Zeichenketten der Seite, Format als Vorlage); einmal von Hand in Chrome ohne Kopf geprüft.
- Batch-Modus: nicht gebaut ist ein Batch für den Eingang (`eingang`, `dokumente intake`) und für `dokumente einstufen`.
