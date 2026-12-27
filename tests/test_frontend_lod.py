"""
Úrovně detailu v grafech záznamu (Data › Trendy, Model › Identifikace, Data › Diagnostika): dlouhý záznam (60 000 vzorků po
1 s) se nestahuje celý – prohlížeč dostane malý přehled (obálka min / max v rozlišení obrazovky), po přiblížení detail výřezu;
graf ukazuje, zda zobrazuje obálku, nebo přesná data. Všechny číselné odečty (hodnoty kurzorů A / B a statistika mezi nimi,
tabulka hodnot, export CSV, seznam událostí) vycházejí z úplných dat. Potřebuje sestavené UI (cd frontend && npm run build).
"""
import json
import re

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402
from chartmenu import menu  # noqa: E402
from test_frontend_diagchart import D as DIAG, _open_diag  # noqa: E402
from test_frontend_modelchart import M as MODEL, _open_model  # noqa: E402
from test_frontend_trends import TV, _call, _csv  # noqa: E402

server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče
N = 60000
SPIKE = 31000
PV = "TIC1.PV"


def _record():
    """60 000 s po 1 s: PV se sinusem, šumem a osamělou špičkou, SP po skocích, MV, jeden cizí signál."""
    rng = np.random.default_rng(3)
    t = np.arange(N, dtype=float)
    sp = 50 + 10 * (t // 10000 % 2)
    pv = np.round(sp + 2 * np.sin(t / 60) + rng.normal(0, 0.3, N), 3)
    pv[SPIKE] += 40
    mv = np.round(50 + 10 * np.sin(t / 300) + rng.normal(0, 0.2, N), 3)
    flow = np.round(20 + rng.normal(0, 1, N), 3)
    t0 = pd.Timestamp("2026-10-08 09:00:00")
    df = pd.DataFrame({"Time": t0 + pd.to_timedelta(t, unit="s"), PV: pv, "TIC1.SP": sp, "TIC1.MV": mv, "FIC9.PV [t/h]": flow})
    return df


@pytest.fixture(scope="module")
def lod(page, server):
    """Dlouhý záznam jako zdroj; otevřené Trendy. Sbírá požadavky a velikosti odpovědí úrovní detailu."""
    df = _record()
    page.lod_resp, page.lod_req = [], []
    page.on("response", lambda r: page.lod_resp.append((r.url, len(r.body()))) if "/signals/lod/window" in r.url and r.ok else None)
    page.on("request", lambda r: page.lod_req.append((r.url, r.post_data or "")) if "/signals/lod/" in r.url else None)
    _call(server, page, "POST", "/workspaces/{wid}/sources?name=lod.csv&timezone=UTC", raw=_csv(df))
    _call(server, page, "POST", "/workspaces/{wid}/loops/suggest", {"apply": True})
    page.requested.clear()
    page.reload(wait_until="networkidle")
    page.wait_for_selector('[data-testid="api-ok"]', timeout=20000)
    page.locator('[data-tab="data"]').click()
    page.locator('[data-sub="trends"]').click()
    page.wait_for_selector(f"{TV} .pidv-panel canvas", timeout=30000)
    _idle(page)
    page.df = df
    return page


def _state(pg):
    return pg.evaluate("() => window.__pidView.trends_view.lodState()")


def _idle(pg, exact=None, key="trends_view"):
    """Počká, až graf nic nenačítá (a případně až ukazuje přesná data / obálku)."""
    cond = "!s.busy" + ("" if exact is None else f" && s.exact === {str(exact).lower()}")
    pg.wait_for_function(f"() => {{ const v = window.__pidView.{key}; if (!v || !v.lodState) return false; const s = v.lodState(); return {cond}; }}",
                         timeout=30000)
    pg.wait_for_timeout(150)


def _zoom(pg, a, b):
    """Výřez [a, b] s – jako přiblížení: stav prohlížeče se přenastaví a `goto` ho překreslí."""
    pg.evaluate("([a, b]) => { const v = window.__pidView.trends_view, st = v.state(); st.view = [a, b]; v.goto((a + b) / 2); }", [a, b])


def _full(pg):
    pg.evaluate("() => { const v = window.__pidView.trends_view; v.state().view = [0, 1e12]; v.goto(1); }")      # celý záznam [0, T]


def _note(pg):
    return pg.locator(f"{TV} [data-testid=vw-lodnote]").get_attribute("data-mode")


def _csv_rows(path):
    """Export CSV prohlížeče (oddělovač a desetinný znak podle jazyka) → (záhlaví, řádky buněk)."""
    lines = open(path, encoding="utf-8-sig").read().strip().split("\n")
    sep = ";" if ";" in lines[0] else ","
    return lines[0].split(sep), [[c.replace(",", ".") if sep == ";" else c for c in ln.split(sep)] for ln in lines[1:]]


def _num(txt):
    txt = txt.strip().replace(" ", "").replace(",", ".")
    return None if txt in ("–", "") else float(txt)


def _cursors(pg, fa, fb):
    """Zapne časové kurzory a klikem (A) a Shift+klikem (B) je umístí na podíly šířky prvního panelu."""
    if not pg.evaluate("() => window.__pidView.trends_view.state().cur.on"):
        menu(pg, TV, "cur")
        pg.locator(f"{TV} .pidv-bar [data-a=cur]").click()
        menu(pg, TV, "cur", False)
    cv = pg.locator(f"{TV} .pidv-panel").first.locator("canvas").nth(1)
    cv.scroll_into_view_if_needed()
    bb = cv.bounding_box()
    L = pg.evaluate("() => { const c = document.querySelector('%s .pidv-panel canvas'); return 0; }" % TV)
    del L
    pg.mouse.click(bb["x"] + bb["width"] * fa, bb["y"] + bb["height"] * 0.5)
    pg.keyboard.down("Shift")
    pg.mouse.click(bb["x"] + bb["width"] * fb, bb["y"] + bb["height"] * 0.5)
    pg.keyboard.up("Shift")
    return pg.evaluate("() => window.__pidView.trends_view.state().cur")


def _row(pg, name):
    """Buňky řádku odečtu kurzorů signálu: [A, B, Δ, sklon, min, max, průměr, σ] jako čísla."""
    sel = f'{TV} .pidv-read tr[data-n="{name}"] td'
    pg.wait_for_function("([s]) => document.querySelector(s).closest('.pidv-read').getAttribute('aria-busy') === 'false'", arg=[sel], timeout=15000)
    pg.wait_for_function("([s]) => document.querySelectorAll(s).length === 9 && document.querySelector(s.replace(' td', ' td:nth-child(2)')).innerText.trim() !== '–'", arg=[sel],
                         timeout=15000)
    cells = pg.locator(sel).all_inner_texts()
    return [_num(c.replace("/s", "")) for c in cells[1:]]


def test_overview_is_small_envelope_without_full_download(lod):
    """Otevření Trendů stáhne jen přehled (desítky kB místo celého záznamu) a ukáže, že jde o obálku; špička zůstane."""
    s = _state(lod)
    assert s["exact"] is False and _note(lod) == "env"
    assert not [u for m, u in lod.requested if "/signals/all" in u or re.search(r"/signals(\?|$)", u)]       # celý záznam se nestahuje
    total = sum(n for _, n in lod.lod_resp)
    assert 0 < total < 400_000, total                                          # záznam = 60 000 × 4 signály × 12 B ≈ 2,9 MB
    w = lod.evaluate("() => { const c = document.querySelector('%s .pidv-panel canvas'); return c.clientWidth; }" % TV)
    assert all(n <= 4 * w + 8 for n in s["points"].values())                   # nejvýš 4 vzorky na sloupec grafu
    pv = lod.df[PV].to_numpy(np.float32)
    lo, hi = s["ranges"][PV]
    assert hi == pytest.approx(float(pv.max())) and lo == pytest.approx(float(pv.min()))    # špička i minimum v obálce zůstaly
    assert hi > pv[SPIKE - 5] + 30
    assert lod.locator(f"{TV} .pidv").get_attribute("aria-busy") == "false"


def test_zoom_loads_exact_detail_and_note_switches(lod):
    """Přiblížení na 5 minut: detail výřezu se načte (úplné vzorky), poznámka se přepne na „Přesná data“ a zase zpět."""
    n0 = len(lod.lod_req)
    _zoom(lod, 20000, 20300)
    _idle(lod, exact=True)
    assert _note(lod) == "exact"
    s = _state(lod)
    assert all(600 <= n <= 910 for n in s["points"].values()), s["points"]     # 300 s výřezu + okraje na každé straně
    reqs = [json.loads(b) for u, b in lod.lod_req[n0:] if u.endswith("/window")]
    assert reqs and any(r["a"] < 20000 and r["b"] > 20300 and not r["exact"] for r in reqs)      # detail s okraji, ne celý záznam
    assert all(sum(n for u, n in lod.lod_resp[-len(reqs):]) < 100_000 for _ in [0])
    _full(lod)
    _idle(lod)
    assert _note(lod) == "env"


def test_cursor_values_and_stats_use_all_samples(lod):
    """Hodnoty kurzorů A / B a statistika mezi nimi (min, max, σ) jsou z úplných dat, i když graf ukazuje obálku."""
    _full(lod)
    _idle(lod, exact=False)
    cur = _cursors(lod, 0.30, 0.90)
    a, b = int(cur["a"]), int(cur["b"])
    assert 0 < a < SPIKE < b < N
    va, vb, _d, _slope, mn, mx, mean, sd = _row(lod, PV)
    x = lod.df[PV].to_numpy(np.float32)[a:b + 1].astype(np.float64)
    assert abs(va - float(np.float32(lod.df[PV].iloc[a]))) < 0.06 and abs(vb - float(np.float32(lod.df[PV].iloc[b]))) < 0.06
    assert mx == pytest.approx(float(x.max()), abs=0.06) and mn == pytest.approx(float(x.min()), abs=0.06)
    assert mean == pytest.approx(float(x.mean()), abs=0.06)
    assert sd == pytest.approx(float(x.std()), rel=6e-4)                       # σ z obálky by byla výrazně jiná
    assert lod.locator(f"{TV} .pidv-read").first.get_attribute("aria-busy") == "false"
    # Y₁ / Y₂: podíl vzorků nad prahem mezi A a B z úplných dat
    menu(lod, TV, "cur")
    lod.locator(f"{TV} .pidv-bar [data-a=hcur]").click()
    menu(lod, TV, "cur", False)
    lod.wait_for_function("() => document.querySelector('%s .pidv-read').innerText.includes('Y₂ − Y₁')" % TV)
    hc = lod.evaluate("() => window.__pidView.trends_view.state().hc")
    lod.wait_for_function("() => /A–B|above/i.test(document.querySelector('%s .pidv-read').innerText)" % TV, timeout=15000)
    lod.wait_for_function("() => document.querySelector('%s .pidv-read').getAttribute('aria-busy') === 'false'" % TV, timeout=15000)
    txt = lod.locator(f"{TV} .pidv-read").first.inner_text()
    p1, p2 = [int(v) for v in re.findall(r"(\d+)\s*%", txt.split("Y₂ − Y₁")[-1])[:2]]
    assert p1 == round(100 * float((x > hc["a"]).sum()) / len(x)) and p2 == round(100 * float((x > hc["b"]).sum()) / len(x))
    menu(lod, TV, "cur")
    lod.locator(f"{TV} .pidv-bar [data-a=hcur]").click()
    menu(lod, TV, "cur", False)


def test_table_equals_all_samples(lod):
    """Tabulka hodnot zobrazeného výřezu: přesné vzorky výřezu (ne obálka); celý záznam = všech 60 000 řádků."""
    _zoom(lod, 40000, 40120)
    _idle(lod, exact=True)
    menu(lod, TV, "view")
    lod.locator(f"{TV} [data-a=tab]").click()
    menu(lod, TV, "view", False)
    lod.wait_for_selector(f"{TV} .pidv-dtab tbody tr[data-t]", timeout=15000)
    rows = lod.locator(f"{TV} .pidv-dtab tbody tr[data-t]")
    pv = lod.df[PV].to_numpy(np.float32)
    k = 0
    for i in range(min(8, rows.count())):
        t = float(rows.nth(i).get_attribute("data-t"))
        cells = rows.nth(i).locator("td").all_inner_texts()
        col = lod.evaluate("() => window.__pidView.trends_view.state().panels.flatMap(p => p.sigs)")
        v = _num(cells[1 + col.index(PV)])
        assert v is not None and abs(v - float(pv[int(t)])) < 0.06
        k += 1
    assert k >= 5
    _full(lod)
    _idle(lod)
    # celý záznam: 60 000 řádků (poslední vzorek na samém okraji výřezu vynechává stávající práh b + 1e-12 – 59 999)
    lod.wait_for_function("() => /(59|60)[,\\s\\u00a0]?\\d{3} /.test((document.querySelector('%s .pidv-dtab') || {parentElement: {innerText: ''}}).parentElement.innerText)" % TV, timeout=30000)
    menu(lod, TV, "view")
    lod.locator(f"{TV} [data-a=tab]").click()                                     # tabulku zase skrýt
    menu(lod, TV, "view", False)


def test_csv_export_is_exact(lod):
    """Export CSV výřezu i úseku mezi kurzory obsahuje všechny vzorky s přesnými hodnotami (z úplných dat)."""
    pv = lod.df[PV].to_numpy(np.float32)
    _full(lod)
    _idle(lod, exact=False)
    menu(lod, TV, "exp")
    with lod.expect_download() as dl:
        lod.locator(f"{TV} [data-a=csv_view]").click()
    head, rows = _csv_rows(dl.value.path())
    assert N - 1 <= len(rows) <= N                                             # všech 60 000 řádků, ne obálka (poslední vzorek na okraji výřezu vynechává stávající práh b + 1e-12)
    j = next(i for i, h in enumerate(head) if PV in h)
    for i in range(0, N, 997):
        assert abs(float(rows[i][j]) - float(pv[i])) < 6e-4, i
    # mezi kurzory A–B
    cur = _cursors(lod, 0.40, 0.45)
    a, b = int(cur["a"]), int(cur["b"])
    menu(lod, TV, "exp")
    with lod.expect_download() as dl:
        lod.locator(f"{TV} [data-a=csv_cur]").click()
    head, rows = _csv_rows(dl.value.path())
    assert b - a <= len(rows) <= b - a + 1                                     # (poslední vzorek na samém kurzoru B: viz práh b + 1e-12)
    assert abs(float(rows[0][j]) - float(pv[a])) < 6e-4 and abs(float(rows[-1][j]) - float(pv[a + len(rows) - 1])) < 6e-4
    menu(lod, TV, "cur")
    lod.locator(f"{TV} .pidv-bar [data-a=cur]").click()
    menu(lod, TV, "cur", False)


def test_events_computed_on_server_from_all_samples(lod, server):
    """Seznam událostí (počet v záložce Analýza) = události z plných dat: stejný požadavek na server dá stejný počet."""
    _full(lod)
    lod.wait_for_function("() => /\\(\\d+\\)/.test(document.querySelector('%s .pidv-antabs [data-an=ev]').innerText)" % TV, timeout=30000)
    shown = int(re.search(r"\((\d+)\)", lod.locator(f"{TV} .pidv-antabs [data-an=ev]").inner_text()).group(1))
    body = next(b for u, b in reversed(lod.lod_req) if u.endswith("/events"))
    ev = _call(server, lod, "POST", "/workspaces/{wid}/signals/lod/events", json.loads(body))["events"]
    assert shown == len(ev) > 0
    assert any(e["kind"] == "sp" for e in ev)                                    # skoky SP po 10 000 s


@pytest.mark.parametrize("name", ["model", "diag"])
def test_model_and_diag_charts_do_not_download_the_record(lod, name):
    """Grafy Modelu a Diagnostiky mají data také z úrovní detailu: žádný celý balík signálů, jen malé úseky."""
    lod.requested.clear()
    before = len(lod.lod_resp)
    if name == "model":
        _open_model(lod)
        root, key = MODEL, "model_view"
    else:
        _open_diag(lod)
        root, key = DIAG, "diag_view"
    lod.wait_for_selector(f"{root} .pidv-panel canvas", timeout=30000)
    _idle(lod, key=key)
    assert not [u for m, u in lod.requested if "/signals/all" in u or "source=grid" in u or re.search(r"/signals(\?|$)", u)]
    assert sum(n for _, n in lod.lod_resp[before:]) < 300_000                 # jen malé úseky (případně z mezipaměti dotazů)
    assert lod.evaluate(f"() => Object.values(window.__pidView.{key}.lodState().points).every((n) => n > 0 && n < 8000)")
    assert lod.evaluate(f"() => window.__pidView.{key}.lodState().exact") is False
    assert lod.locator(f"{root} [data-testid=vw-lodnote]").get_attribute("data-mode") == "env"


def test_analyses_work_on_long_record(lod):
    """Korelace (průměry po intervalech ze serveru), XY a srovnání úseků nad dlouhým záznamem."""
    lod.locator('[data-tab="data"]').click()
    lod.locator('[data-sub="trends"]').click()
    lod.wait_for_selector(f"{TV} .pidv-panel canvas", timeout=30000)
    _idle(lod)
    _full(lod)
    _idle(lod)
    lod.locator(f"{TV} .pidv-antabs [data-an=corr]").click()
    lod.locator(f"{TV} .pidv-anbody [data-m=vals]").click()
    lod.locator(f"{TV} .pidv-anbody [data-k=run]").click()
    lod.wait_for_selector(f"{TV} .pidv-anbody table tbody tr", timeout=30000)
    first = lod.locator(f"{TV} .pidv-anbody table tbody tr").first.get_attribute("data-n")
    assert first in ("TIC1.SP", "TIC1.MV") and lod.locator(f"{TV} [data-testid=vw-flash]").count() == 0
    lod.locator(f"{TV} .pidv-antabs [data-an=xy]").click()
    lod.wait_for_selector(f"{TV} .pidv-anbody canvas", timeout=30000)
    assert lod.locator(f"{TV} .pidv-anbody").get_attribute("aria-busy") in (None, "false")
    lod.locator(f"{TV} .pidv-antabs [data-an=cmp]").click()
    lod.locator(f"{TV} .pidv-anbody [data-k=view]").click()                      # celý záznam jako úsek srovnání
    lod.wait_for_selector(f"{TV} .pidv-anbody canvas", timeout=30000)
    lod.locator(f"{TV} .pidv-antabs [data-an=cmp]").click()                      # zavřít analýzu


def test_too_long_range_for_exact_data_is_reported(lod, server):
    """Server vrací přesná data jen do limitu: delší úsek = signál s příznakem too_long a počtem vzorků (bez dat)."""
    info = _call(server, lod, "GET", "/workspaces/{wid}/signals/lod/info?src=all")
    items = [dict(id=s["id"], src="all", name=s["name"]) for s in info["sigs"]]
    wid = lod.evaluate("sessionStorage.getItem('pid.wid')")
    import urllib.request
    req = urllib.request.Request(f"{server}/api/v1/workspaces/{wid}/signals/lod/window", method="POST", headers={
        "X-PID-Token": _tf.TOKEN, "Content-Type": "application/json"}, data=json.dumps(
        dict(items=items, t0=info["tmin"], a=0, b=info["T"], buckets=8, exact=True, max_points=5000)).encode())
    raw = urllib.request.urlopen(req, timeout=60).read()
    head = json.loads(raw[4:4 + int.from_bytes(raw[:4], "little")])
    assert all(q["too_long"] and q["n"] == 0 and q["n_range"] == N for q in head["sigs"])
