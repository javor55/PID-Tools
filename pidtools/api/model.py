"""
API – model (M9): úseky podle vstupů a vyřazení dat, identifikace (úloha s průběhem), výsledky a výběr modelu,
ruční úpravy a dofitování, křížové ověření, nejistota (bootstrap) a průběhy modelu pro graf.

Výpočty běží jako úlohy (app.jobs) na odlehčené kopii pracovního prostoru (Workspace.lean); po dokončení se
výsledek zapíše do prostoru (app.tasks.apply). Nastavení identifikace (chosen, thmax, dist_level, id_mode,
win_mode, ed|…, fx|…) se mění přes PATCH /settings.
"""
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field

from .. import i18n
from ..app import loopmode as lm
from ..core import DIST_FIELDS, pd_z, step_response
from ..app import model as mdl
from ..app import signalpack, tasks
from ..app import windows as wn
from .data import _plain
from .common import JobInfo, job_info, model_params


class Windows(BaseModel):
    """Úseky a vyřazení dat; neuvedená část (`null`) zůstane beze změny."""
    wins: dict[str, list[list[float]]] | None = None
    excl: dict[str, list] | None = None
    tol: float | None = None


class WindowsInfo(BaseModel):
    wins: dict[str, list[list[float]]]
    excl: list[list] = []
    tol: float
    mv_modes: list[Literal["man", "auto"]] = []
    inputs: list[str] = []


class MvMode(BaseModel):
    index: int
    mode: Literal["man", "auto"]


class Check(BaseModel):
    key: str
    args: dict = {}


class DistCmp(BaseModel):
    struct: str                     # kandidátní struktura (P0D … I1D)
    fit: float | None = None        # FIT fitu jen parametrů poruchy (None = fit selhal)
    error: str | None = None
    nrmse: float | None = Field(default=None)     # NRMSE [%] celého modelu s touto strukturou (None = starý projekt)
    status: int | None = Field(default=None)      # hodnocení 0..4 jako u modelů MV
    p: list[float] = Field(default_factory=list)  # parametry poruchy v pořadí polí karty (fields struktury)
    names: list[str] = Field(default_factory=list)  # jejich názvy (DIST_FIELDS struktury, jako pole karty poruchy)


class DistInfo(BaseModel):
    name: str                       # sloupec poruchy
    struct: str                     # zvolená struktura přenosu (dsel|kód|j; jinak identifikovaná)
    ident: str = ""                 # identifikovaná struktura
    fields: list[list]              # [[název parametru, index v ed|kód|d{j}|{index}]] zvolené struktury
    cmp: list[DistCmp] = []         # porovnání struktur z identifikace
    flat: bool = False              # porucha se v datech nemění → nulový účinek


class ModelRes(BaseModel):
    code: str
    names: list[str] = []           # názvy parametrů procesu (ed|kód|i, fx|kód|i)
    dists: list[DistInfo] = []
    p: list[float]
    pdl: list[list[float]] = []
    fit: float | None = None
    fit_live: float | None = None
    nrmse: float | None = None
    status: int | None = None       # hodnocení modelu (text st_{status})
    method: str | None = None
    mixed: bool = False
    fit_cl_pv: float | None = None
    fit_cl_mv: float | None = None
    p_open: list[float] | None = None
    stic: float = 0.0               # stikce z identifikace [% MV]
    structs: list[str] = []
    window_fits: list[float | None] = []
    checks: list[Check] = []


class ModelState(BaseModel):
    has_fit: bool
    stale: bool = False
    selected: str | None = None
    current: dict | None = None
    results: list[ModelRes] = []
    warnings: list[list[str]] = []
    crossval: dict[str, list[float | None]] | None = None
    uncertainty: dict | None = None


class Validation(BaseModel):
    code: str
    metrics: dict
    sigma_pv: float | None = None


class Select(BaseModel):
    code: str


class DistSelect(BaseModel):
    code: str
    index: int                      # pořadí měřené poruchy
    struct: str


class Refit(BaseModel):
    code: str


class Uncertainty(BaseModel):
    n: int = 15


class ValRow(BaseModel):
    FIT: float
    NRMSE: float
    R2: float
    IAE: float                      # v % PV (násobí se rozsahem PV)
    frac_acf: float
    frac_ccf: float
    status: int


