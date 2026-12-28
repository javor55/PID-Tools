"""
Rychlejší identifikace (TICKET-035): paměť mezivýsledků simulace dává bit po bitu stejný výsledek, modely se počítají
souběžně ve více procesech se stejným výsledkem jako po sobě, úloha se dá zrušit celá a respektuje počet procesů.
"""
import time

import numpy as np
import pytest

from pidtools import core
from pidtools.api import deploy
from pidtools.app import tasks
from pidtools.app.jobs import JobManager
from pidtools.app.workspace import Workspace
from pidtools.core.models import SimMemo, model_dev
from tests import _jobs_fns as f

PARTS = ["a", "b", "c", "d", "e"]


@pytest.fixture
def jm():
    made = []

    def make(**kw):
        made.append(JobManager(poll_s=0.02, **kw))
        return made[-1]
    yield make
    for m in made:
        m.shutdown()


# ---- paměť mezivýsledků
@pytest.mark.parametrize("code,p", [("P0D", [1.2, 7.3]), ("P1D", [1.2, 40.0, 7.3]), ("P2D", [1.2, 40.0, 9.0, 7.3]),
                                    ("I0D", [0.02, 7.3]), ("I1D", [0.02, 15.0, 7.3])])
def test_memo_is_bit_identical(code, p):
    rng = np.random.default_rng(1)
    t = np.arange(600) * 2.0
    du, d1, d2 = (np.cumsum(rng.normal(0, 1, 600)) for _ in range(3))
    pdl = [[0.8, 90.0, 25.0, 1, 0.0], [0.1, 20.0, 5.0, 2, 8.0]]
    memo = SimMemo(600, cells=600 * 5)                                            # malá paměť: položky se střídají
    for k in range(40):
        q = [v * (1 + 0.01 * (k % len(p) == i)) for i, v in enumerate(p)]
        z = [list(pdl[0]), [pdl[1][0], pdl[1][1] + k % 3, *pdl[1][2:]]]
        a, b = (model_dev(code, q, z, t, du, [d1, d2], 2.0, m) for m in (None, memo))
        assert np.array_equal(a, b)
    assert len(memo._d) <= memo.cap == 5


def test_simulation_matches_definition():
    """Přepsaná simulace dá přesně totéž co přímý zápis přenosů."""
    from pidtools.core.util import lag
    t, du, h = np.arange(300) * 1.5, np.r_[np.zeros(20), np.ones(280)] * 3.0, 1.5
    ud = np.interp(t - 7.0, t, du, left=0.0)
    want = {"P0D": 1.3 * ud, "P1D": 1.3 * lag(ud, 40.0, h), "P2D": 1.3 * lag(lag(ud, 40.0, h), 9.0, h),
            "I0D": 1.3 * np.cumsum(ud) * h, "I1D": 1.3 * np.cumsum(lag(ud, 40.0, h)) * h}
    par = {"P0D": [], "P1D": [40.0], "P2D": [40.0, 9.0], "I0D": [], "I1D": [40.0]}
    for c, y in want.items():
        assert np.array_equal(core.simulate(c, [1.3, *par[c], 7.0], t, du, h), y)
    with pytest.raises(ValueError):
        core.simulate("X", [1.0, 0.0], t, du, h)


# ---- úloha z částí
def test_parts_run_in_parallel_and_keep_order(jm):
    m = jm(max_parallel=1, max_procs=3)
    jid = m.submit(f.part, 0.6, parts=PARTS, finish=lambda r: r, on_part=lambda c, r: dict(name=c, value=1.0))
    texts = set()
    while (st := m.status(jid))["state"] not in ("done", "error"):
        texts.add(st["text"])
        time.sleep(0.02)
    r = m.result(jid)
    assert [x["name"] for x in r] == PARTS
    assert len({x["pid"] for x in r}) == 3                                        # nejvýš max_procs procesů
    assert max(sum(y["a"] <= x["a"] < y["b"] for y in r) for x in r) == 3         # opravdu souběžně
    assert st["progress"] == 1.0 and sorted(x["name"] for x in st["parts"]) == PARTS
    assert any(t.count(",") == 2 for t in texts)                                  # stav jmenuje všechny právě počítané


