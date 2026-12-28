"""Testy výpočetního jádra: konzistence simulací, identifikace, ladění, diagnostika."""
import numpy as np
import pytest

from pidtools import core
from pidtools.core import MODELS

CASES = {"P0D": [1.0, 5.0], "P1D": [1.2, 50.0, 8.0], "P2D": [1.0, 50.0, 20.0, 5.0], "I0D": [0.01, 10.0],
         "I1D": [0.01, 20.0, 8.0]}


def _ctrl(code, **kw):
    g = 0.3 if code == "P0D" else 1.5 if code[0] == "P" else 5.0
    return dict(Gain=g, TI=60.0, TD=4.0, DiffGain=5, SampleTime=1.0, MV_Lo=-1e9, MV_Hi=1e9, **kw)


@pytest.mark.parametrize("code", ["P0D", "P1D", "P2D", "I0D", "I1D"])
@pytest.mark.parametrize("pvf", [0.0, 6.0])
@pytest.mark.parametrize("dth", [0.0, 0.37])
def test_linear_loop_equals_simulation(code, pvf, dth):
    """Lineární odezvy (použité v optimalizaci) = kroková simulace PIDConL (i se zpožděním na zlomek kroku)."""
    p, n = [*CASES[code][:-1], CASES[code][-1] + dth], 600
    ctrl = dict(_ctrl(code, PVFilt=pvf, DiffFbk=True), **({"TD": 0.0} if code == "P0D" else {}))
    e_sp, e_d, u_sp, u_d = core.closed_loop_steps(code, p, ctrl, 1.0, n, with_u=True)
    sp = np.ones(n + 1)
    sp[0] = 0
    r = core.pidconl_sim_full(code, p, [], 1.0, sp, 0, 0, ctrl)
    r2 = core.pidconl_sim_full(code, p, [], 1.0, np.zeros(n), 0, 0, ctrl, (), np.ones(n))
    assert np.allclose(1 - r["PV"][1:], e_sp, atol=1e-8)
    assert np.allclose(r["MV"][1:], u_sp, atol=1e-7)
    assert np.allclose(-r2["PV"], e_d, atol=1e-8)
    assert np.allclose(r2["MV"], u_d, atol=1e-7)


def test_live_loop_equals_batch_simulation():
    """Živá simulace používá stejný engine jako dávková."""
    code, p, h, n = "P1D", CASES["P1D"], 0.5, 400
    plant = dict(Stic=1.0, ValveChar=[1] * 7 + [0.5, 0.25, 0.1])
    ctrl = dict(_ctrl(code, PVFilt=2.0, MVRate=0.5), MV_Lo=0, MV_Hi=100)
    sp = np.full(n, 55.0)
    batch = core.pidconl_sim_full(code, p, [], h, np.r_[50.0, sp[1:]], 50, 50, dict(ctrl, **plant))
    loop = core.LiveLoop(code, p, ctrl, h, 50.0, 50.0, plant)
    loop.pid.step(50.0, 50.0)       # první krok se SP = pracovní bod (jako dávka)
    loop.valve.step(loop.pid.u)
    loop.proc.step(0.0)
    loop.advance((n - 1) * h, 55.0)
    assert np.allclose(np.asarray(loop.hist["PV"]), batch["PV"][1:], atol=1e-9)


def test_live_loop_bumpless_manual_to_auto():
    loop = core.LiveLoop("P1D", CASES["P1D"], dict(_ctrl("P1D"), MV_Lo=0, MV_Hi=100), 0.5, 50.0, 50.0)
    loop.advance(20, 50.0, auto=False, u_man=60.0)
    u_man = loop.hist["MV"][-1]
    loop.advance(0.5, 50.0, auto=True)          # stejné SP → výstup naváže bez skoku (jen malá změna PV)
    assert abs(loop.hist["MV"][-1] - u_man) < 1.0   # jen vliv pohybu PV (P, D), žádný ráz


def test_identification_recovers_demo_model():
    t, sp, pv, mv, q = core.demo_data()
    r = core.fit_model("I1D", t[::2], pv[::2], mv[::2], 2.0, [q[::2]])
    assert r["fit"] > 98
    assert r["p"][0] == pytest.approx(-0.004, rel=0.1)
    assert 15 < r["p"][1] + r["p"][2] < 30          # T1 + θ (skutečně 23 s)


def test_fixed_parameter_is_kept():
    t, sp, pv, mv, q = core.demo_data()
    r = core.fit_model("I1D", t[::2], pv[::2], mv[::2], 2.0, [q[::2]], fixed={"p2": 8.0})
    assert r["p"][2] == 8.0 and r["fit"] > 98


