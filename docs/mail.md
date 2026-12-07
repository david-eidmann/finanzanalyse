# Mail-Modul (`papierkram mail …`)

Gunnar führt keine Ablage – Policen, Beitragsanpassungen, Rechnungen, Kündigungsfristen,
Bank- und Depotpost liegen in Thunderbird. Das Modul macht diese Post durchsuchbar und zieht
Mails und Anhänge gezielt heraus. Code: `src/papierkram/mail/`, Tests: `tests/mail/`,
Skill: `.claude/skills/mails/SKILL.md` (`/mails`).

## Wie der Index funktioniert

- **Quelle:** das Thunderbird-Profil, nur lesend. Gefunden über `settings.toml`
  (`[mail] thunderbird_profile = "<Pfad>"`), sonst `%APPDATA%\Thunderbird\profiles.ini`: das
  Profil, das ein `[Install…]`-Abschnitt als `Default` nennt (das startet Thunderbird wirklich),
  danach ein `[Profile…]` mit `Default=1`. Konten kommen aus `prefs.js` (`directory`,
  `directory-rel`) plus alle Ordner unter `ImapMail/` und `Mail/`. Ein Postfach ist eine Datei
  mit `<name>.msf` daneben oder ohne Endung; Unterordner (`.sbd`) werden zu `INBOX/Sent` usw.
  Konto = Verzeichnisname (`imap.web.de`), nie die Mailadresse.
- **Ziel:** `<Datenverzeichnis>/mail_index.db`, eigene SQLite-Datei, **reiner Cache**: nicht in
  `finanz.db`, nicht im Backup, jederzeit mit `papierkram mail index --rebuild` neu aufbaubar.
  Eigenes kleines Schema mit eigener Versionsnummer (`MailIndexSchema.VERSION`); weicht sie ab,
  wird der Index verworfen und neu gelesen (nur die Prüfmarke von `/mails` bleibt erhalten).
- **Tabellen:** `mbox_file` (Postfachdatei und Buchführung), `message` (eine Zeile je Mail,
  dedupliziert über die Message-ID: Absender, Empfänger, Betreff MIME-dekodiert, Datum in
  Ortszeit, Größe, Finanzbewertung, ggf. Lesefehler), `copy` (jeder Ablageort: Datei,
  Byte-Offset, Länge, Lösch-Markierung), `attachment` (Name, Typ, Größe), `message_fts`
  (FTS5 über Betreff, Absender, Anhangnamen und Text, Umlaute/Akzente egal), `meta`.
- **Lesen:** die mbox wird blockweise gelesen (8 MiB), nur die aktuelle Mail liegt im Speicher.
  Trenner ist Thunderbirds `From - Tue Nov 26 10:00:00 2026` oder eine klassische
  `From …`-Datumszeile nach einer Leerzeile; `>From ` im Text ist kein Trenner (beim Export als
  `.eml` wird die Maskierung zurückgenommen). Text: `text/plain`, sonst HTML in Text
  umgewandelt, je Mail höchstens 50 000 Zeichen im Index. Unbekannte oder falsche Zeichensätze
  und rohe 8-Bit-Kopfzeilen fallen auf UTF-8/cp1252 zurück.
- **Inkrementell:** je Datei merkt sich der Index Größe, Änderungszeit, den Offset der zuletzt
  gelesenen Mail und Prüfsummen über deren Anfang und den Anfang der Datei.
  - unverändert → übersprungen (zweiter Lauf über 10 GiB: unter 1 s);
  - angehängt → nur ab der letzten Mail gelesen (die noch einmal, sie könnte halb geschrieben
    gewesen sein); die Lösch-Markierungen der bekannten Mails werden neu gelesen, denn
    Thunderbird schreibt `X-Mozilla-Status` an Ort und Stelle um;
  - komprimiert/neu geschrieben (Prüfsumme passt nicht, Datei kürzer) → die Ablageorte dieser
    Datei werden verworfen und die Datei neu gelesen; schon bekannte Mails werden dabei nur an
    der Message-ID erkannt, nicht neu zerlegt;
  - Datei verschwunden → ihre Ablageorte fallen weg; Mails ohne Ablageort werden gelöscht.
