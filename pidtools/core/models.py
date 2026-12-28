"""
Struktury modelů procesu, simulace jejich odezvy a predikce PV z naměřených dat.

Všechny procesní veličiny PV, SP, MV jsou v % normovacího rozsahu (NormPV, NormMV),
takže zesílení procesu i Gain regulátoru jsou bezrozměrné (%/%).
Měřené poruchy zůstávají v inženýrských jednotkách.

Modely MV -> PV (všechny s dopravním zpožděním θ):
  P0D : K · e^(-θs)
  P1D : K · e^(-θs) / (T1 s + 1)
  P2D : K · e^(-θs) / ((T1 s + 1)(T2 s + 1))
  I0D : Ki · e^(-θs) / s
  I1D : Ki · e^(-θs) / (s (T1 s + 1))
Model poruchy -> PV má stejné struktury jako MV (DIST_STRUCTS): Kd · e^(-θd s) / ((Tp s + 1)(Tp2 s + 1)),
u integračních navíc · 1/s. Parametry poruchy pd = [Kd, Tp, θd, typ, Tp2]: typ 0 = podle procesu, 1 = samoregulační,
2 = integrační (viz dist_integ); Tp = 0 / Tp2 = 0 = bez dané setrvačnosti (P0D: obě 0, P1D: Tp2 = 0 …).
Starší záznam [Kd, Tp, θd] (případně s typem) platí dál – chybějící prvky = 0.
"""
import numpy as np

from .util import delay_split, lfilter, zoh_lags
from .util import lag as _lag

MODELS = {
    "P0D": dict(name="0th order (gain + dead time)", params=["K", "θ"], integ=False),
    "P1D": dict(name="1st order + dead time (FOPDT)", params=["K", "T1", "θ"], integ=False),
    "P2D": dict(name="2nd order + dead time (SOPDT)", params=["K", "T1", "T2", "θ"], integ=False),
    "I0D": dict(name="Integrating + dead time", params=["Ki", "θ"], integ=True),
    "I1D": dict(name="Integrating + 1st order + dead time", params=["Ki", "T1", "θ"], integ=True),
}
DIST_PARAMS = ["Kd", "Tp", "θd"]
DIST_STRUCTS = ("P0D", "P1D", "P2D", "I0D", "I1D")
# editovatelné parametry poruchy podle struktury: (název, index ve vektoru fitu d{j}_i: 0 Kd, 1 Tp, 2 θd, 3 Tp2)
DIST_FIELDS = {"P0D": [("Kd", 0), ("θd", 2)], "P1D": [("Kd", 0), ("Tp", 1), ("θd", 2)],
               "P2D": [("Kd", 0), ("Tp", 1), ("Tp2", 3), ("θd", 2)], "I0D": [("Kd", 0), ("θd", 2)],
               "I1D": [("Kd", 0), ("Tp", 1), ("θd", 2)]}


def pd_full(pd):
    """Parametry poruchy v plném tvaru [Kd, Tp, θd, typ, Tp2] (starší kratší záznam doplněný nulami)."""
    pd = [float(v) for v in pd] + [0.0] * (5 - len(pd))
    pd[3] = int(pd[3])
    return pd[:5]


def pd_z(pd):
    """Parametry poruchy → vektor fitu [Kd, Tp, θd, Tp2] (indexy d{j}_0 … d{j}_3)."""
    f = pd_full(pd)
    return [f[0], f[1], f[2], f[4]]


def dist_struct(integ, pd):
    """Struktura přenosu poruchy (jako u MV: P0D … I1D) z jejích parametrů."""
    f = pd_full(pd)
    n = int(f[1] > 0) + int(f[4] > 0)
    if dist_integ(integ, f):
        return "I0D" if n == 0 else "I1D"
    return ("P0D", "P1D", "P2D")[n]


def dist_setup(fixed, nd, dstruct=None, dkind=None, flat=()):
    """
    Nastavení fitu poruch: struktura každé poruchy (dstruct; None = 1. řád s typem dkind) → typy a zafixované
    parametry ve `fixed` (Tp / Tp2, které struktura nemá; porucha z `flat` s nulovým účinkem). Vrací typy poruch.
    """
    kinds = list(dkind or [0] * nd)
    for j in flat:
        fixed.update({f"d{j}_0": 0.0, f"d{j}_1": 0.0, f"d{j}_2": 0.0, f"d{j}_3": 0.0})
    for j in range(nd):
        st_ = dstruct[j] if dstruct is not None and j < len(dstruct) else None
        if st_:
            kinds[j], fx_ = struct_setup(st_)
            for i, v in fx_.items():
                fixed.setdefault(f"d{j}_{i}", v)
        else:
            fixed.setdefault(f"d{j}_3", 0.0)
    return kinds


