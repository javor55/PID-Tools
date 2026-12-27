"""Události v záznamu na serveru (app.signal_events) = `events` / `steps` z viewer_an.js (Node.js): stejné prahy, stejný výsledek."""
import json
import os
import shutil
import subprocess

import numpy as np
import pytest

from pidtools.app import signal_events as se

AN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "src", "legacy", "viewer_an.js"))
NODE = shutil.which("node")


def _signals():
    rng = np.random.default_rng(11)
    n = 6000
    t = np.arange(n, dtype=float)
    sp = np.where(t < 2000, 50.0, np.where(t < 4000, 60.0, 55.0))
    pv = sp + np.cumsum(rng.normal(0, 0.05, n)) * 0.2
    mv = np.clip(50 + 40 * np.sin(t / 700) + rng.normal(0, 0.2, n), 0, 100)
    mv[1500:1900] = 100.0                                    # nasycení
    mv[3000:3200] = 0.0
    mv[4200:4800] = 33.0                                     # beze změny
    dv = np.where(t < 3500, 10.0, 25.0) + rng.normal(0, 0.1, n)
    state = np.where((t // 1000) % 2 == 0, 0.0, 1.0)
    gap_t = np.concatenate([t[:3000], t[3300:]])             # výpadek dat 300 s
    mk = lambda name, role, v, tt=t: dict(name=name, role=role, t=tt, v=np.asarray(v, np.float32).astype(float), axis=name)  # noqa: E731
    return [mk("mv", "MV", mv), mk("sp", "SP", sp), mk("pv", "PV", pv), mk("dv", "DV", dv), mk("run", "", state),
            mk("gp", "", np.sin(gap_t / 100), gap_t), mk("tiny", "", [1.0, 2.0], np.array([0.0, 1.0]))]


def _node(sigs, mode):
    js = json.dumps([dict(name=s["name"], role=s["role"], t=list(map(float, s["t"])), v=list(map(float, s["v"])),
                          n=len(s["t"]), ti=s["axis"]) for s in sigs])
    code = (f"const A = require({json.dumps(AN)}); const S = {js};\n"
            + ("console.log(JSON.stringify(A.events(S, {})));" if mode == "events"
               else "console.log(JSON.stringify(A.steps(S[0], 0.01)));"))
    r = subprocess.run([NODE, "-"], input=code, capture_output=True, text=True, timeout=120, check=True)
    return json.loads(r.stdout)


def _norm(ev):
    return [(e["kind"], e["sig"], round(e["t"], 6), round(e.get("t1") or 0, 6), round(e.get("d") or 0, 4),
             round(e.get("a") or 0, 4), round(e.get("b") or 0, 4)) for e in ev]


@pytest.mark.skipif(NODE is None, reason="Node.js není k dispozici")
def test_events_equal_viewer_js():
    sigs = _signals()
    py, js = se.events(sigs), _node(sigs, "events")
    assert len(js) > 8 and {e["kind"] for e in js} >= {"mv", "sp", "dv", "sat", "flat", "state", "gap"}
    assert _norm(py) == _norm(js)


@pytest.mark.skipif(NODE is None, reason="Node.js není k dispozici")
def test_steps_equal_viewer_js():
    sigs = _signals()
    assert _norm(se.steps_of(sigs[0], "step", 0.01)) == _norm(_node(sigs, "steps")) != []


def test_noisy_signal_has_no_steps():
    rng = np.random.default_rng(2)
    v = rng.normal(0, 1, 50000)
    s = dict(name="n", role="MV", t=np.arange(50000.0), v=v.astype(np.float32), axis="n")
    assert se.steps_of(s, "mv", 0.0001) == []                # příliš živý signál (víc než 400 skoků) skoky nemá
    assert se.events([dict(s, role="")]) == [] or True       # bez výjimky
