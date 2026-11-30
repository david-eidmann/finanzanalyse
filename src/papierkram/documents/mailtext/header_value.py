"""The one rule for a value that stands on a header line of a conversation file (ConversationFile) and of
its reading text (ConversationText): every run of whitespace - line breaks of any kind included (CR, LF,
vertical tab, form feed, U+2028 ...) - becomes one blank, no blank at either end. A subject with a line
break is folded into one line; a value made only of blanks is ''. NUL characters are dropped.

encodable(text): the text as UTF-8 can store it - a lone surrogate (a broken UTF-7 part of a mail)
becomes U+FFFD; used for header values and bodies, so rendering a conversation never fails."""
from __future__ import annotations


class HeaderValue:
    @staticmethod
    def encodable(text: str) -> str:
        return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")

    @classmethod
    def clean(cls, value: str | None) -> str:
        return " ".join(cls.encodable(str(value or "")).replace("\x00", "").split())
