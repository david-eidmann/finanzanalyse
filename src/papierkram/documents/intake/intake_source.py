"""One file on its way into the archive: where it lies, what it was called, whether it may reach the
API, the hints and presets that come with it and what happens to it afterwards.

remove_after: the source is deleted once the stored original was re-hashed and the sidecar read
back (drop zone, mail extracts, --verschieben); otherwise it stays (explicit files, the takeover).
mail_item: a mail extract whose JSON sidecar (and empty folder) goes with it.
provenance: where the file was found ([[herkunft]]): a new document gets it in its header, a
duplicate gets it appended (unless the same place is recorded already).
more_provenance: further places of the same file, recorded like provenance (a mail conversation of
'dokumente mailtexte': provenance = its first mail, more_provenance = the other mails).
explicit_move: the caller asked to delete a source outside daten/inbox/ after storing it (only
'akten add --verschieben'); SourceRelease deletes nothing outside the inbox without it.
container: a member of a ZIP archive (ZipExpansion): the archive's display name ('Rechnungen.zip',
nested 'aussen.zip!/innen.zip') for the bank rule and the reports; '' for an ordinary file. A member
lies in the run's ZipStaging, is never released (remove_after False, no mail_item) and goes with
the staging folder.
container_path, member_path: a ZIP member: the file of the outermost archive as the run found it
(drop zone, folder, mail staging) and the member's path inside it ('Belege/r.pdf', nested
'innen.zip!/r.pdf'); the report names the member '<archive as shown>!/<member_path>' and the list
'nicht aufgenommen' locates it at list_path '<archive path>!/<member_path>' (not at the staged file,
so its key stays the same from run to run).
boilerplate_applies: the source was found by a folder walk or is a mail attachment - where the
boilerplate names ([beipack], BoilerplateNames) apply, also to the members of a ZIP it is; False
for the drop zone and files given by name (never left out by their name).
private_name: the pattern of Gunnar's private name list (PrivateNames) its file name hit - set by the
intake, which then makes the source local (never to the API); '' = no hit.
prepared: the source brings its own finished transcription result (a document cut out of scanner
feeds: transcript from the per-page cache, header from a cached header call). The intake makes no
call for it - no transcriber, no API gate, no limits, no cost estimate, no key, not counted against
--limit or the budget - and stores it as it stores a transcribed one (HeaderBuilder.transcribed,
presets, Akten by reference numbers, provenance, slug); every other rule applies (already archived,
removed earlier, twin, run lock, list 'nicht aufgenommen'). An API result (quelle 'api') is refused for
a local source and below a lokal/ folder (fail closed). It never takes the version shortcut (IntakePlanner)."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from ..archive.provenance import Provenance
from ..mail_inbox_item import MailInboxItem
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_key import NotFiledKey
from ..notfiled.not_filed_reason import NotFiledReason
from ..transcription.transcription_hints import TranscriptionHints
from ..transcription.transcription_result import TranscriptionResult
from .intake_presets import IntakePresets


@dataclass(frozen=True)
class IntakeSource:
    DROP_ZONE, LOCAL_ZONE, FILE, MAIL, AKTE = "eingang", "eingang/lokal", "datei", "mail", "akte"
    IN_ARCHIVE = "!/"                    # between an archive and a path inside it ('a.zip!/b/c.pdf')

    path: Path
    origin: str
    local: bool = False
    remove_after: bool = False
    original_name: str = ""
    hints: TranscriptionHints = field(default_factory=TranscriptionHints)
    presets: IntakePresets = field(default_factory=IntakePresets)
    mail_item: MailInboxItem | None = None
    provenance: Provenance | None = None
    more_provenance: tuple[Provenance, ...] = ()
    explicit_move: bool = False
    same_name_index: int = 1         # mail: the n-th attachment of this name in its mail (NotFiledKey)
    container: str = ""              # a ZIP member: the archive's display name (see above)
    container_path: Path | None = None   # a ZIP member: the outermost archive's file (see above)
    member_path: str = ""                # a ZIP member: its path inside that archive (see above)
    boilerplate_applies: bool = False   # found by a folder walk or in a mail (see above)
    private_name: str = ""              # the private-name pattern its file name hit (see above)
    prepared: TranscriptionResult | None = None   # its finished transcription result, no call (see above)

    def not_filed(self, reason: NotFiledReason, reason_text: str, sha256: str = "") -> NotFiledEntry:
        """this source as an entry of the list 'nicht aufgenommen' (its key: source_key of the entry;
        a ZIP member keeps its own name and the key of its place in the archive, not of the staged file;
        a mail text - a mail provenance without attachment name - is named by its original_name)"""
        mail_text = self.is_mail_text
        entry = NotFiledEntry.of_path(self.provenance, self.path, reason, reason_text, sha256=sha256,
                                      name=self.original_name if self.container or mail_text else "",
                                      same_name_index=self.same_name_index)
        if self.list_path is None:
            return entry
        return replace(entry, source_key=NotFiledKey.of(entry.provenance, self.same_name_index, self.list_path))

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path))
        if not self.original_name:
            object.__setattr__(self, "original_name", self.path.name)

    @property
    def is_mail_text(self) -> bool:
        """a mail conversation of 'dokumente mailtexte' (a mail provenance without attachment name)"""
        return self.provenance is not None and self.provenance.art == Provenance.MAIL and not self.provenance.anhang

    @property
    def provenances(self) -> tuple[Provenance, ...]:
        """provenance and more_provenance (none without a provenance)"""
        return (self.provenance, *self.more_provenance) if self.provenance is not None else tuple(self.more_provenance)

    @property
    def list_path(self) -> Path | None:
        """a ZIP member: '<archive path>!/<member path>' - its place for NotFiledKey; else None"""
        if self.container_path is None:
            return None
        return Path(f"{self.container_path}{self.IN_ARCHIVE}{self.member_path}")

    @property
    def route(self) -> str:
        """'lokal' (never sent to the API) or 'api'"""
        return "lokal" if self.local else "api"