def test_one_process_on_one_core(jm):
    m = jm(max_parallel=1)
    r = m.result(m.submit(f.part, 0.02, parts=PARTS, finish=lambda r: r), timeout=30)
    assert len({x["pid"] for x in r}) == 1


def test_second_job_starts_at_once_and_gets_free_processes(jm):
    m = jm(max_parallel=2, max_procs=3)
    a = m.submit(f.part, 1.5, parts=PARTS, finish=lambda r: r)
    time.sleep(1.0)
    b = m.submit(f.part, 0.5, parts=["x", "y", "z"], finish=lambda r: r)
    time.sleep(0.2)
    assert m.status(b)["state"] == "running"
    ra, rb = m.result(a, timeout=30), m.result(b, timeout=30)
    assert len(ra) == 5 and len(rb) == 3 and min(x["a"] for x in rb) < max(x["b"] for x in ra)


def test_cancel_ends_all_processes(jm):
    m = jm(max_parallel=1, max_procs=3)
    jid = m.submit(f.part, 60, parts=PARTS)
    time.sleep(1.5)
    procs = [w.proc for w in m._jobs[jid].procs.values()]
    assert len(procs) == 3 and all(p.is_alive() for p in procs)
    t0 = time.time()
    assert m.cancel(jid) and time.time() - t0 < 1.0
    assert not any(p.is_alive() for p in procs)


@pytest.mark.parametrize("bad,text", [("chyba", "vadná část"), ("pád", "process exited (3)")])
def test_failed_part_ends_the_job(jm, bad, text):
    m = jm(max_parallel=1, max_procs=3)
    jid = m.submit(f.part, 0.3, parts=["a", bad, "c", "d", "e", "g"])
    t0 = time.time()
    while m.status(jid)["state"] == "running" or m.status(jid)["state"] == "queued":
        assert time.time() - t0 < 20
        time.sleep(0.02)
    assert m.status(jid)["state"] == "error" and text in m.status(jid)["error"]
    time.sleep(0.2)
    assert not any(w.proc.is_alive() for w in m._jobs[jid].procs.values())


def test_no_parts_and_refused_process_do_not_stop_the_manager(jm, monkeypatch):
    m = jm(max_parallel=1, max_procs=4)
    assert m.result(m.submit(f.part, 1, parts=[], finish=lambda r: ["prázdno", r]), timeout=10) == ["prázdno", []]
    real, n = m._ctx.Process, []

    def process(*a, **kw):                                                        # systém dovolí jen jeden proces úlohy
        n.append(1)
        if len(n) > 1:
            raise OSError("Resource temporarily unavailable")
        return real(*a, **kw)
    monkeypatch.setattr(m._ctx, "Process", process)
    r = m.result(m.submit(f.part, 0.1, parts=PARTS), timeout=30)
    assert [x["name"] for x in r] == PARTS and len({x["pid"] for x in r}) == 1 and len(n) > 1


def test_unpicklable_input_fails_only_its_job(jm):
    m = jm(max_parallel=1)
    jid = m.submit(f.slow, lambda: 0)
    while m.status(jid)["state"] not in ("done", "error"):
        time.sleep(0.02)
    assert m.status(jid)["state"] == "error"
    assert m.result(m.submit(f.slow, 2, 0.01), timeout=20) == 4                   # správce běží dál


def test_process_limit_from_environment():
    env = {"PIDTOOLS_AUTH": "public", "PIDTOOLS_MAX_JOBS": "2"}
    for extra, want in (({}, max(2, deploy.cpu_limit())), ({"PIDTOOLS_JOB_PROCS": "1"}, 1)):
        m = deploy.make_jobs(deploy.DeployConfig.from_env({**env, **extra}), 2)
        assert m.max_parallel == 2 and m.max_procs == want
        m.shutdown()


