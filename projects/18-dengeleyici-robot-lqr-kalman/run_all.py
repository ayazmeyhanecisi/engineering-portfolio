"""Dengeleyici robot: LQR ↔ (aynı maliyetle optimize edilmiş) kaskad PID; itme dayanımı, gürbüzlük, Kalman ↔ tamamlayıcı filtre."""
from __future__ import annotations
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import wip  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
DT = 0.005
P = wip.Robot()
# Bryson kuralı: x 0,1 m · θ 5° · ẋ 0,5 m/s · θ̇ 2 rad/s · τ_max
Q = np.diag([1 / 0.1**2, 1 / math.radians(5) ** 2, 1 / 0.5**2, 1 / 2.0**2]); R = np.array([[1 / P.tau_max**2]])
TH0 = math.radians(10)
SENS = {"sigma_acc": 0.03, "sigma_gyro": 0.01, "bias": 0.03, "cpr": 1440, "acc_couple": 1.0}
PUSH_T = 0.1


def cost(out):
    z = np.vstack([out["x"], out["th"], out["dx"], out["dth"]])
    return float((np.einsum("it,ij,jt->", z, Q, z) + R[0, 0] * np.sum(out["tau"] ** 2)) * DT)


def metrics(out):
    th = np.abs(np.degrees(out["th"]))
    above = np.where(th > 0.5)[0]
    ts = out["t"][above[-1]] if above.size else 0.0
    return {"J": cost(out), "settle_s": float(ts), "x_max_cm": float(100 * np.max(np.abs(out["x"]))), "tau_peak": float(np.max(np.abs(out["tau"]))),
            "sat_pct": float(100 * np.mean(np.abs(out["tau"]) >= P.tau_max - 1e-9)), "fell": bool(out["fell"])}


def max_push(p, ctrl_factory, lo=0.0, hi=40.0, tol=0.05):
    def ok(F):
        o = wip.simulate(p, ctrl_factory(), T=3.0, dt=DT, push=(0.2, PUSH_T, F))
        return not o["fell"]
    if not ok(lo):
        return 0.0
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
    return lo


