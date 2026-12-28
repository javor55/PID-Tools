"""
TICKET-040: vnitřní smyčka kaskády a pracovní body gain schedulingu mají z dlouhého záznamu stejné zpoždění jako z krátkého
(hledá se na zředěných datech, konečné parametry jsou ze všech vzorků; body se čtou v kroku dat, ne na zhuštěné mřížce).
"""
import numpy as np
import pandas as pd
import pytest
from test_ident_long import record

from pidtools.api.apc_loops import _gs_parts
from pidtools.app.apc import cascade, gainsched
from pidtools.app.model import fit_section
from pidtools.app.workspace import Workspace
from pidtools.core import simulate

P = [1.2, 40.0, 10.0]


@pytest.mark.parametrize("n", [2400, 14400, 86400])
def test_inner_loop_delay_does_not_depend_on_length(n):
    t, y, u, _ = record("P1D", P, n)
    best, errs = cascade.fit_inner(t, y, u, 1.0)
    assert not errs and best["code"] == "P1D" and best["p"][0] == pytest.approx(P[0], rel=0.01)
    assert abs(best["p"][-1] - P[-1]) <= 1.5                              # dřív u dne dat 26 s místo 10 s


def test_second_order_section_on_a_day_of_data():
    p = [1.2, 60.0, 20.0, 15.0]
    t, y, u, _ = record("P2D", p, 86400)
    r = fit_section("P2D", t, y, u, 1.0)
    assert abs(r["p"][-1] - p[-1]) <= 1.5 and r["p"][0] == pytest.approx(p[0], rel=0.01)


def test_points_from_a_week_long_file():
    """Tři pracovní body po 6 h v týdenním souboru po 1 s (mřížka přehledů má krok 20 s)."""
    n, m = 7 * 86400, 6 * 3600
    y, u = np.full(n, 20.0), np.full(n, 20.0)
    procs = [[0.8, 60.0, 15.0], [1.2, 40.0, 10.0], [1.6, 30.0, 8.0]]
    for i, p in enumerate(procs):
        a = 86400 * (1 + 2 * i)
        t, r = np.arange(m) * 1.0, np.random.default_rng(i)
        du = np.r_[np.zeros(600), r.choice([-5.0, 4.0, 0.0, 6.0], m // 900)[(np.arange(m - 600) // 900)]]
        u[a:a + m], y[a:a + m] = 30 + 15 * i + du, 30 + 15 * i + simulate("P1D", p, t, du, 1.0)
    y += np.random.default_rng(9).normal(0, 0.05, n)
    ws = Workspace()
    ws.load_frame(pd.DataFrame({"t": np.arange(n) * 1.0, "PV": y, "MV": u}), "tyden.csv")
    ws.set_columns("PV", "MV", None, [])
    ranges = [(86400.0 * (1 + 2 * i), 86400.0 * (1 + 2 * i) + m - 1) for i in range(3)]
    assert ws.grid.Ts > 15 and [round(x[3], 3) for x in _gs_parts(ws, ranges)] == [1.0] * 3
    pts, err = gainsched.fit_points("P1D", _gs_parts(ws, ranges))
    assert err is None
    for q, p, x in zip(pts, procs, (30, 45, 60)):
        assert abs(q[5] - p[2]) <= 1.5 and q[4] == pytest.approx(p[1], rel=0.05)
        assert q[3] == pytest.approx(p[0] * ws.MR / ws.PR, rel=0.03)            # zesílení v % rozsahů
        assert abs(ws.EP(q[0]) - x) < 8
