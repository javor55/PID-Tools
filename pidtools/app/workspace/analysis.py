"""
Diagnostika smyčky nad daty pracovního prostoru: KPI úseku, ventil (oscilace, stikce), hystereze podle polohy
a nelinearita z místních zesílení (M4d). Výpočty jsou v app.diagnostics; tady se jen skládají vstupy ze stavu.
"""
import numpy as np

from .. import diagnostics as dg
from .base import WsBase


class AnalysisMixin(WsBase):
    """Část pracovního prostoru – metody pracují se stavem Workspace (self)."""

    def diag_theta(self):
        """Dopravní zpoždění pro Harrisův index: z modelu, jinak zadané `diag_theta` (G1), výchozí 5 s; + půl SampleTime."""
        user = self.get("diag_theta")
        th = self.model[1][-1] if self.model else (float(user) if user else 5.0)
        return th + float(self.get("samp")) / 2

    def diag_kpis(self, a, b):
        """KPI úseku (od, do) [s] – rozptyl odchylky, IAE, pohyb MV, obraty, na mezi, Harris, oscilace."""
        g = self.piece(a, b)
        lo, hi = float(self.M(self.get("mvl_lo", self.mv_lo))), float(self.M(self.get("mvl_hi", self.mv_hi)))
        return dg.kpis(self, g.t, self.P(g.sp_e), self.P(g.pv_e), self.M(g.mv_e), g.Ts, lo, hi, self.diag_theta(),
                       g.has_sp)

    def valve(self, a, b, integ=False):
        """Oscilace a stikce ventilu v úseku (od, do) [s]; integ = integrační proces (PV jako derivace)."""
        g = self.piece(a, b)
        return dg.valve(self.P(g.sp_e), self.P(g.pv_e), self.M(g.mv_e), g.Ts, g.has_sp, integ)

    def position(self, g):
        """Signál polohy ventilu na mřížce g, nebo None (bez sloupce polohy)."""
        if self.c_pos in (None, "", "—"):
            return None
        from ..dataset import on_grid
        return on_grid(self.sig, g, self.c_pos)

    def hysteresis(self, a, b):
        g = self.piece(a, b)
        pos = self.position(g)
        return None if pos is None else dg.hysteresis(g.mv_e, pos)

    def phase(self, a, b, integ=False):
        """Fázový graf MV–PV úseku v inženýrských jednotkách: (MV, PV) nebo (MV, dPV/dt) u integračního procesu."""
        g = self.piece(a, b)
        y = np.gradient(self.P(g.pv_e), g.Ts) * self.PR / 100 if integ else self.EP(self.P(g.pv_e))
        return self.EM(self.M(g.mv_e)), y

    def pos_scatter(self, a, b):
        """MV vs. poloha ventilu v úseku (inženýrské jednotky MV), nebo None bez sloupce polohy."""
        g = self.piece(a, b)
        pos = self.position(g)
        return None if pos is None else (g.mv_e, pos)

    def nonlinearity(self):
        """Místní zesílení po skocích MV v úseku identifikace a jejich rozptyl; (seznam, rozptyl) nebo None."""
        if self.model is None:
            return None
        ts, pv, mv, d = self.segment()
        return dg.nonlinearity(self.model, ts, pv, mv, d, self.seg.Ts)