- **Gelöscht:** Bit `0x0008` in `X-Mozilla-Status` (in Thunderbird gelöscht, bis zum
  Komprimieren noch in der Datei). Solche Mails bleiben im Index, die Suche blendet sie aus
  (`--deleted` zeigt sie).
- **Fehler:** eine nicht lesbare Mail wird mit Fehlertext vermerkt und gezählt, der Lauf geht
  weiter. Alles andere (Profil fehlt, Regeldatei kaputt) bricht mit klarer Meldung ab.
- **Thunderbird darf laufen.** Das Profil wird nie beschrieben. Ein Lauf schreibt in
  Transaktionen (alle 500 Mails); ein abgebrochener Lauf setzt beim nächsten Mal fort.

## Kommandos

| Kommando | Zweck |
|---|---|
| `papierkram mail index [--rebuild] [--reclassify] [--quiet]` | Index aktualisieren; `--reclassify` wendet nur die Regeln neu an |
| `papierkram mail search [Wörter] [Filter] [--json]` | Suche, neueste zuerst, Tabelle oder JSON |
| `papierkram mail show <ID> [--max-chars N]` | Kopf, Anhänge und Text einer Mail |
| `papierkram mail extract <ID>… [--eml] [--attachments] [--type pdf] [--target DIR]` | Mail als `.eml` und/oder Anhänge schreiben |
| `papierkram mail status` | Umfang je Konto, letzter Lauf, letzte Prüfung |
| `papierkram mail checked [--at …] [--show]` | Prüfmarke setzen (für `--new` und `/mails`) |

Filter von `search`: Wörter (alle müssen vorkommen, `Wort*` = Wortanfang), `--fts` (eigener
FTS5-Ausdruck, z. B. `'"DA-X 1818" OR generali'`, Spalten `subject: sender: attachments: body:`),
`--from`, `--subject`, `--since/--until JJJJ-MM-TT`, `--account`, `--folder`,
`--has-attachment`, `--type pdf`, `--finance`, `--class versicherung`, `--level hoch`,
`--new` (seit `mail checked`), `--deleted`, `--limit` (Standard 50). `--json` liefert je Treffer
ID, Datum, Konto/Ordner, Absender, Betreff, Anhänge, Finanzklasse, Grund und Signale sowie `to_addrs`
(Empfänger, An und Cc, als ein Text `a@b, c@d`).

`extract` schreibt nach `<Datenverzeichnis>/inbox/mail/<ID>/` (oder `--target/<ID>/`):
`message.eml` und die Anhänge unter ihrem (für Windows bereinigten) Namen, jede Datei mit
`<datei>.json` daneben: `index_id`, `message_id`, `date`, `from`, `subject`, `account`,
`folder`, `original_name`, `content_type`, `size`, `sha256`, `finance_class`. Ohne `--eml` und
`--attachments` wird beides geschrieben. Ablegen macht ein anderes Modul: `papierkram dokumente intake <pfad>` erkennt
einen Mailanhang (Datei in `inbox/mail/<ID>/` mit JSON daneben), nimmt Datum und Titelvorschlag aus dem
JSON, legt ihn ins Dokumentenarchiv und entfernt danach das JSON; `papierkram akten add --from-inbox` funktioniert
weiter und legt ebenfalls ins Archiv ab (`docs/archiv.md`).

**Der Ein-Schritt-Weg:** `papierkram dokumente mails` macht beides auf einmal. Es wählt Mails mit denselben Filtern
wie `search` (`--ids` für genau diese Mails), zieht deren Dokument-Anhänge (Standard: PDF, `.txt`, Office-Dateien,
Tabellen, HTML und ZIP-Archive der finanzrelevanten Mails, die Typentabelle steht in `docs/archiv.md`; `--bilder` auch
JPEG/PNG; eine Mail wird gewählt, wenn ein Anhang gewollt, Beipack oder von nicht unterstütztem Typ ist oder ein nicht verlangtes Bild von mindestens `--bild-min-kb` hat: es steht dann als `bild` auf der Liste, die Mail wird nicht gelesen) in einen eigenen Zwischenordner `inbox/mail/_archivlauf/<ID>/`
und legt sie durch die Pipeline des Archivs ab; die Herkunft (Absender, Betreff, Anhang, Message-ID) steht
danach in der Begleitdatei. Zuerst `--dry-run`: Vorschau mit Seiten, geschätzten Kosten und den häufigsten
Absender-Domains, nichts wird gesendet und nichts abgelegt; aufgefrischt wird nur die Liste „nicht aufgenommen“, auf
der jeder ausgelassene Anhang einer gewählten Mail (Absender, Bild, Beipack, keine Unterlage, anderer Typ) und jede nicht lesbare Mail mit Grund steht
(`papierkram dokumente nicht-aufgenommen`). Ein echter Lauf schickt die Dokumente an die Claude-API und kostet
Geld (`--budget USD` als Deckel). Absender lassen sich auslassen (`--ohne-absender`, `regeln/archivquellen.toml`).
Der Mail-Index wird nur gelesen. Alles Weitere: `docs/archiv.md`, Abschnitt „Mail-Anhänge ablegen“.

