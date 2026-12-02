"""Style and the small comfort script of the review page (colours and fonts of the browser view
'papierkram ui', light and dark). The page is complete without the script: it only adds the filter
'nur Auffälliges', click-to-enlarge and a copy button per command line."""
from __future__ import annotations


class ReviewAssets:
    CSS = """
:root { color-scheme: light dark;
  --bg: light-dark(#f5f5f2, #121212); --surface: light-dark(#ffffff, #1b1b1b); --surface-2: light-dark(#efeee9, #252525);
  --border: light-dark(#dcdad2, #383838); --text: light-dark(#191919, #ececec); --text-2: light-dark(#575757, #a8a8a8);
  --accent: light-dark(#1b64be, #7cb4f4); --accent-bg: light-dark(#e7effa, #1c293a);
  --danger: light-dark(#b3261e, #ff8f88); --danger-bg: light-dark(#fcebea, #3b201e);
  --warn: light-dark(#8a5300, #f2b84b); --warn-bg: light-dark(#fcf2df, #342a10);
  --ok: light-dark(#1d6b2a, #7fd38d); --ok-bg: light-dark(#e7f3e9, #1b2e1f);
  --radius: 6px; --font: system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --mono: ui-monospace, "Cascadia Mono", Consolas, "Courier New", monospace; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 15px/1.45 var(--font); }
main { max-width: 1400px; margin: 0 auto; padding: 16px; }
h1 { margin: 0 0 4px; font-size: 1.5em; } h2 { margin: 28px 0 8px; font-size: 1.25em; border-bottom: 1px solid var(--border); padding-bottom: 4px; }
h3 { margin: 18px 0 6px; font-size: 1.05em; } h4 { margin: 0 0 2px; font-size: 1em; }
a { color: var(--accent); } code, .mono { font-family: var(--mono); font-size: .9em; }
.muted, .meta { color: var(--text-2); } .meta { margin: 0 0 6px; font-size: .9em; }
header nav a { margin-right: 12px; }
.sum { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 6px; margin: 10px 0; }
.sum div { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 6px 8px; }
.sum dt { color: var(--text-2); font-size: .8em; } .sum dd { margin: 0; font-weight: 600; }
.check { padding: 8px 10px; border-radius: var(--radius); margin: 10px 0; }
.check.ok { background: var(--ok-bg); color: var(--ok); } .check.bad { background: var(--danger-bg); color: var(--danger); }
.warn { background: var(--warn-bg); color: var(--warn); border-radius: var(--radius); padding: 8px 10px; }
.warn ul { margin: 4px 0 0; padding-left: 20px; } .bad { color: var(--danger); } p.ok { color: var(--ok); }
section.chunk { margin: 14px 0; } .chunkhead { background: var(--accent-bg); padding: 6px 10px; border-radius: var(--radius); }
article.doc { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 10px; margin: 8px 0; }
article.doc.attention { border-left: 4px solid var(--warn); } article.conf-niedrig { border-left-color: var(--danger); }
.note { margin: 0 0 6px; font-style: italic; } .filed { margin: 0 0 6px; font-size: .9em; }
.pages, .grid { display: flex; flex-wrap: wrap; gap: 8px; align-items: flex-start; }
figure.pg { margin: 0; width: 170px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 4px; padding: 4px; }
figure.pg img { display: block; max-width: 100%; max-height: 240px; margin: 0 auto; cursor: zoom-in; background: #fff; }
figure.pg.large { width: 360px; } figure.pg.large img { max-height: 520px; }
figure.pg.big { width: min(900px, 96vw); } figure.pg.big img { max-height: none; width: 100%; cursor: zoom-out; }
figcaption { font-size: .78em; margin-top: 3px; overflow-wrap: anywhere; }
.flag { display: inline-block; border: 1px solid var(--border); border-radius: 3px; padding: 0 3px; margin: 1px 2px 0 0; color: var(--text-2); }
.flag.hand { color: var(--accent); border-color: var(--accent); } .flag.dup { color: var(--warn); border-color: var(--warn); }
.flag.doubt { color: var(--danger); border-color: var(--danger); } .why { display: block; color: var(--danger); }
figure.st-leer, figure.st-sichtschutz, figure.st-dublette, figure.st-entfernt { opacity: .92; }
.noimg { height: 120px; display: flex; align-items: center; justify-content: center; color: var(--danger); font-size: .8em; text-align: center; }
.unclear { display: flex; gap: 12px; align-items: flex-start; background: var(--surface); border: 1px solid var(--border);
  border-left: 4px solid var(--danger); border-radius: var(--radius); padding: 8px; margin: 8px 0; }
.cmd { margin: 3px 0; } .cmd code { background: var(--surface-2); border: 1px solid var(--border); border-radius: 3px; padding: 1px 5px; user-select: all; }
.cmd button { margin-left: 6px; font-size: .75em; cursor: pointer; }
ul.att li { margin: 6px 0; } .slip { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 8px; margin: 8px 0; }
table.cheat td { padding: 3px 10px 3px 0; vertical-align: top; }
body.only article.doc:not(.attention):not(.soft) { display: none; }
body.only section.chunk:not(:has(article.attention, article.soft)) { display: none; }
article.doc.soft { border-left: 4px solid var(--warn-bg); }
.conf.mittel { color: var(--warn); font-weight: 600; } .conf.niedrig { color: var(--danger); font-weight: 600; }
@media print { .noprint, .cmd button { display: none; } }
"""
    SCRIPT = """
(function () {
  var only = document.getElementById('only');  // shows documents needing a look and those with confidence 'mittel'
  if (only) only.addEventListener('change', function () { document.body.classList.toggle('only', only.checked); });
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (t.tagName === 'IMG' && t.closest('figure.pg')) { t.closest('figure.pg').classList.toggle('big'); }
  });
  document.querySelectorAll('.cmd code').forEach(function (c) {
    if (!navigator.clipboard) return;
    var b = document.createElement('button'); b.type = 'button'; b.textContent = 'kopieren';
    b.addEventListener('click', function () {
      navigator.clipboard.writeText(c.textContent).then(function () { b.textContent = 'kopiert'; });
    });
    c.parentNode.appendChild(b);
  });
})();
"""
