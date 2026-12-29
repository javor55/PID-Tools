"""
TICKET-043 v prohlížeči: při každém čekání se na obrazovce něco hýbe a čekání vždy skončí.
Měří se skutečné animace (`document.getAnimations`) a běžící čas, ne jen přítomnost prvku. Úlohy se zdržují obsazením
obou míst serveru úlohami z jiného prostoru. Potřebuje sestavené UI (cd frontend && npm run build).
"""
import json
import re
import time
import urllib.request

import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402

TOKEN = _tf.TOKEN
server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče

MOVING = """(sel) => document.getAnimations().filter((a) => a.playState === 'running' && a.effect.target?.closest(sel)
  && a.effect.getTiming().iterations === Infinity).map((a) => a.animationName)"""


def _call(pg, method, path, body=None):
    req = urllib.request.Request(pg.server + "/api/v1" + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-PID-Token": TOKEN, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b"null")


def _ws(pg):
    return f"/workspaces/{pg.evaluate('sessionStorage.getItem(`pid.wid`)')}"


def _t(pg, testid):
    return pg.locator(f'[data-testid="{testid}"]')


def _open(pg, tab):
    pg.locator(f'[data-tab="{tab}"]').click()
    pg.wait_for_load_state("networkidle")


def _model(pg, *chosen):
    """Záložka Model s výběrem modelů, který se ještě nepočítal (stejný výpočet by server vrátil z paměti hned)."""
    _call(pg, "PATCH", _ws(pg) + "/settings", {"chosen": list(chosen)})
    pg.reload()
    _open(pg, "model")


def _idle(pg):
    pg.wait_for_function("() => !document.querySelector('[data-testid=\"job\"]')", timeout=60000)
    pg.wait_for_load_state("networkidle")


@pytest.fixture(scope="module")
def demo(page):
    """Ukázková data s modelem a pomalá optimalizace na scénáři."""
    w = _ws(page)
    _call(page, "POST", w + "/data/demo")
    _call(page, "PATCH", w + "/settings", {"chosen": ["P1D"]})
    j = _call(page, "POST", w + "/identify")
    while j["state"] in ("queued", "running"):
        time.sleep(0.1)
        j = _call(page, "GET", f"/jobs/{j['id']}")
    _call(page, "PATCH", w + "/settings", {"opt_target": "scen", "opt_crit": "IAE", "ctype": "PID", "chosen": ["P1D", "P2D"]})
    page.reload()
    page.wait_for_load_state("networkidle")
    return page


@pytest.fixture()
def full(demo):
    """Obě místa serveru obsadí dlouhé úlohy jiného prostoru; po testu se zruší."""
    w = f"/workspaces/{_call(demo, 'POST', '/workspaces')['id']}"
    _call(demo, "POST", w + "/data/demo")
    _call(demo, "PATCH", w + "/settings", {"chosen": ["P1D"]})
    j = _call(demo, "POST", w + "/identify")
    while _call(demo, "GET", f"/jobs/{j['id']}")["state"] in ("queued", "running"):
        time.sleep(0.1)
    _call(demo, "PATCH", w + "/settings", {"opt_target": "scen", "opt_crit": "IAE", "ctype": "PID"})
    ids = [_call(demo, "POST", w + "/tuning/suggest/job", {"method": "OPT", "tc": tc})["id"] for tc in (11.0, 12.0)]
    yield lambda: [_call(demo, "POST", f"/jobs/{i}/cancel") for i in ids]
    for i in ids:
        _call(demo, "POST", f"/jobs/{i}/cancel")


def _start_opt(pg):
    _open(pg, "tuning")
    _t(pg, "method").select_option("OPT")
    pg.wait_for_load_state("networkidle")
    _t(pg, "calc").click()


def test_button_and_status_bar_move(demo):
    pg = demo
    _start_opt(pg)
    btn, job = _t(pg, "calc"), _t(pg, "job")
    btn.locator('[data-testid="wait-spin"]').wait_for()
    assert "Calculating…" in btn.inner_text() and btn.is_disabled() and btn.get_attribute("aria-busy") == "true"
    assert "wait-spin" in pg.evaluate(MOVING, '[data-testid="calc"]')
    assert {"wait-spin", "qs-bar"} <= set(pg.evaluate(MOVING, '[data-testid="job"]'))
    assert "Optimization" in job.inner_text()
    # text čekání je na tlačítku čitelný (≥ 4,5 : 1), i když je tlačítko neaktivní
    c = btn.evaluate("""(b) => { const s = getComputedStyle(b); const lum = (t) => { const v = t.match(/[\\d.]+/g).slice(0, 3).map((x) => { x /= 255;
        return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
        const [a, d] = [lum(s.color), lum(s.backgroundColor)].sort((x, y) => y - x); return [(a + 0.05) / (d + 0.05), +s.opacity]; }""")
    assert c[0] >= 4.5 and c[1] == 1, c
    seen = set()
    for _ in range(25):                                       # jen dokud se čas nepohne: výpočet trvá asi 3 s a pak už není co zrušit
        if len(seen) >= 2:
            break
        seen.add(btn.locator('[data-testid="wait-time"]').inner_text())
        pg.wait_for_timeout(200)
    assert len(seen) >= 2 and all(re.fullmatch(r"\d+ s", x) for x in seen), seen
    job.locator("button").click()
    _idle(pg)
    assert btn.is_enabled() and _t(pg, "waiting").count() == 0


def test_busy_survives_tab_switch(demo):
    pg = demo
    _model(pg, "P1D", "P2D")
    _t(pg, "identify").click()
    _t(pg, "job").wait_for()
    _open(pg, "data")
    _open(pg, "model")
    assert _t(pg, "job").count() == 1                         # pořád se počítá
    assert _t(pg, "identify").is_disabled() and _t(pg, "ident-parts").count() == 1
    _idle(pg)
    assert _t(pg, "identify").is_enabled()


def test_waiting_in_queue(demo, full):
    pg = demo
    _start_opt(pg)
    for where in ("calc", "job"):                             # text se ukáže po 300 ms, každý prvek je počítá zvlášť
        pg.locator(f'[data-testid="{where}"]', has_text="Waiting in the queue").wait_for()
    assert _t(pg, "job").get_attribute("data-state") == "queued"
    assert pg.evaluate(MOVING, '[data-testid="job"]') == ["wait-spin"]            # pruh výpočtu se ve frontě nehýbe
    full()
    pg.wait_for_function("() => document.querySelector('[data-testid=\"calc\"]').innerText.includes('Calculating')")
    _t(pg, "job").locator("button").click()
    _idle(pg)


def test_refused_job_frees_the_button(demo):
    pg = demo
    _model(pg, "P0D", "P1D")
    pg.route("**/identify", lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail": "pub_busy"}'))
    try:
        _t(pg, "identify").click()
        pg.locator(".side-primary .err").wait_for()
        assert "busy" in pg.locator(".side-primary .err").inner_text() and "pub_busy" not in pg.locator("body").inner_text()
        assert _t(pg, "identify").is_enabled()
    finally:
        pg.unroute("**/identify")


def test_broken_stream_still_finishes(demo):
    """Proxy nebo výpadek sítě přeruší sledování průběhu: konec úlohy se zjistí dotazem na stav."""
    pg = demo
    _model(pg, "P2D", "I1D")
    pg.route("**/events", lambda r: r.abort())
    try:
        _t(pg, "identify").click()
        _t(pg, "job").wait_for()
        _idle(pg)
        assert _t(pg, "identify").is_enabled() and _t(pg, "toast-err").count() == 0
    finally:
        pg.unroute("**/events")


def test_lost_job_is_reported(demo):
    """Server úlohu nezná (restart): čekání skončí hlášením."""
    pg = demo
    _model(pg, "P2D", "P0D")
    pg.route("**/jobs/**", lambda r: r.fulfill(status=404, content_type="application/json", body='{"detail": "job not found"}'))
    try:
        _t(pg, "identify").click()
        _t(pg, "toast-err").first.wait_for()
        assert "connection to the calculation was lost" in _t(pg, "toast-err").first.inner_text()
        assert _t(pg, "identify").is_enabled() and _t(pg, "job").count() == 0
    finally:
        pg.unroute("**/jobs/**")
        for _ in range(_t(pg, "toast-close").count()):
            _t(pg, "toast-close").first.click()


def test_reduced_motion_keeps_the_time(demo):
    pg = demo
    pg.emulate_media(reduced_motion="reduce")
    try:
        _start_opt(pg)
        tm = _t(pg, "calc").locator('[data-testid="wait-time"]')
        tm.wait_for()
        assert pg.evaluate(MOVING, "body") == []
        first = tm.inner_text()
        pg.wait_for_timeout(1600)
        assert tm.inner_text() != first
        _t(pg, "job").locator("button").click()
        _idle(pg)
    finally:
        pg.emulate_media(reduced_motion="no-preference")


def test_loading_shows_skeleton_not_dots(demo):
    """Karty APC při načítání: kostra s animací, ne nehybné „…“."""
    pg = demo
    pg.route("**/apc/**", lambda r: None)                     # odpověď se zdrží, dokud se zachytávání nezruší
    try:
        pg.locator('[data-tab="apc"]').click()
        _t(pg, "qs-skeleton").first.wait_for()
        pg.wait_for_timeout(300)
        assert "qs-pulse" in pg.evaluate(MOVING, "body")
        assert not [x for x in pg.locator(".card").all_inner_texts() if x.strip() == "…"]
    finally:
        pg.unroute("**/apc/**")
    pg.wait_for_function("() => !document.querySelector('[data-testid=\"qs-skeleton\"]')")


def test_page_shows_spinner_before_app_loads(demo):
    pg = demo.context.new_page()
    try:
        pg.route("**/assets/*.js", lambda r: None)            # aplikace se ještě stahuje
        pg.goto(demo.server + "/", wait_until="commit")
        pg.locator(".boot").wait_for()
        assert pg.evaluate(MOVING, "body") == ["boot"]
    finally:
        pg.close()
    assert demo.locator(".boot").count() == 0


def test_no_errors(demo):
    assert demo.errors == []
