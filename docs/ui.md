# Unterlagen im Browser (`papierkram ui`)

`papierkram ui` startet eine kleine **lokale, nur lesende** Webseite über das Dokumentenarchiv
(`docs/archiv.md`). Die Seite heißt „Unterlagen“. Code: `src/papierkram/ui/` (Server, Routen, `page.html`), die
Abfragen stehen im Modul `documents`. Das Modul `ui` hat keine eigenen Tabellen und keine Migration; es liest nur
über Klassen von `documents`. Geschrieben wird nur beim Start: wie jedes Kommando öffnet `ui` die Datenbank
`daten/finanz.db` (offene Migrationen werden dabei angewandt) und frischt einmal den Index des Archivs auf (die
Tabellen `document*` in `daten/finanz.db`, aus den Begleitdateien; siehe „Beim Start und danach“), dazu schreibt es
ins Log `daten/papierkram.log`. Danach ändert die Seite nichts, weder in der Datenbank noch unter `daten/`;
Begleitdateien und Originale ändert sie nie.
Wie ein Dokument überhaupt ins Archiv kommt, zeigt die Erklärseite `docs/ablauf.html` (Doppelklick, ohne Netz).

## Was Gunnar dort tut

| Ansicht | Zweck |
|---|---|
| Übersicht | Zahlen (Papiere, Dateien, Fassungen, Seiten), Papiere je Jahr, Schlagwort, Absender, Akte und Herkunft, die zuletzt eingegangenen Papiere, die nächsten offenen Einträge, Kosten der Transkription; „Bestand und Qualität“: Ringdiagramme nach Kategorie (nach Anzahl und gewichtet nach Wichtigkeit), Verteilung der Wichtigkeit und Qualitätsbalken (Abschrift, nur lokal, Einstufung, Scan-Hinweise), alle anklickbar als Listenfilter (siehe „Bestand und Qualität“) |
| Suche | Volltext und Schlagwörter wie `dokumente suche`, dazu Filter (Schlagwort, Akte, Absender, Jahr oder Zeitraum, Herkunft, nur mit Frist, nur mit Handlungsbedarf, Status), Sortierung, Seiten |
| Dokument | Angaben, Abschrift (gelesen oder roh; beim Mail-Schriftwechsel, `endung` `mailtext`, bleiben die Zeilenumbrüche der Absätze erhalten, „Rohtext“ unverändert), Original daneben (PDF, Bild, Text; jede andere Dateiart nur als Download, siehe Sicherheit), Herkunft, Fassungen, „Gehört zusammen (dieselbe Mail)“ (Mail-Schriftwechsel und seine Anhänge, in beide Richtungen; leer = nichts angezeigt), Einträge zu Fristen, Verknüpfungen mit Buchungen |
| Bereich (Scan-Stapel) | in der Liste und im Dokument: die Zeile „Bereich V1 Vogler Ordner“ (bzw. „Bereich offen“) und der Scan-Hinweis eines Dokuments aus `papierkram scan lauf` (`docs/scan.md`); Filter „Bereich (Trennzettel)“ mit den vorhandenen Kürzeln und „offen“, Herkunft „Scan-Stapel“ (`/api/filter`: `bereiche`, `bereich_offen`). Geändert wird nichts: das Korrigieren (`dokumente bereich`, `scan …`) bleibt im Terminal |
| Einstufung | in der Liste „W8“ und der Kategorietitel, im Dokument die Zeilen „Wichtigkeit“ und „Kategorie“ mit Urheber (Modell, geschätzt, von Hand); Filter „Wichtigkeit ab“ (1 bis 10) und „Kategorie“ (Haupt- oder Unterkategorie aus `regeln/einstufung.toml`), Sortierung „Wichtigkeit, wichtigste zuerst“ (`/api/filter`: `kategorien`; Papier-JSON: `wichtigkeit`, `kategorie`, `unterkategorie`, `kategorie_titel`; `docs/archiv.md` „Einstufung“). Geändert wird nichts: Setzen (`dokumente einstufung`) und Einstufen (`dokumente einstufen`) bleiben im Terminal |
| Fristen | dieselbe Liste wie `dokumente fristen` (`alle`, `stichtag`) |
| Mögliche Dubletten | vorhandene Fassungen und ungültige Verknüpfungen sofort; mögliche und sichere Paare nach „Jetzt berechnen“ |
| Nicht aufgenommen | Probleme des Index vom Start und die Liste der Quellen, die nicht ins Archiv kamen (gescheitert nach Grund; bewusst ausgelassene zugeklappt), Filter nach Grund und Quelle, Seiten |

