"""
Data smyčky: načtení souboru, výběr sloupců, převzorkování, úsek identifikace (společný i podle vstupů),
vyřazení dat podle mezí, kvalita dat a náhled (M4a).
"""
from typing import Any

import numpy as np
import pandas as pd

from .. import dataset as ds
from .. import model as mdl
from .. import segments as sg
from .. import windows as wn
from ..dataio import read_table
from ..guess import guess_roles
from ..loop import range_for
from .base import WinData, WsBase

AUTO_LEAD = 6 * 3600.0      # náběh před úsekem MV v AUTO, který kombinovaná identifikace může použít [s] (app.closedloop)
MAX_PARTS = 4               # kolik naposledy čtených úseků v původním vzorkování se drží v paměti


class DataMixin(WsBase):
    """Část pracovního prostoru – metody pracují se stavem Workspace (self)."""

    # ---- data
    def load_frame(self, df, name, layout=None, sig=None, progress=None, **opts):
        """
        Nová tabulka: rozložení, signály, odhad sloupců, celý záznam jako úsek identifikace. `opts` = volby čtení
        tabulky zdroje (time_fmt, unit, c_time, c_tag, c_val, row_dt); bez nich se sloupce času odhadnou.
        `sig` = signály téže tabulky už přečtené se stejnými volbami (zdroj, jiná smyčka) – tabulka se znovu neparsuje.
        `progress(fáze)`: „time“ (rozvržení a čas), „loops“ (mřížka smyčky).
        """
        note = progress or (lambda _phase: None)
        note("time")
        self.df, self.fname = df, name
        self.layout = layout or ds.default_layout(df)
        self.time_fmt, self.unit = opts.get("time_fmt") or self.time_fmt, opts.get("unit") or self.unit
        self.c_time, self.c_tag, self.c_val = opts.get("c_time"), opts.get("c_tag"), opts.get("c_val")
        if opts.get("row_dt"):
            self.row_dt = float(opts["row_dt"])
        self.sig = sig if sig is not None else self._signals()
        g = guess_roles(self.sig.sigs, self.sig.get)
        self.c_pv, self.c_mv = g["pv"], g["mv"]
        self.c_sp = g["sp"] or "—"
        self.c_d, self.c_pos = [], g["pos"] or "—"
        self.fit = None
        self.wins, self.excl = {}, {}
        note("loops")
        self.update_grid(reset_range=True)

    def load_file(self, path):
        with open(path, "rb") as f:
            raw = f.read()
        self.load_frame(read_table(str(path), raw), str(path).replace("\\", "/").rsplit("/", 1)[-1])

    def load_demo(self):
        self.load_frame(ds.demo_frame(), "demo")
        self.c_d = list(ds.DEMO_DISTS)
        if (self.get("set1_gain"), self.get("set1_ti")) == (1.0, 100.0):
            g, ti, td = ds.DEMO_SET1
            self.set(set1_gain=g, set1_ti=ti, set1_td=td)
        self.update_grid()

    def _signals(self):
        sig = ds.signals(self.df, self.layout, self.time_fmt, self.unit, self.c_time, self.c_tag, self.c_val,
                         self.row_dt)
        if sig.origin is None and self.origin_hint is not None:      # čas ve zdroji je v sekundách, hodiny zná zdroj
            sig.origin = self.origin_hint + pd.Timedelta(seconds=float(np.nanmin(sig.t_all)))
        return sig

    def swap_data(self, df, name, layout=None, sig=None, **opts):
        """
        Jiná data (jiný posun, rozvržení nebo složení zdrojů) při zachování smyčky: vybrané sloupce, úsek, úseky podle
        vstupů, vyřazení a nastavení zůstanou, pokud sloupce v nových datech jsou; nafitované modely se zahodí
        (jsou ze starých dat).
        """
        keep = (self.c_pv, self.c_mv, self.c_sp, list(self.c_d), self.c_pos, self.rng, self.wins, self.excl)
        self.load_frame(df, name, layout, sig=sig, **opts)
        pv, mv, sp, dd, pos, rng, wins, excl = keep
        have = set(self.sig.sigs)
        if pv in have and mv in have:
            self.set_columns(pv, mv, sp if sp in have else "—", [c for c in dd if c in have],
                             pos if pos in have else "—")
            self.wins, self.excl = wins, excl
            if 0 <= rng[0] < rng[1] <= self.grid.t[-1]:
                self.rng = rng

    def set_layout(self, layout, time_fmt=None, unit=None, c_time=None, c_tag=None, c_val=None, row_dt=None):
        if layout != self.layout:
            c_time = c_tag = c_val = None
        if row_dt:
            self.row_dt = float(row_dt)
        self.layout, self.time_fmt, self.unit = layout, time_fmt or self.time_fmt, unit or self.unit
        self.c_time, self.c_tag, self.c_val = c_time, c_tag, c_val
        self.sig = self._signals()
        for c in ("c_pv", "c_mv"):
            if getattr(self, c) not in self.sig.sigs:
                g = guess_roles(self.sig.sigs, self.sig.get)
                self.c_pv, self.c_mv, self.c_sp = g["pv"], g["mv"], g["sp"] or "—"
                self.c_d = []
                break
        self.update_grid(reset_range=True)

    def set_columns(self, c_pv, c_mv, c_sp="—", c_d=(), c_pos="—"):
        self.c_pv, self.c_mv, self.c_sp, self.c_d, self.c_pos = c_pv, c_mv, c_sp or "—", list(c_d), c_pos or "—"
        self.update_grid()

    def update_grid(self, reset_range=False):
        self.grid = ds.to_grid(self.sig, self.c_pv, self.c_mv, self.c_sp, self.c_d, self.ts_user)
        self._parts = {}
        for k, x in (("pv", self.grid.pv_e), ("mv", self.grid.mv_e)):      # rozsah PIDConL podle dat, dokud není zadán
            lo, hi = range_for((self.get(f"{k}_lo", 0.0), self.get(f"{k}_hi", 100.0)), x, bool(self.get(f"{k}_rng_user")))
            self.settings[f"{k}_lo"], self.settings[f"{k}_hi"] = lo, hi
        if reset_range or not (0 <= self.rng[0] < self.rng[1] <= self.grid.t[-1]):
            self.rng = (0.0, float(self.grid.t[-1]))
        if self.get("thmax") is None:
            self.settings["thmax"] = round(0.4 * (self.rng[1] - self.rng[0]), 1)

    @property
    def has_data(self):
        return self.grid is not None

    @property
    def t(self):
        return self.grid.t

    @property
    def pv(self):
        return self.P(self.grid.pv_e)

    @property
    def mv(self):
        return self.M(self.grid.mv_e)

    @property
    def sp(self):
        return self.P(self.grid.sp_e)

    # ---- úseky v původním vzorkování (TICKET-041): mřížka celého záznamu je u dlouhých souborů zhuštěná (nejvýš 30 001
    # vzorků), takže skok MV vidí až o celý krok později – výpočty v úseku proto čtou jeho data přímo ze signálů
    def _part(self, spans):
        """Úseky [(od, do) s] zhuštěného záznamu v kroku dat (nejvýš ds.MAX_PART vzorků); naposledy čtené se drží."""
        key = tuple((float(a), float(b)) for a, b in spans)
        p = self._parts.get(key)
        if p is None:
            if self.sig is None:                    # kopie pro úlohu nese jen úseky identifikace (Workspace.lean)
                raise RuntimeError("úsek není v kopii pro úlohu")
            p = ds.part_grid(self.sig, self.grid, self.c_pv, self.c_mv, self.c_sp, self.c_d, key,
                             ds.part_step(self.grid, key))
            while len(self._parts) >= MAX_PARTS:
                self._parts.pop(next(iter(self._parts)), None)
            self._parts[key] = p
        return p

    def piece(self, a, b):
        """Souvislý úsek (od, do) [s] v kroku dat jako mřížka; u nezhuštěného záznamu část společné mřížky."""
        g = self.grid
        return self._part([(a, b)]) if g.thinned else g.cut((g.t >= a) & (g.t <= b))

    @property
    def seg(self):
        """Data úseku identifikace (`id_rng`) v kroku dat."""
        return self.piece(*self.id_rng)

    def _win_spans(self):
        """Úseky podle vstupů, které se čtou v kroku dat (s okrajem a u MV v AUTO s náběhem), sloučené a oříznuté."""
        end, W, lim = float(self.t[-1]), self.wins_s, self.win_min
        sp = [(w[0] - (AUTO_LEAD if m == "auto" else 0.0), w[1]) for w, m in zip(W.get("MV", []), self.mv_modes())
              if w[1] - w[0] > lim]
        sp += [(a, b) for c in self.c_d for a, b in W.get(str(c), []) if b - a > lim]
        pad = 2 * ds.part_step(self.grid, sp)       # aspoň dva vzorky mezi úseky, jinak by se sousední úseky sloučily
        out: list[tuple[float, float]] = []
        for a, b in sorted((max(0.0, a - pad), min(end, b + pad)) for a, b in sp):
            if out and a <= out[-1][1]:
                out[-1] = (out[-1][0], max(out[-1][1], b))
            else:
                out.append((a, b))
        return out

    @property
    def win_grid(self):
        """Mřížka, na které se počítají úseky podle vstupů (indexy `win_idx`): celý záznam, u zhuštěného jen úseky."""
        if not self.grid.thinned:
            return self.grid
        spans = self._win_spans()
        return self._part(spans) if spans else self.grid

    @property
    def win_min(self):
        """Kratší úsek podle vstupů se nepočítá [s]."""
        g = self.grid
        low = float(self.t[-1] / 1000)
        return max(g.Ts0, min(low, 30 * g.Ts0)) if g.thinned else float(max(g.Ts, low))

    @property
    def id_step(self):
        """Krok, se kterým se identifikuje [s]: krok dat, u příliš dlouhého úseku hrubší (nejvýš ds.MAX_PART vzorků)."""
        g = self.grid
        if not g.thinned:
            return float(g.Ts)
        spans = self._win_spans() if self.inputs_mode else [self.id_rng]
        return float(ds.part_step(g, spans)) if spans else float(g.Ts)

    @property
    def n_src(self):
        """Počet vzorků záznamu v kroku dat (před zhuštěním mřížky)."""
        g = self.grid
        return int(np.floor(g.t[-1] / g.Ts0 + 1e-6)) + 1 if g.thinned else len(g.t)

    # ---- úsek identifikace (společný úsek, nebo úseky podle vstupů – pak rozpětí všech úseků)
    @property
    def win_mode(self):
        return self.get("win_mode") if self.get("win_mode") in ("common", "inputs") else "common"

    @property
    def inputs_mode(self):
        return self.win_mode == "inputs"

    @property
    def wins_s(self):
        """Úseky {vstup: [[od, do]]} pro MV a všechny poruchy (MV výchozí = společný úsek)."""
        return wn.with_defaults(self.wins, self.c_d, self.rng)

    def set_wins(self, inp, wins):
        W = self.wins_s
        W[str(inp)] = [[float(min(a, b)), float(max(a, b))] for a, b in wins if abs(b - a) > 0]
        self.wins = W

    @property
    def win_idx(self):
        """Úseky podle vstupů jako indexy do `win_grid`."""
        return wn.indices(self.win_grid.t, self.wins_s, self.c_d, self.win_min)[0]

    @property
    def id_rng(self):
        """Rozpětí dat identifikace: společný úsek, nebo od začátku prvního do konce posledního úseku podle vstupů."""
        if self.inputs_mode:
            if self.grid.thinned:               # začátek a konec přesně, ne na vzorek zhuštěné mřížky
                span = wn.span(self.wins_s, self.c_d, self.win_min, float(self.t[-1]))
            else:
                span = wn.indices(self.t, self.wins_s, self.c_d, self.win_min)[1]
            if span:
                return span
        return self.rng

    @property
    def sel_mask(self):
        """Úsek identifikace na mřížce celého záznamu (pro přehledy; data k výpočtům dává `seg`)."""
        a, b = self.id_rng
        return (self.t >= a) & (self.t <= b)

    def excl_rows(self):
        """Vyřazení dat: [(signál, zap, min, max, rozsah)] – PV a MV podle rozsahů (zapnuto), poruchy podle dat."""
        g = self.grid
        rows = [("PV", g.pv_e, (self.pv_lo, self.pv_hi), True),
                ("MV", g.mv_e, (float(self.get("mvl_lo", self.mv_lo)), float(self.get("mvl_hi", self.mv_hi))), True)]
        for nm, d in zip(self.c_d, g.dists):
            rows.append((str(nm), d, (float(np.nanmin(d)), float(np.nanmax(d))), False))
        out = []
        for nm, _x, (lo, hi), on in rows:
            e = self.excl.get(nm) or [on, lo, hi]
            out.append((nm, bool(e[0]), float(e[1]) if e[1] is not None else lo, float(e[2]) if e[2] is not None else hi,
                        (hi - lo) if hi > lo else 1.0))
        return out

    def valid_in(self, g):
        """Vzorky mřížky g, které se počítají do fitu (úseky podle vstupů; mimo meze vyřazeno); None = všechny."""
        if not self.inputs_mode:
            return None
        rows = self.excl_rows()
        return mdl.valid_mask(len(g.t), [(x, r[4]) for x, r in zip([g.pv_e, g.mv_e] + list(g.dists), rows)],
                              [(r[1], r[2], r[3]) for r in rows], float(self.excl_tol))

    @property
    def valid(self):
        """Platné vzorky na mřížce celého záznamu (graf)."""
        return self.valid_in(self.grid)

    def win_data(self) -> WinData:
        """Podklady výpočtů z úseků podle vstupů: (t, PV, MV v %, krok, poruchy, indexy úseků, platné vzorky)."""
        g = self.win_grid
        return g.t, self.P(g.pv_e), self.M(g.mv_e), g.Ts, list(g.dists), self.win_idx, self.valid_in(g)

    @property
    def excl_key(self):
        return (tuple((r[1], r[2], r[3]) for r in self.excl_rows()), float(self.excl_tol))

    def dkinds(self):
        """Typ přenosu každé poruchy pro identifikaci (jako MV / auto / struktura P0D … I1D)."""
        out = []
        for dn in self.c_d:
            k = wn.flat_kinds(self.get(f"dkind|{dn}", "pv"))
            out.append(k if k in mdl.DIST_CHOICES else "pv")
        return out

    def dsigns(self):
        return [mdl.SIGN.get(self.get(f"dsign|{dn}", "auto"), 0) for dn in self.c_d]

    def segment(self):
        """(ts, pv, mv, poruchy) úseku identifikace v %; čas od začátku úseku."""
        g = self.seg
        return g.t - g.t[0], self.P(g.pv_e), self.M(g.mv_e), list(g.dists)

    def quality(self, a=None, b=None):
        """Kvalita dat úseku (výchozí: úsek identifikace) včetně stopy komprese historianu."""
        a, b = (self.rng if a is None else (a, b))
        g = self.piece(a, b)
        try:
            return sg.quality(g.t, self.P(g.pv_e), self.M(g.mv_e), self.P(g.sp_e), g.Ts, g.has_sp,
                              float(self.M(self.get("mvl_lo", self.mv_lo))), float(self.M(self.get("mvl_hi", self.mv_hi))),
                              a, b, sg.rep_frac(self.sig.t_all, self.sig.get(self.c_pv), g.T0, a, b),
                              self.model[:2] if self.model else None)
        except Exception:
            return None

    def compression(self):
        """Upozornění na kompresi historianu a nepravidelné vzorkování PV."""
        from ..dataio import compression_warnings
        return compression_warnings(self.sig.t_all, self.sig.get(self.c_pv), "PV")

    def preview(self):
        """Náhled: (převzorkovaná tabulka, statistika, typy sloupců původního souboru)."""
        from ..dataio import TIME_FORMATS, detect_column, time_columns, to_num
        g = self.grid
        df = self.df
        if df is None:
            raise ValueError("preview: tabulka není načtena")
        out: dict[str, Any] = {"t [s]": g.t}
        if self.sig.origin is not None:
            out["datetime"] = self.sig.origin + pd.to_timedelta(g.t + g.T0, unit="s")
        out[f"PV · {self.c_pv}"] = g.pv_e
        out[f"MV · {self.c_mv}"] = g.mv_e
        if g.has_sp:
            out[f"SP · {self.c_sp}"] = g.sp_e
        for nm, d in zip(self.c_d, g.dists):
            out[str(nm)] = d
        res = pd.DataFrame(out)
        num_ = res.drop(columns=["datetime"], errors="ignore")
        stats = pd.DataFrame({"min": num_.min(), "max": num_.max(), "mean": num_.mean(), "NaN": num_.isna().sum()})
        tcols = time_columns(df)
        kinds = {}
        for c in df.columns:
            if c in tcols:
                k = detect_column(df, c)[0]
                kinds[c] = ("time", k if k in TIME_FORMATS else str(k))
            else:
                kinds[c] = ("num" if np.isfinite(to_num(df[c])).mean() > 0.5 else "text", "")
        return res, stats, kinds
