"""
Úrovně detailu časových řad pro prohlížeč záznamu (numerika bez I/O): obálka min / max po sloupcích grafu, přesné vzorky
v úseku, odečty v čase kurzoru a statistika úseku, průměry po intervalech (korelace) a události v záznamu.

Řada = (časy float64 vzestupně, hodnoty float32) bez neplatných vzorků – stejný výběr a stejné hodnoty, jaké prohlížeč
dostává v binárním balíku `app.signalpack` (Float32), takže odečty z obálky a z plného záznamu jsou shodné.

Obálka (`envelope`): úsek [a, b] se rozdělí na `buckets` stejně širokých časových skupin (sloupců grafu). V každé neprázdné
skupině zůstanou čtyři skutečné vzorky: první, minimum, maximum a poslední; ostatní se vynechají. Prohlížeč je kreslí
stejně jako plná data (v každém sloupci svislá úsečka od minima k maximu a čára přes první / poslední vzorek), takže špičky,
skoky i nasycení zůstanou vidět a obraz se od plného záznamu liší nejvýše o sub-pixelovou odchylku. Má-li úsek nejvýše
`4 · buckets` vzorků, vrátí se všechny (přesná data) – pak je obraz shodný s dnešním. K úseku se přidá ještě po jednom
sousedním vzorku vlevo a vpravo (čára dosáhne k okraji grafu).
"""
import numpy as np

PER_BUCKET = 4              # vzorků na skupinu v obálce: první, min, max, poslední
MAX_EXACT = 4_000_000       # nejvíc vzorků všech signálů v jednom požadavku na přesná data


def clean(t, v):
    """Řada bez neplatných vzorků, seřazená podle času (jako `signalpack.pack`); hodnoty jako float32."""
    t = np.asarray(t, float)
    v = np.asarray(v, float)
    m = np.isfinite(t) & np.isfinite(v)
    if not m.all():
        t, v = t[m], v[m]
    if len(t) > 1 and (t[1:] < t[:-1]).any():
        order = np.argsort(t, kind="stable")
        t, v = t[order], v[order]
    return t, v.astype(np.float32)


def window(t, a, b):
    """Meze úseku [a, b] v řadě: (i0, i1) = vzorky uvnitř, [i0, i1)."""
    return int(np.searchsorted(t, a, "left")), int(np.searchsorted(t, b, "right"))


def empty(exact=True):
    return dict(t=np.zeros(0), v=np.zeros(0, np.float32), exact=exact, n_range=0, lo=None, hi=None)


def envelope(t, v, a, b, buckets, per=PER_BUCKET, pad=True):
    """
    Řada v úseku [a, b] pro kreslení: všechny vzorky, je-li jich nejvýš `per · buckets`, jinak obálka (viz modul).
    Vrací dict(t, v, exact, n_range, lo, hi): `n_range` = počet vzorků v úseku, `lo` / `hi` = skutečné minimum a maximum
    v úseku (ne jen z vrácených vzorků), `exact` = vrácena všechna data úseku. `pad` přidá sousední vzorky mimo úsek.
    """
    i0, i1 = window(t, a, b)
    n = i1 - i0
    if n == 0:
        j0, j1 = (max(i0 - 1, 0), min(i1 + 1, len(t))) if pad else (i0, i1)
        return dict(empty(), t=t[j0:j1], v=v[j0:j1])
    vw = v[i0:i1]
    lo, hi = float(vw.min()), float(vw.max())
    j0, j1 = (max(i0 - 1, 0), min(i1 + 1, len(t))) if pad else (i0, i1)
    if n <= per * buckets:
        return dict(t=t[j0:j1], v=v[j0:j1], exact=True, n_range=n, lo=lo, hi=hi)
    sel = bucket_indices(t[i0:i1], vw, a, b, buckets) + i0
    if pad:                                           # sousední vzorek před a za úsekem
        sel = np.concatenate([[j0] if j0 < i0 else [], sel, [i1] if j1 > i1 else []]).astype(np.int64)
    return dict(t=t[sel], v=v[sel], exact=False, n_range=n, lo=lo, hi=hi)