Geändert wird hier nichts: Wo eine Handlung nötig ist, zeigt die Seite den Befehl zum Kopieren (z. B. für
Dubletten); getan wird er im Terminal.

## Start

```
papierkram ui [--port N] [--kein-browser] [--verknuepfung [--verknuepfung-ordner ORDNER]]
```

| Option | Wirkung |
|---|---|
| `--port N` | fester Port (0 bis 65535); Standard: ein freier. Belegt: Fehler mit Hinweis |
| `--kein-browser` | den Browser nicht öffnen, nur die Adresse nennen |
| `--verknuepfung` | legt die Verknüpfung `Unterlagen.lnk` an und beendet sich; startet keinen Server |
| `--verknuepfung-ordner ORDNER` | mit `--verknuepfung`: in diesen Ordner statt auf den Desktop (ohne `--verknuepfung`: Fehler) |

Das Kommando gibt (nach einem eventuellen Hinweis zum Index) die Adresse aus, mit dem Zugangs-Token:
`http://127.0.0.1:<port>/?t=<token>`, öffnet sie im Standardbrowser (ein Browser, der nicht startet, ist kein
Fehler) und läuft bis **Strg+C** oder bis das Fenster geschlossen wird (Exit-Code 0, „die Unterlagen-Seite ist
beendet“). Der Token ist je Start neu; eine alte Seite meldet danach „Sitzung beendet“.

**Starter:** `unterlagen.cmd` im Repo-Wurzelverzeichnis wechselt ins Repo und ruft `.venv\Scripts\papierkram.exe ui`
mit allen Argumenten auf; bei einem Fehler bleibt das Fenster mit „pause“ offen. `.gitattributes` hält die Datei
auf CRLF. **Per Symbol:** `papierkram ui --verknuepfung` schreibt `Unterlagen.lnk` (Ziel `unterlagen.cmd`,
Arbeitsordner das Repo) auf den Desktop des Benutzers (`GetFolderPath('Desktop')`) bzw. in den Ordner der Option,
zuerst als `temp_Unterlagen.lnk`, dann atomar umbenannt; ein vorhandenes `Unterlagen.lnk` wird ersetzt. Das geht nur
unter Windows (ein PowerShell-Aufruf über `WScript.Shell`, 60 s Frist) und braucht den Starter; sonst ein Fehler
mit Grund. Ein Doppelklick auf das Symbol startet die Seite wie der Befehl.

## Beim Start und danach

1. **Index einmal auffrischen**, wie jedes lesende Kommando (`ArchiveSession`), und die Probleme merken. Hält ein
   Archivlauf die Laufsperre (`ArchiveRunLock.holder`, `docs/archiv.md`), unterbleibt das: Das Auffrischen
   hasht jede Begleitdatei unter der Schreibsperre und könnte einen bezahlten Eingangsschritt mit „database is
   locked“ scheitern lassen. Die Seite zeigt dann ein Banner mit dem Lauf. Ebenso, wenn ein anderes Kommando die
   Datenbank länger als die Wartezeit hielt („nach dessen Ende neu starten“). Eine verwaiste Sperre zählt nicht.
2. Der Schlagwort-Katalog wird geprüft (ein kaputter stoppt den Start mit seiner Meldung) und je Anfrage neu
   geladen: Eine Änderung an `regeln/tags.toml` gilt bei der nächsten Anfrage.
