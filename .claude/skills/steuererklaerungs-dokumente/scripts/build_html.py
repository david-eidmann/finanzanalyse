"""Erzeugt die beiden Seiten einer Steuermappe (Skill steuererklaerungs-dokumente):

- 00_Zusammenfassung_Steuer_<Jahr>.html aus 00_Zusammenfassung_Steuer_<Jahr>.md, Nachweise/Zahlungen_<Jahr>.md und dem
  Ordner Nachweise (jede Archiv-Kennung ein Link, je Abschnitt die Liste seiner Dateien, Status-Übersicht);
- 01_Kurzfassung_Steuerberater.html aus 01_Kurzfassung_Steuerberater.md (gleicher Renderer; jeder Betrag, jedes Datum
  und jede Kennung der Kurzfassung muss auch in der Zusammenfassung stehen).

Aufruf:  py -3 build_html.py "<Ordner>" [--verboten WORT]... [-v]

Nur Standardbibliothek. Erst wird alles gerendert und geprüft, dann werden beide Seiten geschrieben (je über eine
temp_-Datei im selben Ordner, dann atomar umbenannt). Markdown, das der Generator nicht sicher darstellen kann, und
jede Verletzung der Form brechen mit Datei und Zeile ab (BuildError), statt dass Inhalt still verloren geht.

Form, die der Generator verlangt: jede Tabelle in einem nummerierten Abschnitt (## NN ...) der Zusammenfassung hat
als letzte Spalte „Status“; daraus kommt die Status-Markierung. Ein Abschnitt NN hat den Ordner Nachweise/NN_<Name>/
und nennt dessen Namen in der Überschrift. Nachweis-Dateien tragen die 8-stellige Archiv-Kennung vor der Endung.
"""
from __future__ import annotations

import argparse
import html
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, unquote

LOG = logging.getLogger("build_html")

EVIDENCE_DIR = "Nachweise"
SHORT_MD = "01_Kurzfassung_Steuerberater.md"
SHORT_HTML = "01_Kurzfassung_Steuerberater.html"
SUMMARY_RE = re.compile(r"^00_Zusammenfassung_Steuer_(\d{4})\.md$")

ID_RE = re.compile(r"_([0-9a-f]{8})\.[A-Za-z0-9]+$")
HEX8_RE = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{8}(?![0-9A-Za-z])")

# Status-Markierung: Reihenfolge = Vorrang. Schlüssel, Beschriftung, Erläuterung.
STATUSES = (
    ("fehlt", "fehlt", "Papier oder Betrag nicht im Archiv"),
    ("nicht-ansetzbar", "nicht ansetzbar", "laut Zusammenfassung nicht ansetzbar"),
    ("nur-buchung", "nur Buchung", "nur Kontoauszug"),
    ("belegt", "belegt", "Papier liegt vor"),
    ("offen", "offen", "sonst: Zahlung nicht auf den eigenen Konten, Angabe ohne Papier, Entscheidung beim Steuerberater"),
)
STATUS_LABEL = {key: label for key, label, _ in STATUSES}


class BuildError(Exception):
    """Die Mappe verletzt die Form; nichts wird geschrieben."""


class RenderError(BuildError):
    """Markdown, das nicht treu dargestellt werden kann (mit Datei und Zeile)."""

    def __init__(self, source: str, line_no: int, line: str, reason: str):
        super().__init__(f"{source}:{line_no}: {reason}\n    >> {line}")


@dataclass(frozen=True)
class Folder:
    """Die Steuermappe eines Jahres: Ordner, Jahr und die festen Dateinamen der Form."""

    root: Path
    year: str

    @classmethod
    def find(cls, root: Path) -> "Folder":
        if not root.is_dir():
            raise BuildError(f"Ordner fehlt: {root}")
        years = [m.group(1) for p in root.iterdir() if p.is_file() and (m := SUMMARY_RE.match(p.name))]
        if len(years) != 1:
            raise BuildError(f"{root}: genau eine Datei 00_Zusammenfassung_Steuer_<Jahr>.md erwartet, gefunden {len(years)}")
        folder = cls(root, years[0])
        for path in (root / SHORT_MD, root / EVIDENCE_DIR / folder.payments_md):
            if not path.is_file():
                raise BuildError(f"Datei fehlt: {path}")
        return folder

    @property
    def summary_md(self) -> str:
        return f"00_Zusammenfassung_Steuer_{self.year}.md"

    @property
    def summary_html(self) -> str:
        return f"00_Zusammenfassung_Steuer_{self.year}.html"

    @property
    def payments_md(self) -> str:
        return f"Zahlungen_{self.year}.md"

    @property
    def generated(self) -> tuple[str, str]:
        """in diesem Lauf geschrieben; Links darauf sind gültig"""
        return self.summary_html, SHORT_HTML

    def other_files(self) -> list[str]:
        """weitere Markdown-Dateien im Ordner (ältere Arbeitsdateien): im Fuß der Zusammenfassung verlinkt"""
        return sorted(p.name for p in self.root.glob("*.md") if p.name not in (self.summary_md, SHORT_MD))


@dataclass
class EvidenceFile:
    path: Path
    rel_url: str
    archive_id: str
    section: str  # "01".."13"


class EvidenceIndex:
    """Alle Dateien unter Nachweise/, nach Archiv-Kennung und nach Abschnitt."""

    def __init__(self, root: Path):
        self.root = root
        self.by_id: dict[str, EvidenceFile] = {}
        self.by_section: dict[str, list[EvidenceFile]] = {}
        self.folders: dict[str, Path] = {}
        base = root / EVIDENCE_DIR
        if not base.is_dir():
            raise BuildError(f"Ordner fehlt: {base}")
        for folder in sorted(p for p in base.iterdir() if p.is_dir()):
            number = folder.name[:2]
            if not re.match(r"^\d\d_", folder.name):
                raise BuildError(f"Ordner ohne Abschnittsnummer NN_: {folder}")
            self.folders[number] = folder
            files = []
            for file in sorted(p for p in folder.rglob("*") if p.is_file()):
                match = ID_RE.search(file.name)
                if not match:
                    raise BuildError(f"Datei ohne 8-stellige Archiv-Kennung vor der Endung: {file}")
                rel = file.relative_to(root).as_posix()
                entry = EvidenceFile(file, quote(rel), match.group(1), number)
                if entry.archive_id in self.by_id:
                    raise BuildError(f"Archiv-Kennung doppelt: {file} und {self.by_id[entry.archive_id].path}")
                self.by_id[entry.archive_id] = entry
                files.append(entry)
            self.by_section[number] = files

    def count(self) -> int:
        return len(self.by_id)


