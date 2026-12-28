"""
Výpočty pracovního prostoru v procesu úlohy (app.jobs): metoda se zavolá na odlehčené kopii (Workspace.lean)
a výsledek i změněný stav se vrátí; API ho po dokončení zapíše do prostoru (apply). Modul nesmí importovat pidtools.api:
proces úlohy by jinak při každém startu načítal i webový server.
"""
import inspect

from .. import core
from . import tuning as tun

STATE = ("fit", "unc", "cv")          # atributy prostoru, které výpočty mění (vedle nastavení)


def run(ws, method, args=(), kwargs=None, steps=1, progress=None):
    """
    ws.method(*args, **kwargs) → dict(result, state = {atribut: hodnota}, settings). Průběh: metody hlásí
    (index, kód) – převede se na podíl z `steps` kroků.
    """
    fn = getattr(ws, method)
    kw = dict(kwargs or {})
    if progress is not None and "progress" in inspect.signature(fn).parameters:
        def prog(i, c=""):
            progress(min(float(i) / max(steps, 1), 0.99), str(c))
        kw["progress"] = prog
    res = fn(*args, **kw)
    return dict(result=res, state={k: getattr(ws, k, None) for k in STATE}, settings=ws.settings)


MODEL_COST = ("P2D", "P1D", "I1D", "P0D", "I0D")       # od nejdelšího výpočtu: souběžné procesy pak skončí zhruba najednou


def identify_one(ws, code, progress=None):
    """Část úlohy identifikace: jeden model (běží ve vlastním procesu vedle ostatních modelů)."""
    if progress is not None:
        progress(0.0, code)
    return ws.identify_one(code)


def identify_parts(ws):
    """Zvolené modely v pořadí výpočtu."""
    return sorted(ws.id_settings().chosen, key=lambda c: MODEL_COST.index(c) if c in MODEL_COST else -1)


def identify_join(ws, order, parts):
    """Hotové modely → výsledek ve tvaru `run` (pro `apply`); modely zůstanou v pořadí výběru, ne výpočtu."""
    by = dict(zip(order, parts))
    res = ws.identify_join([by[c] for c in ws.id_settings().chosen])
    return dict(result=res, state={k: getattr(ws, k, None) for k in STATE}, settings=ws.settings)


def suggest(ws, method, tc=None):
    """Návrh ladění (dlouhá je jen optimalizace na scénáři)."""
    return ws.suggest(method, tc)


SCEN_ORDER = (3, 1, 0, 2)                             # od nejdelšího hledání: souběžné procesy pak skončí zhruba najednou


def suggest_parts(ws, method, tc=None):
    """Výchozí body optimalizace na scénáři v pořadí výpočtu; None = návrh se na části nedělí."""
    return list(SCEN_ORDER) if tun.splits(ws.request(method, tc)) else None


def suggest_part(ws, method, tc, i):
    return ws.suggest_part(method, tc, i)


def suggest_join(ws, method, tc, order, runs):
    """Výsledky hledání z bodů `order` → návrh, stejný jako z `suggest`."""
    by = dict(zip(order, runs))
    return core.scenario_best([by[i] for i in sorted(by)], ws.request(method, tc).ms)


def apply(ws, out):
    """Výsledek úlohy → pracovní prostor (stav a nastavení)."""
    for k, v in out["state"].items():
        setattr(ws, k, v)
    ws.settings = dict(out["settings"])
