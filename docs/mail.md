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
  Einzige Ausnahme vom „nur lesend“: `mail entwurf speichern` lässt **Thunderbird selbst** einen Entwurf
  speichern (Verfassen-Fenster, Abschnitt „Entwürfe“); auch dabei schreibt Papierkram keine Datei im Profil.

## Kommandos

| Kommando | Zweck |
|---|---|
| `papierkram mail index [--rebuild] [--reclassify] [--quiet]` | Index aktualisieren; `--reclassify` wendet nur die Regeln neu an |
| `papierkram mail search [Wörter] [Filter] [--json]` | Suche, neueste zuerst, Tabelle oder JSON |
| `papierkram mail show <ID> [--max-chars N]` | Kopf, Anhänge und Text einer Mail |
| `papierkram mail extract <ID>… [--eml] [--attachments] [--type pdf] [--target DIR]` | Mail als `.eml` und/oder Anhänge schreiben |
| `papierkram mail status` | Umfang je Konto, letzter Lauf, letzte Prüfung |
| `papierkram mail checked [--at …] [--show]` | Prüfmarke setzen (für `--new` und `/mails`) |
| `papierkram mail entwurf speichern --konto K --an ADR… --betreff B --text DATEI [--anhang PFAD…] [--trotzdem] [--dry-run]` | Entwurf über Thunderbirds Verfassen-Fenster in den Entwurfsordner speichern und ins Entwurfsbuch eintragen; nie gesendet; danach (auch bei `--dry-run`) die alten Entwürfe dieses Ordners |
| `papierkram mail entwurf stand [<nr>] [--json]` | Index auffrischen, Zustand eines Entwurfs (ohne Nummer: der letzte): unverändert, von Gunnar bearbeitet, gesendet, nicht gefunden; nur die geänderten Sätze |
| `papierkram mail entwurf liste [--json]` | das Entwurfsbuch mit dem Zustand der letzten Prüfung (ohne neue Prüfung), danach die alten Entwürfe in den Entwurfsordnern der Konten des Buchs (Index aufgefrischt) |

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

## Entwürfe (`papierkram mail entwurf …`)

Ein Agent legt einen Mailentwurf in Thunderbirds Entwurfsordner, Gunnar liest, ändert und sendet ihn selbst. Das
Entwurfsbuch merkt sich jeden Entwurf, damit ein späterer Agent billig sieht, ob Gunnar ihn bearbeitet oder gesendet
hat, ohne den ganzen Text zu lesen. **Gesendet wird nie etwas**: es gibt keinen Sendeschritt. Code:
`src/papierkram/mail/drafts/`, Kommandos `mail/commands/mail_entwurf_*_command.py`, Tests `tests/mail/drafts/`.

**`speichern`** (`DraftSaver`):

1. **Prüfen ohne Nebenwirkung** (`plan`): Konto aus `prefs.js` (`ThunderbirdAccounts`: Konto = Verzeichnisname wie im
   Index, `--konto` darf ein eindeutiger Teil sein, z. B. `web.de`; Absender = `useremail` der ersten Identität;
   Entwurfs- und Gesendet-Ordner aus `draft_folder`/`fcc_folder`, URL-dekodiert, sonst Thunderbirds Standard
   `Drafts`/`Sent`; Konten ohne Identität wie „Lokale Ordner“ fehlen), Empfänger und Absender als einfache Adressen
   (`name@domain`, ohne Name, Komma oder Klammern), Betreff nicht leer und ohne Leerraum am Rand, Textdatei streng
   UTF-8 (ein BOM wird entfernt, CRLF zu LF) und nicht leer, Anhänge vorhanden und mit verschiedenen Dateinamen,
   dann das `-compose`-Argument (`ComposeArgument`, unten).
2. **Regel vor jedem neuen Entwurf** (`guard`): gibt es schon einen Entwurf zum selben Konto und Betreff, wird er
   zuerst geprüft (wie `stand`, mit Auffrischen des Index). Hat Gunnar ihn bearbeitet, bricht `speichern` ab und
   zeigt die geänderten Sätze – erst seine Änderungen übernehmen; `--trotzdem` speichert dennoch. Das gilt auch für
   `--dry-run`.