3. Die Verbindung des Kommandos wird geschlossen. **Jede Anfrage öffnet ihre eigene nur lesende Verbindung**
   (`mode=ro` und `query_only`, `ArchiveReader`) und schließt sie vor der Antwort; nichts wird zwischen Anfragen
   gehalten. Ein paralleles `papierkram`-Kommando (Eingang, `tag`, …) wird nicht blockiert (WAL: Leser sperren den
   Schreiber nicht).

**Neues und Geändertes:** Was ein anderer Lauf in den Index schreibt (Eingang, `tag add`, Dubletten verknüpfen),
zeigt die Seite beim nächsten Laden der Ansicht; sie lädt sich nicht von selbst neu (nur die Berechnung der
Dubletten wird alle 1,5 s abgefragt). **Neustart** braucht es, wenn Gunnar eine Begleitdatei von Hand im Editor
geändert hat (der Index lebt von den Dateien, aufgefrischt wird nur beim Start) oder der Start den Index nicht
auffrischen konnte (Banner). Der Index-Stand steht in der Fußzeile.

## Sicherheit

Die Seite zeigt vertrauliche Papiere; jeder Punkt gilt für jede Antwort, auch Fehler und das Original.

- **Nur lokal:** der Server bindet `127.0.0.1` (nie eine andere Adresse); unter Windows `SO_EXCLUSIVEADDRUSE`, kein
  anderer lokaler Prozess kann denselben Port belegen.
- **Token:** `secrets.token_urlsafe(32)` je Start, als Query `t` oder Header `X-Archiv-Token`; jeder mitgesendete
  Wert muss stimmen (konstante Vergleichszeit). Ohne Token 403, auch für `/` und `/original/…`. Der Token steht
  nie im Log (Anfragen werden ohne Query und nur auf Debug-Stufe protokolliert).
- **Host-Prüfung:** genau ein `Host: 127.0.0.1:<port>` (gegen DNS-Rebinding), sonst 403.
- **Nur GET:** jede andere Methode 405 mit `Allow: GET` (erst nach Host und Token). Die Anfragezeile muss ein
  reiner Pfad sein; ein prozentkodierter Pfad (`%`) ist 404, ein unbekannter Parameter oder ein einfacher, der doppelt vorkommt, 400; höchstens
  64 Query-Felder. Es wird nie eine Datei nach einem Pfad der Anfrage geöffnet.
- **Kein CORS:** nie ein `Access-Control-…`-Header; `Cross-Origin-Resource-Policy` und `Cross-Origin-Opener-Policy`
  je `same-origin`, `Cache-Control: no-store`, `nosniff`, `Referrer-Policy: no-referrer`.
- **Originale nur über die id:** 64 Hex-Zeichen → Index → `DocumentStore.original_file` (aufgelöst, innerhalb des
  Archivordners, nie eine Begleitdatei); sonst 404. Typ aus fester Erlaubnisliste (`OriginalFile.TYPES`: pdf, jpg, jpeg, png, txt: inline; bewusst
  nicht aus der Dateityp-Tabelle `FileTypes` abgeleitet): **alles andere** - auch html, xml, svg, docx, xlsx, ics, csv, zip -
  nie inline, sondern als Download (`application/octet-stream`, `Content-Disposition: attachment`, `nosniff`, die
  CSP der Originale); Dateiname im Header bereinigt. Die Seite zeigt für so ein Original keinen Rahmen, kein Bild und
  keinen Link „in neuem Tab“, sondern „<Dateiart> (<endung>): Das Original wird nicht im Browser angezeigt. Die Abschrift
  zeigt den Inhalt.“ mit dem Link „Original herunterladen“; die Ansicht öffnet dann auf der Abschrift. Die Dateiart
  kommt als `dateiart` aus `FileTypes.of(name).label`, `anzeigbar` (bool) aus der Erlaubnisliste.
- **CSP je Antwort:** Seite `default-src 'none'`, Skript und Stil nur mit dem Nonce dieser Antwort (je Antwort neu),
  Bilder, Rahmen und `fetch` nur `'self'`, `base-uri` und `form-action` `'none'`, `frame-ancestors 'none'`;
  JSON und Text `default-src 'none'`; Originale `default-src 'none'; frame-ancestors 'self'` (nur die Seite
  darf sie einbetten).
