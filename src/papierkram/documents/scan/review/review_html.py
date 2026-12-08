"""The markup of the review page (ReviewPage): summary with the check sum, what needs Gunnar, the documents
per chunk in scan order, the separators, everything sorted out, the documents Gunnar took out of the archive
(status 'entfernt': reason and the way back, no fix command), the fix commands. Every value from the store,
plan or readings is data and escaped here (html.escape; links percent-encoded). Each page place is rendered by
`_figure` exactly once; `text()` checks that and puts any place no section took into a last section."""
from __future__ import annotations

import base64
import html
from datetime import datetime
from urllib.parse import quote

from ...intake.cost_estimate import CostEstimate
from ..ai.page_verdict import PageVerdict
from ..local.local_scan_error import LocalScanError
from .marking_assets import MarkingAssets
from .review_annotations import ReviewAnnotations
from .review_assets import ReviewAssets

CMD = "papierkram scan"


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


class ReviewHtml:
    def __init__(self, store, plan, places, accounting, thumbnails, now: datetime,
                 annotations: ReviewAnnotations | None = None):
        self.store = store
        self.annotations = annotations if annotations is not None else ReviewAnnotations.empty()
        self.plan = plan
        self.places = places
        self.acc = accounting
        self.thumbnails = thumbnails
        self.now = now
        self.statuses = accounting.statuses()
        self.views = {v.position: v for v in accounting.views}
        self.first_ref: dict[str, str] = {}
        for s in self.statuses:
            self.first_ref.setdefault(s.hash, s.ref)
        self.documents = [d for d in plan.documents if accounting.document_pages(d.nr)]
        self.first_position = {d.nr: min(s.position for s in accounting.document_pages(d.nr))
                               for d in self.documents}
        self.documents.sort(key=lambda d: self.first_position[d.nr])
        self.shown: dict[int, int] = {}          # position -> times rendered
        self.warnings: list[str] = []

    # ---- the page
    def text(self) -> str:
        summary = self.acc.summary()
        body = [self._attention(), self._documents(), self._separators(), self._sorted_out(), self._removed()]
        rest = [s for s in self.statuses if s.position not in self.shown]
        if rest:
            self.warnings.append(f"{len(rest)} Seite(n) fiel(en) in keinen Abschnitt - unten unter 'Rest' gezeigt")
            body.append(self._section("rest", "Rest (keinem Abschnitt zugeordnet)",
                                      '<div class="grid">' + "".join(self._figure(s) for s in rest) + "</div>"))
        twice = [p for p, n in self.shown.items() if n > 1]
        if twice:
            self.warnings.append("Seite(n) mehrfach gezeigt: " + ", ".join(self.places[p].ref for p in twice))
        body.append(self._cheat_sheet())
        head = self._summary(summary)
        return ("<!doctype html>\n<html lang=\"de\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                f"<title>Scan-Prüfung</title><style>{ReviewAssets.CSS}{MarkingAssets.CSS}</style></head>"
                f"<body><main>{head}{''.join(body)}</main><script>{ReviewAssets.SCRIPT}</script>"
                f'<script type="application/json" id="anm-daten">{self.annotations.data()}</script>'
                f"<script>{MarkingAssets.SCRIPT}</script></body></html>\n")

    # ---- summary
    def _summary(self, s) -> str:
        cost = CostEstimate.text(self.store.ledger.total())
        filed = sum(1 for d in self.documents if d.filing is not None and d.filing.current)
        mid = sum(1 for d in self.documents if d.confidence == "mittel")
        rows = [("PDFs (Einzüge)", s.feeds), ("Seiten", s.pages), ("Dokumente", s.documents),
                ("abgelegt", f"{filed} von {s.documents}"), ("leer", s.empty), ("Sichtschutz", s.privacy),
                ("Trennblatt-Seiten", s.separators), ("Dubletten", s.duplicates),
                ("fehlende Seiten", s.missing_pages), ("unklar", s.unclear),
                ("Dokumente ohne Trenner (offen)", s.open_documents), ("Sicherheit mittel", mid),
                ("von Gunnar entfernt", f"{s.removed_documents} Dokument(e), {s.removed_pages} Seite(n)"),
                ("Kosten bisher", cost), ("geschrieben", self.now.strftime("%d.%m.%Y %H:%M"))]
        table = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in rows)
        check = f"{s.pages} Seiten gescannt = {s.terms()}"
        warnings = list(self.warnings)
        if not s.balanced:
            warnings.insert(0, f"Die Seitenbilanz geht nicht auf: {s.pages} gescannt, aber {s.assigned} zugeordnet")
        warnings += [f"Stapelplan: {p}" for p in self.acc.problems]
        ok = not warnings
        box = (f'<p class="check {"ok" if ok else "bad"}"><b>{esc(check)}</b>'
               + (" &#10003; jede Seite genau einmal" if ok else "") + "</p>")
        if warnings:
            box += '<div class="warn"><b>Achtung, Gunnar:</b><ul>' + "".join(
                f"<li>{esc(w)}</li>" for w in warnings) + "</ul></div>"
        tools = ('<p class="tools noprint"><label><input type="checkbox" id="only"> nur Auffälliges (auch Sicherheit mittel)</label> '
                 '&middot; Klick auf ein Bild vergrößert es, &bdquo;Original&ldquo; öffnet die Seite im Roh-PDF</p>')
        return (f"<header><h1>Scan-Prüfung</h1><p>Gunnar, hier siehst du jede gescannte Seite genau einmal: "
                f"in ihrem Dokument, als Trennblatt oder unter &bdquo;Aussortiert&ldquo;.</p>"
                f"{box}<dl class=\"sum\">{table}</dl>{tools}"
                f'<nav><a href="#achtung">Ansehen</a> <a href="#dokumente">Dokumente</a> '
                f'<a href="#trenner">Trennblätter</a> <a href="#aussortiert">Aussortiert</a> '
                + ('<a href="#entfernt">Entfernt</a> ' if s.removed_pages else "")
                + '<a href="#befehle">Befehle</a></nav></header>')

    # ---- what needs Gunnar
    def _attention(self) -> str:
        parts = []
        unclear = [s for s in self.statuses if s.status == "unklar"]
        if unclear:
            items = []
            for s in unclear:
                near = self._document_before(s.position)
                cmds = ([f"{CMD} seite {s.ref} --nach D{near}"] if near else []) + [
                    f"{CMD} seite {s.ref} --neu", f"{CMD} seite {s.ref} --leer"]
                items.append(f'<div class="unclear">{self._figure(s, large=True)}<div><p><b>{esc(s.ref)}</b>: '
                             f"{esc(self._why_unclear(s))}</p>{self._commands(cmds)}</div></div>")
            parts.append(f"<h3>Unklare Seiten ({len(unclear)})</h3>"
                         "<p>Diese Seiten stehen in keinem Dokument und sind nicht sicher leer. Gehört eine zu "
                         "einem Dokument, häng sie an; ist sie leer, markier sie.</p>" + "".join(items))
        docs = []
        for d in self.documents:
            reasons, cmds = self._doc_attention(d)
            if reasons:
                docs.append(f'<li><a href="#D{d.nr}">D{d.nr}</a> {esc(d.title or "(ohne Titel)")}: '
                            f"{esc('; '.join(reasons))}{self._commands(cmds)}</li>")
        if docs:
            parts.append(f"<h3>Dokumente zum Ansehen ({len(docs)})</h3><ul class=\"att\">{''.join(docs)}</ul>")
        others = [(st, self._doubt(st)) for st in self.statuses if st.status not in ("dokument", "unklar", "entfernt")]
        others = [(st, why) for st, why in others if why]
        if others:
            items = "".join(f'<li><a href="#p-{esc(st.ref)}">{esc(st.ref)}</a> ({esc(st.status)}): '
                            f"{esc('; '.join(why))}{self._commands([f'{CMD} seite {st.ref} --inhalt'])}</li>"
                            for st, why in others)
            parts.append(f"<h3>Aussortierte Seiten mit unsicherer Lesung ({len(others)})</h3><ul class=\"att\">"
                         f"{items}</ul>")
        if not parts:
            parts.append("<p class=\"ok\">Nichts Auffälliges, Gunnar: keine unklaren Seiten, keine unsicheren "
                         "Dokumente.</p>")
        return self._section("achtung", "Was du dir ansehen solltest", "".join(parts))

    def _doc_attention(self, d) -> tuple[list[str], list[str]]:
        reasons, cmds = [], []
        pages = self.acc.document_pages(d.nr)
        before = self._previous_document(d.nr)
        if d.confidence == "niedrig":
            reasons.append("Zusammenstellung unsicher")
            if before:
                cmds.append(f"{CMD} verbinden D{before} D{d.nr}")
            if len(pages) > 1:
                cmds.append(f"{CMD} trennen D{d.nr} {pages[1].ref}")
        if d.missing:
            reasons.append("fehlende Seiten: " + ", ".join(d.missing))
            cmds.append(f"{CMD} seite <Seite> --nach D{d.nr} --position <N>")
        doubtful = [f"{s.ref} ({'; '.join(self._doubt(s))})" for s in pages if self._doubt(s)]
        if doubtful:
            reasons.append("Lesung unsicher: " + ", ".join(doubtful))
        if d.filing is not None and not d.filing.current:
            reasons.append("nach der Ablage geändert - der nächste 'scan lauf' legt es neu ab")
        return reasons, cmds

    def _why_unclear(self, s) -> str:
        if s.problem:
            return s.problem
        view = self.views[s.position]
        disposition = self.plan.disposition(s.hash)
        if disposition is not None and disposition.kind == "unklar":
            return f"als unklar markiert ({disposition.reason or ('von Hand' if disposition.by_hand else 'Ordnung')})"
        if view.answer is None:
            return f"noch nicht gelesen (lokale Klasse: {view.kind})"
        if view.kind == "unklar":
            what = str(self._field(s, "beschreibung")).strip()
            return "die Lesung ist unsicher" + (f": {what}" if what else "")
        return "Inhalt, aber in keinem Dokument (die Ordnung hat die Seite nicht untergebracht)"

    # ---- documents per chunk
    def _documents(self) -> str:
        if not self.documents:
            return self._section("dokumente", "Dokumente", "<p>Noch keine Dokumente - die Ordnung ist noch nicht "
                                 "gelaufen ('papierkram scan lauf --bis gruppen').</p>")
        groups: dict[str, list] = {}
        for d in self.documents:
            groups.setdefault(self.acc.chunks.label(d.nr).separator, []).append(d)
        parts = []
        for key, docs in groups.items():
            label = self.acc.chunks.label(docs[0].nr)
            if label.open:
                title = "offen &ndash; Trenner noch nicht gescannt"
            elif label.code:
                title = (f"<b>{esc(label.code)}</b> {esc(label.text)} "
                         f'<span class="muted">(Trennblatt <a href="#p-{esc(label.separator_ref)}">'
                         f"{esc(label.separator_ref)}</a>)</span>")
            else:
                title = f"Trennblatt {esc(label.separator_ref)} ohne lesbares Kürzel"
            parts.append(f'<section class="chunk"><h3 class="chunkhead">Bereich: {title} '
                         f'<span class="muted">&middot; {len(docs)} Dokument(e)</span></h3>'
                         + "".join(self._document(d) for d in docs) + "</section>")
        return self._section("dokumente", f"Dokumente ({len(self.documents)})", "".join(parts))

    def _document(self, d) -> str:
        pages = self.acc.document_pages(d.nr)
        reasons, _ = self._doc_attention(d)
        meta = [d.sender, d.date, f"{len(pages)} Seite(n)"]
        if d.expected:
            meta.append(f"erwartet {d.expected}")
        if d.missing:
            meta.append("fehlend: " + ", ".join(d.missing))
        if d.by_hand:
            meta.append("von Hand")
        meta_html = " &middot; ".join(esc(m) for m in meta if m)
        meta_html += f' &middot; <span class="conf {esc(d.confidence)}">Sicherheit {esc(d.confidence)}</span>'
        extra = ""
        if d.note:
            extra += f'<p class="note">{esc(d.note)}</p>'
        if d.filing is not None:
            link = "../" + quote(d.filing.path.replace("\\", "/"))
            state = "" if d.filing.current else " (veraltet: nach der Ablage geändert)"
            extra += (f'<p class="filed">Abgelegt: <a href="{esc(link)}">{esc(d.filing.path)}</a> '
                      f'<span class="mono">{esc(d.filing.sha256[:8])}</span>{esc(state)}</p>')
        cls = "doc attention" if reasons else "doc soft" if d.confidence == "mittel" else "doc"
        conf = f" conf-{esc(d.confidence)}" + (" an-mk" if self.annotations.marked_document(d.nr) else "")
        first = d.pages[0] if d.pages else ""
        return (f'<article class="{cls}{conf}" id="D{d.nr}" data-k="{esc(first)}"><h4>D{d.nr} &middot; '
                f'{esc(d.title or "(ohne Titel)")}'
                f"</h4><p class=\"meta\">{meta_html}</p>{self.annotations.document(d.nr)}{extra}"
                f'<div class="pages">{"".join(self._figure(s) for s in pages)}</div></article>')

    # ---- separators and sorted out
    def _separators(self) -> str:
        slips: list[list] = []
        for s in self.statuses:
            if s.status != "trenner":
                continue
            if slips and slips[-1][-1].position == s.position - 1:
                slips[-1].append(s)
            else:
                slips.append([s])
        if not slips:
            return self._section("trenner", "Trennblätter", "<p>Kein Trennblatt im Stapel.</p>")
        parts = []
        for slip in slips:
            label = self.acc.chunks.slip_label([self.views[s.position] for s in slip])
            name = (f"<b>{esc(label.code)}</b> {esc(label.text)}" if label.code
                    else '<span class="bad">kein Kürzel gelesen</span>')
            fix = self._commands([f'{CMD} trenner {slip[0].ref} {label.code or "KÜRZEL"} "{label.text or "Text"}"'])
            parts.append(f'<div class="slip"><p>{name}</p><div class="pages">'
                         f'{"".join(self._figure(s) for s in slip)}</div>{fix}</div>')
        return self._section("trenner", f"Trennblätter ({len(slips)})",
                             "<p>Das Kürzel eines Trennblatts gilt für die Dokumente "
                             + ("davor (Einstellung 'danach')" if self.acc.chunks.mode == "danach"
                                else "danach (Einstellung 'davor')")
                             + ".</p>" + "".join(parts))

    def _sorted_out(self) -> str:
        names = {"leer": "Leer", "sichtschutz": "Sichtschutz-Muster", "dublette": "Dubletten"}
        parts = []
        example = None
        for kind, name in names.items():
            pages = [s for s in self.statuses if s.status == kind]
            if not pages:
                continue
            example = example or pages[0].ref
            parts.append(f"<h3>{esc(name)} ({len(pages)})</h3><div class=\"grid\">"
                         + "".join(self._figure(s) for s in pages) + "</div>")
        if not parts:
            return self._section("aussortiert", "Aussortiert", "<p>Keine Seite aussortiert.</p>")
        intro = ("<p>Gunnar, hier liegt alles, was in kein Dokument kommt - in Scan-Reihenfolge. Hat eine Seite "
                 "doch Inhalt, hol sie zurück:</p>" + self._commands([f"{CMD} seite {example} --inhalt"]))
        return self._section("aussortiert", "Aussortiert", intro + "".join(parts))

    def _removed(self) -> str:
        """the documents Gunnar took out of the archive: their pages, the reason, the way back (no fault)"""
        removed = [d for d in self.plan.documents if self.acc.document_pages(d.nr, "entfernt")]
        if not removed:
            return ""
        parts = []
        for d in removed:
            pages = self.acc.document_pages(d.nr, "entfernt")
            why = self.acc.removed.get(d.nr, "")
            back = f"papierkram dokumente entfernen --wiederzulassen {d.filing.sha256[:8]}"
            parts.append(f'<article class="doc removed" id="D{d.nr}"><h4>D{d.nr} &middot; '
                         f'{esc(d.title or "(ohne Titel)")}</h4><p class="meta">{len(pages)} Seite(n)'
                         + (f" &middot; Grund: {esc(why)}" if why else "") + "</p>"
                         f'<div class="pages">{"".join(self._figure(s) for s in pages)}</div>'
                         f"{self._commands([back])}</article>")
        intro = ("<p>Gunnar, diese Dokumente hast du selbst aus dem Archiv genommen - kein Fehler, ihre Seiten sind "
                 "hier verbucht und gehen nirgends mehr hin. Zurück holt sie der Befehl darunter; der nächste "
                 "<code>papierkram scan lauf</code> legt sie dann ohne neuen Aufruf wieder ab.</p>")
        return self._section("entfernt", f"Von Gunnar entfernt ({len(removed)})", intro + "".join(parts))

    # ---- cheat sheet
    def _cheat_sheet(self) -> str:
        d1 = self.documents[0] if self.documents else None
        multi = next((d for d in self.documents if len(self.acc.document_pages(d.nr)) > 1), None)
        page = self.statuses[0].ref if self.statuses else "12.3"
        sep = next((s.ref for s in self.statuses if s.status == "trenner"), "9.2")
        a = f"D{d1.nr}" if d1 else "D12"
        b = f"D{self.documents[1].nr}" if len(self.documents) > 1 else "D13"
        split = (f"D{multi.nr} {self.acc.document_pages(multi.nr)[1].ref}" if multi else "D12 12.5")
        rows = [(f"{CMD} trennen {split}", "ein neues Dokument beginnt an dieser Seite"),
                (f"{CMD} verbinden {a} {b}", "Dokumente zu einem verbinden (Reihenfolge wie angegeben)"),
                (f"{CMD} seite {page} --nach {b} --position 1", "Seite in ein Dokument (an Stelle N, sonst ans Ende)"),
                (f"{CMD} seite {page} --neu", "Seite als eigenes neues Dokument"),
                (f"{CMD} seite {page} --leer", "Seite aussortieren (auch --sichtschutz)"),
                (f"{CMD} seite {page} --inhalt", "aussortierte Seite zurückholen (danach --nach oder --neu)"),
                (f"{CMD} seite {page} --drehen 180", "Drehung berichtigen (Grad im Uhrzeigersinn)"),
                (f'{CMD} trenner {sep} V1 "Vogler Ordner"', "Kürzel eines Trennblatts berichtigen"),
                (f"{CMD} stand", "Seitenbilanz zeigen und diese Seite neu schreiben")]
        table = "".join(f"<tr><td>{self._commands([c])}</td><td>{esc(t)}</td></tr>" for c, t in rows)
        paths = self.store.paths
        where = [("Roh-PDFs (Originale, bleiben)", paths.raw), ("Seiten-Cache", paths.pages),
                 ("Stapelplan", paths.plan_file), ("Kostenbuch", paths.ledger)]
        where_html = "".join(f"<li>{esc(k)}: <span class=\"mono\">{esc(v)}</span></li>" for k, v in where)
        return self._section("befehle", "Befehle zum Berichtigen",
                             f"<table class=\"cheat\">{table}</table><p>Nach jeder Änderung schreibt der Befehl "
                             "diese Seite neu; der nächste <code>papierkram scan lauf</code> erneuert Kopf und "
                             f"Ablage der geänderten Dokumente.</p><h3>Wo was liegt</h3><ul>{where_html}</ul>")

    # ---- one page place
    def _figure(self, s, large: bool = False) -> str:
        self.shown[s.position] = self.shown.get(s.position, 0) + 1
        place = self.places[s.position]
        view = self.views[s.position]
        feed = place.feed
        edge = self.thumbnails.LARGE if large else self.thumbnails.EDGE
        rotation = self._rotation(s)
        try:
            jpeg = self.thumbnails.jpeg(s.hash, self.store.raw_path(feed), place.number, rotation, edge)
            img = (f'<img src="data:image/jpeg;base64,{base64.b64encode(jpeg).decode("ascii")}" '
                   f'alt="Seite {esc(s.ref)}">')
        except (LocalScanError, OSError) as e:
            self.warnings.append(f"Vorschau von {s.ref} fehlt: {e}")
            img = f'<div class="noimg">Vorschau fehlt: {esc(e)}</div>'
        flags = []
        printed = self._field(s, "seite", None)
        if printed not in (None, ""):
            total = self._field(s, "seiten_gesamt", None)
            flags.append(("", f"S. {printed}" + (f"/{total}" if total not in (None, "") else "")))
        if rotation:
            flags.append(("", f"gedreht {rotation}°"))
        disposition = self.plan.disposition(s.hash)
        if s.source == "hand" or (disposition is not None and disposition.by_hand):
            flags.append(("hand", "von Hand"))
        if s.status == "dublette":
            flags.append(("dup", f"Dublette von {self.first_ref.get(s.duplicate_of) or s.duplicate_of[:8]}"))
        doubt = self._doubt(s)
        if doubt:
            flags.append(("doubt", "Lesung unsicher"))
        note = PageVerdict.note(place.record)
        if note:
            flags.append(("", note))
        if s.status == "entfernt":
            flags.append(("", f"von Gunnar entfernt (D{s.document}, Seite {s.index})"))
        elif s.status != "dokument":
            flags.append(("", f"{s.status} ({s.source})"))
        flag_html = "".join(f'<span class="flag {c}">{esc(t)}</span>' for c, t in flags)
        raw = "roh/" + quote(feed.file) + f"#page={place.number}"
        title = f"{feed.name}, Seite {place.number}" + (f" - {'; '.join(doubt)}" if doubt else "")
        cls = (f"pg st-{s.status}" + (" large" if large else "") + (" doubt" if doubt else "")
               + (" an-mk" if self.annotations.marked_page(s.ref) else ""))
        return (f'<figure class="{cls}" id="p-{esc(s.ref)}" data-ref="{esc(s.ref)}" data-h="{esc(s.hash)}" '
                f'title="{esc(title)}">{img}'
                f'<figcaption><b>{esc(s.ref)}</b> <a href="{esc(raw)}">Original</a> {flag_html}'
                + (f'<span class="why">{esc("; ".join(doubt))}</span>' if doubt else "")
                + self.annotations.page(s.ref) + "</figcaption></figure>")

    def _field(self, s, name: str, default=""):
        """a field of the reading of record (PageVerdict.reading - not simply the last reading)"""
        reading = PageVerdict.reading(self.places[s.position].record)
        if reading is None:
            return default
        value = reading.answer.get(name, default)
        return default if value is None else value

    def _rotation(self, s) -> int:
        """manual rotation of the plan, else the rotation of the reading of record (PageVerdict.rotation)"""
        disposition = self.plan.disposition(s.hash)
        if disposition is not None and disposition.rotation is not None:
            return disposition.rotation
        return PageVerdict.rotation(self.places[s.position].record) % 360

    def _doubt(self, s) -> list[str]:
        """the page's doubt (PageVerdict.doubt) and a legibility below 'gut' - unless a tie-break settled every
        disputed number (PageVerdict.settled: two readings and the tie-break agree)"""
        record = self.places[s.position].record
        reason = PageVerdict.doubt(record)
        found = [reason] if reason else []
        legibility = str(self._field(s, "lesbarkeit")).strip()
        if legibility and legibility != "gut" and not PageVerdict.settled(record):
            found.append(f"Lesbarkeit {legibility}")
        return found

    # ---- helpers
    def _document_before(self, position: int) -> int | None:
        for s in reversed(self.statuses[:position]):
            if s.status == "dokument":
                return s.document
        return next((s.document for s in self.statuses[position:] if s.status == "dokument"), None)

    def _previous_document(self, nr: int) -> int | None:
        numbers = [d.nr for d in self.documents]
        i = numbers.index(nr)
        return numbers[i - 1] if i > 0 else None

    @staticmethod
    def _commands(lines: list[str]) -> str:
        return "".join(f'<div class="cmd"><code>{esc(c)}</code></div>' for c in lines)

    @staticmethod
    def _section(anchor: str, title: str, inner: str) -> str:
        return f'<section id="{anchor}"><h2>{esc(title)}</h2>{inner}</section>'
