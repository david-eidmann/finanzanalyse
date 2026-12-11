"""'mail entwurf speichern': open a compose window, save it into the drafts folder, close it, find the draft in the
refreshed index and enter it in the book. Nothing is ever sent - there is no send step at all.

    plan()   checks everything without side effects: account, addresses, subject, text file (UTF-8), attachments,
             the -compose argument;
    guard()  Gunnar's rule: before a new draft to the same subject, check whether he touched the last one -
             'bearbeitet' refuses unless forced (the caller shows the changed sentences);
    save()   the run. Each failing step raises a DraftError that says whether a compose window stayed open:
               a window with this subject is already open -> nothing started (it would be ambiguous);
               no window appears                           -> cannot tell whether one opened;
               the save button cannot be pressed           -> the window stays open;
               no new draft in the index                   -> the window stays open (the save is not confirmed;
                                                              closing it now would ask Gunnar to save);
               the window does not close                   -> the draft is saved and entered, the window is open.
The book entry is written only once the draft is found in the index."""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Callable

from ...core.atomic_writer import AtomicWriter
from ...core.file_hash import FileHash
from ..html_text import HtmlText
from ..thunderbird_account import ThunderbirdAccount
from .compose_argument import ComposeArgument
from .compose_window import ComposeWindow
from .draft_book import DraftBook
from .draft_candidate import DraftCandidate
from .draft_check import DraftCheck
from .draft_checker import DraftChecker
from .draft_diff import DraftDiff
from .draft_entry import DraftEntry
from .draft_error import DraftError
from .draft_finder import DraftFinder
from .draft_paths import DraftPaths
from .draft_plan import DraftPlan
from .draft_report import DraftReport
from .draft_status import DraftStatus
from .draft_text import DraftText
from .draft_timing import DraftTiming
from .thunderbird_launcher import ThunderbirdLauncher


