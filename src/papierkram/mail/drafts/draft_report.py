"""How a draft and its check are shown (text lines and JSON), shared by 'stand', 'liste' and the refusal of
'speichern'. The changed sentences are capped (DraftDiff.MAX_LINES) with a closing '… und N weitere' - never
the whole text. Also the block of old drafts after 'speichern' and 'liste' (head lines only, capped likewise)."""
from __future__ import annotations

import datetime as dt

from .draft_check import DraftCheck
from .draft_diff import DraftDiff
from .draft_entry import DraftEntry
from .draft_status import DraftStatus
from .old_draft import OldDraft


class DraftReport:
    OLD_MAX_LINES = 10          # old drafts shown as text; --json lists them all

    def __init__(self, limit: int = DraftDiff.MAX_LINES):
        self.limit = limit

    @staticmethod
    def when(iso: str) -> str:
        return dt.datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")

    def title(self, entry: DraftEntry) -> str:
        return f"Entwurf Nr. {entry.nr} vom {self.when(entry.created)} an {', '.join(entry.to)} („{entry.subject}“)"

    def lines(self, check: DraftCheck) -> list[str]:
        status = check.status
        lines = [f"{self.title(check.entry)}: {status.label}."]
        if status.state == DraftStatus.MISSING:
            lines.append(f"  Weder im Ordner {check.entry.drafts_folder} noch in {check.entry.sent_folder} des Kontos "
                         f"{check.entry.account} (gelöscht, verschoben oder Betreff/Empfänger geändert).")
            return lines
        copies = f", {status.copies} Kopien - die jüngste zählt" if status.copies > 1 else ""
        lines.append(f"  Mail {status.mail_id} im Ordner {status.folder} ({check.entry.account}){copies}.")
        if status.state == DraftStatus.SENT:
            lines.append("  Der gesendete Text weicht vom Entwurf ab." if status.text_differs
                         else "  Gesendet wie gespeichert.")
        shown, more = DraftDiff.capped(check.changes, self.limit)
        if shown:
            lines.append("  Geänderte Sätze (- Entwurf, + jetzt):")
            lines += ["    " + c for c in shown]
            if more:
                lines.append(f"    … und {more} weitere")
        return lines

    def to_dict(self, check: DraftCheck) -> dict:
        shown, more = DraftDiff.capped(check.changes, self.limit)
        return {**self.entry_dict(check.entry), "zustand": check.status.state, "zustand_text": check.status.label,
                "stand": check.status.to_dict(), "aenderungen": shown, "weitere_aenderungen": more}

    @staticmethod
    def entry_dict(entry: DraftEntry) -> dict:
        data = entry.to_dict()
        data.pop("stand")
        return data

    def list_line(self, entry: DraftEntry) -> str:
        status = entry.status
        state = f"{status.label} (Stand {self.when(status.checked_at)})" if status else "nie geprüft"
        return (f"{entry.nr:>3}  {self.when(entry.created)}  {entry.account}  an {', '.join(entry.to)}  "
                f"„{entry.subject}“  {state}")

    def list_dict(self, entry: DraftEntry) -> dict:
        return {**self.entry_dict(entry), "zustand": entry.status.state if entry.status else None,
                "stand": entry.status.to_dict() if entry.status else None}

    # --- old drafts (OldDraftSearch) ------------------------------------------------------------------------
    def old_block(self, old: list[OldDraft], days: int) -> list[str]:
        """the block after 'speichern' and 'liste': a title, at most OLD_MAX_LINES drafts (oldest first), the
        counter line and what the agent has to do; nothing at all when there is no old draft"""
        if not old:
            return []
        shown, more = DraftDiff.capped([self.old_line(d) for d in old], self.OLD_MAX_LINES)
        lines = [f"Alte Entwürfe: {len(old)} im Entwurfsordner, älter als {days} Tage (älteste zuerst):"]
        lines += ["  " + line for line in shown] + ([f"  … und {more} weitere"] if more else [])
        lines.append("Für den Agenten: Gunnar diese Entwürfe vorlegen und fragen, ob sie noch aktuell sind und ob er die "
                     "nicht mehr aktuellen löscht - löschen kann sie nur er in Thunderbird.")
        return lines

    @staticmethod
    def old_line(draft: OldDraft) -> str:
        day = dt.datetime.fromisoformat(draft.date).strftime("%d.%m.%Y")
        nr = f"  (Nr. {draft.nr})" if draft.nr is not None else ""
        return (f"{day}  {draft.account}  an {', '.join(draft.to) or '(niemand)'}  "
                f"„{draft.subject or '(ohne Betreff)'}“{nr}")
