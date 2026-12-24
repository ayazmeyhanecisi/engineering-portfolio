"""Küçük rüzgâr türbini (R = 1,5 m): Schmitz optimum kanat ↔ doğrusallaştırılmış (üretilebilir) kanat, Cp–λ, güç eğrisi (devir sınırı + pitch), Weibull ile yıllık enerji."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from scipy.special import gamma

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import bem  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
R, RH, B = 1.5, 0.2, 3
LAM_D = 7.0
TIP_MAX = 70.0                 # m/s uç hızı sınırı (gürültü/erozyon)
P_RATED = 2500.0               # W (mil gücü)
V_IN, V_OUT = 3.0, 20.0
V_MEAN, K_W = 5.5, 2.0         # Weibull (Rayleigh) – temsilî site
C_MAX = 0.20                   # m, doğrusal kanatta kök veteri sınırı


def cp_curve(bl, edges, lams, pitch=0.0):
    V = 8.0
    return np.array([bem.rotor(bl, V, l * V / R, pitch, edges)["Cp"] for l in lams])


def best_pitch(bl, edges, lam):
    f = lambda p: -bem.rotor(bl, 8.0, lam * 8.0 / R, np.radians(p), edges)["Cp"]
    r = minimize_scalar(f, bounds=(-5, 5), method="bounded", options={"xatol": 1e-3})
    return float(r.x), float(-r.fun)


def power_curve(bl, edges, lam_opt, pitch0, vs):
    """Bölge 2: λ_opt takibi; Bölge 2,5: devir sınırı; Bölge 3: pitch ile P_rated'e sınırlama."""
    om_max = TIP_MAX / R
    out = []
    for V in vs:
        om = min(lam_opt * V / R, om_max)
        res = bem.rotor(bl, V, om, np.radians(pitch0), edges)
        pitch = pitch0
        g = lambda p: bem.rotor(bl, V, om, np.radians(p), edges)["P"] - P_RATED
        grid = np.arange(pitch0, 40.01, 0.5); gv = np.array([g(p) for p in grid])
        if gv.max() > 0:
            # feather tarafı: P(pitch) eğrisinin anma gücünü son kez kestiği nokta (stall tarafındaki kök değil)
            k = int(np.flatnonzero(gv > 0)[-1])
            pitch = brentq(g, grid[k], grid[k + 1], xtol=1e-4) if k + 1 < grid.size else grid[k]
            res = bem.rotor(bl, V, om, np.radians(pitch), edges)
        out.append({"V": float(V), "P": float(res["P"]), "Cp": float(res["Cp"]), "T": float(res["T"]), "omega": float(om), "pitch": float(pitch)})
    return out


def aep(pc):
    c = V_MEAN / gamma(1 + 1 / K_W)
    v = np.array([p["V"] for p in pc]); P = np.array([p["P"] for p in pc])
    vv = np.linspace(0, 30, 3001)
    Pv = np.where((vv >= V_IN) & (vv <= V_OUT), np.interp(vv, v, P), 0.0)
    return float(np.trapezoid(Pv * bem.weibull_pdf(vv, K_W, c), vv) * 8760 / 1000)     # kWh/yıl