def dist_starts(dist0, kd0, T0, theta_max):
    """
    Počáteční odhady parametrů poruch pro fit: rychlá porucha (dist0) a pomalá se zpožděním – cena v Tp / θd
    poruchy mívá lokální minima (fit z jediného startu uvízne na dolní mezi Tp).
    """
    if not len(kd0):
        return [dist0]
    slow = []
    for k in kd0:
        slow += [k, 2 * T0, theta_max / 3, T0 / 2]
    return [dist0, slow]


def order_dists(pdl, fixed):
    """2. řád poruchy: větší časová konstanta jako Tp (jako T1 ≥ T2 u P2D)."""
    for j, d in enumerate(pdl):
        if d[4] > d[1] and f"d{j}_1" not in fixed and f"d{j}_3" not in fixed:
            d[1], d[4] = d[4], d[1]


def struct_setup(struct):
    """Struktura poruchy → (typ 1/2, zafixované indexy vektoru fitu {i: 0.0}) – Tp / Tp2, které struktura nemá."""
    kind = 2 if struct.startswith("I") else 1
    fix = {}
    if struct in ("P0D", "I0D"):
        fix[1] = 0.0
    if struct != "P2D":
        fix[3] = 0.0
    return kind, fix


def n_free(code: str) -> int:
    return len(MODELS[code]["params"]) - 1

