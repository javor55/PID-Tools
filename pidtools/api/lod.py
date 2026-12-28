"""
API – úrovně detailu časových řad pro prohlížeč záznamu (Data › Trendy, Model › Identifikace, Diagnostika): graf nestahuje
celý záznam, ale přehled celého záznamu a pak detail zobrazeného výřezu (`app.lod`).

Zdroje signálů (`src`): `all` = signály všech zdrojů na společné ose (Trendy), `raw` = signály záznamu smyčky ze souboru,
`grid` = signály smyčky na společné mřížce (pv, mv, sp, d0 … valid; u dlouhého záznamu v kroku dat, ne na zhuštěné
mřížce), `curves` = průběhy modelu (každá část má svou časovou osu). Časy v odpovědích jsou
vztažené k `t0` (počátek osy z popisu zdroje, `GET /signals/lod/info`), tj. na stejné ose jako binární balík `/signals`.

  GET  /signals/lod/info    popis zdroje: signály (počet vzorků, rozsah, perioda), délka, počátek, otisk dat
  POST /signals/lod/window  obálka min / max (nebo přesné vzorky) v úseku [a, b]; binárně (app.signalpack.frame)
  POST /signals/lod/probe   odečty v časech kurzorů (nejbližší vzorek) a statistika úseku – z plných dat
  POST /signals/lod/events  události v záznamu (nebo skoky jednoho signálu) – z plných dat
  POST /signals/lod/bins    průměry po intervalech (vstup korelace); binárně Float64
"""
import hashlib
from collections import OrderedDict
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field

from ..app import dataset, lod, signal_events, signalpack
from .sources import _stem

Src = Literal["all", "raw", "grid", "curves"]
MAX_ITEMS = 400
MAX_VIEW = 1_000_000        # nejvíc vzorků jednoho signálu dlouhého záznamu, ze kterých se kreslí detail (src = grid)


class LodItem(BaseModel):
    """Jeden signál požadavku: `id` je klíč v odpovědi, `name` název ve zdroji (`all`: `zdroj:sloupec`), `role` jen u událostí."""
    id: str = Field(min_length=1, max_length=400)
    src: Src
    name: str = Field(max_length=400)
    role: str = Field(default="", max_length=8)


class LodSignalInfo(BaseModel):
    """Popis signálu zdroje: počet platných vzorků, skutečné minimum a maximum, perioda vzorků [s], první a poslední čas."""
    id: str
    name: str
    n: int
    lo: float | None
    hi: float | None
    dt: float
    first: float
    last: float


class LodInfo(BaseModel):
    """Popis zdroje signálů: počátek osy `tmin` (= `t0` požadavků), délka záznamu `T` [s], otisk dat, počátek hodin."""
    src: Src
    sigs: list[LodSignalInfo]
    tmin: float
    T: float
    hash: str
    origin: str | None = None


class LodWindowRequest(BaseModel):
    """
    Úsek [a, b] (čas od `t0`) pro kreslení: nejvýš `buckets` časových skupin, v každé první / min / max / poslední vzorek;
    úsek s nejvýš 4 · `buckets` vzorky se vrací celý. `exact`: všechny vzorky úseku (nejvýš `max_points` všech signálů,
    jinak signál nese jen počet vzorků `n_range` a příznak `too_long`).
    """
    items: list[LodItem] = Field(max_length=MAX_ITEMS)
    t0: float
    a: float
    b: float
    buckets: int = Field(default=1000, ge=8, le=20000)
    exact: bool = Field(default=False)
    max_points: int = Field(default=lod.MAX_EXACT, ge=1000, le=lod.MAX_EXACT)


class ProbeRequest(BaseModel):
    """Odečty: nejbližší vzorek každého signálu k časům `at` a statistika vzorků v úseku [a, b] (počty nad prahy `above`)."""
    items: list[LodItem] = Field(max_length=MAX_ITEMS)
    t0: float
    at: list[float] = Field(default=[], max_length=64)
    a: float | None = None
    b: float | None = None
    above: list[float] = Field(default=[], max_length=8)


class ProbePoint(BaseModel):
    t: float
    v: float


class ProbeStats(BaseModel):
    min: float
    max: float
    mean: float
    sd: float
    n: int
    above: list[int]


class ProbeSignal(BaseModel):
    id: str
    at: list[ProbePoint | None]
    stats: ProbeStats | None = None


class Probe(BaseModel):
    signals: list[ProbeSignal]


