"""The main chart of the category report: net spending per month as stacked columns by subcategory, inline
SVG (no library, no network), a hover tooltip from a small inline script, the values as a table below.

Colours follow the categorical slots of the dataviz reference palette in fixed order (light and dark steps),
a ninth or further part folds into the eighth slot as 'Übrige'. Incomplete months are drawn pale. A part
that is negative in a month (more refunded than bought) is not drawn; the tooltip and the table show it."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class CategoryChart:
    SLOTS = 8
    REST = "Übrige"
    WIDTH, HEIGHT = 1000, 320
    LEFT, RIGHT, TOP, BOTTOM = 64, 8, 14, 30
    GAP = 1.5                       # surface gap between stacked segments and neighbouring columns
    MAX_BAR = 24
    CSS = """
.cat-chart{--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s8:#ec4647;
--grid:#e7e7e7;--axis:#c2c2c2;--hover:rgba(11,11,11,.06);position:relative}
@media (prefers-color-scheme:dark){.cat-chart{--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;
--s6:#0aac23;--s7:#9887ef;--s8:#eb6263;--grid:#303030;--axis:#474747;--hover:rgba(255,255,255,.08)}}
.cat-chart svg{display:block;width:100%;min-width:640px;height:auto}
.cat-chart .tick{fill:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.cat-chart .grid{stroke:var(--grid);stroke-width:1}
.cat-chart .base{stroke:var(--axis);stroke-width:1}
.cat-chart .inc{opacity:.38}
.cat-chart .hit{fill:transparent}
.cat-chart .hit:hover{fill:var(--hover)}
.cat-chart .tip{position:absolute;pointer-events:none;background:var(--card);color:var(--fg);border:1px solid var(--line);
border-radius:6px;padding:.4rem .6rem;font-size:.8rem;line-height:1.35;box-shadow:0 2px 8px rgba(0,0,0,.15);
white-space:nowrap;display:none;z-index:3}
.cat-chart .tip b{display:block;margin-bottom:.15rem}
.cat-chart .tip i,.legend i.sw{display:inline-block;width:.7rem;height:.7rem;border-radius:2px;margin-right:.35rem;vertical-align:-1px}
.legend i.pale{opacity:.38;background:var(--muted)}
@media print{.cat-chart .tip{display:none!important}.cat-chart svg{min-width:0}}
"""
    SCRIPT = """
document.querySelectorAll('.cat-chart').forEach(function(box){
  var esc=function(s){var d=document.createElement('span');d.textContent=s;return d.innerHTML;};
  var tip=box.querySelector('.tip'), colors=box.dataset.colors.split(' '), names=box.dataset.parts.split('|');
  box.addEventListener('mousemove',function(e){
    var t=e.target; if(!t.classList||!t.classList.contains('hit')){tip.style.display='none';return;}
    var vals=t.dataset.v.split('|'), html='<b>'+esc(t.dataset.m)+'</b>';
    for(var i=0;i<names.length;i++){html+='<div><i style="background:var('+colors[i]+')"></i>'+names[i]+': '+vals[i]+'</div>';}
    html+='<div><b>Summe: '+esc(t.dataset.t)+'</b></div>'+(t.dataset.n?'<div>'+esc(t.dataset.n)+'</div>':'');
    tip.innerHTML=html; tip.style.display='block';
    var r=box.getBoundingClientRect(), x=e.clientX-r.left+14, w=tip.offsetWidth;
    if(x+w>r.width) x=e.clientX-r.left-w-14;
    tip.style.left=Math.max(0,x)+'px'; tip.style.top=(e.clientY-r.top+12)+'px';
  });
  box.addEventListener('mouseleave',function(){tip.style.display='none';});
});
"""

    def render(self, months: list[dict], parts: list[str], title: str) -> RawHtml:
        if not months:
            return H.el("p", "keine Einträge", "empty")
        names, series = self._fold(months, parts)
        colors = [f"--s{i + 1}" for i in range(len(names))]
        legend = H.el("div", H.join(
            [H.el("span", H.join([RawHtml(f'<i class="sw" style="background:var({c})"></i>'), n]))
             for n, c in zip(names, colors)]
            + [H.el("span", H.join([RawHtml('<i class="sw pale"></i>'), "blass: Monat nicht vollständig in den Daten"]))]),
            "legend")
        svg = self._svg(months, names, series, colors, title)
        box = H.el("div", H.join([legend, svg, RawHtml('<div class="tip" role="presentation"></div>')]),
                   "chart cat-chart", data_colors=" ".join(colors), data_parts="|".join(names))
        return H.join([H.el("div", box, "scroll"), self._table(months, parts)])

    # --- data -----------------------------------------------------------------------------
    def _fold(self, months: list[dict], parts: list[str]) -> tuple[list[str], list[list[int]]]:
        """part names (at most SLOTS) and per month the cents per name"""
        if len(parts) <= self.SLOTS:
            return list(parts), [[m["parts"][p] for p in parts] for m in months]
        keep = parts[:self.SLOTS - 1]
        return keep + [self.REST], [[m["parts"][p] for p in keep] + [sum(m["parts"][p] for p in parts[self.SLOTS - 1:])]
                                    for m in months]

    # --- drawing ---------------------------------------------------------------------------
    def _svg(self, months, names, series, colors, title) -> RawHtml:
        plot_w = self.WIDTH - self.LEFT - self.RIGHT
        plot_h = self.HEIGHT - self.TOP - self.BOTTOM
        base = self.TOP + plot_h
        top_value = max((sum(v for v in values if v > 0) for values in series), default=0)
        step, ticks = self._ticks(top_value)
        scale = plot_h / (step * ticks) if top_value > 0 else 0
        band = plot_w / len(months)
        bar = min(self.MAX_BAR, max(band - self.GAP, 1))
        out = [f'<svg viewBox="0 0 {self.WIDTH} {self.HEIGHT}" role="img" aria-label="{H.esc(title)}">']
        for i in range(ticks + 1):
            y = base - i * step * scale
            out.append(f'<line class="{"base" if i == 0 else "grid"}" x1="{self.LEFT}" x2="{self.WIDTH - self.RIGHT}" '
                       f'y1="{y:.1f}" y2="{y:.1f}"/>')
            out.append(f'<text class="tick" x="{self.LEFT - 8}" y="{y + 4:.1f}" text-anchor="end">'
                       f'{self._euros(i * step)}</text>')
        for i, (m, values) in enumerate(zip(months, series)):
            x = self.LEFT + i * band + (band - bar) / 2
            out.append(self._column(x, bar, base, scale, values, colors, m["complete"]))
            if i == 0 or m["month"].endswith("-01"):
                tx = self.LEFT + i * band
                out.append(f'<line class="base" x1="{tx:.1f}" x2="{tx:.1f}" y1="{base}" y2="{base + 5}"/>')
                out.append(f'<text class="tick" x="{tx + 2:.1f}" y="{base + 18}">{m["month"][:4]}</text>')
        for i, (m, values) in enumerate(zip(months, series)):
            note = "" if m["complete"] else f"nicht vollständig: {m['reason']}"
            out.append(f'<rect class="hit" x="{self.LEFT + i * band:.2f}" y="{self.TOP}" width="{band:.2f}" '
                       f'height="{plot_h}" data-m="{G.month(m["month"])}" data-t="{G.money(m["total_cents"])}" '
                       f'data-v="{H.esc("|".join(G.money(v) for v in values))}" data-n="{H.esc(note)}"/>')
        out.append("</svg>")
        return RawHtml("".join(out))

    def _column(self, x, width, base, scale, values, colors, complete) -> str:
        shown = [(v, c) for v, c in zip(values, colors) if v > 0]
        out, y = [], base
        for k, (value, color) in enumerate(shown):
            h = value * scale
            bottom = y - (self.GAP if k else 0)
            top = y - h
            y = top
            if bottom - top < 0.3:
                continue
            last = k == len(shown) - 1
            out.append(f'<path d="{self._shape(x, width, top, bottom, last)}" style="fill:var({color})"/>')
        css = "" if complete else ' class="inc"'
        return f"<g{css}>{''.join(out)}</g>"

    @staticmethod
    def _shape(x: float, w: float, top: float, bottom: float, rounded: bool) -> str:
        """a column segment; the top segment gets rounded upper corners, the baseline stays square"""
        r = min(3.0, w / 2, bottom - top) if rounded else 0
        if r <= 0:
            return f"M{x:.2f},{bottom:.2f}V{top:.2f}H{x + w:.2f}V{bottom:.2f}Z"
        return (f"M{x:.2f},{bottom:.2f}V{top + r:.2f}Q{x:.2f},{top:.2f} {x + r:.2f},{top:.2f}"
                f"H{x + w - r:.2f}Q{x + w:.2f},{top:.2f} {x + w:.2f},{top + r:.2f}V{bottom:.2f}Z")

    @staticmethod
    def _ticks(top_cents: int) -> tuple[int, int]:
        """a clean step in cents (1, 2, 5 x 10^k euros) and the number of steps (3 to 6) above the top"""
        if top_cents <= 0:
            return 100_00, 1
        magnitude = 100
        while True:
            for factor in (1, 2, 5):
                step = factor * magnitude
                count = -(-top_cents // step)
                if count <= 6:
                    return step, max(count, 1)
            magnitude *= 10

    @staticmethod
    def _euros(cents: int) -> str:
        return f"{cents // 100:,}".replace(",", ".") + " €"

    def _table(self, months: list[dict], parts: list[str]) -> RawHtml:
        table = HtmlTable(["Monat", *parts, "Summe", "Hinweis"], numeric=tuple(range(1, len(parts) + 2)))
        for m in months:
            table.add_row([G.month(m["month"]), *(G.money(m["parts"][p]) for p in parts), G.money(m["total_cents"]),
                           "" if m["complete"] else f"nicht vollständig ({m['reason']})"],
                          None if m["complete"] else "ended")
        return H.el("details", H.join([H.el("summary", "Werte als Tabelle"), table.render()]))
