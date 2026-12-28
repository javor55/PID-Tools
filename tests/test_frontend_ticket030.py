"""
TICKET-030: kontrast textů ≥ 4,5 : 1 ve všech záložkách a obou vzhledech, změřený v prohlížeči (sonda `contrast.py`).
Potřebuje sestavené UI (cd frontend && npm run build).
"""
import json
import time
import urllib.request

import pytest

pytest.importorskip("playwright.sync_api")
import contrast  # noqa: E402
import test_frontend as _tf  # noqa: E402
from chartmenu import menu  # noqa: E402

TOKEN = _tf.TOKEN
server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče
B = "/api/v1/workspaces/{wid}"
THEMES = ("light", "dark")


def _call(pg, method, path, body=None):
    wid = pg.evaluate("sessionStorage.getItem('pid.wid')")
    req = urllib.request.Request(pg.server + path.format(wid=wid), method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-PID-Token": TOKEN, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b"null")


def _tab(pg, tab, sub=None):
    pg.locator(f'[data-tab="{tab}"]').click()
    if sub:
        pg.locator(f'[data-sub="{sub}"]').click()
    pg.wait_for_function("() => !document.querySelector('[data-testid=\"qs-skeleton\"]')", timeout=30000)
    pg.wait_for_load_state("networkidle")
    more = pg.locator('[data-testid="side-expand"]')
    if more.count():
        more.click()                                     # rozbalit karty pravého panelu
        pg.wait_for_load_state("networkidle")


@pytest.fixture
def measure(page):
    """Změří aktuální pohled v obou vzhledech; na konci testu vypíše vše pod mezí najednou."""
    bad = []

    def run(name):
        for theme in THEMES:
            contrast.theme(page, theme)
            n, low = contrast.low(page)
            print(name, theme, n)
            assert n > 20, (name, theme, n)
            bad.extend((name, theme, x["ratio"], x["fg"], x["bg"], x["text"], x["el"]) for x in low)
    yield run
    contrast.theme(page, "light")
    assert not bad, f"{len(bad)} textů pod 4,5 : 1\n" + "\n".join(" | ".join(map(str, x)) for x in bad)


def test_start(page, measure):
    _tab(page, "model")
    page.wait_for_selector('[data-testid="start-screen"]')
    measure("Start")
    _tab(page, "data", "sources")
    measure("Zdroje bez dat")
    _tab(page, "data", "quality")
    measure("Kvalita bez dat")


@pytest.fixture(scope="module")
def ready(page):
    """Ukázka s modelem všech struktur a druhou smyčkou (kaskáda, rozvázání…), aby byly vidět i stavy a štítky."""
    _call(page, "POST", f"{B}/data/demo")
    _call(page, "PATCH", f"{B}/settings", {"chosen": ["P1D", "P2D", "I1D"]})
    j = _call(page, "POST", f"{B}/identify", {})
    end = time.time() + 90
    while _call(page, "GET", f"/api/v1/jobs/{j['id']}")["state"] in ("queued", "running"):
        assert time.time() < end
        time.sleep(0.3)
    _call(page, "POST", f"{B}/loops", {"name": "FIC102", "pv": "FI100.Inflow", "mv": "LIC101.MV"})
    _call(page, "PUT", f"{B}/loops/active", {"index": 0})
    page.reload(wait_until="networkidle")
    page.wait_for_selector('[data-testid="api-ok"]', timeout=20000)
    return page


@pytest.mark.parametrize("sub", ["sources", "trends", "quality", "diag"])
def test_data(ready, measure, sub):
    _tab(ready, "data", sub)
    measure("Data " + sub)
    if sub == "diag":
        ready.locator('[data-testid="diag-sub"] button').nth(1).click()
        _tab(ready, "data")
        measure("Detail smyčky")


def test_all_loops_results(ready, measure):
    """Triáž a audit všech smyček: štítky verdiktů a stavů v tabulkách."""
    _tab(ready, "data", "diag")
    ready.locator('[data-testid="diag-sub"] button').nth(0).click()
    ready.locator('[data-testid="tri-run"]').click()
    ready.wait_for_selector('.vtile', timeout=60000)
    ready.locator('[data-testid="audit-run"]').click()
    ready.wait_for_load_state("networkidle")
    ready.wait_for_function("() => !document.querySelector('[data-testid=\"audit-run\"]').disabled", timeout=60000)
    measure("Všechny smyčky, výsledky")


def test_help_toasts_and_drop(ready, measure):
    """Bublina nápovědy, hlášení a plocha pro přetažený soubor."""
    _tab(ready, "tuning")
    ready.locator(".qm").first.click()
    ready.evaluate("""() => { const d = new DataTransfer(); d.items.add(new File(['x'], 'a.csv'));
      for (const t of ['dragenter', 'dragover', 'drop', 'dragenter'])
        document.body.dispatchEvent(new DragEvent(t, { bubbles: true, cancelable: true, dataTransfer: d })); }""")
    ready.wait_for_selector('[data-testid="toast-err"]')
    ready.wait_for_selector('[data-testid="page-drop"]')
    measure("Bublina, hlášení, přetažení")
    ready.evaluate("""() => { const d = new DataTransfer(); d.items.add(new File(['x'], 'a.csv'));
      document.body.dispatchEvent(new DragEvent('dragleave', { bubbles: true, dataTransfer: d })); }""")
    ready.locator('[data-testid="toast-close"]').click()


def test_viewer_cursors(ready, measure):
    """Trendy s kurzory A / B a Y₁ / Y₂: tabulka odečtu a štítky na plátně."""
    _tab(ready, "data", "trends")
    root = '[data-testid="trd-viewer"]'
    for what in ("cur", "hcur"):
        menu(ready, root, "cur")
        item = ready.locator(f'{root} [data-testid="vw-menu"] [data-a="{what}"]')
        if item.get_attribute("aria-checked") == "false":
            item.click()
        menu(ready, root, "cur", False)
    ready.wait_for_selector(".pidv-rhead")
    measure("Trendy s kurzory")


def test_model(ready, measure):
    _tab(ready, "model", "ident")
    ready.locator('[data-testid="model-trend"] [data-testid="mw-track"]').first.wait_for(timeout=30000)
    for name in ("mode", "view", "cur", "exp"):
        menu(ready, '[data-testid="model-trend"]', name)
        measure(f"Model ident, nabídka {name}")
        menu(ready, '[data-testid="model-trend"]', name, False)
    for sub in ("validate", "residuals"):
        _tab(ready, "model", sub)
        measure("Model " + sub)


def test_tuning(ready, measure):
    _tab(ready, "tuning")
    for i, v in enumerate(("time", "freq", "all")):
        ready.locator('[data-testid="tun-view"] button').nth(i).click()
        ready.wait_for_load_state("networkidle")
        measure("Ladění " + v)
    ready.locator('[data-testid="tun-view"] button').nth(0).click()


def test_apc(ready, measure):
    _tab(ready, "apc")
    for t in ready.locator('[data-testid="apc-techs"] button').all():
        t.click()
        _tab(ready, "apc")
        measure("APC " + t.get_attribute("data-testid"))


def test_live_project_settings(ready, measure):
    _tab(ready, "live")
    measure("Živá simulace")
    _tab(ready, "project")
    measure("Projekt")
    ready.locator('[data-testid="settings"] summary').click()
    measure("Nabídka nastavení")
    ready.locator('[data-testid="open-settings"]').click()
    ready.wait_for_selector('[data-testid="settings-page"]')
    ready.wait_for_load_state("networkidle")
    for b in ready.locator('[data-testid="settings-page"] nav button').all():
        b.click()
        ready.wait_for_load_state("networkidle")
        measure("Nastavení " + b.inner_text())
    ready.locator('[data-testid="settings-back"]').click()
