# Module anlegen

Wie ein Fachmodul (banking, documents, mail, contracts, analysis, depot, automation, ui, cards) an den Kern andockt,
**ohne Dateien des Kerns oder anderer Module zu ändern**. Vorgabe: `docs/architecture.md`.

## Aufbau

```
src/papierkram/<modul>/
  __init__.py              leicht halten: keine schweren Importe (wird bei jedem Aufruf gelesen)
  <klasse>.py              eine Klasse pro Datei, englische Bezeichner
  repository.py            der DB-Zugriff des Moduls (nur eigene Tabellen)
  cli_commands.py          optional: zusätzliche Kommandos (siehe unten)
  commands/__init__.py
  commands/<name>_command.py
tests/<modul>/__init__.py, test_*.py
```

Kern-Bausteine (nicht kopieren, benutzen):

| Bedarf | Klasse |
|---|---|
| Pfade (`db_path`, `bank`, `inbox`, `backups`, `mail_index_path`, `documents`, `cards`, `documents_inbox`, `documents_inbox_local`, …) | `core.data_dir.DataDir` |
| Einstellungen des Moduls | `ctx.config.section("<modul>")` → `dict`, das Modul prüft selbst |
| Datei schreiben | `core.atomic_writer.AtomicWriter(path).write_bytes/write_text/temp_file()` |
| Datei gestreamt kopieren | `AtomicWriter(path).copy_from(source)` |
| Beträge | `core.money.Money.parse_cents("1.234,56")`, `Money.format(cents)` |
| SHA-256 | `core.file_hash.FileHash.sha256(path)` |
| Fehler für Gunnar | Unterklasse von `core.errors.UserError` (deutsche Meldung mit Fallinfo) |
| Sicherung nach Import | `ctx.backup_if_due()`: erst aufrufen, wenn die Import-Transaktion committed ist; zeigt fehlgeschlagene Ziele (Cloud-Laufwerk offline, Schlüssel fehlt) selbst an Gunnar |

Lesende Bausteine des Archivs (`documents`), die andere Module benutzen dürfen (Ansicht und Abfrage, nichts wird
geschrieben; sie arbeiten auf einem `ArchiveRepository` über jede Verbindung mit `query`/`query_one`, auch eine nur lesende):

| Bedarf | Klasse |
|---|---|
| Kriterien einer Papierliste (Schlagwortgruppen, Akte, Absenderschlüssel, Zeitraum, Herkunft, Frist, Handlungsbedarf) | `documents.archive.paper_filter.PaperFilter` |
| Papiere mit Filtern, Status, Sortierung und Seite; jedes Papier einmal, Fassungen auf das Hauptdokument gefaltet | `documents.archive.paper_query.PaperQuery.run` → `PaperPage` (Gesamtzahl, Treffer mit Ausschnitt, Suchstufe, Hinweise); `snippet_budget=SnippetBudget(Sekunden)` begrenzt die Zeit der Ausschnitte (`SnippetCost` die Kosten je Ausschnitt) |
| Fristzustand eines Papiers und Statusfilter (`offen` schließt Überfälliges ein) | `documents.archive.paper_deadline.PaperDeadline` (entscheidet `DeadlineList`, keine eigene Regel) |
| Zahlen und Auswahlwerte (Papiere, Jahre, Schlagwörter, Absender, Akten, Herkunft, neueste) | `documents.archive.archive_statistics.ArchiveStatistics` → `ArchiveTotals`, `FacetCount` |
| Fassungsgruppen, ungültige Verknüpfungen, Paare des Abgleichs mit Fortschritt und Abbruch | `documents.versions.version_listing.VersionListing` (`groups`, `invalid`, `report(progress)`) |
| Läuft ein Archivlauf? (nur lesen, nimmt nichts weg) | `documents.intake.archive_run_lock.ArchiveRunLock.holder(data_dir)` |
| Original eines Dokuments als Datei, geprüft innerhalb des Archivs, nie eine Begleitdatei | `documents.archive.document_store.DocumentStore.original_file` |
| Index-Stand (ändert sich, wenn der Index sich ändert) | `ArchiveRepository.index_stamp` |

## Kommando

