"""
Záložka Model (Streamlit): SP v grafu úseků (panel PV) a ruční zadání Set 1 i bez modelu – identifikace v uzavřené
smyčce potřebuje regulátor ze záznamu dřív, než Ladění (to se bez modelu neotevře) nabídne svá pole.
"""
import json
import os

import pandas as pd
from streamlit.testing.v1 import AppTest

from test_app import TIMEOUT, WRAPPER, _errors, _main


def _record_app():
    """Uživatelská data se SP (smyčka v AUTO), bez identifikovaného modelu; otevřená záložka Model."""
    df = pd.read_csv(os.path.join(os.path.dirname(__file__), "data", "ff_example.csv"))
    proj = dict(version=2, fname="ff.csv", tag="", state={},
                map={"c_pv": "CV", "c_mv": "MV", "c_sp": "SP", "c_d": ["DV"], "c_pos": "—"},
                ranges={"id": None, "val": None},
                data={"cols": {"t_s": (df["Sample#"] - 1).tolist(), "CV": df.CV.tolist(), "MV": df.MV.tolist(),
                               "SP": df.SP.tolist(), "DV": df.DV.tolist()}})
    at = AppTest.from_file(WRAPPER, default_timeout=TIMEOUT)
    at.run()
    at.session_state["test_inject"] = json.dumps(proj)
    at.run()
    at.session_state["main_tab"] = [t.label for t in _main(at)][1]
    at.run()
    return at


def test_set1_manual_without_model(monkeypatch):
    from pidtools.ui import trend
    seen = []
    real = trend.render
    monkeypatch.setattr(trend, "render", lambda key, data, **kw: (seen.append((key, data)), real(key, data, **kw))[1])
    at = _record_app()
    assert not _errors(at)
    assert "fit" not in at.session_state or not at.session_state["fit"]          # zatím bez modelu
    keys = {n.key for n in at.number_input}
    assert {"m_set1_gain", "m_set1_ti", "m_set1_td"} <= keys
    at.number_input(key="m_set1_gain").set_value(-1.5).run()
    at.number_input(key="m_set1_ti").set_value(45.0).run()
    assert not _errors(at)
    assert at.session_state["set1_gain"] == -1.5 and at.session_state["set1_ti"] == 45.0
    assert at.number_input(key="m_set1_gain").value == -1.5                       # pole drží zadanou hodnotu
    # graf úseků: panel PV nese SP jako čárkovanou čáru se jménem
    wins = [d for k, d in seen if k == "model_wins"]
    assert wins
    pv = next(r for r in wins[-1]["rows"] if r["kind"] == "pv")
    assert [ln[4] for ln in pv["lines"]] == ["SP"]
    assert len(pv["lines"][0][0]) == len(pv["y"])


def test_set1_model_and_tuning_in_sync():
    """S modelem kreslí pole Set 1 Model i Ladění ve stejném běhu: vlastní klíče, jedna hodnota."""
    from test_app import _ff_example_app
    at = _ff_example_app()
    at.session_state["main_tab"] = [t.label for t in _main(at)][1]
    at.session_state["id_mode"] = "cl"
    at.run()
    at.number_input(key="m_set1_gain").set_value(-0.8).run()
    assert not _errors(at)
    assert at.session_state["set1_gain"] == -0.8
    at.session_state["main_tab"] = [t.label for t in _main(at)][2]
    at.run()
    assert at.number_input(key="set1_gain").value == -0.8                         # Ladění vidí hodnotu z Modelu
    at.number_input(key="set1_gain").set_value(-1.1).run()
    at.session_state["main_tab"] = [t.label for t in _main(at)][1]
    at.run()
    assert not _errors(at)
    assert at.number_input(key="m_set1_gain").value == -1.1                       # a Model hodnotu z Ladění