**Der Ein-Schritt-Weg für Mail-Texte:** `papierkram dokumente mailtexte` legt nicht die Anhänge, sondern den Schriftwechsel selbst
ab: Es liest den ganzen Index über `MailCatalog`, wählt die Mails nach `regeln/mailtexte.toml` (Betreff-Arten und
`[korrespondenten]`) und Gunnars Korrespondentenliste (`[mailtexte] korrespondenten` in settings.toml, Absender oder
Empfänger; `von:` vor dem Eintrag: nur als Absender), fasst sie zu Gesprächen
zusammen und legt jedes Gespräch als ein Dokument ins Archiv (Mails werden dafür über `MessageReader`/`MessageParser`
gelesen, der Index nur gelesen). Zuerst `--dry-run`; ein echter Lauf schickt die Lesefassungen an die Claude-API und kostet
Geld, Gunnars Wort vorausgesetzt. Mails von oder an gemeinsame Postfächer (`[mail] ohne_adresse`) legt weder dieses noch
`dokumente mails` je ab; ebenso keine Mail, deren **jede** Kopie in einem Ordner ohne Post liegt (`[mail] ohne_ordner` in
`regeln/archivquellen.toml`: Entwürfe, Vorlagen, Postausgang - der Webmailer speichert beim Schreiben Zwischenstände als
eigene Mails mit eigener Message-ID im Entwurfsordner; maßgeblich sind die `places` des Index, eine Kopie in `Sent` oder
`INBOX` hält die Mail drin). Papierkorb und Spam stehen bewusst nicht in der Liste (dort liegt empfangene Post). Namen aus Gunnars `[privat] nur_lokal` (settings.toml) halten Gespräche und Anhänge nur lokal (Anhänge: nach dem Dateinamen). Der Text geht pseudonymisiert hinaus (Namen, Adressen, Nummern als Platzhalter; Liste `[pseudonym]` in settings.toml); der Schalter `[pseudonym] familiengespraeche_zur_api` lässt Gespräche mit privatem Namen so über die API laufen, `dokumente mailtexte --namen-nachholen` holt schon lokal abgelegte nach. Auswahl, Gespräche, Zurückhalten, Kosten: `docs/archiv.md`, Abschnitte „Mail-Texte als Dokumente“, „Private Namen“ und „Pseudonymisierte Textaufrufe“.

**`MailCatalog`** (`mail/mail_catalog.py`) ist die öffentliche Klasse, die den **ganzen** Index auf einmal liest, für Module
außerhalb von `mail/` (kein SQL außerhalb des Moduls): `MailCatalog(index).entries()` liefert je Mail ein `MailCatalogEntry`
(frozen; `id`, `message_key`, `date`, `from_name`, `from_addr`, `from_domain`, `to_addrs` (An und Cc), `subject`,
`attachment_count`, `finance_class`, `places` = (Konto, Ordner) der Kopien, `deleted` = jede Kopie gelöscht,
`parse_error`), `.entry(id)` genau eine; eine einzige Abfrage über alle Mails (rund 10 s mit der Auswahl für 54.000 Mails).

## Regeldatei (Finanz-Vorfilter)

`src/papierkram/mail/finance_rules.toml` – eine Datei, frei editierbar, Format im Kopf der
Datei erklärt. Eigene Datei statt dieser: `[mail] finance_rules = "<Pfad>"`.

