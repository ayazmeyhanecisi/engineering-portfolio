"""Kafes köprü: Pratt / Howe / Warren için kesit optimizasyonu (gerilme + burkulma + sehim) → tek boyut ve tam gerilmeli tasarımla kıyas."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import truss as ts  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
SIG = 355e6 / 1.5          # S355, γ = 1,5
SF_B = 2.0                 # burkulma emniyet katsayısı (K = 1, mafsallı uçlar)
SPAN = 24.0
DEFL = SPAN / 600          # sehim sınırı
DMIN, DMAX = 0.03, 0.40


def mid_node(t):
    return int(np.argmin(np.abs(t.nodes[:, 0] - SPAN / 2) + 10 * t.nodes[:, 1]))


def constraints(t, D):
    A = t.area(D); I = t.inertia(D)
    u, N, _ = t.solve(A)
    g_s = 1 - np.abs(N) / (A * SIG)
    Pcr = np.pi**2 * t.E * I / t.L**2
    g_b = 1 - np.maximum(-N, 0) * SF_B / Pcr
    g_d = 1 - abs(u[2 * mid_node(t) + 1]) / DEFL
    return np.r_[g_s, g_b, g_d], u, N


def uniform(t):
    for D in np.arange(DMIN, DMAX, 0.001):
        g, _, _ = constraints(t, np.full(len(t.elems), D))
        if g.min() >= 0:
            return np.full(len(t.elems), D)


def fsd(t, iters=60):
    """Tam gerilmeli tasarım sezgiseli: her elemanı kendi şartına göre yeniden boyutlandır (sehim hariç)."""
    D = np.full(len(t.elems), 0.1)
    for _ in range(iters):
        A = t.area(D); _, N, _ = t.solve(A)
        need_s = np.abs(N) / SIG                                  # gerekli alan
        Ds = np.sqrt(need_s / (np.pi / 4 * (1 - (1 - 2 / t.Dt) ** 2)))
        Ib = np.maximum(-N, 0) * SF_B * t.L**2 / (np.pi**2 * t.E)
        Db = (Ib / (np.pi / 64 * (1 - (1 - 2 / t.Dt) ** 4))) ** 0.25
        Dn = np.clip(np.maximum(Ds, Db), DMIN, DMAX)
        if np.max(np.abs(Dn - D)) < 1e-7:
            break
        D = Dn
    # sehim şartı için orantılı ölçek
    while constraints(t, D)[0].min() < 0:
        D = np.minimum(D * 1.01, DMAX)
    return D


def optimize(t, D0):
    res = minimize(lambda D: t.mass(D), D0, method="SLSQP", bounds=[(DMIN, DMAX)] * len(D0),
                   constraints=[{"type": "ineq", "fun": lambda D: constraints(t, D)[0]}], options={"maxiter": 500, "ftol": 1e-10})
    return res.x, res


def main():
    t0 = time.time()
    layouts = {"Pratt": ts.pratt_bridge(), "Howe": ts.howe_bridge(), "Warren": ts.warren_bridge()}
    out = {}
    for name, t in layouts.items():
        Du = uniform(t); Df = fsd(t)
        Do, res = optimize(t, Df)
        Do2, res2 = optimize(t, Du)                                # farklı başlangıç → aynı optimum mu?
        k_scale = 0
        while constraints(t, Do)[0].min() < 0:                     # SLSQP tolerans ihlallerini kapat (çapları 1e-4 oranında büyüt)
            Do = np.minimum(Do * (1 + 1e-4), DMAX); k_scale += 1
        g, u, N = constraints(t, Do)
        A = t.area(Do); I = t.inertia(Do)
        active = {"gerilme": int(np.sum(g[: len(A)] < 2e-3)), "burkulma": int(np.sum(g[len(A): 2 * len(A)] < 2e-3)), "sehim": bool(g[-1] < 2e-3),
                  "alt_sinir": int(np.sum(Do <= DMIN * 1.001))}
        out[name] = {"t": t, "Du": Du, "Df": Df, "Do": Do, "u": u, "N": N, "g": g,
                     "m_uniform": t.mass(Du), "m_fsd": t.mass(Df), "m_opt": t.mass(Do), "m_opt_alt_start": t.mass(Do2),
                     "success": bool(res.success), "message": str(res.message), "nit": int(res.nit), "feas_scale_steps": k_scale, "g_min": float(g.min()), "active": active,
                     "defl_mm": float(abs(u[2 * mid_node(t) + 1]) * 1e3), "n_elem": len(t.elems)}
        print(name, out[name]["m_uniform"], out[name]["m_fsd"], out[name]["m_opt"], out[name]["m_opt_alt_start"], res.success, active, g.min())
    best = min(out, key=lambda k: out[k]["m_opt"])

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(3, 1, figsize=(7.0, 6.6))
    for ax, (name, o) in zip(axs, out.items()):
        t = o["t"]; seg = t.nodes[t.elems]
        lw = 1 + 14 * (o["Do"] - DMIN) / (o["Do"].max() - DMIN)
        col = [pk.S2 if n > 0 else pk.S1 for n in o["N"]]
        ax.add_collection(LineCollection(seg, linewidths=lw, colors=col, capstyle="round"))
        ax.plot(*t.nodes.T, "o", color=pk.INK, ms=3)
        ax.set_xlim(-1, SPAN + 1); ax.set_ylim(-1, 4); ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(f"{name}: {o['m_opt']:.0f} kg (tek boyut {o['m_uniform']:.0f} kg)".replace(".", ","), fontsize=9.5)
    axs[2].plot([], [], color=pk.S2, lw=4, label="Çekme"); axs[2].plot([], [], color=pk.S1, lw=4, label="Basma")
    axs[2].legend(fontsize=8, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.12))
    figs["layouts"] = pk.save(fig, FIG / "01_optimum_kafesler.png")

    fig, ax = plt.subplots(figsize=(6.2, 3.0))
    names = list(out); x = np.arange(len(names))
    for k, (key, lab, col) in enumerate((("m_uniform", "Tek boru boyutu", pk.S2), ("m_fsd", "Tam gerilmeli (FSD)", pk.S4), ("m_opt", "SLSQP optimum", pk.S1))):
        ax.bar(x + (k - 1) * 0.26, [out[n][key] for n in names], 0.25, color=col, label=lab)
    ax.set_xticks(x, names); ax.set_ylabel("Kafes çelik kütlesi [kg]"); ax.legend(fontsize=8); ax.grid(axis="x", visible=False)
    ax.set_title("Yerleşim ve boyutlandırma yöntemine göre kütle")
    figs["mass"] = pk.save(fig, FIG / "02_kutle.png")

    o = out[best]; t = o["t"]; A = t.area(o["Do"]); I = t.inertia(o["Do"])
    util_s = np.abs(o["N"]) / (A * SIG); util_b = np.maximum(-o["N"], 0) * SF_B / (np.pi**2 * t.E * I / t.L**2)
    fig, ax = plt.subplots(figsize=(6.6, 2.8))
    xe = np.arange(len(A))
    ax.bar(xe - 0.2, util_s, 0.4, color=pk.S2, label="Gerilme kullanım oranı"); ax.bar(xe + 0.2, util_b, 0.4, color=pk.S1, label="Burkulma kullanım oranı")
    ax.axhline(1, color=pk.CRIT, ls="--", lw=1); ax.set_xlabel("Eleman no"); ax.set_ylabel("Kullanım oranı"); ax.legend(fontsize=8)
    ax.set_title(f"{best} optimumu: hangi şart hangi elemanı boyutlandırıyor?"); ax.grid(axis="x", visible=False)
    figs["util"] = pk.save(fig, FIG / "03_kullanim_orani.png")

    res = {}
    for n, o in out.items():
        res[n] = {k: v for k, v in o.items() if k not in ("t", "u", "g")}
        for k in ("Du", "Df", "Do", "N"):
            res[n][k] = o[k].tolist()
        res[n]["saving_vs_uniform_pct"] = 100 * (1 - o["m_opt"] / o["m_uniform"])
        res[n]["saving_vs_fsd_pct"] = 100 * (1 - o["m_opt"] / o["m_fsd"])
        res[n]["D_range_mm"] = [float(o["Do"].min() * 1e3), float(o["Do"].max() * 1e3)]
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "span_m": SPAN, "height_m": 3.0, "panels": 6, "P_node_kN": 60.0, "n_loaded_nodes": 5,
        "sigma_allow_MPa": SIG / 1e6, "SF_buckling": SF_B, "defl_limit_mm": DEFL * 1e3, "D_bounds_mm": [DMIN * 1e3, DMAX * 1e3], "D_over_t": 20,
        "layouts": res, "best": best, "best_vs_worst_pct": 100 * (1 - out[best]["m_opt"] / max(o["m_opt"] for o in out.values())),
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
