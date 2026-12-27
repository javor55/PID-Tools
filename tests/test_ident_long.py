"""
Dlouhé záznamy: konečné parametry modelu ze všech vzorků, ne ze zředěných dat (TICKET-026). Zapnuté je od 17 500 vzorků
(`REFINE_K`); kratší záznamy čekají na schválení změny zlatých případů, výpočet je tu ověřený i pro ně (`refine_all`).
"""
import numpy as np
import pytest

from pidtools import core
from pidtools.app import model as mdl
from pidtools.app.model import IdSettings, decimation, identify, identify_all

H = 1.0


def record(code, p, n, pds=(), seed=3, noise=0.1, moves=12):
    """Záznam s náhodně rozloženými skoky MV (a poruch); proces přesně podle modelu, na PV šum."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) * H
    u = np.full(n, 50.0)
    for a in np.sort(rng.integers(int(0.02 * n), int(0.95 * n), moves)):
        u[a:] = np.clip(u[a - 1] + rng.choice([-6, 6, -4, 4]), 30, 70)
    y, dists = 50 + core.simulate(code, p, t, u - 50, H), []
    for pd in pds:
        d = np.full(n, 20.0)
        for a in np.sort(rng.integers(int(0.02 * n), int(0.95 * n), 9)):
            d[a:] = 20 + rng.choice([-5, 5, 0, 3])
        y = y + core.simulate_dist(False, pd, t, d - 20, H)
        dists.append(d)
    return t, y + rng.normal(0, noise, n), u, dists


@pytest.fixture
def refine_all(monkeypatch):
    monkeypatch.setattr(mdl, "REFINE_K", 2)


PROCS = [[1.0, 8.0, 3.0], [1.2, 40.0, 10.0], [1.2, 300.0, 60.0]]


@pytest.mark.parametrize("n", [2400, 18000, 86400])
@pytest.mark.parametrize("p", PROCS)
def test_delay_does_not_depend_on_record_length(p, n):
    _check_delay(p, n)


@pytest.mark.parametrize("n", [3600, 14400])
@pytest.mark.parametrize("p", PROCS)
def test_delay_of_medium_records_with_full_refinement(p, n, refine_all):
    _check_delay(p, n)


def _check_delay(p, n):
    t, y, u, _ = record("P1D", p, n)
    r = identify("P1D", t, y, u, H, [], IdSettings(chosen=("P1D",)))
    assert abs(r["p"][-1] - p[-1]) <= 1.5 * H                    # dřív u dne dat o 11 až 19 s víc
    assert r["p"][0] == pytest.approx(p[0], rel=0.01) and r["p"][1] == pytest.approx(p[1], rel=0.05)


@pytest.mark.parametrize("code,p", [("P0D", [1.2, 12.0]), ("P2D", [1.2, 60.0, 20.0, 15.0]), ("P1D", [-1.2, 40.0, 10.0])])
def test_other_structures_on_a_day_of_data(code, p):
    t, y, u, _ = record(code, p, 86400)
    r = identify(code, t, y, u, H, [], IdSettings(chosen=(code,)))
    assert abs(r["p"][-1] - p[-1]) <= 1.5 * H and r["p"][0] == pytest.approx(p[0], rel=0.01)
    assert r["fit"] > 98.0


def test_disturbance_delay_and_comparable_table():
    """Porucha má správné zpoždění a porovnání struktur počítá se stejnými (všemi) daty jako vybraný model."""
    pd = [0.8, 90.0, 25.0, 1, 0.0]
    t, y, u, d = record("P1D", [1.2, 40.0, 10.0], 43200, [pd])
    r = identify_all(t, y, u, H, d, IdSettings(chosen=("P1D",)), d_full=d, dkinds=["auto"])[0]["P1D"]
    assert abs(r["p"][-1] - 10.0) <= 1.5 and abs(r["pdl"][0][2] - 25.0) <= 1.5
    rows = {c[0]: c for c in r["dv_cmp"][0]}
    assert rows[r["dstruct"][0]][1] == pytest.approx(r["fit"], abs=1e-9)
    assert abs(rows["P1D"][1] - rows["P2D"][1]) < 0.05 and rows["P0D"][1] < rows["P1D"][1]
    assert abs(rows["P1D"][2][2] - 25.0) <= 1.5


def test_fixed_parameters_stay_fixed():
    t, y, u, _ = record("P1D", [1.2, 40.0, 10.0], 20000)
    r = identify("P1D", t, y, u, H, [], IdSettings(chosen=("P1D",)), fixed={"p2": 7.0})
    assert r["p"][2] == 7.0 and r["p"][1] == pytest.approx(43.0, abs=3.0)
    r = identify("P0D", t, y, u, H, [], IdSettings(chosen=("P0D",)), fixed={"p1": 30.0})
    assert r["p"][1] == 30.0


def test_short_records_are_not_touched():
    """Do 2500 vzorků se nic neředí, výsledek je přímo fit na plných datech."""
    t, y, u, _ = record("P1D", [1.2, 40.0, 10.0], 2400)
    assert decimation(2400) == 1
    a = identify("P1D", t, y, u, H, [], IdSettings(chosen=("P1D",)))
    b = core.identify("P1D", t, y, u, H)
    assert a["p"] == b["p"] and a["fit"] == b["fit"]


def test_uncertainty_surrounds_the_model():
    """Varianty z nejistoty leží kolem modelu i u dlouhého záznamu (dřív měly všechny větší zpoždění)."""
    p = [1.2, 40.0, 10.0]
    t, y, u, _ = record("P1D", p, 30000)
    bs = core.bootstrap_models("P1D", t, y, u, H, [], None, {"p": p, "pdl": []}, n=6, local=True)
    th = [b["p"][-1] for b in bs]
    assert len(bs) == 6 and min(th) - 0.5 <= 10.0 <= max(th) + 0.5 and np.ptp(th) < 2.0
