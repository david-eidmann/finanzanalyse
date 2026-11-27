"""The commented akte.toml template (akte_template.toml next to this file, also shown in
docs/akten.md) with the title filled in."""
from __future__ import annotations

import json
from pathlib import Path


class AkteTemplate:
    PATH = Path(__file__).with_name("akte_template.toml")
    PLACEHOLDER = '"__TITEL__"'

    def text(self, title: str) -> str:
        template = self.PATH.read_text(encoding="utf-8")
        return template.replace(self.PLACEHOLDER, json.dumps(title, ensure_ascii=False), 1)
