"""Stage 'pruefseite' of 'scan lauf': writes the review page at the end of the run (ReviewPage). With
'--bis seiten|gruppen' the run stops before this stage; 'scan stand' writes the page then."""
from __future__ import annotations

from .review_page import ReviewPage


class ReviewStage:
    name = "pruefseite"

    def __init__(self, rc):
        self.rc = rc

    def run(self, report) -> None:
        result = ReviewPage(self.rc.store, self.rc.settings.separator_side).write()
        report.stage_reports[self.name] = result
        self.rc.say(result.line())