- **Dokumentinhalt ist nicht vertrauenswürdig:** Abschriften und Felder kommen als JSON-Text; die Seite rendert
  Markdown mit einem eigenen sicheren Renderer und baut nie HTML aus Daten (`tests/ui/test_page.py` verbietet
  `innerHTML` & Co., Inline-Stile, Ereignis-Attribute und fremde Quellen).
- **Fehler:** ein Fehler in einer Route ist ein 500 mit allgemeinem Text, der Traceback nur im Log; die Antworten
  nennen keine Pfade und keine Technik. HTTP/1.0, eine Anfrage je Verbindung.
- **Grenzen:** `q` höchstens **200 Zeichen** und höchstens **12 verschiedene Wörter** (je 400 mit deutschem Text; die
  Wortgrenze gilt auch für `dokumente suche`, `docs/archiv.md`). Die Datenbankarbeit einer Anfrage höchstens **5 s**
  (`QueryDeadline`: SQLite bricht die Anweisung ab, 503 mit Text „Die Anfrage dauert zu lange …“; die Berechnung der
  Dubletten hat keine Frist, ist aber abbrechbar). Ausschnitte der Suche bekommen davon höchstens **3 s**
  (`snippet_seconds`): danach kommen die übrigen Treffer ohne Ausschnitt (`"ausschnitt": null`). Höchstens
  **32 Anfragen gleichzeitig** (`LocalServer.MAX_ACTIVE`): die 33. bekommt sofort ein 503 „zu viele Anfragen“. Der
  Kopf einer Anfrage muss binnen **10 s** vollständig sein (`RequestHeadReader`), sonst wird die Verbindung ohne
  Antwort geschlossen. Das Schreiben der Antwort ist je Senden auf 30 s begrenzt, nicht insgesamt.

## Routen

Alle GET, alle mit Token. Ein Parameter, den eine Route nicht nennt, ist 400. Die JSON-Form steht in der
jeweiligen Klasse unter `src/papierkram/ui/routes/`; Schlüssel deutsch, Fehler als `{"fehler": "<Text>"}`.

