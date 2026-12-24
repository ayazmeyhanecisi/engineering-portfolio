"""Batarya modülü hava soğutması – tasarım taraması, optimizasyon, doğrulama, grafikler → outputs/results.json"""
from __future__ import annotations
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import battery_model as bm  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
CELL, AIR = bm.Cell(), bm.Air()
BASE = bm.Module()
T_LIM, DT_LIM, C_DESIGN = 40.0, 5.0, 2.0
PR_MAX = 1.40   # paketleme (hacim/enerji yoğunluğu) sınırı – tasarım varsayımı


def run(V, pr, C=C_DESIGN, **kw):
    return bm.simulate(replace(BASE, V_in=V, pitch_ratio=pr), CELL, C, n_out=121, **kw)


def margin(V, pr, C=C_DESIGN):
    s = run(V, pr, C)
    return max(s["T_max"] - T_LIM, s["dT_cells"] - DT_LIM)


def min_velocity(pr, C=C_DESIGN, lo=0.2, hi=15.0):
    if margin(hi, pr, C) > 0:
        return None
    if margin(lo, pr, C) <= 0:
        return lo
    return brentq(lambda v: margin(v, pr, C), lo, hi, xtol=1e-4)


def main():
    t0 = time.time()
    # ---- 1. Tasarım haritası
    Vs = np.round(np.linspace(0.5, 6.0, 23), 3); PRs = np.round(np.linspace(1.10, 1.80, 15), 3)
    Tmax = np.zeros((len(PRs), len(Vs))); dT = np.zeros_like(Tmax); Pf = np.zeros_like(Tmax)
    for i, pr in enumerate(PRs):
        for j, V in enumerate(Vs):
            s = run(V, pr); Tmax[i, j], dT[i, j], Pf[i, j] = s["T_max"], s["dT_cells"], s["flow"]["P_fan"]
    print(f"harita: {time.time()-t0:.0f}s")

    # ---- 2. Her aralık oranı için şartı sağlayan min. hız → fan gücü
    curve = []
    for pr in np.round(np.linspace(1.10, 1.80, 29), 3):
        v = min_velocity(pr)
        if v is None:
            continue
        s = run(v, pr)
        curve.append({"pitch_ratio": float(pr), "V_min": v, "P_fan_W": s["flow"]["P_fan"], "dp_Pa": s["flow"]["dp"],
                      "T_max": s["T_max"], "dT_cells": s["dT_cells"], "h": s["flow"]["h"],
                      "volume_rel": float((pr / 1.10) ** 2)})
    dense = curve[0]
    # Fan gücü S/D ile monoton azalır → gerçek ödünleşim hacimle; paketleme sınırı S/D ≤ PR_MAX (varsayım)
    pr_opt = PR_MAX; v_opt = min_velocity(pr_opt)
    s_opt = bm.simulate(replace(BASE, V_in=v_opt, pitch_ratio=pr_opt), CELL, C_DESIGN, n_out=241)
    s_dense = bm.simulate(replace(BASE, V_in=dense["V_min"], pitch_ratio=dense["pitch_ratio"]), CELL, C_DESIGN, n_out=241)
    print(f"optimum pr={pr_opt:.3f} V={v_opt:.3f} P={s_opt['flow']['P_fan']:.3f} W")

    # ---- 3. C oranı karşılaştırması (optimum geometri ve hız)
    crate = []
    for C in (1.0, 2.0, 3.0):
        s = bm.simulate(replace(BASE, V_in=v_opt, pitch_ratio=pr_opt), CELL, C, n_out=241)
        vC = min_velocity(pr_opt, C)
        crate.append({"C": C, "Q_cell_W": s["Q_cell"], "T_max": s["T_max"], "dT_cells": s["dT_cells"],
                      "t": s["t"], "core_max_t": s["core"].max(1), "V_needed": vC,
                      "P_fan_needed_W": (run(vC, pr_opt, C)["flow"]["P_fan"] if vC else None)})

    # ---- 4. Doğrulama
    st = bm.steady_radial_check(CELL, Q=s_opt["Q_cell"], h=s_opt["flow"]["h"], Nr=15)
    lp = bm.lumped_check(CELL, C_rate=C_DESIGN, h=s_opt["flow"]["h"])
    nr_conv = [{"Nr": n, "T_max": bm.simulate(replace(BASE, V_in=v_opt, pitch_ratio=pr_opt), CELL, C_DESIGN, Nr=n, n_out=61)["T_max"]}
               for n in (3, 6, 10, 15, 30, 60)]
    # eş-sıcaklık (topaklanmış, k→∞) kabulü ne kadar yanılırdı? (Bi > 0.1 olduğu için geçersiz olmalı)
    s_lump = bm.simulate(replace(BASE, V_in=v_opt, pitch_ratio=pr_opt), replace(CELL, k_r=1e4), C_DESIGN, n_out=61)

    # ---- 5. Grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    cs = ax.contourf(Vs, PRs, Tmax, levels=14, cmap=pk.DIV)
    cb = fig.colorbar(cs, ax=ax); cb.set_label("Maks. çekirdek sıcaklığı [°C]", color=pk.INK2)
    ok = (Tmax <= T_LIM) & (dT <= DT_LIM)
    ax.contour(Vs, PRs, ok.astype(float), levels=[0.5], colors=pk.INK, linewidths=2)
    cl = ax.contour(Vs, PRs, Pf, levels=[1, 2, 5, 10, 20, 50], colors="white", linewidths=0.8, linestyles="--")
    ax.clabel(cl, fmt=lambda v: f"{v:g} W", fontsize=7)
    ax.plot(v_opt, pr_opt, marker="*", ms=14, color=pk.S4, mec=pk.INK)
    ax.set_xlabel("Giriş hava hızı V [m/s]"); ax.set_ylabel("Hücre aralık oranı S/D")
    ax.set_title("Tasarım haritası, 2C deşarj")
    ax.text(0.99, 0.02, f"siyah çizginin sağı: T ≤ {T_LIM:.0f} °C ve ΔT ≤ {DT_LIM:.0f} K\nkesikli: fan gücü · ★ seçilen tasarım",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7.5, color="white")
    ax.grid(False)
    figs["design_map"] = pk.save(fig, FIG / "01_tasarim_haritasi.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    vol = [100 * (c["volume_rel"] - 1) for c in curve]
    ax.plot(vol, [c["P_fan_W"] for c in curve], color=pk.S1, marker="o", ms=4, label="Şartları sağlayan min. fan gücü")
    ax.plot(0, s_dense["flow"]["P_fan"], marker="o", ms=9, color=pk.S2, ls="none", label=f"Sıkı paket S/D={dense['pitch_ratio']:.2f}")
    ax.plot(100 * ((pr_opt / dense["pitch_ratio"]) ** 2 - 1), s_opt["flow"]["P_fan"], marker="*", ms=15, color=pk.S4,
            mec=pk.INK, ls="none", label=f"Seçilen S/D={pr_opt:.2f} (paketleme sınırı)")
    ax.set_xlabel("Modül taban alanı artışı [%] (sıkı pakete göre)"); ax.set_ylabel("Fan gücü [W]"); ax.set_yscale("log")
    ax.set_title("Pareto: hacim ↔ fan gücü (2C, T ≤ 40 °C, ΔT ≤ 5 K)")
    ax.legend(loc="upper right", fontsize=8)
    figs["fan_vs_pitch"] = pk.save(fig, FIG / "02_fan_gucu_aralik.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    for r, col in zip((0, BASE.N_L // 2, BASE.N_L - 1), (pk.S1, pk.S3, pk.S2)):
        ax.plot(s_opt["t"] / 60, s_opt["core"][:, r], color=col, label=f"{r+1}. sıra – çekirdek")
    ax.plot(s_opt["t"] / 60, s_opt["T_surf"][:, -1], color=pk.S2, ls="--", lw=1.5, label=f"{BASE.N_L}. sıra – yüzey")
    ax.axhline(T_LIM, color=pk.INK2, lw=1, ls=":")
    ax.set_xlabel("Zaman [dk]"); ax.set_ylabel("Sıcaklık [°C]")
    ax.set_title(f"Seçilen tasarımda 2C deşarj (S/D = {pr_opt:.2f}, V = {v_opt:.2f} m/s)")
    ax.legend(fontsize=8, loc="lower right")
    figs["transient"] = pk.save(fig, FIG / "03_gecici_sicaklik.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    rows = np.arange(1, BASE.N_L + 1)
    ax.plot(rows, s_opt["core"][-1], color=pk.S2, marker="o", label="Hücre çekirdeği")
    ax.plot(rows, s_opt["T_surf"][-1], color=pk.S1, marker="o", label="Hücre yüzeyi")
    ax.plot(rows, s_opt["T_air"][-1][:-1], color=pk.S3, marker="o", label="Sıra girişindeki hava")
    ax.set_xlabel("Akış yönünde sıra no"); ax.set_ylabel("Sıcaklık [°C]")
    ax.set_title("Deşarj sonunda akış yönünde sıcaklık dağılımı")
    ax.legend(fontsize=8)
    figs["rows"] = pk.save(fig, FIG / "04_sira_dagilimi.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    for c, col in zip(crate, (pk.S1, pk.S2, pk.S3)):
        ax.plot(c["t"] / 60, c["core_max_t"], color=col, label=f"{c['C']:.0f}C ({c['Q_cell_W']:.2f} W/hücre)")
    ax.axhline(T_LIM, color=pk.INK2, lw=1, ls=":")
    ax.set_xlabel("Zaman [dk]"); ax.set_ylabel("Maks. çekirdek sıcaklığı [°C]")
    ax.set_title("Deşarj hızının etkisi (seçilen geometri ve hız sabit)")
    ax.legend(fontsize=8, loc="lower right")
    figs["crate"] = pk.save(fig, FIG / "05_c_orani.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.0))
    axs[0].plot(st["r"] * 1e3, st["T_an"], color=pk.S2, label="Analitik")
    axs[0].plot(st["r"] * 1e3, st["T_fv"], color=pk.S1, marker="o", ms=4, ls="none", label="Sonlu hacim")
    axs[0].set_xlabel("Yarıçap r [mm]"); axs[0].set_ylabel("T [°C]"); axs[0].set_title("Kararlı radyal profil")
    axs[0].legend(fontsize=8)
    axs[1].plot(lp["t"] / 60, lp["T_an"], color=pk.S2, label="Analitik (üstel)")
    axs[1].plot(lp["t"][::10] / 60, lp["T_num"][::10], color=pk.S1, marker="o", ms=4, ls="none", label="Sayısal")
    axs[1].set_xlabel("Zaman [dk]"); axs[1].set_title("Topaklanmış limit (k→∞)"); axs[1].legend(fontsize=8)
    figs["validation"] = pk.save(fig, FIG / "06_dogrulama.png")

    out = {
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "params": {"cell": asdict(CELL), "air": asdict(AIR), "module": asdict(BASE), "T_lim": T_LIM, "dT_lim": DT_LIM,
                   "C_design": C_DESIGN, "n_cells": BASE.N_T * BASE.N_L},
        "map": {"V": Vs, "pitch": PRs, "T_max": Tmax, "dT": dT, "P_fan": Pf, "feasible_count": int(ok.sum())},
        "curve": curve,
        "optimum": {"pitch_ratio": pr_opt, "V": v_opt, "flow": s_opt["flow"], "T_max": s_opt["T_max"],
                    "dT_cells": s_opt["dT_cells"], "dT_core_surface": s_opt["dT_core_surface"],
                    "energy": s_opt["energy"], "Q_cell": s_opt["Q_cell"], "row_T_max": s_opt["row_T_max"] + 1},
        "dense": {"pitch_ratio": dense["pitch_ratio"], "V": dense["V_min"], "flow": s_dense["flow"],
                  "T_max": s_dense["T_max"], "dT_cells": s_dense["dT_cells"]},
        "fan_saving_vs_dense_pct": 100 * (1 - s_opt["flow"]["P_fan"] / s_dense["flow"]["P_fan"]),
        "volume_increase_vs_dense_pct": 100 * ((pr_opt / dense["pitch_ratio"]) ** 2 - 1),
        "crate": [{k: v for k, v in c.items() if k not in ("t", "core_max_t")} for c in crate],
        "validation": {"steady_radial_max_err_K": st["max_err_K"], "core_rise_analytic_K": st["core_rise_an_K"],
                       "lumped_max_err_K": lp["max_err_K"], "tau_s": lp["tau_s"], "Nr_convergence": nr_conv,
                       "energy_balance_err_pct": s_opt["energy"]["balance_err_pct"],
                       "lumped_model_T_max": s_lump["T_max"],
                       "lumped_underestimate_K": s_opt["T_max"] - s_lump["T_max"], "Biot": s_opt["flow"]["Bi"]},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1),
    }
    pk.write_results(ROOT, out)
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