3. `--dry-run` hört hier auf: Vorschau (Von, An, Betreff, Zeichenzahl, Anhänge), kein Fenster, kein Buch.
4. **Der Lauf** (`save`): ist schon ein Verfassen-Fenster mit diesem Betreff offen, startet nichts (zwei wären nicht
   zu unterscheiden). Sonst wird der Text nach `mail_entwuerfe/texte/<nr>_eingabe.txt` kopiert,
   `thunderbird.exe -compose <argument>` gestartet (Pfad aus `compatibility.ini` des Profils, `LastAppDir`, sonst
   `LastPlatformDir`; `ThunderbirdInstall`), bis zu 20 × 1 s auf genau ein Fenster gewartet, 2 s Ruhe, dann der
   Speichern-Knopf gedrückt. Danach wird bis zu 15 × 2 s der Index aufgefrischt, bis ein neuer Entwurf im
   Entwurfsordner liegt (Betreff gleich, alle Empfänger unter An/Cc, Datum ab Start minus 120 s, keine Message-ID,
   die schon im Buch steht). Erst dann entsteht der Bucheintrag mit Textkopie `<nr>_entwurf.txt`, und das Fenster
   wird geschlossen.

Das Fenster springt dabei kurz auf (der Agent kündigt das vorher an). Gesteuert wird es über UI Automation in Windows
PowerShell (`drafts/compose_window.ps1`, aufgerufen von `ComposeWindow`): Fenster der `thunderbird`-Prozesse mit dem
Titel `Write: <Betreff>` oder `Write: <Betreff> - …` (Unicode-Isolationszeichen U+2068/2069 entfernt) zählen, den
Speichern-Knopf (AutomationId `button-save`, darunter die Gruppe mit `InvokePattern`) drücken, das Fenster mit
`WindowPattern.Close()` schließen. Der Fokus wird nie genommen, nichts wird getippt. Betreff und Titelvorsatz gehen
base64-kodiert (UTF-8) als Argumente an das Skript, nie in den Skriptcode; das Skript antwortet mit einer Zeile JSON
(`done`, `windows`, `reason`). Das Skript ist reines ASCII (PowerShell 5.1 liest Dateien ohne BOM in der ANSI-Codepage).

**Das `-compose`-Argument** (`ComposeArgument`): `to='…',from='…',subject='…',format='2',message='<pfad>'` und
gegebenenfalls `attachment='file:///…,file:///…'`, jeder Wert in einfachen Hochkommas (so nimmt Thunderbirds `GetArgs`
in `MsgComposeCommands.js` den Wert roh, ohne URL-Dekodierung; `format` 2 = reiner Text). Belegt aus dem Quelltext
von Thunderbird 161 (`omni.ja`): ein Wert endet erst an einem Hochkomma vor Komma oder Ende, Kommas darin sind also
erlaubt; die Textdatei liest Thunderbird als UTF-8. Abgelehnt (`DraftError`, nichts geöffnet): die Folge Hochkomma-Komma
(`',`, sie würde den Wert abschneiden), das gerade Anführungszeichen `"` (die Übergabe an eine laufende Instanz ist
dafür nicht erprobt; „…“ geht), Steuerzeichen und Zeilenumbrüche. Anhänge gehen als `file:`-URI (`Path.as_uri`: Komma
und Hochkomma werden prozentkodiert), Thunderbird trennt sie an `,file:`. Der Test `test_draft_compose_argument.py`
prüft das an einem Python-Nachbau von `GetArgs` (`tests/mail/drafts/thunderbird_get_args.py`).

**`stand [<nr>]`** (`DraftChecker`) frischt den Index auf und sucht den Entwurf (ohne Nummer: den letzten):

- im **Gesendet-Ordner** des Kontos eine passende Mail (Betreff gleich, Empfänger enthalten, Datum im Fenster) →
  `gesendet`, mit „gesendet wie gespeichert“ oder den geänderten Sätzen;
- sonst im **Entwurfsordner** passende Mails oder die eigene Message-ID → die jüngste zählt (nach Datum, dann Index-id;
  Thunderbird lässt beim erneuten Speichern manchmal zwei Kopien liegen, die Zahl wird genannt): gleicher Text →
  `unveraendert`, sonst `bearbeitet` mit den geänderten Sätzen;
- nichts davon → `nicht_gefunden` (gelöscht, verschoben, oder Betreff/Empfänger geändert).

