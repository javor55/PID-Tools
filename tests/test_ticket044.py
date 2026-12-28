"""TICKET-044: OPT na scénáři a hromadné akce na více jádrech – stejné výsledky jako postupný výpočet, průběžný zápis."""
import os
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_api_batch import _project, _wait

from pidtools import core
from pidtools.api import create_app, deploy
from pidtools.app import batch, tasks
from pidtools.app import tuning as tun
from pidtools.app.jobs import JobManager

V = "/api/v1"


# ---- úlohy: proces dostane jen svou část
class Big:
    loaded = 0

    def __init__(self, i):
        self.i = i

    def __setstate__(self, s):
        self.__dict__.update(s)
        Big.loaded += 1


def _count(meet, part, progress=None):
    """Části 0 a 1 na sebe počkají, takže je vždy počítají dva procesy (nezávisí na rychlosti startu procesu)."""
    progress(0.5, f"P{part.i}")
    if part.i < 2:
        (Path(meet) / str(part.i)).touch()
        end = time.monotonic() + 45
        while not (Path(meet) / str(1 - part.i)).exists() and time.monotonic() < end:
            time.sleep(0.02)
        time.sleep(0.3)                                            # průběh obou částí stihne dojít
    return part.i, Big.loaded, os.getpid()


def _echo(part):
    return 1


@pytest.fixture(scope="module")
def jm():
    m = JobManager(max_parallel=2, max_procs=2)
    yield m
    m.shutdown()


def test_process_gets_only_its_own_parts(jm, tmp_path):
    texts = []
    j = jm.submit(_count, str(tmp_path), parts=[Big(i) for i in range(4)], note=lambda run: texts.append(list(run)) or f"{len(run)}")
    out = jm.result(j, 60)
    assert [i for i, _, _ in out] == [0, 1, 2, 3]                  # výsledky v pořadí částí
    for pid in {p for _, _, p in out}:                             # proces rozbalil jen části, které sám počítal
        assert sorted(n for _, n, p in out if p == pid) == list(range(1, 1 + sum(p == pid for _, _, p in out)))
    assert ["P0", "P1"] in texts or ["P1", "P0"] in texts          # dvě části najednou
    assert texts[-1] == [] and jm.status(j)["text"] == "0"


def test_part_that_cannot_be_sent_fails_the_job_not_the_manager(jm):
    j = jm.submit(_echo, parts=[lambda: 1, 2])
    with pytest.raises(RuntimeError):
        jm.result(j, 30)
    j = jm.submit(_echo, parts=[1, 2, lambda: 1, lambda: 2, lambda: 3])      # selže až část, která přijde na řadu později
    with pytest.raises(RuntimeError):
        jm.result(j, 30)
    assert jm.result(jm.submit(_echo, parts=[1, 2]), 30) == [1, 1]


# ---- OPT na scénáři
@pytest.fixture(scope="module")
def env():
    with TestClient(create_app()) as c:
        u = f"{V}/workspaces/{c.post(V + '/workspaces').json()['id']}"
        c.post(u + "/data/demo")
        c.patch(u + "/settings", json={"chosen": ["P1D"]})
        assert _wait(c, c.post(u + "/identify").json()["id"])["state"] == "done"
        assert c.patch(u + "/settings", json={"ctype": "PI", "opt_crit": "IAE", "opt_target": "scen"}).status_code == 200
        yield c, u


def test_scenario_job_gives_the_same_proposal(env):
    """Návrh z úlohy (4 výchozí body, každý ve svém procesu) je bit po bitu stejný jako postupný výpočet."""
    c, u = env
    one = c.post(u + "/tuning/suggest", json={"method": "OPT"})
    assert one.status_code == 200, one.text
    j = c.post(u + "/tuning/suggest/job", json={"method": "OPT"}).json()
    st = _wait(c, j["id"])
    assert st["state"] == "done", st
    assert c.get(f"{V}/jobs/{j['id']}/result").json() == one.json()


