"""Hidrolik pres/kaldırma silindiri: boyutlandırma + dinamik benzetim (valf açma biçimi, sabit pompa ↔ yük algılamalı pompa enerji verimi, hava etkisi)."""
from __future__ import annotations
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import hyd  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
F_REQ, V_REQ, P_SYS, STROKE = 50e3, 0.10, 160 * hyd.BAR, 0.50
N_PUMP, ETA_V, ETA_TOT = 1450.0, 0.95, 0.85
T_OPEN = 0.1


def main():
    t0 = time.time()
    sz = hyd.size_cylinder(F_REQ, V_REQ, P_SYS, STROKE)
    Q = sz["A_A"] * V_REQ
    disp_cc = Q / (N_PUMP / 60) / ETA_V * 1e6
    P_motor = 180 * hyd.BAR * Q / ETA_TOT / 1e3
    base = hyd.Circuit(D=sz["D"], d=sz["d"], S=STROKE, F_load=F_REQ, Q_pump=Q)
    pA_hold = (F_REQ + base.p_tank * base.A_B) / base.A_A                        # yük tutma (çek valf): başlangıçta denge
    S0 = [0.0, 0.0, pA_hold, base.p_tank, base.p_tank]
    print("size", sz, disp_cc, P_motor)

    # 1) valf açma biçimi
    step = lambda t: 1.0 if t >= T_OPEN else 0.0
    ramp = lambda t: float(np.clip((t - T_OPEN) / 0.3, 0, 1))
    runs = {"Basamak açma": hyd.simulate(base, step, T=1.4, s0=S0), "Rampa 0,3 s": hyd.simulate(base, ramp, T=1.4, s0=S0)}
    def mets(o):
        k = o["t"] > T_OPEN
        v_ss = Q / base.A_A
        return {"pA_peak_bar": float(o["pA"].max() / hyd.BAR), "pP_peak_bar": float(o["pP"].max() / hyd.BAR), "v_peak": float(o["v"].max()),
                "v_overshoot_pct": float(100 * (o["v"].max() / v_ss - 1)), "pA_ss_bar": float(np.median(o["pA"][(o["t"] > 1.0) & (o["t"] < 1.3)]) / hyd.BAR),
                "x_end": float(o["x"][-1])}
    M_open = {k: mets(o) for k, o in runs.items()}
    print("open", M_open, time.time() - t0)

    # 2) çevrim enerji verimi: uzama (rampa) → strok sonunda 1 s presleme (valf açık) → 1,5 s bekleme (valf kapalı)
    T_ext = STROKE / V_REQ + 0.6
    u_cyc = lambda t: float(np.clip((t - T_OPEN) / 0.3, 0, 1)) if t < T_ext + 1.0 else 0.0
    T_cyc = T_ext + 1.0 + 1.5
    cyc = {"Sabit pompa + emniyet valfi": hyd.simulate(base, u_cyc, T=T_cyc, s0=S0), "Yük algılamalı (LS) pompa": hyd.simulate(base, u_cyc, T=T_cyc, load_sense=True, s0=S0)}
    E = {k: {"E_pump_kJ": o["E_pump"] / 1e3, "E_useful_kJ": o["E_useful"] / 1e3, "E_relief_kJ": o["E_relief"] / 1e3, "eff_pct": 100 * o["E_useful"] / o["E_pump"],
             "t_ext": float(o["t"][np.argmax(o["x"] >= 0.99 * STROKE)]) if (o["x"] >= 0.99 * STROKE).any() else None} for k, o in cyc.items()}
    ls_saving = 100 * (1 - E["Yük algılamalı (LS) pompa"]["E_pump_kJ"] / E["Sabit pompa + emniyet valfi"]["E_pump_kJ"])
    print("energy", E, ls_saving, time.time() - t0)

    # 3) hava (etkin yığın modülü) etkisi
    betas = [0.4e9, 0.8e9, 1.2e9, 1.6e9]
    air = {}
    for b in betas:
        c = replace(base, beta=b)
        o = hyd.simulate(c, step, T=1.4, s0=S0)
        air[b] = {"f_h_min": float(min(c.omega_h(x) for x in np.linspace(0, STROKE, 51)) / (2 * np.pi)), **mets(o)}
    print("air", air, time.time() - t0)

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(3, 1, figsize=(6.4, 5.2), sharex=True)
    for (k, o), col in zip(runs.items(), (pk.S2, pk.S1)):
        axs[0].plot(o["t"], o["u"], color=col, label=k)
        axs[1].plot(o["t"], o["pA"] / hyd.BAR, color=col); axs[1].plot(o["t"], o["pP"] / hyd.BAR, color=col, ls=":", lw=1)
        axs[2].plot(o["t"], o["v"] * 1e3, color=col)
    axs[1].axhline(base.p_relief / hyd.BAR, color=pk.CRIT, ls="--", lw=0.8)
    axs[0].set_ylabel("Valf açıklığı"); axs[1].set_ylabel("Basınç [bar]"); axs[2].set_ylabel("Hız [mm/s]"); axs[2].set_xlabel("Zaman [s]")
    axs[0].legend(fontsize=8); axs[1].text(0.02, base.p_relief / hyd.BAR + 3, "emniyet valfi (noktalı: pompa hattı)", fontsize=7, color=pk.CRIT)
    axs[0].set_title(f"Uzama başlangıcı: {F_REQ/1e3:.0f} kN yük, Ø{sz['D']*1e3:.0f}/{sz['d']*1e3:.0f} mm silindir")
    figs["opening"] = pk.save(fig, FIG / "01_valf_acma.png")

    fig, axs = plt.subplots(2, 1, figsize=(6.4, 4.0), sharex=True)
    for (k, o), col in zip(cyc.items(), (pk.S2, pk.S1)):
        axs[0].plot(o["t"], o["pP"] / hyd.BAR, color=col, label=k)
        axs[1].plot(o["t"], o["Q_p"] * o["pP"] / 1e3, color=col)
    axs[0].set_ylabel("Pompa basıncı [bar]"); axs[1].set_ylabel("Pompa hidrolik gücü [kW]"); axs[1].set_xlabel("Zaman [s]"); axs[0].legend(fontsize=7.5)
    for a_ in axs:
        a_.axvspan(T_ext, T_ext + 1.0, color=pk.GRID, alpha=0.5, lw=0); a_.axvspan(T_ext + 1.0, T_cyc, color=pk.GRID, alpha=0.25, lw=0)
    axs[0].text(T_ext + 0.05, 20, "presleme", fontsize=7.5); axs[0].text(T_ext + 1.05, 20, "bekleme (valf kapalı)", fontsize=7.5)
    axs[0].set_title("Çevrim: uzama → presleme → bekleme")
    figs["cycle"] = pk.save(fig, FIG / "02_cevrim_enerji.png")

    fig, axs = plt.subplots(1, 3, figsize=(8.6, 2.8))
    xs = np.linspace(0, STROKE, 101)
    for b, col in zip(betas, (pk.S2, pk.S4, pk.S1, pk.S3)):
        c = replace(base, beta=b)
        axs[0].plot(xs * 1e3, [c.omega_h(x) / (2 * np.pi) for x in xs], color=col, label=f"β = {b/1e9:.1f} GPa".replace(".", ","))
    axs[0].set_xlabel("Piston konumu [mm]"); axs[0].set_ylabel("Doğal frekans f_h [Hz]"); axs[0].legend(fontsize=7)
    axs[0].set_title("Hidrolik doğal frekans", fontsize=9)
    bx = [b / 1e9 for b in betas]
    axs[1].plot(bx, [air[b]["v_overshoot_pct"] for b in betas], "o-", color=pk.S1)
    axs[1].set_ylabel("Hız aşımı [%]"); axs[1].set_title("Basamak açma: hız aşımı", fontsize=9)
    axs[2].plot(bx, [air[b]["pA_peak_bar"] - air[b]["pA_ss_bar"] for b in betas], "s-", color=pk.S2)
    axs[2].set_ylabel("Basınç tepesi − kararlı [bar]"); axs[2].set_title("Basamak açma: basınç tepesi", fontsize=9)
    for a_ in axs[1:]:
        a_.set_xlabel("Etkin yığın modülü β [GPa]")
    figs["air"] = pk.save(fig, FIG / "03_hava_etkisi.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "F_req": F_REQ, "v_req": V_REQ, "p_sys_bar": P_SYS / hyd.BAR, "stroke": STROKE,
        "sizing": sz, "Q_Lmin": Q * 60000, "pump_disp_cc": disp_cc, "n_pump": N_PUMP, "eta_v": ETA_V, "eta_tot": ETA_TOT, "P_motor_kW": P_motor,
        "circuit": {k: v for k, v in base.__dict__.items()}, "p_relief_bar": base.p_relief / hyd.BAR, "f_h_min": float(min(base.omega_h(x) for x in xs) / (2 * np.pi)),
        "opening": M_open, "energy": E, "ls_saving_pct": ls_saving, "air": {f"{b/1e9:.1f}": v for b, v in air.items()},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
