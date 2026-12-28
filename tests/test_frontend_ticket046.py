"""
TICKET-046 v prohlížeči: každá volba v Nastavení › Grafy a jednotky má účinek – desetinný oddělovač ve všech číslech, časová
jednotka na osách všech grafů (prohlížeč záznamu, ladění, APC, živá simulace) – a po změně jazyka i oddělovače se bez obnovení
stránky změní i věty ze serveru. Potřebuje sestavené UI (npm run build).
"""
import io
import re

import pandas as pd
import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402
import test_frontend_help as _tfh  # noqa: E402
import test_frontend_start_settings as _tfs  # noqa: E402
import test_frontend_ticket045 as _t45  # noqa: E402

page, server, prepared = _tf.page, _tfs.server, _tfh.prepared        # server s vlastní složkou nastavení
NUMBER = re.compile(r"[-−±]?\d+([.,])\d+(e[-+]\d+)?( ?[%°a-zA-Z/·]{1,5})?")
# texty na plátně (osy prohlížeče záznamu a živé simulace nejsou v DOM)
SPY = """() => {
  if (window.__texts) return;
  window.__texts = [];
  const f = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { window.__texts.push(String(t)); return f.call(this, t, ...a); };
}"""


@pytest.fixture(scope="module")
def pg(prepared):
    prepared.evaluate(SPY)
    return prepared


def _choose(pg, testid, value):
    _tfs._open_settings(pg, "charts")
    pg.locator(f'[data-testid="{testid}"]').select_option(value)
    pg.wait_for_load_state("networkidle")
    pg.locator('[data-testid="settings-back"]').click()


def _go(pg, tab, sub=None):
    pg.locator(f'[data-tab="{tab}"]').click()
    if sub:
        pg.locator(f'[data-sub="{sub}"]').click()
    pg.wait_for_load_state("networkidle")
    pg.wait_for_timeout(250)


def _numbers(pg, least):
    """Oddělovače samostatných čísel na obrazovce {číslo: (oddělovač, kde)}; čeká, až se pohled načte (aspoň `least` čísel)."""
    for _ in range(50):
        out = {t: (m[1], where) for t, where in pg.evaluate(_t45.GRAB) if (m := NUMBER.fullmatch(t))}
        if len(out) >= least and not pg.locator("main [aria-busy=true]").count():
            return out
        pg.wait_for_timeout(200)
    raise AssertionError(f"na obrazovce je jen {len(out)} čísel: {out}")


def _canvas(pg, *where):
    """Texty, které se po otevření záložky nakreslí na plátno."""
    _go(pg, "project")
    pg.evaluate("() => { window.__texts.length = 0; }")
    _go(pg, *where)
    pg.wait_for_function("() => window.__texts.length > 5", timeout=10000)
    return pg.evaluate("() => [...new Set(window.__texts)]")


def test_section_has_only_choices_that_work(pg):
    _tfs._open_settings(pg, "charts")
    ids = pg.eval_on_selector_all('[data-testid="settings-page"] [data-testid^="set-"]', "e => e.map((x) => x.dataset.testid)")
    assert {i for i in ids if not i.startswith("settings")} == {"set-chart-h", "set-tunit", "set-decimal"}
    pg.locator('[data-testid="settings-back"]').click()


@pytest.mark.parametrize("choice,bad", [("comma", "."), ("dot", ",")])
def test_decimal_separator_everywhere(pg, choice, bad):
    """Anglicky s čárkou a zpět: samostatná čísla v tabulkách, osách i dlaždicích a věta se spočtenou hodnotou ze serveru."""
    _choose(pg, "set-decimal", choice)
    wrong = {}
    for view, least in ((("model",), 10), (("tuning",), 10), (("apc",), 1), (("live",), 2), (("data", "quality"), 15), (("data", "diag"), 1)):
        _go(pg, *view)
        wrong |= {t: f"{view}: {where}" for t, (sep, where) in _numbers(pg, least).items() if sep == bad}
    assert not wrong, wrong
    good = "," if choice == "comma" else "."
    assert re.search(rf"\d{re.escape(good)}\d", " ".join(_canvas(pg, "live")))
    _go(pg, "tuning")
    pg.locator('[data-testid="calc"]').click()
    pg.locator('[data-testid="sug-check"]', has_text=re.compile(rf"= \d+{re.escape(good)}\d")).wait_for(timeout=15000)