Das Zeitfenster beginnt 120 s vor dem Speichern des Eintrags und endet, wo der nächste Eintrag zum selben Konto und
Betreff gespeichert wurde (dessen Entwürfe gehören zu ihm); Message-IDs anderer Einträge zählen nie. Gelöschte Kopien
(`X-Mozilla-Status` 0x0008) zählen nicht. Das Ergebnis wird im Buch vermerkt.

**Vergleich und Normalisierung** (`DraftText`, eine Stelle für jeden Hash und Vergleich): der Text ist der dekodierte
Mailtext aus `MessageParser` (nie die Kopfzeilen); Unicode NFC; CRLF/CR → LF; geschützte und schmale Leerzeichen →
Leerzeichen; BOM, Nullbreitenzeichen und Isolationszeichen entfernt; Absätze = Blöcke zwischen Leerzeilen, innerhalb
eines Absatzes wird jeder Umbruch und Leerraum zu einem Leerzeichen. Damit sind Thunderbirds Umbruch bei 72 Spalten und
`format=flowed` kein Unterschied – ein von Hand eingefügter Umbruch innerhalb eines Absatzes allerdings auch nicht.
Verglichen wird der SHA-256 des normalisierten Textes. Die Änderungen (`DraftDiff`) sind Sätze (Trennung nach `.`,
`!`, `?`, `…` mit Leerraum), `-` vor einem Satz, der ging, `+` vor einem, der kam; höchstens 12 Zeilen, dann „… und N weitere“, ein Satz über 300
Zeichen wird gekürzt. **Nie der ganze Text.** Hängt Thunderbird beim Speichern etwas an (etwa eine Signatur), meldet
`speichern` das mit den Sätzen, und verglichen wird künftig mit dem gespeicherten Entwurf.

**Das Entwurfsbuch** (`<Datenverzeichnis>/mail_entwuerfe/`, gitignored, `DraftPaths`):

```text
mail_entwuerfe/buch.json                 {"version": 1, "naechste_nr": N, "entwuerfe": [...]}
mail_entwuerfe/texte/<nr>_eingabe.txt    der an Thunderbird übergebene Text (die Datei, die -compose liest)
mail_entwuerfe/texte/<nr>_entwurf.txt    der Text des Entwurfs, wie Thunderbird ihn gespeichert hat (Vergleichsbasis)
```

Je Eintrag (`DraftEntry`): `nr` (laufend, nie wiederverwendet), `zeit`, `konto`, `absender`, `an`, `betreff`,
`anhaenge` (Name, SHA-256), `eingabe_sha256`, `text_sha256`, `mail_id`, `message_id`, `entwurfsordner`,
`gesendet_ordner`, `kopien` und `stand` (letzte Prüfung: `zustand`, `zeit`, `mail_id`, `message_id`, `ordner`,
`kopien`, `text_sha256`, `text_abweichend`). Geschrieben über `AtomicWriter` sofort bei jeder Änderung, gelesen streng:
eine kaputte Datei bricht mit Dateinamen ab. `liste` zeigt das Buch ohne neue Prüfung der Einträge (dazu die alten
Entwürfe, unten). Das Buch liegt in der Cloud-Sicherung (gespiegelter Baum `mail_entwuerfe`, `docs/backup.md`);
`papierkram backup restore --source cloud --mail-entwuerfe` holt fehlende Dateien zurück, vorhandene nie überschrieben.

**Fehlerfälle** (`DraftError`; die Meldung sagt immer, ob ein Verfassen-Fenster offen geblieben ist):

| Fall | Fenster | Buch |
|---|---|---|
| Eingabe abgelehnt, Konto unbekannt/mehrdeutig, letzter Entwurf bearbeitet (ohne `--trotzdem`) | keins geöffnet | unverändert |
| Fenster mit diesem Betreff schon offen | offen (fremdes) | unverändert, nichts gestartet |
| `thunderbird.exe` nicht startbar / `compatibility.ini` fehlt | keins | unverändert |
| kein Fenster nach 20 s, oder UI Automation antwortet nicht | unklar: „bitte in Thunderbird nachsehen“ | unverändert |
| mehr als ein Fenster mit dem Betreff | offen | unverändert |
| Speichern-Knopf nicht gefunden/nicht drückbar | offen | unverändert |
| nach 30 s kein neuer Entwurf im Index (Speichern nicht bestätigt) | offen (Schließen würde nachfragen) | unverändert |
| Fenster schließt nicht | offen | Eintrag steht, Entwurf gespeichert |

