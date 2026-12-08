"""Style and script of the marking on the review page: Gunnar marks pages and documents in the page itself and
downloads his marks as one JSON file, which the agent reads with 'papierkram scan anmerkungen einlesen'.

How it stays light on a page of 1000+ thumbnails: no control is in the markup. The figures carry only their page
hash (data-h) and the documents the hash of their first page (data-k); one delegated listener adds a small
'markieren' button to a figure (or 'Anmerkung' to a document) when the pointer first comes near it, and one
shared side panel is built when it is opened. The bar at the bottom (counter, filters, 'Anmerkungen speichern')
is built at load.

Kept in the browser's localStorage (key per scan store; try/catch - without it the page works and says so).
Marks already read into the store (the identities in #anm-daten) are dropped from the browser's storage at
load, so nothing counts twice. The file format: AnnotationFile; the identity of one mark: Annotation.identity_of
(the same string as identity() below). The mark buttons come from AnnotationMarks (#anm-daten)."""
from __future__ import annotations


class MarkingAssets:
    CSS = """
#mkbar { position: fixed; left: 0; right: 0; bottom: 0; z-index: 20; display: flex; flex-wrap: wrap; gap: 6px 14px;
  align-items: center; padding: 6px 14px; background: var(--surface); border-top: 1px solid var(--border); font-size: .9em; }
#mkbar .cnt { font-weight: 600; } #mkbar .msg { flex-basis: 100%; color: var(--ok); } #mkbar .msg.bad { color: var(--danger); }
#mkbar button.save { font-weight: 600; cursor: pointer; }
body.mkon main { padding-bottom: 90px; }
.mkbtn { margin-left: 4px; font-size: .75em; cursor: pointer; }
#mkpanel { position: fixed; top: 10px; right: 10px; z-index: 30; width: min(340px, 94vw); max-height: calc(100vh - 110px); overflow: auto;
  background: var(--surface); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: 0 4px 18px rgba(0,0,0,.25); padding: 10px; }
#mkpanel h3 { margin: 0 0 6px; } #mkpanel .row { margin: 6px 0; }
#mkpanel button.mkt { margin: 2px 2px 0 0; cursor: pointer; border: 1px solid var(--border); border-radius: 3px;
  background: var(--surface-2); color: var(--text); padding: 2px 7px; }
#mkpanel button.mkt.on { background: var(--accent); border-color: var(--accent); color: var(--surface); }
#mkpanel textarea { width: 100%; min-height: 70px; font: inherit; } #mkpanel input[type=text] { width: 100%; font: inherit; }
#mkpanel .hint { color: var(--text-2); font-size: .85em; }
figure.pg.mk, article.doc.mk { outline: 2px solid var(--accent); outline-offset: 1px; }
.mkb { display: block; color: var(--accent); font-weight: 600; }
.anm { display: block; margin-top: 2px; } .an { display: inline-block; border-radius: 3px; padding: 0 4px; margin: 1px 2px 0 0; }
.an-offen { background: var(--warn-bg); color: var(--warn); border: 1px solid var(--warn); }
.an-umgesetzt { color: var(--text-2); opacity: .7; border: 1px dashed var(--border); }
.an-verworfen { color: var(--text-2); opacity: .6; text-decoration: line-through; }
body.f-mk figure.pg:not(.mk):not(.an-mk) { display: none; }
body.f-mk article.doc:not(.mk):not(.an-mk):not(:has(figure.mk, figure.an-mk)) { display: none; }
body.f-mk section.chunk:not(:has(.mk, .an-mk)), body.f-mk .unclear:not(:has(.mk, .an-mk)),
body.f-mk .slip:not(:has(.mk, .an-mk)) { display: none; }
body.f-un figure.pg:not(.st-unklar):not(.doubt) { display: none; }
body.f-un article.attention figure.pg { display: block !important; }
body.f-un article.doc:not(.attention):not(:has(figure.st-unklar, figure.doubt)) { display: none; }
body.f-un section.chunk:not(:has(article.attention, figure.doubt)), body.f-un .slip:not(:has(figure.doubt)) { display: none; }
@media print { #mkbar, #mkpanel, .mkbtn { display: none; } }
"""
    SCRIPT = r"""
(function () {
  'use strict';
  var dataEl = document.getElementById('anm-daten');
  if (!dataEl || !document.querySelector) return;
  var D;
  try { D = JSON.parse(dataEl.textContent); } catch (e) { return; }
  var KEY = 'papierkram.scan.anmerkungen.' + D.stapel;
  var known = {};
  (D.bekannt || []).forEach(function (k) { known[k] = true; });
  var storage = null;
  try { storage = window.localStorage; storage.setItem(KEY + '.probe', '1'); storage.removeItem(KEY + '.probe'); }
  catch (e) { storage = null; }
  var state = { eintraege: {}, gespeichert: {} };
  if (storage) {
    try {
      var saved = JSON.parse(storage.getItem(KEY) || 'null');
      if (saved && typeof saved.eintraege === 'object') { state = saved; state.gespeichert = state.gespeichert || {}; }
    } catch (e) { /* a broken entry is ignored: the page still works */ }
  }

  function trim(t) { return (t || '').replace(/^\s+|\s+$/g, ''); }
  // the identity of each mark of an entry - the same string as Annotation.identity_of in Python
  function identities(e) {
    var out = [];
    if (e.ziel === 'seite') {
      var base = 'p:' + e.seite + '|' + e.ref + '|';
      Object.keys(e.marken || {}).forEach(function (m) {
        var v = e.marken[m]; out.push(base + m + '|' + (v === true ? '' : String(v)) + '|');
      });
      if (e.trenner && trim(e.trenner.kuerzel)) out.push(base + 'trenner|' + trim(e.trenner.kuerzel) + '|' + trim(e.trenner.text));
      if (trim(e.anmerkung)) out.push(base + 'anmerkung||' + trim(e.anmerkung));
    } else if (trim(e.anmerkung)) {
      out.push('d:' + e.seite + '||anmerkung||' + trim(e.anmerkung));
    }
    return out;
  }
  function isEmpty(e) { return identities(e).length === 0; }
  // marks already read into the store are dropped here: the page shows them from the store
  function prune(e) {
    if (e.ziel === 'seite') {
      var base = 'p:' + e.seite + '|' + e.ref + '|';
      Object.keys(e.marken || {}).forEach(function (m) {
        var v = e.marken[m]; if (known[base + m + '|' + (v === true ? '' : String(v)) + '|']) delete e.marken[m];
      });
      if (e.trenner && known[base + 'trenner|' + trim(e.trenner.kuerzel) + '|' + trim(e.trenner.text)]) delete e.trenner;
      if (e.anmerkung && known[base + 'anmerkung||' + trim(e.anmerkung)]) delete e.anmerkung;
    } else if (e.anmerkung && known['d:' + e.seite + '||anmerkung||' + trim(e.anmerkung)]) {
      delete e.anmerkung;
    }
  }
  Object.keys(state.eintraege).forEach(function (k) {
    var e = state.eintraege[k]; prune(e); if (isEmpty(e)) delete state.eintraege[k];
  });
  Object.keys(state.gespeichert).forEach(function (id) { if (known[id]) delete state.gespeichert[id]; });

  function persist() {
    if (!storage) return;
    try { storage.setItem(KEY, JSON.stringify(state)); }
    catch (e) { say('Der Zwischenspeicher des Browsers nimmt nichts mehr an - bitte jetzt „Anmerkungen speichern“.', true); }
  }

  function keyOf(el) { return el.tagName === 'FIGURE' ? 'p:' + el.getAttribute('data-h') + '|' + el.getAttribute('data-ref')
                                                       : 'd:' + el.getAttribute('data-k'); }
  function entryOf(el, create) {
    var k = keyOf(el), e = state.eintraege[k];
    if (!e && create) {
      e = el.tagName === 'FIGURE'
        ? { ziel: 'seite', seite: el.getAttribute('data-h'), ref: el.getAttribute('data-ref'), marken: {} }
        : { ziel: 'dokument', seite: el.getAttribute('data-k'), dokument: parseInt(el.id.slice(1), 10) || 0 };
    }
    return e;
  }
  function elementOf(k) {
    if (k.charAt(0) === 'p') {
      var i = k.indexOf('|'), ref = k.slice(i + 1);
      var all = document.querySelectorAll('figure.pg[data-h="' + k.slice(2, i) + '"]');
      for (var j = 0; j < all.length; j++) if (all[j].getAttribute('data-ref') === ref) return all[j];
      return null;
    }
    return document.querySelector('article.doc[data-k="' + k.slice(2) + '"]');
  }
  function label(name) {
    for (var i = 0; i < D.marken.length; i++) if (D.marken[i].name === name) return D.marken[i].label;
    return name;
  }
  function summary(e) {
    var parts = Object.keys(e.marken || {}).map(function (m) {
      return label(m) + (e.marken[m] === true ? '' : ' ' + e.marken[m] + '°');
    });
    if (e.trenner && trim(e.trenner.kuerzel)) parts.push('Trennblatt ' + trim(e.trenner.kuerzel));
    if (trim(e.anmerkung)) parts.push('Anmerkung');
    return parts.join(', ');
  }
  function paint(el) {
    var e = entryOf(el, false), has = e && !isEmpty(e);
    el.classList.toggle('mk', !!has);
    var host = el.tagName === 'FIGURE' ? el.querySelector('figcaption') : el.querySelector('h4');
    if (!host) return;
    var b = host.querySelector('.mkb');
    if (!has) { if (b) b.remove(); return; }
    if (!b) { b = document.createElement('span'); b.className = 'mkb'; host.appendChild(b); }
    b.textContent = 'markiert: ' + summary(e);
  }

  // ---- the bar
  var bar = document.createElement('div'); bar.id = 'mkbar';
  bar.innerHTML = '<span class="cnt"></span>'
    + '<label><input type="checkbox" class="fmk"> nur Markiertes</label>'
    + '<label><input type="checkbox" class="fun"> nur Unklares/Strittiges</label>'
    + '<button type="button" class="save">Anmerkungen speichern</button>'
    + '<span class="hint">Seite oder Dokument markieren: „markieren“ bzw. „Anmerkung“ anklicken</span>'
    + '<span class="msg"></span>';
  document.body.appendChild(bar); document.body.classList.add('mkon');
  var msgEl = bar.querySelector('.msg');
  function say(text, bad) { msgEl.textContent = text; msgEl.classList.toggle('bad', !!bad); }
  function count() {
    var n = 0, m = 0;
    Object.keys(state.eintraege).forEach(function (k) {
      identities(state.eintraege[k]).forEach(function (id) { n++; if (!state.gespeichert[id]) m++; });
    });
    bar.querySelector('.cnt').textContent = n + ' Markierung' + (n === 1 ? '' : 'en') + ', davon ' + m
      + ' noch nicht gespeichert · ' + D.eingelesen + ' eingelesen (' + D.offen + ' offen)';
  }
  bar.querySelector('.fmk').addEventListener('change', function (ev) { document.body.classList.toggle('f-mk', ev.target.checked); });
  bar.querySelector('.fun').addEventListener('change', function (ev) { document.body.classList.toggle('f-un', ev.target.checked); });
  if (!storage) say('Der Browser erlaubt hier keinen Zwischenspeicher: Markierungen gehen beim Schließen verloren - vorher speichern.', true);

  function two(n) { return (n < 10 ? '0' : '') + n; }
  bar.querySelector('.save').addEventListener('click', function () {
    var list = [];
    Object.keys(state.eintraege).forEach(function (k) {
      var e = state.eintraege[k];
      if (isEmpty(e)) return;
      var out = { ziel: e.ziel, seite: e.seite, zeit: e.zeit || new Date().toISOString() };
      if (e.ziel === 'seite') {
        out.ref = e.ref;
        if (Object.keys(e.marken || {}).length) out.marken = e.marken;
        if (e.trenner && trim(e.trenner.kuerzel)) out.trenner = { kuerzel: trim(e.trenner.kuerzel), text: trim(e.trenner.text) };
      } else { out.dokument = e.dokument; }
      if (trim(e.anmerkung)) out.anmerkung = trim(e.anmerkung);
      list.push(out);
    });
    if (!list.length) { say('Noch nichts markiert, Gunnar.', true); return; }
    var now = new Date();
    var name = 'scan_anmerkungen_' + now.getFullYear() + '-' + two(now.getMonth() + 1) + '-' + two(now.getDate())
      + '_' + two(now.getHours()) + two(now.getMinutes()) + '.json';
    var doc = { format: 'papierkram-scan-anmerkungen', version: 1, stapel: D.stapel, erstellt: now.toISOString(), eintraege: list };
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 1)], { type: 'application/json' }));
    a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
    list.forEach(function (e) { identities(e).forEach(function (id) { state.gespeichert[id] = true; }); });
    persist(); count();
    say('Gespeichert als „' + name + '“ im Download-Ordner. Sag dem Agenten: „Lies meine Scan-Anmerkungen '
      + name + ' aus dem Download-Ordner ein und setz sie um.“');
  });

  // ---- buttons on demand and the panel
  function ensureButton(el) {
    if (!el || el.getAttribute('data-mkb')) return;
    el.setAttribute('data-mkb', '1');
    var host = el.tagName === 'FIGURE' ? el.querySelector('figcaption') : el.querySelector('h4');
    if (!host) return;
    var b = document.createElement('button'); b.type = 'button'; b.className = 'mkbtn';
    b.textContent = el.tagName === 'FIGURE' ? 'markieren' : 'Anmerkung';
    host.appendChild(b);
  }
  function near(ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    ensureButton(t.closest('figure.pg[data-h]'));
    ensureButton(t.closest('article.doc[data-k]'));
  }
  document.addEventListener('mouseover', near);
  document.addEventListener('focusin', near);

  var panel = null;
  function changed(el, e) {
    e.zeit = new Date().toISOString();
    var k = keyOf(el);
    if (isEmpty(e)) delete state.eintraege[k]; else state.eintraege[k] = e;
    persist(); paint(el); count();
  }
  function openPanel(el) {
    if (panel) panel.remove();
    var e = entryOf(el, true), page = el.tagName === 'FIGURE';
    panel = document.createElement('div'); panel.id = 'mkpanel';
    var h = document.createElement('h3');
    h.textContent = page ? 'Seite ' + el.getAttribute('data-ref') : el.id + ' (Dokument)';
    panel.appendChild(h);
    if (page) {
      var row = document.createElement('div'); row.className = 'row';
      D.marken.forEach(function (m) {
        if (m.values) {
          var sel = document.createElement('select'); sel.title = m.hint;
          sel.innerHTML = '<option value="">' + m.label + ': nein</option>' + m.values.map(function (v) {
            return '<option value="' + v + '">' + m.label + ' ' + v + '°</option>'; }).join('');
          sel.value = e.marken[m.name] ? String(e.marken[m.name]) : '';
          sel.addEventListener('change', function () {
            if (sel.value) e.marken[m.name] = parseInt(sel.value, 10); else delete e.marken[m.name];
            changed(el, e);
          });
          row.appendChild(sel);
          return;
        }
        var b = document.createElement('button'); b.type = 'button'; b.className = 'mkt' + (e.marken[m.name] ? ' on' : '');
        b.textContent = m.label; b.title = m.hint;
        b.addEventListener('click', function () {
          if (e.marken[m.name]) delete e.marken[m.name]; else e.marken[m.name] = true;
          b.classList.toggle('on', !!e.marken[m.name]); changed(el, e);
        });
        row.appendChild(b);
      });
      panel.appendChild(row);
      if (el.classList.contains('st-trenner')) {
        var slip = document.createElement('div'); slip.className = 'row';
        slip.innerHTML = '<label>Trennblatt: Kürzel <input type="text" class="tk"></label>'
          + '<label>Text <input type="text" class="tt"></label>';
        var tk = slip.querySelector('.tk'), tt = slip.querySelector('.tt');
        tk.value = e.trenner ? e.trenner.kuerzel : ''; tt.value = e.trenner ? e.trenner.text : '';
        var upd = function () {
          if (trim(tk.value) || trim(tt.value)) e.trenner = { kuerzel: tk.value, text: tt.value }; else delete e.trenner;
          changed(el, e);
        };
        tk.addEventListener('input', upd); tt.addEventListener('input', upd);
        panel.appendChild(slip);
      }
    }
    var note = document.createElement('div'); note.className = 'row';
    note.innerHTML = '<label>Anmerkung für die KI<textarea></textarea></label>';
    var ta = note.querySelector('textarea'); ta.value = e.anmerkung || '';
    ta.addEventListener('input', function () { e.anmerkung = ta.value; changed(el, e); });
    panel.appendChild(note);
    if (el.querySelector('.anm')) {
      var old = document.createElement('p'); old.className = 'hint';
      old.textContent = 'Schon eingelesen: ' + el.querySelector('.anm').textContent;
      panel.appendChild(old);
    }
    var close = document.createElement('button'); close.type = 'button'; close.textContent = 'fertig';
    close.addEventListener('click', function () { panel.remove(); panel = null; });
    panel.appendChild(close);
    var tip = document.createElement('p'); tip.className = 'hint';
    tip.textContent = 'Wird sofort im Browser gemerkt. Zum Schluss unten „Anmerkungen speichern“.';
    panel.appendChild(tip);
    document.body.appendChild(panel);
  }
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    if (t && t.classList && t.classList.contains('mkbtn')) {
      ev.preventDefault();
      openPanel(t.closest('figure.pg[data-h]') || t.closest('article.doc[data-k]'));
    }
  });
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && panel) { panel.remove(); panel = null; } });

  Object.keys(state.eintraege).forEach(function (k) { var el = elementOf(k); if (el) paint(el); });
  persist(); count();
})();
"""
