"""Identifikace modelů z dat, hodnocení modelu a nejistota parametrů."""
import numpy as np

from .models import (MODELS, SimMemo, dist_setup, dist_starts, dist_struct, n_free, model_dev, order_dists, pd_z, predict,
                     predict_full, stiction_valve, high_pass, spline_projector)
from .util import acf as _acf


def _pdl_z(z, i0, nd, dkind):
    """Vektor fitu (od indexu i0, 4 hodnoty na poruchu: Kd, Tp, θd, Tp2) → parametry poruch [Kd, Tp, θd, typ, Tp2]."""
    out = []
    for j in range(nd):
        kd, tp, th, tp2 = (float(v) for v in z[i0 + 4 * j: i0 + 4 * j + 4])
        out.append([kd, tp, th, int(dkind[j]), tp2])
    return out


def flat_inputs(segs, full, rel=0.01):
    """
    Indexy vstupů (poruch), které se v datech identifikace prakticky nemění (rozkmit < rel × rozkmit v celém záznamu):
    jejich přenos z nich nejde odhadnout – fitem by vyšly libovolné parametry, proto se zafixují na nulový účinek.
    """
    out = []
    for j, (sg, fl) in enumerate(zip(segs, full)):
        sg, fl = np.asarray(sg, float), np.asarray(fl, float)
        sg, fl = sg[np.isfinite(sg)], fl[np.isfinite(fl)]
        ref = float(np.ptp(fl)) if len(fl) else 0.0
        var = float(np.ptp(sg)) if len(sg) else 0.0
        if var <= max(rel * ref, 1e-9):
            out.append(j)
    return out


def _best_gains(x, th, gidx, lo, hi, resid_g, make_z):
    """
    Zesílení (MV i poruch) při daných časových konstantách a zpožděních přesně lineární regresí: rezidua jsou
    v zesíleních lineární (r = r0 − A·g), takže start z jakékoli dynamiky dostane hned odpovídající zesílení.
    """
    if not gidx:
        return x
    x0 = x.copy()
    x0[gidx] = 0.0
    r0 = resid_g(make_z(x0, th))
    cols = []
    for k in gidx:
        xk = x0.copy()
        xk[k] = 1.0
        cols.append(r0 - resid_g(make_z(xk, th)))
    g = np.linalg.lstsq(np.column_stack(cols), r0, rcond=None)[0]
    x0[gidx] = np.clip(g, lo[gidx], hi[gidx])
    return x0


def restarts(names, free_nt, cands, lb, ub, theta_max, th_free, resid_g, make_z, n=12, seed=0):
    """
    Robustní hledání minima po mřížce: n dalších startů – polovina náhodně posunutá kolem nejlepšího kandidáta,
    polovina náhodně přes celý rozsah (časové konstanty log-rovnoměrně, zpoždění rovnoměrně). Zesílení se ke každé
    dynamice dopočtou lineární regresí, pak se vše doladí nejmenšími čtverci (s volným θ) na zředěných datech.
    Pevné semínko → stejná data = stejný výsledek. Vrací [(cena, x, θ)].
    """
    if not cands or not len(free_nt):
        return []
    rng = np.random.default_rng(seed)
    _, xb, thb = min(cands, key=lambda c: c[0])
    fn = [names[i] for i in free_nt]
    lo, hi = lb[free_nt], ub[free_nt]
    gidx = [k for k, nm in enumerate(fn) if nm == "p0" or (nm.startswith("d") and nm.endswith("_0"))]
    out = []
    for i in range(n):
        wide = i % 2 == 1
        x = np.array(xb, float).copy()
        for k, nm in enumerate(fn):
            if nm.startswith("b") or k in gidx:            # posun / drift a zesílení – dopočtou se
                continue
            if nm.startswith("d") and nm.endswith("_2"):    # zpoždění poruchy: kdekoli v rozsahu
                x[k] = rng.uniform(0.0, theta_max)
            elif wide and np.isfinite(hi[k]) and lo[k] > 0:  # časová konstanta přes celý rozsah (log)
                x[k] = float(np.exp(rng.uniform(np.log(lo[k]), np.log(hi[k]))))
            else:                                            # o řád nahoru i dolů kolem nejlepšího
                x[k] = max(abs(x[k]), 1e-3) * np.exp(rng.normal(0.0, 1.0))
        x = np.clip(x, lo, hi)
        th = thb
        if th_free:
            th = (rng.uniform(0.0, theta_max) if wide or thb <= 0
                  else float(np.clip(thb * np.exp(rng.normal(0.0, 0.4)), 0.0, theta_max)))
        try:
            x = _best_gains(x, th, gidx, lo, hi, resid_g, make_z)
            if th_free:
                lb2, ub2 = np.r_[lo, 0.0], np.r_[hi, theta_max]
                r = least_squares(lambda w: resid_g(make_z(w[:-1], w[-1])), np.clip(np.r_[x, th], lb2, ub2),
                                  bounds=(lb2, ub2), max_nfev=150)
                out.append((r.cost, r.x[:-1], float(r.x[-1])))
            else:
                r = least_squares(lambda x_, th_=th: resid_g(make_z(x_, th_)), x, bounds=(lo, hi), max_nfev=150)
                out.append((r.cost, r.x, th))
        except Exception:
            continue
    return out


