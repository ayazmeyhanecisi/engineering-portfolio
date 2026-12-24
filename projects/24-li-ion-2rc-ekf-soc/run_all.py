"""Li-iyon 2RC: HPPC ile parametre tanılama (gürültülü ölçüm) → SoC kestirimi karşılaştırması (Coulomb · OCV · EKF) → dayanıklılık."""
from __future__ import annotations
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import cell as cl  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
TRUE = cl.Cell()
SIG_V, SIG_I, BIAS_I = 5e-3, 0.02, 0.03          # gerilim gürültüsü 5 mV, akım gürültüsü 20 mA, akım ofseti +30 mA (%1 · 3 A)
SOC_TRUE0, SOC_GUESS0 = 0.90, 0.60
LEVELS = (0.95, 0.85, 0.75, 0.65, 0.55, 0.45, 0.35, 0.25, 0.15, 0.08)


def metrics(est, soc, t_skip=600):
    e = est - soc
    conv = np.where(np.abs(e) > 0.02)[0]
    t_conv = int(conv[-1] + 1) if conv.size and conv[-1] < len(e) - 1 else (len(e) if conv.size else 0)
    return {"rmse_pct": float(100 * np.sqrt(np.mean(e[t_skip:] ** 2))), "max_pct": float(100 * np.abs(e[t_skip:]).max()),
            "final_pct": float(100 * abs(e[-1])), "t_conv_s": t_conv}


