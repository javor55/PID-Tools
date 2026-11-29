/*
 * Úrovně detailu dat pro prohlížeč záznamu (viewer.js) – zapíná se jen s D.lod (grafy Trendy, Model, Diagnostika; graf
 * Kvality dat má data v paměti a tento modul nepoužívá).
 *
 * Prohlížeč nemá celý záznam. Každý signál má přehled celého záznamu (obálka min / max v rozlišení obrazovky, `ov`) a
 * mezipaměť posledních úseků (`wins`: úsek zobrazeného výřezu s okraji, obálka nebo – je-li v úseku málo vzorků – všechny
 * vzorky). Kreslí se z nejlepšího úseku, který výřez pokrývá (`pick`); do příchodu detailu zůstává přehled. Změna výřezu
 * (zoom, posun) po krátké prodlevě vyžádá nový úsek (`ensure`), starší požadavek na detail se zruší.
 *
 * Číselné odečty (kurzory, tabulka, CSV, události, analýzy) nikdy nevycházejí z obálky: buď z úseku s úplnými vzorky
 * (`exact`), který celý požadovaný rozsah pokrývá, nebo se úplné vzorky / odečty vyžádají na serveru (`need`, `probe`,
 * `events`, `steps`, `bins`) – s mezipamětí a stavem „čeká“ (odpověď pak vyvolá `hooks.changed`).
 *
 * api (z frontend/src/api/lod.ts): T, window(names, a, b, buckets, tag), exact(names, a, b, maxPoints), probe(spec),
 * events(), steps(name, frac), bins(names, a, dt, n), cancel(tag).
 * hooks: view() → [a, b], width() → šířka grafu [px], names() → zobrazené signály, sig(name) → signál prohlížeče,
 * redraw(), changed() (data odečtů dorazila), busy(bool), error(text).
 */
export const MAX_EXACT = 4_000_000;          // stejný limit jako app.lod.MAX_EXACT (vzorků všech signálů v jednom požadavku)
const KEEP_WINS = 6, KEEP_EXACT = 3, KEEP_PROBE = 24, DELAY = 120, MARGIN = 1, RETRY_MS = 5000;

const lbs = (a, x, n) => {                    // první index s a[i] >= x
  let lo = 0, hi = n;
  while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < x) lo = m + 1; else hi = m; }
  return lo;
};

/** Odečet z úplných vzorků (stejná definice jako app.lod.nearest / stats): nejbližší vzorek a statistika úseku. */
export function localProbe(s, at, a, b, above) {
  const pts = at.map((x) => {
    if (!s.n) return null;
    const i = lbs(s.t, x, s.n);
    const j = i <= 0 ? 0 : i >= s.n ? s.n - 1 : x - s.t[i - 1] <= s.t[i] - x ? i - 1 : i;
    return { t: s.t[j], v: s.v[j] };
  });
  let stats = null;
  if (a !== null && a !== undefined && b !== null && b !== undefined) {
    const lo = Math.min(a, b), hi = Math.max(a, b);
    const i0 = lbs(s.t, lo, s.n), i1 = lbs(s.t, hi + 1e-12, s.n);
    if (i1 > i0) {
      let mn = Infinity, mx = -Infinity, sum = 0;
      const ab = above.map(() => 0);
      for (let i = i0; i < i1; i++) {
        const v = s.v[i];
        if (v < mn) mn = v;
        if (v > mx) mx = v;
        sum += v;
        for (let k = 0; k < above.length; k++) if (v > above[k]) ab[k]++;
      }
      const n = i1 - i0, mean = sum / n;
      let q = 0;
      for (let i = i0; i < i1; i++) { const d = s.v[i] - mean; q += d * d; }
      stats = { min: mn, max: mx, mean, sd: Math.sqrt(q / n), n, above: ab };
    }
  }
  return { at: pts, stats };
}