def least_squares(*args, **kw):
    """scipy.optimize.least_squares načtený až při prvním použití (rychlejší start aplikace)."""
    from scipy.optimize import least_squares as _ls
    return _ls(*args, **kw)


def _start_cands(start, nf, nb, tr, resid, clip, free_nt):
    """Zadané počáteční odhady [(p, pdl)] → kandidáti fitu [(cena, x, θ)]; posun a drift dá lineární regrese reziduí."""
    out = []
    for p, pdl in start or ():
        z = clip(np.r_[p[:nf], p[nf], [0.0] * nb, [v for d in pdl for v in pd_z(d)]])
        if nb:
            r = resid(z)
            z[nf + 1:nf + 1 + nb] = np.linalg.lstsq(np.column_stack([np.ones(len(r)), tr][:nb]), r, rcond=None)[0]
        out.append((0.5 * np.sum(resid(z) ** 2), z[free_nt], float(z[nf])))
    return out


def fit_model(code, t, pv, mv, h, dists=(), theta_max=None, n_grid=20, fixed=None, level="none", Th=None,
              strength=4.0, stic=0.0, sign=0, dists_full=None, dstruct=None, start=None):
    """
    Nafituje model MV → PV (+ modely měřených poruch).
    fixed ..... zafixované parametry: {"p0": K, "p1": T1, …, "pθ" = poslední index procesu, "d{j}_{i}": parametry poruch}
    level ..... neměřené poruchy: "none", "medium" (horní propust dat), "high" (současný odhad pomalé poruchy)
    Th ........ časové měřítko neměřených poruch [s]; None = automaticky z dynamiky (dynamika × 12/strength)
    stic ...... známá stikce ventilu [% MV] – MV se před fitem převede na polohu ventilu
    sign ...... znaménko zesílení procesu: 0 = automaticky, +1 / −1 = vynucené (jako „Positive/Negative gain“)
    dists_full  poruchy v celém záznamu (měřítko pro poznání poruchy, která se v úseku nemění); None = dists
    dstruct ... struktura přenosu každé poruchy jako u MV ("P0D" … "I1D"; None = 1. řád, typ podle procesu)
    start ..... počáteční odhady [(p, pdl)] (např. z fitu na zředěných datech): hledání se vynechá, jen se doladí
    Postup: mřížka přes θ (je-li volné) + least squares ostatních volných parametrů na zředěných datech,
    pak společné doladění nejlepších kandidátů na plných datech.
    """
    fixed = dict(fixed or {})
    dists = [np.asarray(d, float) for d in dists]
    dv_flat = [j for j in flat_inputs(dists, dists_full or dists) if f"d{j}_0" not in fixed]
    # struktura poruch → typy a zafixované Tp / Tp2; porucha, která se v úseku nemění → nulový účinek
    dkind = dist_setup(fixed, len(dists), dstruct, None, dv_flat)
    mv_v = stiction_valve(mv, stic) if stic else np.asarray(mv, float)
    du = mv_v - mv_v[0]
    dD = [d - d[0] for d in dists]
    nd = len(dD)
    if np.allclose(du, 0):
        raise ValueError("err_mv_const")
    span = t[-1] - t[0]
    theta_max = max(theta_max if theta_max else 0.4 * span, h)
    tmin, Tmax = 0.2 * h, 20 * span
    integ = MODELS[code]["integ"]
    nf = n_free(code)

    # časové měřítko neměřených poruch
    if level in ("medium", "high") and not Th:
        Th = auto_th(t, mv, h, strength)
    y = np.asarray(pv, float)
    proj = None
    if level == "medium":
        y, du, dD = high_pass(y, Th, h), high_pass(du, Th, h), [high_pass(d, Th, h) for d in dD]
    elif level == "high":
        proj = spline_projector(t, Th)

    # počáteční zesílení lineární regresí (u „high“ na datech bez pomalé složky)
    target = np.gradient(y, h) if integ else y - y[0]
    A = np.column_stack([du] + dD)
    if proj is not None:
        B_, S_ = proj
        target = target - B_ @ (S_ @ target)
        A = A - B_ @ (S_ @ A)
    coef = np.linalg.lstsq(A, target, rcond=None)[0]
    g0, kd0 = coef[0], coef[1:]
    if sign and np.sign(g0) != sign:
        g0 = -g0 if g0 != 0 else sign * 1e-3
    if abs(g0) < 1e-12:
        g0 = 1e-3 * (sign or 1)
    T0 = span / 10
    nb = 0 if level == "high" else (2 if integ else 1)
    tr_ = t - t[0]

    # plný vektor parametrů: [procesní bez θ (nf)] + [θ] + [posun (nb)] + [poruchy 3·nd]
    names = [f"p{i}" for i in range(nf)] + [f"p{nf}"] + [f"b{i}" for i in range(nb)] + \
            [f"d{j}_{i}" for j in range(nd) for i in range(4)]
    th_idx = nf
    lb = [0.0 if sign > 0 else -np.inf] + [tmin] * (nf - 1) + [0.0] + [-np.inf] * nb
    ub = [0.0 if sign < 0 else np.inf] + [Tmax] * (nf - 1) + [theta_max] + [np.inf] * nb
    th_d0 = min(h, theta_max / 2)
    for _ in range(nd):
        lb += [-np.inf, tmin, 0.0, tmin]
        ub += [np.inf, Tmax, theta_max, Tmax]
    lb, ub = np.array(lb, float), np.array(ub, float)
    starts_proc = {1: [[g0]], 2: [[g0, T0], [g0, T0 / 5]], 3: [[g0, T0, T0 / 3], [g0, T0 / 3, T0 / 10]]}[nf]
    dist0 = []
    for k in kd0:
        dist0 += [k, T0 / 3, th_d0, T0 / 10]
    dstarts = dist_starts(dist0, kd0, T0, theta_max)
    base0 = [y[0], 0.0][:nb]

    fixed_mask = np.array([n in fixed for n in names])
    zfix = np.array([float(fixed.get(n, 0.0)) for n in names])
    free_nt = np.where(~fixed_mask & (np.arange(len(names)) != th_idx))[0]
    th_free = not fixed_mask[th_idx]

    def make_resid(k):
        """Rezidua na každém k-tém vzorku (k > 1: rychlé hledání θ na mřížce, k = 1: plná data)."""
        t_, y_, du_, dD_, tr_k = t[::k], y[::k], du[::k], [d[::k] for d in dD], tr_[::k]
        proj_ = proj if k == 1 or proj is None else spline_projector(t_, Th)
        memo = SimMemo(len(t_))

        def resid(z):
            p = [float(v) for v in z[:nf + 1]]
            pdl = _pdl_z(z, nf + 1 + nb, nd, dkind)
            r = y_ - model_dev(code, p, pdl, t_, du_, dD_, h * k, memo)
            if nb:
                r = r - z[nf + 1] - (z[nf + 2] * tr_k if nb == 2 else 0.0)
            if proj_ is not None:
                B, S = proj_
                r = r - B @ (S @ r)
            return r
        return resid

    resid = make_resid(1)
    # mřížka přes θ stačí na zředěných datech (~500 vzorků); nejlepší kandidáti se pak společně doladí na plných datech
    k_grid = max(1, int(np.ceil(len(t) / 500)))
    resid_g = make_resid(k_grid) if k_grid > 1 else resid

    def make_z(x, theta):
        z = zfix.copy()
        z[free_nt] = x
        if th_free:
            z[th_idx] = theta
        return z

    # (cena, x, θ) z počátečních odhadů nebo z mřížky
    cands = _start_cands(start, nf, nb, tr_, resid, lambda z: np.where(fixed_mask, zfix, np.clip(z, lb, ub)), free_nt)
    # u modelů se setrvačností je cena v θ hladká a stačí řidší mřížka (nejlepší θ se pak doladí);
    # u P0D (čisté zpoždění) je cena v θ zubatá → plná mřížka (P0D je levný)
    n_th = n_grid if code == "P0D" else max(3, round(n_grid * 0.6))
    thetas = () if start else np.linspace(0, theta_max, n_th) if th_free else [zfix[th_idx]]
    for theta in thetas:
        for sp_, d0 in ((sp_, d0) for sp_ in starts_proc for d0 in dstarts):
            z0 = np.r_[sp_, 0.0, base0, d0]
            z0 = np.where(fixed_mask, zfix, z0)
            x0 = np.clip(z0[free_nt], lb[free_nt], ub[free_nt])
            if len(x0) == 0:
                cands.append((0.5 * np.sum(resid_g(make_z(x0, theta)) ** 2), x0, theta))
                continue
            try:
                r = least_squares(lambda x, th_=theta: resid_g(make_z(x, th_)), x0, bounds=(lb[free_nt], ub[free_nt]),
                                  max_nfev=150)
            except Exception:
                continue
            cands.append((r.cost, r.x, theta))
    if not cands:
        raise ValueError("err_fit_failed")

    def refine(x, th):
        """Doladění na plných datech (s volným θ společně s ostatními parametry) → (cena, x, θ)."""
        best_ = (0.5 * np.sum(resid(make_z(x, th)) ** 2), x, th)
        if not len(x) or (not th_free and k_grid == 1):
            return best_
        try:
            if th_free:
                lb2, ub2 = np.r_[lb[free_nt], 0.0], np.r_[ub[free_nt], theta_max]
                r = least_squares(lambda w: resid(make_z(w[:-1], w[-1])), np.clip(np.r_[x, th], lb2, ub2),
                                  bounds=(lb2, ub2), max_nfev=400)
                cand = (r.cost, r.x[:-1], r.x[-1])
            else:
                r = least_squares(lambda x_: resid(make_z(x_, th)), x, bounds=(lb[free_nt], ub[free_nt]), max_nfev=150)
                cand = (r.cost, r.x, th)
            return cand if cand[0] <= best_[0] else best_
        except Exception:
            return best_

    if not start:
        cands += restarts(names, free_nt, cands, lb, ub, theta_max, th_free, resid_g, make_z)
    # na zředěných datech se pořadí kandidátů může mírně lišit → doladit 3 nejlepší různá θ
    top, seen = [], set()
    for c_ in sorted(cands, key=lambda c_: c_[0]):
        if c_[2] not in seen:
            seen.add(c_[2])
            top.append(c_)
        if len(top) == 3:
            break
    _, xb, thb = min((refine(x_, th_) for _, x_, th_ in top), key=lambda c_: c_[0])
    z = make_z(xb, thb)
    p = [float(v) for v in z[:nf + 1]]
    pdl = _pdl_z(z, nf + 1 + nb, nd, dkind)
    if code == "P2D" and p[2] > p[1] and "p1" not in fixed and "p2" not in fixed:
        p[1], p[2] = p[2], p[1]
    order_dists(pdl, fixed)
    res_ = resid(z)
    fit = 100.0 * (1 - np.linalg.norm(res_) / max(np.linalg.norm(y - y.mean()), 1e-12))
    return dict(code=code, p=p, pdl=pdl, fit=float(fit), level=level, Th=float(Th) if Th else None,
                stic=float(stic or 0.0), fixed=sorted(fixed), dv_flat=dv_flat,
                dstruct=[dist_struct(integ, d) for d in pdl])