class LodEventsRequest(BaseModel):
    """`events`: události všech uvedených signálů (podle `role`); `steps`: skoky prvního signálu s prahem `frac` · rozkmit."""
    items: list[LodItem] = Field(max_length=MAX_ITEMS)
    t0: float
    mode: Literal["events", "steps"] = "events"
    frac: float = Field(default=0.01, gt=0, le=1)


class LodEvent(BaseModel):
    t: float
    t1: float | None = None
    kind: Literal["mv", "sp", "dv", "step", "state", "sat", "flat", "gap"]
    sig: str
    d: float | None = None
    a: float | None = None
    b: float | None = None


class LodEvents(BaseModel):
    events: list[LodEvent]


class LodBinsRequest(BaseModel):
    """Průměry vzorků po `n` intervalech šířky `dt` od času `a` (prázdný interval = poslední hodnota, před prvním NaN)."""
    items: list[LodItem] = Field(max_length=MAX_ITEMS)
    t0: float
    a: float
    dt: float = Field(gt=0)
    n: int = Field(ge=2, le=65536)


def view_grid(ws):
    """
    Mřížka smyčky pro graf. Mřížka dlouhého záznamu je zhuštěná a po přiblížení by nebylo vidět, kdy MV skočila
    (kurzory by dopravní zpoždění odečetly o krok špatně), proto se kreslí z dat v jejich kroku (nejvýš MAX_VIEW vzorků).
    """
    g = ws.grid
    if not g.thinned:
        return g
    spans = [(0.0, float(g.t[-1]))]
    return dataset.part_grid(ws.sig, g, ws.c_pv, ws.c_mv, ws.c_sp, ws.c_d, spans, dataset.part_step(g, spans, MAX_VIEW))


def grid_cols(ws, g):
    """Signály smyčky na mřížce g {název: (čas, hodnoty, osa)}: pv, mv, sp, d0 …, valid."""
    cols = {"pv": g.pv_e, "mv": g.mv_e}
    if g.has_sp:
        cols["sp"] = g.sp_e
    cols.update({f"d{j}": d for j, d in enumerate(g.dists)})
    valid = ws.valid_in(g)
    if valid is not None:
        cols["valid"] = valid.astype(float)
    return {k: (g.t, v, "grid") for k, v in cols.items()}


def curves_cols(ws):
    """Průběhy modelu {název: (čas, hodnoty, osa)}; bez modelu 409."""
    from .model import curves_axes
    if ws.model is None:
        raise HTTPException(409, "no model")
    return curves_axes(ws)


class _Cache:
    """Poslední průběhy modelu (výpočet stojí řádově sekundu, zatímco posun a zoom grafu žádá o úseky stále znovu)."""
    def __init__(self):
        self.key, self.val = None, None

    def get(self, key, make):
        if self.key != key:
            self.val, self.key = make(), key
        return self.val


class _Lru:
    """Malá mezipaměť výsledků podle klíče (nejvýš `cap` posledních)."""
    def __init__(self, cap=8):
        self.cap, self.d = cap, OrderedDict()

    def get(self, key, make):
        if key in self.d:
            self.d.move_to_end(key)
            return self.d[key]
        val = self.d[key] = make()
        while len(self.d) > self.cap:
            self.d.popitem(last=False)
        return val


def _fingerprint(ser):
    """Otisk očištěných řad (délka, krajní časy, součet hodnot, klíč osy): stejná data = stejný otisk."""
    return tuple((k, len(t), float(t[0]) if len(t) else None, float(t[-1]) if len(t) else None,
                  float(v.sum(dtype=np.float64)), ax) for k, (t, v, ax) in ser.items())


