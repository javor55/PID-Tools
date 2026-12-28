"""
TICKET-033: test stikce dá závěr, jen když se shodne korelace MV–PV a tvar kmitání. Simulace: stikce, vnější sinusová porucha
a tvrdé ladění na procesech s převahou setrvačnosti, zpoždění i integračních – žádný jistý chybný závěr.
"""
import numpy as np
import pytest

from pidtools import core
from pidtools.app.diagnostics import D_SINE, valve
from pidtools.core import waveform

N = 6000
PROCS = {"setrvačnost": ("P1D", [1.5, 120.0, 6.0]), "vyvážený": ("P1D", [1.2, 40.0, 20.0]), "zpoždění": ("P1D", [1.0, 8.0, 40.0]),
         "2. řád": ("P2D", [1.0, 60.0, 40.0, 12.0]), "integrační": ("I0D", [0.01, 8.0]), "integrační 1. ř.": ("I1D", [0.01, 30.0, 6.0])}


def _ctrl(code, p, k=1.0, **kw):
    r = core.tune(code, p, "SIMC", core.default_tc(code, p, 1.0, "SIMC", "PI", 5.0), "PI", 1.0)
    return dict(Gain=r["Kc"] * k, TI=r["Ti"], TD=0.0, DiffGain=5.0, SampleTime=1.0, MV_Lo=0.0, MV_Hi=100.0, PropFacSP=1.0,
                DiffFbk=True, **kw)


def _verdict(code, p, ctrl, noise, dmv=0.0, dpv=0.0, seed=1):
    """Verdikt z ustálené části záznamu (šum v násobku amplitudy PV); None = nekmitá."""
    t = np.arange(N) * 1.0
    dmv, dpv = np.where(t > 30, 3.0, 0.0) + dmv, np.zeros(N) + dpv

    def run(nz):
        r = core.pidconl_sim_full(code, p, [], 1.0, np.full(N, 50.0), 50.0, 50.0, dict(ctrl, Noise=nz, Seed=seed), (), dmv, dpv)
        return r["PVm"][N // 3:], r["MV"][N // 3:]
    pv, mv = run(0.0)
    if np.ptp(pv) < 0.05:
        return None
    if noise:
        pv, mv = run(noise * np.ptp(pv) / 2)
    return valve(np.full(len(pv), 50.0), pv, mv, 1.0, True, code[0] == "I")["verdict"]


@pytest.mark.parametrize("noise", [0.0, 0.1, 0.3])
def test_stiction_is_never_called_unlikely(noise):
    out = [_verdict(c, p, _ctrl(c, p, k, Stic=S, SticJ=S * j), noise) for c, p in PROCS.values()
           for S, j in ((1.0, 1.0), (4.0, 0.6), (4.0, 0.2)) for k in (0.5, 1.8)]
    assert "unlikely" not in out and out.count("likely") >= (3 if noise < 0.3 else 1)     # dřív třetina „nepravděpodobná“


@pytest.mark.parametrize("noise", [0.0, 0.1, 0.3])
@pytest.mark.parametrize("where", ["dmv", "dpv"])
def test_sine_disturbance_is_never_called_likely(noise, where):
    t, out = np.arange(N) * 1.0, []
    for c, p in PROCS.values():
        for rel in (0.8, 1.5, 4.0):
            w = 5.0 * np.sin(2 * np.pi * t / (rel * 4 * (p[-1] + 0.5 * sum(p[1:-1]))))
            out.append(_verdict(c, p, _ctrl(c, p), noise, **{where: w}))
    assert "likely" not in out and out.count("unlikely") >= 3                      # dřív 40 % „pravděpodobná“


def test_tight_tuning_is_never_called_likely():
    out = []
    for i, (c, p) in enumerate(PROCS.values()):
        ku = next(k for k in np.arange(1.0, 60.0, 0.05) if not core.is_stable(c, p, _ctrl(c, p, k)))
        for f in (0.92, 0.98, 1.05):
            d = core.util.lag(np.random.default_rng(i).normal(0, 4, N), 5.0, 1.0)
            out.append(_verdict(c, p, _ctrl(c, p, ku * f), 0.1, dmv=d))
    assert "likely" not in out and "unclear" in out


def test_waveform_of_known_shapes():
    t = np.arange(5000) * 1.0
    ph = 2 * np.pi * t / 90
    assert waveform(np.sin(ph), 90, 1.0)[0] < 0.005
    assert waveform(np.arcsin(np.sin(ph)), 90, 1.0)[0] == pytest.approx(0.12, abs=0.01)
    assert waveform(np.sign(np.sin(ph)), 90, 1.0)[0] == pytest.approx(0.41, abs=0.04)
    noisy = np.sin(ph) + np.random.default_rng(0).normal(0, 0.5, len(t))
    assert waveform(noisy, 90, 1.0)[0] < D_SINE                                    # šum není tvar
    assert waveform(np.sin(ph), 10, 1.0) is None and waveform(np.sin(ph[:300]), 90, 1.0) is None


def test_mv_at_limit_gives_no_conclusion():
    t = np.arange(3000) * 1.0
    mv = np.clip(50 + 70 * np.sin(2 * np.pi * t / 100), 0, 100)
    v = valve(np.full(3000, 50.0), 50 + 5 * np.sin(2 * np.pi * t / 100 - np.pi / 2), mv, 1.0, True, False)
    assert v["osc"]["osc"] and v["shape"] is None and v["verdict"] == "unclear"


def test_overview_warns_when_the_valve_is_not_ruled_out():
    from test_triage import base_metrics

    from pidtools.app import triage
    thr = triage.merge_thresholds(None)
    texts = {}
    for s in ("unclear", "unlikely"):
        verdict, _, evidence = triage.evaluate(base_metrics(osc=True, period=60.0, stic=s, stic_ratio=0.5), thr)
        assert verdict == "tune"
        texts[s] = [e["text"] for e in evidence]
    assert "tri_ev_stic_open" in texts["unclear"] and "tri_ev_stic_open" not in texts["unlikely"]