def auto_th(t, mv, h, strength=4.0):
    """Automatické časové měřítko neměřených poruch z typického odstupu změn MV (× 4/síla potlačení)."""
    d = np.abs(np.diff(np.asarray(mv, float)))
    thr = max(0.25 * d.max(), 1e-9) if len(d) else 1e-9
    idx = np.where(d > thr)[0]
    span = t[-1] - t[0]
    spacing = float(np.median(np.diff(t[idx]))) if len(idx) > 2 else span / 4
    return float(max(spacing * 4.0 / max(strength, 0.5), 10 * h, span / 60))


def fit_with_stiction(code, t, pv, mv, h, dists=(), theta_max=None, fixed=None, level="none", Th=None,
                      strength=4.0, s_max=None, n_s=13, sign=0, k=1, dstruct=None):
    """
    Současná identifikace stikce ventilu a modelu: mřížka přes S (stikci), pro každé S fit modelu.
    Data se předávají v plném rozlišení (stikce se počítá na plných datech), fit běží na každém k-tém vzorku.
    """
    mv = np.asarray(mv, float)
    s_max = s_max or min(max(3.0, 0.3 * float(np.ptp(mv))), 15.0)
    ds = [np.asarray(d, float)[::k] for d in dists]

    def fit_S(S, ng):
        v = stiction_valve(mv, S)
        r = fit_model(code, t[::k], pv[::k], v[::k], h * k, ds, theta_max, ng, fixed, level, Th, strength, sign=sign,
                      dstruct=dstruct)
        r["stic"] = float(S)
        return r

    best = None
    step = s_max / (n_s - 1)
    for S in np.linspace(0.0, s_max, n_s):
        try:
            r = fit_S(S, 10)
        except Exception:
            continue
        if best is None or r["fit"] > best["fit"] + 0.05:
            best = r
    if best is None:
        raise ValueError("err_fit_failed")
    for dS in (-step / 2, step / 2, -step / 4, step / 4):
        S = best["stic"] + dS
        if S <= 0:
            continue
        try:
            r = fit_S(S, 10)
            if r["fit"] > best["fit"]:
                best = r
        except Exception:
            pass
    return fit_S(best["stic"], 20)