class Resolver:
    """Signály zdrojů projektu pro požadavky na úrovně detailu."""
    def __init__(self, get_proj):
        self.get_proj = get_proj
        self.curves = _Cache()
        self.grids = _Lru(2)        # signály dlouhých záznamů v kroku dat (desítky MB) – jen naposledy otevřené smyčky

    def resolve(self, wid, src):
        """({název: (popisek, časy osy zdroje, funkce hodnot, osa)}, počátek hodin) – surová pole, bez čištění.
        Název = klíč v požadavcích (`all`: `zdroj:sloupec`), popisek = název signálu v prohlížeči."""
        p = self.get_proj(wid)
        p.sync()
        if src == "all":
            return self._all(p)
        ws = p.state
        if not ws.has_data:
            raise HTTPException(409, "no data")
        if src == "raw":
            sig = ws.sig
            t = np.asarray(sig.t_all, float)
            org = getattr(sig, "origin", None)
            return {str(c): (str(c), t, lambda c=c: sig.get(c), "raw") for c in sig.sigs}, (str(org) if org is not None else None)
        if src == "grid":
            g = self.grids.get(id(ws.grid), lambda: (ws.grid, view_grid(ws)))[1] if ws.grid.thinned else ws.grid
            cols = grid_cols(ws, g)
        else:
            key = (wid, p.rev, id(ws.fit), repr(ws.model), repr(ws.wins), repr(getattr(ws, "excl", None)), ws.rng)
            cols = self.curves.get(key, lambda: curves_cols(ws))
        return {k: (k, t, lambda v=v: v, axis) for k, (t, v, axis) in cols.items()}, None

    @staticmethod
    def _all(p):
        shifts, spans, origin = p.axis()
        if not spans:
            raise HTTPException(409, "no data")
        refs = p.column_refs()
        count: dict[str, int] = {}
        for ref in refs:
            count[ref.column] = count.get(ref.column, 0) + 1
        out = {}
        for rt in p.sources:
            if rt.df is None or rt.id not in shifts:
                continue
            sig = rt.signals()
            t = np.asarray(sig.t_all, float) + shifts[rt.id]
            for ref in (x for x in refs if x.source_id == rt.id):
                nm = ref.column if count[ref.column] == 1 else f"{_stem(rt.src.name)} › {ref.column}"
                out[str(ref)] = (nm, t, lambda c=ref.column, s=sig: s.get(c), rt.id)
        return out, origin

    def series(self, wid, items, t0, axes=False):
        """{id: (čas od t0 float64, hodnoty float32, klíč časové osy)} očištěné jako v balíku signálů (klíč osy jen s `axes`)."""
        by_src, out = {}, {}
        for it in items:
            if it.src not in by_src:
                by_src[it.src] = self.resolve(wid, it.src)[0]
            ent = by_src[it.src]
            if it.name not in ent:
                raise HTTPException(404, f"unknown signal: {it.name}")
            _label, t, get, axis = ent[it.name]
            v = np.asarray(get(), float)
            ct, cv = lod.clean(t, v)
            key = (axis, hashlib.md5(np.packbits(np.isfinite(t) & np.isfinite(v)).tobytes()).hexdigest()) if axes else None
            out[it.id] = (ct - t0, cv, key)
        return out