Ein Kommando ist eine Unterklasse von `papierkram.cli.command.Command`:

```python
from papierkram.cli.command import Command

class ImportCommand(Command):
    requires_init = True                 # False nur, wenn es vor 'papierkram init' laufen muss

    def configure(self, parser):         # argparse-Parser nur für dieses Kommando
        parser.add_argument("files", nargs="*")
        parser.add_argument("--inbox", action="store_true")

    def run(self, args, ctx) -> int:     # ctx: papierkram.app_context.AppContext
        db = ctx.database                # migriert, Fremdschlüssel an, Row-Factory
        ...
        ctx.output.info("Gunnar, 12 neue Buchungen importiert.")
        return 0                         # Exit-Code
```

Vertrag:

1. Konstruktor ohne Argumente; Import des Moduls ohne Seiteneffekte.
2. Ausgaben für Gunnar nur über `ctx.output` (deutsch, Anrede Gunnar); alles andere über
   `logging.getLogger("papierkram.<modul>…")`. Kein `print`.
3. Erwartbare Fehler als `UserError`-Unterklasse auslösen → das Gerüst zeigt `Fehler: <Meldung>`,
   Exit-Code 1, kein Traceback. Andere Exceptions sind Bugs und zeigen einen Traceback.
4. Exit-Codes: 0 ok, 1 Fehler (auch: Modul lässt sich nicht laden), 2 Bedienfehler (argparse), 3 noch nicht implementiert.
5. Die globalen Optionen `--data-dir`, `-v/--verbose`, `-h/--help` sind reserviert (sie dürfen an beliebiger Stelle der Zeile stehen); ein Kommando kann keine Optionen mit genau diesen Namen definieren.
6. Argumentwerte werden ins Log (`papierkram.log`) geschrieben: Geheimnisse nie als Kommandozeilenargument übergeben (mit getpass/stdin einlesen).

**Vorab registrierte Kommandos** (`cli/command_table.py`) – die Klasse muss genau dort liegen:

| Aufruf | Klasse |
|---|---|
| `import` | `papierkram.banking.commands.import_command:ImportCommand` |
| `status` | `papierkram.banking.commands.status_command:StatusCommand` |
| `mail index` / `search` / `extract` | `papierkram.mail.commands.mail_<index/search/extract>_command:Mail<Index/Search/Extract>Command` |
| `mail entwurf speichern` / `stand` / `liste` | `papierkram.mail.commands.mail_entwurf_<speichern/stand/liste>_command:MailEntwurf<Speichern/Stand/Liste>Command` (Logik in `mail/drafts/`, `DraftTools` baut Buch, Finder, Prüfer, Speicherer und die Suche nach alten Entwürfen (`OldDraftSearch`, Grenze `[mail] old_draft_days` in `MailSettings`); das Buch liegt unter `DataDir.mail_drafts` und wird als gespiegelter Baum `mail_entwuerfe` gesichert; `docs/mail.md`, „Entwürfe“) |
| `categorize` | `papierkram.analysis.commands.categorize_command:CategorizeCommand` |
| `report` | `papierkram.analysis.commands.report_command:ReportCommand` |
| `akten sync` / `list` / `add` | `papierkram.documents.commands.akten_<sync/list/add>_command:Akten<Sync/List/Add>Command` (`akten add` legt über die Pipeline des Archivs ab, `docs/archiv.md`) |
| `akten missing` | `papierkram.contracts.commands.akten_missing_command:AktenMissingCommand` |

Solange Modul oder Klasse fehlen, meldet `papierkram <kommando>` „noch nicht implementiert“ (Exit 3).

Das Modul `ui` liefert über `ui/cli_commands.py` das Kommando `ui` (Unterlagen im Browser, nur lesen; `--port`,
`--kein-browser`, `--verknuepfung`, `--verknuepfung-ordner`, `docs/ui.md`) und braucht nichts vorab Registriertes.