| Pfad | Parameter | Antwort |
|---|---|---|
| `/` | – | die Seite (`PageRoute`, `page.html`) |
| `/api/app` | – | Titel, heute, Bereiche in Reihenfolge, Index-Stand, `nicht_aufgenommen: {gescheitert: n}` für die Zahl am Reiter (`null`, solange es die Liste in der Datenbank noch nicht gibt) (`AppRoute`) |
| `/api/uebersicht` | – | Zahlen, Verteilungen, neueste Papiere, „zu tun“, Kosten (`OverviewRoute`) |
| `/api/filter` | – | alle Auswahlwerte der Filter mit Anzahl Papiere, u. a. `kategorien` und `merkmale` (je Qualitätsmerkmal `{merkmal: 'abschrift:kopf', gruppe, titel, anzahl}`, genau der Wert für `merkmal` von `/api/dokumente`) (`FilterRoute`) |
| `/api/statistik` | – | der Bestand in Zahlen für die Diagramme der Übersicht: `papiere`, `kategorien` (mit Wichtigkeitssumme und Unterkategorien), `kategorie_abweichend`, `merkmale`, `nicht_aufgenommen`, `seiten` (`StatisticsRoute`, JSON-Form in `statistics_json.py`) |
| `/api/dokumente` | `q`, `tag` (mehrfach, UND), `akte`, `absender` (Schlüssel aus `/api/filter`), `jahr`, `von`, `bis` (JJJJ-MM-TT), `herkunft` (`mail`, `datei`, `eingang`, `scan`, `ohne`), `bereich` (Kürzel eines Trennzettels, z. B. `V1`, oder `offen`: Zettel noch nicht gescannt), `frist=1`, `zu_tun=1`, `wichtig_ab` (1 bis 10: Wichtigkeit mindestens), `kategorie` (`haupt` oder `haupt/unter`, Schlüssel aus `/api/filter` `kategorien`; eine Hauptkategorie schließt ihre Unterkategorien ein; unbekannt: 400), `merkmal` (Qualitätsmerkmal `Merkmal:Teil`, z. B. `abschrift:kopf`, `einstufung:ohne`, `wichtigkeit:7`, `scan:lesung_unsicher`, Werte aus `/api/filter` `merkmale`; unbekannt: 400), `status` (`offen`, `ueberfaellig`, `erledigt`), `sort` (`relevanz`, `datum_ab`, `datum_auf`, `eingang_ab`, `wichtigkeit_ab`), `seite`, `groesse` (10 bis 100, Standard 25) | eine Seite Papiere; Treffer mit `ausschnitt` (Stücke mit `treffer`-Kennzeichen) und `gefunden_in_fassung`; `suche` nennt Stufe und Hinweise zu Schlagwörtern (`DocumentsRoute`) |
| `/api/dokument/<id>` | – | eine Datei mit allem (u. a. `endung`, `dateiart`, `anzeigbar`, `mime`): Angaben, Einträge, Herkunft, Transkriptionsangaben, Papier (Hauptdokument, Fassungen), `zugehoerig` (Dokumente derselben Mail, Zeilenform wie die Fassungen), getrennt von, Verknüpfungen, Abschrift (`DocumentRoute`) |
| `/original/<id>` | – | die Bytes des Originals (`OriginalRoute`) |
| `/api/fristen` | `alle=0\|1`, `stichtag` | genau `dokumente fristen`, gleiche Reihenfolge (`DeadlinesRoute`) |
| `/api/dubletten` | – | Zustand der Berechnung, Gruppen, ungültige Verknüpfungen, Ergebnis (`DuplicatesRoute`) |
| `/api/dubletten/berechnen` | – | startet die Berechnung, falls keine läuft, Antwort wie oben (`DuplicatesStartRoute`) |
| `/api/nicht_aufgenommen` | – | Probleme des Index und die Liste „nicht aufgenommen“, vollständig (die Seite filtert und blättert selbst) (`NotFiledRoute`) |

`<id>` ist der SHA-256 (64 Hex-Zeichen), auch einer Fassung. Dokumente anderer Dateitypen (docx, xlsx, xls, pptx,
odt, csv, html, xml, ics, pkpass …) haben eine lokal ausgezogene Abschrift (`docs/archiv.md`): Tabellen als
Markdown-Tabellen, Blätter als `<!-- Blatt N: Name -->`, Folien als `<!-- Folie N -->` (der Renderer zeichnet sie wie
`<!-- Seite N -->` als Trennlinie „Blatt N: Name“ / „Folie N“), davor Zeilen `> Hinweis: …` (Zitatblock); breite
Tabellen scrollen im Textfeld waagerecht. Ohne Text ist `q` leer und die Schlagwörter sind
ein einfacher Filter; mit Text gelten die vier Suchstufen von `docs/archiv.md`, die übrigen Filter in jeder Stufe.

## Bestand und Qualität

Die Übersicht zeigt unter „Bestand und Qualität“ den Archivbestand in Zahlen (`/api/statistik`, `StatisticsJson`,
Zahlen aus `ArchiveStatistics`, aggregiert im SQL, es wird kein Dokument geladen): Ringdiagramme nach Hauptkategorie
(nach Anzahl der Papiere und gewichtet nach der Summe der Wichtigkeit, mit Unterkategorien), die Verteilung der
Wichtigkeit und Balken für die Qualitätsmerkmale. Jede Zahl trägt ihren Filter (`filter`) und ist ein Link auf die
Liste; die Seite baut nie einen eigenen Filter.

- **Gezählt wird je Papier, am Hauptdokument:** jedes Papier genau einmal, die Anteile ergeben 100 %. Fassungen
  zählen nicht doppelt.