- Klassen (`versicherung`, `bank`, `depot`, `energie`, `telekom`, `steuer`, `vertrag`) mit
  Absender-Domains und Stichwörtern; Punkte für Domain (4, bei `vertrag` nur 2: Händler und
  Plattformen zählen nur mit Stichwort), Stichwort im Betreff (3), im Anhangnamen (2), im Text (1).
  Ab 3 Punkten „mittel“, ab 6 „hoch“. Stichwort = ganzes Wort, `Wort*` = Wortanfang.
- `[exclude]`: Absender, die nie zählen (GitHub, LinkedIn, …), Betreffwörter mit Abzug
  (Newsletter, Gutschein, …).
- `[signals]`: `preis` (Beitragsanpassung, Preiserhöhung, …) und `frist` (Kündigungsfrist,
  fällig, …) – Hinweise für den Bericht, unabhängig von der Klasse.
- Ergebnis je Mail im Index: `finance_class`, `finance_level`, `finance_score`,
  `finance_reason` (z. B. `Absender generali.de; Betreff: Beitragsanpassung*`),
  `finance_signals`. `FinanceRuleSet.domain_class(domain)` gibt die Klasse einer Domain zurück, die allein schon eine
  Finanzmail macht (`domain_weight` ≥ `min_score`, nicht ausgeschlossen); `dokumente mailtexte` nutzt sie für die
  Empfänger von Gunnars eigenen Mails (`docs/archiv.md`, „Mail-Texte als Dokumente“). Nach einer Änderung der Datei bewertet der nächste `mail index` alle Mails
  neu (Prüfsumme der Datei in `meta`, ca. 20 s für 54 000 Mails, ohne die Postfächer zu lesen).

## Erster echter Lauf (27.11.2026, Gunnars Profil)

35 Postfachdateien, 10,4 GiB, 358 s; zweiter Lauf ohne Änderung 0,3 s. 54 323 Mails
(55 171 Ablageorte), 17 765 Anhänge, keine unlesbar, Index 320 MiB. Je Konto: web.de 29 033,
gmx 9 415, strato 6 604, your-server.de 4 695, t-online 3 660 + 1 040 (zweites Konto, nur
Gesendet). Vorfilter: 4 778 finanzrelevant (717 „hoch“), 920 davon mit PDF-Anhang; zuletzt
rund 45 neue Kandidaten im Monat. Probe: `--fts '"DA-X 1818"'` findet 12 Mails der Generali-Kfz-
Korrespondenz 2024–2026; alle 13 PDFs der früheren Akte `versicherung/generali_kfz` (damals unter `akten/…/dokumente/`) sind als Anhänge
im Index (Suche nach generali/dvag/VSNR mit `--type pdf`).

## Grenzen

- Nur mbox-Speicher (Thunderbird-Standard); Maildir-Konten werden nicht gelesen.
- IMAP-Ordner enthalten nur, was Thunderbird offline vorhält; was nur auf dem Server liegt,
  fehlt. Der Index sieht Thunderbird-Stand vom letzten Abgleich.
- Volltext nur über Mailtext und Anhang*namen*, nicht über den Inhalt von PDFs (dafür bräuchte
  es eine PDF-Bibliothek; Beträge und Vertragsnummern stehen oft nur im PDF).
- Die Finanzbewertung im Index sieht nur den Absender: Gunnars **gesendete** Mails (Absender = eigenes Postfach)
  bekommen nur über Stichwörter eine Klasse, `mail search --finance` findet seine Mail an einen Versicherer also oft
  nicht (`--folder Sent` mit `--fts` hilft). `dokumente mailtexte` gleicht das zur Laufzeit über die Empfänger aus.
- Die Finanzbewertung ist eine Stichwortregel: Newsletter von Banken zählen mit, ein Brief ohne
  Stichwort von unbekanntem Absender fehlt. Sie sortiert vor, sie entscheidet nicht.
- Doppelte Mails ohne Message-ID werden über Datum, Absender, Empfänger und Betreff erkannt.
- Läuft gerade eine Komprimierung, während gelesen wird, erkennt der nächste Lauf das und liest
  die Datei neu. `mail show`/`extract` prüfen vor dem Lesen die Message-ID am Offset und melden
  einen veralteten Index, statt eine falsche Mail zu liefern.