@dataclass
class LinkStats:
    evidence_links: int = 0
    resolved: int = 0
    unresolved: list[str] = field(default_factory=list)
    file_links: int = 0  # andere relative Dateien/Ordner
    referenced_ids: set[str] = field(default_factory=set)
    targets: list[str] = field(default_factory=list)  # relative URLs zur Prüfung


class InlineRenderer:
    """Zeilen-Markdown (fett, Code, Nachweis-Kennungen) nach HTML."""

    CODE_EVIDENCE = re.compile(r"^(?:(\d\d)\\)?…_([0-9a-f]{8})(\.[A-Za-z0-9]+)?$")
    CODE_FOLDER = re.compile(r"^Nachweise\\(\d\d_[A-Za-z0-9_]+)\\$")
    SECTION_REF = re.compile(r"Abschnitt(e?) (\d\d)(?![\d.,])")

    def __init__(self, folder: Folder, evidence: EvidenceIndex, stats: LinkStats, section_numbers: set[str],
                 anchor_page: str = ""):
        self.folder = folder
        self.root = folder.root
        self.payments_ref = re.compile(re.escape(folder.payments_md) + r"(?: \((\d\d)\)|, (\d\d))?")
        self.evidence = evidence
        self.stats = stats
        self.section_numbers = section_numbers
        # Seite, auf der die Anker #abschnitt-NN / #zahlungen-NN liegen ("" = diese Seite).
        self.anchor_page = quote(anchor_page)
        self.source = ""
        self.line_no = 0
        self.line = ""

    def at(self, source: str, line_no: int, line: str) -> "InlineRenderer":
        self.source, self.line_no, self.line = source, line_no, line
        return self

    def fail(self, reason: str) -> RenderError:
        return RenderError(self.source, self.line_no, self.line, reason)

    def render(self, text: str) -> str:
        if text.count("`") % 2:
            raise self.fail("ungerade Zahl von Backticks")
        parts = text.split("`")
        codes: list[str] = []
        plain_parts = []
        for index, part in enumerate(parts):
            if index % 2:
                codes.append(self.render_code(part))
                plain_parts.append(f"\x00{len(codes) - 1}\x00")
            else:
                plain_parts.append(self.check_plain(part))
        out = html.escape("".join(plain_parts), quote=False)
        if out.count("**") % 2:
            raise self.fail("ungerade Zahl von ** (Fettdruck)")
        out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out, flags=re.S)
        if "*" in out:
            raise self.fail("einzelnes * (Kursiv o. Ä.) wird nicht unterstützt")
        out = self.payments_ref.sub(self._payments_link, out)
        out = self.SECTION_REF.sub(self._section_link, out)
        return re.sub("\x00(\\d+)\x00", lambda m: codes[int(m.group(1))], out)

    def check_plain(self, part: str) -> str:
        if re.search(r"\[[^\]]*\]\(", part) or "<" in part and re.search(r"<[A-Za-z/]", part):
            raise self.fail("Markdown-Link oder HTML im Text wird nicht unterstützt")
        if re.search(r"(?<![\w*])_[^_\s][^_]*_(?!\w)", part):
            raise self.fail("_kursiv_ wird nicht unterstützt")
        hit = HEX8_RE.search(part)
        if hit and not hit.group(0).isdigit():
            raise self.fail(f"Kennung {hit.group(0)} außerhalb von Backticks")
        return part

    def _payments_link(self, m: re.Match) -> str:
        number = m.group(1) or m.group(2)
        anchor = f"zahlungen-{number}" if number else "zahlungen"
        return f'<a class="intern" href="{self.anchor_page}#{anchor}">{m.group(0)}</a>'

    def _section_link(self, m: re.Match) -> str:
        number = m.group(2)
        if number not in self.section_numbers:
            return m.group(0)
        return f'<a class="intern" href="{self.anchor_page}#abschnitt-{number}">{m.group(0)}</a>'

    def render_code(self, code: str) -> str:
        shown = html.escape(code, quote=False)
        m = self.CODE_EVIDENCE.match(code) or (re.fullmatch(r"()([0-9a-f]{8})()", code))
        if m:
            return self.evidence_link(code, m.group(1) or None, m.group(2), m.group(3) or None)
        m = self.CODE_FOLDER.match(code)
        if m:
            target = self.root / EVIDENCE_DIR / m.group(1)
            if not target.is_dir():
                raise self.fail(f"Ordner fehlt: {target}")
            return self.file_link(f"{EVIDENCE_DIR}/{m.group(1)}/", shown, "Ordner öffnen")
        if code == f"{EVIDENCE_DIR}\\{self.folder.payments_md}":
            return f'<a class="intern" href="{self.anchor_page}#zahlungen"><code>{shown}</code></a>'
        if code.endswith((".md", ".html")) and "\\" not in code and "/" not in code:
            if not (self.root / code).is_file() and code not in self.folder.generated:
                raise self.fail(f"Datei fehlt: {code}")
            return self.file_link(code, shown, "Datei öffnen")
        return f"<code>{shown}</code>"

    def file_link(self, rel: str, shown: str, title: str) -> str:
        url = quote(rel)
        self.stats.file_links += 1
        self.stats.targets.append(url)
        return f'<a class="datei" href="{url}" title="{html.escape(title)}"><code>{shown}</code></a>'

    def evidence_link(self, code: str, folder: str | None, archive_id: str, ext: str | None) -> str:
        shown = html.escape(code, quote=False)
        self.stats.evidence_links += 1
        entry = self.evidence.by_id.get(archive_id)
        if entry is None:
            if ext or folder:
                raise self.fail(f"Nachweis {code} mit Endung/Ordner, aber keine Datei mit Kennung {archive_id}")
            self.stats.unresolved.append(archive_id)
            return (f'<span class="fehlend"><code>{shown}</code> '
                    f'<span class="fehlend-text">(nicht in der Mappe)</span></span>')
        if ext and entry.path.suffix != ext:
            raise self.fail(f"Endung {ext} passt nicht zu {entry.path.name}")
        if folder and entry.section != folder:
            raise self.fail(f"Ordner {folder} passt nicht zu {entry.path}")
        self.stats.resolved += 1
        self.stats.referenced_ids.add(archive_id)
        self.stats.targets.append(entry.rel_url)
        return (f'<a class="nachweis" href="{entry.rel_url}" title="{html.escape(entry.path.name)}">'
                f'<code>{shown}</code></a>')


class StatusClassifier:
    """Leitet die Status-Markierung aus dem Text der Statusspalte ab (der Text bleibt maßgeblich).
    Leere Zelle (z. B. Summenzeile): keine Markierung."""

    OPEN = re.compile(r"nicht auf [\w-]+ konten|nicht belegt|frage an den steuerberater|→ steuerberater")

    @classmethod
    def classify(cls, text: str) -> str | None:
        t = re.sub(r"\s+", " ", re.sub(r"[*`]", "", text)).strip().lower()
        if not t:
            return None
        if "nicht ansetzbar" in t:
            return "nicht-ansetzbar"
        if re.search(r"\bfehl(t|en)\b", t):
            return "fehlt"
        if t.startswith("nur buchung"):
            return "nur-buchung"
        if cls.OPEN.search(t):
            return "offen"
        if re.search(r"\bbelegt\b", t):
            return "belegt"
        return "offen"


