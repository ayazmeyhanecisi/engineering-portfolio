"""2 eksenli robot kol: al-bırak çevrimi için yörünge profili karşılaştırması, en kısa hareket süresi, motor + redüktör oranı seçimi."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import arm as am  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
ARM = am.Arm()
PA, PB = np.array([0.42, -0.12]), np.array([-0.12, 0.38])        # al → bırak (m)
T_MOVE, DWELL = 0.8, 0.3
DT = 1e-3
TAU_LIM = np.array([25.0, 10.0])                                    # redüktör çıkışında izin verilen tepe tork (N·m)
KINDS = ("kubik", "quintic", "trapez")
NAMES = {"kubik": "Kübik (eklem)", "quintic": "5. derece (eklem)", "trapez": "Trapez hız (eklem)", "kartezyen": "5. derece (Kartezyen doğru)"}
MOTORS = [am.Motor("Servo 400 W", 1.27, 3.82, 3000, 0.27e-4), am.Motor("Servo 200 W", 0.64, 1.91, 3000, 0.18e-4),
          am.Motor("Servo 100 W", 0.32, 0.95, 3000, 0.05e-4), am.Motor("Servo 50 W", 0.16, 0.48, 3000, 0.025e-4)]
SPEED_MARGIN = 0.8                                                  # en yüksek hız ≤ %80 n_max
MARGIN_REQ = 1.5                                                    # sürekli tork / RMS tork ≥ 1,5
EFF = 0.85


def move(kind, T, pa=PA, pb=PB):
    n = int(round(T / DT)) + 1
    if kind == "kartezyen":
        t, q, dq, ddq, _ = am.cart_line_traj(ARM, pa, pb, "quintic", T, n=n)
    else:
        qa, qb = am.ik(ARM, pa), am.ik(ARM, pb)
        t, q, dq, ddq = am.joint_traj(qa, qb, kind, T, n=n)
    return t, q, dq, ddq


def cycle(kind, T):
    """al → bırak (T) → bekle → geri (T) → bekle. Eşit zaman adımlı birleştirilmiş diziler."""
    t1, q1, d1, a1 = move(kind, T)
    t2, q2, d2, a2 = move(kind, T, PB, PA)
    nd = int(round(DWELL / DT))
    hold = lambda q: (np.repeat(q[None], nd, 0), np.zeros((nd, 2)), np.zeros((nd, 2)))
    hb, ha = hold(q1[-1]), hold(q2[-1])
    q = np.vstack([q1, hb[0], q2, ha[0]]); dq = np.vstack([d1, hb[1], d2, ha[1]]); ddq = np.vstack([a1, hb[2], a2, ha[2]])
    return np.arange(len(q)) * DT, q, dq, ddq


def stats(kind, T):
    t, q, dq, ddq = move(kind, T)
    tau = am.inverse_dynamics(ARM, q, dq, ddq)
    jerk = np.gradient(ddq, t, axis=0)
    p = am.fk(ARM, q)
    path = float(np.sum(np.linalg.norm(np.diff(p, axis=0), axis=1)))
    return {"tau_peak": np.max(np.abs(tau), 0).tolist(), "tau_rms": np.sqrt(np.mean(tau**2, 0)).tolist(),
            "qd_peak": np.max(np.abs(dq), 0).tolist(), "jerk_peak": np.max(np.abs(jerk[2:-2]), 0).tolist(), "path_m": path,
            "power_peak_W": float(np.max(np.sum(np.abs(tau * dq), 1)))}


def t_min(kind):
    f = lambda T: np.max(np.max(np.abs(am.inverse_dynamics(ARM, *move(kind, T)[1:])), 0) / TAU_LIM) - 1
    return brentq(f, 0.15, 3.0, xtol=1e-4)


def gearbox_sweep(joint, kind, T):
    t, q, dq, ddq = cycle(kind, T)
    tau = am.inverse_dynamics(ARM, q, dq, ddq)[:, joint]
    ratios = np.arange(5, 301, 1.0)
    out = {}
    for m in MOTORS:
        rows = [am.motor_check(m, tau, dq[:, joint], ddq[:, joint], n, EFF) for n in ratios]
        pkk, rms, rpm = map(np.array, zip(*rows))
        ok = (pkk <= m.T_peak) & (rms <= m.T_cont) & (rpm <= SPEED_MARGIN * m.n_max)
        out[m.name] = {"ratio": ratios.tolist(), "peak": pkk.tolist(), "rms": rms.tolist(), "rpm": rpm.tolist(), "ok": ok.tolist(),
                       "feasible": [float(ratios[ok].min()), float(ratios[ok].max())] if ok.any() else None,
                       "best_ratio": float(ratios[ok][np.argmin(rms[ok])]) if ok.any() else None,
                       "best_rms_margin": float(m.T_cont / rms[ok].min()) if ok.any() else None}
        good = ok & (m.T_cont / rms >= MARGIN_REQ)
        out[m.name]["rec_ratio"] = float(ratios[good].min()) if good.any() else None                     # ≥ 1,5 ısıl pay veren en küçük oran
        out[m.name]["rec_margin"] = float(m.T_cont / rms[good][0]) if good.any() else None
        out[m.name]["rec_rpm"] = float(rpm[good][0]) if good.any() else None
        out[m.name]["rec_peak_ratio"] = float(pkk[good][0] / m.T_peak) if good.any() else None
    # yük ataleti (eklem ekseninde, en büyük) ve atalet eşleştirme oranı
    M_diag = np.array([am.mass_matrix(ARM, qq)[joint, joint] for qq in q])
    grav_share = float(np.sqrt(np.mean(am.inverse_dynamics(ARM, q, 0 * dq, 0 * ddq)[:, joint] ** 2)) / np.sqrt(np.mean(tau**2)))
    return out, float(M_diag.max()), grav_share, tau


def main():
    t0 = time.time()
    qa, qb = am.ik(ARM, PA), am.ik(ARM, PB)
    S = {k: stats(k, T_MOVE) for k in (*KINDS, "kartezyen")}
    TM = {k: t_min(k) for k in (*KINDS, "kartezyen")}
    print("stats", {k: (np.round(v["tau_peak"], 2), np.round(v["tau_rms"], 2)) for k, v in S.items()}, TM)
    gb = {}
    for j in (0, 1):
        out, Jmax, gs, tau = gearbox_sweep(j, "quintic", T_MOVE)
        gb[j] = {"motors": out, "J_load_max": Jmax, "gravity_rms_share": gs, "tau_cycle_rms": float(np.sqrt(np.mean(tau**2))),
                 "tau_cycle_peak": float(np.max(np.abs(tau)))}
        for mname, d in out.items():
            m = next(mm for mm in MOTORS if mm.name == mname)
            d["n_inertia_match"] = float(np.sqrt(Jmax / m.J_rotor))
        print("joint", j + 1, {k: (v["feasible"], v["best_ratio"], v["best_rms_margin"]) for k, v in out.items()}, "grav", gs)
    # seçim: her eklem için uygun en küçük motor
    choice = {}
    for j in (0, 1):
        for m in reversed(MOTORS):                                         # küçükten büyüğe
            d = gb[j]["motors"][m.name]
            if d["rec_ratio"] is not None:
                choice[j] = {"motor": m.name, "ratio": d["rec_ratio"], "margin": d["rec_margin"], "rpm": d["rec_rpm"], "peak_use": d["rec_peak_ratio"],
                             "n_match": d["n_inertia_match"], "feasible": d["feasible"]}
                break

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    th = np.linspace(0, 2 * np.pi, 400)
    ax.fill(np.cos(th) * (ARM.L1 + ARM.L2), np.sin(th) * (ARM.L1 + ARM.L2), color=pk.GRID, alpha=0.5, lw=0)
    ax.fill(np.cos(th) * (ARM.L1 - ARM.L2), np.sin(th) * (ARM.L1 - ARM.L2), color="white", lw=0)
    for k, col in (("quintic", pk.S1), ("kartezyen", pk.S3)):
        _, q, _, _ = move(k, T_MOVE); p = am.fk(ARM, q)
        ax.plot(p[:, 0], p[:, 1], color=col, lw=2, label=f"Uç yolu – {NAMES[k]}")
        for i in np.linspace(0, len(q) - 1, 6).astype(int):
            j1 = np.array([ARM.L1 * np.cos(q[i, 0]), ARM.L1 * np.sin(q[i, 0])])
            ax.plot([0, j1[0], p[i, 0]], [0, j1[1], p[i, 1]], "-o", color=col, lw=1, ms=3, alpha=0.35)
    ax.plot(*PA, "s", color=pk.INK, ms=7); ax.text(PA[0] + 0.035, PA[1] + 0.01, "AL", ha="left", fontsize=8)
    ax.plot(*PB, "s", color=pk.INK, ms=7); ax.text(PB[0], PB[1] + 0.03, "BIRAK", ha="center", fontsize=8)
    ax.axhline(-0.16, color=pk.INK2, lw=2); ax.set_aspect("equal"); ax.set_xlabel("x [m]"); ax.set_ylabel("y [m] (yerçekimi ↓)")
    ax.legend(fontsize=7, loc="lower left"); ax.set_title("Çalışma alanı ve iki yol (dirsek yukarı)")
    figs["workspace"] = pk.save(fig, FIG / "01_calisma_alani.png")

    fig, axs = plt.subplots(2, 2, figsize=(7.4, 4.6), sharex=True)
    for k, col in zip((*KINDS, "kartezyen"), (pk.S2, pk.S1, pk.S4, pk.S3)):
        t, q, dq, ddq = move(k, T_MOVE)
        tau = am.inverse_dynamics(ARM, q, dq, ddq)
        for j in (0, 1):
            axs[0, j].plot(t, dq[:, j], color=col, label=NAMES[k])
            axs[1, j].plot(t, tau[:, j], color=col)
            axs[1, j].axhline(TAU_LIM[j], color=pk.CRIT, ls="--", lw=0.8); axs[1, j].axhline(-TAU_LIM[j], color=pk.CRIT, ls="--", lw=0.8)
    for j in (0, 1):
        axs[0, j].set_title(f"Eklem {j+1}"); axs[0, j].set_ylabel("Hız [rad/s]"); axs[1, j].set_ylabel("Tork [N·m]"); axs[1, j].set_xlabel("Zaman [s]")
    axs[0, 0].legend(fontsize=6.5)
    figs["profiles"] = pk.save(fig, FIG / "02_profil_tork.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    for j, ax in enumerate(axs):
        for m, col in zip(MOTORS, (pk.S1, pk.S3, pk.S2, pk.S4)):
            d = gb[j]["motors"][m.name]
            r = np.array(d["ratio"]); rms = np.array(d["rms"]) / m.T_cont
            ax.plot(r, rms, color=col, label=m.name)
            if d["rec_ratio"]:
                ax.plot(d["rec_ratio"], 1 / d["rec_margin"], "o", color=col, ms=6)
            if d["feasible"]:
                ax.axvline(d["feasible"][1], color=col, lw=0.6, ls=":")
        ax.axhline(1, color=pk.CRIT, ls="--", lw=0.8); ax.axhline(1 / MARGIN_REQ, color=pk.INK2, ls=":", lw=0.8)
        ax.set_ylim(0, 3); ax.set_xlabel("Redüktör oranı n"); ax.set_ylabel("RMS motor torku / sürekli tork")
        ax.set_title(f"Eklem {j+1} (● ≥1,5 ısıl pay veren en küçük n)", fontsize=9)
        if j == 1:
            ax.set_xlim(0, 100)
    axs[0].legend(fontsize=7)
    figs["gearbox"] = pk.save(fig, FIG / "03_reduktor.png")

    fig, ax = plt.subplots(figsize=(5.6, 2.8))
    ks = list(TM)
    ax.barh([NAMES[k] for k in ks], [TM[k] for k in ks], color=[pk.S2, pk.S1, pk.S4, pk.S3])
    for i, k in enumerate(ks):
        ax.text(TM[k] + 0.01, i, f"{TM[k]:.3f} s".replace(".", ","), va="center", fontsize=8)
    ax.set_xlabel("En kısa hareket süresi [s] (tork sınırları içinde)"); ax.set_title("Aynı yolu en hızlı hangi profil yapar?")
    ax.set_xlim(0, max(TM.values()) * 1.25)
    figs["tmin"] = pk.save(fig, FIG / "04_min_sure.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "arm": ARM.__dict__, "dyn_coeffs": list(ARM.a), "PA": PA.tolist(), "PB": PB.tolist(),
        "qa_deg": np.degrees(qa).tolist(), "qb_deg": np.degrees(qb).tolist(), "T_move": T_MOVE, "dwell": DWELL, "tau_lim": TAU_LIM.tolist(), "eff": EFF,
        "stats": S, "t_min": TM, "names": NAMES,
        "gearbox": {str(j + 1): {k: v for k, v in gb[j].items() if k != "motors"} | {"motors": {m: {kk: vv for kk, vv in d.items() if kk not in ("ratio", "peak", "rms", "rpm", "ok")}
                                                                                     for m, d in gb[j]["motors"].items()}} for j in (0, 1)},
        "choice": {str(j + 1): c for j, c in choice.items()},
        "motors": [m.__dict__ for m in MOTORS], "speed_margin": SPEED_MARGIN, "margin_req": MARGIN_REQ,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s", choice)


if __name__ == "__main__":
    main()