# ================================================================ simulace modelu
class SimMemo:
    """
    Paměť mezivýsledků simulace pro hledání parametrů (TICKET-035). Numerická derivace mění vždy jen jeden parametr, takže
    zpožděný vstup a první setrvačnost jsou většinou stejné jako v předchozí simulaci. Výsledek je bit po bitu shodný
    s výpočtem bez paměti. Platí jen pro jedny vstupy (t, du, dD) a jeden krok h; drží nejvýš `cells` hodnot.
    """

    def __init__(self, n, cells=2_000_000):
        self.cap = max(4, min(24, cells // max(n, 1)))
        self._d = {}

    def get(self, key, fn):
        y = self._d.pop(key, None)
        if y is None:
            y = fn()
            if len(self._d) >= self.cap:
                del self._d[next(iter(self._d))]        # nejdéle nepoužitý
        self._d[key] = y
        return y


def _shape(x, th, Ts, cum, h, memo=None, j=0):
    """
    Vstup x (pořadí j) zpožděný o th, po setrvačnostech Ts a u integrace (cum) integrovaný – bez zesílení. Přesná odezva
    na vstup, který mezi vzorky drží hodnotu (ZOH), stejná jako krok po kroku v `simulation.ProcStep` (TICKET-032).
    """
    def step(key, fn):
        return fn() if memo is None else memo.get((j, *key), fn)
    d, f = delay_split(th, h)
    n, Ts = len(x), sorted(Ts, reverse=True)
    u = step(("u", d), lambda: np.r_[np.zeros(min(d, n)), x[:max(n - d, 0)]] if d else x)
    if not Ts and not cum:
        return lfilter([1.0 - f, f], [1.0], u) if f else u
    c = zoh_lags(Ts, f, h) if Ts else ()
    x1 = step((th, Ts[0]), lambda: lfilter([0.0, c[2], c[1]], [1.0, -c[0]], u)) if Ts else None
    x2 = step((th, *Ts), lambda: lfilter([0.0, 1.0], [1.0, -c[3]], c[4] * x1 + lfilter([c[6], c[5]], [1.0], u))) if len(Ts) > 1 else None
    if not cum:
        return x1 if x2 is None else x2
    # integrál setrvačnosti = integrál vstupu − T · výstup setrvačnosti
    z = step((th, "sum"), lambda: h * np.r_[0.0, np.cumsum(lfilter([1.0 - f, f], [1.0], u))[:-1]])
    for T, y in zip(Ts, (x1, x2)):
        z = z - T * y
    return z


def simulate(code: str, p: list[float], t: np.ndarray, du: np.ndarray, h: float, memo: SimMemo | None = None) -> np.ndarray:
    """Odezva MV -> PV (odchylka) na odchylku MV `du`, rovnoměrná mřížka s krokem h."""
    if code not in MODELS:
        raise ValueError(code)
    return p[0] * _shape(np.asarray(du, float), p[-1], p[1:n_free(code)], MODELS[code]["integ"], h, memo)


def dist_integ(integ, pd):
    """Je přenos poruchy integrační? 4. prvek parametrů poruchy: 0/chybí = podle procesu, 1 = ne, 2 = ano."""
    kind = int(pd[3]) if len(pd) > 3 else 0
    return integ if kind == 0 else kind == 2


def simulate_dist(integ, pd, t, dd, h, memo=None, j=1):
    K, T, th = pd[:3]
    Ts = [v for v in (T, pd[4] if len(pd) > 4 else 0.0) if v > 0]
    return K * _shape(np.asarray(dd, float), th, Ts, dist_integ(integ, pd), h, memo, j)


def model_dev(code, p, pdl, t, du, dD, h, memo=None):
    """Odezva modelu na odchylky MV a poruch; memo = SimMemo opakovaných simulací se stejnými vstupy (hledání parametrů)."""
    y = simulate(code, p, t, du, h, memo)
    integ = MODELS[code]["integ"]
    for j, (pd, dd) in enumerate(zip(pdl, dD), 1):
        y = y + simulate_dist(integ, pd, t, dd, h, memo, j)
    return y


def fit_percent(y, yhat):
    den = np.linalg.norm(y - y.mean())
    return float("nan") if den == 0 else 100.0 * (1 - np.linalg.norm(y - yhat) / den)


def stiction_valve(u: np.ndarray, S: float, J: float = None) -> np.ndarray:
    """
    Jednoduchý model stikce ventilu (stick-slip): ventil stojí, dokud se výstup regulátoru nevzdálí
    od jeho polohy o víc než S; pak skočí na u − sign·(S − J). J = S (výchozí) = čistá stikce, J = 0 = vůle.
    """
    u = np.asarray(u, float)
    if S is None or S <= 0:
        return u.copy()
    J = S if J is None else min(max(J, 0.0), S)
    v = np.empty_like(u)
    x = u[0]
    for k, uk in enumerate(u):
        d = uk - x
        if abs(d) > S:
            x = uk - np.sign(d) * (S - J)
        v[k] = x
    return v


def high_pass(x, Th, h):
    """Horní propust 1. řádu (odstraní pomalé změny delší než ~Th)."""
    x = np.asarray(x, float) - x[0]
    return x - _lag(x, Th, h)


def spline_projector(t, Th, lam=1.0):
    """Matice pro odhad pomalé neměřené poruchy lomenou čarou s uzly po Th (s vyhlazením)."""
    k = max(3, int(np.ceil((t[-1] - t[0]) / Th)) + 1)
    knots = np.linspace(t[0], t[-1], k)
    dk = knots[1] - knots[0]
    B = np.maximum(0.0, 1.0 - np.abs(t[:, None] - knots[None, :]) / dk)
    D = np.diff(np.eye(k), 2, axis=0)
    BtB = B.T @ B
    lam_ = lam * np.trace(BtB) / k
    S = np.linalg.solve(BtB + lam_ * D.T @ D + 1e-9 * np.eye(k), B.T)
    return B, S


def dyn_scale(code, p):
    """Charakteristická doba dynamiky modelu: θ + ΣT."""
    return p[-1] + (p[1] if code in ("P1D", "P2D", "I1D") else 0.0) + (p[2] if code == "P2D" else 0.0)


def predict(code, p, pdl, t, pv, mv, dists, h, stic=0.0, level="none", Th=None):
    """
    Predikce PV z naměřené MV (a poruch). Vrací (predikce, shoda %) na „efektivních“ datech:
    none = surová data; medium = data po horní propusti; high = data s odečtenou odhadnutou neměřenou poruchou.
    """
    r = predict_full(code, p, pdl, t, pv, mv, dists, h, stic, level, Th)
    return r["yhat"], r["fit"]


def predict_full(code, p, pdl, t, pv, mv, dists, h, stic=0.0, level="none", Th=None):
    mv_v = stiction_valve(mv, stic) if stic else mv
    du = mv_v - mv_v[0]
    dD = [d - d[0] for d in dists]
    if level == "medium" and Th:
        pv_e = high_pass(pv, Th, h)
        dev = model_dev(code, p, pdl, t, high_pass(du, Th, h), [high_pass(d, Th, h) for d in dD], h)
        yhat = dev + _offset(code, t, pv_e - dev)
        return dict(yhat=yhat, pv=pv_e, fit=fit_percent(pv_e, yhat), dist=None, raw=None)
    dev = model_dev(code, p, pdl, t, du, dD, h)
    if level == "high" and Th:
        B, S = spline_projector(t, Th)
        d_est = B @ (S @ (pv - dev))
        yhat = dev + d_est
        raw = dev + _offset(code, t, pv - dev)
        return dict(yhat=yhat, pv=pv, fit=fit_percent(pv, yhat), dist=d_est, raw=raw)
    yhat = dev + _offset(code, t, pv - dev)
    return dict(yhat=yhat, pv=pv, fit=fit_percent(pv, yhat), dist=None, raw=None)


def _offset(code, t, r):
    """Optimální posun (u integračních i počáteční drift – proces nemusel začínat v rovnováze)."""
    if MODELS[code]["integ"]:
        A = np.column_stack([np.ones_like(t), t - t[0]])
        return A @ np.linalg.lstsq(A, r, rcond=None)[0]
    return np.full_like(r, np.mean(r))


def step_response(code, p, pdl=None, dmv=10.0, horizon=None, n=600):
    """Odezva modelu na skok MV o dmv [%] v čase 0."""
    T = p[-1] + sum(p[1:-1]) if len(p) > 2 else p[-1]
    horizon = horizon or max(6 * T, 10 * p[-1], 1.0)
    h = horizon / n
    t = np.arange(n + 1) * h
    return t, simulate(code, p, t, np.full_like(t, dmv), h)
