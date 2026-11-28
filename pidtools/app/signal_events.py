"""
Události v záznamu (skoky MV / SP / poruch, změny stavových signálů, MV na limitu, signál beze změny, výpadky dat) nad
plnými daty na serveru – přepis `events` a `steps` z frontend/src/legacy/viewer_an.js (stejné prahy a pořadí; shodu hlídá
tests/test_lod_events.py přes Node.js). Prohlížeč s úrovněmi detailu nemá celý záznam, proto události počítá server;
viewer_an.js zůstává pro grafy s daty v paměti (Kvalita dat) a pro vypočtené signály.

Signál = dict(name, role, t, v, axis): t vzestupně, v float (hodnoty float32 jako v balíku), `axis` = klíč časové osy
(signály se stejnou osou hlásí výpadky dat jen jednou).
"""
import numpy as np

MAXEV = 400                  # nejvíc událostí jednoho druhu na signál; víc = signál je příliš živý


def _median(x):
    """Medián jako v JS: prvek s indexem len >> 1 seřazených konečných hodnot."""
    x = np.sort(x[np.isfinite(x)])
    return float(x[len(x) >> 1]) if len(x) else float("nan")


def median_dt(t):
    """Perioda vzorků: medián kroků z řídkého vzorku (nejvýš ~4000), jako medDt ve viewer_an.js."""
    n = len(t)
    k = max(1, n // 4000)
    i = np.arange(k, n, k)
    m = _median(t[i] - t[i - 1]) if len(i) else float("nan")
    return m if np.isfinite(m) and m > 0 else 1.0


def steps_of(sig, kind, frac):
    """Skoky signálu (souvislá řada změn stejného směru nad prahem) – `stepsOf` z viewer_an.js."""
    t, v, n = sig["t"], sig["v"].astype(np.float64), len(sig["t"])
    if n < 5:
        return []
    dv = np.diff(v)
    k = max(1, (n - 1) // 20000)
    smp = dv[::k]
    med = _median(smp)
    dev = _median(np.abs(smp - med)) * 1.4826
    span = float(v.max() - v.min())
    if not span > 0:
        return []
    thr = max(6 * dev, frac * span, 1e-12)
    cand = np.flatnonzero(np.abs(dv) > thr)
    out, ci = [], 0
    while ci < len(cand):
        i = int(cand[ci])
        sg = np.sign(dv[i])
        b = i
        while b + 1 < n - 1 and b - i < 6 and np.sign(dv[b + 1]) == sg and abs(dv[b + 1]) > thr / 3:
            b += 1
        d = float(v[b + 1] - v[i])
        if abs(d) > thr:
            out.append(dict(t=float(t[i + 1]), kind=kind, sig=sig["name"], d=d, a=float(v[i]), b=float(v[b + 1])))
        if len(out) > MAXEV:
            return []
        ci = int(np.searchsorted(cand, b + 1, "left"))
    return out


def _runs(on):
    """Souvislé řady True: [(první, poslední)] indexy."""
    x = np.concatenate([[False], on, [False]]).astype(np.int8)
    d = np.diff(x)
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1))


def events(sigs, gap_min=0.0, flat_min=60.0):
    """Události všech signálů seřazené podle času (při shodě podle pořadí signálů) – `events` z viewer_an.js."""
    out, gaps_done = [], set()
    for s in sigs:
        t, v, n = s["t"], s["v"].astype(np.float64), len(s["t"])
        if n < 3:
            continue
        role, dt, ev = s.get("role") or "", median_dt(s["t"]), []
        states = None
        if not role:
            u = np.unique(v)
            states = u if 2 <= len(u) <= 6 else None
        if states is not None:
            for i in np.flatnonzero(v[1:] != v[:-1]) + 1:
                ev.append(dict(t=float(t[i]), kind="state", sig=s["name"], a=float(v[i - 1]), b=float(v[i])))
            if len(ev) > MAXEV:
                ev = []
        else:
            if role in ("MV", "SP", "DV"):
                ev += steps_of(s, role.lower(), 0.002 if role == "SP" else 0.01 if role == "MV" else 0.03)
            lo, hi = float(v.min()), float(v.max())
            span = hi - lo
            min_run = max(30 * dt, flat_min)
            if role == "MV" and span > 0 and lo >= -5 and hi <= 105:        # MV [%] na limitu 0 / 100 %
                for lim in [x for x in (lo, hi) if x <= 1 or x >= 99]:
                    tol = 0.002 * span
                    cnt = 0
                    for i0, i1 in _runs(np.abs(v - lim) <= tol):
                        if t[i1] - t[i0] >= min_run:
                            if cnt >= MAXEV:
                                continue
                            cnt += 1
                            ev.append(dict(t=float(t[i0]), t1=float(t[i1]), kind="sat", sig=s["name"], a=float(lim),
                                           d=float(t[i1] - t[i0])))
            if role != "SP" and span > 0:               # beze změny: přesně stejná hodnota déle než min_run
                same = int((v[1:] == v[:-1]).sum())
                if same < 0.5 * (n - 1):
                    cf = 0
                    starts = np.concatenate([[0], np.flatnonzero(v[1:] != v[:-1]) + 1])
                    ends = np.append(starts[1:], n) - 1
                    for j0, j1 in zip(starts, ends):
                        dur = float(t[j1] - t[j0])
                        if j1 > j0 and dur >= min_run:
                            if cf >= MAXEV:
                                continue
                            cf += 1
                            at_lim = role == "MV" and (v[j0] <= lo + 0.002 * span or v[j0] >= hi - 0.002 * span)
                            if not at_lim:
                                ev.append(dict(t=float(t[j0]), t1=float(t[j1]), kind="flat", sig=s["name"], a=float(v[j0]),
                                               d=dur))
        if s["axis"] not in gaps_done:                  # výpadky dat (jednou pro každou časovou osu)
            gaps_done.add(s["axis"])
            g_min = max(5 * dt, gap_min)
            for g in np.flatnonzero(np.diff(t) > g_min)[:MAXEV]:
                ev.append(dict(t=float(t[g]), t1=float(t[g + 1]), kind="gap", sig=s["name"], d=float(t[g + 1] - t[g])))
        out += ev
    out.sort(key=lambda e: e["t"])
    return out