def bucket_indices(tw, vw, a, b, buckets):
    """Indexy (vzestupně) prvního, minimálního, maximálního a posledního vzorku každé neprázdné časové skupiny úseku."""
    edges = a + (b - a) * np.arange(buckets) / buckets
    starts = np.searchsorted(tw, edges, "left")
    ends = np.append(starts[1:], len(tw))
    ne = ends > starts
    s, e = starts[ne], ends[ne]
    cnt = e - s
    mn = np.minimum.reduceat(vw, s)
    mx = np.maximum.reduceat(vw, s)
    flat = np.flatnonzero(vw == np.repeat(mn, cnt))      # první vzorek s hodnotou minima ve skupině
    imin = flat[np.searchsorted(flat, s)]
    flat = np.flatnonzero(vw == np.repeat(mx, cnt))
    imax = flat[np.searchsorted(flat, s)]
    idx = np.sort(np.stack([s, imin, imax, e - 1], axis=1), axis=1).ravel()
    keep = np.ones(len(idx), bool)
    keep[1:] = idx[1:] != idx[:-1]
    return idx[keep]


def exact_window(t, v, a, b, limit):
    """Všechny vzorky v [a, b]; je jich víc než `limit`, vrací se jen počet (`exact` False, bez dat)."""
    i0, i1 = window(t, a, b)
    n = i1 - i0
    vw = v[i0:i1]
    lo, hi = (float(vw.min()), float(vw.max())) if n else (None, None)
    if n > limit:
        return dict(empty(False), n_range=n, lo=lo, hi=hi)
    return dict(t=t[i0:i1], v=vw, exact=True, n_range=n, lo=lo, hi=hi)


def nearest(t, v, x):
    """Nejbližší vzorek k času x (při shodě vzdálenosti dřívější): (čas, hodnota), nebo None bez vzorků."""
    n = len(t)
    if not n:
        return None
    i = int(np.searchsorted(t, x, "left"))
    if i <= 0:
        i = 0
    elif i >= n:
        i = n - 1
    else:
        i = i - 1 if x - t[i - 1] <= t[i] - x else i
    return float(t[i]), float(v[i])


def stats(t, v, a, b, above=()):
    """Statistika vzorků mezi časy a, b (jako prohlížeč): min, max, průměr, σ (populační), počet a počty vzorků nad prahy."""
    lo, hi = (a, b) if a <= b else (b, a)
    i0 = int(np.searchsorted(t, lo, "left"))
    i1 = int(np.searchsorted(t, hi + 1e-12, "left"))
    if i1 <= i0:
        return None
    x = v[i0:i1].astype(np.float64)
    return dict(min=float(x.min()), max=float(x.max()), mean=float(x.mean()), sd=float(x.std()), n=i1 - i0,
                above=[int((x > y).sum()) for y in above])


def bin_means(t, v, a, dt, n):
    """
    Průměr vzorků v intervalech [a + i·dt, a + (i + 1)·dt), i < n; prázdný interval = poslední hodnota, před prvním
    vzorkem NaN (stejná definice jako binMean v viewer_an.js – vstup korelace).
    """
    g = a + np.arange(n) * dt
    start0 = int(np.searchsorted(t, g[0], "left"))
    ends = np.searchsorted(t, g + dt, "left")
    starts = np.concatenate([[start0], ends[:-1]])
    cnt = np.maximum(ends - starts, 0)
    cs = np.concatenate([[0.0], np.cumsum(v.astype(np.float64))])
    out = np.full(n, np.nan)
    ok = cnt > 0
    out[ok] = (cs[np.maximum(ends, starts)] - cs[starts])[ok] / cnt[ok]
    first = float(v[start0 - 1]) if start0 > 0 else np.nan
    idx = np.where(ok, np.arange(n), -1)
    idx = np.maximum.accumulate(idx)
    return np.where(idx >= 0, out[np.maximum(idx, 0)], first)


def median_step(t):
    """Medián rozdílů sousedních časů (perioda vzorků), 1 bez dvou vzorků."""
    if len(t) < 2:
        return 1.0
    d = np.diff(t)
    d = d[d > 0]
    return float(np.median(d)) if len(d) else 1.0
