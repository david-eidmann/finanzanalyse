"""The quality measures of a paper (Merkmale) - the one definition both the numbers of the overview
(ArchiveStatistics.traits) and the list filter (PaperFilter.trait, 'merkmal' of /api/dokumente) use, so a
count and the list behind it are the same SQL. A value is 'measure:segment', e.g. 'abschrift:kopf'.

Every measure is decided on the paper's MAIN document (like sender and date in PaperFilter): a paper is in
exactly one segment of a partition. The conditions read only index columns (table document, alias d, and
document_origin), nothing is guessed:

- abschrift (partition): 'api' the API wrote the transcript (PDF, image, .txt, scan), 'kopf' the text was read
  locally and the API filled the header only (a LOCAL_TEXT type of FileTypes: Office, CSV, HTML, .mailtext ...),
  'lokal' read locally, no API at all ([transkription] quelle = lokal), 'ohne' filed locally without a transcript
  (modell 'ohne Abschrift: <Grund>', docs/archiv.md);
- nur_lokal (partition): the sidecar's nur_lokal - it does not say WHY (folder lokal/, --lokal, a private name,
  held back), so no reason is shown;
- einstufung (partition): 'ohne' no category, else who set it: 'hand' (any field by hand, [einstufung.stand]),
  'api' (a model), 'geschaetzt' (the estimate table);
- wichtigkeit (partition): '1'..'10', 'ohne';
- scan (flags among the papers from a scanner stack, origin 'scan'): parts of scan_hinweis as ScanNote and the
  filing stage write them ('fehlende Seiten laut Gruppierung' / 'erwartet ', 'Gruppierung unsicher', 'Lesung
  unsicher auf Seite', 'per Drittlesung geklärt', the private-name and the blocked-stack note). A part is matched
  at the start of the note or after '; ' (the separator of ScanNote).

A partition gets the catch-all segment 'sonstige' (none of the others - e.g. a source value no rule knows), so no
paper ever drops out of the numbers."""
from __future__ import annotations

from ..classification.classification_rules import ClassificationRules
from ..documents_error import DocumentsError
from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from .provenance import Provenance
from .trait_measure import TraitMeasure
from .trait_segment import TraitSegment