def test_time_unit_on_every_axis(pg):
    _choose(pg, "set-decimal", "auto")
    views = [("model",), ("data", "trends"), ("live",)]
    for unit, other in (("h", "min"), ("min", "h")):
        _choose(pg, "set-tunit", unit)
        for v in views:
            texts = [t.split(" · ")[0] for t in _canvas(pg, *v)]
            assert unit in texts and other not in texts, (v, unit, texts)
        _go(pg, "data", "diag")
        pg.locator('[data-testid="diag-sub"] [data-value="diag-detail"]').click()
        pg.locator(f'[data-testid="diag-side-seg"] input[aria-label$="[{unit}]"]').first.wait_for()
        _go(pg, "tuning")
        assert f"({unit})" in pg.locator('[data-testid="tun-unit"] option').first.inner_text()
        _go(pg, "apc")
        pg.locator('[data-testid="apc-tech-smith"]').click()
        chart = pg.locator('[data-testid="sm-pv"]')
        chart.locator("svg text", has_text=f"time [{unit}]").wait_for()
        ticks = [float(t) for t in chart.locator("svg text[text-anchor=middle]").all_text_contents()]
        chart.locator("svg").hover(position={"x": 400, "y": 90})
        x = float(chart.locator('[data-testid="lc-x-0"]').inner_text())
        assert 0 < x < max(ticks) * 1.5, (x, ticks)                      # odečet je ve stejné jednotce jako osa
        sec = getattr(test_time_unit_on_every_axis, "sec", None)
        now = x * {"min": 60, "h": 3600}[unit]
        assert sec is None or abs(now / sec - 1) < 0.02                  # totéž místo grafu = týž čas
        test_time_unit_on_every_axis.sec = now
    # vlastní volba na záložce Ladění má přednost
    _go(pg, "tuning")
    pg.locator('[data-testid="tun-unit"]').select_option("s")
    assert pg.locator('[data-testid="tun-unit"]').input_value() == "s"
    pg.locator('[data-testid="tun-unit"]').select_option("auto")
    _choose(pg, "set-tunit", "auto")
    _go(pg, "apc")
    pg.locator('[data-testid="sm-pv"] svg text', has_text="time [s]").wait_for()


@pytest.mark.parametrize("lang,other", [("cs", "en"), ("en", "cs")])
def test_language_change_reloads_sentences_from_server(pg, lang, other):
    """Řádek „Další krok“ počítá server: dřív zůstal ve starém jazyce až do obnovení stránky."""
    _go(pg, "tuning")
    step = pg.locator('[data-testid="next-step"] .next-text')
    before = step.inner_text().split(":", 1)[1]                           # za „Next:“ / „Další krok:“ (to překládá rozhraní)
    pg.locator('[data-testid="settings"] summary').click()
    pg.select_option("select[data-lang-select]", lang)
    pg.keyboard.press("Escape")
    pg.wait_for_function("(t) => { const e = document.querySelector('[data-testid=\"next-step\"] .next-text'); return e && e.innerText.includes(':') && !e.innerText.endsWith(t); }", arg=before)
    cz = re.search("[ěščřžýáíéúůďťň]", step.inner_text().split(":", 1)[1])
    assert bool(cz) == (lang == "cs"), step.inner_text()


def test_record_with_clock_time(pg):
    """Záznam s datem: auto = hodiny na ose, zvolená jednotka = doba od začátku; anglicky „8 Oct“."""
    n = 6 * 3600 // 10
    df = pd.DataFrame({"Time": pd.date_range("2026-10-08 06:00:00", periods=n, freq="10s").strftime("%Y-%m-%d %H:%M:%S"),
                       "TI1.PV": [50 + (i // 300) % 2 for i in range(n)], "TI1.MV": [40 + (i // 300) % 2 for i in range(n)]})
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    wid = _tfs._api(pg.server, "POST", "/workspaces", raw=b"")["id"]
    pg.evaluate("(w) => sessionStorage.setItem('pid.wid', w)", wid)
    _tfs._api(pg.server, "POST", "/workspaces/{wid}/sources?name=clock.csv", pg, raw=buf.getvalue().encode())
    pg.reload(wait_until="networkidle")
    pg.evaluate(SPY)
    texts = _canvas(pg, "data", "trends")
    assert any(re.fullmatch(r"(\d+ Oct )?\d{1,2}:\d\d", t) for t in texts), texts
    _choose(pg, "set-tunit", "h")
    texts = _canvas(pg, "data", "trends")
    assert "h" in texts and not any(re.search(r"\d:\d\d", t) for t in texts), texts
    _choose(pg, "set-tunit", "auto")


def test_no_page_errors(pg):
    assert not pg.errors, pg.errors
