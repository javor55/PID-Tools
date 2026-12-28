"""
Identifikace: nastavení, režim MAN / AUTO a kombinovaná identifikace, identifikace a dofitování, ruční úpravy
parametrů, aktuálnost modelu, křížové ověření, nejistota a shoda modelu s daty (M4b).
"""
from dataclasses import replace

import numpy as np

from ...core import pd_z, predict, predict_windows
from .. import model as mdl
from .. import tuning as tun
from .. import windows as wn
from .base import FitState, WsBase


class IdentMixin(WsBase):
    """Část pracovního prostoru – metody pracují se stavem Workspace (self)."""

    # ---- identifikace
    def id_settings(self):
        return mdl.IdSettings(tuple(self.get("chosen")), float(self.get("thmax")), self.get("dist_level"),
                              float(self.get("dist_strength")), self.get("gain_sign"), bool(self.get("id_stic")))

    def fit_key(self):
        key = mdl.fit_key(self.fname, tuple(self.id_rng), self.id_settings(), self.norm, self.id_step, self.c_pv,
                          self.c_mv, self.c_d, self.layout == "long") + (tuple(self.dkinds()),)
        if self.inputs_mode:
            key = key + ("win", tuple(self.win_idx), self.excl_key, tuple(self.dsigns()))
            mix = self.mixed()
            if mix:
                key = key + ("mix", tuple(self.mv_modes()), tuple(sorted((k, str(v)) for k, v in mix["ctrl"].items())))
        return key

    @property
    def id_closed(self):
        """Identifikace z dat v AUTO (nepřímá metoda se Set 1) – jen se sloupcem SP; „auto“ podle záznamu."""
        return self.grid is not None and self.grid.has_sp and self.id_mode_eff == "cl"

    # ---- ruční (MAN) / automatická (AUTO) smyčka v záznamu
    @property
    def id_mode(self):
        m = self.get("id_mode")
        return m if m in ("auto", "open", "cl") else "auto"

    def loop_det(self):
        """Úseky MAN / AUTO celého záznamu (spočtené jednou pro soubor a signály)."""
        from .. import loopmode as lm
        key = (self.fname, len(self.t), str(self.c_mv), str(self.c_pv), str(self.c_sp))
        if getattr(self, "_lm_det", (None,))[0] != key:
            self._lm_det = (key, lm.detect(self.t, self.mv, self.pv, self.sp if self.grid.has_sp else None))
        return self._lm_det[1]

    def auto_frac(self):
        """Podíl AUTO v úseku identifikace (společný úsek, nebo úseky MV)."""
        from .. import loopmode as lm
        det = self.loop_det()
        if self.inputs_mode:
            m = np.zeros(len(self.t), bool)
            for a, b in self.wins_s.get("MV", []):
                m |= (self.t >= a) & (self.t <= b)
            return float(det["auto"][m].mean()) if m.any() else 0.0
        return lm.frac_in(det, self.t, *self.rng)

    @property
    def id_mode_eff(self):
        """Použitý režim identifikace („open“ / „cl“) – u „auto“ podle podílu AUTO v úseku a buzení SP."""
        from .. import closedloop as cl
        from .. import loopmode as lm
        if self.grid is None or self.inputs_mode:      # úseky podle vstupů: režim má každý úsek MV (mv_modes)
            return "open"
        has_sp = self.grid.has_sp
        ex = cl.excitation(*self._loop_data())["ok"] if has_sp else False
        return lm.resolve_mode(self.id_mode, self.auto_frac(), has_sp, ex, self.set1_ok)

    @property
    def set1_ok(self):
        """Set 1 je skutečný regulátor ze záznamu (ne výchozí zástupné hodnoty) – podmínka identifikace v AUTO."""
        return not tun.is_placeholder(float(self.get("set1_gain")), float(self.get("set1_ti")),
                                      float(self.get("set1_td")))

    # ---- režim úseků MV (kombinovaná identifikace: ruční úseky + úseky v AUTO)
    def wmode_over(self):
        return {str(k): str(v) for k, v in (self.get(f"wmode|{self.fname}") or [])}

    def mv_modes(self):
        """Režim každého úseku MV („man“ / „auto“) – volba, jinak rozpoznání v záznamu; bez SP vše ručně."""
        if not self.inputs_mode or self.grid is None:
            return []
        choice = self.id_mode if self.grid.has_sp else "open"
        return wn.mv_modes(self.t, self.wins_s.get("MV", []), self.loop_det(), self.wmode_over(), choice, self.set1_ok)

    def set_mv_mode(self, k, mode):
        wmv = self.wins_s.get("MV", [])
        if k < len(wmv):
            ov = self.wmode_over()
            ov[wn.mode_key(wmv[k])] = mode
            self.set(**{f"wmode|{self.fname}": [[a, b] for a, b in ov.items()]})

    def mixed(self):
        """Kombinovaná identifikace: dict(sp, ctrl, open, closed, open_mv), nebo None (žádný úsek MV v AUTO)."""
        modes = self.mv_modes()
        if "auto" not in modes or not self.grid.has_sp:
            return None
        g = self.win_grid
        op, cl_, nmv = wn.mode_indices(g.t, self.wins_s, self.c_d, self.win_min, modes)
        return dict(sp=self.P(g.sp_e), ctrl=self.set_ctrl_plain(1), open=op, closed=cl_, open_mv=nmv)

    def manual_span(self):
        from .. import loopmode as lm
        return lm.manual_span(self.loop_det(), self.t, self.mv, *self.rng)

    def narrow_to_manual(self):
        """Úsek identifikace (u úseků podle vstupů úsek MV) na nejdelší ruční část se skokem MV."""
        span = self.manual_span()
        if not span:
            return False
        if self.inputs_mode:
            self.set_wins("MV", [span])
        else:
            self.rng = (float(span[0]), float(span[1]))
        return True

    def identify(self, progress=None):
        """
        Identifikace zvolených modelů: na společném úseku (v AUTO i doladění v uzavřené smyčce), nebo z úseků podle
        vstupů (s kontrolními odhady po úsecích). Vrací chyby [(kód, text)]. Modely na sobě nezávisí: úloha je počítá
        ve více procesech (`identify_one`) a výsledky pak složí (`identify_join`).
        """
        out = []
        for i, c in enumerate(self.id_settings().chosen):
            if progress:
                progress(i, c)
            out.append(self.identify_one(c))
        return self.identify_join(out)

    def identify_one(self, code):
        """Identifikace jednoho modelu beze změny stavu: ({kód: výsledek} nebo {}, chyby [(kód, text)])."""
        s = replace(self.id_settings(), chosen=(code,))
        if self.inputs_mode:
            if not self.win_idx:
                return {}, []
            res, errs = mdl.identify_windows_all(*self.win_data(), s, self.dkinds(), self.dsigns(), mixed=self.mixed(),
                                                 d_full=list(self.grid.dists))
            for c in res:
                res[c]["dv_chk"] = self.window_checks(c, res[c])
            return res, errs
        ts, pv, mv, d = self.segment()
        Ts = self.seg.Ts
        res, errs = mdl.identify_all(ts, pv, mv, Ts, d, s, d_full=list(self.grid.dists), dkinds=self.dkinds())
        if res and self.id_closed:
            res, e2 = mdl.identify_cl_all(res, ts, self.P(self.seg.sp_e), pv, mv, Ts, d, dict(self.set_ctrl_plain(1)), s)
            errs = errs + e2
        return res, errs

    def identify_join(self, parts):
        """Výsledky `identify_one` v pořadí zvolených modelů → fit prostoru; vrací chyby [(kód, text)]."""
        if self.inputs_mode and not self.win_idx:
            return [("—", "err_no_windows")]
        res = {c: r for one, _ in parts for c, r in one.items()}
        errs = [e for _, es in parts for e in es]
        if res:
            self.fit = FitState(res=res, dnames=list(self.c_d), key=self.fit_key())
            self.settings["mcode"] = mdl.best(res)
            for c in res:
                self.reset_edits(c)
        return errs

    def window_checks(self, code, r):
        """Zesílení MV a poruch zvlášť v každém jejich úseku (kontrola, zda úseky souhlasí)."""
        t, pv, mv, Ts, d, _idx, valid = self.win_data()
        return wn.window_checks(code, r, t, pv, mv, Ts, d, self.wins_s, valid, self.dsigns(), self.c_d,
                                d_full=list(self.grid.dists))

    def refit(self, code, fixed, stic_fixed=None):
        """Dofitování modelu se zafixovanými parametry ({"p<i>": v, "d<j>_<i>": v}) a zvolenými strukturami poruch."""
        r0 = self.fit_res()[code]
        dk = [wn.dsel(self.get, code, r0, j) for j in range(len(r0["pdl"]))]
        full = list(self.grid.dists)
        mix = self.mixed()
        if r0.get("method") == "win" and self.inputs_mode and mix and mix["closed"]:
            r = mdl.identify_mixed(code, *self.win_data(), self.id_settings(), dk, self.dsigns(), mix, fixed, d_full=full)
            r["dv_chk"] = self.window_checks(code, r)
        elif r0.get("method") == "win" and self.inputs_mode:
            r = mdl.identify_windows(code, *self.win_data(), self.id_settings(), dk, self.dsigns(), fixed, d_full=full)
            r["dv_chk"] = self.window_checks(code, r)
        else:
            ts, pv, mv, d = self.segment()
            r = mdl.identify(code, ts, pv, mv, self.seg.Ts, d, self.id_settings(), fixed, stic_fixed, d_full=full,
                             dkinds=dk)
        self.fit_res()[code] = r
        self.reset_edits(code)

    def cross_validate(self, progress=None):
        """Křížové ověření (úseky podle vstupů): fit bez každého úseku a shoda na něm. {kód: [FIT]}."""
        from ...core import cross_validate
        data = self.win_data()
        out = {}
        sets = self.id_settings()
        items = [(c, r) for c, r in self.fit_res().items() if r.get("method") == "win"]
        for i, (c, r) in enumerate(items):
            if progress:
                progress(i, c)
            out[c] = cross_validate(c, *data, theta_max=sets.th_max, sign=mdl.SIGN[sets.gain_sign],
                                    dsign=tuple(self.dsigns()), dstruct=wn.structs(c, r), d_full=list(self.grid.dists))
        self.cv = dict(key=self.fit_key(), res=out)
        return out

    def fixed_from_settings(self, code):
        """Zafixované parametry podle zaškrtnutí (klíče fx|… jako ve webu) a aktuálních hodnot."""
        m = self.model
        p, pdl = m[1], m[2]
        n_d = len(pdl)
        z = [list(pd_z(d)) for d in pdl]
        return mdl.fixed_params(p, [bool(self.get(f"fx|{code}|{i}")) for i in range(len(p))], z,
                                [[bool(self.get(f"fx|{code}|d{j}|{i}")) for i in range(4)] for j in range(n_d)])

    def reset_edits(self, code):
        r = self.fit_res()[code]
        for i, v in enumerate(r["p"]):
            self.settings[f"ed|{code}|{i}"] = float(v)
        self.settings[f"ed|{code}|stic"] = float(r.get("stic", 0.0) or 0.0)
        for j, pd_ in enumerate(r["pdl"]):
            self.settings.pop(f"dsel|{code}|{j}", None)          # struktura poruchy zpět na identifikovanou
            self.set_dist_ed(code, j, pd_)

    def model_stic(self, code, r):
        """Stikce modelu [% MV] – ruční hodnota (ed|kód|stic), jinak z identifikace."""
        v = self.get(f"ed|{code}|stic")
        return float(r.get("stic", 0.0) or 0.0) if v is None else float(v or 0.0)

    def stic_fixed(self, code):
        """Zafixovaná stikce při dofitování (zaškrtnutí fx|kód|stic), jinak None (odhaduje se)."""
        return float(self.get(f"ed|{code}|stic", 0.0) or 0.0) if self.get(f"fx|{code}|stic") else None

    def set_dist_ed(self, code, j, pd_):
        """Pole parametrů poruchy j (Kd, Tp, θd, Tp2) z parametrů [Kd, Tp, θd, typ, Tp2]."""
        for i, v in enumerate(pd_z(pd_)):
            self.settings[f"ed|{code}|d{j}|{i}"] = float(v)

    def choose_dist(self, code, j, struct):
        """Jiná struktura přenosu poruchy j (z porovnání při identifikaci) → její parametry do polí."""
        self.settings[f"dsel|{code}|{j}"] = struct
        r = self.fit_res()[code]
        self.set_dist_ed(code, j, wn.dsel_pd(self.get, code, r, j))

    def rescale_if_needed(self):
        """Změnily se jen rozsahy regulátoru → přepočet modelů (jako ve webu). Vrací True při přepočtu."""
        if self.fit is None:
            return False
        new = self.fit_key()
        old = self.fit.get("key")
        if old is None or old == "__restore__":
            self.fit["key"] = new
            return False
        if mdl.only_norm_changed(old, new):
            self.fit["res"], (fK, fKd, _) = mdl.rescale_results(self.fit["res"], old[mdl.NORM], new[mdl.NORM])
            for k in list(self.settings):
                if k.startswith("ed|") and k.endswith("|0"):
                    self.settings[k] = float(self.settings[k]) * (fKd if "|d" in k else fK)
            self.fit["key"] = new
            return True
        return False

    @property
    def stale(self):
        return self.fit is not None and self.fit.get("key") != self.fit_key()

    @property
    def signals_changed(self):
        """Patří identifikace k jiným signálům (jiná PV nebo MV)? Pak se model nepoužije."""
        return self.fit is not None and not wn.fit_signals_ok(self.fit.get("key"), self.fname, self.c_pv, self.c_mv)

    @property
    def model(self):
        """Model pro ladění (kód, parametry, parametry poruch) – nafitovaný s ručními úpravami, nebo None."""
        if self.fit is None or self.fit.get("dnames") != list(self.c_d) or self.signals_changed:
            return None
        code = self.get("mcode")
        if code not in self.fit["res"]:
            return None
        r = self.fit_res()[code]
        p = [self.get(f"ed|{code}|{i}", v) for i, v in enumerate(r["p"])]
        pdl = [wn.dist_from_ed(self.get, code, r, j) for j in range(len(r["pdl"]))]
        p, pdl = mdl.clamp(p, pdl)
        return code, p, pdl

    def bootstrap(self, n=15, progress=None):
        """Nejistota modelu: bootstrap reziduí (n refitů; u dlouhých záznamů doladění od modelu na všech vzorcích)."""
        from ...core import bootstrap_models
        code, p, pdl = self.model
        ts, pv, mv, d = self.segment()
        bs = bootstrap_models(code, ts, pv, mv, self.seg.Ts, d, float(self.get("thmax")), {"p": p, "pdl": pdl}, n=n,
                              progress=progress, local=len(ts) > 1500)
        self.unc = dict(code=code, key=self.fit_key(), ps=[b["p"] for b in bs])
        return self.unc

    def unc_models(self):
        """Varianty modelu z nejistoty (jen pro aktuální model a data)."""
        m = self.model
        if m is None or not self.unc or self.unc["code"] != m[0] or self.unc.get("key") != self.fit_key():
            return []
        return self.unc["ps"]

    def evaluate(self):
        code, p, pdl = self.model
        r = self.fit_res()[code]
        ts, pv, mv, d = self.segment()
        ev = mdl.evaluate(code, p, pdl, self.model_stic(code, r), r.get("level", "none"), r.get("Th"),
                          ts, pv, mv, d, self.seg.Ts)
        if r.get("method") == "win" and self.inputs_mode:   # shoda a průběh modelu jen v úsecích (vlastní posun)
            from ...core import dyn_scale, model_metrics, predict_windows
            t, pv, mv, Ts, d, idx, valid = self.win_data()
            ye, fits, f = predict_windows(code, p, pdl, t, pv, mv, Ts, d, idx, valid)
            ev = dict(ev, fit=f, fits=fits, y_plot=wn.on_axis(self.seg.t, t, ye, Ts))
            mw = np.isfinite(ye) & (valid if valid is not None else True)
            if mw.sum() > 20:
                ev["metrics"] = model_metrics(pv[mw], ye[mw], mv[mw], Ts, dyn_scale(code, p))
                ev["sigma_pv"] = float(np.std(np.diff(pv[mw] - ye[mw])) / np.sqrt(2))
        return ev

    @property
    def win_fit(self):
        """Je aktuální model fitovaný z úseků podle vstupů (a ty jsou zapnuté)?"""
        return self.inputs_mode and self.fit_res()[self.model[0]].get("method") == "win"

    def curve_parts(self):
        """Průběhy modelu {název: (časy, hodnoty)} v kroku dat každé části a full_h (viz app.windows.model_curves)."""
        code, p, pdl = self.model
        r = self.fit_res()[code]
        win = self.win_fit
        rec, g = self.piece(0.0, float(self.t[-1])), self.seg
        seg = None if win else (g.t, self.P(g.pv_e), self.M(g.mv_e), g.Ts, list(g.dists), self.evaluate()["y_plot"])
        return wn.model_curves(code, p, pdl, self.model_stic(code, r),
                               (rec.t, self.P(rec.pv_e), self.M(rec.mv_e), rec.Ts, list(rec.dists)), self.valid_in(rec),
                               self.win_data() if win else None, seg)

    def model_curves(self):
        """Průběhy modelu na mřížce celého záznamu: v úsecích (jinde NaN) a přes celý záznam (viz `curve_parts`)."""
        parts, H = self.curve_parts()
        out = {k: wn.on_axis(self.t, t, y, 1.01 * float(np.median(np.diff(t)))) for k, (t, y) in parts.items()}
        return dict(out, full_h=H)

    def window_fits(self, code):
        """Shody nafitovaného modelu v jednotlivých (sloučených) úsecích podle vstupů [%]."""
        from ...core import predict_windows
        r = self.fit_res()[code]
        return predict_windows(code, r["p"], r["pdl"], *self.win_data())[1]

    def live_fits(self):
        """{kód: FIT na aktuálních úsecích} (úseky podle vstupů; jinak FIT z identifikace)."""
        from ...core import predict_windows
        out = {}
        for c, r in self.fit_res().items():
            if r.get("method") == "win" and self.inputs_mode:
                out[c] = predict_windows(c, r["p"], r["pdl"], *self.win_data())[2]
            else:
                out[c] = r["fit"]
        return out

    # ---- ověření na jiném úseku (M1)
    def val_rng(self):
        """Ověřovací úsek (od, do) [s]; výchozí celý záznam."""
        v = self.get("val_rng")
        end = float(self.t[-1])
        if v and len(v) == 2 and 0 <= float(v[0]) < float(v[1]) <= end + 1e-9:
            return float(v[0]), float(v[1])
        return 0.0, end

    def validate(self, rv, mode="pred", which=1):
        """
        Ověření aktuálního modelu na úseku rv: metriky na úseku identifikace a ověřovacím, predikce PV z MV
        (mode „pred“), nebo simulace smyčky se Sadou 1/2 na záznamu (mode „cl“, potřebuje SP). Průběhy v inženýrských
        jednotkách. Vrací dict(rng, overlap, id, val, verdict, t, sp, pv, mv, sim_pv, sim_mv, fit_pv, fit_mv, stable).
        """
        code, p, pdl = self.model
        r = self.fit_res()[code]
        g = self.piece(*rv)
        stic = self.model_stic(code, r)
        if len(g.t) < 20:
            raise ValueError("short")
        tv, pv, mv, d = g.t - g.t[0], self.P(g.pv_e), self.M(g.mv_e), list(g.dists)
        ev = mdl.evaluate(code, p, pdl, stic, r.get("level", "none"), r.get("Th"), tv, pv, mv, d, g.Ts)
        out = dict(rng=rv, overlap=mdl.overlap(rv, self.id_rng), id=self.evaluate()["metrics"], val=ev["metrics"],
                   t=g.t, pv=self.EP(pv), mv=self.EM(mv), sp=None, sim_pv=None, sim_mv=None, fit_pv=None,
                   fit_mv=None, stable=True)
        if mode == "pred":
            yv, fv = predict(code, p, pdl, tv, pv, mv, d, g.Ts, stic)
            out.update(sim_pv=self.EP(yv), fit_pv=float(fv))
            out["verdict"] = "same" if out["overlap"] > 0.5 else ("ok" if fv >= 70 else "weak")
            self._remember_validation(out["verdict"])
            return out
        if not g.has_sp:
            raise ValueError("no sp")
        ctrl = self.set_ctrl(1 if which == 1 else 2)
        ctrl.update(Stic=stic, ValveChar=self.get("vchar_last"))
        vr = mdl.validate_cl(code, p, pdl, ctrl, tv, self.P(g.sp_e), pv, mv, d, g.Ts, float(self.get("samp")))
        out.update(sp=self.EP(self.P(g.sp_e)), stable=vr["stable"], fit_pv=vr["fit_pv"], fit_mv=vr["fit_mv"])
        if vr["stable"]:
            out.update(sim_pv=self.EP(vr["PV"]), sim_mv=self.EM(vr["MV"]), sim_t=g.t[0] + vr["t"])
        out["verdict"] = ("same" if out["overlap"] > 0.5 else "ok" if (vr["fit_pv"] or 0) >= 60 else "weak") \
            if vr["stable"] else "unstable"
        self._remember_validation(out["verdict"])
        return out

    # ---- výsledek validace pro průvodce (platí jen pro model, který byl ověřen)
    def _model_sig(self):
        m = self.model
        return None if m is None else (m[0], tuple(round(float(x), 9) for x in m[1]))

    def _remember_validation(self, verdict):
        """0 dobrá, 1 stejný úsek jako identifikace, 2 slabá / nestabilní – spolu s otiskem ověřeného modelu."""
        self.val_status = (self._model_sig(), {"ok": 0, "same": 1}.get(verdict, 2))

    def validation_status(self):
        """Výsledek poslední validace, pokud patří k aktuálnímu modelu; jinak None (neprovedena)."""
        v = self.val_status
        if not isinstance(v, tuple) or v[0] is None or v[0] != self._model_sig():
            return None
        return v[1]

    # ---- uzavřená smyčka (M2): Set 1 ze záznamu, jeho kontrola, buzení
    def _loop_data(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(SP, PV, MV) úseku identifikace v % rozsahů, v kroku dat."""
        g = self.seg
        return self.P(g.sp_e), self.P(g.pv_e), self.M(g.mv_e)

    def excitation(self):
        """Buzení v úseku identifikace (změny SP, rozkmit MV) – bez SP None."""
        from .. import closedloop as cl
        if not self.grid.has_sp:
            return None
        return cl.excitation(*self._loop_data())

    def estimate_set1(self):
        """Set 1 = PI regulátor odhadnutý ze záznamu (úsek identifikace); při úspěchu se zapíše do nastavení."""
        from .. import closedloop as cl
        est = cl.estimate_ctrl(*self._loop_data(), self.seg.Ts)
        if est["ok"]:
            ti = float(est["ti"]) if np.isfinite(est["ti"]) else 1e9
            self.set(set1_gain=float(est["gain"]), set1_ti=ti, set1_td=0.0)
        return est

    def check_set1(self):
        """Odpovídá Set 1 regulátoru v záznamu? Simulace smyčky s vybraným modelem; None bez modelu nebo SP."""
        from .. import closedloop as cl
        code = self.get("mcode")
        if self.fit is None or code not in self.fit["res"] or not self.grid.has_sp:
            return None
        r = self.fit_res()[code]
        ts, pv, mv, d = self.segment()
        return cl.check_set1(code, r["p"], r["pdl"], ts, self.P(self.seg.sp_e), pv, mv, d, self.seg.Ts,
                             self.set_ctrl_plain(1))

    # ---- odezva na skok a porovnání modelů
    def compare_models(self):
        """Predikce každého nafitovaného modelu na úseku identifikace: (t, PV, {kód: (průběh, FIT)}) v jednotkách PV."""
        ts, pv, mv, d = self.segment()
        g = self.seg
        out = {}
        for c, r in self.fit_res().items():
            if r.get("method") == "win" and self.inputs_mode:
                win = self.win_data()
                ye, _fits, f = predict_windows(c, r["p"], r["pdl"], *win)
                y = wn.on_axis(g.t, win[0], ye, win[3])
            else:
                y, f = predict(c, r["p"], r["pdl"], ts, pv, mv, d, g.Ts, self.model_stic(c, r))
            out[c] = (self.EP(np.asarray(y, float)), float(f))
        return g.t, self.EP(pv), out
