"""API – úrovně detailu signálů (/signals/lod/*): popis zdroje, obálka a přesné vzorky, odečty, události, průměry, chyby 4xx."""
import json
import time

import numpy as np
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from pidtools.api import create_app  # noqa: E402
from pidtools.app import lod, signal_events, signalpack  # noqa: E402

N = 30000


def _csv():
    """30 000 s po 1 s: SP se skoky, PV s osamělou špičkou, MV s nasycením, výpadek dat v PV, stavový signál."""
    rng = np.random.default_rng(5)
    t = np.arange(N)
    sp = np.where(t < 10000, 50.0, 60.0)
    pv = sp + np.cumsum(rng.normal(0, 0.02, N)) * 0.1
    pv[7000] += 40                                           # špička, kterou musí obálka zachovat
    mv = np.clip(50 + 30 * np.sin(t / 900), 0, 100)
    mv[20000:21000] = 100.0
    pv_txt = [("" if 15000 <= i < 15500 else f"{v:.3f}") for i, v in enumerate(pv)]    # výpadek: prázdné hodnoty
    st = ((t // 5000) % 2).astype(int)
    rows = ["Time,PV,SP,MV,State"] + [f"{i},{pv_txt[i]},{sp[i]},{mv[i]:.3f},{st[i]}" for i in range(N)]
    return "\n".join(rows).encode()


@pytest.fixture(scope="module")
def env():
    with TestClient(create_app(max_jobs=2)) as c:
        wid = c.post("/api/v1/workspaces").json()["id"]
        w = c.post(f"/api/v1/workspaces/{wid}/data/file", params={"name": "lod.csv"}, content=_csv(),
                   headers={"Content-Type": "application/octet-stream"}).json()
        assert w["has_data"] and w["n"] == N
        c.put(f"/api/v1/workspaces/{wid}/columns", json={"pv": "PV", "mv": "MV", "sp": "SP", "dists": []})
        yield c, f"/api/v1/workspaces/{wid}"


def _info(c, B, src):
    r = c.get(B + "/signals/lod/info", params={"src": src})
    assert r.status_code == 200, r.text
    return r.json()


def _items(info, src="raw"):
    return [dict(id=s["id"], src=src, name=s["name"]) for s in info["sigs"]]


def _win(c, B, items, t0, a, b, **kw):
    r = c.post(B + "/signals/lod/window", json=dict(items=items, t0=t0, a=a, b=b, **kw))
    assert r.status_code == 200, r.text
    return signalpack.unframe(r.content)


def test_info_all_sources_and_hash(env):
    c, B = env
    raw = _info(c, B, "raw")
    assert {s["id"] for s in raw["sigs"]} == {"PV", "SP", "MV", "State"} and raw["T"] == N - 1 and raw["tmin"] == 0
    pv = next(s for s in raw["sigs"] if s["id"] == "PV")
    assert pv["n"] == N - 500 and pv["dt"] == 1.0 and pv["hi"] > 80
    assert {s["id"] for s in _info(c, B, "grid")["sigs"]} >= {"pv", "mv", "sp"}
    al = _info(c, B, "all")
    assert {s["id"] for s in al["sigs"]} >= {"PV", "SP", "MV"} and all(":" in s["name"] for s in al["sigs"])
    assert _info(c, B, "raw")["hash"] == raw["hash"]
    assert c.get(B + "/signals/lod/info", params={"src": "bogus"}).status_code == 422
    assert c.get(B + "/signals/lod/info", params={"src": "curves"}).status_code == 409        # bez modelu


def test_window_envelope_is_small_and_keeps_spike(env):
    c, B = env
    raw = _info(c, B, "raw")
    items = _items(raw)
    full = {k: v for k, v in signalpack.unframe(c.get(B + "/signals").content)[1].items()}
    r = c.post(B + "/signals/lod/window", json=dict(items=items, t0=0, a=0, b=raw["T"], buckets=200))
    meta, sig = signalpack.unframe(r.content)
    assert len(r.content) < 120_000 and len(r.content) < 0.2 * len(c.get(B + "/signals").content)
    pv_t, pv_v = sig["PV"]
    assert pv_v.dtype == np.float32 and len(pv_t) <= 4 * 200 + 2 and np.all(np.diff(pv_t) > 0)
    fs = next(s for s in meta["sigs"] if s["name"] == "PV")
    assert not fs["exact"] and fs["n_range"] == N - 500 and fs["lo"] == pytest.approx(float(full["PV"][1].min()))
    assert fs["hi"] == pytest.approx(float(full["PV"][1].max())) and pv_v.max() == full["PV"][1].max()   # špička zůstala
    assert 7000 in pv_t
    idx = np.searchsorted(full["PV"][0], pv_t)               # obálka = skutečné vzorky záznamu
    assert np.array_equal(full["PV"][0][idx], pv_t) and np.array_equal(full["PV"][1][idx], pv_v)
    # výpadek PV (prázdné hodnoty) zůstane mezerou v časech
    assert np.diff(pv_t).max() >= 500


def test_window_exact_for_small_range_and_edges(env):
    c, B = env
    items = _items(_info(c, B, "raw"))
    full = signalpack.unframe(c.get(B + "/signals").content)[1]
    meta, sig = _win(c, B, items, 0, 1000, 1500, buckets=200)                  # 501 vzorků ≤ 4 · 200
    for k in ("PV", "SP", "MV", "State"):
        t, v = sig[k]
        m = next(s for s in meta["sigs"] if s["name"] == k)
        assert m["exact"] and m["n_range"] == 501 and len(t) == 503            # + po jednom sousedovi
        assert t[0] == 999 and t[-1] == 1501
        ref_t, ref_v = full[k]
        j = np.searchsorted(ref_t, 1000)
        assert np.array_equal(v[1:-1], ref_v[j:j + 501])
    meta, sig = _win(c, B, items, 0, -100, 10, buckets=200)                    # před začátkem
    assert sig["PV"][0][0] == 0 and next(s for s in meta["sigs"] if s["name"] == "PV")["n_range"] == 11
    meta, sig = _win(c, B, items, 0, N + 5, N + 50, buckets=200)               # za koncem: prázdno
    assert next(s for s in meta["sigs"] if s["name"] == "PV")["n_range"] == 0


def test_window_exact_mode_and_limit(env):
    c, B = env
    items = _items(_info(c, B, "raw"))[:2]
    meta, sig = _win(c, B, items, 0, 100, 199, exact=True)
    assert all(len(sig[k][0]) == 100 and sig[k][0][0] == 100 and sig[k][0][-1] == 199 for k in sig)
    meta, sig = _win(c, B, items, 0, 0, N, exact=True, max_points=1000)        # příliš dlouhý úsek: jen počty, bez dat
    assert all(s["too_long"] and s["n"] == 0 and s["n_range"] > 1000 for s in meta["sigs"])


def test_window_validation(env):
    c, B = env
    it = _items(_info(c, B, "raw"))[:1]
    post = lambda **kw: c.post(B + "/signals/lod/window", json=dict(dict(items=it, t0=0, a=0, b=10), **kw))  # noqa: E731
    assert post().status_code == 200
    assert post(a=10, b=5).status_code == 422                 # b ≤ a
    assert post(buckets=1).status_code == 422 and post(buckets=10 ** 6).status_code == 422
    assert post(items=[dict(it[0], name="NOPE")]).status_code == 404
    assert post(items=[dict(it[0], src="bogus")]).status_code == 422
    assert post(items=[dict(it[0], id="")]).status_code == 422
    assert post(items=[dict(it[0], id=str(i)) for i in range(401)]).status_code == 422
    assert post(max_points=5).status_code == 422
    assert post(a="x").status_code == 422
    assert c.post(B + "/signals/lod/window", json={}).status_code == 422
    assert c.post("/api/v1/workspaces/nope/signals/lod/window", json=dict(items=it, t0=0, a=0, b=10)).status_code in (404, 409)


def test_window_grid_and_all_sources(env):
    c, B = env
    for src in ("grid", "all"):
        info = _info(c, B, src)
        meta, sig = _win(c, B, _items(info, src), info["tmin"], 0, info["T"], buckets=100)
        assert set(sig) == {s["id"] for s in info["sigs"]} and all(len(t) <= 402 for t, _ in sig.values())


def test_probe_equals_full_data(env):
    c, B = env
    items = _items(_info(c, B, "raw"))
    full = signalpack.unframe(c.get(B + "/signals").content)[1]
    r = c.post(B + "/signals/lod/probe", json=dict(items=items, t0=0, at=[7000.4, 15200, 29999.9], a=6900, b=12000, above=[55.0]))
    assert r.status_code == 200
    out = {s["id"]: s for s in r.json()["signals"]}
    for k, (t, v) in full.items():
        # nejbližší vzorek (v mezeře PV je to okraj mezery) a statistika úseku z plných dat
        for x, got in zip([7000.4, 15200, 29999.9], out[k]["at"]):
            i = int(np.abs(t - x).argmin())
            assert got["t"] == t[i] and got["v"] == float(v[i])
        m = (t >= 6900) & (t <= 12000)
        st = out[k]["stats"]
        assert st["n"] == m.sum() and st["min"] == v[m].min() and st["max"] == v[m].max()
        assert st["mean"] == pytest.approx(float(v[m].mean(dtype=np.float64))) and st["above"] == [int((v[m] > 55.0).sum())]
    assert out["PV"]["at"][0]["v"] == pytest.approx(float(full["PV"][1][7000]))        # špička 7000
    assert c.post(B + "/signals/lod/probe", json=dict(items=items, t0=0, a=1)).status_code == 422     # jen jedna mez úseku
    assert c.post(B + "/signals/lod/probe", json=dict(items=items, t0=0, at=[0.0] * 65)).status_code == 422
    empty = c.post(B + "/signals/lod/probe", json=dict(items=items[:1], t0=0, a=N + 10, b=N + 20)).json()
    assert empty["signals"][0]["stats"] is None


def test_events_equal_direct_computation(env):
    c, B = env
    items = [dict(i, role=r) for i, r in zip(_items(_info(c, B, "raw")), ["", "", "", ""])]
    roles = {"PV": "PV", "SP": "SP", "MV": "MV", "State": ""}
    items = [dict(i, role=roles[i["id"]]) for i in items]
    r = c.post(B + "/signals/lod/events", json=dict(items=items, t0=0))
    assert r.status_code == 200
    ev = r.json()["events"]
    kinds = {e["kind"] for e in ev}
    assert {"sp", "sat", "state"} <= kinds
    full = signalpack.unframe(c.get(B + "/signals").content)[1]
    sigs = [dict(name=k, role=roles[k], t=full[k][0], v=full[k][1], axis=k) for k in ("PV", "SP", "MV", "State")]
    want = signal_events.events(sigs)
    assert [(e["kind"], e["sig"], e["t"]) for e in ev] == [(e["kind"], e["sig"], e["t"]) for e in want]
    st = c.post(B + "/signals/lod/events", json=dict(items=items[1:2], t0=0, mode="steps", frac=0.01)).json()["events"]
    assert [e["t"] for e in st] == [10000.0] and st[0]["kind"] == "step"
    assert c.post(B + "/signals/lod/events", json=dict(items=items, t0=0, mode="x")).status_code == 422
    assert c.post(B + "/signals/lod/events", json=dict(items=items, t0=0, mode="steps", frac=0)).status_code == 422


def test_bins_equal_direct_computation(env):
    c, B = env
    items = _items(_info(c, B, "raw"))[:2]
    r = c.post(B + "/signals/lod/bins", json=dict(items=items, t0=0, a=100, dt=37.5, n=300))
    assert r.status_code == 200
    n4 = int.from_bytes(r.content[:4], "little")
    meta = json.loads(r.content[4:4 + n4])                   # popis; hodnoty Float64 (bez časů)
    blob = memoryview(r.content)[4 + n4:]
    assert meta["f8"] and len(blob) == 2 * 300 * 8
    full = signalpack.unframe(c.get(B + "/signals").content)[1]
    for s in meta["sigs"]:
        got = np.frombuffer(blob, "<f8", s["n"], s["off"])
        np.testing.assert_allclose(got, lod.bin_means(full[s["name"]][0], full[s["name"]][1], 100, 37.5, 300), equal_nan=True)
    assert c.post(B + "/signals/lod/bins", json=dict(items=items, t0=0, a=0, dt=0, n=10)).status_code == 422
    assert c.post(B + "/signals/lod/bins", json=dict(items=items, t0=0, a=0, dt=1, n=1)).status_code == 422


def test_window_is_fast_for_long_record(env):
    c, B = env
    items = _items(_info(c, B, "raw"))
    t = time.perf_counter()
    for _ in range(5):
        _win(c, B, items, 0, 0, N, buckets=1500)
    assert (time.perf_counter() - t) / 5 < 1.0


def test_curves_source_after_identification():
    """Průběhy modelu (model, full, residual …) z úrovní detailu = `/model/curves`; po změně modelu se přepočtou."""
    with TestClient(create_app(max_jobs=2)) as c:
        wid = c.post("/api/v1/workspaces").json()["id"]
        B = f"/api/v1/workspaces/{wid}"
        c.post(B + "/data/demo")
        assert c.get(B + "/signals/lod/info", params={"src": "curves"}).status_code == 409
        c.patch(B + "/settings", json={"chosen": ["P1D", "I1D"]})
        job = c.post(B + "/identify").json()
        t0 = time.time()
        while c.get(f"/api/v1/jobs/{job['id']}").json()["state"] not in ("done", "error") and time.time() - t0 < 300:
            time.sleep(0.2)
        info = _info(c, B, "curves")
        assert {"pv", "mv", "model", "full", "residual"} <= {s["id"] for s in info["sigs"]}
        meta, sig = _win(c, B, _items(info, "curves"), info["tmin"], 0, info["T"], exact=True)
        ref = signalpack.unframe(c.get(B + "/model/curves").content)[1]
        for k, (t, v) in ref.items():
            assert np.array_equal(sig[k][0], t) and np.array_equal(sig[k][1], v), k
        h = info["hash"]
        c.put(B + "/model/select", json={"code": "P1D"})
        assert _info(c, B, "curves")["hash"] != h