def main():
    t0 = time.time()
    rng = np.random.default_rng(42)
    # ---- 1) HPPC + tanılama (gürültülü gerilim; laboratuvar cihazı: 1 mV)
    i_h, segs = cl.hppc(TRUE, soc_levels=LEVELS)
    V_h, soc_h, *_ = cl.simulate(TRUE, i_h)
    V_hm = V_h + rng.normal(0, 1e-3, len(V_h))
    ident = cl.identify_hppc(TRUE, V_hm, i_h, segs)
    ocv_pts = [(lvl, float(np.mean(V_hm[s0 - 60:s0]))) for (s0, s1, s2, lvl) in segs]           # darbe öncesi 3600 s dinlenme sonu ≈ OCV
    ocv_pts.append((1.0 - 1e-3, float(TRUE.ocv(0.999))))
    K_fit = cl.fit_ocv([p[0] for p in ocv_pts], [p[1] for p in ocv_pts])
    med = {k: float(np.median([p[k] for p in ident])) for k in ("R0", "R1", "tau1", "R2", "tau2")}
    ID = replace(TRUE, K=K_fit, **med)
    sg = np.linspace(0.05, 0.95, 181)
    ocv_err_mV = float(1e3 * np.abs(ID.ocv(sg) - TRUE.ocv(sg)).max())
    par_err = {k: float(100 * (med[k] / getattr(TRUE, k) - 1)) for k in med}
    print("ident", med, par_err, ocv_err_mV, round(time.time() - t0, 1))

    # ---- 2) sürüş çevrimi, sensör hataları
    i = cl.drive_cycle(6500, seed=7)
    V, soc, *_ = cl.simulate(TRUE, i, soc0=SOC_TRUE0)
    Vm = V + rng.normal(0, SIG_V, len(V))
    im = i + BIAS_I + rng.normal(0, SIG_I, len(i))
    est = {
        "cc_wrong": cl.coulomb(im, 1.0, SOC_GUESS0, TRUE.Q),
        "cc_right": cl.coulomb(im, 1.0, SOC_TRUE0, TRUE.Q),
        "ocv": cl.ocv_inverse(ID, Vm, im),
    }
    est["ekf_true"], sd_true = cl.run_ekf(TRUE, im, Vm, soc0=SOC_GUESS0, r=SIG_V**2)
    est["ekf_id"], sd_id = cl.run_ekf(ID, im, Vm, soc0=SOC_GUESS0, r=SIG_V**2)
    M = {k: metrics(v, soc) for k, v in est.items()}
    print("est", {k: {a: round(b, 2) for a, b in m.items()} for k, m in M.items()}, round(time.time() - t0, 1))
    NAMES = {"cc_wrong": "Coulomb sayma (başlangıç %60)", "cc_right": "Coulomb sayma (başlangıç doğru)", "ocv": "OCV tablosu (R0 düzeltmeli)",
             "ekf_true": "EKF (gerçek parametreler)", "ekf_id": "EKF (HPPC'den tanılanan)"}

    # ---- 3) dayanıklılık: tanılanan model + farklı bozucular (EKF ↔ doğru başlangıçlı Coulomb)
    cases = {"Temel": {}, "Kapasite −%10 (yaşlanma)": {"Q": 0.9 * TRUE.Q}, "R0 +%50 (soğuk/yaşlanma)": {"R0": 1.5 * TRUE.R0},
             "Akım ofseti 100 mA": {"bias": 0.10}, "Gerilim gürültüsü 15 mV": {"sv": 15e-3}}
    robust = {}
    for name, mod in cases.items():
        cell_t = replace(TRUE, **{k: v for k, v in mod.items() if k in ("Q", "R0")})
        Vt, st, *_ = cl.simulate(cell_t, i, soc0=SOC_TRUE0)
        r2 = np.random.default_rng(7)
        sv = mod.get("sv", SIG_V); b = mod.get("bias", BIAS_I)
        Vtm = Vt + r2.normal(0, sv, len(Vt)); itm = i + b + r2.normal(0, SIG_I, len(i))
        e_ekf, _ = cl.run_ekf(ID, itm, Vtm, soc0=SOC_GUESS0, r=sv**2)
        e_cc = cl.coulomb(itm, 1.0, SOC_TRUE0, TRUE.Q)
        robust[name] = {"ekf": metrics(e_ekf, st), "cc": metrics(e_cc, st)}
    print("robust", {k: (round(v["ekf"]["rmse_pct"], 2), round(v["cc"]["rmse_pct"], 2)) for k, v in robust.items()}, round(time.time() - t0, 1))

    # ---- grafikler
    figs = {}
    s0, s1, s2, lvl = segs[4]
    a, b_ = s0 - 120, s1 + 1200
    fig, axs = plt.subplots(1, 2, figsize=(7.6, 2.9))
    tt = np.arange(b_ - a) - 120
    axs[0].plot(tt, V_hm[a:b_], color=pk.INK2, lw=0.6, label="Ölçüm (1 mV gürültü)")
    Vm_id, *_ = cl.simulate(ID, i_h[:b_])
    axs[0].plot(tt, Vm_id[a:b_] + (V_hm[a - 1] - Vm_id[a - 1]), color=pk.S1, lw=1.2, label="Tanılanan 2RC model")
    axs[0].set_xlabel("Darbe başından itibaren süre [s]"); axs[0].set_ylabel("Gerilim [V]"); axs[0].legend(fontsize=7)
    axs[0].set_title(f"HPPC darbesi (SoC %{lvl*100:.0f}, 1C, 60 s)", fontsize=9)
    sg2 = np.linspace(0.02, 0.99, 300)
    axs[1].plot(100 * sg2, TRUE.ocv(sg2), color=pk.INK, lw=1, label="Gerçek OCV")
    axs[1].plot(100 * sg2, ID.ocv(sg2), color=pk.S1, ls="--", lw=1.2, label="Uydurulan OCV")
    axs[1].plot([100 * p[0] for p in ocv_pts], [p[1] for p in ocv_pts], "o", color=pk.S2, ms=4, label="HPPC dinlenme noktaları")
    axs[1].set_xlabel("SoC [%]"); axs[1].set_ylabel("OCV [V]"); axs[1].legend(fontsize=7)
    figs["hppc"] = pk.save(fig, FIG / "01_hppc_tanilama.png")

    tm = np.arange(len(soc)) / 60
    fig, axs = plt.subplots(3, 1, figsize=(6.6, 5.6), sharex=True, gridspec_kw={"height_ratios": [1, 1.6, 1.3]})
    axs[0].plot(tm, i, color=pk.INK2, lw=0.4); axs[0].set_ylabel("Akım [A]\n(+ deşarj)")
    axs[1].plot(tm, 100 * soc, color=pk.INK, lw=1.6, label="Gerçek SoC")
    for k, col in (("cc_wrong", pk.S2), ("ocv", pk.INK2), ("ekf_id", pk.S1)):
        axs[1].plot(tm, 100 * est[k], color=col, lw=0.9 if k != "ocv" else 0.3, alpha=1 if k != "ocv" else 0.6, label=NAMES[k])
    axs[1].set_ylabel("SoC [%]"); axs[1].legend(fontsize=7, loc="upper right")
    e = 100 * (est["ekf_id"] - soc)
    axs[2].fill_between(tm, -300 * sd_id, 300 * sd_id, color=pk.S1, alpha=0.18, lw=0, label="EKF ±3σ")
    axs[2].plot(tm, e, color=pk.S1, lw=0.9, label="EKF hatası")
    axs[2].plot(tm, 100 * (est["cc_right"] - soc), color=pk.S4, lw=0.9, label="Coulomb (doğru başlangıç) hatası")
    axs[2].set_ylim(-6, 6); axs[2].set_ylabel("Hata [SoC %]"); axs[2].set_xlabel("Zaman [dk]"); axs[2].legend(fontsize=7, loc="lower right")
    figs["soc"] = pk.save(fig, FIG / "02_soc_kestirimi.png")

    fig, ax = plt.subplots(figsize=(6.2, 2.8))
    names = list(cases); y = np.arange(len(names))
    ax.barh(y - 0.18, [robust[n]["cc"]["rmse_pct"] for n in names], height=0.34, color=pk.S4, label="Coulomb (doğru başlangıç)")
    ax.barh(y + 0.18, [robust[n]["ekf"]["rmse_pct"] for n in names], height=0.34, color=pk.S1, label="EKF (tanılanan model, %60 başlangıç)")
    for yy, n in zip(y, names):
        ax.text(robust[n]["cc"]["rmse_pct"] + 0.05, yy - 0.18, f"{robust[n]['cc']['rmse_pct']:.2f}".replace(".", ","), va="center", fontsize=7)
        ax.text(robust[n]["ekf"]["rmse_pct"] + 0.05, yy + 0.18, f"{robust[n]['ekf']['rmse_pct']:.2f}".replace(".", ","), va="center", fontsize=7)
    ax.set_yticks(y); ax.set_yticklabels(names, fontsize=8); ax.invert_yaxis(); ax.set_xlabel("SoC RMSE [%] (ilk 10 dk hariç)")
    ax.legend(fontsize=7, loc="lower right")
    figs["robust"] = pk.save(fig, FIG / "03_dayaniklilik.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "true": {k: getattr(TRUE, k) for k in ("Q", "R0", "R1", "tau1", "R2", "tau2")},
        "identified": med, "param_err_pct": par_err, "ocv_fit_max_err_mV": ocv_err_mV, "hppc_levels": list(LEVELS),
        "sig_v": SIG_V, "sig_i": SIG_I, "bias_i": BIAS_I, "soc_true0": SOC_TRUE0, "soc_guess0": SOC_GUESS0,
        "cycle_s": len(i), "cycle_soc_end": float(soc[-1]), "cycle_I_mean": float(i.mean()), "cycle_I_max": float(i.max()), "cycle_I_min": float(i.min()),
        "names": NAMES, "metrics": M, "robust": robust,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