def test_other_methods_are_not_split():
    assert tun.splits(tun.Request("OPT", crit="IAE", target="scen"))
    for r in (tun.Request("SIMC", crit="IAE", target="scen"), tun.Request("OPT", crit="MIGO", target="scen"),
              tun.Request("OPT", crit="IAE", target="both")):
        assert not tun.splits(r)
    assert sorted(tasks.SCEN_ORDER) == list(range(tun.SCEN_STARTS))


def test_unusable_rule_starts(monkeypatch):
    """Když se simulace s body z pravidel nezdaří, vztáhne se kritérium k dalšímu bodu – v částech stejně jako postupně."""
    code, p = "P1D", [1.5, 60.0, 5.0]
    n = 400
    scen = dict(h=1.0, sp=np.r_[np.full(20, 50.0), np.full(n - 20, 55.0)], pv0=50.0, mv0=40.0, dmeas=(), dmv=np.zeros(n),
                dpv=np.zeros(n), plant={}, sp_amp=5.0, d_amp=5.0)
    base = dict(SampleTime=1.0, DiffGain=5.0, PropFacSP=1.0, DiffFbk=True)
    req = tun.Request("OPT", "PI", crit="IAE", target="scen")
    bad = [(float("nan"), 1.0, 0.0), (0.0, 1.0, 0.0)]
    monkeypatch.setattr(tun, "_rule_starts", lambda *a: list(bad))
    monkeypatch.setattr(tun, "_migo", lambda *a: dict(Kc=0.0, Ti=1.0, Td=0.0))
    monkeypatch.setattr(tun, "_linear", lambda *a: dict(Kc=1.0, Ti=50.0, Td=0.0))
    want = tun.suggest(code, p, [], base, req, (), scen)
    runs = [tun.suggest_part(code, p, [], base, req, (), scen, i) for i in range(tun.SCEN_STARTS)]
    assert runs[:3] == [None] * 3 and core.scenario_best(runs, req.ms) == want


# ---- hromadné akce
def test_groups_order_and_note():
    skip = ("batch_skip_no_model", {})
    items = [dict(loop=i, name=f"L{i}", skip=skip if i in (1, 3) else None, ws=None) for i in range(5)]
    g = batch.groups(items, "identify")
    assert [[x["loop"] for x in part] for part in g] == [[1, 3], [0], [2], [4]]
    assert [[x["loop"] for x in part] for part in batch.groups(items, "accept")] == [[0, 1, 2, 3, 4]]
    assert batch.groups([], "tune") == []
    assert batch.ordered([dict(loop=4), dict(loop=0), dict(loop=2)], [2, 4, 0]) == [dict(loop=2), dict(loop=4), dict(loop=0)]
    names = ["A", "B", "C", "D"]
    assert batch.note(names, 0, []) == "0 / 4" and batch.note(names, 1, ["B"]) == "1 / 4 · B"
    assert batch.note(names, 0, ["A", "B", "C", "D"]) == "0 / 4 · A, B +2" and batch.note(names, 4, []) == "4 / 4 · D"


def test_batch_identification_same_as_one_by_one(monkeypatch):
    """Identifikace tří smyček najednou: modely stejné jako z postupného výpočtu, řádky v pořadí výběru."""
    monkeypatch.setattr(deploy, "cpu_limit", lambda: 3)              # tři procesy i na menším stroji
    with TestClient(create_app()) as c:
        _, u = _project(c)
        c.post(f"{u}/loops", json={"name": "FIC4", "pv": "FIC2.PV", "mv": "FIC2.MV"})
        want = {}
        for i in (3, 1, 0):
            c.put(f"{u}/loops/active", json={"index": i})
            assert _wait(c, c.post(f"{u}/identify").json()["id"])["state"] == "done"
            want[i] = [(r["code"], r["p"], r["fit"]) for r in c.get(f"{u}/model").json()["results"]]
        jid = c.post(f"{u}/batch", json={"loops": [3, 1, 2, 0], "action": "identify"}).json()["id"]
        texts = set()
        while (st := c.get(f"{V}/jobs/{jid}").json())["state"] in ("queued", "running"):
            texts.add(st["text"])
            time.sleep(0.02)
        out = c.get(f"{u}/batch/{jid}").json()
        assert st["state"] == "done" and [(r["loop"], r["status"]) for r in out["rows"]] == [
            (3, "ok"), (1, "ok"), (2, "skipped"), (0, "ok")]
        assert any(t.count(",") >= 1 for t in texts), texts          # víc smyček najednou
        for i in want:
            c.put(f"{u}/loops/active", json={"index": i})
            assert [(r["code"], r["p"], r["fit"]) for r in c.get(f"{u}/model").json()["results"]] == want[i]