Das Modul `automation` liefert über `automation/cli_commands.py` das Kommando `eingang` (Sortierer für den schnellen Eingang `inbox/`,
`docs/archiv.md`, „Der Eingang für alles“) und besitzt den Ordner; es greift auf `banking` nur über dessen Einstiegspunkte
`BankFileRecognition`, `ImportService.preview` und `InboxImport.import_one` zu, auf `documents` über die Pipeline des Eingangs
(`SourceCollector.quick()`/`bank_inbox()`). Seine Tests liegen in `tests/automation/`.

Das Modul `cards` liefert über `cards/cli_commands.py` die Gruppe `karten` (`liste`, `zeigen`, `neu`, `setzen`, `umbenennen`, `entfernen`,
`konten-abgleich`, `suche`, `formular felder|fuellen`, `unterschrift blatt|setzen|liste|zeigen|stift|entfernen`; `docs/karten.md`). Es hat keine Tabellen und keinen Migrationsbereich: die Karten sind TOML-Dateien unter
`DataDir.cards` (`daten/karten/`), gelesen und geprüft von `CardStore`/`CardCodec`/`CardValidator` (Felder in `CardSchema`, `CardField`),
geschrieben über `CardEditor` (mit `AtomicWriter`). Die DB liest es nur in `konten-abgleich`, über `banking.repository.BankingRepository`
(`accounts`, `ibans`, `iban_first_seen`). Formulare: `cards/forms/` (pypdf; `PdfForm` liest die Felder, `FormTemplates`/`FormTemplateReader`
lesen `regeln/formulare/*.toml` über `analysis.rules_root.RulesRoot`, `FormFillPlanner` plant, `FormWriter` und `SignatureStamp` schreiben; Ziele prüft
`cards/private_output_path.PrivateOutputPath`). Unterschriften: `cards/signature/` (Pillow, pypdfium2 zum Rendern; `SignatureStore` unter
`daten/karten/unterschriften/`, `SheetSplitter` zerlegt Blätter, `SignatureChooser` wählt zufällig – `rng_factory` ersetzen Tests). Für andere Module: `CardSearch(CardStore.of(data_dir).all()).find(text)` → `CardMatch` (Karte, Grund, Stärke,
mehrdeutig) und `CardFormatter(cards).value(card, feld, format)`. Die Sicherung nimmt `daten/karten` als gespiegelten Baum `karten` mit
(`backup.mirrored_tree.MirroredTree.for_data_dir`). Tests: `tests/cards/` (`card_case.py`: Store im Temp-Ordner, erfundene IBANs mit gültiger Prüfsumme; `form_case.py`,
`form_pdf_builder.py`: erfundenes AcroForm-Formular; `signature_sheet_builder.py`: erfundene Unterschriftenblätter; `form_render.py`: Sichtbarkeit
im gerenderten Ergebnis).

Das Modul `documents` liefert zusätzlich über `documents/cli_commands.py`: `akten new` und die Gruppe
`dokumente` (`intake`, `mails`, `mailtexte`, `nicht-aufgenommen`, `ausschliessen`, `dubletten`, `transkribieren`, `uebernehmen`, `einstufen`, `einstufung`, `liste`, `zeige`, `suche`,
`fristen`, `tag`, `tags`, `akte`, `reindex`, `entfernen`, `bereich`) und die Gruppe `scan` (`lauf`, `stand`, `trennen`, `verbinden`, `seite`, `trenner`, `anmerkungen einlesen|liste|plan|anwenden|erledigt`). `dubletten` ist ein Kommando mit Unterwort als Argument
(`liste`, `suchen`, `verknuepfen`, `trennen`), wie `tag`/`tags`. `tag` und `tags` sind Kommandos, keine Gruppen (ein Pfad kann nicht beides sein): ihre
Unterkommandos `add`/`remove` bzw. `umbenennen` sind Argumente.