@dataclass
class Block:
    kind: str  # heading, para, quote, table, ul, ol, hr
    line_no: int
    lines: list[str]
    level: int = 0


class BlockParser:
    """Zerlegt Markdown in Blöcke; unbekannte Konstrukte führen zu RenderError."""

    def __init__(self, source: str, text: str):
        self.source = source
        self.lines = text.splitlines()

    def parse(self) -> list[Block]:
        blocks: list[Block] = []
        i = 0
        n = len(self.lines)
        while i < n:
            line = self.lines[i]
            no = i + 1
            if not line.strip():
                i += 1
                continue
            if re.match(r"^(```|~~~|\* |\+ |#{4,}|!\[|<|\t|    \S)", line):
                raise RenderError(self.source, no, line, "Markdown-Konstrukt wird nicht unterstützt")
            if line.strip() == "---":
                blocks.append(Block("hr", no, [line]))
                i += 1
            elif m := re.match(r"^(#{1,3}) (.+)$", line):
                blocks.append(Block("heading", no, [m.group(2)], len(m.group(1))))
                i += 1
            elif line.startswith(">"):
                start = i
                while i < n and self.lines[i].startswith(">"):
                    i += 1
                blocks.append(Block("quote", start + 1, [re.sub(r"^> ?", "", x) for x in self.lines[start:i]]))
            elif line.startswith("|"):
                start = i
                while i < n and self.lines[i].startswith("|"):
                    i += 1
                blocks.append(Block("table", start + 1, self.lines[start:i]))
            elif re.match(r"^(- |\d+\. )", line):
                kind = "ul" if line.startswith("- ") else "ol"
                marker = r"^- " if kind == "ul" else r"^\d+\. "
                start = i
                items: list[str] = []
                while i < n and self.lines[i].strip():
                    cur = self.lines[i]
                    if re.match(marker, cur):
                        items.append(re.sub(marker, "", cur))
                    elif re.match(r"^ {2,}\S", cur) and items:
                        items[-1] += " " + cur.strip()
                    else:
                        raise RenderError(self.source, i + 1, cur, "Zeile in Liste weder Punkt noch Fortsetzung")
                    i += 1
                blocks.append(Block(kind, start + 1, items))
            else:
                start = i
                while i < n and self.lines[i].strip() and not re.match(r"^(\||>|#|- |\d+\. |---\s*$)", self.lines[i]):
                    if self.lines[i].startswith(" "):
                        raise RenderError(self.source, i + 1, self.lines[i], "eingerückte Zeile im Absatz")
                    i += 1
                blocks.append(Block("para", start + 1, self.lines[start:i]))
        return blocks


class TableRenderer:
    """Markdown-Tabelle nach HTML. Letzte Spalte „Status“: Markierung je Zeile. In einem nummerierten Abschnitt
    der Zusammenfassung (status_required) ist diese Spalte Pflicht."""

    def __init__(self, inline: InlineRenderer, classifier: StatusClassifier):
        self.inline = inline
        self.classifier = classifier

    @staticmethod
    def split_row(source: str, no: int, line: str) -> list[str]:
        if not line.rstrip().endswith("|"):
            raise RenderError(source, no, line, "Tabellenzeile endet nicht mit |")
        inner = line.strip()[1:-1]
        if "\\|" in inner:
            raise RenderError(source, no, line, "maskiertes | in Zelle wird nicht unterstützt")
        return [c.strip() for c in inner.split("|")]

    def render(self, block: Block, source: str, section: str | None, counts: dict[str, int],
               status_source: bool, status_required: bool) -> str:
        rows = [self.split_row(source, block.line_no + k, line) for k, line in enumerate(block.lines)]
        if len(rows) < 3:
            raise RenderError(source, block.line_no, block.lines[0], "Tabelle ohne Datenzeilen")
        header, sep, body = rows[0], rows[1], rows[2:]
        if len(sep) != len(header) or not all(re.fullmatch(r":?-{3,}:?", c) for c in sep):
            raise RenderError(source, block.line_no + 1, block.lines[1], "Trennzeile der Tabelle ungültig")
        aligns = ["right" if c.endswith(":") else "left" for c in sep]
        status_col = header[-1] == "Status" and status_source
        if status_required and not status_col:
            raise RenderError(source, block.line_no, block.lines[0],
                              f"Tabelle in Abschnitt {section} ohne letzte Spalte „Status“ (Form: belegt / nur Buchung / "
                              f"fehlt / nicht ansetzbar / offen)")
        labels = [re.sub(r"[*`]", "", h) for h in header]
        cls = "tabelle status-tabelle" if status_col else "tabelle"
        out = [f'<div class="tabelle-rahmen"><table class="{cls}">', "<thead><tr>"]
        for k, h in enumerate(header):
            self.inline.at(source, block.line_no, block.lines[0])
            out.append(f'<th class="{aligns[k]}">{self.inline.render(h)}</th>')
        out.append("</tr></thead><tbody>")
        for k, cells in enumerate(body):
            no = block.line_no + 2 + k
            line = block.lines[2 + k]
            if len(cells) != len(header):
                raise RenderError(source, no, line, f"{len(cells)} Zellen statt {len(header)}")
            self.inline.at(source, no, line)
            first_plain = re.sub(r"[*`]", "", cells[0])
            status = self.classifier.classify(cells[-1]) if status_col else None
            if status:
                counts[status] = counts.get(status, 0) + 1
                LOG.debug("%s %s | %s -> %s", source, section, first_plain[:40], status)
            attr = f' data-status="{status}"' if status else ""
            row_cls = f' class="st-{status}"' if status else ""
            out.append(f"<tr{attr}{row_cls}>")
            for c, cell in enumerate(cells):
                content = self.inline.render(cell)
                if status_col and c == len(cells) - 1 and status:
                    content = f"{self.badge(status)} {content}"
                out.append(f'<td class="{aligns[c]}" data-label="{html.escape(labels[c])}">{content}</td>')
            out.append("</tr>")
        out.append("</tbody></table></div>")
        return "\n".join(out)

    @staticmethod
    def badge(status: str) -> str:
        return f'<span class="badge b-{status}">{STATUS_LABEL[status]}</span>'


@dataclass
class Section:
    number: str
    anchor: str
    title_html: str
    counts: dict[str, int] = field(default_factory=dict)