def refine_full(code, r, t, pv, mv, h, dists=(), theta_max=None, fixed=None, level="none", strength=4.0, sign=0, k=1,
                dstruct=None):
    """
    Upřesnění výsledku fitu ze zředěných dat (krok k) na všech vzorcích. Zředěný vstup vidí skok MV až o k vzorků
    později, takže zpoždění vychází větší až o desítky vzorků, i když shoda zůstane vysoká. Hledá se jen od nalezených
    parametrů; u P0D je cena v θ zubatá, proto se nejdřív projde okolí ±k vzorků. Tvar výsledku jako `identify`.
    """
    p, S = [float(x) for x in r["p"]], float(r.get("stic") or 0.0)
    shifts = [i * h for i in range(-k, k + 1)] if code == "P0D" and "p1" not in (fixed or {}) else [0.0]
    v = stiction_valve(mv, S) if S else mv
    q = fit_model(code, t, pv, v, h, dists, theta_max, fixed=fixed, level=level, Th=r.get("Th"), strength=strength,
                  sign=sign, dstruct=dstruct, start=[(p[:-1] + [max(p[-1] + s, 0.0)], r["pdl"]) for s in shifts])
    out = dict(r, p=q["p"], pdl=q["pdl"], dstruct=q["dstruct"], stic=S)
    out["fit"] = predict_full(code, q["p"], q["pdl"], t, pv, mv, dists, h, S, level, r.get("Th"))["fit"]
    out["fit_raw"] = predict(code, q["p"], q["pdl"], t, pv, mv, dists, h, S)[1]
    return out