def test_unmeasured_disturbance_suppression_improves_model():
    rng = np.random.default_rng(5)
    t = np.arange(0, 6000, 2.0)
    m = np.full_like(t, 50.0)
    for t0, v in [(500, 55), (1100, 50), (1700, 45), (2300, 50), (2900, 57), (3500, 50), (4100, 44), (4700, 50)]:
        m[t >= t0] = v
    dist = np.cumsum(rng.normal(0, 0.05, len(t))) + 3 * np.sin(2 * np.pi * t / 4000)
    y = 40 + core.simulate("P1D", [1.5, 80, 20], t, m - 50, 2.0) + dist + rng.normal(0, 0.2, len(t))
    def err(r):
        return abs(r["p"][0] - 1.5) + abs(r["p"][2] - 20) / 20
    assert err(core.fit_model("P1D", t, y, m, 2.0, level="high")) < err(core.fit_model("P1D", t, y, m, 2.0))


def test_stiction_identification():
    p, n = [1.2, 60.0, 8.0], 4000
    sp = np.full(n, 50.0)
    for t0, v in [(300, 54), (1300, 48), (2300, 52), (3200, 50)]:
        sp[t0:] = v
    ctrl = dict(Gain=1.5, TI=60.0, TD=0, DiffGain=5, SampleTime=1.0, MV_Lo=0, MV_Hi=100, Stic=2.0, Noise=0.1, Seed=4)
    drift = np.cumsum(np.random.default_rng(3).normal(0, 0.01, n))  # pomalá porucha rozhýbe ventil
    r = core.pidconl_sim_full("P1D", p, [], 1.0, sp, 50, 50, ctrl, (), drift)
    fit = core.fit_with_stiction("P1D", r["t"], r["PVm"], r["MV"], 1.0, k=2)
    assert fit["stic"] == pytest.approx(2.0, abs=0.6)


@pytest.mark.parametrize("code", list(CASES))
@pytest.mark.parametrize("method", ["SIMC", "iSIMC", "Lambda", "AMIGO"])
def test_tuning_rules_give_stable_loop(code, method):
    p = CASES[code]
    r = core.tune(code, p, method, core.default_tc(code, p, 1.0, method), "PI", 1.0)
    rb = core.robustness(code, p, dict(Gain=r["Kc"], TI=r["Ti"], TD=r["Td"], DiffGain=5, SampleTime=1.0))
    assert rb["stable"] and rb["Ms"] < 3.5


@pytest.mark.parametrize("crit", ["IAE", "ISE", "ITAE", "OVS"])
def test_optimization_respects_ms(crit):
    code, p = "P1D", CASES["P1D"]
    starts = [(r["Kc"], r["Ti"], r["Td"]) for r in [core.tune(code, p, m, core.default_tc(code, p, 1.0, m), "PI", 1.0)
                                                     for m in ("SIMC", "AMIGO")]]
    o = core.optimize_time(code, p, "PI", 1.0, 5, crit, "both", 1.6, None, starts)
    rb = core.robustness(code, p, dict(Gain=o["Kc"], TI=o["Ti"], TD=0, DiffGain=5, SampleTime=1.0))
    assert rb["stable"] and rb["Ms"] < 1.7


def test_migo_and_instability_detection():
    code, p = "I0D", CASES["I0D"]
    o = core.optimize_migo(code, p, "PI", 1.0, 5, 1.6, None, [(5.0, 100.0, 0.0)])
    assert core.robustness(code, p, dict(Gain=o["Kc"], TI=o["Ti"], TD=0, DiffGain=5, SampleTime=1.0))["Ms"] < 1.7
    assert not core.robustness(code, p, dict(Gain=5, TI=5, TD=0, DiffGain=5, SampleTime=1.0))["stable"]


def test_diagnostics():
    h, t = 1.0, np.arange(3000.0)
    x = np.sin(2 * np.pi * t / 120) + 0.3 * np.random.default_rng(0).normal(size=3000)
    assert core.oscillation(x, h)["osc"]
    assert not core.oscillation(np.random.default_rng(1).normal(size=3000), h)["osc"]
    _, sp, pv, mv, _ = core.demo_data()
    segs = core.find_segments(np.arange(len(mv)) * 1.0, mv, sp, 1.0, True)
    assert len(segs) == 1 and segs[0]["n_mv"] == 6