class DocumentRenderer:
    """Rendert eine Markdown-Datei; Abschnitte mit Nummer bekommen die Dateiliste ihres Ordners."""

    def __init__(self, folder: Folder, evidence: EvidenceIndex, inline: InlineRenderer, tables: TableRenderer):
        self.folder = folder
        self.evidence = evidence
        self.inline = inline
        self.tables = tables
        self.sections: list[Section] = []
        self.toc: list[tuple[int, str, str]] = []
        self.mentioned_ids: set[str] = set()  # vor dem Rendern gesetzt: alle Kennungen der Zusammenfassung

    @staticmethod
    def slug(text: str) -> str:
        s = re.sub(r"[`*]", "", text).lower()
        for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
            s = s.replace(a, b)
        return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60]

    def join_para(self, source: str, block: Block) -> str:
        # Fettdruck kann über Zeilen gehen: den ganzen Absatz auf einmal rendern. Zeilen, die mit einer fetten
        # Bezeichnung „**X:**“ oder „Status:“ beginnen, beginnen eine neue Zeile (\x01 -> <br>), sonst Leerzeichen.
        text = block.lines[0]
        for line in block.lines[1:]:
            text += ("\x01" if re.match(r"^(\*\*[^*]+:\*\*|Status: )", line) else "\n") + line
        rendered = self.inline.at(source, block.line_no, " / ".join(block.lines)).render(text)
        return rendered.replace("\x01", "<br>").replace("\n", " ")

    def render(self, source: str, text: str, mode: str) -> str:
        """mode 'summary': h1->h1, h2->h2 (mit Dateiliste je Abschnitt NN). mode 'short': h1->h1, h2->h2 ohne
        Dateilisten. mode 'payments': h1->h2 (#zahlungen), h2->h3 (#zahlungen-NN)."""
        blocks = BlockParser(source, text).parse()
        out: list[str] = []
        current: Section | None = None
        open_section = False

        def close():
            nonlocal current, open_section
            if current is not None and mode == "summary":
                out.append(self.file_list(current.number))
            if open_section:
                out.append("</section>")
            current, open_section = None, False

        for block in blocks:
            if block.kind == "heading":
                level = block.level + (1 if mode == "payments" else 0)
                raw = block.lines[0]
                inner = self.inline.at(source, block.line_no, raw).render(raw)
                num = re.match(r"^(\d\d) ", raw)
                if mode in ("summary", "short") and block.level == 1:
                    out.append(f"<h1>{inner}</h1>")
                    continue
                if mode == "payments" and block.level == 1:
                    out.append(f'<h2 id="zahlungen">Anhang: {inner}</h2>')
                    self.toc.append((2, "zahlungen", f"Anhang: Zahlungen {self.folder.year} (nur als Buchung belegt)"))
                    continue
                if block.level == 2:
                    close()
                    if num and mode == "summary":
                        anchor = f"abschnitt-{num.group(1)}"
                        if num.group(1) not in self.evidence.folders:
                            raise RenderError(source, block.line_no, raw, "kein Ordner Nachweise\\NN_ für diesen Abschnitt")
                        if f"{self.evidence.folders[num.group(1)].name}" not in raw:
                            raise RenderError(source, block.line_no, raw, "Ordnername in der Überschrift passt nicht")
                        current = Section(num.group(1), anchor, inner)
                        self.sections.append(current)
                    elif num and mode == "payments":
                        anchor = f"zahlungen-{num.group(1)}"
                    else:
                        anchor = ("zahlungen-" if mode == "payments" else "") + self.slug(raw)
                    out.append(f'<section class="abschnitt" id="{anchor}">')
                    open_section = True
                    out.append(f"<h{level}>{inner}</h{level}>")
                    toc_title = re.sub(r"\s*–\s*`Nachweise.*$", "", raw)
                    toc_inner = self.inline.at(source, block.line_no, raw).render(toc_title)
                    self.toc.append((level, anchor, re.sub(r"<[^>]+>", "", toc_inner)))
                    continue
                out.append(f'<h{level} id="{self.slug(raw)}">{inner}</h{level}>')
            elif block.kind == "hr":
                close()
                out.append("<hr>")
            elif block.kind == "para":
                out.append(f"<p>{self.join_para(source, block)}</p>")
            elif block.kind == "quote":
                out.append(f'<blockquote><p>{self.join_para(source, block)}</p></blockquote>')
            elif block.kind in ("ul", "ol"):
                items = "".join(
                    f"<li>{self.inline.at(source, block.line_no, item).render(item)}</li>" for item in block.lines)
                out.append(f"<{block.kind}>{items}</{block.kind}>")
            elif block.kind == "table":
                counts = current.counts if current else {}
                section = current.number if current else None
                out.append(self.tables.render(block, source, section, counts, status_source=mode != "payments",
                                              status_required=mode == "summary" and current is not None))
            else:
                raise RenderError(source, block.line_no, block.lines[0], f"unbekannter Block {block.kind}")
        close()
        return "\n".join(out)

    def file_list(self, number: str) -> str:
        files = self.evidence.by_section[number]
        folder = self.evidence.folders[number]
        rows = []
        for entry in files:
            name = entry.path.name
            date = name[:10] if re.match(r"\d{4}-\d\d-\d\d", name) else ""
            kind = {".pdf": "PDF", ".mailtext": "Mail-Abschrift", ".html": "HTML"}.get(entry.path.suffix.lower(),
                                                                                     entry.path.suffix[1:].upper())
            mentioned = entry.archive_id in self.mentioned_ids
            note = "" if mentioned else ' <span class="nicht-genannt">in der Zusammenfassung nicht genannt</span>'
            self.inline.stats.targets.append(entry.rel_url)
            rows.append(f'<li><a class="nachweis" href="{entry.rel_url}"><code>{html.escape(name)}</code></a>'
                        f' <span class="art">{kind}</span>{note}</li>')
        return (f'<div class="dateiliste"><h3>Alle Dateien im Ordner <code>{html.escape(folder.name)}</code> '
                f'({len(files)})</h3><ul>{"".join(rows)}</ul></div>')


