"""GET /api/dokument/<id> - one file with everything (works for versions too): the index entry (ArchivedDocument.
to_dict, 'original' = the delivered file name; the URL is 'original_url'), its deadline entries, provenance as
lines, the transcription facts of its sidecar, its paper (main / other files), the documents of the same mail ('zugehoerig', same rows), the 'not the same paper' decisions,
its booking links and its transcript as stored (Markdown; the page renders it safely)."""
from __future__ import annotations

from ...core.errors import UserError
from ...documents.archive.deadline_list import DeadlineList
from ..deadline_json import DeadlineJson
from ..json_response import JsonResponse
from ..original_file import OriginalFile
from ..paper_json import PaperJson
from ..request_error import RequestError
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class DocumentRoute(Route):
    pattern = "/api/dokument/" + Route.ID

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        sha = request.params["id"]
        today = self.services.today()
        papers = PaperJson(today, self.services.rules())
        with self.services.reader() as reader:
            repo = reader.repo
            doc = repo.find_sha(sha)
            if doc is None:
                raise RequestError(404, "Kein Dokument mit dieser id im Archiv.")
            main = repo.find_sha(doc.main_sha) if doc.is_version else doc
            others = [m for m in (main.members if main is not None else ()) if m.sha256 != sha and m is not main]
            separated = repo.by_shas(list(doc.not_version_of)) if doc.not_version_of else []
            titles = {d.sha256: d.title for d in separated}
            data = {
                "dokument": {**doc.to_dict(), "betrag": papers.money(doc.amount_cents),
                             "endung": papers.extension(doc.file_name), "dateiart": papers.file_kind(doc.file_name),
                             "kategorie_titel": papers.category_title(doc.category, doc.subcategory),
                             "anzeigbar": OriginalFile.is_inline(doc.file_name),
                             "mime": OriginalFile.type_for(doc.file_name),
                             "original_url": f"/original/{sha}", "herkunft_zeilen": [o.line() for o in doc.origins],
                             "eintraege": DeadlineJson.many(DeadlineList.own_entries(doc, today)),
                             "transkription": self.transcription(reader, doc)},
                "papier": {"hauptdokument": papers.of(main) if doc.is_version and main is not None else None,
                           "fassungen": papers.many(others),
                           "fassung_hinweis": self.version_note(doc)},
                "zugehoerig": papers.many(repo.related_by_mail(sha)),
                "getrennt_von": [{"id": other, "titel": titles.get(other)} for other in doc.not_version_of],
                "verknuepfungen": [{"transaction_id": link["transaction_id"], "linked_by": link["linked_by"],
                                    "rejected": bool(link["rejected"])} for link in reader.booking_links(sha)],
                "text": repo.transcripts([sha]).get(sha, ""),
            }
        return JsonResponse.of(data)

    @staticmethod
    def transcription(reader, doc) -> dict:
        """source and model from the index; day and tokens from the sidecar (null when it cannot be read)"""
        result = {"quelle": doc.transcription_source, "modell": doc.transcription_model, "datum": None,
                  "input_tokens": None, "output_tokens": None}
        try:
            info = reader.store.open(doc.path).header.transkription
        except (UserError, OSError):
            return result
        return {**result, "datum": info.datum.isoformat() if info.datum else None,
                "input_tokens": info.input_tokens, "output_tokens": info.output_tokens}

    @staticmethod
    def version_note(doc) -> str | None:
        if doc.version_of and not doc.is_version:
            return (f"fassung_von zeigt auf {doc.version_of[:8]}, das kein Hauptdokument im Archiv ist - "
                    "dieses Dokument steht deshalb für sich.")
        return None