- **Zahl = Liste:** der Filter `merkmal` von `/api/dokumente` nutzt dasselbe SQL wie die Zahlen (`PaperTraits`,
  `PaperFilter.trait`); die Zahl im Diagramm und `gesamt` der Liste sind dieselbe Anfrage. Ein Merkmal hat Werte
  `Merkmal:Teil`; eine Aufteilung bekommt den Auffangteil `sonstige` (nur gezeigt, wenn er Papiere hat), so fällt kein Papier heraus.
- **Kategorie:** der Filter `kategorie` findet jede Datei des Papiers, nicht nur das Hauptdokument. Hat eine Fassung
  eine andere Kategorie als das Hauptdokument, steht das Papier in der Liste unter beiden, die Zählung nennt es nur
  unter der des Hauptdokuments (`kategorie_abweichend` in `/api/statistik`: Zahl solcher Papiere). Papiere ohne
  Kategorie stehen als „ohne Einstufung“ (Filter `merkmal=einstufung:ohne`).
- **Merkmale** (`PaperTraits`):
  - `abschrift`: `api` von der API abgeschrieben; `kopf` lokal gelesen (Office, CSV, HTML, Mailtext …), die API
    füllte nur den Kopf; `lokal` nur lokal gelesen, kein API-Aufruf; `ohne` lokal abgelegt ohne Abschrift;
  - `nur_lokal`: `ja` = nie an die API (`nur_lokal` der Begleitdatei), `nein`. **Der Grund** (Ordner `lokal/`,
    `--lokal`, privater Name, zurückgehalten) steht nicht in der Begleitdatei und wird deshalb nicht gezeigt;
  - `einstufung`: `ohne` (keine Kategorie), sonst wer sie setzte: `hand`, `api` (Modell), `geschaetzt` (Schätztabelle);
    eine Wichtigkeit allein zählt nicht als eingestuft;
  - `wichtigkeit`: `1` bis `10` oder `ohne`;
  - `scan` (nur Papiere aus Scan-Stapeln, ein Papier kann mehrere Hinweise haben): `lesung_unsicher`, `drittlesung`
    (per Drittlesung geklärt), `gruppierung_unsicher`, `fehlende_seiten`, `privater_name`, `gesperrt`, dazu
    „Bereich offen“ (Trennzettel fehlt, Filter `bereich=offen`).
- **Nicht aufgenommen:** je Grund die Zahl der Quellen (`nicht_aufgenommen` in `/api/statistik`, wie `NotFiledSources.summary`);
  der Link geht auf die Ansicht „Nicht aufgenommen“.
- **Seitenabrechnung der Scan-Stapel** (`seiten`, `ScanBalance`): dieselbe Rechnung wie der Abschnitt „Ordnung“ von
  `papierkram scan stand` (`docs/scan.md`), auch die Seiten der von Gunnar aus dem Archiv entfernten Dokumente (`entfernt`,
  `entfernte_dokumente`; kein Fehler), so dass die Klassen genau `seiten` ergeben; `null`, wo es keinen Scan-Speicher gibt.

## Mögliche Dubletten

Das Berechnen ist teuer (Vorprüfung aller Paare, dann Textvergleich der Kandidaten) und deshalb **nur auf Anfrage**
(„Jetzt berechnen“), nie beim Laden einer Seite: `DuplicatesJob` rechnet in einem Hintergrund-Thread mit eigener
nur lesender Verbindung, immer nur eine Berechnung, mit Fortschritt („n Paare vorgeprüft“, dann „n von m Texten
verglichen“). Wie lange es dauert, hängt von der Größe des Archivs und seinen Abschriften ab und kann bei einigen hundert Papieren
auf echten Daten Minuten dauern (Messung des Auftraggebers); die Seite zeigt den Fortschritt, das Ergebnis die Dauer. Das Ergebnis liegt **nur im Speicher** zusammen mit dem Index-Stand (`veraltet`, wenn der Index sich
danach änderte) und geht beim Beenden verloren; beim Beenden wird eine laufende Berechnung abgebrochen. Ein Fehler
wird `fehler` mit allgemeinem Text, Einzelheiten im Log. Der Kern ist `VersionListing.report` (`docs/archiv.md`).
Verknüpft oder getrennt wird mit den heutigen Kommandos, die die Seite je Paar anzeigt:
`papierkram dokumente dubletten verknuepfen <haupt> <fassung>` und `… trennen <a> <b>`; `a` ist die Datei, die nach
der Regel von `MainChoice` Hauptdokument würde.