class FullPageBuilder:
    """00_Zusammenfassung_Steuer_<Jahr>.html: ganze Zusammenfassung, Dateilisten, Zahlungen als Anhang."""

    def __init__(self, folder: Folder, evidence: EvidenceIndex):
        self.folder = folder
        self.evidence = evidence
        self.stats = LinkStats()
        summary_text = (folder.root / folder.summary_md).read_text(encoding="utf-8")
        section_numbers = set(re.findall(r"^## (\d\d) ", summary_text, flags=re.M))
        self.inline = InlineRenderer(folder, evidence, self.stats, section_numbers)
        self.doc = DocumentRenderer(folder, self.evidence, self.inline, TableRenderer(self.inline, StatusClassifier()))
        self.summary_text = summary_text
        self.doc.mentioned_ids = set(re.findall(r"`(?:\d\d\\)?(?:…_)?([0-9a-f]{8})(?:\.[A-Za-z0-9]+)?`", summary_text))
        self.payments_text = (folder.root / EVIDENCE_DIR / folder.payments_md).read_text(encoding="utf-8")

    def check_counts(self) -> None:
        for m in re.finditer(r"^## (\d\d) .*\((\d+) Dateien?\)", self.summary_text, flags=re.M):
            have = len(self.evidence.by_section.get(m.group(1), []))
            if have != int(m.group(2)):
                raise BuildError(f"{self.folder.summary_md}: Abschnitt {m.group(1)} nennt {m.group(2)} Dateien, "
                                 f"im Ordner liegen {have}")
        covered = {s.number for s in self.doc.sections}
        missing = set(self.evidence.folders) - covered
        if missing:
            raise BuildError(f"Ordner ohne Abschnitt in der Zusammenfassung: {sorted(missing)}")

    def build(self) -> str:
        f = self.folder
        summary_html = self.doc.render(f.summary_md, self.summary_text, "summary")
        payments_html = self.doc.render(f.payments_md, self.payments_text, "payments")
        self.check_counts()
        body = PAGE_TEMPLATE.format(css=CSS, script=SCRIPT, body_class="voll",
                                    title=f"Einkommensteuer {f.year} – Zusammenfassung",
                                    body=f"{summary_html}\n<hr>\n{payments_html}\n{self.footer_html()}")
        return PageAssembler.insert_front(body, self.notes() + self.toc_html() + self.overview_html())

    def notes(self) -> str:
        legend = "".join(f"<li>{TableRenderer.badge(k)} {html.escape(text)}</li>" for k, _, text in STATUSES)
        summary_md, payments_md = self.folder.summary_md, self.folder.payments_md
        return f"""
<p class="kurz-link"><strong>Kurzfassung für den Steuerberater</strong> (Zahlen, Entscheidungen, fehlende Papiere auf zwei Seiten):
<a class="datei" href="{quote(SHORT_HTML)}"><code>{SHORT_HTML}</code></a></p>
<aside class="hinweise" aria-label="Hinweise zu dieser Seite">
  <p><strong>Zu dieser Seite:</strong> erzeugt aus <a class="datei" href="{quote(summary_md)}"><code>{summary_md}</code></a>
  (maßgeblich) und <a class="datei" href="{quote(EVIDENCE_DIR + '/' + payments_md)}"><code>Nachweise\\{payments_md}</code></a>.
  Jede Archiv-Kennung ist ein Link auf die Datei in <code>Nachweise</code>; Kennungen ohne Datei in dieser Mappe sind als
  <span class="fehlend-text">(nicht in der Mappe)</span> markiert. Unter jedem Abschnitt stehen alle Dateien seines Ordners.</p>
  <p><strong>Status-Markierung</strong> (von dieser Seite ergänzt, aus der Spalte „Status“ abgeleitet; maßgeblich ist der Text daneben):</p>
  <ul class="legende">{legend}</ul>
  <p><strong>Mail-Abschriften (<code>.mailtext</code>):</strong> reiner Text (UTF-8). Edge und Chrome zeigen sie beim Klick direkt an;
  bietet der Browser sie nur zum Herunterladen an, mit einem Texteditor öffnen.</p>
</aside>"""

    def toc_html(self) -> str:
        items = []
        for level, anchor, title in self.doc.toc:
            cls = "toc-unter" if level >= 3 else ""
            items.append(f'<li class="{cls}"><a href="#{anchor}">{html.escape(html.unescape(title))}</a></li>')
        items.append('<li><a href="#mappe">Dateien dieser Mappe</a></li>')
        return f'<nav class="inhalt" aria-label="Inhalt"><h2>Inhalt</h2><ul>{"".join(items)}</ul></nav>'

    def overview_html(self) -> str:
        keys = [k for k, _, _ in STATUSES]
        head = "".join(f"<th class='right'>{TableRenderer.badge(k)}</th>" for k in keys)
        rows = []
        for s in self.doc.sections:
            title = re.sub(r"\s*–\s*<a class=\"datei\".*$", "", s.title_html)
            cells = "".join(f"<td class='right' data-label='{STATUS_LABEL[k]}'>{s.counts.get(k, '') or '–'}</td>" for k in keys)
            rows.append(f"<tr><td data-label='Abschnitt'><a href='#{s.anchor}'>{title}</a></td>"
                        f"<td class='right' data-label='Dateien'>{len(self.evidence.by_section[s.number])}</td>{cells}</tr>")
        return f"""
<section class="uebersicht" aria-label="Übersicht">
  <h2 id="uebersicht">Übersicht: Tabellenzeilen je Status</h2>
  <div class="filter" hidden>
    <span>Tabellenzeilen zeigen:</span>
    <button type="button" data-filter="alle" aria-pressed="true">alle</button>
    {"".join(f'<button type="button" data-filter="{k}" aria-pressed="false">{STATUS_LABEL[k]}</button>' for k in keys)}
  </div>
  <div class="tabelle-rahmen"><table class="tabelle uebersicht-tabelle">
  <thead><tr><th>Abschnitt</th><th class="right">Dateien</th>{head}</tr></thead>
  <tbody>{"".join(rows)}</tbody></table></div>
  <p class="fussnote">Gezählt sind die Zeilen der Abschnittstabellen mit Status-Markierung.</p>
</section>"""

    def footer_html(self) -> str:
        summary_md, payments_md = self.folder.summary_md, self.folder.payments_md
        others = self.folder.other_files()
        self.stats.targets.extend(quote(n) for n in others)
        links = ", ".join(f'<a class="datei" href="{quote(n)}"><code>{html.escape(n)}</code></a>' for n in others)
        other_line = (f"\n  <p>Weitere Arbeitsdateien in diesem Ordner (maßgeblich ist die Zusammenfassung): {links}.</p>"
                      if others else "")
        return f"""
<section class="abschnitt" id="mappe">
  <h2>Dateien dieser Mappe</h2>
  <p>Zusammenfassung (Quelle dieser Seite): <a class="datei" href="{quote(summary_md)}"><code>{summary_md}</code></a>.
  Zahlungen: <a class="datei" href="{quote(EVIDENCE_DIR + '/' + payments_md)}"><code>Nachweise\\{payments_md}</code></a>.
  Nachweise: {self.evidence.count()} Dateien in {len(self.evidence.folders)} Ordnern unter <code>Nachweise</code>.</p>{other_line}
</section>"""


