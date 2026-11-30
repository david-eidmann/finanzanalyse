"""Mail conversations (.mailtext, written by 'dokumente mailtexte'): ConversationFile.parse, then the
reading text of ConversationText - the mails in date order, each with its header lines, text repeated from
earlier mails left out. A file that is not exactly the format is unreadable (never a guess); a real
mail file (.eml) is no .mailtext and stays unsupported (FileTypes)."""
from __future__ import annotations

from pathlib import Path

from ..mailtext.conversation_file import ConversationFile
from ..mailtext.conversation_text import ConversationText
from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .local_text_reader import LocalTextReader


class MailConversationReader(LocalTextReader):
    def read(self, path: Path) -> ExtractedText:
        try:
            mails = ConversationFile.parse(path.read_bytes())
        except UnreadableDocumentError as e:
            raise UnreadableDocumentError(f"{path.name}: {e}") from None
        return ConversationText(mails).extracted()
