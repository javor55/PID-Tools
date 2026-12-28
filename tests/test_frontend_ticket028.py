"""
TICKET-028 a 029 v prohlížeči.
028: soubor puštěný kamkoli na stránku nikdy neotevře prohlížeč místo aplikace; v Datech a na Startu se načte, jinde se
ukáže hlášení. Tažení i puštění jde z prohlížeče (protokol CDP) a kontroluje se, že stránka obě události převzala: bez
toho okno s rozhraním soubor otevře (prohlížeč bez okna, ve kterém test běží, stránku neopustí nikdy).
029: nápověda „pokročilá struktura“ v Ladění jmenuje jen struktury, které APC u téže smyčky doporučuje.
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


def _call(pg, method, path, body=None):
    wid = pg.evaluate("sessionStorage.getItem('pid.wid')")
    req = urllib.request.Request(pg.server + path.format(wid=wid), method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-PID-Token": TOKEN, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b"null")


def _sources(pg):
    return [s["name"] for s in _call(pg, "GET", f"{B}/sources")["sources"]]


def _until(f, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        v = f()
        if v:
            return v
        time.sleep(0.1)
    raise AssertionError(f"timeout, poslední stav: {f()}")


@pytest.fixture(scope="module")
def csv(tmp_path_factory):
    """Soubor daného jména se záznamem jedné smyčky (skok MV po 60 s)."""
    d = tmp_path_factory.mktemp("drop")

    def make(name):
        rows = ["time;PIC1.PV;PIC1.MV;PIC1.SP"] + [f"{i};{50 + min(max(i - 63, 0), 60) / 10};{40 if i < 60 else 50};50" for i in range(400)]
        p = d / name
        p.write_text("\n".join(rows))
        return str(p)
    return make


def _drag(pg, paths, x=500, y=450, drop=True):
    """Tažení souborů z počítače nad stránku a (volitelně) puštění."""
    pg.evaluate("""() => { if (window.__dd) { window.__dd.length = 0; return; }
      window.__dd = []; for (const t of ['dragenter', 'dragover', 'drop']) window.addEventListener(t, (e) => window.__dd.push([t, e.defaultPrevented])); }""")
    cdp = pg.context.new_cdp_session(pg)
    data = {"items": [], "files": paths, "dragOperationsMask": 1}
    for t in ("dragEnter", "dragOver") + (("drop",) if drop else ()):
        cdp.send("Input.dispatchDragEvent", {"type": t, "x": x, "y": y, "data": data})
    return cdp


def _here(pg):
    seen = pg.evaluate("window.__dd")
    assert seen and seen[-1][0] == "drop" and all(ok for _, ok in seen), seen
    assert pg.url.startswith(pg.server), pg.url             # stránka se nezměnila na soubor
    assert pg.locator('[data-testid="api-ok"]').count() == 1


def _toast(pg, kind, text):
    t = pg.locator(f'[data-testid="toast-{kind}"]', has_text=text)
    t.first.wait_for(timeout=20000)
    t.first.locator('[data-testid="toast-close"]').click()


def test_start_loads_several_files(page, csv):
    """Start slibuje „i více souborů najednou“: puštění mimo rámeček načte všechny."""
    page.locator('[data-tab="model"]').click()
    page.wait_for_selector('[data-testid="start-screen"]')
    _drag(page, [csv("a.csv"), csv("b.csv")], x=40, y=870)
    _until(lambda: _sources(page) == ["a.csv", "b.csv"])
    _here(page)
    page.wait_for_selector('[data-testid="start-screen"]', state="detached", timeout=20000)


@pytest.mark.parametrize("sub", ["sources", "trends", "quality", "diag"])
def test_data_adds_file(page, csv, sub):
    """V Datech se soubor přidá vedle stávajících a smyčka zůstane, jak byla."""
    page.locator('[data-tab="data"]').click()
    page.locator(f'[data-sub="{sub}"]').click()
    page.wait_for_load_state("networkidle")
    before, loop = _sources(page), _call(page, "GET", f"{B}/loops/0/mapping")
    name = f"{sub}.csv"
    cdp = _drag(page, [csv(name)], drop=False)
    assert page.locator('[data-testid="page-drop"]').get_attribute("data-loads") == "true"
    cdp.send("Input.dispatchDragEvent", {"type": "drop", "x": 500, "y": 450,
                                         "data": {"items": [], "files": [csv(name)], "dragOperationsMask": 1}})
    _until(lambda: _sources(page) == before + [name])        # právě jednou, i když karta Soubory má vlastní plochu
    _here(page)
    assert page.locator('[data-testid="page-drop"]').count() == 0
    assert _call(page, "GET", f"{B}/loops/0/mapping") == loop


def test_data_refuses_other_type(page, csv):
    page.locator('[data-tab="data"]').click()
    page.locator('[data-sub="trends"]').click()
    # puštění ve chvíli, kdy se Trendy teprve kreslí, může přijít na právě odstraněný prvek a ztratit se
    page.locator('[data-testid="trends-main"] canvas').first.wait_for()
    page.wait_for_load_state("networkidle")
    before = _sources(page)
    _drag(page, [csv("obrazek.png")])
    _toast(page, "err", "obrazek.png")
    _here(page)
    assert _sources(page) == before


@pytest.mark.parametrize("tab", ["model", "tuning", "apc", "live", "project", "settings"])
def test_elsewhere_only_message(page, csv, tab):
    """Mimo Data se soubor nenačte ani neotevře; hlášení řekne, kam patří."""
    if tab == "settings":
        page.locator('[data-testid="settings"] summary').click()
        page.locator('[data-testid="open-settings"]').click()
        page.wait_for_selector('[data-testid="settings-page"]')
    else:
        page.locator(f'[data-tab="{tab}"]').click()
    page.wait_for_load_state("networkidle")
    before = _sources(page)
    _drag(page, [csv("jinde.csv")])
    _toast(page, "err", "Data tab")
    _here(page)
    assert _sources(page) == before
    if tab == "settings":
        page.locator('[data-testid="settings-back"]').click()


def test_tuning_hint_matches_apc(page):
    """Ukázka má integrační proces: dopředná vazba doporučená, Smithův prediktor a gain scheduling nevhodné."""
    _call(page, "POST", f"{B}/data/demo")
    _call(page, "PATCH", f"{B}/settings", {"chosen": ["I1D"]})
    j = _call(page, "POST", f"{B}/identify", {})
    _until(lambda: _call(page, "GET", f"/api/v1/jobs/{j['id']}")["state"] not in ("queued", "running"), 90)
    reco = {r["kind"]: r["status"] for r in _call(page, "GET", f"{B}/apc/recommend")}
    assert reco["ff"] == "rec" and reco["smith"] == reco["gainsched"] == "unsuitable"
    page.reload(wait_until="networkidle")
    page.locator('[data-tab="tuning"]').click()
    hint = page.locator('[data-testid="tun-apc-hint"]')
    hint.wait_for(timeout=30000)
    text = hint.inner_text()
    assert "Feedforward" in text and "Smith" not in text and "Gain" not in text, text
    hint.locator("button").click()
    page.wait_for_selector('[data-testid="apc-tech-ff"][aria-selected="true"]')


def test_overlay_does_not_stay(page, csv):
    """Tažení zrušené mimo stránku (Esc, puštění jinde): překryv zmizí nejpozději s prvním pohybem myši."""
    cdp = _drag(page, [csv("zruseno.csv")], drop=False)
    page.wait_for_selector('[data-testid="page-drop"]')
    cdp.send("Input.dispatchDragEvent", {"type": "dragCancel", "x": 0, "y": 0, "data": {"items": [], "dragOperationsMask": 1}})
    page.mouse.move(300, 300)
    page.wait_for_selector('[data-testid="page-drop"]', state="detached", timeout=5000)


def test_no_page_errors(page):
    assert page.errors == []