class PaperTraits:
    OTHER = "sonstige"
    NO_TRANSCRIPT = "ohne Abschrift:"           # TranscriptionInfo.modell of a local filing without text
    SCAN_PARTS = {                              # scan_hinweis parts (ScanNote.PREFIXES, FilingStage, BlockedFeedFiling)
        "lesung_unsicher": ("Lesung unsicher auf Seite",),
        "drittlesung": ("per Drittlesung geklärt",),
        "gruppierung_unsicher": ("Gruppierung unsicher",),
        "fehlende_seiten": ("fehlende Seiten laut Gruppierung", "erwartet "),
        "privater_name": ("nennt einen Namen der privaten Namensliste",),
        "gesperrt": ("gesperrter Stapel",),
    }

    def __init__(self):
        self.measures: tuple[TraitMeasure, ...] = (
            self._transcript(), self._local_only(), self._classification(), self._importance(), self._scan())
        self._by_key = {m.key: m for m in self.measures}

    # --- lookup --------------------------------------------------------------------------------------
    def measure(self, key: str) -> TraitMeasure | None:
        return self._by_key.get(key)

    def values(self) -> list[str]:
        """every 'measure:segment' the filter takes"""
        return [f"{m.key}:{s.key}" for m in self.measures for s in m.segments]

    def parse(self, value: str) -> tuple[TraitMeasure, TraitSegment]:
        measure_key, _, segment_key = (value or "").strip().partition(":")
        measure = self.measure(measure_key)
        segment = measure.segment(segment_key) if measure is not None else None
        if segment is None:
            raise DocumentsError(f"Merkmal {value[:40]!r} gibt es nicht (z. B. abschrift:kopf, einstufung:ohne, "
                                 "wichtigkeit:7)")
        return measure, segment

    def condition(self, value: str) -> tuple[str, list]:
        """the SQL condition (alias d) of a 'measure:segment': in the measure's base and in the segment"""
        measure, segment = self.parse(value)
        if measure.among:
            return f"({measure.among}) AND ({segment.sql})", list(segment.params)
        return f"({segment.sql})", list(segment.params)

    # --- the measures --------------------------------------------------------------------------------
    @classmethod
    def _partition(cls, key, title, segments, **more) -> TraitMeasure:
        rest = " OR ".join(f"({s.sql})" for s in segments)
        params = tuple(p for s in segments for p in s.params)
        other = TraitSegment(cls.OTHER, "sonstige", f"NOT coalesce({rest}, 0)", params)
        return TraitMeasure(key, title, TraitMeasure.PARTITION, (*segments, other), **more)

    @classmethod
    def _transcript(cls) -> TraitMeasure:
        header_types = sorted(t.extension for t in FileTypes.ROWS if t.category == FileCategory.LOCAL_TEXT)
        local_type = "(" + " OR ".join("d.path LIKE ?" for _ in header_types) + ")"
        type_params = tuple("%" + e for e in header_types)
        api = "d.transcription_source = 'api'"
        none = "coalesce(d.transcription_model, '') LIKE ?"
        return cls._partition("abschrift", "Abschrift", (
            TraitSegment("api", "von der API abgeschrieben", f"{api} AND NOT {local_type}", type_params),
            TraitSegment("kopf", "lokal gelesen, Kopf von der API", f"{api} AND {local_type}", type_params),
            TraitSegment("lokal", "nur lokal gelesen (Textebene)",
                         f"d.transcription_source = 'lokal' AND NOT {none}", (cls.NO_TRANSCRIPT + "%",)),
            TraitSegment("ohne", "lokal abgelegt, ohne Abschrift", none, (cls.NO_TRANSCRIPT + "%",), weak=True),
        ))

    @classmethod
    def _local_only(cls) -> TraitMeasure:
        return cls._partition("nur_lokal", "Nie an die API (nur_lokal)", (
            TraitSegment("nein", "darf an die API", "coalesce(d.local_only, 0) = 0"),
            TraitSegment("ja", "nur lokal, nie an die API", "d.local_only = 1"),
        ), note="Die Begleitdatei sagt nicht, warum (Ordner lokal/, --lokal, privater Name, zurückgehalten).")

    @classmethod
    def _classification(cls) -> TraitMeasure:
        has = "coalesce(d.category, '') <> ''"
        by_hand = "coalesce(d.classification_hand, '') <> ''"
        return cls._partition("einstufung", "Einstufung", (
            TraitSegment("api", "vom Modell", f"{has} AND NOT {by_hand} AND d.classification_source = 'api'"),
            TraitSegment("geschaetzt", "geschätzt (ohne Aufruf)",
                         f"{has} AND NOT {by_hand} AND d.classification_source = 'geschaetzt'"),
            TraitSegment("hand", "von Hand", f"{has} AND {by_hand}"),
            TraitSegment("ohne", "ohne Einstufung", f"NOT {has}", weak=True),
        ), note="Nach der Kategorie; eine Wichtigkeit allein zählt nicht als eingestuft.")

    @classmethod
    def _importance(cls) -> TraitMeasure:
        low, high = ClassificationRules.IMPORTANCE
        values = tuple(TraitSegment(str(n), f"Wichtigkeit {n}", "d.importance = ?", (n,))
                       for n in range(low, high + 1))
        return cls._partition("wichtigkeit", "Wichtigkeit",
                              (*values, TraitSegment("ohne", "ohne Wichtigkeit", "d.importance IS NULL", weak=True)))

    @classmethod
    def _scan(cls) -> TraitMeasure:
        titles = {"lesung_unsicher": "Lesung unsicher", "drittlesung": "per Drittlesung geklärt",
                  "gruppierung_unsicher": "Gruppierung unsicher", "fehlende_seiten": "fehlende Seiten",
                  "privater_name": "Kopf ohne API (privater Name)", "gesperrt": "gesperrter Stapel, ohne Abschrift"}
        weak = {"lesung_unsicher", "gruppierung_unsicher", "fehlende_seiten"}
        segments = []
        for key, prefixes in cls.SCAN_PARTS.items():
            sql = " OR ".join("d.scan_note LIKE ? OR d.scan_note LIKE ?" for _ in prefixes)
            params = tuple(p for prefix in prefixes for p in (prefix + "%", "%; " + prefix + "%"))
            segments.append(TraitSegment(key, titles[key], sql, params, weak=key in weak))
        among = ("EXISTS (SELECT 1 FROM document_origin o WHERE o.sha256 = d.sha256 "
                 f"AND o.kind = '{Provenance.SCAN}')")
        return TraitMeasure("scan", "Hinweise der Scan-Stapel", TraitMeasure.FLAGS, tuple(segments), among=among,
                            base_title="Papiere aus Scan-Stapeln",
                            note="Ein Papier kann mehrere Hinweise haben.")