**Scan-Stapel** (`scan …`, `docs/scan.md`): Code in `documents/scan/` mit eigenen Unterpaketen `local/` (lokale Vorstufen: Seitenhash,
Leer-, Trennzettel- und Sichtschutz-Erkennung, Leserichtung; Pillow und pypdfium2, Windows-OCR optional), `ai/` (Prüfung, Leser,
Kostenschätzung), `grouping/` (Plan, Gruppierung, Seitenbilanz, Bereich, Plan-Editor), `filing/` (Kopf, Zusammensetzen, Ablegen),
`review/` (Prüfseite, Korrekturkommandos; `MarkingAssets` das Markieren in der Seite) und `annotations/` (Gunnars Markierungen: der Satz
der Marken `AnnotationMarks` – eine neue Marke ist eine Zeile –, Datei der Seite `AnnotationFile`, Speicher `AnnotationStore`, Übersetzung in
Schritte des Plan-Editors `AnnotationPlanner`); die Stufen eines Laufs stehen in `ScanRun.STAGES` (`'modul:Klasse'`, eine fehlende Stufe
heißt „nicht gebaut“). Die Kommandos liegen in `documents/commands/scan_*_command.py`, die Seiten- und Plandateien unter `daten/scan/`. `scan/scan_batch.py` (`ScanBatch`) ist der Batch-Schalter eines Laufs (`--batch`, `docs/scan.md` „Batch-Modus“): er baut das allgemeine Paket `batch/` auf `daten/scan/batch.json` und `batch/`.
Das Archiv liefert dafür `IntakeSource.prepared` (fertige Abschrift, kein Aufruf), die Kopfschlüssel `bereich*`/`scan_hinweis`, die Herkunft `art = "scan"`
und `ChunkService` (Migration `0203`). Optionale Abhängigkeit `scan-ocr` (`pip install -e ".[scan-ocr]"`, Windows-OCR für die Leserichtung);
ohne sie läuft alles. Tests: `tests/documents/scan/` (mit `local/`, `ai/`, `grouping/`), der **synthetische Seitenbauer**
`tests/documents/scan/synthetic_scan.py` (`SyntheticScan`: erfundene Seiten, Trennzettel, Leer- und Sichtschutzseiten als PDF mit
einem JPEG je Seite) und der **falsche Client** `tests/documents/scan/ai/fake_scan_client.py` (`FakeScanClient`: Antworten je Aufruf,
merkt sich die Anfragen); kein Test ruft die echte API.

**Batch-API** (`documents/batch/`, `docs/scan.md` „Batch-Modus“): allgemeines Paket, nichts Scan-Spezifisches, eine Klasse je Datei. `MessageBatchApi` ist die **einzige** Klasse, die mit der Batches-API spricht (einreichen, abfragen, Ergebnisse lesen, löschen; jeder SDK-Aufruf läuft durch `ClaudeTranscriber.guarded`, das Anlegen ohne SDK-Wiederholung). `BatchSlot` ist die Identität einer Anfrage: der Gegenstand (`subject`, wartet, egal mit welchen Parametern; sein Hash ist der Schlüssel der Anfrage; die `custom_id` im Batch ist dieser Schlüssel mit der zufälligen Marke des Eintrags, `BatchEntry.wire_id`) und `compat` (was gleich bleiben muss, damit die Antwort brauchbar ist; bei Textaufrufen mit dem Fingerabdruck `PseudonymSession.fingerprint()`), `BatchBook` ist die Zustandsdatei (offene Batches mit laufender Nr.), `BatchInbox` hält die abgeholten Antworten je Anfrage, `BatchDesk` ist die Maschine (vormerken, einreichen, abholen mit Kostenbuch-Rückruf, `flush`, `settle`, `discard`), `BatchGate` das, was dem Transkribierer vorgesetzt wird. Ein weiterer Aufrufer nutzt es so: `ClaudeTranscriber.defer_to(BatchGate(desk, submit))` vorsetzen, `BatchPendingError` (Anfrage vorgemerkt oder wartet in einem offenen Batch) behandeln statt als Fehler zu werten, einreichen und abholen über `BatchDesk` (`submit`, `refresh`, `done`, `flush`); der Aufrufer gibt jeder Anfrage einen `BatchSlot`. Preise bleiben in `transcription/model_pricing.py` (Batch-Faktor, Kennzeichen `TranscriptionUsage.batch`). Tests: `tests/documents/batch/` und der gefälschte SDK-Client `tests/documents/transcription/fake_batch_sdk.py` (`FakeBatchSdk`: beantwortet direkte und Batch-Anfragen, lässt Batches enden, ablaufen oder scheitern); kein Test ruft die echte API.