class ConsistencyChecker:
    """Die Kurzfassung darf nichts enthalten, was nicht in der Zusammenfassung steht: jeder Betrag (Zahl mit
    Dezimalkomma), jedes Datum TT.MM.JJJJ und jede 8-stellige Archiv-Kennung muss dort ebenfalls vorkommen."""

    PATTERNS = (
        ("Betrag", re.compile(r"(?<![\d.])(?<!\d,)\d{1,3}(?:\.\d{3})*,\d+(?!\d)(?!,\d)")),
        ("Datum", re.compile(r"(?<!\d)\d\d\.\d\d\.\d{4}(?!\d)")),
        ("Kennung", HEX8_RE),
    )

    def __init__(self, summary_md: str, summary_text: str):
        self.summary_md = summary_md
        self.known = {name: set(rx.findall(summary_text)) for name, rx in self.PATTERNS}

    def check(self, source: str, text: str) -> int:
        checked = 0
        for no, line in enumerate(text.splitlines(), start=1):
            for name, rx in self.PATTERNS:
                for value in rx.findall(line):
                    if name == "Kennung" and value.isdigit():
                        continue
                    checked += 1
                    if value not in self.known[name]:
                        raise RenderError(source, no, line, f"{name} {value} steht nicht in {self.summary_md}")
        return checked


class ShortPageBuilder:
    """01_Kurzfassung_Steuerberater.html aus der kuratierten Kurzfassung (gleicher Renderer, gleiche Regeln)."""

    def __init__(self, folder: Folder, evidence: EvidenceIndex, summary_text: str):
        self.folder = folder
        self.evidence = evidence
        self.stats = LinkStats()
        self.text = (folder.root / SHORT_MD).read_text(encoding="utf-8")
        self.checked = ConsistencyChecker(folder.summary_md, summary_text).check(SHORT_MD, self.text)
        section_numbers = set(re.findall(r"^## (\d\d) ", summary_text, flags=re.M))
        self.inline = InlineRenderer(folder, evidence, self.stats, section_numbers, anchor_page=folder.summary_html)
        self.doc = DocumentRenderer(folder, evidence, self.inline, TableRenderer(self.inline, StatusClassifier()))

    def build(self) -> str:
        body_html = self.doc.render(SHORT_MD, self.text, "short")
        note = (f'<p class="fussnote kurz-hinweis">Quelle: <a class="datei" href="{quote(SHORT_MD)}"><code>{SHORT_MD}</code></a>; '
                f'Beträge, Daten und Kennungen stehen alle auch in der Zusammenfassung. Status-Markierung aus der Spalte „Status“ '
                f'abgeleitet. <code>.mailtext</code> = reiner Text, notfalls mit einem Texteditor öffnen.</p>')
        self.stats.targets.append(quote(SHORT_MD))
        return PAGE_TEMPLATE.format(css=CSS, script="", body_class="kurz", title=f"Steuer {self.folder.year} – Kurzfassung",
                                    body=f"{body_html}\n{note}")


class AtomicHtmlWriter:
    @staticmethod
    def write(target: Path, content: str) -> None:
        temp = target.with_name("temp_" + target.name)
        temp.write_text(content, encoding="utf-8", newline="\n")
        os.replace(temp, target)


class LinkChecker:
    @staticmethod
    def check(folder: Folder, targets: list[str]) -> int:
        files = [unquote(t.split("#", 1)[0]) for t in targets]
        bad = [f for f in files if f not in folder.generated and not (folder.root / f).exists()]
        if bad:
            raise BuildError(f"Linkziele fehlen: {bad}")
        return len(targets)


class ForbiddenWordGuard:
    """Ein Wort, das in der Mappe nicht stehen darf (z. B. die interne Anrede): geprüft werden die erzeugten Seiten,
    alle Markdown-Dateien des Ordners samt Zahlungen und die Dateinamen unter Nachweise. Fundstelle mit Datei und Zeile."""

    def __init__(self, words: list[str]):
        self.words = [w for w in words if w]

    def check_text(self, source: str, text: str) -> None:
        for no, line in enumerate(text.splitlines(), start=1):
            for word in self.words:
                if word in line:
                    raise RenderError(source, no, line.strip()[:160], f"verbotenes Wort „{word}“")

    def check_folder(self, folder: Folder, evidence: EvidenceIndex) -> None:
        sources = [folder.root / n for n in (folder.summary_md, SHORT_MD, *folder.other_files())]
        sources.append(folder.root / EVIDENCE_DIR / folder.payments_md)
        for path in sources:
            self.check_text(path.name, path.read_text(encoding="utf-8"))
        for entry in evidence.by_id.values():
            self.check_text(EVIDENCE_DIR, entry.path.relative_to(folder.root).as_posix())