class DraftSaver:
    def __init__(self, finder: DraftFinder, book: DraftBook, paths: DraftPaths, launcher: ThunderbirdLauncher,
                 window_factory: Callable[[str], ComposeWindow] = ComposeWindow, timing: DraftTiming = DraftTiming(),
                 sleep: Callable[[float], None] = time.sleep, now: Callable[[], dt.datetime] = dt.datetime.now):
        self.finder = finder
        self.book = book
        self.paths = paths
        self.launcher = launcher
        self.window_factory = window_factory
        self.timing = timing
        self.sleep = sleep
        self.now = now
        self.warnings: list[str] = []

    # --- before -----------------------------------------------------------------------------------------
    def plan(self, account: ThunderbirdAccount, to: list[str], subject: str, text_file: Path,
             attachments: list[Path]) -> DraftPlan:
        text_file = Path(text_file)
        if not text_file.is_file():
            raise DraftError(f"Textdatei {text_file} gibt es nicht")
        try:
            text = text_file.read_bytes().decode("utf-8")
        except UnicodeDecodeError as e:
            raise DraftError(f"Textdatei {text_file} ist kein UTF-8 (Byte {e.start})") from None
        text = text.lstrip("\ufeff").replace("\r\n", "\n")
        html = text_file.suffix.lower() in (".html", ".htm")
        source, text = (text, HtmlText.convert(text)) if html else ("", text)
        if not DraftText.normalize(text):
            raise DraftError(f"Textdatei {text_file} ist leer")
        hashed = []
        for attachment in attachments:
            path = Path(attachment).resolve()
            if not path.is_file():
                raise DraftError(f"Anhang {attachment} gibt es nicht")
            hashed.append((path, FileHash.sha256(path)))
        names = [p.name.casefold() for p, _ in hashed]
        if len(set(names)) != len(names):
            raise DraftError("Zwei Anhänge haben denselben Dateinamen - im Entwurf wären sie nicht zu unterscheiden")
        nr = self.book.next_nr
        input_file = self.paths.input_file(nr, html).resolve()
        argument = ComposeArgument(to, account.address, subject, input_file, [p for p, _ in hashed], html=html)
        return DraftPlan(nr=nr, account=account, to=tuple(to), subject=subject, text=text,
                         input_sha256=DraftText.sha256(text), input_file=input_file, attachments=tuple(hashed),
                         argument=argument, source=source)

    @staticmethod
    def _own_attachments(plan: DraftPlan, found: list) -> list:
        """the draft's attachments without the images an HTML signature embeds (e.g. a company logo): in an
        HTML draft an image that was not handed over is the identity's, not a stray attachment"""
        if not plan.argument.html:
            return list(found)
        given = {p.name.casefold() for p, _ in plan.attachments}
        return [a for a in found if not (a.content_type.startswith("image/") and a.filename.casefold() not in given)]

    def guard(self, checker: DraftChecker, plan: DraftPlan, force: bool) -> DraftCheck | None:
        """the check of the last draft to this subject (None if there is none); raises when Gunnar edited it,
        unless force"""
        last = self.book.latest_with_subject(plan.account.account, plan.subject)
        if last is None:
            return None
        check = checker.check(last)
        if check.status.state == DraftStatus.EDITED and not force:
            details = "\n".join(DraftReport().lines(check))
            raise DraftError(f"Gunnar, du hast den letzten Entwurf zu diesem Betreff (Nr. {last.nr}) bearbeitet - erst "
                             f"deine Änderungen übernehmen, dann neu speichern (oder --trotzdem). Nichts geöffnet.\n"
                             f"{details}")
        return check

    # --- the run ------------------------------------------------------------------------------------------
    def save(self, plan: DraftPlan) -> DraftEntry:
        window = self.window_factory(plan.subject)
        if window.count() > 0:
            raise DraftError(f"Ein Verfassen-Fenster mit dem Betreff {plan.subject!r} ist schon offen - ich öffne kein "
                             "zweites (ich könnte sie nicht unterscheiden); bitte schließen oder speichern", window_open=True)
        started = self.now()
        AtomicWriter(plan.input_file).write_text(plan.compose_source)
        self.launcher.open_compose(plan.argument)
        self._wait_for_window(window, plan)
        self.sleep(self.timing.settle_s)
        pressed = window.save()
        if not pressed.done:
            raise DraftError(f"Den Speichern-Knopf konnte ich nicht drücken ({pressed.reason})", window_open=True)
        found = self._wait_for_draft(plan, started)
        newest = found[0]
        message = self.finder.message(newest.mail_id)
        entry = self._enter(plan, started, newest, sum(c.copies for c in found), message.body_text)
        attachments = self._own_attachments(plan, message.attachments)
        if len(attachments) != len(plan.attachments):
            self.warnings.append(f"Im Entwurf stehen {len(attachments)} Anhänge, übergeben waren "
                                 f"{len(plan.attachments)}.")
        closed = window.close()
        if not closed.done:
            raise DraftError(f"Entwurf Nr. {entry.nr} ist gespeichert und im Buch, aber das Fenster ließ sich nicht "
                             f"schließen ({closed.reason})", window_open=True)
        return entry

    def _wait_for_window(self, window: ComposeWindow, plan: DraftPlan) -> None:
        for _ in range(self.timing.window_polls):
            self.sleep(self.timing.window_poll_s)
            count = window.count()
            if count == 1:
                return
            if count > 1:
                raise DraftError(f"{count} Verfassen-Fenster mit dem Betreff {plan.subject!r} - ich weiß nicht, welches "
                                 "meins ist; nichts gespeichert", window_open=True)
        waited = self.timing.window_polls * self.timing.window_poll_s
        raise DraftError(f"Kein Verfassen-Fenster mit dem Betreff {plan.subject!r} nach {waited:.0f} s", window_open=None)

    def _wait_for_draft(self, plan: DraftPlan, started: dt.datetime) -> list[DraftCandidate]:
        since = (started - dt.timedelta(seconds=self.timing.slack_s)).isoformat(timespec="seconds")
        known = self.book.message_keys()
        for _ in range(self.timing.save_polls):
            self.sleep(self.timing.save_poll_s)
            self.finder.refresh()
            found = self.finder.find(plan.account.account, plan.account.drafts_folder, plan.subject, plan.to, since,
                                     exclude=known)
            if found:
                return found
        waited = self.timing.save_polls * self.timing.save_poll_s
        raise DraftError(f"Speichern nicht bestätigt: nach {waited:.0f} s kein neuer Entwurf im Ordner "
                         f"{plan.account.drafts_folder} des Kontos {plan.account.account} - bitte selbst speichern "
                         "oder schließen", window_open=True)

    def _enter(self, plan: DraftPlan, started: dt.datetime, newest: DraftCandidate, copies: int,
               saved_text: str) -> DraftEntry:
        AtomicWriter(self.paths.draft_file(plan.nr)).write_text(saved_text)
        entry = DraftEntry(
            nr=plan.nr, created=started.isoformat(timespec="seconds"), account=plan.account.account,
            sender=plan.account.address, to=plan.to, subject=plan.subject,
            attachments=tuple((p.name, h) for p, h in plan.attachments), input_sha256=plan.input_sha256,
            text_sha256=DraftText.sha256(saved_text), mail_id=newest.mail_id, message_key=newest.message_key,
            drafts_folder=plan.account.drafts_folder, sent_folder=plan.account.sent_folder, copies=copies,
            status=DraftStatus(DraftStatus.UNCHANGED, started.isoformat(timespec="seconds"), mail_id=newest.mail_id,
                               message_key=newest.message_key, folder=newest.folder, copies=copies,
                               text_sha256=DraftText.sha256(saved_text), text_differs=False))
        self.book.add(entry)
        if entry.text_sha256 != plan.input_sha256:
            changes, more = DraftDiff.capped(DraftDiff(plan.text, saved_text).changes())
            self.warnings.append("Thunderbird hat den Text beim Speichern verändert (etwa eine Signatur angefügt); "
                                 "verglichen wird künftig mit dem gespeicherten Entwurf:")
            self.warnings += ["  " + c for c in changes] + ([f"  … und {more} weitere"] if more else [])
        return entry