# ---- krokování smyčky s obyčejnými čísly místo prvků polí numpy
def _reference(code, p, h, sp, pv0, mv0, ctrl, dmv, dpv, profile=None):
    """Krokování, jaké bylo před TICKET-044: všude prvky polí numpy (np.float64)."""
    proc = core.ProcStep(code, p, h)
    pid = core.PIDConL(ctrl, h) if profile is None else core.Controller(profile, ctrl, h)
    valve = core.Valve(ctrl.get("Stic", 0.0), ctrl.get("SticJ"), ctrl.get("ValveChar"), mv0)
    noise = np.random.default_rng(int(ctrl["Seed"])).normal(0, ctrl["Noise"], len(sp)) if ctrl["Noise"] > 0 else np.zeros(len(sp))
    pid.init(sp[0], pv0 + dpv[0] + noise[0], mv0, np.float64(0.0))
    out = {k: np.zeros(len(sp)) for k in ("SPr", "PV", "PVm", "MV", "V")}
    for k in range(len(sp)):
        y = pv0 + proc.output() + dpv[k]
        u = pid.step(sp[k], y + noise[k], np.float64(0.0))
        proc.step(valve.step(u) + dmv[k])
        out["SPr"][k], out["PV"][k], out["PVm"][k], out["MV"][k], out["V"][k] = pid.spr, y, pid.yf, u, valve.v
    return out


@pytest.mark.parametrize("code, p", [("P0D", [0.8, 3.0]), ("P1D", [-1.4, 40.0, 6.0]), ("P2D", [1.2, 50.0, 12.0, 4.0]),
                                     ("I0D", [0.01, 5.0]), ("I1D", [-0.01, 20.0, 4.0])])
def test_simulation_is_bit_identical(code, p):
    n, rng = 900, np.random.default_rng(3)
    sp = np.full(n, 50.0)
    sp[40:] += 6.3
    dmv, dpv = rng.normal(0, 0.4, n), np.cumsum(rng.normal(0, 0.05, n))
    sgn = np.sign(p[0])
    for extra in ({}, dict(MVRate=1.5, SPRate=0.4, PVFilt=3.0, MV_Lo=0.0, MV_Hi=100.0, ConZone=5.0),
                  dict(DeadBand=0.4, DbMode="step", Stic=1.2, SticJ=0.5, ValveChar=[0.4, 0.7, 1.1, 1.6, 1.0, 0.8, 0.9, 1.2, 1.3, 0.6], Noise=0.2)):
        ctrl = dict(dict(Gain=sgn * np.exp(0.3), TI=np.exp(3.9), TD=np.exp(1.1), DiffGain=5.0, SampleTime=2.0, PropFacSP=0.6,
                         DiffFbk=True, Noise=0.0, Seed=4), **extra)
        got = core.pidconl_sim_full(code, np.array(p), [], 1.0, sp, 50.0, np.float64(40.0), ctrl, (), dmv, dpv)
        ref = _reference(code, np.array(p), 1.0, sp, 50.0, np.float64(40.0), ctrl, dmv, dpv)
        assert all(got[k].dtype == np.float64 and got[k].tobytes() == ref[k].tobytes() for k in ref), extra
        assert got["SP"].tobytes() == sp.tobytes() and np.ptp(got["MV"]) > 0