CSS = r"""
:root{--bg:#fbfaf8;--fg:#1f2328;--muted:#5b616b;--line:#d9d6d0;--head:#f0ede7;--card:#ffffff;--link:#1d4f91;
--code:#f3f1ec;--accent:#2c4a6e;
--belegt-bg:#e5f2e7;--belegt-fg:#1d5c2a;--buchung-bg:#e6eef8;--buchung-fg:#1f4c80;--fehlt-bg:#fbe7e4;--fehlt-fg:#8f2418;
--na-bg:#ecebe8;--na-fg:#4a4a4a;--offen-bg:#fcf1d9;--offen-fg:#7a5100;}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#17191c;--fg:#e4e2de;--muted:#a3a7ad;--line:#3a3e44;
--head:#22252a;--card:#1d2024;--link:#8fb8ef;--code:#2a2d32;--accent:#9db7d8;
--belegt-bg:#1f3a26;--belegt-fg:#a8dcb3;--buchung-bg:#1e3049;--buchung-fg:#a9c8ef;--fehlt-bg:#4a201b;--fehlt-fg:#f3b4aa;
--na-bg:#303236;--na-fg:#c9c9c9;--offen-bg:#45361a;--offen-fg:#f0d08c;}}
:root[data-theme="dark"]{--bg:#17191c;--fg:#e4e2de;--muted:#a3a7ad;--line:#3a3e44;--head:#22252a;--card:#1d2024;--link:#8fb8ef;
--code:#2a2d32;--accent:#9db7d8;--belegt-bg:#1f3a26;--belegt-fg:#a8dcb3;--buchung-bg:#1e3049;--buchung-fg:#a9c8ef;
--fehlt-bg:#4a201b;--fehlt-fg:#f3b4aa;--na-bg:#303236;--na-fg:#c9c9c9;--offen-bg:#45361a;--offen-fg:#f0d08c;}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 "Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;}
main{max-width:1240px;margin:0 auto;padding:24px 32px 64px}
h1{font-size:1.7rem;line-height:1.25;margin:.2em 0 .6em;color:var(--accent)}
h2{font-size:1.25rem;line-height:1.3;margin:2.2em 0 .6em;padding-bottom:.25em;border-bottom:2px solid var(--line);color:var(--accent)}
h3{font-size:1.05rem;margin:1.6em 0 .5em}
p,li{max-width:62rem;overflow-wrap:anywhere}
a{color:var(--link)}
a:visited{color:var(--link)}
code{font-family:Consolas,"Cascadia Mono","Courier New",monospace;font-size:.88em;background:var(--code);padding:.05em .3em;border-radius:3px;overflow-wrap:anywhere}
a code{background:transparent;padding:0}
h2 code,h3 code{font-size:.75em;font-weight:normal}
blockquote{margin:1em 0;padding:.6em 1em;border-left:4px solid var(--accent);background:var(--card)}
hr{border:0;border-top:1px solid var(--line);margin:2.5em 0}
.hinweise{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:.4em 1.1em;margin:1.2em 0;font-size:.93em}
.legende{list-style:none;padding:0;margin:.3em 0 .6em;display:flex;flex-wrap:wrap;gap:.3em 1.4em}
.legende li{max-width:none}
.inhalt{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:.2em 1.1em .8em;margin:1.2em 0}
.inhalt h2{margin:.6em 0 .3em;border:0;font-size:1.05rem}
.inhalt ul{margin:0;padding-left:0;list-style:none;columns:2 26rem;column-gap:2.5em}
.inhalt li{break-inside:avoid;margin:.1em 0}
.inhalt li.toc-unter{margin-left:1.4em;font-size:.93em}
.tabelle-rahmen{margin:.8em 0 1.2em}
table.tabelle{width:100%;border-collapse:collapse;background:var(--card);font-size:.92em}
.tabelle th,.tabelle td{border:1px solid var(--line);padding:.4em .55em;vertical-align:top;text-align:left;overflow-wrap:break-word}
.tabelle th{background:var(--head);font-weight:600}
.tabelle .right{text-align:right}
.tabelle td.right{font-variant-numeric:tabular-nums}
.status-tabelle td:first-child{width:28%}
.tabelle td.right{min-width:8.5rem}
tr.st-fehlt td:first-child{box-shadow:inset 4px 0 0 var(--fehlt-fg)}
tr.st-offen td:first-child{box-shadow:inset 4px 0 0 var(--offen-fg)}
tr.st-nur-buchung td:first-child{box-shadow:inset 4px 0 0 var(--buchung-fg)}
tr.st-belegt td:first-child{box-shadow:inset 4px 0 0 var(--belegt-fg)}
tr.st-nicht-ansetzbar td:first-child{box-shadow:inset 4px 0 0 var(--na-fg)}
.badge{display:inline-block;white-space:nowrap;font-size:.8em;font-weight:600;line-height:1.3;padding:.05em .5em;border-radius:3px;border:1px solid currentColor;margin-right:.2em}
.b-belegt{background:var(--belegt-bg);color:var(--belegt-fg)}
.b-nur-buchung{background:var(--buchung-bg);color:var(--buchung-fg)}
.b-fehlt{background:var(--fehlt-bg);color:var(--fehlt-fg)}
.b-nicht-ansetzbar{background:var(--na-bg);color:var(--na-fg)}
.b-offen{background:var(--offen-bg);color:var(--offen-fg)}
.fehlend code{text-decoration:line-through dotted}
.fehlend-text{color:var(--fehlt-fg);font-style:italic;font-size:.9em}
.fussnote{font-size:.85em;color:var(--muted)}
.dateiliste{border-top:1px dashed var(--line);margin-top:1em;padding-top:.2em;font-size:.88em}
.dateiliste h3{font-size:.95rem;color:var(--muted);margin:.6em 0 .3em}
.dateiliste ul{margin:0;padding-left:1.2em;columns:2 30rem;column-gap:2em}
.dateiliste li{break-inside:avoid;margin:.1em 0}
.art,.nicht-genannt{color:var(--muted);font-size:.9em}
.nicht-genannt{font-style:italic}
.filter{display:flex;flex-wrap:wrap;gap:.4em;align-items:center;margin:.4em 0 .8em;font-size:.92em}
.filter button{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:4px;padding:.15em .7em;cursor:pointer}
.filter button[aria-pressed="true"]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent);font-weight:600}
tr.ausgeblendet{display:none}
.uebersicht-tabelle td:first-child a{text-decoration:none}
.kurz-link{background:var(--card);border:1px solid var(--accent);border-radius:6px;padding:.5em 1em;max-width:none}
body.kurz main{max-width:1180px}
.kurz h1{font-size:1.45rem;margin-bottom:.3em}
.kurz h2{margin:1.4em 0 .5em}
.kurz main>ul{padding-left:1.2em;margin:.4em 0}
.kurz main>ul li{margin:.1em 0}
.kurz .tabelle{font-size:.88em}
.kurz .status-tabelle td:first-child{width:9%;font-weight:600}
.kurz .status-tabelle td:nth-child(2){width:31%}
.kurz .status-tabelle td:nth-child(3){width:15%}
.kurz ol li{margin:.25em 0}
.kurz-hinweis{margin-top:2em}
@media screen and (max-width:760px){
 main{padding:16px 16px 48px}
 body{font-size:15px}
 h1{font-size:1.4rem}
 .inhalt ul,.dateiliste ul{columns:1}
 .tabelle,.tabelle thead,.tabelle tbody,.tabelle tr,.tabelle td{display:block;width:100%}
 .status-tabelle td:first-child{width:100%}
 .tabelle thead{position:absolute;left:-9999px}
 .tabelle tr{border:1px solid var(--line);border-radius:5px;margin:0 0 .7em;background:var(--card)}
 .tabelle td{border:0;border-top:1px solid var(--line);padding:.35em .6em .35em 34%;position:relative;text-align:left!important;min-height:2em}
 .tabelle td:first-child{border-top:0;box-shadow:none}
 .tabelle td::before{content:attr(data-label);position:absolute;left:.6em;width:calc(34% - 1.2em);font-weight:600;color:var(--muted);font-size:.85em;overflow-wrap:anywhere}
 tr.st-fehlt{border-left:4px solid var(--fehlt-fg)} tr.st-offen{border-left:4px solid var(--offen-fg)}
 tr.st-nur-buchung{border-left:4px solid var(--buchung-fg)} tr.st-belegt{border-left:4px solid var(--belegt-fg)}
 tr.st-nicht-ansetzbar{border-left:4px solid var(--na-fg)}
}
@media print{
 @page{size:A4;margin:14mm 12mm}
 @page kurz{size:A4;margin:10mm 10mm}
 :root{--bg:#fff;--fg:#000;--muted:#444;--line:#999;--head:#eee;--card:#fff;--link:#000;--code:#fff;--accent:#000;
 --belegt-bg:#fff;--belegt-fg:#000;--buchung-bg:#fff;--buchung-fg:#000;--fehlt-bg:#fff;--fehlt-fg:#000;--na-bg:#fff;--na-fg:#000;--offen-bg:#fff;--offen-fg:#000}
 body{font-size:9.5pt;line-height:1.35}
 main{max-width:none;padding:0}
 .filter{display:none!important}
 tr.ausgeblendet{display:table-row}
 a{color:#000;text-decoration:underline}
 .tabelle{font-size:8.5pt}
 .tabelle thead{display:table-header-group}
 .tabelle tr{break-inside:avoid}
 h2,h3{break-after:avoid}
 .inhalt ul{columns:2}
 .badge{border:1px solid #000}
 .b-fehlt{font-weight:800;border-width:2px}
 tr[class^="st-"] td:first-child{box-shadow:none}
 .dateiliste ul{columns:1}
 .kurz-link{border:1px solid #000}
 body.kurz{font-size:8pt;line-height:1.2;page:kurz}
 .kurz h1{font-size:12.5pt;margin:0 0 .25em}
 .kurz h2{font-size:10pt;margin:.55em 0 .25em;padding-bottom:.05em;border-bottom-width:1px}
 .kurz p,.kurz li{max-width:none}
 .kurz main>p{margin:.25em 0}
 .kurz main>ul{margin:.2em 0}
 .kurz .tabelle-rahmen{margin:.3em 0 .5em}
 .kurz .tabelle{font-size:7.2pt;line-height:1.17}
 .kurz .tabelle th,.kurz .tabelle td{padding:.1em .3em}
 .kurz .status-tabelle td:first-child{width:8%}
 .kurz .status-tabelle td:nth-child(2){width:33%}
 .kurz .status-tabelle td:nth-child(3){width:14%}
 .kurz .status-tabelle td:nth-child(4){width:19%}
 .kurz h2+ul{columns:2;column-gap:1.5em}
 .kurz h2+ul li{break-inside:avoid}
 .kurz .badge{font-size:.85em;padding:0 .3em}
 .kurz ol{margin:.2em 0;padding-left:1.6em}
 .kurz ol li,.kurz ul li{margin:.12em 0}
 .kurz code{font-size:.85em}
 .kurz-hinweis{margin-top:.5em;font-size:7pt}
}
"""