def main():
    t0 = time.time()
    alpha_d, cl_d, cd_d, ld = bem.design_alpha()
    opt, edges = bem.schmitz_blade(R, RH, B, LAM_D, cl_d, alpha_d, n=30)
    lin = bem.linearized(opt, c_max=C_MAX)
    flat = bem.Blade(R, RH, B, opt.r, np.full_like(opt.r, float(np.interp(0.7 * R, opt.r, opt.chord))), np.full_like(opt.r, float(np.interp(0.7 * R, opt.r, opt.twist))))
    blades = {"Schmitz optimum": opt, "Doğrusal veter + burulma": lin, "Sabit veter, burulmasız": flat}
    lams = np.linspace(2, 12, 41)
    cps = {n: cp_curve(b, edges, lams) for n, b in blades.items()}
    peak = {}
    for n, b in blades.items():
        i = int(np.argmax(cps[n])); l0 = lams[i]
        r0 = minimize_scalar(lambda l: -bem.rotor(b, 8.0, l * 8.0 / R, 0.0, edges)["Cp"], bounds=(l0 - 0.5, l0 + 0.5), method="bounded")
        from scipy.optimize import minimize
        r2 = minimize(lambda z: -bem.rotor(b, 8.0, z[0] * 8.0 / R, np.radians(z[1]), edges)["Cp"], [float(r0.x), 0.0], method="Nelder-Mead",
                      options={"xatol": 1e-4, "fatol": 1e-7})
        peak[n] = {"lam_pitch0": float(r0.x), "Cp_pitch0": float(-r0.fun), "lam": float(r2.x[0]), "pitch_opt_deg": float(r2.x[1]), "Cp": float(-r2.fun)}
    print("peak", peak, time.time() - t0)
    cp_glauert = bem.glauert_ideal_cp(peak["Schmitz optimum"]["lam"], RH / R * peak["Schmitz optimum"]["lam"])

    vs = np.arange(V_IN, V_OUT + 0.01, 0.5)
    pcs = {n: power_curve(blades[n], edges, peak[n]["lam"], peak[n]["pitch_opt_deg"], vs) for n in ("Schmitz optimum", "Doğrusal veter + burulma")}
    aeps = {n: aep(pc) for n, pc in pcs.items()}
    v_rated = {n: float(next(p["V"] for p in pc if p["P"] >= P_RATED - 1)) for n, pc in pcs.items()}
    print("aep", aeps, v_rated, time.time() - t0)
    # durum: tasarım noktasında radyal dağılımlar
    V = 7.0
    d = bem.rotor(opt, V, LAM_D * V / R, 0.0, edges)
    rad = {"r": opt.r.tolist(), "a": [e["a"] for e in d["el"]], "ap": [e["ap"] for e in d["el"]], "alpha_deg": [np.degrees(e["alpha"]) for e in d["el"]],
           "F": [e["F"] for e in d["el"]]}
    m_opt = float(np.trapezoid(opt.chord, opt.r)); m_lin = float(np.trapezoid(lin.chord, lin.r))

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    cols = {"Schmitz optimum": pk.S1, "Doğrusal veter + burulma": pk.S3, "Sabit veter, burulmasız": pk.S2}
    for n, b in blades.items():
        axs[0].plot(b.r / R, b.chord * 1e3, color=cols[n], label=n); axs[1].plot(b.r / R, np.degrees(b.twist), color=cols[n])
    axs[0].set_xlabel("r / R"); axs[0].set_ylabel("Veter [mm]"); axs[0].legend(fontsize=7.5); axs[0].set_title("Veter dağılımı")
    axs[1].set_xlabel("r / R"); axs[1].set_ylabel("Burulma [°]"); axs[1].set_title("Burulma dağılımı")
    figs["blade"] = pk.save(fig, FIG / "01_kanat_geometrisi.png")

    fig, ax = plt.subplots(figsize=(6.0, 3.2))
    ax.plot(lams, [bem.glauert_ideal_cp(l) for l in lams], color=pk.INK2, ls=":", label="İdeal (Glauert, iz dönmeli)")
    ax.axhline(16 / 27, color=pk.INK2, ls="--", lw=0.8); ax.text(2.1, 16 / 27 + 0.005, "Betz 16/27", fontsize=8, color=pk.INK2)
    for n in blades:
        ax.plot(lams, cps[n], color=cols[n], label=f"{n} (maks {peak[n]['Cp_pitch0']:.3f})".replace(".", ","))
    ax.set_ylim(0, 0.65); ax.set_xlabel("Uç hız oranı λ"); ax.set_ylabel("Güç katsayısı Cp"); ax.legend(fontsize=7.5, loc="lower center")
    ax.set_title("BEM: Cp–λ eğrileri (pitch = 0; uç/göbek kaybı + sürükleme dahil)")
    figs["cp"] = pk.save(fig, FIG / "02_cp_lambda.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    for n, pc in pcs.items():
        axs[0].plot([p["V"] for p in pc], [p["P"] / 1e3 for p in pc], color=cols[n], label=f"{n}: {aeps[n]:.0f} kWh/yıl".replace(".", ","))
    c = V_MEAN / gamma(1 + 1 / K_W); vv = np.linspace(0, 20, 400)
    ax2 = axs[0]
    axs[0].set_xlabel("Rüzgâr hızı [m/s]"); axs[0].set_ylabel("Mil gücü [kW]"); axs[0].legend(fontsize=7); axs[0].set_title("Güç eğrisi")
    pc = pcs["Schmitz optimum"]
    axs[1].plot([p["V"] for p in pc], [p["omega"] * 60 / (2 * np.pi) for p in pc], color=pk.S1, label="Devir [dev/dk]")
    axs[1].plot([p["V"] for p in pc], [10 * p["pitch"] for p in pc], color=pk.S4, label="Pitch × 10 [°]")
    axs[1].set_xlabel("Rüzgâr hızı [m/s]"); axs[1].legend(fontsize=7.5); axs[1].set_title("Kontrol: λ takibi → devir sınırı → pitch")
    figs["power"] = pk.save(fig, FIG / "03_guc_egrisi.png")

    fig, ax = plt.subplots(figsize=(6.0, 2.8))
    pdf = bem.weibull_pdf(vv, K_W, c)
    Pv = np.interp(vv, [p["V"] for p in pc], [p["P"] for p in pc], left=0, right=0)
    ax.fill_between(vv, 0, pdf * Pv * 8760 / 1000, color=pk.S1, alpha=0.35, lw=0)
    ax.plot(vv, pdf * Pv * 8760 / 1000, color=pk.S1)
    ax.set_xlabel("Rüzgâr hızı [m/s]"); ax.set_ylabel("Enerji yoğunluğu [kWh/yıl per m/s]")
    ax.set_title(f"Yıllık enerjinin hıza göre dağılımı (Weibull k = {K_W:g}, ort. {V_MEAN:g} m/s)".replace(".", ","))
    figs["aep"] = pk.save(fig, FIG / "04_enerji_dagilimi.png")

    fig, ax = plt.subplots(figsize=(6.0, 2.8))
    ax.plot(np.array(rad["r"]) / R, rad["a"], color=pk.S1, label="Eksenel indüksiyon a")
    ax.plot(np.array(rad["r"]) / R, rad["ap"], color=pk.S3, label="Teğetsel indüksiyon a'")
    ax.plot(np.array(rad["r"]) / R, rad["F"], color=pk.INK2, ls="--", label="Prandtl kayıp faktörü F")
    ax.axhline(1 / 3, color=pk.INK2, ls=":", lw=0.8)
    ax.set_xlabel("r / R"); ax.legend(fontsize=7.5); ax.set_title(f"Tasarım noktası (λ = {LAM_D:g}): a ≈ 1/3, uçta kayıp".replace(".", ","))
    figs["induction"] = pk.save(fig, FIG / "05_induksiyon.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "R": R, "r_hub": RH, "B": B, "lam_design": LAM_D, "tip_speed_max": TIP_MAX, "P_rated_W": P_RATED,
        "V_in": V_IN, "V_out": V_OUT, "weibull": {"mean": V_MEAN, "k": K_W, "c": V_MEAN / gamma(1 + 1 / K_W)}, "c_max_lin_m": C_MAX,
        "polar_design": {"alpha_deg": np.degrees(alpha_d), "Cl": cl_d, "Cd": cd_d, "LD": ld},
        "peak": peak, "cp_glauert_at_lam": cp_glauert, "aep_kWh": aeps, "v_rated": v_rated,
        "aep_loss_lin_pct": 100 * (1 - aeps["Doğrusal veter + burulma"] / aeps["Schmitz optimum"]),
        "cp_loss_lin_pct": 100 * (1 - peak["Doğrusal veter + burulma"]["Cp"] / peak["Schmitz optimum"]["Cp"]),
        "cp_loss_flat_pct": 100 * (1 - peak["Sabit veter, burulmasız"]["Cp"] / peak["Schmitz optimum"]["Cp"]),
        "planform_area_ratio_lin": m_lin / m_opt,
        "capacity_factor": {n: a / (P_RATED * 8.76) for n, a in aeps.items()},
        "radial_design": rad, "power_curve": pcs,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
