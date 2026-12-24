"""Kısıtlı kütle minimizasyonu (SLSQP çoklu başlangıç + differential_evolution çapraz kontrolü).

min  m(w,t,b,h,tp)
s.t. σ_max ≤ σ_y·k_proc/SF,  θ_motor ≤ θ_max,  f1 ≥ f1_min,  kanat burkulma emniyeti ≥ SF_b,
     et kalınlıkları ≥ malzemenin min. et kalınlığı (sınırlar ile).
Sonuç 0.1 mm'ye yukarı yuvarlanır; kısıt bozulursa açgözlü (greedy) en ucuz düzeltme uygulanır.
"""
from __future__ import annotations
import math
import numpy as np
from scipy.optimize import minimize, differential_evolution
from scipy.stats import qmc

from beam_model import evaluate, constraint_margins
from params import BOUNDS_T, BOUNDS_RECT, REQ, Material

NAMES = ("w", "t", "b", "h", "tp")


def _problem(mat: Material, kind: str):
    if kind == "T":
        bnds = [BOUNDS_T[k] for k in NAMES]
        for i in (1, 2):
            bnds[i] = (max(bnds[i][0], mat.min_wall), bnds[i][1])
        to_x = lambda z: tuple(float(v) for v in z)
    else:
        bnds = [BOUNDS_RECT["w"], (max(BOUNDS_RECT["t"][0], mat.min_wall), BOUNDS_RECT["t"][1]), BOUNDS_RECT["tp"]]
        to_x = lambda z: (float(z[0]), float(z[1]), float(z[1]), 0.0, float(z[2]))
    return bnds, to_x


def solve(mat: Material, kind: str, req=REQ, cal=None, n_starts=30, seed=0, cross_check=True):
    bnds, to_x = _problem(mat, kind)
    lo, hi = np.array(bnds).T
    obj = lambda z: evaluate(to_x(z), mat, req=req, cal=cal)["mass_kg"] * 1e3  # [g]
    gfun = lambda z: np.array(constraint_margins(to_x(z), mat, req=req, cal=cal))
    starts = qmc.scale(qmc.LatinHypercube(d=len(bnds), seed=seed).random(n_starts), lo, hi)
    best = None
    for z0 in starts:
        r = minimize(obj, z0, method="SLSQP", bounds=bnds, constraints=[{"type": "ineq", "fun": gfun}],
                     options={"ftol": 1e-10, "maxiter": 500})
        if r.success and gfun(r.x).min() >= -1e-6 and (best is None or r.fun < best.fun):
            best = r
    if best is None:
        raise RuntimeError(f"{mat.key}/{kind}: uygun çözüm bulunamadı")
    out = {"x_cont": to_x(best.x), "mass_cont_g": float(best.fun)}
    if cross_check:
        pen = lambda z: obj(z) + 1e4 * np.sum(np.minimum(gfun(z), 0) ** 2)
        de = differential_evolution(pen, bnds, seed=seed, tol=1e-9, maxiter=2000, polish=True)
        out.update(de_mass_g=float(de.fun), de_x=to_x(de.x),
                   slsqp_vs_de_pct=100 * (best.fun - de.fun) / de.fun)
    out["active"] = [n for n, gv in zip(("stress", "tilt", "frequency", "buckling"), gfun(best.x)) if gv < 1e-3]
    out["kind"] = kind
    return out


def round_up_feasible(x, mat, kind, req=REQ, cal=None, step=0.1):
    x = [math.ceil(round(v / step, 6)) * step for v in x]
    if kind == "rect":
        x[2], x[3] = x[1], 0.0
    free = [0, 1, 2, 3, 4] if kind == "T" else [0, 1, 4]
    for _ in range(300):
        g = min(constraint_margins(tuple(x), mat, req=req, cal=cal))
        if g >= 0:
            return tuple(round(v, 1) for v in x)
        m0 = evaluate(tuple(x), mat, cal=cal)["mass_kg"]
        best = None
        for i in free:
            xt = list(x); xt[i] += step
            if kind == "rect" and i == 1:
                xt[2] = xt[1]
            gt = min(constraint_margins(tuple(xt), mat, req=req, cal=cal))
            dm = evaluate(tuple(xt), mat, cal=cal)["mass_kg"] - m0
            score = (gt - g) / max(dm, 1e-12)
            if best is None or score > best[0]:
                best = (score, xt)
        x = best[1]
    raise RuntimeError("yuvarlanmış tasarım uygun hale getirilemedi")


def design(mat, kind, req=REQ, cal=None, cross_check=True, n_starts=30):
    sol = solve(mat, kind, req=req, cal=cal, cross_check=cross_check, n_starts=n_starts)
    xr = round_up_feasible(sol["x_cont"], mat, kind, req=req, cal=cal)
    sol["x_round"] = xr
    sol["eval"] = evaluate(xr, mat, req=req, cal=cal)
    return sol


def frequency_sweep(mat, cal, f_list):
    from params import Requirements
    rows = []
    for f in f_list:
        req = Requirements(tilt_max_deg=REQ.tilt_max_deg, f1_min=float(f))
        row = {"f1_min": float(f)}
        for kind in ("T", "rect"):
            try:
                row[kind] = solve(mat, kind, req=req, cal=cal, cross_check=False, n_starts=12)["mass_cont_g"]
            except RuntimeError:
                row[kind] = None
        rows.append(row)
    return rows
