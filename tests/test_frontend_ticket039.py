"""
TICKET-039 v prohlížeči: rychlá druhá změna nesmí vrátit první, i když obnovená data ze serveru přijdou pozdě. Zpoždění
1,5 s mají odpovědi GET (jako na pomalé síti); kontroluje se stav na serveru, ne jen v rozhraní.
Potřebuje sestavené UI (cd frontend && npm run build).
"""
import json
import time
import urllib.request

import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402

TOKEN = _tf.TOKEN
server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče
B = "/api/v1/workspaces/{wid}"
DELAY = 1500
SLOW = """(d) => { if (!window.__f) window.__f = window.fetch;
  window.fetch = async (u, i) => { const r = await window.__f(u, i);
    if ((i?.method ?? 'GET') === 'GET' && String(u).includes('/api/v1/')) await new Promise((s) => setTimeout(s, d)); return r; }; }"""


def _call(server, page, method, path, body=None):
    wid = page.evaluate("sessionStorage.getItem('pid.wid')")
    req = urllib.request.Request(server + path.format(wid=wid), method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-PID-Token": TOKEN, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b"null")


def _until(f, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        v = f()
        if v:
            return v
        time.sleep(0.1)
    raise AssertionError(f"timeout, poslední stav: {f()}")


def _roles(server, page, i):
    r = _call(server, page, "GET", f"{B}/loops/{i}/mapping")["roles"]
    return {k: (r[k] or {}).get("column") for k in ("pv", "sp", "mv")}


@pytest.fixture(scope="module")
def ws(server, page):
    """Ukázková data; pomalé čtení si zapíná každý test sám."""
    page.locator('[data-tab="data"]').click()
    page.locator('[data-sub="sources"]').click()
    page.locator('[data-testid="src-demo"]').click()
    page.wait_for_selector('[data-testid="src-mv-0"]', timeout=30000)
    page.wait_for_load_state("networkidle")
    return server


@pytest.fixture
def slow(page):
    page.evaluate(SLOW, DELAY)
    yield
    page.evaluate("() => { if (window.__f) window.fetch = window.__f; }")
    page.wait_for_load_state("networkidle")


def test_two_quick_role_changes_are_both_saved(page, ws, slow):
    page.select_option('[data-testid="src-pv-0"]', label="FI100.Inflow")
    page.wait_for_timeout(120)
    # změna je vidět hned, ne až po zpožděné odpovědi
    assert page.locator('[data-testid="src-pv-0"]').input_value().endswith("FI100.Inflow")
    page.select_option('[data-testid="src-sp-0"]', "")
    _until(lambda: _roles(ws, page, 0) == {"pv": "FI100.Inflow", "sp": None, "mv": "LIC101.MV"})
    page.wait_for_timeout(2 * DELAY + 500)                       # doběhne obnovení: nic se nevrátí
    assert _roles(ws, page, 0) == {"pv": "FI100.Inflow", "sp": None, "mv": "LIC101.MV"}
    assert page.locator('[data-testid="src-pv-0"]').input_value().endswith("FI100.Inflow")
    assert page.locator('[data-testid="src-sp-0"]').input_value() == ""
    page.select_option('[data-testid="src-pv-0"]', label="LIC101.PV")
    page.select_option('[data-testid="src-sp-0"]', label="LIC101.SP")
    _until(lambda: _roles(ws, page, 0) == {"pv": "LIC101.PV", "sp": "LIC101.SP", "mv": "LIC101.MV"})


def test_rejected_change_is_reverted_and_reported(page, ws, slow):
    """Smyčka bez MV nejde uložit: výběr se vrátí, důvod je vidět a další změna se uloží."""
    page.select_option('[data-testid="src-mv-0"]', "")
    page.locator('[data-testid="src-loops-err"]').wait_for(timeout=10000)
    page.wait_for_function("() => document.querySelector('[data-testid=\"src-mv-0\"]').value.endsWith('LIC101.MV')", timeout=10000)
    page.select_option('[data-testid="src-sp-0"]', "")
    _until(lambda: _roles(ws, page, 0)["sp"] is None)
    page.locator('[data-testid="src-loops-err"]').wait_for(state="detached", timeout=10000)
    page.select_option('[data-testid="src-sp-0"]', label="LIC101.SP")
    _until(lambda: _roles(ws, page, 0)["sp"] == "LIC101.SP")


def test_new_loop_keeps_chosen_pv_when_mv_is_picked_at_once(page, ws, slow):
    src = _call(ws, page, "GET", B + "/sources")["sources"][0]["id"]
    page.locator(f'[data-testid="src-col-{src}-FI100.Inflow"]').click()
    page.select_option('[data-testid="src-assign-loop"]', "-1")
    page.locator('[data-testid="src-assign-pv"]').click()
    mv = page.locator('[data-testid="src-mv-1"]')
    mv.wait_for(timeout=30000)                                   # karta se objeví rovnou se správnou PV
    assert page.locator('[data-testid="src-pv-1"]').input_value().endswith("FI100.Inflow")
    page.select_option('[data-testid="src-mv-1"]', label="LIC101.SP")
    _until(lambda: _roles(ws, page, 1)["mv"] == "LIC101.SP")
    page.wait_for_timeout(2 * DELAY + 500)
    r = _roles(ws, page, 1)
    assert (r["pv"], r["mv"]) == ("FI100.Inflow", "LIC101.SP")
    assert _call(ws, page, "GET", B + "/loops")["active"] == 1


def _identified(page, ws):
    """Zpět na jednu smyčku a P1D model, aby šlo Ladění a karta regulátoru ze záznamu."""
    while len(_call(ws, page, "GET", B + "/loops")["loops"]) > 1:
        _call(ws, page, "DELETE", B + "/loops/1")
    _call(ws, page, "PATCH", B + "/settings", {"chosen": ["P1D", "I1D"]})
    j = _call(ws, page, "POST", B + "/identify", {})
    _until(lambda: _call(ws, page, "GET", f"/api/v1/jobs/{j['id']}")["state"] not in ("queued", "running"), 120)
    page.reload(wait_until="networkidle")
    page.wait_for_selector('[data-testid="api-ok"]', timeout=20000)


def _fill(page, testid, v):
    el = page.locator(f'[data-testid="{testid}"]')
    el.click()
    el.fill(str(v))
    el.press("Enter")


def test_scenario_quick_changes(page, ws):
    """Scénář: SP „z“ i „na“, potom amplituda a čas téže události hned po sobě."""
    _identified(page, ws)
    page.locator('[data-tab="tuning"]').click()
    page.locator('[data-testid="scen-sp0"]').wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.evaluate(SLOW, DELAY)
    _fill(page, "scen-sp0", 41)
    _fill(page, "scen-sp1", 47)
    _until(lambda: _call(ws, page, "GET", B + "/scenario")["sp_from_to"] == [41, 47])
    page.locator('[data-testid="scen-0-3"]').wait_for(timeout=30000)
    _fill(page, "scen-0-3", 7)
    _fill(page, "scen-0-4", 33)
    _until(lambda: _call(ws, page, "GET", B + "/scenario")["rows"][0][3:5] == [7, 33])
    page.wait_for_timeout(2 * DELAY)
    s = _call(ws, page, "GET", B + "/scenario")
    assert s["rows"][0][3:5] == [7, 33] and s["kind"] == "custom"
    # předvolba a hned přidaná událost: k událostem nové předvolby (dopočítá je server), ne té předchozí
    _call(ws, page, "PUT", B + "/scenario", {"kind": "in"})
    want = _call(ws, page, "GET", B + "/scenario")["rows"]
    _call(ws, page, "PUT", B + "/scenario", {"kind": "sp"})
    assert _call(ws, page, "GET", B + "/scenario")["rows"] != want
    page.reload(wait_until="networkidle")
    page.locator('[data-testid="scen-kind"]').wait_for(timeout=30000)
    page.evaluate(SLOW, DELAY)
    page.select_option('[data-testid="scen-kind"]', "in")
    page.locator('[data-testid="scen-add"]').click()
    s = _until(lambda: (lambda x: x if x["kind"] == "custom" else None)(_call(ws, page, "GET", B + "/scenario")))
    assert s["rows"][:-1] == want and s["rows"][-1][1] == "IN"
    # amplituda poruchy předvolby (ukládá se do nastavení) a hned její čas (událost)
    page.evaluate("() => { window.fetch = window.__f; }")
    _call(ws, page, "PUT", B + "/scenario", {"kind": "in"})
    page.reload(wait_until="networkidle")
    page.locator('[data-testid="scen-dv"]').wait_for(timeout=30000)
    page.evaluate(SLOW, DELAY)
    _fill(page, "scen-dv", 9)
    _fill(page, "scen-dv-t", 21)
    _until(lambda: [page.locator(f'[data-testid="{t}"]').input_value() for t in ("scen-dv", "scen-dv-t")] == ["9", "21"])
    row = lambda: _call(ws, page, "GET", B + "/scenario")["rows"][0]                      # noqa: E731
    _until(lambda: row()[1] == "IN" and row()[4] != want[0][4])
    unit = page.locator('[data-testid="scen-len-unit"]').input_value()
    assert row()[3] == 9 and row()[4] == 21 * {"s": 1, "min": 60, "h": 3600}[unit]
    page.evaluate("() => { window.fetch = window.__f; }")


def test_exclusion_and_record_controller_quick_changes(page, ws):
    """Model: dvě meze vyřazení dat a dva parametry regulátoru ze záznamu hned po sobě; úseky zůstanou."""
    _call(ws, page, "PATCH", B + "/settings", {"win_mode": "inputs"})
    _call(ws, page, "PUT", B + "/windows", {"wins": {"MV": [[100, 900]]}})
    page.reload(wait_until="networkidle")
    page.locator('[data-tab="model"]').click()
    box = page.locator('[data-testid="side-excl"]')
    box.wait_for(timeout=30000)
    if not box.locator('[aria-label="PV min"]').is_visible():
        box.locator("summary").first.click()
    page.wait_for_load_state("networkidle")
    page.evaluate(SLOW, DELAY)
    for name, v in (("PV min", 5), ("PV max", 95)):
        el = box.locator(f'[aria-label="{name}"]')
        el.fill(str(v))
        el.press("Enter")
    row = lambda: _call(ws, page, "GET", B + "/windows")["excl"][0][2:4]                 # noqa: E731
    _until(lambda: row() == [5, 95])
    page.wait_for_timeout(2 * DELAY)
    w = _call(ws, page, "GET", B + "/windows")
    assert row() == [5, 95] and w["wins"]["MV"] == [[100, 900]]
    page.evaluate("() => { window.fetch = window.__f; }")
    # regulátor ze záznamu (identifikace v uzavřené smyčce)
    _call(ws, page, "PATCH", B + "/settings", {"win_mode": "common", "id_mode": "cl"})
    page.reload(wait_until="networkidle")
    page.locator('[data-tab="model"]').click()
    page.locator('[data-testid="rec-Gain"]').wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.evaluate(SLOW, DELAY)
    _fill(page, "rec-Gain", 1.7)
    _fill(page, "rec-TI", 77)
    vals = lambda: _call(ws, page, "GET", B + "/tuning/record-set")["set"]["values"]      # noqa: E731
    _until(lambda: abs(vals()["Gain"] - 1.7) < 1e-9 and abs(vals()["TI"] - 77) < 1e-9)
    page.wait_for_timeout(2 * DELAY)
    assert (vals()["Gain"], vals()["TI"]) == (pytest.approx(1.7), pytest.approx(77))
    assert float(page.locator('[data-testid="rec-TI"]').input_value()) == 77
    page.evaluate("() => { window.fetch = window.__f; }")