**Einstufung** (`dokumente einstufen`, `einstufung`, `docs/archiv.md` „Einstufung“): Code in `documents/classification/` (`ClassificationRules` liest `regeln/einstufung.toml`
streng, `ClassificationPrompt` Maßstab und Katalog für alle kopferzeugenden Prompts und den eigenen Aufruf, `ClassificationEligibility` entscheidet, wer einen Aufruf
bekommt, `ClassificationBackfill` der Lauf, `ClassificationStamp` schreibt Werte und Fingerabdrücke, `EstimateRule` die Schätztabelle); der Kopfteil `[einstufung]` liegt in
`documents/archive/classification_info.py`, die gemeinsame Anzeige der Listenbefehle in `documents/commands/classification_display.py`, die Migration `0204` im Index.
Der Katalog ist `regeln/einstufung.toml` (committet, Pflicht), nicht `regeln/kategorien.toml` der Bank. Tests: `tests/documents/classification/`, `tests/ui/test_classification_ui.py`.

**Mail-Schriftwechsel** (`dokumente mailtexte`): Code in `documents/mailtext/` (Auswahl, Gespräche, Zurückhalten, Container
`ConversationFile`, Lesefassung `ConversationText`, `RepeatedTextStripper`), `documents/mailsource/` (Lauf `MailTextRun`,
`ConversationStager`, `ConversationArchive`, `ConversationVersions`) und `documents/localtext/mail_conversation_reader.py`;
der Mail-Index wird nur über `mail.MailCatalog` gelesen. Die Regeln stehen in `regeln/mailtexte.toml` (committet, Pflicht,
streng gelesen von `MailTextRules`; Format im Kopf der Datei, Doku in `docs/archiv.md`), dazu ein Dateityp-Eintrag `.mailtext` in
`FileTypes`. Eine neue Auswahlregel ist eine Zeile in der Datei, kein Code.

**Dateitypen des Archivs.** Welcher Typ wie behandelt wird (von der API abgeschrieben, lokal gelesen, ZIP, bewusst
ausgelassen, nicht unterstützt), steht an **einer** Stelle: `documents/filetypes/` (`FileTypes` in `file_types.py`,
dazu `FileType`, `FileCategory`). Nirgends im Code oder in der UI steht eine zweite Liste von Endungen: wer eine
braucht, leitet sie aus der Tabelle ab (`FileTypes.extensions(...)`, `FileTypes.of(name)`). Ein neuer Typ ist **eine
Zeile** in `FileTypes.ROWS` (mit Hinweis, wie die Datei hineinkommt, wenn sie nicht unterstützt wird). Soll er lokal
gelesen werden: zusätzlich eine Unterklasse von `LocalTextReader` in `documents/localtext/` (eine Klasse je Datei,
`read(path)` liefert `ExtractedText` oder wirft einen `UserError` aus `transcription/errors.py`), eingetragen in
`LocalTextReaders.READERS` (Schlüssel = `FileType.reader`); Grenzen nur in `LocalTextLimits`. Tests dazu unter
`tests/documents/localtext/`. Das Archiv, der Eingang, die Mail-Anhänge und die Bankregel brauchen dafür keine
Änderung; die Doku (`docs/archiv.md`, Abschnitt „Andere Dateitypen“) nennt Kategorien, nicht Endungen. Das
Entpacken von ZIP-Archiven (`ZipLimits`, `ZipExpansion` …) liegt in `documents/intake/`, die Bankregel für
Tabellen (`BankRule`, `TableTurnoverCheck`) ebenso.

**Weitere Kommandos** liefert das Modul selbst in `src/papierkram/<modul>/cli_commands.py`:

```python
COMMANDS = [
    ("akten show", "papierkram.contracts.commands.akten_show_command:AktenShowCommand",
     "eine Akte mit Beitragsverlauf anzeigen"),
]
```

