"""
TICKET-045 v prohlížeči: na obrazovce je jen zvolený jazyk. Server dostane umělý jazyk `xx` – texty z en.json s písmeny
vratně nahrazenými řečtinou a cyrilicí, čísla s desetinnou čárkou. Co po přepnutí zůstane latinkou a není to název signálu, jednotka nebo označení
z manuálu, je text napsaný natvrdo a nepřeložil by se do žádného jazyka; číslo
s tečkou vzniklo bez ohledu na jazyk. Potřebuje sestavené UI (npm run build).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402
import test_frontend_help as _tfh  # noqa: E402

TOKEN = _tf.TOKEN
page, prepared = _tf.page, _tfh.prepared                # prohlížeč; ukázková data, dvě smyčky s modelem

_LOW = {chr(97 + i): chr(0x03B1 + i) if i < 25 else "ж" for i in range(26)}
_UP = {chr(65 + i): chr(0x0410 + i) for i in range(26)}
TO_XX = str.maketrans({**_LOW, **_UP})
FROM_XX = str.maketrans({v: k for k, v in {**_LOW, **_UP}.items()})
_CODE = re.compile(r"(\{[^{}]*\}|</?[a-z][^<>]*>|&[a-z#0-9]+;|\]\([^)]*\))")      # zástupné, značky HTML, odkazy

# latinkou správně: názvy signálů a parametrů bloků, výrobky, jednotky, zkratky a názvy jazyků
WORDS = """LIC101 FI100 Inflow Time demo csv PID Tools PIDConL PIDConLs APL PCS STEP TIA CONT_C FB41 PID_Compact Siemens ISA FIT NRMSE
ACF CCF SIMC IMC AMIGO MIGO OPT AUTO MAN CSV PNG UTC English Čeština Pseudo min rad max Min Max Tag auto Backspace Ctrl NormPV
NormMV High Low DiffGain SampleTime PropFacSP DiffFbk DeadBand DbMode PVFilt MVRate SPRate ConZone SmithModelTimLag SmithModelGain
SmithModelDeadti DeadTime LagTime Lag Lead Mul04 Add04 PV0 MV0 Gain1 Gain3 Portal opc tcp host RGA APC GainSched POS bar cont inf
isa_ideal pcs7_pidconl siemens_cont_c siemens_pid_compact deadband deadband_mode pv_filter mv_rate sp_rate con_zone
Gain IAE TdFiltRatio PropWeight mv_lo mv_hi MV_Lo MV_Hi""".split()
SIGNAL = re.compile(r"\b[A-Z]+\d+\.[A-Za-z]+|\b[PI]\d[DIZ]*\b|\b(?:In|TI|TD|MV|PV|Tp)\d\b")   # LIC101.PV, kódy modelů P1D, vstupy a body In2, TI1
VERSION = re.compile(r"\b\d+\.\d+\.\d+(?:b\d+)?\b|\bV\d+\.\d+")                             # 4.0.0b6, V9.1
DOT = re.compile(r"\d\.\d")
INTL = ("#data-preview", "#stats")              # tabulky, které formátuje prohlížeč (toLocaleString) – umělý jazyk nezná, skutečné ano
LATIN = re.compile(r"[A-Za-zÀ-ž_][A-Za-zÀ-ž0-9_]{2,}")

GRAB = r"""() => {
  const out = [], where = (e) => { for (let x = e, d = ''; x; x = x.parentElement) { if (x.dataset?.testid) return '#' + x.dataset.testid + d; d = ' ' + x.tagName.toLowerCase() + d; } return ''; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const n = w.currentNode;
    if (n.nodeType === 3) { const p = n.parentElement; if (p && !['SCRIPT', 'STYLE'].includes(p.tagName) && n.data.trim()) out.push([n.data.trim(), where(p)]); continue; }
    for (const a of ['title', 'aria-label', 'placeholder', 'alt', 'label']) { const t = n.getAttribute(a); if (t && t.trim()) out.push([t.trim(), where(n) + '@' + a]); }
  }
  return out;
}"""


def _xx(text):
    return "".join(p if _CODE.fullmatch(p) else re.sub(r"(?<=\d)\.(?=\d)", ",", p.translate(TO_XX)) for p in _CODE.split(text))


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """Server z kopie balíčku, ve které je navíc jazyk `xx` (načtou ho i procesy úloh)."""
    if not os.path.exists(_tf.UI):
        pytest.skip("rozhraní není sestavené (cd frontend && npm run build)")
    root = tmp_path_factory.mktemp("xx")
    for d in ("pidtools", "static"):
        shutil.copytree(os.path.join(_tf.ROOT, d), root / d, ignore=shutil.ignore_patterns("__pycache__"))
    en = json.loads((root / "pidtools/i18n/en.json").read_text(encoding="utf-8"))
    xx = {k: v if k.startswith("_") else _xx(v) for k, v in en.items()} | {"_lang_name": "Pseudo", "_decimal": ","}
    (root / "pidtools/i18n/xx.json").write_text(json.dumps(xx, ensure_ascii=False), encoding="utf-8")
    port = _tf._free_port()
    env = dict(os.environ, PIDTOOLS_CONTROLLERS_DIR=str(tmp_path_factory.mktemp("controllers")))
    p = subprocess.Popen([sys.executable, "-m", "pidtools.api", "--port", str(port), "--token", TOKEN], cwd=root, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/health", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield url
    p.terminate()
    p.wait(10)


@pytest.fixture(scope="module")
def pg(prepared):
    prepared.evaluate("localStorage.setItem('pid.lang', JSON.stringify('xx'))")
    prepared.reload(wait_until="networkidle")
    prepared.wait_for_selector('[data-testid="api-ok"]', timeout=20000)
    return prepared


@pytest.fixture(autouse=True)
def _no_dialog(pg):
    """Dialog, který by zbyl otevřený po neúspěšném testu, by shodil i ty další."""
    pg.keyboard.press("Escape")


def _foreign(text):
    return [w for w in LATIN.findall(SIGNAL.sub("", text)) if w not in WORDS]


def _check(pg, *views):
    """Projde obrazovky [(název, akce)] a vrátí texty, které nejsou v jazyce xx."""
    bad, n = {}, 0
    for name, act in views:
        act()
        pg.wait_for_load_state("networkidle")
        pg.evaluate("() => document.querySelectorAll('main details:not([open]), aside details:not([open])').forEach((d) => { d.open = true; })")
        pg.wait_for_timeout(120)
        for text, where in pg.evaluate(GRAB):
            n += 1
            if _foreign(text) or (DOT.search(VERSION.sub("", text)) and not where.startswith(INTL)):
                bad.setdefault(text[:160], f"{name}: {where}")
    assert n > 150, "obrazovky jsou prázdné, test by nic nezkontroloval"
    assert not bad, json.dumps(bad, indent=1, ensure_ascii=False)


def _click(pg, sel):
    return lambda: pg.locator(sel).first.click()


def _tid(pg, *ids):
    return lambda: [pg.locator(f'[data-testid="{i}"]').first.click() for i in ids]


def _tab(pg, tab, sub=None):
    def go():
        pg.locator(f'[data-tab="{tab}"]').click()
        if sub:
            pg.locator(f'[data-sub="{sub}"]').click()
    return go


def test_main_tabs(pg):
    diag = lambda v: lambda: (_tab(pg, "data", "diag")(), pg.locator(f'[data-testid="diag-sub"] [data-value="{v}"]').click())  # noqa: E731
    _check(pg, *[(t, _tab(pg, t)) for t in ("model", "tuning", "live", "project")],
           *[(s, _tab(pg, "data", s)) for s in ("sources", "trends", "quality")],
           *[(s, diag(s)) for s in ("diag-all", "diag-detail")])


def test_guide(pg):
    _check(pg, *[(f"průvodce {t}", lambda t=t: (pg.keyboard.press("Escape"), _tab(pg, t)(), _tid(pg, "help-btn")())) for t in _tfh.TABS],
           *[(f"průvodce {g}", _tid(pg, f"guide-tab-{g}")) for g in ("checklist", "tables", "glossary")])
    pg.keyboard.press("Escape")


def test_tuning_methods_and_views(pg):
    _tab(pg, "tuning")()
    _check(pg, *[(m, lambda m=m: pg.select_option('[data-testid="method"]', m)) for m in ("OPT", "AVG", "SIMC")],
           ("návrh", _tid(pg, "calc")),
           *[(v, _click(pg, f'[data-testid="tun-view"] [data-value="{v}"]'))
             for v in pg.eval_on_selector_all('[data-testid="tun-view"] button', "e => e.map((x) => x.dataset.value)")])


def test_apc(pg):
    _tab(pg, "apc")()
    _check(pg, *[(t, lambda t=t: (_tid(pg, f"apc-tech-{t}")(), pg.wait_for_selector(f'[data-testid="apc-{t}"]'))) for t in _tfh.APC_TECHS])


def test_error_messages(pg):
    """Odmítnutý požadavek, pád serveru a výpadek spojení: hlášení je v jazyce uživatele."""
    en = json.loads(open(os.path.join(_tf.ROOT, "pidtools/i18n/en.json"), encoding="utf-8").read())
    body = lambda detail, key: json.dumps({"detail": detail, "message": _xx(en[key])})  # noqa: E731
    cases = [("api_internal", lambda r: r.fulfill(status=500, content_type="application/json", body=body("internal error", "api_internal"))),
             ("pub_busy", lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail": "pub_busy"}')),
             ("api_offline", lambda r: r.abort())]
    _tab(pg, "model")()
    for key, handle in cases:
        pg.route("**/identify", handle)
        pg.locator('[data-testid="identify"]').click()
        pg.locator("aside.side .err", has_text=_xx(en[key])).first.wait_for(timeout=5000)
        pg.unroute("**/identify")
        pg.reload(wait_until="networkidle")


def test_settings_and_controllers(pg):
    ctl = pg.server + "/api/v1/controllers"
    ids = [c["id"] for c in json.loads(urllib.request.urlopen(urllib.request.Request(ctl, headers={"X-PID-Token": TOKEN})).read())]
    pg.locator('[data-testid="settings"] summary').click()
    pg.locator('[data-testid="open-settings"]').click()
    _check(pg, *[(s, _tid(pg, f"settings-nav-{s}")) for s in _tfh.APP_SECTIONS], ("regulátory", _tid(pg, "settings-nav-controllers")),
           *[(i, _tid(pg, f"rg-item-{i}")) for i in ids],
           *[(t, _tid(pg, f"rg-tab-{t}")) for t in ("fn", "io", "test")], ("editor", _tid(pg, "rg-make-custom")))


def test_no_page_errors(pg):
    assert not pg.errors, pg.errors