Ein Entwurf mit anderer Zahl von Anhängen als übergeben wird als Warnung gemeldet.

**Alte Entwürfe** (`OldDraftSearch`): Papierkram kann in Thunderbird nichts löschen, Entwürfe sammeln sich also an.
Nach `speichern` (auch bei `--dry-run`, dann mit eigenem Auffrischen des Index) und in `liste` steht deshalb ein kurzer
Block mit den Entwürfen, die länger als `[mail] old_draft_days` Tage (Standard 60, `MailSettings`, die einzige Stelle
der Grenze; ganze Zahl ≥ 1) im Entwurfsordner liegen, gemessen am `Date` der Mail. Gezählt wird **jeder** lebende
Entwurf in diesem Ordner, auch die, die Gunnar selbst geschrieben hat; ein Entwurf aus dem Buch trägt seine Nummer
(über die Message-ID des Eintrags oder der letzten Prüfung). `speichern` prüft den Entwurfsordner seines Kontos,
`liste` die Entwurfsordner der Konten, die im Buch vorkommen (je Konto der Ordner des jüngsten Eintrags), nie andere
Konten des Profils. Nur Kopfzeilen, nie Mailtexte; älteste zuerst, höchstens 10 Zeilen, dann „… und N weitere“; ohne
Datum zählt eine Mail nicht (ihr Alter ist unbekannt). Gibt es keine alten, erscheint nichts. Beispiel (erfunden):

```text
Alte Entwürfe: 3 im Entwurfsordner, älter als 60 Tage (älteste zuerst):
  02.08.2026  imap.example.de  an verein@beispiel.example  „Mitgliedsbeitrag“
  14.09.2026  imap.example.de  an service@versicherung-beispiel.example  „Vertrag 4711 prüfen“  (Nr. 1)
  01.10.2026  imap.example.de  an (niemand)  „(ohne Betreff)“
Für den Agenten: Gunnar diese Entwürfe vorlegen und fragen, ob sie noch aktuell sind und ob er die nicht mehr aktuellen löscht - löschen kann sie nur er in Thunderbird.
```

`liste --json` liefert `{"entwuerfe": [...], "alte_entwuerfe": [...], "alte_ab_tagen": N}`; je alter Entwurf `datum`,
`konto`, `ordner`, `an`, `betreff`, `nr` (`null` für einen Entwurf, der nicht im Buch steht), ohne Begrenzung.
`stand` meldet keine alten Entwürfe.

**Erster echter Lauf am 09.12.2026: erfolgreich.** Englische Thunderbird-Oberfläche; das Fenster wurde über
`RootElement.FindAll(Children, ProcessId)` mit dem Titel `Write: <Betreff>` gefunden, gespeichert und wieder
geschlossen, der Entwurf lag im Entwurfsordner und wurde im Index gefunden, der Anhang war dabei, Komma und Umlaute in
Betreff und Text kamen richtig an, Dauer 14 s, `stand` meldete danach „unverändert“. Damit belegt: Fenstersuche,
Speichern-Knopf, Schließen, Speichern-Bestätigung über den Index mit den Wartezeiten, Base64-Übergabe an
`powershell -File`, `-compose` mit `attachment=`.

**Noch offen** (nicht durch einen echten Lauf belegt, nur Quelltext oder Annahme):

- Deutsche Thunderbird-Oberfläche (Fenstertitel `Verfassen: <Betreff>`?, Knopf und Gruppe dort gleich?).
- Erkennung von `gesendet` und `bearbeitet` an einer echten Mail: Zuordnung bei `stand` über Betreff gleich + Empfänger
  enthalten + Datum im Fenster (oder die eigene Message-ID); ob Thunderbird beim erneuten Speichern oder Senden
  Message-ID und Date ändert, ist unbelegt. `gesendet` setzt eine Kopie im Gesendet-Ordner (`fcc_folder`) voraus, die
  Thunderbird offline vorhält.
- Ein Hochkomma ohne folgendes Komma im Betreff: nur durch den Quelltext von `GetArgs` belegt.
- `attachment=` bei der Übergabe an eine schon laufende Instanz (`window.arguments[1]` ist dann womöglich kein
  `nsICommandLine`).
- Fehlertexte von PowerShell 5.1 auf stderr kommen in der Konsolen-Codepage und können verstümmelt erscheinen.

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