class ValidateOut(BaseModel):
    rng: list[float]
    id_rng: list[float]
    overlap: float                  # podíl ověřovacího úseku v úseku identifikace
    mode: Literal["pred", "cl"]
    which: int
    id: ValRow
    val: ValRow
    verdict: Literal["same", "ok", "weak", "unstable"]
    fit_pv: float | None = None     # predikce: FIT PV; simulace smyčky: shoda PV
    fit_mv: float | None = None
    stable: bool = True
    pv_range: float = 100.0         # rozsah PV (IAE v jednotkách PV = IAE · rozsah / 100)
    t: list[float] = []             # zředěné průběhy v inženýrských jednotkách (NaN → null)
    pv: list[float | None] = []
    mv: list[float | None] = []
    sp: list[float | None] | None = None
    sim_t: list[float] = []
    sim_pv: list[float | None] = []
    sim_mv: list[float | None] | None = None


class LoopInfo(BaseModel):
    mode: str                       # volba id_mode
    effective: Literal["open", "cl"]
    auto_frac: float
    has_sp: bool
    set1_ok: bool
    set1: dict[str, float]          # gain, ti, td
    excitation: dict | None = None  # sp_moves, sp_span, mv_span, ok (jen se SP)
    low_excitation: bool = False    # režim uzavřené smyčky, ale málo buzení
    manual_span: list[float] | None = None


class Set1Estimate(BaseModel):
    ok: bool
    gain: float | None = None
    ti: float | None = None         # None = bez I složky
    td: float = 0.0
    r2: float = 0.0


class Set1Check(BaseModel):
    available: bool
    ok: bool = False
    stable: bool = True
    fit_pv: float | None = None
    fit_mv: float | None = None


class Narrow(BaseModel):
    narrowed: bool
    span: list[float] | None = None


class StepOut(BaseModel):
    code: str
    t: list[float]
    fit: list[float]                # odezva nafitovaného modelu na skok MV o 10 % [Δ jednotek PV]
    edited: list[float] | None = None
    open: list[float] | None = None  # model z otevřené smyčky (po identifikaci v uzavřené smyčce)
    variants: list[list[float]] = []  # z nejistoty (bootstrap)
    theta: float


class CompareModel(BaseModel):
    code: str
    fit: float
    y: list[float | None]


class CompareOut(BaseModel):
    t: list[float]
    pv: list[float | None]
    models: list[CompareModel]


