"""
Úsek identifikace dlouhého záznamu se počítá v kroku dat, ne na zhuštěné mřížce celého záznamu (TICKET-041).

Soubor = tři dny po 1 s (259 200 vzorků, mřížka přehledů má krok 8,64 s); smyčka se hýbe jen v úsecích po 2 h, jinde je klid.
"""
import time

import numpy as np
import pandas as pd
import pytest

from pidtools.app import audit, dataset
from pidtools.app.workspace import Workspace
from pidtools.core import simulate, simulate_dist

H, N, A = 7200, 259200, 600
B = N - H - 600                                  # druhý úsek na konci souboru
P1 = [1.2, 40.0, 10.0]


def _steps(vals, every):
    return np.asarray(vals)[(np.arange(H) // every) % len(vals)].astype(float)


def _frame(n=N, dv=False, second=False):
    """Skoky MV v úseku A, volitelně skoky poruchy (nebo znovu MV) v úseku B; šum je v obou délkách souboru stejný."""
    t, r = np.arange(H) * 1.0, np.random.default_rng(3)
    y, u, d = np.full(n, 60.0), np.full(n, 50.0), np.full(n, 20.0)
    mv = 50 + _steps([0, 6, -4, 3, 8, -2], 900)
    for a in (A, B) if second else (A,):
        u[a:a + H] = mv
        y[a:a + H] = 60 + simulate("P1D", P1, t, mv - 50, 1.0)
    if dv:
        q = 20 + _steps([0, 5, -5, 2], 1200)
        d[B:B + H] = q
        y[B:B + H] = 60 + simulate_dist(False, [0.8, 90.0, 25.0, 1, 0.0], t, q - 20, 1.0)
    noise = np.resize(r.normal(0, 0.1, A + H), n)
    return pd.DataFrame({"t": np.arange(n) * 1.0, "PV": y + noise, "MV": u, "SP": 60.0, "DV": d})


def _ws(df, dists=()):
    ws = Workspace()
    ws.load_frame(df, "zaznam.csv")
    ws.set_columns("PV", "MV", "SP", list(dists))
    ws.set(chosen=["P1D"], samp=1.0)
    return ws


@pytest.fixture(scope="module")
def frames():
    return dict(short=_frame(A + H + 600), long=_frame(), dv=_frame(dv=True), two=_frame(second=True))


def _ident(ws, a=A, b=A + H - 1):
    ws.rng = (float(a), float(b))
    assert not ws.identify()
    return ws.fit["res"]["P1D"]


def test_segment_of_long_file_gives_the_same_model_as_short_file(frames):
    s, w = _ws(frames["short"]), _ws(frames["long"])
    rs, rl = _ident(s), _ident(w)
    assert not s.grid.thinned and s.seg.Ts == s.grid.Ts == 1.0
    assert w.grid.thinned and w.grid.Ts > 8 and len(w.t) <= 30001 and w.n_src == N
    assert w.id_step == 1.0 and len(w.seg.t) == H
    assert np.allclose(rs["p"], rl["p"], rtol=1e-3, atol=0.05) and abs(rl["p"][2] - 10) <= 1.0      # dřív chyba 8 až 11 s
    assert rl["fit"] == pytest.approx(rs["fit"], abs=0.1)
    assert not w.stale


def test_step_grows_only_above_the_limit(frames):
    w = _ws(frames["long"])
    w.rng = (0.0, 199000.0)
    assert w.id_step == 1.0
    w.rng = (0.0, float(N - 1))
    assert w.id_step == pytest.approx((N - 1) / (dataset.MAX_PART - 1)) and len(w.seg.t) <= dataset.MAX_PART + 1
    assert w.seg.Ts == pytest.approx(w.id_step)


def test_windows_by_input_are_read_at_data_step(frames):
    w = _ws(frames["dv"], ["DV"])
    w.set(win_mode="inputs")
    w.set_wins("MV", [[A, A + H - 1]])
    w.set_wins("DV", [[B, B + H - 1]])
    assert not w.identify()
    r = w.fit["res"]["P1D"]
    assert w.id_step == 1.0 and r["method"] == "win"
    assert abs(r["p"][2] - 10) <= 1.0 and abs(r["pdl"][0][2] - 25) <= 1.5 and r["pdl"][0][0] == pytest.approx(0.8, rel=0.02)
    parts, _ = w.curve_parts()
    t, y = parts["all"]
    assert len(t) < 20000 and np.isfinite(y).sum() == 2 * H                     # model jen v obou úsecích, po 1 s
    assert {k: len(v) for k, v in w.model_curves().items() if k in ("all", "full_all")} == dict(all=len(w.t), full_all=len(w.t))


def test_validation_on_another_range(frames):
    w = _ws(frames["two"])
    _ident(w)
    o = w.validate((float(B), float(B + H - 1)), "pred", 1)
    assert len(o["t"]) == H and o["verdict"] == "ok" and o["fit_pv"] > 95


def test_job_copy_carries_only_needed_parts_and_gives_the_same_result(frames):
    import pickle
    w = _ws(frames["dv"], ["DV"])
    w.set(win_mode="inputs")
    w.set_wins("MV", [[A, A + H - 1]])
    w.set_wins("DV", [[B, B + H - 1]])
    w.diag_kpis(0.0, 5000.0)                                                     # úsek diagnostiky úloha nepotřebuje
    c = pickle.loads(pickle.dumps(w.lean()))
    assert c.sig is None and len(c._parts) == 2 and all(len(g.t) <= dataset.MAX_PART + 1 for g in c._parts.values())
    assert not c.identify() and not w.identify()
    assert c.fit["res"]["P1D"]["p"] == w.fit["res"]["P1D"]["p"] and c.fit["res"]["P1D"]["pdl"] == w.fit["res"]["P1D"]["pdl"]


def test_manual_period_is_respected(frames):
    w = _ws(frames["long"])
    w.ts_user = 5.0
    w.update_grid()
    w.rng = (float(A), float(A + H - 1))
    assert w.id_step == 5.0 and w.seg.Ts == 5.0 and w.n_src == pytest.approx(N / 5, abs=2)


def test_diagnostics_and_overview_do_not_depend_on_file_length(frames):
    s, w = _ws(frames["short"]), _ws(frames["long"])
    ks, kl = s.diag_kpis(A, A + H - 1), w.diag_kpis(A, A + H - 1)
    for k in ("std_e", "iae_h", "travel_h", "harris"):
        assert kl[k] == pytest.approx(ks[k], rel=1e-6)
    d = audit.LoopDef(name="a", pv="PV", mv="MV", sp="SP")
    rs, rl = (audit.analyse_loop(x.sig, d, None, (A, A + H - 1)) for x in (s, w))
    assert rl["Ts"] == 1.0 and rl["kpis"]["rev_h"] == pytest.approx(rs["kpis"]["rev_h"])
    assert rl["kpis"]["std_e"] == pytest.approx(rs["kpis"]["std_e"])


def test_api_reports_steps_and_chart_uses_data_step(frames):
    from fastapi.testclient import TestClient

    from pidtools.api import create_app
    from pidtools.app import signalpack

    with TestClient(create_app(max_jobs=1)) as c:
        wid = c.post("/api/v1/workspaces").json()["id"]
        W = f"/api/v1/workspaces/{wid}"
        csv = frames["long"].to_csv(index=False, float_format="%.3f").encode()
        i = c.post(W + "/data/file", params={"name": "a.csv"}, content=csv,
                   headers={"Content-Type": "application/octet-stream"}).json()
        assert i["n"] <= 30001 and i["n_src"] == N and i["Ts"] == pytest.approx(8.64, abs=0.01)
        assert i["Ts_src"] == 1.0
        c.put(W + "/columns", json=dict(pv="PV", mv="MV", sp="SP", dists=[]))
        c.put(W + "/range", json=dict(a=0, b=N - 1))
        assert c.get(W).json()["Ts_id"] == pytest.approx((N - 1) / (dataset.MAX_PART - 1))
        c.put(W + "/range", json=dict(a=A, b=A + H - 1))
        assert c.get(W).json()["Ts_id"] == 1.0
        # přiblížený graf modelu: skok MV v čase A + 900 s je vidět s přesností na 1 s
        t, v = signalpack.unframe(c.post(W + "/signals/lod/window", json=dict(
            items=[dict(id="mv", src="grid", name="mv")], t0=0, a=A + 880, b=A + 920, buckets=800)).content)[1]["mv"]
        k = int(np.argmax(np.abs(np.diff(v))))
        assert (t[k], t[k + 1]) == (A + 899, A + 900) and np.diff(t).max() == 1.0
        assert c.patch(W + "/settings", json={"chosen": ["P1D"]}).status_code == 200
        job, t0 = c.post(W + "/identify").json(), time.time()
        while (state := c.get(f"/api/v1/jobs/{job['id']}").json()["state"]) not in ("done", "error") and time.time() - t0 < 120:
            time.sleep(0.2)
        assert state == "done"
        sig = {s["id"]: s for s in c.get(W + "/signals/lod/info", params={"src": "curves"}).json()["sigs"]}
        assert sig["model"]["n"] == H and sig["model"]["dt"] == 1.0 and sig["residual"]["n"] == H
