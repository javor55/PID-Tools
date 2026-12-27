"""
Nahrání souboru v Data › Zdroje a smyčky: průběh a stav „zaneprázdněno“, server odpovídá i při zpracování souboru,
chybný soubor ukáže chybu a po nahrání se nenačítá totéž opakovaně. Potřebuje sestavené UI (cd frontend && npm run build).
"""
import re
import threading
import time
import urllib.request

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402

server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče

UP = '[data-testid="upload-status"]'

# kontrast textu stavu nahrávání proti nejbližšímu neprůhlednému pozadí a součin průhlednosti předků (změřeno v prohlížeči)
CONTRAST_JS = """() => {
  const el = document.querySelector('[data-testid=upload-text]');
  const rgb = (c) => c.match(/[\\d.]+/g).map(Number);
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  let bg = null, op = 1;
  for (let n = el; n; n = n.parentElement) {
    const cs = getComputedStyle(n);
    op *= Number(cs.opacity);
    const b = rgb(cs.backgroundColor);
    if (!bg && (b.length < 4 || b[3] === 1) && cs.backgroundColor !== 'rgba(0, 0, 0, 0)') bg = b;
  }
  const fg = rgb(getComputedStyle(el).color);
  const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
  return [(a + 0.05) / (b + 0.05), op];
}"""


def _czech_csv(rows, cols, start="2026-03-02 00:00:00"):
    """Export v českém formátu: středník, desetinná čárka, dd.mm.rrrr HH:MM:SS (jako historian)."""
    rng = np.random.default_rng(5)
    t = pd.date_range(start, periods=rows, freq="s")
    df = pd.DataFrame(rng.normal(50, 5, (rows, cols)).round(3), columns=[f"TIC{200 + i // 3}.{('PV', 'SP', 'MV')[i % 3]}" for i in range(cols)])
    df.insert(0, "Čas", t.strftime("%d.%m.%Y %H:%M:%S"))
    return df.to_csv(sep=";", decimal=",", index=False).encode("utf-8")


def _open(pg):
    pg.evaluate("() => { localStorage.setItem('pid.tab', JSON.stringify('data')); localStorage.setItem('pid.lang', JSON.stringify('en')); }")
    pg.reload(wait_until="networkidle")
    pg.wait_for_selector('[data-testid="api-ok"]', timeout=20000)
    pg.locator('[data-sub="sources"]').click()
    pg.wait_for_selector('[data-testid="sources-main"]')


@pytest.fixture(scope="module")
def sources_page(page):
    _open(page)
    return page


def _pick(pg, name, raw):
    pg.set_input_files('[data-testid="src-add-file"]', {"name": name, "mimeType": "text/csv", "buffer": raw})


def test_progress_and_busy_state(sources_page):
    """Při nahrávání: „Uploading x %“ s ukazatelem a aria-busy na kartě, pak fáze zpracování; po dokončení vše zmizí."""
    pg = sources_page
    held = []

    def hold(route):
        held.append(1)
        pg.wait_for_timeout(1200)                           # požadavek se odešle se zpožděním (pomalá linka)
        route.continue_()
    pg.route(re.compile(r".*/sources\?name=slow\.csv.*"), hold)
    try:
        pg.evaluate("() => { window.__seen = []; new MutationObserver(() => { const e = document.querySelector('[data-testid=upload-status]');"
                    " if (e) window.__seen.push([e.dataset.stage, e.getAttribute('aria-busy'), e.innerText.trim(),"
                    " document.querySelector('[data-testid=src-files]').getAttribute('aria-busy')]); }).observe(document.body,"
                    " {subtree: true, childList: true, characterData: true, attributes: true}); }")
        _pick(pg, "slow.csv", _czech_csv(3000, 6))
        pg.wait_for_selector(UP)
        assert pg.locator(UP).get_attribute("aria-busy") == "true"
        assert pg.locator('[data-testid="src-files"]').get_attribute("aria-busy") == "true"
        assert re.fullmatch(r"Uploading slow\.csv: \d+ %", pg.locator('[data-testid="upload-text"]').inner_text())
        bar = pg.locator('[data-testid="upload-bar"]')
        assert bar.get_attribute("aria-label") == "File upload progress"
        assert bar.get_attribute("value") is not None
        pg.wait_for_timeout(500)                              # po 300 ms se obsah zaneprázdněné karty ztlumí – stav musí zůstat čitelný
        ratio, opacity = pg.evaluate(CONTRAST_JS)
        assert opacity == 1 and ratio >= 4.5, (ratio, opacity)
        pg.wait_for_selector('[data-testid="src-row-s1"]')
        pg.wait_for_selector(UP, state="detached")
        assert pg.locator('[data-testid="src-files"]').get_attribute("aria-busy") is None
        seen = pg.evaluate("window.__seen")
        stages = [s[0] for s in seen]
        assert stages[0] == "uploading" and any(s != "uploading" for s in stages)          # po odeslání fáze serveru
        assert all(s[1] == "true" for s in seen) and all(s[3] == "true" for s in seen)
    finally:
        pg.unroute(re.compile(r".*/sources\?name=slow\.csv.*"))
    assert held