def _dec(n, cap=1500):
    return np.arange(0, n, max(1, -(-n // cap)))


def _l(a, idx=None):
    a = np.asarray(a, float)
    a = a if idx is None else a[idx]
    return [None if not np.isfinite(x) else float(x) for x in a]


def _row(m):
    return ValRow(**{k: float(m[k]) for k in ("FIT", "NRMSE", "R2", "IAE", "frac_acf", "frac_ccf")},
                  status=int(m["status"]))


def _f(x):
    x = None if x is None else float(x)
    return None if x is None or not np.isfinite(x) else x


def _dist_info(ws, c, r, j, nm):
    """Porucha j výsledku r: zvolená a identifikovaná struktura, porovnání struktur s FIT."""
    sel = wn.dsel(ws.get, c, r, j)
    cmp_ = [DistCmp(struct=st_, fit=_f(f_), error=None if f_ is not None else i18n.T(str(pd_)), nrmse=_f(nr),
                    status=None if stt is None else int(stt),
                    p=[] if f_ is None else [float(pd_z(pd_)[i]) for _, i in DIST_FIELDS[st_]],
                    names=[str(n) for n, _ in DIST_FIELDS[st_]])
            for st_, f_, pd_, nr, stt in wn.cmp_of(r, j)]
    return DistInfo(name=str(nm), struct=sel, ident=wn.dist_id(c, r, j), fields=[list(f) for f in DIST_FIELDS[sel]],
                    cmp=cmp_, flat=j in set(r.get("dv_flat") or ()))


def model_state(ws):
    if not ws.fit:
        return ModelState(has_fit=False)
    res = ws.fit["res"]
    out = []
    try:
        ts, pv, mv, d = ws.segment()
        summ = {q["code"]: q for q in mdl.summary(res, ts, pv, mv, d, ws.seg.Ts)}
        live = ws.live_fits()
    except Exception:                                   # data se od identifikace změnila (jiné sloupce)
        summ, live = {}, {}
    for c, r in res.items():
        q = summ.get(c, {})
        wf = ws.window_fits(c) if r.get("method") == "win" and ws.inputs_mode else []
        out.append(ModelRes(
            code=c, names=model_params(c),
            dists=[_dist_info(ws, c, r, j, nm) for j, nm in enumerate(ws.c_d)],
            p=[float(x) for x in r["p"]], pdl=[[float(x) for x in d_] for d_ in r.get("pdl", [])],
            fit=_f(r.get("fit")), fit_live=_f(live.get(c)), nrmse=_f(q.get("NRMSE")), status=q.get("status"),
            method=r.get("method"), mixed=bool(r.get("mixed")), fit_cl_pv=_f(r.get("fit_cl_pv")),
            fit_cl_mv=_f(r.get("fit_cl_mv")), p_open=r.get("p_open"), stic=_f(r.get("stic")) or 0.0, structs=list(wn.structs(c, r)),
            window_fits=[_f(x) for x in wf],
            checks=[Check(key=k, args=_plain(a)) for k, a in lm.model_checks(c, r["p"], ws.id_step)]))
    m = ws.model
    cur = dict(code=m[0], p=[float(x) for x in m[1]], pdl=[[float(x) for x in d_] for d_ in m[2]]) if m else None
    cv = ws.cv["res"] if ws.cv and ws.cv.get("key") == ws.fit_key() else None
    unc = ws.unc if ws.unc_models() else None
    return ModelState(has_fit=True, stale=ws.stale, selected=ws.get("mcode"), current=cur, results=out,
                      warnings=[list(w) for w in mdl.warnings(res, float(ws.t[-1]), float(ws.get("thmax") or 0))],
                      crossval={k: [_f(x) for x in v] for k, v in cv.items()} if cv else None,
                      uncertainty=_plain(unc) if unc else None)


def _set_windows(ws, body):
    if body.wins is not None:
        allowed = set(wn.inputs(ws.c_d))
        bad = [k for k in body.wins if k not in allowed]
        if bad:
            raise HTTPException(422, f"unknown input: {', '.join(bad)}")
        ws.wins = {}
        for k, v in body.wins.items():
            ws.set_wins(k, v)
    if body.excl is not None:
        ws.excl = {str(k): list(v) for k, v in body.excl.items()}
    if body.tol is not None:
        ws.excl_tol = float(body.tol)


CURVE_NAMES = {"all": "model", "mv": "model_mv", "dv": "model_dv", "full_all": "full"}


def curves_columns(ws):
    """
    Průběhy modelu na mřížce smyčky v inženýrských jednotkách (jako /signals?source=grid): pv, mv, model (all), model_mv,
    model_dv jen s měřenými poruchami, full (celý záznam) a residual = PV − model (jednotky PV).
    """
    c = ws.model_curves()
    cols = {"pv": ws.EP(ws.pv), "mv": ws.EM(ws.mv)}
    for k, v in c.items():
        if k in CURVE_NAMES and v is not None:
            cols[CURVE_NAMES[k]] = ws.EP(np.asarray(v, float))
    if "model" in cols:
        cols["residual"] = cols["pv"] - cols["model"]
    return cols


def curves_axes(ws):
    """
    Průběhy modelu pro graf {název: (čas, hodnoty v inženýrských jednotkách, osa)}: názvy jako `curves_columns`, každá
    část ve svém kroku (úseky dlouhého záznamu v kroku dat, celý záznam zhuštěný).
    """
    parts, _ = ws.curve_parts()
    g = ws.grid
    out = {"pv": (g.t, g.pv_e, "grid"), "mv": (g.t, g.mv_e, "grid")}
    for k, name in CURVE_NAMES.items():
        if k in parts:
            t, y = parts[k]
            out[name] = (t, ws.EP(np.asarray(y, float)), "full" if k.startswith("full") else "win")
    t, y, _axis = out["model"]
    out["residual"] = (t, (ws.win_grid if ws.win_fit else ws.seg).pv_e - y, "win")
    return out


def _curves_frame(ws):
    """Průběhy modelu (`curves_columns`) → binární balík."""
    cols = curves_columns(ws)
    return signalpack.frame(signalpack.pack(list(cols), ws.t, cols.__getitem__, cap=None))


def _part_fit(code, out):
    """Hotový model pro stav úlohy: FIT, nebo None, když se nepodařil."""
    r = out[0].get(code)
    return dict(name=code, value=None if r is None else float(r["fit"]))


def router(get_proj, jobs):
    r = APIRouter(prefix="/workspaces/{wid}", tags=["model"])

    def need_data(wid):
        ws = get_proj(wid).state
        if not ws.has_data:
            raise HTTPException(409, "no data")
        return ws

    def need_model(wid):
        ws = need_data(wid)
        if ws.model is None:
            raise HTTPException(409, "no model")
        return ws

    def writer(wid):
        """Zápis výsledku úlohy do prostoru (pokud mezitím nezmizel)."""
        def done(out):
            try:
                proj = get_proj(wid)
            except HTTPException:
                return
            proj.undo_clear()                       # výsledek úlohy mění model a nastavení: zpět / znovu by neplatilo
            tasks.apply(proj.state, out)
        return done

    def submit(wid, ws, method, args=(), kwargs=None, steps=1, timeout=1800):
        """Úloha nad kopií prostoru; výsledek se po dokončení zapíše do prostoru."""
        jid = jobs.submit(tasks.run, ws.lean(), method, args, kwargs, steps, timeout=timeout, on_done=writer(wid))
        return job_info(jobs, jid)

    @r.get("/windows", response_model=WindowsInfo)
    def get_windows(wid: str):
        ws = need_data(wid)
        return WindowsInfo(wins=ws.wins_s, excl=_plain([list(x) for x in ws.excl_rows()]), tol=float(ws.excl_tol),
                           mv_modes=ws.mv_modes(), inputs=list(wn.inputs(ws.c_d)))

    @r.put("/windows", response_model=WindowsInfo)
    def set_windows(wid: str, body: Windows):
        """Úseky podle vstupů {vstup: [[od, do] s]} (MV a měřené poruchy), vyřazení dat {signál: [zap, min, max]}."""
        _set_windows(need_data(wid), body)
        return get_windows(wid)

    @r.put("/windows/mode", response_model=WindowsInfo)
    def set_mv_mode(wid: str, body: MvMode):
        """Režim úseku MV (ručně / AUTO) pro kombinovanou identifikaci."""
        ws = need_data(wid)
        if not 0 <= body.index < len(ws.wins_s.get("MV", [])):
            raise HTTPException(404, "MV segment not found")
        ws.set_mv_mode(body.index, body.mode)
        return get_windows(wid)

    @r.post("/identify", response_model=JobInfo)
    def identify(wid: str):
        """
        Identifikace zvolených modelů (úloha): každý model se počítá zvlášť, na volných jádrech souběžně. Stav úlohy
        průběžně hlásí hotové modely a jejich FIT (`parts`). Výsledek: GET /model.
        """
        ws = need_data(wid)
        lean, order = ws.lean(), tasks.identify_parts(ws)
        jid = jobs.submit(tasks.identify_one, lean, parts=order, finish=lambda out: tasks.identify_join(lean, order, out),
                          on_part=_part_fit, key=(wid, "identify", repr(ws.fit_key())), timeout=1800,
                          on_done=writer(wid))
        return job_info(jobs, jid)

    @r.get("/model", response_model=ModelState)
    def get_model(wid: str):
        return model_state(need_data(wid))

    @r.put("/model/select", response_model=ModelState)
    def select(wid: str, body: Select):
        ws = need_data(wid)
        if not ws.fit or body.code not in ws.fit["res"]:
            raise HTTPException(404, "model not found")
        ws.set(mcode=body.code)
        return model_state(ws)

    @r.post("/model/reset", response_model=ModelState)
    def reset(wid: str, body: Select):
        """Ruční úpravy parametrů modelu zpět na identifikované."""
        ws = need_data(wid)
        if not ws.fit or body.code not in ws.fit["res"]:
            raise HTTPException(404, "model not found")
        ws.reset_edits(body.code)
        return model_state(ws)

    @r.put("/model/dist", response_model=ModelState)
    def select_dist(wid: str, body: DistSelect):
        """Jiná struktura přenosu měřené poruchy z porovnání při identifikaci (dsel|kód|j) → její parametry do polí
        ed|kód|d{j}|i; model se použije hned (bez dofitování)."""
        ws = need_data(wid)
        r_ = ws.fit["res"].get(body.code) if ws.fit else None
        if r_ is None or not 0 <= body.index < len(r_["pdl"]):
            raise HTTPException(404, "model or disturbance not found")
        if body.struct not in wn.dsel_options(body.code, r_, body.index)[0]:
            raise HTTPException(422, "structure not in comparison")
        ws.choose_dist(body.code, body.index, body.struct)
        return model_state(ws)

    @r.post("/model/refit", response_model=JobInfo)
    def refit(wid: str, body: Refit):
        """Dofitování se zafixovanými parametry (zaškrtnutí fx|kód|i v nastavení, hodnoty ed|kód|i) – úloha."""
        ws = need_model(wid)
        if body.code != ws.model[0]:
            ws.set(mcode=body.code)
        return submit(wid, ws, "refit", (body.code, ws.fixed_from_settings(body.code), ws.stic_fixed(body.code)))

    @r.post("/model/crossval", response_model=JobInfo)
    def crossval(wid: str):
        """Křížové ověření (úseky podle vstupů): fit bez každého úseku a shoda na něm – úloha."""
        ws = need_data(wid)
        if not ws.fit or not ws.inputs_mode:
            raise HTTPException(409, "needs a fit from per-input segments")
        return submit(wid, ws, "cross_validate", steps=len(ws.fit["res"]))

    @r.post("/model/uncertainty", response_model=JobInfo)
    def uncertainty(wid: str, body: Uncertainty):
        """Nejistota modelu – bootstrap reziduí (n refitů) – úloha."""
        ws = need_model(wid)
        return submit(wid, ws, "bootstrap", (int(body.n),), steps=int(body.n))

    @r.get("/model/validation", response_model=Validation)
    def validation(wid: str):
        """Hodnocení aktuálního modelu na úseku: FIT, NRMSE, R², IAE, autokorelace reziduí (acf) a vzájemná korelace
        s MV (ccf) s mezí `bound`, hodnocení."""
        ws = need_model(wid)
        ev = ws.evaluate()
        return Validation(code=ws.model[0], metrics=_plain(ev["metrics"]), sigma_pv=_f(ev.get("sigma_pv")))

    @r.get("/model/curves", response_class=Response,
           responses={200: {"content": {"application/octet-stream": {}},
                            "description": "app.signalpack.frame on the loop grid in engineering units: pv, mv, "
                                           "model (all), model_mv, model_dv, full (whole record), residual"}})
    def curves(wid: str):
        """Průběhy aktuálního modelu na mřížce smyčky (NaN mimo úseky) – binárně jako /signals."""
        return Response(_curves_frame(need_model(wid)), media_type="application/octet-stream")

    _more(r, need_data, need_model)
    return r


def _more(r, need_data, need_model):
    """Ověření na jiném úseku, uzavřená smyčka (Set 1, ruční úsek), odezva na skok a porovnání modelů."""
    @r.post("/windows/narrow", response_model=Narrow)
    def narrow(wid: str):
        """Zúží úsek identifikace (u úseků podle vstupů úsek MV) na nejdelší ruční část se skokem MV."""
        ws = need_data(wid)
        span = ws.manual_span()
        if not span or not ws.narrow_to_manual():
            return Narrow(narrowed=False)
        return Narrow(narrowed=True, span=[float(span[0]), float(span[1])])

    @r.get("/model/loop", response_model=LoopInfo)
    def loop_info(wid: str):
        """Smyčka v AUTO: použitý režim identifikace, Set 1, buzení v úseku a ruční úsek, na který lze zúžit."""
        ws = need_data(wid)
        ex = ws.excitation()
        span = ws.manual_span()
        eff = ws.id_mode_eff
        return LoopInfo(mode=ws.id_mode, effective=eff, auto_frac=float(ws.auto_frac()), has_sp=bool(ws.grid.has_sp),
                        set1_ok=bool(ws.set1_ok),
                        set1={k: float(ws.get(f"set1_{k}")) for k in ("gain", "ti", "td")},
                        excitation=_plain(ex) if ex else None, low_excitation=bool(ex and not ex["ok"] and eff == "cl"),
                        manual_span=[float(span[0]), float(span[1])] if span else None)

    @r.post("/model/set1/estimate", response_model=Set1Estimate)
    def set1_estimate(wid: str):
        """Odhad Set 1 (Gain, TI) ze záznamu – při úspěchu se zapíše do nastavení set1_*."""
        ws = need_data(wid)
        if not ws.grid.has_sp:
            raise HTTPException(409, "needs SP")
        e = ws.estimate_set1()
        inf = e["gain"] is not None and e["ti"] is not None and not np.isfinite(e["ti"])
        return Set1Estimate(ok=bool(e["ok"]), gain=_f(e["gain"]), ti=None if inf else _f(e["ti"]), td=0.0,
                            r2=_f(e["r2"]) or 0.0)

    @r.get("/model/set1/check", response_model=Set1Check)
    def set1_check(wid: str):
        """Sedí Set 1 s regulátorem v záznamu? Simulace smyčky s vybraným modelem na úseku identifikace."""
        c = need_data(wid).check_set1()
        if c is None:
            return Set1Check(available=False)
        return Set1Check(available=True, ok=bool(c["ok"]), stable=bool(c["stable"]), fit_pv=_f(c["fit_pv"]),
                         fit_mv=_f(c["fit_mv"]))

    @r.get("/model/validate", response_model=ValidateOut)
    def validate(wid: str, a: float | None = None, b: float | None = None, mode: Literal["pred", "cl"] = "pred",
                 which: Annotated[int, Query(ge=1, le=2)] = 1):
        """
        Ověření modelu na jiném úseku <a, b> [s] (výchozí: uložený ověřovací úsek `val_rng`, jinak celý záznam):
        predikce PV z naměřené MV, nebo simulace smyčky se Sadou 1 / 2 (potřebuje SP); tabulka hodnocení na úseku
        identifikace a ověřovacím a verdikt.
        """
        ws = need_model(wid)
        rv = ws.val_rng() if a is None or b is None else (min(a, b), max(a, b))
        if rv[1] > float(ws.t[-1]) + 1e-9 or rv[0] < 0:
            raise HTTPException(422, "range outside the record")
        try:
            o = ws.validate(rv, mode, which)
        except ValueError as ex:
            raise HTTPException(409 if str(ex) == "no sp" else 422, str(ex)) from ex
        idx = _dec(len(o["t"]))
        sidx = _dec(len(o["sim_t"])) if o.get("sim_t") is not None and o["sim_pv"] is not None else idx
        cl = mode == "cl"
        return ValidateOut(
            rng=list(rv), id_rng=[float(x) for x in ws.id_rng], overlap=float(o["overlap"]), mode=mode, which=which,
            id=_row(o["id"]), val=_row(o["val"]), verdict=o["verdict"], fit_pv=_f(o["fit_pv"]), fit_mv=_f(o["fit_mv"]),
            stable=bool(o["stable"]), pv_range=float(ws.PR), t=_l(o["t"], idx), pv=_l(o["pv"], idx), mv=_l(o["mv"], idx),
            sp=_l(o["sp"], idx) if o["sp"] is not None else None,
            sim_t=_l(o["sim_t"], sidx) if cl and o["sim_pv"] is not None else _l(o["t"], idx),
            sim_pv=_l(o["sim_pv"], sidx if cl else idx) if o["sim_pv"] is not None else [],
            sim_mv=_l(o["sim_mv"], sidx) if o["sim_mv"] is not None else None)

    @r.get("/model/step", response_model=StepOut)
    def step(wid: str, code: str | None = None):
        """Odezva modelu na skok MV o 10 % (v Δ jednotkách PV): nafitovaný, upravený, z otevřené smyčky a varianty z
        nejistoty."""
        ws = need_model(wid)
        code = code or ws.model[0]
        res = ws.fit["res"].get(code) if ws.fit else None
        if res is None:
            raise HTTPException(404, "model not found")
        k = ws.PR / 100
        cur = ws.model[1] if ws.model[0] == code else [ws.get(f"ed|{code}|{i}", v) for i, v in enumerate(res["p"])]
        ta, ya = step_response(code, res["p"])
        hz = ta[-1]
        edited = None
        if [float(x) for x in cur] != [float(x) for x in res["p"]]:
            edited = _l(step_response(code, cur, horizon=hz)[1] * k)
        opn = None
        if res.get("method") == "cl" and res.get("p_open"):
            opn = _l(step_response(code, res["p_open"], horizon=hz)[1] * k)
        var = [_l(step_response(code, pp, horizon=hz)[1] * k) for pp in ws.unc_models()[:15]] if ws.model[0] == code else []
        return StepOut(code=code, t=_l(ta), fit=_l(ya * k), edited=edited, open=opn, variants=var, theta=float(res["p"][-1]))

    @r.get("/model/compare", response_model=CompareOut)
    def compare(wid: str):
        """Predikce všech nafitovaných modelů na úseku identifikace (porovnání s PV)."""
        ws = need_data(wid)
        if not ws.fit:
            raise HTTPException(409, "no fit")
        t, pv, out = ws.compare_models()
        idx = _dec(len(t))
        return CompareOut(t=_l(t, idx), pv=_l(pv, idx),
                          models=[CompareModel(code=c, fit=f, y=_l(y, idx)) for c, (y, f) in out.items()])