## Nicht aufgenommen

Zwei Teile. Erstens die **Probleme des Index** vom Start (`ArchiveProblem`: Art, Pfad, Text; zuerst die, die ein
Dokument aus dem Index halten: unlesbare Begleitdatei, Kennung, doppelt, Name, Original ohne Begleitdatei oder umgekehrt). Zweitens die Liste der **Quellen, die nicht ins
Archiv kamen** (`docs/archiv.md`, „Nicht aufgenommen“): `NotFiledSources` liest sie über `NotFiledListing`
(Modul `documents`) auf der nur lesenden Verbindung der Anfrage, die Frist von 5 s gilt. Gezeigt wird, was Läufe von
`dokumente intake`, `mails`, `mailtexte`, `uebernehmen` und `akten add` geprüft und nicht abgelegt haben; was seither auf irgendeinem Weg ins Archiv
kam, blendet das Lesen aus. Es sind dieselben Daten wie bei `papierkram dokumente nicht-aufgenommen --json`.

- **Antwort** `/api/nicht_aufgenommen`: `index` (Probleme) und `quellen` mit `verfuegbar` (bool), `hinweis`
  (Text oder `null`), `anzahl` (`NotFiledListing.counts`: je Art `{Grundcode: n}`), `gruende` (jeder Grund in fester
  Reihenfolge mit `grund`, `art`, `text`, `anzahl`, auch bei 0) und `eintraege`. Ein Eintrag ist, was
  `nicht-aufgenommen --json` je Eintrag ausgibt (`schluessel`, `id`, `name`, `groesse`, `typ`, `art`, `grund`,
  `grund_text`, `text`, `herkunft`, `zuerst_gesehen`, `zuletzt_gesehen`, `versuche`, `bezahlt_aufrufe`, `bezahlt_usd`)
  plus `id_kurz` (8 Zeichen), `fundort` (eine Zeile), `bezahlt_text` und `hilfe` (nur wo die Handlung sicher ist:
  `passwort`, `api_fehler`, `nicht_versucht`; sonst `null`). Reihenfolge wie beim Lesen (Art, Grund, zuletzt gesehen
  zuerst); `NotFiledJson` baut die Form.
- **Seite:** zuerst „Gescheitert / nicht möglich“, nach Grund gruppiert (Überschrift mit Zahl); je Eintrag Name, Typ,
  Größe, Kennzeichen „bezahlt: n Aufrufe, x USD“, Fundort, der Text des Laufs, gesehen von/bis, Versuche, kurze id und
  der Hinweis. Dann „Bewusst ausgelassen“: eine Zeile je Grund mit Zahl, „zeigen“ klappt einen Grund auf. Filter nach
  Grund und Quelle (Mail, Datei, Eingang); ein ausgelassener Grund als Filter klappt sich auf. Gefiltert und geblättert
  (50 je Seite) wird im Browser, der Zustand steht im Hash der Adresse (`grund`, `quelle`, `offen`, `seite` für die
  Probleme, `gseite` und `aseite`). Nur Links, keine Knöpfe, die schreiben.
- **Zahl am Reiter:** Probleme des Index plus gescheiterte Quellen (ausgelassene zählen nicht); sie wird beim Laden der
  Ansicht neu geholt.
- **Datenbank ohne Migration `0202`:** `verfuegbar: false`, `hinweis` („einmal 'papierkram dokumente nicht-aufgenommen'
  aufrufen, dann neu laden“), `/api/app` meldet `gescheitert: null`.

## Erweitern