Die Registry liest diese Dateien beim Start (deshalb klein halten). Ein Manifest-Eintrag ersetzt nur den
für dasselbe Modul vorab registrierten Eintrag (Ziel unter `papierkram.<modul>.`); einen Pfad des Kerns
oder eines anderen Moduls zu beanspruchen ist ein Fehler dieses Moduls (siehe unten). Ein Pfad darf nicht
zugleich Kommando und Gruppe sein (`akten` und `akten sync` geht nicht). Die obersten Wörter `import` und
`status` sind Kommandos, daher kann kein Modul Unterkommandos `import <x>` / `status <x>` ergänzen (depot nutzt `depot ...`).

**Ein kaputtes Modul legt nur sich selbst lahm.** Lässt sich das Paket eines Moduls (`__init__.py`) oder
sein `cli_commands.py` nicht laden – Syntaxfehler, fehlschlagender Import, falscher Eintrag, Anspruch auf ein
fremdes Kommando –, wird **kein** Eintrag seines Manifests registriert (alles oder nichts). Jeder Aufruf
meldet das einmal auf stderr (`Achtung: Modul <name> lässt sich nicht laden (<Fehler>) …`) und schreibt den
Traceback ins Log; die vorab registrierten Kommandos des Moduls antworten mit
`Fehler: … das Modul <name> lässt sich nicht laden …` (Exit 1), seine Manifest-Kommandos sind unbekannt.
Alle anderen Kommandos – vor allem `init` und `backup …` – laufen normal. Beanspruchen zwei Module
denselben Pfad, behält ihn das alphabetisch erste, das zweite gilt als kaputt. Ein Fehler beim Import der
*Kommandoklasse* selbst (beim Aufruf) betrifft nur dieses Kommando und zeigt einen Traceback (Bug).

## Migration

- Datei `src/papierkram/db/migrations/NNNN_<name>.sql`, Nummer aus dem Bereich des Moduls:
  0001–0099 Fundament, 0100–0199 banking, 0200–0299 documents, 0300–0399 analysis,
  0400–0499 contracts, 0500–0599 depot, 0600–0699 mail, 0700–0799 automation.
- `ui` hat keinen Bereich: es hat keine Tabellen und liest nur über Klassen von `documents`.
- Das Dokumentenarchiv (`0200_documents_archive.sql`) ist die erste Migration des Bereichs 0200–0299, danach kam
  `0201_documents_origin.sql` (Herkunft, Textabdruck, Fassungen; muss nach `0200` laufen); ihre Tabellen stehen
  in `docs/data_model.md`.
- Migrationen sind reines SQL: eine Änderung, die Python braucht (z. B. `dedup_key`-Hashes neu berechnen), kann keine Migration sein; dafür braucht das Modul ein eigenes Wartungskommando.
- Tabellen eines Moduls dürfen nur auf Kerntabellen aus `0001` verweisen, nicht auf Tabellen aus dem Bereich eines anderen Moduls (Dateien können außer der Reihe ankommen).
- Reines SQL, **ohne** `BEGIN`/`COMMIT`: der `MigrationRunner` führt jede Datei in einer Transaktion
  aus (Fremdschlüssel währenddessen aus, vor dem COMMIT per `foreign_key_check` geprüft).
- Angewandte Dateien nie ändern (Prüfsumme in `schema_migration`) – Korrekturen als neue Datei.
- Nummern dürfen außer der Reihe ankommen; doppelte Nummern sind ein Fehler.
- Jede neue Tabelle und Spalte in `docs/data_model.md` beschreiben (deutsch).
- Vor einer Migration einer bestehenden DB entsteht automatisch `finanz-before-migration-…db`.

## Datenbankzugriff

```python
with ctx.database.transaction():        # BEGIN IMMEDIATE … COMMIT / ROLLBACK, verschachtelbar
    db.execute("INSERT OR IGNORE INTO bank_transaction (…) VALUES (?, …)", params)
```

Die Verbindung läuft im Autocommit-Modus: Mehrere zusammengehörige Schreibvorgänge immer in
`transaction()`. Fremde Tabellen nur über die Klassen des anderen Moduls lesen (architecture.md, Grundsatz 3).

## Tests