def test_segment_covers_delayed_response():
    """Bez modelu úsek po skoku pokračuje, dokud PV nezareaguje (velké zpoždění), ne jen pár minut."""
    h = 15.0
    t = np.arange(0, 10 * 3600, h)
    mv = 20.0 + 10 * (t >= 3600) + 5 * (t >= 3720) + 5 * (t >= 3840) - 20 * (t >= 7 * 3600)   # shluk skoků, pak zpět
    pv = 50 + 0.5 * 20 * np.clip(1 - np.exp(-(t - 3600 - 4800) / 2000), 0, None) * (t >= 3600 + 4800)
    pv = pv + np.random.default_rng(0).normal(0, 0.02, len(t))
    short = core.find_segments(t, mv, np.zeros_like(mv), h, False)
    segs = core.find_segments(t, mv, np.zeros_like(mv), h, False, pv=pv)
    assert short[0]["end"] - 3600 < 4800                   # dřív: konec dřív, než PV vůbec zareaguje
    assert segs[0]["end"] - 3600 > 4800 + 2000


def test_range_guess_and_user_range():
    from pidtools.app.loop import guess_range, range_for
    assert guess_range([-0.004, 55.0]) == (0.0, 100.0)    # drobný přesah pod nulu je pořád 0–100 %
    assert guess_range([125.0, 135.0]) == (0.0, 200.0)
    assert range_for((0.0, 100.0), [125.0, 135.0]) == (0.0, 200.0)
    assert range_for((0.0, 100.0), [125.0, 135.0], user=True) == (0.0, 100.0)


def test_models_table_consistent():
    for code, m in MODELS.items():
        assert core.n_free(code) == len(m["params"]) - 1


def test_default_tc_effective_delay_keeps_rules_robust():
    """Výchozí τc z efektivního zpoždění: SIMC i Lambda (PI i PID) dají Ms ≤ 1,9 i u procesů s velkou setrvačností."""
    from pidtools.core import default_tc, robustness, tune
    cases = [("I0D", [0.004, 8.0]), ("I1D", [0.004, 15.0, 8.0]), ("I1D", [0.01, 60.0, 5.0]),
             ("I1D", [-0.002, 5.0, 40.0]), ("P2D", [1.0, 40.0, 20.0, 3.0]), ("P1D", [1.0, 30.0, 5.0])]
    for code, p in cases:
        for m in ("SIMC", "Lambda"):
            for ct in ("PI", "PID"):
                r = tune(code, p, m, default_tc(code, p, 1.0, m, ct, 5.0), ct, 1.0)
                rb = robustness(code, p, dict(Gain=r["Kc"], TI=r["Ti"], TD=r["Td"], DiffGain=5.0, SampleTime=1.0))
                assert rb["stable"] and rb["Ms"] <= 1.9, (code, p, m, ct, rb["Ms"])


def test_settling_time():
    from pidtools.core import default_tc, settling_time, tune
    p = [1.0, 30.0, 5.0]
    r = tune("P1D", p, "SIMC", default_tc("P1D", p, 1.0), "PI", 1.0)
    ts = settling_time("P1D", p, dict(Gain=r["Kc"], TI=r["Ti"], TD=0.0, DiffGain=5.0, SampleTime=1.0))
    assert 50 < ts < 400
    assert settling_time("P1D", p, dict(Gain=50.0, TI=10.0, TD=0.0, DiffGain=5.0, SampleTime=1.0)) is None


def test_pidconl_d_action_after_deadband():
    """D složka (DiffToFbk = 0) bere regulační odchylku za deadbandem jako v PIDConL – šum uvnitř pásma MV nehýbe."""
    from pidtools.core.simulation import PIDConL
    c = PIDConL(dict(Gain=2.0, TI=50.0, TD=10.0, DiffGain=5.0, SampleTime=1.0, DeadBand=1.0, DbMode="spojité"), 1.0)
    c.init(50.0, 50.0, 40.0)
    rng = np.random.default_rng(0)
    u = [c.step(50.0, 50.0 + rng.uniform(-0.9, 0.9)) for _ in range(50)]
    assert np.allclose(u, 40.0)


