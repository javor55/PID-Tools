"""Kontrast textů změřený v prohlížeči (TICKET-030): sonda projde viditelné texty stránky a vrátí ty pod mezí (4,5 : 1)."""

# Barva textu i pozadí se skládají tak, jak je kreslí prohlížeč: průhledná pozadí předků, `opacity` skupin, u textu v SVG
# obdélník pod ním. Vynechává se to, co WCAG vyjímá (neaktivní prvky), a texty mimo obraz (`sr-only`). Plátno (canvas)
# nemá texty v DOM: `INIT` si při každém `fillText` zapíše barvu, sonda ji porovná s pozadím plátna.
PROBE = r"""(limit) => {
  const parse = (s) => {
    let m = /^rgba?\(([^)]+)\)/.exec(s);
    if (m) { const v = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v[3] ?? 1]; }
    m = /^color\(srgb ([^)]+)\)/.exec(s);
    if (m) { const v = m[1].split(/[ \/]+/).filter(Boolean).map(Number); return [v[0] * 255, v[1] * 255, v[2] * 255, v[3] ?? 1]; }
    return null;
  };
  const mix = (a, b, t) => [0, 1, 2].map((i) => a[i] * (1 - t) + b[i] * t);
  const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const hex = (c) => '#' + c.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');
  const css = new Map(), cs = (e) => css.get(e) ?? (css.set(e, getComputedStyle(e)), css.get(e));

  // [pozadí, text] prvku e: rekurzivně od kořene, `opacity` prvku míchá celou jeho skupinu s podkladem
  const paint = (chain, i, back, fg, svgBack) => {
    if (i === chain.length) { const b = svgBack ? mix(back, svgBack, svgBack[3]) : back; return [b, mix(b, fg, fg[3])]; }
    const st = cs(chain[i]), bg = parse(st.backgroundColor), op = +st.opacity;
    const [b, f] = paint(chain, i + 1, bg ? mix(back, bg, bg[3]) : back, fg, svgBack);
    return op < 1 ? [mix(back, b, op), mix(back, f, op)] : [b, f];
  };
  const under = (e) => {                                      // obdélník nakreslený v SVG těsně pod textem
    const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2; let hit = null;
    for (const q of e.ownerSVGElement.querySelectorAll('rect')) {
      if (!(q.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
      const b = q.getBoundingClientRect(), c = parse(cs(q).fill);
      if (!c || b.x > x || b.right < x || b.y > y || b.bottom < y) continue;
      const a = c[3] * +cs(q).fillOpacity * +cs(q).opacity;
      if (a > 0.5) hit = [c[0], c[1], c[2], a];
    }
    return hit;
  };
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 1.5 && r.height > 1.5 && cs(e).visibility === 'visible' && e.checkVisibility({ opacityProperty: true }); };
  const off = (e) => !!e.closest(':disabled, [aria-disabled="true"], .disabled') || !!e.closest('label, .dis')?.querySelector('input:disabled, select:disabled, button:disabled');
  const label = (e) => { const p = e.closest('[data-testid]'); const c = (e.getAttribute('class') || '').trim();
    return `${e.tagName.toLowerCase()}${c ? '.' + c.split(/\s+/).join('.') : ''} @${p ? p.dataset.testid : '-'}`; };

  const out = [], seen = new Set();
  const add = (e, colour, text) => {
    const chain = []; for (let n = e; n; n = n.parentElement) chain.unshift(n);
    const svg = e.ownerSVGElement;
    const fg = [...colour]; if (svg) fg[3] *= +cs(e).fillOpacity;
    const [b, f] = paint(chain, 0, [255, 255, 255], fg, svg ? under(e) : null), k = ratio(b, f);
    if (k >= limit) return;
    const id = label(e) + hex(f) + hex(b); if (seen.has(id)) return; seen.add(id);
    out.push({ ratio: +k.toFixed(2), fg: hex(f), bg: hex(b), text: text.trim().slice(0, 40), el: label(e) });
  };
  let n = 0;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t; (t = walk.nextNode());) {
    const e = t.parentElement;
    if (!t.data.trim() || !e || /^(SCRIPT|STYLE|OPTION|TITLE|DESC|NOSCRIPT)$/i.test(e.tagName) || !shown(e) || off(e)) continue;
    const c = parse(e instanceof SVGElement ? cs(e).fill : cs(e).color);
    if (c) { n++; add(e, c, t.data); }
  }
  for (const e of document.querySelectorAll('input:not([type=hidden], [type=checkbox], [type=radio], [type=file], [type=range], [type=color]), select, textarea')) {
    if (!shown(e) || off(e)) continue;
    n++;
    if (e.value) add(e, parse(cs(e).color), e.selectedOptions?.[0]?.text ?? e.value);
    else if (e.placeholder) add(e, parse(getComputedStyle(e, '::placeholder').color), e.placeholder);
  }
  for (const c of document.querySelectorAll('canvas')) {        // texty na plátně: barvy zapsal INIT při kreslení
    const got = window.__ink?.get(c); if (!got || !shown(c)) continue;
    const chain = []; for (let q = c; q; q = q.parentElement) chain.unshift(q);
    for (const [k, text] of got) {
      const [style, alpha] = k.split('|'), f = parse(style) ?? (/^#[0-9a-f]{6}$/.test(style) ? [1, 3, 5].map((i) => parseInt(style.slice(i, i + 2), 16)).concat(1) : null);
      if (!f) continue;
      n++; f[3] *= +alpha;
      const [b, g] = paint(chain, 0, [255, 255, 255], f, null), q = ratio(b, g);
      if (q < limit) out.push({ ratio: +q.toFixed(2), fg: hex(g), bg: hex(b), text: text.slice(0, 40), el: 'canvas ' + label(c) });
    }
  }
  return { n, bad: out.sort((a, b) => a.ratio - b.ratio) };
}"""


INIT = """() => { if (window.__inkOn) { window.__ink = new WeakMap(); return; }
  window.__inkOn = true; window.__ink = new WeakMap();
  const P = CanvasRenderingContext2D.prototype, f = P.fillText;
  P.fillText = function (t, ...a) {
    const k = this.fillStyle + '|' + this.globalAlpha; let m = window.__ink.get(this.canvas);
    if (!m) window.__ink.set(this.canvas, m = new Map());
    if (String(t).trim()) m.set(k, String(t));
    return f.call(this, t, ...a); }; }"""
# vzhled se mění stejným výběrem jako u uživatele (starší moduly se překreslují podle úložiště, ne jen podle data-theme)
THEME = """(v) => { const e = document.querySelector('select[aria-label="theme"]');
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(e, v); e.dispatchEvent(new Event('change', { bubbles: true })); }"""


def theme(pg, name):
    pg.evaluate(INIT)                                    # barvy z předchozího vzhledu pryč, plátna se překreslí
    pg.evaluate(THEME, name)
    pg.wait_for_function("(v) => document.documentElement.dataset.theme === v", arg=name)
    pg.wait_for_timeout(300)                             # přechody barev a překreslení grafů
    pg.wait_for_load_state("networkidle")


def low(pg, limit=4.5):
    """(počet změřených textů, texty pod mezí)"""
    r = pg.evaluate(PROBE, limit)
    return r["n"], r["bad"]
