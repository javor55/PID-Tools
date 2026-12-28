"""
Data smyčky: tabulka ze souboru → signály s časem (rozložení „wide“, „pairs“, „long“) → společná časová mřížka.

Rozložení:
  wide   – jeden sloupec času pro všechny veličiny
  pairs  – každá veličina má vlastní sloupec času (export „čas, hodnota, čas, hodnota …“)
  long   – dlouhý formát z historianu: tag, čas, hodnota
"""
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from .dataio import (MAX_PART, ROWS, detect_column, pair_time_columns, pairs_to_wide, parse_time, resample_grid, resample_spans,
                     row_time, time_columns, to_num)

LAYOUTS = ("wide", "pairs", "long")
UNITS = {"s": 1.0, "ms": 1e-3, "min": 60.0, "h": 3600.0}


def guess_col(cols, keys, default=0):
    """Index sloupce, jehož název obsahuje některé z klíčových slov."""
    for k in keys:
        for i, c in enumerate(cols):
            if k in str(c).lower():
                return i
    return min(default, len(cols) - 1)


def is_long(df):
    """Dlouhý formát z historianu: sloupec s opakujícími se názvy tagů (text) a jediný sloupec s čísly mimo čas."""
    tcols = time_columns(df)
    other = [c for c in df.columns if c not in tcols]
    if len(df) < 20 or not other:
        return False
    texts = [c for c in other if np.isfinite(to_num(df[c])).mean() < 0.5]
    nums = [c for c in other if c not in texts]
    return len(nums) == 1 and any(1 < df[c].nunique() <= max(50, len(df) // 20) for c in texts)


def _parse(df, c, um, time_fmt):
    """Čas ze sloupce `c` tabulky; automaticky rozpoznaný zápis se bere z paměti tabulky (nerozpoznává se znovu)."""
    return parse_time(df[c], um, time_fmt, detect_column(df, c) if time_fmt == "auto" else None)


def default_layout(df):
    """Výchozí rozložení: dlouhý formát (tag, čas, hodnota), víc sloupců času → „pairs“, jinak „wide“."""
    if is_long(df):
        return "long"
    return "pairs" if len(time_columns(df)) >= 2 else "wide"


@dataclass
class Signals:
    """Signály tabulky: časy všech vzorků [s od začátku], názvy veličin a přístup k hodnotám."""
    t_all: np.ndarray
    sigs: list
    get: Callable
    origin: object = None          # pd.Timestamp času 0 (čas zadaný datem), jinak None
    time_src: list = field(default_factory=list)
    time_note: str = ""            # "rows_auto": čas nerozpoznán → co řádek, to vzorek


def _memo(fn):
    """Hodnoty sloupce se převedou jednou (to_num nad velkou tabulkou je drahé); vrací se pole jen pro čtení."""
    cache = {}

    def get(c):
        v = cache.get(c)
        if v is None:
            v = np.asarray(fn(c), float)
            v.setflags(write=False)
            cache[c] = v
        return v
    return get


def signals(df, layout="wide", time_fmt="auto", unit="s", c_time=None, c_tag=None, c_val=None, row_dt=1.0):
    """
    Tabulka → Signals podle rozložení. Sloupce času, tagu a hodnoty se doplní odhadem, nejsou-li zadané.
    c_time = ROWS: bez času – co řádek, to vzorek s periodou row_dt (v jednotkách unit). Když se čas při odhadu
    nepodaří rozpoznat (nebo se nemění), použije se totéž automaticky (Signals.time_note = "rows_auto").
    """
    um = UNITS[unit]
    cols = list(df.columns)
    tcols = time_columns(df)
    if layout == "long":
        c_tag = c_tag or cols[guess_col(cols, ["tag", "name", "název", "variable"])]
        c_time = c_time or cols[guess_col(cols, ["time", "čas", "cas", "timestamp"], 1)]
        c_val = c_val or cols[guess_col(cols, ["value", "hodnota", "val"], 2)]
        v, origin = _parse(df, c_time, um, time_fmt)
        tmp = pd.DataFrame({"tag": df[c_tag].astype(str), "t": v, "v": to_num(df[c_val])})
        wide = tmp.pivot_table(index="t", columns="tag", values="v", aggfunc="mean").reset_index()
        wide.columns.name = None
        src = [c_time]
    elif layout == "pairs":
        if not tcols:
            raise ValueError("err_no_time_cols")
        wide, origin = pairs_to_wide(df, pair_time_columns(df, tcols), um, time_fmt)
        src = list(tcols)
    else:
        note, parsed = "", None
        if c_time is None:
            c_time = tcols[0] if tcols else cols[guess_col(cols, ["cas", "čas", "time", "datum", "date"])]
            try:
                parsed = _parse(df, c_time, um, time_fmt)        # zkouška = výsledek (neparsovat dvakrát)
            except ValueError:
                c_time, note = ROWS, "rows_auto"
        if c_time == ROWS:
            sigs = [c for c in cols if c not in tcols and np.isfinite(to_num(df[c])).mean() > 0.5]
            return Signals(row_time(len(df), row_dt, um), sigs, _memo(lambda c: to_num(df[c])), None, [ROWS], note)
        v, origin = parsed if parsed is not None else _parse(df, c_time, um, time_fmt)
        t0 = float(np.nanmin(v))
        sigs = [c for c in cols if c != c_time and c not in tcols]
        return Signals(v - t0, sigs, _memo(lambda c: to_num(df[c])),
                       (origin + pd.Timedelta(seconds=t0)) if origin is not None else None, [c_time])
    t0 = float(wide["t"].min())
    wide["t"] -= t0
    return Signals(wide["t"].to_numpy(float), [c for c in wide.columns if c != "t"],
                   _memo(lambda c: wide[c].to_numpy(float)), (origin + pd.Timedelta(seconds=t0)) if origin is not None else None,
                   src)


@dataclass
class Grid:
    """Veličiny smyčky na společné mřížce (inženýrské jednotky)."""
    t: np.ndarray
    Ts: float
    T0: float
    pv_e: np.ndarray
    mv_e: np.ndarray
    sp_e: np.ndarray
    dists: list
    has_sp: bool
    Ts0: float = 0.0               # krok dat před zhuštěním (ruční perioda, jinak medián kroku PV); 0 = neznámý

    @property
    def thinned(self):
        """Záznam je delší než mřížka: krok je hrubší než v datech (TICKET-041)."""
        return self.Ts0 > 0 and self.Ts > self.Ts0 * (1 + 1e-9)

    def cut(self, m):
        """Část mřížky podle masky nebo indexů (krok zůstává)."""
        return Grid(self.t[m], self.Ts, self.T0, self.pv_e[m], self.mv_e[m], self.sp_e[m], [d[m] for d in self.dists],
                    self.has_sp, self.Ts0)


def _columns(s, c_pv, c_mv, c_sp, c_d):
    has_sp = c_sp not in (None, "", "—")
    return has_sp, [s.get(c_pv), s.get(c_mv)] + [s.get(c) for c in c_d] + ([s.get(c_sp)] if has_sp else [])


def _grid(t, Ts, T0, rs, n_d, has_sp, Ts0):
    return Grid(t, Ts, T0, rs[0], rs[1], rs[-1] if has_sp else np.full_like(rs[0], np.nan), list(rs[2:2 + n_d]), has_sp,
                Ts0)


def to_grid(s, c_pv, c_mv, c_sp=None, c_d=(), Ts_user=None):
    """Převzorkování PV, MV (podržení hodnoty), SP a měřených poruch na společnou mřížku celého záznamu."""
    has_sp, cols = _columns(s, c_pv, c_mv, c_sp, c_d)
    t, Ts, rs, T0, Ts0 = resample_grid(s.t_all, cols, zoh={1}, Ts_user=Ts_user, ref=0)
    return _grid(t, Ts, T0, rs, len(c_d), has_sp, Ts0)


def part_step(g, spans, limit=MAX_PART):
    """Krok, se kterým se úseky `spans` čtou: krok dat, nebo hrubší, aby vzorků nebylo víc než `limit`."""
    return max(g.Ts0, sum(b - a for a, b in spans) / (limit - 1))


def part_grid(s, g, c_pv, c_mv, c_sp, c_d, spans, Ts):
    """Veličiny smyčky jen v úsecích `spans` [(od, do) s na ose mřížky g] s krokem Ts přímo ze signálů."""
    has_sp, cols = _columns(s, c_pv, c_mv, c_sp, c_d)
    t, rs = resample_spans(s.t_all, cols, {1}, g.T0, Ts, spans)
    return _grid(t, Ts, g.T0, rs, len(c_d), has_sp, g.Ts0)


def on_grid(s, g, col, zoh=False):
    """Libovolný sloupec převzorkovaný na mřížku g (např. poloha ventilu, sloupce jiné smyčky)."""
    v = s.get(col)
    m = np.isfinite(s.t_all) & np.isfinite(v)
    tv, cv = s.t_all[m], v[m]
    o = np.argsort(tv)
    tv, cv = tv[o], cv[o]
    if len(tv) < 2:
        return np.full_like(g.t, np.nan)
    if zoh:
        j = np.clip(np.searchsorted(tv, g.t + g.T0, side="right") - 1, 0, len(tv) - 1)
        return cv[j]
    return np.interp(g.t + g.T0, tv, cv)


def loop_grid(s, c_pv, c_mv, c_sp=None, Ts_user=None, window=None):
    """Data smyčky v úseku `window` (od, do) [s] nebo v celém záznamu v kroku dat (nejvýš MAX_PART vzorků)."""
    g = to_grid(s, c_pv, c_mv, c_sp, (), Ts_user)
    a, b = window or (0.0, float(g.t[-1]))
    a, b = max(0.0, float(a)), min(float(b), float(g.t[-1]))
    if g.thinned and b > a:
        return part_grid(s, g, c_pv, c_mv, c_sp, (), [(a, b)], part_step(g, [(a, b)]))
    return g.cut((g.t >= a) & (g.t <= b))


DEMO_SET1 = (-2.0, 200.0, 0.0)     # „současné“ parametry ukázkové smyčky (odtokový ventil → záporné zesílení)
DEMO_DISTS = ["FI100.Inflow"]                     # měřená porucha ukázkových dat


def demo_frame():
    """Ukázková data (hladina s odtokovým ventilem a měřeným přítokem) jako tabulka se společným časem."""
    from ..core import demo_data
    t, sp, pv, mv, q = demo_data()
    return pd.DataFrame({"Time": t, "LIC101.SP": sp, "LIC101.PV": pv, "LIC101.MV": mv, "FI100.Inflow": q})


def stats(grid, c_d=()):
    """Statistika veličin smyčky na mřížce (inženýrské jednotky): [(název, min, max, průměr, směr. odchylka)]."""
    rows = [("PV", grid.pv_e), ("MV", grid.mv_e)] + ([("SP", grid.sp_e)] if grid.has_sp else [])
    rows += [(str(n), d) for n, d in zip(c_d, grid.dists)]
    out = []
    for name, x in rows:
        x = np.asarray(x, float)
        x = x[np.isfinite(x)]
        out.append((name,) + ((float(x.min()), float(x.max()), float(x.mean()), float(x.std())) if len(x)
                              else (np.nan,) * 4))
    return out