- Paketdaten: `finance_rules.toml` wird mit der editierbaren Installation (`pip install -e`)
  direkt aus `src/` gelesen; für eine normale Installation müsste `pyproject.toml` sie unter
  `package-data` aufnehmen.

## LLM-Klassifikation (Bewertung, nicht umgesetzt)

Frage: Lohnt ein zweiter Durchgang mit einem Sprachmodell über die Kandidaten des Vorfilters,
der Anbieter, Vertragsnummer, Betrag, Fälligkeits-/Kündigungsdatum herauszieht?

Mengen aus dem echten Lauf: 4 778 Kandidaten (Altbestand), durchschnittlich ~2 500 Zeichen Text
(auf 4 000 gekappt) ≈ 700 Token, mit Anweisung ≈ 1 200 Token je Mail → **≈ 5,7 Mio. Token
Eingabe**, ≈ 0,7 Mio. Token Ausgabe (kleines JSON). Laufend ≈ 45 Kandidaten im Monat
(≈ 55 000 Token). Ohne PDF-Inhalt; mit PDFs (920 Kandidaten, je PDF einige tausend Token) etwa
das Doppelte bis Dreifache.

| Variante | Was sie leistet | Kosten / Aufwand | Bewertung |
|---|---|---|---|
| **Nur Regeln** (Ist) | Klasse, Grund, Signale `preis`/`frist`; keine Felder | 0 € | gut als Vorfilter, extrahiert nichts |
| **Regeln + Claude-API-Batch** über die Kandidaten | strukturiertes JSON je Mail: Anbieter, Vertragsart, Vertrags-/Versicherungsnummer, Betrag alt/neu, Fälligkeit, Kündigungsfrist/-datum, Dokumentart, „aufheben ja/nein“ (Structured Outputs, `output_config.format`) | Altbestand mit **Claude Haiku 5.5** (`claude-haiku-5-5`, $0,10/$0,50 je Mio. Token, Batch −50 %): **≈ 0,50 $**; mit **Claude Sonnet 5.5** (`claude-sonnet-5-5`, $2/$10, Batch −50 %): **≈ 9 $**; laufend Cent-Beträge. Aufwand: `anthropic`-Abhängigkeit, Klasse `papierkram mail classify`, Ergebnistabelle im Index. | technisch passend; aber **kein `ANTHROPIC_API_KEY` gesetzt** (geprüft), und die Mailtexte gingen an die API |
| **Jev** (`api.typesafe.ai`, `jev_cli/permission_judge.py`) | Fragen nur als `noul` (Ja/Nein-Wahrscheinlichkeit) und `choice` (Wahrscheinlichkeiten über feste Kategorien) über einen `state` | könnte „finanzrelevant?“ oder eine Klasse wählen, aber **keine Freitext-Felder** (Nummer, Betrag, Datum) liefern; Client auf 12-s-Genehmigungsentscheidungen getrimmt, sperrt per `NEVER_SEND_MARKERS` Texte mit „password“, „token=“ u. ä. (in Mails häufig); Daten gingen an einen Drittanbieter | ungeeignet: ersetzt höchstens die Regeln, liefert nicht die gewünschten Felder |
| **`/mails`-Agent liest selbst** | der Claude-Code-Agent liest mit `mail show` die neuen Kandidaten, gruppiert, extrahiert Fristen/Beträge im Bericht | keine zusätzliche Abhängigkeit oder Schlüssel; ~45 Mails/Monat passen gut in eine Sitzung; Altbestand (4 778) passt nicht | für den laufenden Betrieb passend; Ergebnis ist ein Bericht, keine Tabelle |

**Empfehlung:** Regeln + `/mails`-Agent für den laufenden Betrieb (jetzt umgesetzt; ~45
Kandidaten im Monat, keine neue Abhängigkeit, kein Schlüssel). Wenn das Vertragsmodul strukturierte
Felder braucht (Beitragsverlauf, Fristen je Vertrag), als zweiter Schritt ein einmaliger
Claude-API-Batch mit Claude Haiku 5.5 über die Kandidaten des Altbestands (≈ 0,50 $, mit PDFs
wenige Dollar) – erst nach Gunnars Freigabe und mit gesetztem API-Schlüssel. Jev nicht.
