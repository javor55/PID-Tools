"""Úrovně detailu časových řad (app.lod): obálka min / max, přesné vzorky, okraje úseku, mezery (NaN), odečty a statistika."""
import numpy as np
import pytest

from pidtools.app import lod


def _series(n=20000, seed=1, spike=True):
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=float)
    v = np.cumsum(rng.normal(0, 0.1, n)).astype(np.float32)
    if spike:
        v[n // 3] += 500                                   # osamělá špička
        v[n // 2] -= 300
    return t, v


def _columns(t, v, a, b, k):
    """Referenční rozdělení na k sloupců stejně jako v prohlížeči: index prvního vzorku každého sloupce."""
    edges = a + (b - a) * np.arange(k) / k
    return np.searchsorted(t, edges, "left")


def test_envelope_preserves_min_max_per_column():
    t, v = _series()
    k = 300
    r = lod.envelope(t, v, 0, t[-1], k, pad=False)
    assert not r["exact"] and r["n_range"] == len(t)
    assert len(r["t"]) <= lod.PER_BUCKET * k and np.all(np.diff(r["t"]) > 0)
    st = _columns(t, v, 0, t[-1], k)
    en = np.append(st[1:], len(t))
    for s, e in zip(st, en):
        if e <= s:
            continue
        m = (r["t"] >= t[s]) & (r["t"] <= t[e - 1])
        assert r["v"][m].min() == v[s:e].min() and r["v"][m].max() == v[s:e].max()
        assert r["v"][m][0] == v[s] and r["v"][m][-1] == v[e - 1]        # první a poslední vzorek sloupce
    assert r["lo"] == float(v.min()) and r["hi"] == float(v.max())       # skutečné extrémy, ne jen z obálky


def test_envelope_samples_are_real_samples():
    t, v = _series()
    r = lod.envelope(t, v, 100, 15000, 200)
    idx = np.searchsorted(t, r["t"])
    assert np.array_equal(t[idx], r["t"]) and np.array_equal(v[idx], r["v"])


def test_spikes_survive():
    t, v = _series()
    r = lod.envelope(t, v, 0, t[-1], 50)
    assert r["v"].max() == v.max() and r["v"].min() == v.min()
    assert t[len(t) // 3] in r["t"] and t[len(t) // 2] in r["t"]


def test_exact_when_few_samples():
    t, v = _series(500)
    r = lod.envelope(t, v, 100, 300, 100, pad=False)                      # 201 vzorků ≤ 4 · 100
    assert r["exact"] and r["n_range"] == 201
    assert np.array_equal(r["t"], t[100:301]) and np.array_equal(r["v"], v[100:301])


def test_range_edges_inclusive_and_padding():
    t, v = _series(1000, spike=False)
    r = lod.envelope(t, v, 10, 20, 100)                                    # [10, 20] včetně obou krajů + sousedé
    assert r["exact"] and r["t"][0] == 9 and r["t"][-1] == 21 and r["n_range"] == 11
    r = lod.envelope(t, v, 10, 20, 100, pad=False)
    assert r["t"][0] == 10 and r["t"][-1] == 20
    r = lod.envelope(t, v, -50, 5, 100)                                    # před začátkem záznamu
    assert r["t"][0] == 0 and r["n_range"] == 6
    r = lod.envelope(t, v, 990, 5000, 100)                                 # za koncem záznamu
    assert r["t"][-1] == 999 and r["n_range"] == 10


def test_empty_range():
    t, v = _series(1000, spike=False)
    r = lod.envelope(t, v, 2000, 3000, 100)
    assert r["n_range"] == 0 and r["lo"] is None and r["exact"]
    r = lod.envelope(t, v, 100.2, 100.8, 100)                              # mezi dvěma vzorky: jen sousedé
    assert r["n_range"] == 0 and list(r["t"]) == [100, 101]


def test_nan_gaps_stay_gaps():
    """Neplatné vzorky (NaN) se vyřadí a časová mezera zůstane (prohlížeč podle ní přeruší čáru)."""
    t = np.arange(10000, dtype=float)
    v = np.sin(t / 50)
    v[3000:6000] = np.nan
    ct, cv = lod.clean(t, v)
    assert len(ct) == 7000 and cv.dtype == np.float32
    r = lod.envelope(ct, cv, 0, 9999, 100)
    assert not np.any((r["t"] >= 3000) & (r["t"] < 6000))
    assert np.diff(r["t"]).max() >= 3000


def test_clean_sorts_and_drops_invalid():
    t = np.array([3.0, 1.0, np.nan, 2.0, 4.0])
    v = np.array([30.0, 10.0, 5.0, np.inf, 40.0])
    ct, cv = lod.clean(t, v)
    assert list(ct) == [1.0, 3.0, 4.0] and list(cv) == [10.0, 30.0, 40.0]


def test_constant_signal_and_single_bucket():
    t = np.arange(5000, dtype=float)
    v = np.full(5000, 7.0, np.float32)
    r = lod.envelope(t, v, 0, 4999, 10)
    assert set(r["v"]) == {7.0} and r["t"][0] == 0 and r["t"][-1] == 4999 and len(r["t"]) <= 40
    r = lod.envelope(t, v, 0, 4999, 1)
    assert r["lo"] == r["hi"] == 7.0


def test_exact_window_limit():
    t, v = _series(1000, spike=False)
    r = lod.exact_window(t, v, 100, 199, 1000)
    assert r["exact"] and len(r["t"]) == 100 and r["t"][0] == 100 and r["t"][-1] == 199
    r = lod.exact_window(t, v, 0, 999, 500)
    assert not r["exact"] and r["n_range"] == 1000 and len(r["t"]) == 0


def test_nearest_ties_and_edges():
    t = np.array([0.0, 1.0, 3.0])
    v = np.array([10.0, 11.0, 13.0], np.float32)
    assert lod.nearest(t, v, 2.0) == (1.0, 11.0)           # shoda vzdáleností → dřívější vzorek (jako viewer.js)
    assert lod.nearest(t, v, -5) == (0.0, 10.0) and lod.nearest(t, v, 99) == (3.0, 13.0)
    assert lod.nearest(t[:0], v[:0], 1) is None


def test_stats_match_numpy_and_above():
    t, v = _series(3000, spike=False)
    s = lod.stats(t, v, 500, 1500, above=[0.0, 5.0])
    x = v[500:1501].astype(float)
    assert s["n"] == 1001 and s["min"] == x.min() and s["max"] == x.max()
    assert s["mean"] == pytest.approx(x.mean()) and s["sd"] == pytest.approx(x.std())
    assert s["above"] == [int((x > 0).sum()), int((x > 5).sum())]
    assert lod.stats(t, v, 1500, 500)["n"] == 1001           # a > b se prohodí
    assert lod.stats(t, v, 5000, 6000) is None


def _bin_ref(t, v, a, dt, n):
    """Doslovný přepis binMean z viewer_an.js."""
    g = a + np.arange(n) * dt
    j = int(np.searchsorted(t, g[0], "left"))
    last = float(v[j - 1]) if j > 0 else np.nan
    out = np.zeros(n)
    for i in range(n):
        e = g[i] + dt
        s, c = 0.0, 0
        while j < len(t) and t[j] < e:
            s += float(v[j])
            c += 1
            j += 1
        if c:
            last = s / c
        out[i] = last
    return out


def test_bin_means_equal_reference():
    rng = np.random.default_rng(4)
    t = np.sort(rng.uniform(0, 1000, 3000))
    t = np.concatenate([t[t < 400], t[t > 600]])             # mezera uprostřed
    v = rng.normal(0, 1, len(t)).astype(np.float32)
    for a, dt, n in [(0, 7.3, 140), (-30, 50, 30), (350, 3, 120)]:
        np.testing.assert_allclose(lod.bin_means(t, v, a, dt, n), _bin_ref(t, v, a, dt, n), rtol=1e-9, equal_nan=True)


def test_median_step():
    assert lod.median_step(np.array([0.0, 1.0, 2.0, 3.5])) == 1.0
    assert lod.median_step(np.array([5.0])) == 1.0
