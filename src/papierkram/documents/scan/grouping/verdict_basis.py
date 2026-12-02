"""What a grouping verdict about a page outside of documents ('unklar', 'dublette') was based on: a hash of the
page as the model saw it (GroupingWindow.page_block: reading, class, ref) and of the asking (prompt version,
ordnungs_modell and effort, klaer_modell and effort when clarifying). Stored with the verdict (PageDisposition
.basis, 'grundlage' in stapel.json); while it is unchanged and nothing else in the pile is to be grouped, the
verdict holds and the page is not offered again (Grouper)."""
from __future__ import annotations

import hashlib
import json

from .grouping_prompt import GroupingPrompt
from .grouping_window import GroupingWindow
from .page_view import PageView


class VerdictBasis:
    def __init__(self, model: str, effort: str, clarify_model: str = "", clarify_effort: str = ""):
        self.asking = {"version": GroupingPrompt.VERSION, "model": model, "effort": effort,
                       "clarify_model": clarify_model, "clarify_effort": clarify_effort}

    def of(self, view: PageView) -> str:
        data = {**self.asking, "page": GroupingWindow.page_block(view)}
        return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
