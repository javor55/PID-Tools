"""Pomocné numerické funkce sdílené jádrem."""
import math

import numpy as np


def lfilter(b, a, x):
    """scipy.signal.lfilter načtený až při prvním použití (scipy.signal se načítá ~2 s – rychlejší start)."""
    from scipy.signal import lfilter as _lf
    return _lf(b, a, x)


__all__ = ["lag", "acf", "padd", "propfac", "delay_split", "zoh_lags"]


def propfac(ctrl):
    """PropFacSP z konfigurace regulátoru: váha SP v P složce 0–1 (1 = P z odchylky, 0 = P jen z PV).
    Starší klíč PropFbk (P ve zpětné vazbě ano/ne) odpovídá PropFacSP 0 / 1."""
    b = ctrl.get("PropFacSP")
    if b is None:
        return 0.0 if ctrl.get("PropFbk") else 1.0
    return float(min(max(b, 0.0), 1.0))


def lag(x, T, h):
    a = np.exp(-h / max(T, 1e-9))
    return lfilter([1 - a], [1, -a], x)


# ---- přesná diskretizace procesu: vstup u_k platí od t_k do t_k+1 (ZOH), zpoždění smí být i zlomek kroku
def delay_split(theta, h):
    """Dopravní zpoždění v krocích: (celé kroky d, zbytek f v 0 … 1). V kroku k proces vidí u[k−d−1] po dobu f·h, pak u[k−d]."""
    q = max(theta, 0.0) / h
    d = math.floor(q)
    return d, q - d


def _ramp(y):
    """(1 − e^(−y)) / y, u nuly 1."""
    return -math.expm1(-y) / y if y > 1e-12 else 1.0


def zoh_lags(Ts, f, h):
    """
    Koeficienty jednoho kroku jedné nebo dvou setrvačností (T1 ≥ T2) se vstupem podle `delay_split`:
      x1 ← a1·x1 + s1·u_old + n1·u_new,   x2 ← a2·x2 + c·x1 + s2·u_old + n2·u_new   (x1 vpravo ještě před krokem)
    Vrací (a1, s1, n1) nebo (a1, s1, n1, a2, c, s2, n2). Stejné vzorce má live_engine.js (hlídá test_live_js.py).
    """
    T1, tail = max(Ts[0], 1e-9), (1.0 - f) * h
    a1, e1 = math.exp(-h / T1), math.exp(-tail / T1)
    first = (a1, e1 - a1, 1.0 - e1)
    if len(Ts) == 1:
        return first
    T2 = max(Ts[1], 1e-9)
    r = 1.0 / T2 - 1.0 / T1

    def step(tau):                                      # skoková odezva dvou setrvačností v čase tau (stabilní i pro T1 = T2)
        return 1.0 - math.exp(-tau / T1) * (1.0 + tau / T1 * _ramp(tau * r))
    n2 = step(tail)
    return (*first, math.exp(-h / T2), a1 * h / T2 * _ramp(h * r), step(h) - n2, n2)


def acf(x):
    x = np.asarray(x, float) - np.mean(x)
    n = len(x)
    f = np.fft.rfft(x, 2 * n)
    a = np.fft.irfft(f * np.conj(f))[:n]
    return a / a[0] if a[0] > 0 else a


def padd(a, b):
    n = max(len(a), len(b))
    return np.pad(np.asarray(a, float), (0, n - len(a))) + np.pad(np.asarray(b, float), (0, n - len(b)))