- `unittest`, Ordner `tests/<modul>/` mit `__init__.py`, Dateien `test_*.py`.
- Tests des Mail-Schriftwechsels (`dokumente mailtexte`): `tests/mail/test_mail_catalog.py`, `tests/documents/mailtext/`
  (Auswahl, Gespräche, Zurückhalten, Container, Lesefassung), `tests/documents/localtext/test_mail_conversation_reader.py`,
  `tests/documents/mailsource/test_mailtexte_command.py` (Lauf mit `MailsCase` und falschem Transkribierer).
- Tests der Mailentwürfe (`mail entwurf`): `tests/mail/drafts/` (`draft_case.py`: falsches Thunderbird, das ein
  „gespeichertes“ Fenster als Mail an die Drafts-mbox anhängt; `ThunderbirdLauncher.open_compose` und
  `ComposeWindow.count/save/close` ersetzt, Wartezeiten sofort; `thunderbird_get_args.py`: Nachbau von Thunderbirds
  `GetArgs`; `test_old_drafts.py`: alte Entwürfe mit verstellter Uhr `DraftTools.now`; `test_draft_backup.py`: Sicherung
  und Restore des Buchs). Kein Test startet Thunderbird, öffnet ein Fenster oder führt `compose_window.ps1` aus (nur der Parser).
- Lauf: `.venv\Scripts\python -m unittest discover -s tests` (Testhilfen als `from support… import …`).
- Temporäre Verzeichnisse über `support.scratch_dirs.TempDirTestCase` (`self.tmp`); nie `daten/` des
  Repos, nie `G:\`, nie die echte Anmeldeinformationsverwaltung (`support.fake_keyring.FakeKeyring`
  an `KeyStore`/`Cli(key_backend=…)` übergeben). Ein fehlendes Laufwerk: `support.drives.unused_drive()`.
- Nur erfundene Daten; Beispieldateien in `tests/fixtures/`.
- Tests dürfen nicht behaupten, dass das Kommando eines anderen Moduls „noch nicht implementiert“ ist (Module entstehen parallel); erfundene Namen mit eigener `CommandRegistry` nutzen, siehe `tests/cli/test_cli.py`.
- Quelldateien nie `temp_*` nennen (`.gitignore` blockt das; `tests/core/test_repo_files.py` prüft es).
- Kein Test ruft das Netz oder die echte Claude-API: Die Transkription läuft nur über `TranscriberFactory.create`;
  Tests ersetzen es mit `mock.patch.object(TranscriberFactory, "create", return_value=FakeTranscriber(…))`
  (`tests/support/fake_transcriber.py`: Ergebnisse je Dateiname, merkt sich die Anfragen, kann Fehler auslösen).
  Die Tests des Eingangs (`tests/documents/intake/`) nutzen dafür `IntakeCase` mit `scripted_transcriber.py` und
  setzen die Pausen der Wiederholung (`RetryingTranscriber.wait`/`now`) auf eine falsche Uhr; `tests/documents/
  mailsource/` (`mails_case.py`: kleiner Mail-Index mit echten kleinen PDFs in `<data>/mail_index.db`) und
  `tests/documents/versions/` (`versions_case.py`) haben eigene Fälle. `tests/documents/localtext/` prüft die lokalen
  Leser mit selbst gebauten, erfundenen Dateien (`office_package_builder.py`, für die alten Binärformate
  `ole_file_builder.py`, `xls_workbook_builder.py`, `doc_file_builder.py`, `ppt_file_builder.py`).
- `tests/ui/` (`ui_case.py`: echter Server auf Port 0 mit rohem HTTP-Client) und `tests/ui/demo_archive.py`
  (`DemoArchive(data_dir).build()`: erfundenes Archiv mit etwa 40 Papieren über die echte Pipeline des Eingangs, mit
  Fake-Transkribierer, ohne Netz; nur in temporäre Ordner).
- `tests/support/backup_fixture.py` (`BackupFixture`) liefert ein initialisiertes Datenverzeichnis mit Fake-Keyring und Cloud-Ordner.
- CLI-Test: `support.cli_case.CliCase` – `code, out, err = self.cli("init")` (Datenverzeichnis
  `self.data`, Cloud-Ordner `self.cloud`, Fake-Keyring); von Hand:
  `Cli(Output(io.StringIO(), io.StringIO()), key_backend=FakeKeyring()).run(["--data-dir", tmp, …])`.
