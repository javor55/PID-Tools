"""
TICKET-032: zpoždění z ideálních dat bez chyby jednoho vzorku. Vzor je přesné řešení stavového popisu maticovou exponenciálou
(nezávislé na kódu aplikace): vstup u_k platí od t_k do t_k+1 (ZOH), PV se čte v t_k. Stejně počítá fit, simulace smyčky,
gain scheduling i odezvy v optimalizaci; živou simulaci v JS hlídá test_live_js.py.
"""
import numpy as np
import pytest
from scipy.linalg import expm

from pidtools import core
from pidtools.app import closedloop
from pidtools.core.tuning import _proc_poly
from pidtools.core.util import lfilter

H = 10.0
PROCS = {"P0D": [1.5], "P1D": [1.5, 120.0], "P2D": [1.5, 120.0, 45.0], "I0D": [0.01], "I1D": [0.01, 60.0]}
DELAYS = [0.0, 1.0, 2.0, 2.4]            # ve vzorcích


def exact(code, p, u, h, m=20):
    """Přesná odezva procesu z klidu; zpoždění musí být násobek h / m."""
    Ts, integ, n, dt = p[1:-1], code[0] == "I", len(u), h / m
    d = int(round(p[-1] / dt))
    fine = np.r_[np.zeros(d), np.repeat(u, m)][:n * m]
    N = len(Ts) + integ
    if not N:
        return p[0] * fine[::m]
    A, B = np.zeros((N, N)), np.zeros(N)
    for i, T in enumerate(Ts):
        A[i, i], (A if i else B)[(i, i - 1) if i else 0] = -1 / T, 1 / T
    if integ:
        (A if Ts else B)[(N - 1, N - 2) if Ts else 0] = 1.0
    M = expm(np.block([[A, B[:, None]], [np.zeros((1, N + 1))]]) * dt)
    x, y = np.zeros(N), np.empty(n)
    for k in range(n * m):
        if k % m == 0:
            y[k // m] = x[-1]
        x = M[:N, :N] @ x + M[:N, -1] * fine[k]
    return p[0] * y


def _moves(code, n=360, seed=3):
    rng, u = np.random.default_rng(seed), np.zeros(n)
    for i, a in enumerate(range(15, n, 40)):
        u[a:] = rng.uniform(3, 8) * (1 if code[0] == "P" and rng.random() < 0.5 else (-1) ** i)
    return u


CASES = [(c, th) for c in PROCS for th in DELAYS if not (c == "P0D" and th % 1)]


@pytest.mark.parametrize("code,th", [(c, th) for c in PROCS for th in DELAYS])
def test_all_simulations_are_exact(code, th):
    p, u = [*PROCS[code], th * H], _moves(code)
    t, y = np.arange(len(u)) * H, exact(code, [*PROCS[code], th * H], u, H)
    if code == "P0D" and th % 1:                       # vzorky zlomek kroku nerozliší: mezi sousedními se interpoluje
        y = 0.6 * exact(code, [1.5, 2 * H], u, H) + 0.4 * exact(code, [1.5, 3 * H], u, H)
    assert np.allclose(core.simulate(code, p, t, u, H), y, atol=1e-9)
    if code == "P0D" and th < 1:
        return                                         # smyčka potřebuje aspoň krok zpoždění
    proc, out = core.ProcStep(code, p, H), []
    for x in u:
        out.append(proc.output())
        proc.step(x)
    assert np.allclose(out, y, atol=1e-9)
    B, A = _proc_poly(code, p, H)
    assert np.allclose(lfilter(B, A, u), y, atol=1e-7)
    if code[0] == "P":
        plant = core.SchedPlant(code, [dict(x=0.0, u=0.0, p=p)], H, len(u) + 1)
        plant.init(0.0)
        assert np.allclose([plant.y] + [plant.step(x) for x in u[:-1]], y, atol=1e-6)


@pytest.mark.parametrize("Ts", [[20.0, 20.0], [20.0, 20.0 + 1e-7], [30.0, 1e-3], [9.0, 80.0]])
def test_second_order_is_stable_for_equal_and_tiny_constants(Ts):
    p, u = [1.0, *Ts, 13.0], _moves("P2D")
    want = exact("P2D", p, u, H, 200 if min(Ts) > 1 else 10)
    assert np.allclose(core.simulate("P2D", p, np.arange(len(u)) * H, u, H), want, atol=1e-6 if min(Ts) > 1 else 0.02)


@pytest.mark.parametrize("code,th", CASES)
def test_identified_delay_is_exact(code, th):
    p, u = [*PROCS[code], th * H], _moves(code)
    r = core.fit_model(code, np.arange(len(u)) * H, 50 + exact(code, p, u, H), 50 + u, H)
    assert abs(r["p"][-1] / H - th) < 0.1 and r["fit"] > 99.9          # dřív o 1 (P2D a I1D o 1,5) vzorku víc
    assert r["p"][:-1] == pytest.approx(p[:-1], rel=0.01)


@pytest.mark.parametrize("code,th", [c for c in CASES if c[1] >= 2])
def test_open_and_closed_loop_identification_agree(code, th):
    """Smyčka v AUTO: proces přesně, regulátor po vzorcích; otevřený i uzavřený fit týchž dat dá stejné zpoždění."""
    p, n = [*PROCS[code], th * H], 360
    ctrl = dict(Gain=0.15 if code == "P0D" else 0.35 if code[0] == "P" else 0.6, TI=150.0 if code[0] == "P" else 900.0, TD=0.0,
                DiffGain=5.0, SampleTime=H, MV_Lo=0.0, MV_Hi=100.0, PropFacSP=1.0, DiffFbk=True)
    sp = np.full(n, 50.0)
    for i, v in ((10, 55), (100, 48), (190, 53), (280, 50)):
        sp[i:] = v
    g = np.diff(np.r_[0.0, exact(code, p, np.ones(n), H)])              # odezva na jednotkový pulz délky H
    pid, u, y = core.PIDConL(ctrl, H), np.zeros(n), np.zeros(n)
    pid.init(50.0, 50.0, 50.0)
    for k in range(n):
        y[k] = 50 + np.dot(u[:k + 1][::-1], g[:k + 1])
        u[k] = pid.step(sp[k], y[k]) - 50
    t = np.arange(n) * H
    r = core.fit_model(code, t, y, 50 + u, H)
    q = closedloop.identify(code, r["p"], [], t, sp, y, 50 + u, [], H, ctrl)
    assert abs(r["p"][-1] / H - th) < 0.1 and abs(q["p"][-1] - r["p"][-1]) / H < 0.2      # dřív rozdíl až 3,5 vzorku
    assert q["fit_pv"] > 99.5 and q["fit_mv"] > 99.5
