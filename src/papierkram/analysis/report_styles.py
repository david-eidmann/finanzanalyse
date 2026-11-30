"""The stylesheet of the HTML report (inline, light/dark, print)."""
from __future__ import annotations


class ReportStyles:
    CSS = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#1c2330;--muted:#5b6575;--line:#d9dde4;--accent:#1f5fa8;
--credit:#17703a;--warn-bg:#fff1d6;--warn-fg:#7a4a00;--bad-bg:#fde2e0;--bad-fg:#8f1d16;
--new-bg:#e0ecfb;--new-fg:#17467f;--ok-bg:#e1f3e7;--ok-fg:#17703a;--end-bg:#eceef2;--end-fg:#5b6575;
--bar-income:#2f8f57;--bar-spend:#59657a;--bar-principal:#c28a1e;--bar-invest:#2f78c4;--action:#fff7e0;--action-line:#d99a00}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--card:#1d2128;--fg:#e6e9ee;--muted:#9aa4b3;--line:#333a45;
--accent:#7db3f0;--credit:#5fcf8a;--warn-bg:#4a3a12;--warn-fg:#f3cf7a;--bad-bg:#4d2220;--bad-fg:#f5aaa4;
--new-bg:#1d3552;--new-fg:#a8cdf5;--ok-bg:#1b3a29;--ok-fg:#8fdcab;--end-bg:#2a2f38;--end-fg:#9aa4b3;
--bar-income:#4cb97a;--bar-spend:#8b97ad;--bar-principal:#e0a838;--bar-invest:#5ea2ea;--action:#3a3115;--action-line:#e0a838}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);line-height:1.5;
font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;font-size:16px}
header.top{padding:1.2rem 16px .6rem;max-width:1100px;margin:0 auto}
header.top h1{margin:0 0 .2rem;font-size:1.7rem}
.stand,.summary{color:var(--muted);margin:.15rem 0}
.summary{color:var(--fg)}
nav{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line)}
nav ul{list-style:none;margin:0 auto;padding:0 8px;display:flex;flex-wrap:wrap;max-width:1100px}
nav a{display:block;padding:.55rem .7rem;color:var(--accent);text-decoration:none;font-size:.95rem}
nav a:hover{text-decoration:underline}
main{max-width:1100px;margin:0 auto;padding:0 16px 3rem}
section{margin-top:2rem;scroll-margin-top:3rem}
h2{font-size:1.4rem;margin:0 0 .8rem;border-bottom:2px solid var(--line);padding-bottom:.3rem}
h3{font-size:1.05rem;margin:0}
h4{font-size:1rem;margin:1.4rem 0 .5rem}
.empty{color:var(--muted);font-style:italic}
.small{font-size:.85rem;color:var(--muted)}
code{font-family:ui-monospace,SFMono-Regular,Consolas,Menlo,monospace;font-size:.82rem;word-break:break-all}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.9rem 1rem;margin:0 0 .9rem}
.card.decided{opacity:.72;background:transparent}
.card header{display:flex;flex-wrap:wrap;gap:.5rem;align-items:baseline}
.rank{font-weight:700;color:var(--muted);min-width:1.6rem}
.badge{display:inline-block;border-radius:999px;padding:.05rem .6rem;font-size:.78rem;background:var(--end-bg);color:var(--end-fg);white-space:nowrap}
.badge.active,.badge.ok{background:var(--ok-bg);color:var(--ok-fg)}
.badge.new{background:var(--new-bg);color:var(--new-fg);font-weight:700}
.badge.overdue,.badge.alert{background:var(--bad-bg);color:var(--bad-fg);font-weight:700}
.badge.deadline{background:var(--warn-bg);color:var(--warn-fg);font-weight:700}
.effect{margin:.4rem 0 0;font-weight:600}
.action{margin:.6rem 0;padding:.5rem .7rem;background:var(--action);border-left:4px solid var(--action-line);border-radius:4px}
.meta{display:flex;flex-wrap:wrap;gap:.3rem 1rem;margin:.4rem 0}
details{margin:.5rem 0}
summary{cursor:pointer;color:var(--accent)}
.scroll{overflow-x:auto;max-width:100%;margin:.4rem 0}
table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{padding:.35rem .6rem;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:.8rem;text-transform:none;color:var(--muted);white-space:nowrap}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.num .credit,.credit{color:var(--credit)}
tr.ended td{color:var(--muted)}
tr.overdue td:first-child{box-shadow:inset 4px 0 0 var(--bad-fg)}
tr.new td:first-child{box-shadow:inset 4px 0 0 var(--new-fg)}
tr.subrow td{font-size:.82rem;color:var(--muted);padding-top:0;padding-left:1.4rem}
tr.total td{font-weight:700;border-top:2px solid var(--line)}
tr.alert td{background:var(--warn-bg)}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:.8rem}
.tile{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.8rem 1rem}
.tile .label{color:var(--muted);font-size:.85rem}
.tile .value{font-size:1.7rem;font-weight:700;font-variant-numeric:tabular-nums}
.tile ul{margin:.4rem 0;padding-left:1.1rem;font-size:.88rem}
.chart{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.6rem .8rem}
.legend{display:flex;flex-wrap:wrap;gap:.3rem 1rem;font-size:.82rem;margin-bottom:.5rem}
.legend i{display:inline-block;width:.8rem;height:.8rem;border-radius:2px;margin-right:.3rem;vertical-align:-1px}
.mrow{display:grid;grid-template-columns:4.2rem 1fr;gap:.5rem;padding:.3rem 0;border-top:1px solid var(--line)}
.mrow .ml{font-size:.85rem;color:var(--muted);font-variant-numeric:tabular-nums}
.bar{display:flex;align-items:center;gap:.4rem;height:.8rem;margin:2px 0}
.bar b{display:block;height:100%;border-radius:2px;min-width:1px}
.bar span{font-size:.72rem;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}
.bar.thin{height:.45rem}
.income{background:var(--bar-income)}.spend{background:var(--bar-spend)}
.principal{background:var(--bar-principal)}.invest{background:var(--bar-invest)}
.share{display:flex;align-items:center;gap:.5rem;min-width:7rem}
.share i{display:block;height:.6rem;background:var(--bar-invest);border-radius:2px}
.cols{display:grid;gap:1rem}
@media (min-width:700px){.cols{grid-template-columns:1fr 1fr}}
@media (max-width:699px){body{font-size:15px}.mrow{grid-template-columns:3.6rem 1fr}}
@media print{body{background:#fff;color:#000}nav{display:none}.card,.tile,.chart{break-inside:avoid}
details::details-content{display:block!important;content-visibility:visible!important;height:auto!important}
.scroll{overflow:visible}}
"""