def test_server_stays_responsive_while_processing(sources_page):
    """Během zpracování velkého souboru server odpovídá (dřív byla smyčka událostí zablokovaná celé zpracování)."""
    pg = sources_page
    raw = _czech_csv(60000, 40, "2026-03-04 00:00:00")           # ~20 MB: zpracování trvá přes půl sekundy
    lat, stop = [], threading.Event()

    def probe():
        while not stop.is_set():
            t = time.perf_counter()
            urllib.request.urlopen(pg.server + "/api/v1/health", timeout=30).read()
            lat.append((t, time.perf_counter() - t))
            time.sleep(0.03)
    pg.evaluate("() => { window.__txt = new Set(); new MutationObserver(() => { const e = document.querySelector('[data-testid=upload-text]');"
                " if (e) window.__txt.add(e.innerText.replace(/\\d+ %/, 'N %')); }).observe(document.body, {subtree: true, childList: true, characterData: true}); }")
    th = threading.Thread(target=probe, daemon=True)
    th.start()
    time.sleep(0.2)
    t0 = time.perf_counter()
    _pick(pg, "big.csv", raw)
    pg.wait_for_selector('[data-testid="src-row-s2"]', timeout=60000)
    t1 = time.perf_counter()
    stop.set()
    th.join(5)
    during = [d for t, d in lat if t0 <= t <= t1]
    assert len(during) >= 3, (len(during), t1 - t0)                # soubor se opravdu zpracovával po dobu měření
    assert max(during) < 0.4, max(during)
    texts = set(pg.evaluate("[...window.__txt]"))
    assert any(re.match(r"^(Reading big\.csv|Detecting the time axis|Preparing loops)", t) for t in texts), texts      # fáze serveru


def test_bad_file_shows_error(sources_page):
    pg = sources_page
    n = pg.locator('[data-testid="src-table"] tbody tr').count()
    pg.set_input_files('[data-testid="src-add-file"]', {"name": "broken.xlsx", "mimeType": "application/octet-stream", "buffer": b"not a workbook"})
    pg.wait_for_selector('[data-testid="src-err"]')
    assert "broken.xlsx" in pg.locator('[data-testid="src-err"]').inner_text()
    pg.wait_for_selector(UP, state="detached")
    assert pg.locator('[data-testid="src-files"]').get_attribute("aria-busy") is None
    assert pg.locator('[data-testid="src-table"] tbody tr').count() == n                     # nic se nepřidalo


def test_no_request_storm_after_upload(sources_page):
    """Po nahrání se každý dotaz načte jednou (dřív 3–4× zdroje, smyčky, mapování) a dotazování na fázi skončí."""
    pg = sources_page
    pg.wait_for_load_state("networkidle")
    pg.requested.clear()
    _pick(pg, "storm.csv", _czech_csv(800, 5, "2026-03-05 00:00:00"))
    pg.wait_for_selector('[data-testid="src-row-s3"]')
    pg.wait_for_load_state("networkidle")
    time.sleep(1.0)
    paths = [(m, re.sub(r"^/workspaces/[^/]+", "", u.split("/api/v1", 1)[1].split("?")[0]) or "/") for m, u in pg.requested if "/api/v1/" in u]
    assert ("POST", "/sources") in paths
    gets: dict[str, int] = {}
    for m, path in paths:
        if m == "GET" and not path.startswith("/uploads/"):
            gets[path] = gets.get(path, 0) + 1
    for path in ("/triage", "/undo", "/layout", "/guide/status"):
        assert gets.get(path, 0) <= 1, (path, gets)
    for path in ("/sources", "/loops", "/loops/mappings"):    # dva pohledy čtou tutéž cestu pod různými klíči dotazu
        assert gets.get(path, 0) <= 2, (path, gets)
    assert gets.get("/", 0) <= 2, gets             # prostor: zneplatnění + obnovení při připojení pohledů po načtení dat
    assert sum(n for p, n in gets.items() if p != "/save-state") <= 15, gets
    polls = len([1 for m, p in paths if p.startswith("/uploads/")])
    time.sleep(1.0)
    assert len([1 for _m, u in pg.requested if "/api/v1/uploads/" in u]) == polls          # dotazování na fázi skončilo