# ---- identifikace
@pytest.mark.parametrize("mode", ["common", "inputs"])
def test_parallel_identification_equals_serial(jm, mode):
    ws = Workspace()
    ws.load_demo()
    ws.set(chosen=["P0D", "P1D", "I0D"], win_mode=mode)
    lean, order = ws.lean(), tasks.identify_parts(ws)
    assert order == ["P1D", "P0D", "I0D"]                                         # nejdelší výpočet první
    m = jm(max_parallel=1, max_procs=3)
    out = m.result(m.submit(tasks.identify_one, lean, parts=order, finish=lambda r: tasks.identify_join(lean, order, r)),
                   timeout=120)
    assert not ws.identify() and out["result"] == []
    assert list(out["state"]["fit"]["res"]) == ["P0D", "P1D", "I0D"]              # pořadí výběru
    assert repr(out["state"]["fit"]["res"]) == repr(ws.fit["res"]) and out["state"]["fit"]["key"] == ws.fit["key"]
    assert out["settings"]["mcode"] == ws.get("mcode")


def test_identify_without_chosen_models_does_not_block_other_jobs():
    from fastapi.testclient import TestClient

    from pidtools.api import create_app
    with TestClient(create_app(max_jobs=1)) as c:
        W = "/api/v1/workspaces/" + c.post("/api/v1/workspaces").json()["id"]
        c.post(W + "/data/demo")
        for chosen, n in ([], 0), (["P0D"], 1):
            c.patch(W + "/settings", json={"chosen": chosen})
            r = c.post(W + "/identify")
            assert r.status_code < 500
            j, t0 = r.json(), time.time()
            while r.status_code == 200 and j["state"] in ("queued", "running") and time.time() - t0 < 30:
                time.sleep(0.05)
                j = c.get(f"/api/v1/jobs/{j['id']}").json()
            assert len(c.get(W + "/model").json()["results"]) == n


def test_api_reports_finished_models():
    from fastapi.testclient import TestClient

    from pidtools.api import create_app
    with TestClient(create_app(max_jobs=1)) as c:
        W = "/api/v1/workspaces/" + c.post("/api/v1/workspaces").json()["id"]
        c.post(W + "/data/demo")
        c.patch(W + "/settings", json={"chosen": ["P0D", "P1D"]})
        j, t0 = c.post(W + "/identify").json(), time.time()
        while j["state"] in ("queued", "running") and time.time() - t0 < 60:
            time.sleep(0.05)
            j = c.get(f"/api/v1/jobs/{j['id']}").json()
        assert j["state"] == "done"
        fits = {r["code"]: r["fit"] for r in c.get(W + "/model").json()["results"]}
        assert {p["name"]: p["value"] for p in j["parts"]} == pytest.approx(fits)


def test_job_process_does_not_load_the_web_server():
    """Import úloh v novém procesu nenačte FastAPI (kratší start každého procesu)."""
    import subprocess
    import sys
    code = "import sys, pidtools.app.tasks, pidtools.app.workspace; sys.exit('fastapi' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_scenario_suggestion_as_job_equals_direct_one():
    from fastapi.testclient import TestClient

    from pidtools.api import create_app
    with TestClient(create_app(max_jobs=1)) as c:
        W = "/api/v1/workspaces/" + c.post("/api/v1/workspaces").json()["id"]

        def wait(j):
            t0 = time.time()
            while j["state"] in ("queued", "running") and time.time() - t0 < 90:
                time.sleep(0.05)
                j = c.get(f"/api/v1/jobs/{j['id']}").json()
            return j
        assert c.post(W + "/tuning/suggest/job", json={"method": "OPT"}).status_code == 409           # bez dat
        c.post(W + "/data/demo")
        c.patch(W + "/settings", json={"chosen": ["P1D"], "opt_target": "scen", "ctype": "PI"})
        assert wait(c.post(W + "/identify").json())["state"] == "done"
        assert c.post(W + "/tuning/suggest/job", json={"method": "NOPE"}).status_code == 422
        j = wait(c.post(W + "/tuning/suggest/job", json={"method": "OPT"}).json())
        assert j["state"] == "done", j
        got = c.get(f"/api/v1/jobs/{j['id']}/result").json()
        assert got == c.post(W + "/tuning/suggest", json={"method": "OPT"}).json() and got["Kc"] != 0