def test_propfacsp_setpoint_weight():
    """PropFacSP jako v PIDConL: skok MV při skoku SP = Gain·PropFacSP·ΔSP; odezva na poruchu na PropFacSP nezávisí;
    lineární polynomy odpovídají simulaci krok po kroku."""
    from pidtools.core.simulation import PIDConL
    for b in (0.0, 0.4, 1.0):
        c = PIDConL(dict(Gain=2.0, TI=np.inf, TD=0.0, DiffGain=5.0, SampleTime=1.0, PropFacSP=b), 1.0)
        c.init(50.0, 50.0, 40.0)
        assert c.step(55.0, 50.0) == pytest.approx(40.0 + 2.0 * b * 5.0)
    p = [1.5, 30.0, 4.0]
    ctrl = dict(Gain=1.2, TI=35.0, TD=0.0, DiffGain=5.0, SampleTime=1.0)
    e_d = [core.closed_loop_steps("P1D", p, dict(ctrl, PropFacSP=b), 1.0, 300)[1] for b in (0.0, 0.5, 1.0)]
    assert np.allclose(e_d[0], e_d[1]) and np.allclose(e_d[1], e_d[2])
    e_sp = [core.closed_loop_steps("P1D", p, dict(ctrl, PropFacSP=b), 1.0, 300)[0] for b in (0.0, 0.5, 1.0)]
    assert e_sp[0][5] > e_sp[1][5] > e_sp[2][5]        # menší váha SP → pomalejší náběh PV, větší odchylka
    assert core.propfac(dict(PropFbk=True)) == 0.0 and core.propfac({}) == 1.0


def test_quality_mv_near_limit():
    """MV saturovaná na 0 z historianu (0,00 … 0,2 %) se počítá jako MV na limitu."""
    h = 15.0
    t = np.arange(0, 4 * 3600, h)
    mv = np.where(t < 3600, 30.0, np.where(t < 2.5 * 3600, 0.1 + 0.08 * np.sin(t / 300), 20.0))
    pv = 50 + 0.01 * np.cumsum(mv - 20) / 100
    q = core.data_quality(t, pv, mv, np.zeros_like(mv), h, False, 0.0, 100.0)
    assert any(c[0] in ("q_lim_warn", "q_lim_bad") for c in q["checks"])


def test_fit_windows_separate_inputs_and_types():
    """Úseky podle vstupů: MV v jednom úseku, porucha ve dvou; integrační MV, samoregulační porucha s vyřazením."""
    h = 1.0
    t = np.arange(6000) * h
    mv = 50 + np.where((t > 5000) & (t < 5300), 8.0, 0.0)
    dv = 20 + np.where((t > 1000) & (t < 1800), 5.0, 0.0) + np.where((t > 3000) & (t < 3600), -4.0, 0.0)
    p_true, pd_true = [-0.004, 20.0], [0.6, 60.0, 10.0, 1]
    pv = 50 + core.model_dev("I0D", p_true, [pd_true], t, mv - mv[0], [dv - dv[0]], h)
    pv = pv + np.random.default_rng(1).normal(0, 0.02, t.size)
    valid = np.ones(t.size, bool)
    valid[1200:1250] = False                              # vyřazené vzorky (např. saturace) se do ceny nepočítají
    pv[1200:1250] = 0.0
    wins = [(4900, 5900), (900, 2400), (2900, 4200)]
    r = core.fit_windows("I0D", t, pv, mv, h, [dv], wins, valid, sign=-1, dkind=[1])
    assert abs(r["p"][0] / p_true[0] - 1) < 0.05 and abs(r["p"][1] - p_true[1]) < 3
    assert abs(r["pdl"][0][0] / pd_true[0] - 1) < 0.1 and r["pdl"][0][3] == 1
    assert r["fit"] > 95 and len(r["fits"]) == 3
    y, fits, overall = core.predict_windows("I0D", r["p"], r["pdl"], t, pv, mv, h, [dv], wins, valid)
    assert np.isnan(y[100]) and np.isfinite(y[5000]) and overall > 95
    cv = core.cross_validate("I0D", t, pv, mv, h, [dv], wins, valid, sign=-1, dkind=(1,))
    assert len(cv) == 3


def test_dist_type_in_simulation_and_ff():
    """4. prvek parametrů poruchy mění typ přenosu; statická FF při různém typu poruchy a MV nemá zesílení."""
    t = np.arange(400) * 1.0
    step = np.where(t > 10, 1.0, 0.0)
    y_self = core.simulate_dist(True, [1.0, 5.0, 0.0, 1], t, step, 1.0)
    y_int = core.simulate_dist(True, [1.0, 5.0, 0.0], t, step, 1.0)
    assert abs(y_self[-1] - 1.0) < 1e-3 and y_int[-1] > 300
    from pidtools.core.apc import ff_design
    assert ff_design("I0D", [-0.01, 5.0], [0.02, 3.0, 0.0])["gain"] == pytest.approx(2.0)
    assert ff_design("I0D", [-0.01, 5.0], [0.02, 3.0, 0.0, 1])["mismatch"]