SCRIPT = r"""
(function(){
  var box=document.querySelector('.filter'); if(!box) return;
  box.hidden=false;
  var buttons=box.querySelectorAll('button');
  function apply(status){
    buttons.forEach(function(b){b.setAttribute('aria-pressed', b.getAttribute('data-filter')===status?'true':'false');});
    document.querySelectorAll('table.status-tabelle tbody tr').forEach(function(tr){
      var s=tr.getAttribute('data-status');
      tr.classList.toggle('ausgeblendet', status!=='alle' && s!==status);
    });
  }
  buttons.forEach(function(b){b.addEventListener('click',function(){apply(b.getAttribute('data-filter'));});});
})();
"""

PAGE_TEMPLATE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{title}</title>
<style>{css}</style>
</head>
<body class="{body_class}">
<main>
{body}
</main>
<script>{script}</script>
</body>
</html>
"""


class PageAssembler:
    """Setzt Hinweise, Inhalt und Übersicht direkt hinter den Einstieg der Zusammenfassung (vor das erste <hr>)."""

    @staticmethod
    def insert_front(page: str, front: str) -> str:
        marker = "<hr>"
        idx = page.find(marker)
        if idx < 0:
            raise BuildError("Kein --- nach dem Einstieg der Zusammenfassung gefunden")
        return page[:idx] + front + "\n" + page[idx:]


@dataclass
class BuildResult:
    full: LinkStats
    short: LinkStats
    full_targets: int
    short_targets: int
    checked: int
    files: int
    unmentioned: list[str]


class TaxFolderBuild:
    """Baut beide Seiten einer Mappe: erst alles rendern und prüfen, dann beide schreiben (keine halbe Aktualisierung)."""

    def __init__(self, root: Path, forbidden: list[str] | None = None):
        self.folder = Folder.find(root)
        self.guard = ForbiddenWordGuard(forbidden or [])

    def run(self) -> BuildResult:
        folder = self.folder
        evidence = EvidenceIndex(folder.root)
        self.guard.check_folder(folder, evidence)
        full = FullPageBuilder(folder, evidence)
        short = ShortPageBuilder(folder, evidence, full.summary_text)
        full_page, short_page = full.build(), short.build()
        self.guard.check_text(folder.summary_html, full_page)
        self.guard.check_text(SHORT_HTML, short_page)
        full_targets = LinkChecker.check(folder, full.stats.targets)
        short_targets = LinkChecker.check(folder, short.stats.targets)
        AtomicHtmlWriter.write(folder.root / folder.summary_html, full_page)
        AtomicHtmlWriter.write(folder.root / SHORT_HTML, short_page)
        unmentioned = sorted(e.path.name for e in evidence.by_id.values() if e.archive_id not in full.stats.referenced_ids)
        return BuildResult(full.stats, short.stats, full_targets, short_targets, short.checked, evidence.count(), unmentioned)

    def report(self, result: BuildResult) -> None:
        folder = self.folder
        LOG.info("Geschrieben: %s und %s", folder.root / folder.summary_html, folder.root / SHORT_HTML)
        for name, stats, targets in ((folder.summary_html, result.full, result.full_targets),
                                     (SHORT_HTML, result.short, result.short_targets)):
            LOG.info("%s: Nachweis-Verweise %d, aufgelöst %d, nicht aufgelöst %d %s; Links mit geprüftem Ziel %d, "
                     "alle vorhanden", name, stats.evidence_links, stats.resolved, len(stats.unresolved),
                     sorted(set(stats.unresolved)), targets)
        LOG.info("%s: %d Beträge/Daten/Kennungen gegen %s geprüft, alle vorhanden", SHORT_MD, result.checked,
                 folder.summary_md)
        LOG.info("Dateien der Mappe: %d, davon in der Zusammenfassung nicht genannt: %d", result.files,
                 len(result.unmentioned))
        for name in result.unmentioned:
            LOG.info("  nicht genannt: %s", name)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="build_html.py", description="Erzeugt die beiden HTML-Seiten einer Steuermappe.")
    parser.add_argument("ordner", type=Path, help="Ordner der Mappe, z. B. \"C:\\Users\\...\\Documents\\Steuer 2026\"")
    parser.add_argument("--verboten", action="append", default=[], metavar="WORT",
                        help="Wort, das in keiner Datei der Mappe stehen darf (mehrfach möglich)")
    parser.add_argument("-v", action="store_true", help="Status-Zuordnung je Tabellenzeile zeigen")
    args = parser.parse_args(argv[1:])
    logging.basicConfig(level=logging.DEBUG if args.v else logging.INFO, format="%(message)s")
    try:
        build = TaxFolderBuild(args.ordner, args.verboten)
        build.report(build.run())
    except BuildError as exc:
        LOG.error("ABBRUCH, nichts geschrieben: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
