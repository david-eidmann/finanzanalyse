"""Builders for invented mbox content and a fake Thunderbird profile (tests only)."""
import base64
from pathlib import Path

NL = b"\r\n"
PDF_BYTES = b"%PDF-1.4\n% invented test pdf\n" + bytes(range(256)) * 3 + b"\n%%EOF\n"


def make_message(message_id: str | None, subject: str, sender: str = "Erika Muster <erika@example.com>",
                 to: str = "gunnar@example.de", body: str = "Hallo Welt", status: str = "0001",
                 date: str = "Tue, 26 Nov 2026 12:00:00 +0000", separator_date: str = "Tue Nov 26 10:00:00 2026",
                 html: str | None = None, attachments: list[tuple[str, str, bytes]] | None = None,
                 extra_headers: list[str] | None = None, content_type_charset: str = "utf-8") -> bytes:
    """one message as Thunderbird stores it: separator line, CRLF lines, X-Mozilla-Status.
    attachments: [(content_type, Content-Disposition parameter text, data)], e.g.
    ("application/pdf", 'filename="rechnung.pdf"', PDF_BYTES)"""
    lines = [f"From - {separator_date}", f"X-Mozilla-Status: {status}", "X-Mozilla-Status2: 00000000"]
    if message_id:
        lines.append(f"Message-ID: <{message_id}>")
    if date:
        lines.append(f"Date: {date}")
    lines += [f"From: {sender}", f"To: {to}", f"Subject: {subject}", "MIME-Version: 1.0"]
    lines += extra_headers or []
    head = [line.encode("utf-8") for line in lines]
    body_bytes = body.encode("utf-8")
    if attachments or html is not None:
        boundary = "----=_Part_42"
        head.append(f'Content-Type: multipart/mixed; boundary="{boundary}"'.encode())
        parts = []
        if html is not None and body:
            alt = "----=_Alt_7"
            parts.append(f'Content-Type: multipart/alternative; boundary="{alt}"'.encode() + NL + NL
                         + f"--{alt}".encode() + NL + b"Content-Type: text/plain; charset=utf-8" + NL + NL
                         + body_bytes + NL + f"--{alt}".encode() + NL
                         + b"Content-Type: text/html; charset=utf-8" + NL + NL + html.encode() + NL
                         + f"--{alt}--".encode())
        elif html is not None:
            parts.append(b"Content-Type: text/html; charset=utf-8" + NL + NL + html.encode())
        else:
            parts.append(b"Content-Type: text/plain; charset=utf-8" + NL + NL + body_bytes)
        for ctype, disposition, data in attachments or []:
            b64 = base64.encodebytes(data).replace(b"\n", b"\r\n")
            parts.append(f"Content-Type: {ctype}".encode() + NL
                         + f"Content-Disposition: attachment; {disposition}".encode() + NL
                         + b"Content-Transfer-Encoding: base64" + NL + NL + b64.rstrip())
        content = b"".join(f"--{boundary}".encode() + NL + p + NL for p in parts) + f"--{boundary}--".encode()
    else:
        head.append(f"Content-Type: text/plain; charset={content_type_charset}".encode())
        content = body_bytes
    return NL.join(head) + NL + NL + content + NL + NL


def pdf_attachment(name: str = "rechnung.pdf"):
    return ("application/pdf", f'filename="{name}"', PDF_BYTES)


class FakeProfile:
    """<root>/ImapMail/imap.example.de/{INBOX,Sent,INBOX.sbd/Rechnungen} plus prefs.js"""

    ACCOUNT = "imap.example.de"

    def __init__(self, root: Path):
        self.path = Path(root) / "profile"
        self.account_dir = self.path / "ImapMail" / self.ACCOUNT
        self.inbox = self.account_dir / "INBOX"
        self.sent = self.account_dir / "Sent"
        self.rechnungen = self.account_dir / "INBOX.sbd" / "Rechnungen"
        self.rechnungen.parent.mkdir(parents=True)
        for mbox in (self.inbox, self.sent, self.rechnungen):
            mbox.write_bytes(b"")
        (self.account_dir / "INBOX.msf").write_bytes(b"")
        (self.path / "prefs.js").write_text(
            f'user_pref("mail.server.server2.directory-rel", "[ProfD]ImapMail/{self.ACCOUNT}");\n',
            encoding="utf-8")

    def write(self, mbox: Path, *messages: bytes) -> None:
        mbox.write_bytes(b"".join(messages))

    def append(self, mbox: Path, *messages: bytes) -> None:
        with open(mbox, "ab") as f:
            f.write(b"".join(messages))

    def snapshot(self) -> dict[str, bytes]:
        """every file of the profile with its content (to prove nothing was written)"""
        return {str(p.relative_to(self.path)): p.read_bytes() for p in sorted(self.path.rglob("*")) if p.is_file()}
