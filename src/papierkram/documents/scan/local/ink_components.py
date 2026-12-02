"""Connected components of a sparse 0/255 mask and the punch holes among them (pure Python BFS)."""
from __future__ import annotations

import re
from collections import deque

from PIL import Image

_SET = re.compile(b"[^\x00]")


class InkComponents:
    """8-connected components; each as dict n, x0, y0, w, h, cx, cy."""

    def __init__(self, mask: Image.Image):
        self.width, self.height = mask.size
        data = mask.tobytes()
        w = self.width
        todo = {(m.start() // w, m.start() % w) for m in _SET.finditer(data)}
        self.components = []
        while todo:
            start = todo.pop()
            queue = deque([start])
            ys, xs = [start[0]], [start[1]]
            while queue:
                y, x = queue.popleft()
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nb = (y + dy, x + dx)
                        if nb in todo:
                            todo.remove(nb)
                            queue.append(nb)
                            ys.append(nb[0])
                            xs.append(nb[1])
            n = len(ys)
            self.components.append({"n": n, "y0": min(ys), "x0": min(xs), "h": max(ys) - min(ys) + 1,
                                    "w": max(xs) - min(xs) + 1, "cy": sum(ys) / n, "cx": sum(xs) / n})

    def is_punch_hole(self, c: dict) -> bool:
        """At 100 dpi: a round blob of 14-40 px (about 4-10 mm), filled, centre in the outer 20 % of the page."""
        if not (14 <= c["h"] <= 40 and 14 <= c["w"] <= 40):
            return False
        if not 0.7 <= c["h"] / c["w"] <= 1.4:
            return False
        if c["n"] / (c["h"] * c["w"]) < 0.55:
            return False
        return (min(c["cx"], self.width - c["cx"]) < 0.2 * self.width
                or min(c["cy"], self.height - c["cy"]) < 0.2 * self.height)

    def split(self) -> tuple[list[dict], list[dict]]:
        """(punch holes, everything else)"""
        holes = [c for c in self.components if self.is_punch_hole(c)]
        rest = [c for c in self.components if not self.is_punch_hole(c)]
        return holes, rest
