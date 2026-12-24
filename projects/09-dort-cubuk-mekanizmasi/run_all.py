"""Fonksiyon üreteci dört çubuk: y = log10(x), x ∈ [1, 10]. Chebyshev 3-nokta sentezi → minimax optimizasyon → kinematik analiz."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import minimize, differential_evolution

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import fourbar as fb  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
X0, X1 = 1.0, 10.0
f = np.log10
DTH2, DTH4 = np.radians(60.0), np.radians(90.0)
MU_MIN = np.radians(40.0)
xs = np.linspace(X0, X1, 201)


def mapping(th2s, th4s):
    th2 = th2s + DTH2 * (xs - X0) / (X1 - X0)
    th4 = th4s + DTH4 * (f(xs) - f(X0)) / (f(X1) - f(X0))
    return th2, th4


def evaluate(K, th2s, th4s):
    """Yapısal hata (% çıkış aralığı), en küçük iletim açısı, Grashof. Uygun dal otomatik seçilir."""
    links = fb.links_from_K(K)
    if links is None or min(links) <= 0:
        return None
    a, b, c, d = links
    th2, th4t = mapping(th2s, th4s)
    best = None
    for br in (+1, -1):
        t4 = fb.theta4(a, b, c, d, th2, br)
        if t4 is None:
            continue
        err = np.angle(np.exp(1j * (t4 - th4t)))
        if best is None or np.abs(err).max() < np.abs(best[1]).max():
            best = (br, err, t4)
    if best is None:
        return None
    br, err, t4 = best
    t3 = fb.theta3(a, b, c, d, th2, t4)
    mu = fb.transmission_angle(t3, t4)
    return {"links": links, "branch": br, "err_pct": 100 * err / DTH4, "max_err_pct": float(100 * np.abs(err).max() / DTH4),
            "mu_min_deg": float(np.degrees(mu.min())), "th2": th2, "th3": t3, "th4": t4, "grashof": fb.grashof(*links)}


def synth_cheb(th2s, th4s):
    xc = fb.chebyshev(3, X0, X1)
    t2 = th2s + DTH2 * (xc - X0) / (X1 - X0)
    t4 = th4s + DTH4 * (f(xc) - f(X0)) / (f(X1) - f(X0))
    try:
        return fb.synth_3pt(t2, t4), xc
    except np.linalg.LinAlgError:
        return None, xc


def main():
    t0 = time.time()
    # 1) Başlangıç açıları ızgarası + Chebyshev 3-nokta sentezi
    grid = []
    for th2s in np.radians(np.arange(0, 181, 5)):
        for th4s in np.radians(np.arange(0, 361, 5)):
            K, _ = synth_cheb(th2s, th4s)
            if K is None:
                continue
            r = evaluate(K, th2s, th4s)
            if r and r["mu_min_deg"] >= np.degrees(MU_MIN) and max(r["links"]) / min(r["links"]) < 10:
                grid.append((r["max_err_pct"], th2s, th4s, K))
    grid.sort(key=lambda g: g[0])
    e3, th2s, th4s, K3 = grid[0]
    r3 = evaluate(K3, th2s, th4s)
    print("3-nokta", e3, np.degrees([th2s, th4s]), r3["links"], time.time() - t0)

    # 2) Minimax optimizasyon (K1, K2, K3, θ2s, θ4s), iletim açısı ≥ 40°, uzuv oranı < 10
    def obj(z):
        r = evaluate(z[:3], z[3], z[4])
        if r is None:
            return 1e3
        pen = max(0, np.degrees(MU_MIN) - r["mu_min_deg"]) * 10 + max(0, max(r["links"]) / min(r["links"]) - 10) * 10
        return r["max_err_pct"] + pen
    z0 = np.r_[K3, th2s, th4s]
    res = minimize(obj, z0, method="Nelder-Mead", options={"xatol": 1e-10, "fatol": 1e-10, "maxiter": 40000, "maxfev": 40000})
    zb = res.x
    for _ in range(3):   # yeniden başlatma (Nelder–Mead takılmasın)
        res = minimize(obj, zb, method="Nelder-Mead", options={"xatol": 1e-12, "fatol": 1e-12, "maxiter": 40000, "maxfev": 40000})
        zb = res.x
    ro = evaluate(zb[:3], zb[3], zb[4])
    print("opt", ro["max_err_pct"], ro["mu_min_deg"], ro["links"], time.time() - t0)

    # 2b) Ödünleşim: iletim açısı şartı ↔ en küçük yapısal hata
    trade = []
    for mu_req in (20, 25, 30, 35, 40, 45, 50):
        cand = []
        for th2s_ in np.radians(np.arange(0, 181, 5)):
            for th4s_ in np.radians(np.arange(0, 361, 5)):
                K_, _ = synth_cheb(th2s_, th4s_)
                if K_ is None:
                    continue
                r_ = evaluate(K_, th2s_, th4s_)
                if r_ and r_["mu_min_deg"] >= mu_req and max(r_["links"]) / min(r_["links"]) < 10:
                    cand.append((r_["max_err_pct"], th2s_, th4s_, K_))
        if not cand:
            trade.append({"mu_req": mu_req, "max_err_pct": None}); continue
        cand.sort(key=lambda g: g[0]); _, a2, a4, Kc = cand[0]
        def obj_mu(z, mu_req=mu_req):
            r_ = evaluate(z[:3], z[3], z[4])
            if r_ is None:
                return 1e3
            return r_["max_err_pct"] + max(0, mu_req - r_["mu_min_deg"]) * 10 + max(0, max(r_["links"]) / min(r_["links"]) - 10) * 10
        zz = np.r_[Kc, a2, a4]
        for _ in range(3):
            zz = minimize(obj_mu, zz, method="Nelder-Mead", options={"xatol": 1e-12, "fatol": 1e-12, "maxiter": 20000, "maxfev": 20000}).x
        r_ = evaluate(zz[:3], zz[3], zz[4])
        trade.append({"mu_req": mu_req, "max_err_pct": r_["max_err_pct"], "mu_min_deg": r_["mu_min_deg"]})
    print("trade", trade)

    # 3) Tam tur kinematik analizi (optimum, krank 60 dev/dk)
    a, b, c, d = ro["links"]
    th2f = np.linspace(0, 2 * np.pi, 721)
    t4f = fb.theta4(a, b, c, d, th2f, ro["branch"]); full_turn = t4f is not None
    kin = {}
    if full_turn:
        t3f = fb.theta3(a, b, c, d, th2f, t4f)
        w2 = 2 * np.pi
        w3, w4 = fb.velocities(a, b, c, th2f, t3f, t4f, w2)
        kin = {"w4_max": float(np.abs(w4).max()), "mu_min_full_deg": float(np.degrees(fb.transmission_angle(t3f, t4f).min())),
               "rocker_swing_deg": float(np.degrees(np.ptp(np.unwrap(t4f))))}

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    ax.plot(xs, r3["err_pct"], color=pk.S2, label=f"Chebyshev 3-nokta (maks %{r3['max_err_pct']:.2f})".replace(".", ","))
    ax.plot(xs, ro["err_pct"], color=pk.S1, label=f"Minimax optimum (maks %{ro['max_err_pct']:.3f})".replace(".", ","))
    xc = fb.chebyshev(3, X0, X1); ax.plot(xc, np.zeros(3), "o", color=pk.S2, ms=6, label="Duyarlılık noktaları")
    ax.axhline(0, color=pk.INK, lw=0.8); ax.set_xlabel("x"); ax.set_ylabel("Yapısal hata [% çıkış aralığı]")
    ax.set_title("y = log10(x) üretimi: yapısal hata"); ax.legend(fontsize=8)
    figs["error"] = pk.save(fig, FIG / "01_yapisal_hata.png")

    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    for k, th2v in enumerate(np.linspace(ro["th2"][0], ro["th2"][-1], 5)):
        t4v = fb.theta4(a, b, c, d, np.array([th2v]), ro["branch"])[0]
        A = a * np.exp(1j * th2v); B = d + c * np.exp(1j * t4v)
        pts = np.array([0, A, B, d])
        al = 0.35 + 0.65 * k / 4
        ax.plot(pts.real, pts.imag, "-o", color=pk.S1, alpha=al, lw=2, ms=4)
    ax.plot([0, d], [0, 0], color=pk.INK, lw=3)
    ax.set_aspect("equal"); ax.grid(False); ax.set_xticks([]); ax.set_yticks([])
    for s_ in ax.spines.values():
        s_.set_visible(False)
    ax.set_title(f"Optimum mekanizma (a:b:c:d = {a:.3f}:{b:.3f}:{c:.3f}:1) – 5 konum".replace(".", ","))
    figs["mech"] = pk.save(fig, FIG / "02_mekanizma.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
    axs[0].plot(np.degrees(ro["th2"]), np.degrees(fb.transmission_angle(ro["th3"], ro["th4"])), color=pk.S1)
    axs[0].axhline(np.degrees(MU_MIN), color=pk.CRIT, ls="--", lw=1)
    axs[0].set_xlabel("Giriş açısı θ2 [°] (çalışma aralığı)"); axs[0].set_ylabel("İletim açısı μ [°]"); axs[0].set_title("İletim açısı ≥ 40°")
    axs[1].plot(xs, f(xs), color=pk.INK, lw=1, label="log10(x)")
    yg = f(xs) + ro["err_pct"] / 100 * (f(X1) - f(X0))     # mekanizmanın ürettiği y = hedef + yapısal hata
    axs[1].plot(xs, yg, color=pk.S1, ls="--", lw=1.6, label="Mekanizma")
    axs[1].set_xlabel("x"); axs[1].legend(fontsize=8); axs[1].set_title("Hedef ↔ üretilen fonksiyon")
    figs["mu"] = pk.save(fig, FIG / "03_iletim_fonksiyon.png")

    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    tt = [t for t in trade if t["max_err_pct"] is not None]
    ax.plot([t["mu_req"] for t in tt], [t["max_err_pct"] for t in tt], marker="o", color=pk.S1)
    ax.axvline(40, color=pk.INK2, ls=":", lw=1)
    ax.set_xlabel("İstenen en küçük iletim açısı [°]"); ax.set_ylabel("En küçük maks. hata [%]")
    ax.set_title("Ödünleşim: kuvvet iletimi ↔ fonksiyon doğruluğu")
    figs["trade"] = pk.save(fig, FIG / "04_odunlesim.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "target": "y = log10(x), 1 ≤ x ≤ 10", "dth2_deg": 60.0, "dth4_deg": 90.0,
        "mu_min_req_deg": 40.0, "n_grid_valid": len(grid),
        "three_point": {"links": r3["links"], "th2s_deg": float(np.degrees(th2s)), "th4s_deg": float(np.degrees(th4s)),
                        "max_err_pct": r3["max_err_pct"], "mu_min_deg": r3["mu_min_deg"], "grashof": r3["grashof"]},
        "optimum": {"links": ro["links"], "th2s_deg": float(np.degrees(zb[3])), "th4s_deg": float(np.degrees(zb[4])),
                    "max_err_pct": ro["max_err_pct"], "mu_min_deg": ro["mu_min_deg"], "grashof": ro["grashof"], "branch": ro["branch"]},
        "error_reduction_x": r3["max_err_pct"] / ro["max_err_pct"], "tradeoff": trade, "full_turn_possible": bool(full_turn), "kinematics": kin,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