- **Neuer Bereich:** eine neue `UiArea(key, Titel, [Routen])` in `UiSite.areas` (`ui_site.py`, die eine Stelle) mit
  eigenen `Route`-Klassen unter `routes/`: `pattern` (Regex für den ganzen Pfad, `Route.ID` für eine Dokument-id),
  `query_params` (Erlaubnisliste), `handle(request)`; dazu eine Ansicht in `page.html`. `/api/app` meldet die
  Bereiche; Router, Wache und Header ändern sich nicht. Daten nur über Klassen von `documents` (`ArchiveReader`).
- **Schreibende Aktion:** eine `Route` mit `method = "POST"` meldet ihre Methode dem Router, und die Wache
  lässt sie zu. **Vor der ersten** sind zu klären: Der Handler liest heute keinen Anfragekörper; der Token darf
  für POST nicht aus der Adresse kommen (nur Header), Origin und Content-Type sind zu prüfen; es braucht eine
  schreibende Verbindung über `ArchiveSession` und die Laufsperre; die Seite zeigt statt des Befehls einen Knopf
  (`actionSlot` in `page.html` hält den Platz). `dubletten/berechnen` ist ein GET mit Wirkung nur im Speicher.

## Tests

`tests/ui/`: echter Server auf Port 0 im Hintergrund-Thread (`ui_case.py`, roher HTTP-Client mit beliebigem Host,
Methode und Pfad), Sicherheit (`test_server_security.py`, `test_access_guard.py`), Grenzen
(`test_request_limits.py`: Frist, Kopf, 503; `test_connection_limits.py`: 32 gleichzeitige; dazu
`tests/documents/archive/test_search_limits.py`: Wörter und Ausschnittkosten), Routen und Filter
(`test_data_routes.py`, `test_routes.py`), Bestand und Qualität (`test_statistics.py`: genaue Zahlen eines kleinen Archivs, jeder Filter der Zahlen liefert dieselbe Anzahl als Liste; dazu `tests/documents/archive/test_paper_traits.py`), Start und Ende des Kommandos (`test_ui_command.py`), Index beim Start,
Dubletten, Verknüpfung (Fake-Runner; ein echter Lauf nur unter Windows, in einen temporären Ordner).
`tests/ui/demo_archive.py` (`DemoArchive(data_dir).build()`) baut ein erfundenes Archiv mit etwa 40 Papieren über die
echte Pipeline des Eingangs (Fake-Transkribierer, kein Netz); von Hand nur in einen leeren Temp-Ordner:
`python tests/ui/demo_archive.py <ordner>`. Nie gegen das echte `daten/`.

## Grenzen

- Der Token steht in der Adresse und damit in der Adressleiste und im Verlauf des Browsers, solange der Server
  läuft; er gilt nur bis zum Ende des Servers (ein Neuladen braucht die Adresse mit `?t=`).
- `/favicon.ico` bekommt 403 (jede Anfrage braucht den Token): Rauschen in der Browserkonsole.
- Die berechneten Dubletten gehen beim Beenden verloren.
- Kein Neuladen von selbst; von Hand geänderte Begleitdateien erst nach Neustart (siehe oben).
- `--verknuepfung` gibt es nur unter Windows. Enthält der Pfad des Ordners ein typografisches Anführungszeichen, ersetzt
  `WScript.Shell` beim Speichern das Zeichen, PowerShell meldet „Ordner nicht gefunden“, und das Kommando zeigt das
  als Fehler an (kein Eintrag wird angelegt).
- Ein Ausschnitt fehlt, wenn er zu teuer wäre oder das Zeitbudget der Seite aufgebraucht ist (siehe Sicherheit,
  Grenzen; `docs/archiv.md`, Suche).
- Nur lesen: Verknüpfen, Trennen, Schlagwörter und Akten ändern bleiben im Terminal.
- Der Stand `index_stamp` (Zahl, höchste Zeile, jüngster Index-Zeitpunkt) kann eine Änderung in derselben Sekunde
  übersehen; `veraltet` ist ein Hinweis, kein Beweis.