def identify(code, t, pv, mv, h, dists=(), theta_max=None, fixed=None, level="none", strength=4.0, sign=0,
             id_stic=False, stic_fixed=None, k=1, dstruct=None):
    """
    Identifikace jednoho modelu podle nastavení na záložce Model: fit na každém k-tém vzorku (se současným
    odhadem stikce, je-li id_stic a stikce není zadaná), pak shoda na plných datech („fit“ efektivní, „fit_raw“ surová).
    Při k > 1 jsou zpoždění a časové konstanty jen přibližné – konečné hodnoty dá `refine_full`.
    """
    if stic_fixed is not None or not id_stic:
        S = stic_fixed or 0.0
        v = stiction_valve(mv, S) if S else mv
        r = fit_model(code, t[::k], pv[::k], v[::k], h * k, [d[::k] for d in dists], theta_max, 20, fixed, level,
                      None, strength, 0.0, sign, dstruct=dstruct)
        r["stic"] = float(S)
    else:
        r = fit_with_stiction(code, t, pv, mv, h, dists, theta_max, fixed, level, None, strength, None, 13, sign, k,
                              dstruct)
    r["fit"] = predict_full(code, r["p"], r["pdl"], t, pv, mv, dists, h, r["stic"], level, r["Th"])["fit"]
    r["fit_raw"] = predict(code, r["p"], r["pdl"], t, pv, mv, dists, h, r["stic"])[1]
    return r