def router(get_proj):
    r = APIRouter(prefix="/workspaces/{wid}", tags=["signals"])
    rs = Resolver(get_proj)
    resolve, series = rs.resolve, rs.series
    found = _Lru()          # události: výpočet stojí stovky ms a prohlížeč je žádá při každém otevření grafu

    @r.get("/signals/lod/info", response_model=LodInfo)
    def info(wid: str, src: Annotated[Src, Query()]):
        """Popis zdroje signálů pro prohlížeč: signály, počátek osy, délka záznamu a otisk dat (mění se se změnou dat)."""
        ent, origin = resolve(wid, src)
        sigs, hs, first, last = [], hashlib.md5(), [], []
        for ref, (nm, t, get, _axis) in ent.items():
            ct, cv = lod.clean(t, np.asarray(get(), float))
            if len(ct) < 2:
                continue                                    # jako v balíku signálů: signál bez platných vzorků se vynechá
            lo, hi = float(cv.min()), float(cv.max())
            first.append(float(ct[0]))
            last.append(float(ct[-1]))
            sigs.append(LodSignalInfo(id=nm, name=ref, n=len(ct), lo=lo, hi=hi, dt=lod.median_step(ct), first=first[-1], last=last[-1]))
            hs.update(f"{nm}|{len(ct)}|{lo}|{hi}|{ct[0]}|{ct[-1]}|{float(cv.sum(dtype=np.float64))}".encode())
        if not sigs:
            raise HTTPException(409, "no data")
        tmin = float(min(first))
        for q in sigs:                                      # časy signálů od počátku osy (stejně jako časy v balíku signálů)
            q.first, q.last = q.first - tmin, q.last - tmin
        return LodInfo(src=src, sigs=sigs, tmin=tmin, T=max(float(max(last)) - tmin, 1e-9), hash=hs.hexdigest()[:16],
                       origin=origin)

    @r.post("/signals/lod/window", response_class=Response,
            responses={200: {"content": {"application/octet-stream": {}},
                             "description": "app.signalpack.frame: každý signál má vlastní časy; popis signálu navíc "
                                            "`exact`, `n_range`, `lo`, `hi`, `too_long`"}})
    def window(wid: str, body: LodWindowRequest):
        """Obálka min / max (nebo přesné vzorky) signálů v úseku [a, b]; viz `LodWindowRequest`."""
        if not (np.isfinite(body.a) and np.isfinite(body.b) and body.b > body.a):
            raise HTTPException(422, "range")
        ser = series(wid, body.items, body.t0)
        res = {}
        if body.exact:
            res = {k: lod.exact_window(t, v, body.a, body.b, body.max_points) for k, (t, v, _) in ser.items()}
            total = sum(x["n_range"] for x in res.values())
            if total > body.max_points:                     # úhrnem příliš: žádný signál nenese data (klient zobrazí hlášení)
                res = {k: dict(lod.empty(False), n_range=x["n_range"], lo=x["lo"], hi=x["hi"]) for k, x in res.items()}
        else:
            res = {k: lod.envelope(t, v, body.a, body.b, body.buckets) for k, (t, v, _) in ser.items()}
        return Response(_frame(res, body.t0, body.exact), media_type="application/octet-stream")

    @r.post("/signals/lod/probe", response_model=Probe)
    def probe(wid: str, body: ProbeRequest):
        """Nejbližší vzorek k časům `at` a statistika v [a, b] z plných dat (odečty kurzorů, tooltip)."""
        if (body.a is None) != (body.b is None):
            raise HTTPException(422, "a and b together")
        out = []
        for k, (t, v, _) in series(wid, body.items, body.t0).items():
            pts = []
            for x in body.at:
                q = lod.nearest(t, v, x)
                pts.append(ProbePoint(t=q[0], v=q[1]) if q else None)
            st = lod.stats(t, v, body.a, body.b, body.above) if body.a is not None and body.b is not None else None
            out.append(ProbeSignal(id=k, at=pts, stats=ProbeStats(**st) if st else None))
        return Probe(signals=out)

    @r.post("/signals/lod/events", response_model=LodEvents)
    def events(wid: str, body: LodEventsRequest):
        """Události v záznamu (jako seznam událostí prohlížeče) nebo skoky jednoho signálu, z plných dat."""
        ser = series(wid, body.items, body.t0, axes=True)
        sigs = [dict(name=it.id, role=it.role, t=ser[it.id][0], v=ser[it.id][1], axis=ser[it.id][2]) for it in body.items]

        def make():
            if body.mode == "steps":
                return signal_events.steps_of(sigs[0], "step", body.frac) if sigs else []
            return signal_events.events(sigs)
        key = (wid, body.mode, body.frac, tuple(it.role for it in body.items), _fingerprint(ser))
        return LodEvents(events=[LodEvent(**e) for e in found.get(key, make)])

    @r.post("/signals/lod/bins", response_class=Response,
            responses={200: {"content": {"application/octet-stream": {}},
                             "description": "app.signalpack.frame s hodnotami Float64: `n` průměrů každého signálu"}})
    def bins(wid: str, body: LodBinsRequest):
        """Průměry po intervalech (vstup korelace), z plných dat."""
        res = {k: lod.bin_means(t, v, body.a, body.dt, body.n) for k, (t, v, _) in series(wid, body.items, body.t0).items()}
        blob = b"".join(x.astype("<f8").tobytes() for x in res.values())
        sigs = [dict(name=k, ti=0, n=body.n, off=i * 8 * body.n) for i, k in enumerate(res)]
        return Response(signalpack.frame(dict(blob=blob, sigs=sigs, times=[], tmin=body.t0, T=1.0, decim=1, hash="", f8=True)),
                        media_type="application/octet-stream")

    return r


def _frame(res, t0, exact):
    """Odpověď `window`: časy Float64 (každý signál vlastní), pak hodnoty Float32; popis navíc exact / n_range / lo / hi."""
    times = [x["t"].astype("<f8") for x in res.values()]
    off, tdesc = 0, []
    for a in times:
        tdesc.append(dict(off=off, n=int(len(a))))
        off += a.nbytes
    sigs, vparts = [], []
    for i, (k, x) in enumerate(res.items()):
        v = x["v"].astype("<f4")
        sigs.append(dict(name=k, ti=i, n=int(len(v)), off=off, exact=bool(x["exact"]), n_range=int(x["n_range"]), lo=x["lo"],
                         hi=x["hi"], too_long=bool(exact and not x["exact"])))
        vparts.append(v)
        off += v.nbytes
    blob = b"".join([a.tobytes() for a in times] + [a.tobytes() for a in vparts])
    return signalpack.frame(dict(blob=blob, sigs=sigs, times=tdesc, tmin=t0, T=1.0, decim=1, hash=""))