def main():
    t0 = time.time()
    A, B = wip.linearize(P)
    Ad, Bd = wip.c2d(A, B, DT)
    K, _ = wip.dlqr(Ad, Bd, Q, R)
    ol_poles = np.linalg.eigvals(A)
    cl_poles = np.log(np.linalg.eigvals(Ad - Bd @ K).astype(complex)) / DT
    lqr = lambda: wip.lqr_controller(K)
    o_lqr = wip.simulate(P, lqr(), T=4.0, dt=DT, s0=(0, TH0, 0, 0))
    m_lqr = metrics(o_lqr)
    print("K", K, "J lqr", m_lqr, time.time() - t0)

    # --- PID: aynı J ile Nelder–Mead (doğrusal olmayan modelde)
    hist = []

    def J_pid(g):
        if g[0] <= 0:
            return 1e4
        o = wip.simulate(P, wip.pid_controller(g, DT), T=4.0, dt=DT, s0=(0, TH0, 0, 0))
        j = 1e3 + 1e3 * (4.0 - o["t"][-1]) if o["fell"] else cost(o)
        hist.append(j)
        return j
    g0 = np.array([3.0, 2.0, 0.3, 0.3, 0.4])
    best = None
    for start in (g0, np.array([6.0, 10.0, 0.5, 0.5, 0.6]), np.array([2.0, 0.0, 0.2, 0.15, 0.3])):
        r = minimize(J_pid, start, method="Nelder-Mead", options={"maxiter": 700, "xatol": 1e-4, "fatol": 1e-5, "adaptive": True})
        print("pid start", start, r.fun, r.x, time.time() - t0)
        if best is None or r.fun < best.fun:
            best = r
    gp = best.x
    pid = lambda: wip.pid_controller(gp, DT)
    o_pid = wip.simulate(P, pid(), T=4.0, dt=DT, s0=(0, TH0, 0, 0))
    m_pid = metrics(o_pid)
    print("pid", gp, m_pid, time.time() - t0)

    # --- itme dayanımı ve gürbüzlük (ağırlık merkezi yüksekliği l değişirken sabit kazançlar)
    lqrc = lambda: wip.lqr_cascade_controller(K)
    F_lqr, F_pid, F_lqrc = max_push(P, lqr), max_push(P, pid), max_push(P, lqrc)
    K_pid_equiv = [gp[0] * gp[3], gp[0], gp[0] * gp[4], gp[2]]                # τ = kp(θ + kpx x + kdx ẋ) + kd θ̇  (ki ≈ 0)
    gain_diff_pct = [100 * (abs(a) / abs(b) - 1) for a, b in zip(K_pid_equiv, K.ravel())]
    o_push = {n: wip.simulate(P, c(), T=3.0, dt=DT, push=(0.2, PUSH_T, 0.8 * min(F_lqr, F_pid))) for n, c in (("LQR", lqr), ("PID", pid))}
    scales = np.array([0.6, 0.8, 1.0, 1.2, 1.4, 1.6])
    rob = {"scale": scales.tolist(), "LQR": [], "PID": [], "LQR_sinirli": []}
    for s in scales:
        ps = replace(P, l=P.l * s, I_b=P.I_b * s**2)
        rob["LQR"].append(max_push(ps, lqr)); rob["PID"].append(max_push(ps, pid)); rob["LQR_sinirli"].append(max_push(ps, lqrc))
    print("push", F_lqr, F_pid, rob, time.time() - t0)

    # --- kestirim: ideal ↔ Kalman ↔ tamamlayıcı (gürültülü sensör, sapmalı jiroskop), 8 tohum
    est = {}
    alphas = [0.9, 0.95, 0.98, 0.99, 0.995, 0.998]
    comp_sweep = {}
    for a_ in alphas:
        errs = []
        for seed in range(4):
            o = wip.simulate(P, lqr(), T=10.0, dt=DT, s0=(0, math.radians(3), 0, 0), sensors=SENS, est="comp", seed=100 + seed, kf={"alpha": a_})
            sl = slice(int(2 / DT), None)
            errs.append(90.0 if o["fell"] else math.degrees(np.sqrt(np.mean((o["th_hat"][sl] - o["th"][sl]) ** 2))))
        comp_sweep[a_] = float(np.mean(errs))
    a_best = min(comp_sweep, key=comp_sweep.get)
    for e in ("kalman", "comp"):
        rows = []
        for seed in range(8):
            o = wip.simulate(P, lqr(), T=10.0, dt=DT, s0=(0, math.radians(3), 0, 0), sensors=SENS, est=e, seed=seed, kf={"alpha": a_best} if e == "comp" else None)
            sl = slice(int(2 / DT), None)
            rows.append({"fell": o["fell"], "th_err_deg": math.degrees(np.sqrt(np.mean((o["th_hat"][sl] - o["th"][sl]) ** 2))),
                         "th_rms_deg": math.degrees(np.sqrt(np.mean(o["th"][sl] ** 2))), "x_drift_cm": 100 * abs(o["x"][-1]),
                         "tau_rms": float(np.sqrt(np.mean(o["tau"][sl] ** 2)))})
        est[e] = {k: float(np.mean([r[k] for r in rows])) for k in rows[0] if k != "fell"} | {"falls": int(sum(r["fell"] for r in rows))}
    o_kal = wip.simulate(P, lqr(), T=10.0, dt=DT, s0=(0, math.radians(3), 0, 0), sensors=SENS, est="kalman", seed=0)
    o_cmp = wip.simulate(P, lqr(), T=10.0, dt=DT, s0=(0, math.radians(3), 0, 0), sensors=SENS, est="comp", seed=0, kf={"alpha": a_best})
    print("est", est, time.time() - t0)

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(3, 1, figsize=(6.4, 5.0), sharex=True)
    for o, col, lab in ((o_lqr, pk.S1, "LQR"), (o_pid, pk.S2, "PID (optimize)")):
        axs[0].plot(o["t"], np.degrees(o["th"]), color=col, label=lab)
        axs[1].plot(o["t"], 100 * o["x"], color=col)
        axs[2].plot(o["t"], o["tau"], color=col)
    axs[2].axhline(P.tau_max, color=pk.CRIT, ls="--", lw=0.8); axs[2].axhline(-P.tau_max, color=pk.CRIT, ls="--", lw=0.8)
    axs[0].set_ylabel("Eğim θ [°]"); axs[1].set_ylabel("Konum x [cm]"); axs[2].set_ylabel("Tork [N·m]"); axs[2].set_xlabel("Zaman [s]")
    axs[0].legend(fontsize=8); axs[0].set_title("10° eğimden toparlanma (doğrusal olmayan model, tork sınırı)")
    figs["recovery"] = pk.save(fig, FIG / "01_toparlanma.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    for n, col in (("LQR", pk.S1), ("PID", pk.S2)):
        o = o_push[n]; axs[0].plot(o["t"], np.degrees(o["th"]), color=col, label=n)
    axs[0].axvspan(0.2, 0.2 + PUSH_T, color=pk.GRID, alpha=0.6, lw=0)
    axs[0].set_xlabel("Zaman [s]"); axs[0].set_ylabel("Eğim θ [°]"); axs[0].legend(fontsize=8)
    axs[0].set_title(f"{0.8*min(F_lqr, F_pid):.1f} N × {PUSH_T:g} s itme".replace(".", ","))
    axs[1].plot(np.array(rob["scale"]) * P.l * 100, rob["LQR"], "o-", color=pk.S1, label="LQR")
    axs[1].plot(np.array(rob["scale"]) * P.l * 100, rob["PID"], "s-", color=pk.S2, label="PID (optimize)")
    axs[1].plot(np.array(rob["scale"]) * P.l * 100, rob["LQR_sinirli"], "^--", color=pk.S3, label="LQR + eğim ref. sınırı")
    axs[1].axvline(P.l * 100, color=pk.INK2, ls=":", lw=0.8)
    axs[1].set_xlabel("Ağırlık merkezi yüksekliği l [cm] (kazançlar sabit)"); axs[1].set_ylabel("Dayanılan en büyük itme [N]"); axs[1].legend(fontsize=8)
    axs[1].set_title("Gürbüzlük: model değişince itme dayanımı")
    figs["push"] = pk.save(fig, FIG / "02_itme_gurbuzluk.png")

    fig, axs = plt.subplots(2, 1, figsize=(6.4, 4.0), sharex=True)
    sl = slice(int(0.5 / DT), None)
    axs[0].plot(o_cmp["t"][sl], np.degrees(o_cmp["th_hat"][sl] - o_cmp["th"][sl]), color=pk.S2, lw=0.7, label=f"Tamamlayıcı filtre (α = {a_best:g})".replace(".", ","))
    axs[0].plot(o_kal["t"][sl], np.degrees(o_kal["th_hat"][sl] - o_kal["th"][sl]), color=pk.S1, lw=1.0, label="Kalman filtresi")
    axs[0].axhline(0, color=pk.INK2, lw=0.6)
    axs[0].set_ylabel("Açı kestirim hatası [°]"); axs[0].legend(fontsize=7.5, ncol=2); axs[0].set_title("Durum kestirimi: gürültülü ivmeölçer + sapmalı jiroskop")
    axs[1].plot(o_kal["t"], 100 * o_kal["x"], color=pk.S1, label="LQR + Kalman")
    axs[1].plot(o_cmp["t"], 100 * o_cmp["x"], color=pk.S2, label="LQR + tamamlayıcı filtre")
    axs[1].set_ylabel("Konum x [cm]"); axs[1].set_xlabel("Zaman [s]"); axs[1].legend(fontsize=7.5)
    figs["estimation"] = pk.save(fig, FIG / "03_kestirim.png")

    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    ax.plot(ol_poles.real, ol_poles.imag, "x", color=pk.CRIT, ms=9, mew=2, label="Açık çevrim")
    ax.plot(cl_poles.real, cl_poles.imag, "o", color=pk.S1, ms=7, label="LQR kapalı çevrim")
    ax.axvline(0, color=pk.INK2, lw=0.8); ax.set_xlabel("Re [1/s]"); ax.set_ylabel("Im [rad/s]"); ax.legend(fontsize=8)
    ax.set_title("Kutup yerleşimi (doğrusal model)")
    figs["poles"] = pk.save(fig, FIG / "04_kutuplar.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "robot": P.__dict__, "dt": DT, "Q_diag": np.diag(Q).tolist(), "R": float(R[0, 0]), "theta0_deg": 10.0,
        "K_lqr": K.ravel().tolist(), "pid_gains": gp.tolist(), "pid_opt_evals": len(hist),
        "open_loop_poles": [[float(z.real), float(z.imag)] for z in ol_poles], "closed_loop_poles": [[float(z.real), float(z.imag)] for z in cl_poles],
        "unstable_pole": float(max(ol_poles.real)), "time_to_double_s": float(math.log(2) / max(ol_poles.real)),
        "recovery": {"LQR": m_lqr, "PID": m_pid}, "J_ratio_pid_lqr": m_pid["J"] / m_lqr["J"],
        "max_push_N": {"LQR": F_lqr, "PID": F_pid, "LQR_sinirli": F_lqrc}, "K_pid_equiv": K_pid_equiv, "gain_diff_pct": gain_diff_pct,
        "comp_alpha_sweep": {str(k): v for k, v in comp_sweep.items()}, "comp_alpha_best": a_best, "push_duration_s": PUSH_T, "robustness": rob,
        "sensors": SENS, "estimation": est,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