def model_metrics(y, yhat, u, h, dyn=None):
    """
    Ukazatele kvality modelu: FIT [%], NRMSE [%], IAE (průměrná abs. chyba), R²,
    test reziduí – autokorelace (bílost) a vzájemná korelace s ΔMV (nevysvětlený vliv vstupu),
    slovní hodnocení 0 (výborný) … 4 (špatný).
    """
    y, yhat, u = np.asarray(y, float), np.asarray(yhat, float), np.asarray(u, float)
    e = y - yhat
    den = np.linalg.norm(y - y.mean())
    FIT = 100 * (1 - np.linalg.norm(e) / den) if den > 0 else float("nan")
    rng_ = np.ptp(y)
    NRMSE = 100 * np.sqrt(np.mean(e ** 2)) / rng_ if rng_ > 0 else float("nan")
    IAE = float(np.mean(np.abs(e)))
    R2 = 1 - np.var(e) / np.var(y) if np.var(y) > 0 else float("nan")
    k = max(1, int(round((dyn / 10) / h))) if dyn else 1
    ed, ud = e[::k], u[::k]
    ed = ed - ed.mean()
    dud = np.diff(ud)
    n = len(ed)
    L = int(max(5, min(20, n // 6)))
    bound = 2.58 / np.sqrt(max(n, 1))
    acf = _acf(ed)[1:L + 1] if n > L + 1 and np.std(ed) > 0 else np.zeros(L)
    ccf = np.zeros(L + 1)
    if len(dud) > L + 1 and np.std(dud) > 0 and np.std(ed) > 0:
        ee = ed[1:]
        dd = dud - dud.mean()
        m = len(dd)
        for lag in range(L + 1):
            ccf[lag] = np.sum(ee[lag:m] * dd[:m - lag]) / (m * np.std(ee) * np.std(dd))
    fa = float(np.mean(np.abs(acf) > bound)) if len(acf) else 0.0
    fc = float(np.mean(np.abs(ccf) > bound)) if len(ccf) else 0.0
    st = 0 if FIT >= 90 else 1 if FIT >= 80 else 2 if FIT >= 70 else 3 if FIT >= 50 else 4
    if fc > 0.2:
        st = min(4, st + 1)
    return dict(FIT=float(FIT), NRMSE=float(NRMSE), IAE=IAE, R2=float(R2), acf=acf, ccf=ccf, bound=float(bound),
                frac_acf=fa, frac_ccf=fc, status=int(st), lag_step=k * h)


def bootstrap_models(code, t, pv, mv, h, dists, theta_max, base, n=15, seed=0, progress=None, local=False):
    """
    Bootstrap reziduí po blocích: n refitů modelu → rozptyl parametrů. local = refity jen doladí model `base`
    (dlouhé záznamy v plném rozlišení; na zředěných datech by měly varianty jiné zpoždění než model).
    """
    rng = np.random.default_rng(seed)
    yhat, _ = predict(code, base["p"], base["pdl"], t, pv, mv, dists, h)
    r = pv - yhat
    N = len(r)
    B = max(10, N // 15)
    res = []
    for i in range(n):
        starts = rng.integers(0, max(1, N - B), size=N // B + 1)
        rb = np.concatenate([r[s:s + B] for s in starts])[:N]
        try:
            f = fit_model(code, t, yhat + rb, mv, h, dists, theta_max=theta_max, n_grid=10,
                          start=[(base["p"], base["pdl"])] if local else None)
            res.append(f)
        except Exception:
            pass
        if progress:
            progress((i + 1) / n)
    return res


def norm_factors(old, new):
    """
    Převodní faktory parametrů modelu při změně normovacích rozsahů old/new = (pv_lo, pv_hi, mv_lo, mv_hi).
    Model v reálných jednotkách se nemění, jen jeho vyjádření v % rozsahů:
    K (%/%) ∝ rozsah MV / rozsah PV, Kd (% PV na jednotku poruchy) ∝ 1 / rozsah PV, stikce (% MV) ∝ 1 / rozsah MV.
    Časové konstanty a zpoždění (s) se nemění. Vrací (fK, fKd, fS).
    """
    pr_o, pr_n = old[1] - old[0], new[1] - new[0]
    mr_o, mr_n = old[3] - old[2], new[3] - new[2]
    return (mr_n / mr_o) * (pr_o / pr_n), pr_o / pr_n, mr_o / mr_n


def rescale_fit(r, old, new):
    """Výsledek identifikace (dict z fit_model / identify) přepočtený na nové normovací rozsahy."""
    fK, fKd, fS = norm_factors(old, new)
    out = dict(r)
    out["p"] = [float(r["p"][0]) * fK] + [float(x) for x in r["p"][1:]]
    out["pdl"] = [[float(d[0]) * fKd] + [float(x) for x in d[1:]] for d in r["pdl"]]
    out["stic"] = float(r.get("stic") or 0.0) * fS
    return out