export default function createLod(api, hooks) {
  const T = api.T;
  const store = {};                              // název → {ov, wins: []}
  const st = (n) => store[n] || (store[n] = { ov: null, wins: [] });
  let timer = 0, flying = 0, dead = false;
  const inflight = new Set(), failed = new Map();
  const xc = new Map();                          // přesné vzorky: klíč → {state, ds, n, limit, promise}
  const pc = new Map();                          // odečty: klíč → {state, res}
  const slots = {};                              // „kdo se ptá naposledy“: starší dotazy téhož místa (kurzory, tooltip) se neposílají
  let xcWait = null;                             // čekající (odložený) dotaz na úplné vzorky

  const busy = () => hooks.busy(flying > 0 || !!timer);
  const fail = (e) => { if (!dead && !(e && e.name === "CancelledError")) hooks.error(String(e && e.message || e)); };

  function mk(raw, wa, wb, buckets, padded) {
    return { t: raw.t, v: raw.v, n: raw.t.length, exact: raw.exact, nRange: raw.nRange, lo: raw.lo, hi: raw.hi, wa, wb,
             bw: raw.exact ? 0 : (wb - wa) / buckets, k: buckets, padded };
  }
  const covers = (d, a, b) => d.wa <= a + 1e-9 && d.wb >= b - 1e-9;
  /** Úsek je pro výřez [a, b] při `px` sekundách na pixel dost podrobný. */
  const adequate = (d, a, b, px) => covers(d, a, b) && (d.exact || d.bw <= px * 1.5);

  /** Nejlepší úsek pro výřez: přesný, jinak nejpodrobnější pokrývající, jinak přehled. */
  function pick(name) {
    const s = st(name), [va, vb] = hooks.view();
    let best = null;
    for (const d of [s.ov, ...s.wins]) {
      if (!d || !covers(d, va, vb)) continue;
      if (d.exact) { if (!best || !best.exact || (d.wb - d.wa) < (best.wb - best.wa)) best = d; }
      else if (!best || (!best.exact && d.bw < best.bw)) best = d;
    }
    return best || s.ov || null;
  }
  const overview = (name) => st(name).ov;

  // ---- okno (kreslení)
  function fetchWin(names, a, b, buckets, tag) {
    const key = `${tag}|${names.join("\u0001")}|${a}|${b}|${buckets}`;
    if (inflight.has(key)) return Promise.resolve();
    if (failed.has(key) && Date.now() - failed.get(key) < RETRY_MS) return Promise.resolve();   // po chybě se hned nezkouší znovu
    if (tag === "detail") api.cancel("detail");             // starší požadavek na detail už není potřeba
    inflight.add(key);
    flying++; busy();
    return api.window(names, a, b, buckets, tag).then((res) => {
      if (dead) return;
      failed.delete(key);
      for (const n of names) {
        const raw = res[n];
        if (!raw) continue;
        const d = mk(raw, a, b, buckets, true), s = st(n);
        if (tag === "ov") s.ov = d;
        else { s.wins.unshift(d); if (s.wins.length > KEEP_WINS) s.wins.pop(); }
      }
    }).catch((e) => { if (!(e && e.name === "CancelledError")) failed.set(key, Date.now()); fail(e); })
      .finally(() => { inflight.delete(key); flying--; if (!dead) { busy(); hooks.redraw(); } });
  }
  // Skupiny obálky ležejí přesně na sloupcích grafu (px): přehled má W skupin na W px, úsek detailu začíná o celý počet
  // sloupců před výřezem – obraz z obálky je pak v okamžiku vyžádání shodný s obrazem z plných dat.
  const cols = () => Math.min(6000, Math.max(100, Math.round(hooks.width())));
  /** Co je potřeba načíst pro aktuální výřez: přehled (chybí / jiná šířka grafu) a signály bez dost podrobného úseku. */
  function plan() {
    const [va, vb] = hooks.view(), span = vb - va, W = cols(), px = span / W;
    const names = hooks.names(), full = va <= 0 && vb >= T, m = span * 0.25;   // detail se chystá dřív, než výřez opustí pokrytý úsek
    const noOv = names.filter((n) => { const o = st(n).ov; return !o || (!o.exact && o.k !== W); });
    const need = names.filter((n) => {
      if (full && !st(n).ov) return false;                  // celý záznam: stačí přehled, který právě dorazí
      const d = pick(n);
      return !(d && adequate(d, Math.max(0, va - m), Math.min(T, vb + m), px));
    });
    return { noOv, need, va, vb, span, W, px };
  }
  function run() {
    timer = 0;
    if (dead) return;
    const p = plan();
    if (p.noOv.length) fetchWin(p.noOv, 0, T, p.W, "ov");
    if (p.need.length) {
      const side = Math.floor(p.W * MARGIN);
      fetchWin(p.need, p.va - side * p.px, p.vb + side * p.px, p.W + 2 * side, "detail");
    }
    busy();
  }
  /** Po změně výřezu nebo zobrazených signálů: je-li co načíst, po krátké prodlevě vyžádá chybějící přehled / detail. */
  function ensure(now) {
    const p = plan();
    clearTimeout(timer);
    timer = 0;
    if (p.noOv.length || p.need.length) timer = setTimeout(run, now ? 0 : DELAY);
    busy();
  }
  /** Přehled zadaných signálů (pro první vykreslení); vyřeší se i při chybě. */
  function ready(names) {
    const noOv = names.filter((n) => !st(n).ov);
    return noOv.length ? fetchWin(noOv, 0, T, cols(), "ov") : Promise.resolve();
  }

  // ---- úplné vzorky pro odečty a analýzy
  /** Úsek s úplnými vzorky pokrývající [a, b] (z přehledu nebo úseků); vypočtený signál (`local`) = celý. */
  function exactIn(name, a, b) {
    const sg = hooks.sig(name);
    if (sg && sg.local) return sg;
    const s = st(name);
    for (const d of [s.ov, ...s.wins]) if (d && d.exact && covers(d, a, b)) return d;
    return null;
  }
  function getExact(names, a, b, delay) {
    const key = `${names.join("\u0001")}|${a}|${b}`;
    let c = xc.get(key);
    if (c) { xc.delete(key); xc.set(key, c); return c; }
    c = { state: "pending", promise: null };
    xc.set(key, c);
    while (xc.size > KEEP_EXACT + 1) xc.delete(xc.keys().next().value);
    c.promise = new Promise((resolve) => {
      const go = () => {
        if (dead) return resolve(c);
        api.exact(names, a, b, MAX_EXACT).then((res) => {
          const long = names.some((n) => res[n] && res[n].tooLong);
          if (long) Object.assign(c, { state: "long", n: names.reduce((q, n) => Math.max(q, res[n] ? res[n].nRange : 0), 0), limit: MAX_EXACT });
          else {
            const ds = {};
            for (const n of names) if (res[n]) ds[n] = mk(res[n], a, b, 1, false);
            Object.assign(c, { state: "ready", ds });
          }
        }).catch((e) => { Object.assign(c, { state: "error", error: String(e && e.message || e) }); xc.delete(key); fail(e); })
          .finally(() => { resolve(c); if (!dead) hooks.changed(); });
      };
      if (delay) {                                          // plynulá změna výřezu: odloží se, starší odložený dotaz se zahodí
        if (xcWait) { clearTimeout(xcWait.timer); xc.delete(xcWait.key); xcWait.resolve(xcWait.c); }
        xcWait = { key, c, resolve, timer: setTimeout(() => { xcWait = null; go(); }, delay) };
      } else go();
    });
    return c;
  }
  /**
   * Úplné vzorky signálů v [a, b] (viz getExact): {state: "ready", ds: {název: úsek}} | {state: "pending"} |
   * {state: "long", n, limit} | {state: "error"}. Co už je v paměti pokryté, se vrací hned; zbytek se vyžádá (s prodlevou
   * `delay` ms – při plynulé změně výřezu) a po příchodu se zavolá hooks.changed.
   */
  function need(names, a, b, delay) {
    const out = {}, rest = [];
    for (const n of names) { const d = exactIn(n, a, b); if (d) out[n] = d; else rest.push(n); }
    if (!rest.length) return { state: "ready", ds: out };
    const c = getExact(rest, a, b, delay);
    if (c.state !== "ready") return c;
    return { state: "ready", ds: Object.assign(out, c.ds) };
  }
  /** Totéž jako `need` jako příslib (export CSV, vzorce): vyřeší se až s hotovými daty nebo stavem long / error. */
  async function needAsync(names, a, b) {
    const out = {}, rest = [];
    for (const n of names) { const d = exactIn(n, a, b); if (d) out[n] = d; else rest.push(n); }
    if (!rest.length) return { state: "ready", ds: out };
    const c = getExact(rest, a, b, 0);
    await c.promise;
    return c.state === "ready" ? { state: "ready", ds: Object.assign(out, c.ds) } : c;
  }

  // ---- odečty (kurzory, tooltip)
  /**
   * Nejbližší vzorky k časům `at` a statistika [a, b] (pro `above` počty nad prahy) všech `names`: z úplných vzorků v paměti,
   * jinak ze serveru (dotaz místa `slot` se odloží o `delay` ms a starší dotaz téhož místa se zahodí). Vrací
   * {state: "ready", res: {název: {at, stats}}} | {state: "pending" | "error"}.
   */
  function probe(names, at, a, b, above, slot, delay) {
    const none = a === null || a === undefined;
    const lo = Math.min(...at, ...(none ? [] : [a, b])), hi = Math.max(...at, ...(none ? [] : [a, b]));
    const res = {}, rest = [];
    for (const n of names) {
      const d = exactIn(n, lo, hi);
      if (d) res[n] = localProbe(d, at, none ? null : a, none ? null : b, above); else rest.push(n);
    }
    if (!rest.length) return { state: "ready", res };
    const key = `${rest.join("\u0001")}|${at.join(",")}|${a}|${b}|${above.join(",")}`;
    let c = pc.get(key);
    if (!c) {
      c = { state: "pending", res: null };
      pc.set(key, c);
      while (pc.size > KEEP_PROBE) pc.delete(pc.keys().next().value);
      slots[slot || ""] = key;
      const go = () => {
        if (dead) return;
        if (slot && slots[slot] !== key) { pc.delete(key); return; }          // mezitím se ptá novější odečet téhož místa
        api.probe({ names: rest, at, a: none ? null : a, b: none ? null : b, above })
          .then((r) => Object.assign(c, { state: "ready", res: r }))
          .catch((e) => { Object.assign(c, { state: "error" }); pc.delete(key); fail(e); })
          .finally(() => { if (!dead && (!slot || slots[slot] === key)) hooks.changed(); });
      };
      if (delay) setTimeout(go, delay); else go();
    } else { pc.delete(key); pc.set(key, c); slots[slot || ""] = key; }
    return c.state === "ready" ? { state: "ready", res: Object.assign(res, c.res) } : { state: c.state };
  }

  function destroy() {
    dead = true;
    clearTimeout(timer);
    if (xcWait) clearTimeout(xcWait.timer);
    api.cancel("detail"); api.cancel("ov");
  }
  const state = () => ({ busy: flying > 0 || !!timer, flying });
  return { ensure, ready, pick, overview, exactIn, need, needAsync, probe, destroy, state, covers, adequate,
           events: () => api.events(), steps: (n, f) => api.steps(n, f), bins: (n, a, dt, c) => api.bins(n, a, dt, c), T };
}
