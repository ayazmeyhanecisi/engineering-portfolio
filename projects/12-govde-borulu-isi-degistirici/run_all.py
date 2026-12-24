"""Gövde-borulu ısı değiştirici: geometri taraması (boru çapı, boy, geçiş, perde aralığı, boru sayısı) → toplam yıllık maliyet optimumu."""
from __future__ import annotations
import itertools
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import shx  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
DUTY, ECON = shx.Duty(), shx.Econ()
DO = (0.01905, 0.0254); LS = (2.44, 3.66, 4.88, 6.10); PASSES = (1, 2, 4); BR = (0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0)
LIM = {"v_min": 0.8, "v_max": 2.5, "dp_t": 70e3, "dp_s": 70e3, "LD_min": 4.0, "LD_max": 15.0}


def ok(d):
    return (d["Q_ratio"] >= 1.0 and LIM["v_min"] <= d["v_t"] <= LIM["v_max"] and d["dp_t"] <= LIM["dp_t"] and d["dp_s"] <= LIM["dp_s"]
            and LIM["LD_min"] <= d["L"] / d["Ds"] <= LIM["LD_max"])


def main():
    t0 = time.time()
    rows = []
    for do, L, npass, br in itertools.product(DO, LS, PASSES, BR):
        for Nt in range(20, 1600, 2):
            d = shx.design(DUTY, do, L, npass, br, Nt)
            if d["Q_ratio"] < 1.0:
                continue
            if d["Q_ratio"] > 1.6:
                break
            if ok(d):
                d.update(shx.costs(d, DUTY, ECON)); rows.append(d)
    print("tarama", len(rows), time.time() - t0)
    best = min(rows, key=lambda d: d["total_annual"])
    min_area = min(rows, key=lambda d: d["A"])
    # baz: tipik ilk tasarım (19,05 mm, 4,88 m, 2 geçiş, B = 0,5 Ds), görevi karşılayan en az boru
    base = None
    for Nt in range(20, 1600, 2):
        d = shx.design(DUTY, 0.01905, 4.88, 2, 0.5, Nt)
        if d["Q_ratio"] >= 1.0:
            base = d; break
    base.update(shx.costs(base, DUTY, ECON)); base_ok = ok(base)
    print("best", {k: round(v, 3) for k, v in best.items()}, "\nbase", {k: round(v, 3) for k, v in base.items()}, base_ok)

    # Bağımsız kontrol: optimum için LMTD-F yöntemiyle ısıl yük
    Ch = DUTY.m_h * shx.KEROSENE["cp"]; Cc = DUTY.m_c * shx.WATER["cp"]
    Q = best["Q"]; Tho = DUTY.Th_in - Q / Ch; Tco = DUTY.Tc_in + Q / Cc
    dT1, dT2 = DUTY.Th_in - Tco, Tho - DUTY.Tc_in
    lmtd = (dT1 - dT2) / np.log(dT1 / dT2)
    F = shx.lmtd_F_1_2(DUTY.Th_in, Tho, DUTY.Tc_in, Tco) if best["n_pass"] > 1 else 1.0
    Q_lmtd = best["Uo"] * best["A"] * F * lmtd

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    cols = {1: pk.S2, 2: pk.S1, 4: pk.S3}
    for npass in PASSES:
        sub = [d for d in rows if d["n_pass"] == npass]
        if not sub:
            continue
        ax.scatter([d["A"] for d in sub], [d["total_annual"] / 1e3 for d in sub], s=7, color=cols[npass], alpha=0.6, label=f"{npass} boru geçişi")
    ax.plot(best["A"], best["total_annual"] / 1e3, "*", color=pk.S4, mec=pk.INK, ms=16, label="Optimum")
    ax.plot(min_area["A"], min_area["total_annual"] / 1e3, "D", color="white", mec=pk.INK, ms=8, label="En küçük alan (uygun)")
    ax.set_xlabel("Isı transfer alanı [m²]"); ax.set_ylabel("Toplam yıllık maliyet [bin $/yıl]")
    ax.set_title(f"{len(rows)} uygun tasarım: alan ↔ toplam maliyet"); ax.legend(fontsize=7.5)
    figs["cloud"] = pk.save(fig, FIG / "01_tasarim_bulutu.png")

    fig, ax = plt.subplots(figsize=(5.6, 3.0))
    lab = ["Yatırım\n(yıllıklandırılmış)", "Pompalama\n(yıllık)"]
    vb = [min_area["capital"] * ECON.crf / 1e3, min_area["op_annual"] / 1e3]; vo = [best["capital"] * ECON.crf / 1e3, best["op_annual"] / 1e3]
    x = np.arange(2)
    ax.bar(x - 0.19, vb, 0.36, color=pk.S2, label="En küçük alan"); ax.bar(x + 0.19, vo, 0.36, color=pk.S1, label="Optimum")
    ax.set_xticks(x, lab); ax.set_ylabel("bin $/yıl"); ax.legend(fontsize=8); ax.grid(axis="x", visible=False)
    ax.set_title("Maliyet bileşenleri")
    figs["cost"] = pk.save(fig, FIG / "02_maliyet.png")

    # perde aralığı etkisi (optimumun diğer parametreleriyle)
    brs = np.linspace(0.2, 1.0, 33); hs_, dps, tot = [], [], []
    for br in brs:
        d = shx.design(DUTY, best["do"], best["L"], best["n_pass"], float(br), best["Nt"]); d.update(shx.costs(d, DUTY, ECON))
        hs_.append(d["h_s"]); dps.append(d["dp_s"] / 1e3); tot.append(d["Q_ratio"])
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    axs[0].plot(brs, hs_, color=pk.S1); axs[0].set_xlabel("Perde aralığı B / D_s"); axs[0].set_ylabel("h_gövde [W/m²K]")
    axs[0].axvline(best["B_ratio"], color=pk.INK2, ls=":", lw=1); axs[0].set_title("Gövde tarafı ısı taşınımı")
    axs[1].semilogy(brs, dps, color=pk.S3); axs[1].axhline(LIM["dp_s"] / 1e3, color=pk.CRIT, ls="--", lw=1)
    axs[1].axvline(best["B_ratio"], color=pk.INK2, ls=":", lw=1)
    axs[1].set_xlabel("Perde aralığı B / D_s"); axs[1].set_ylabel("Δp_gövde [kPa]"); axs[1].set_title("Gövde basınç kaybı")
    figs["baffle"] = pk.save(fig, FIG / "03_perde_araligi.png")

    # sıcaklık profili (1-2, ortalama) – optimum için ters akış eşdeğeri
    fig, ax = plt.subplots(figsize=(5.6, 2.8))
    xx = np.linspace(0, 1, 60)
    NTU, Cr = best["NTU"], min(Ch, Cc) / max(Ch, Cc)
    # ters akış eşdeğeri (görselleştirme): kerosen Cmin
    Th = DUTY.Th_in - (DUTY.Th_in - Tho) * (1 - np.exp(-NTU * (1 - Cr) * xx)) / (1 - np.exp(-NTU * (1 - Cr)))
    Tc = Tco - (Th[0] - Th) * Ch / Cc
    ax.plot(xx, Th, color=pk.S2, label="Kerosen (gövde)"); ax.plot(xx, Tc, color=pk.S1, label="Su (boru)")
    ax.set_xlabel("Boyutsuz konum (ters akış eşdeğeri)"); ax.set_ylabel("T [°C]"); ax.legend(fontsize=8)
    ax.set_title(f"Q = {Q/1e3:.0f} kW, NTU = {NTU:.2f}, ε = {best['eps']:.3f}".replace(".", ","))
    figs["temp"] = pk.save(fig, FIG / "04_sicaklik.png")

    keep = lambda d: {k: float(v) for k, v in d.items()}
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "duty": {"Q_kW": DUTY.Q / 1e3, "m_h": DUTY.m_h, "m_c": DUTY.m_c, "Th_in": DUTY.Th_in, "Th_out": DUTY.Th_out, "Tc_in": DUTY.Tc_in, "Tc_out": DUTY.Tc_out_max},
        "econ": {**ECON.__dict__, "crf": ECON.crf}, "limits": LIM,
        "grid": {"do_mm": [x * 1e3 for x in DO], "L_m": list(LS), "passes": list(PASSES), "B_ratio": list(BR)}, "n_feasible": len(rows), "n_feasible_by_pass": {str(p): sum(d["n_pass"] == p for d in rows) for p in PASSES},
        "base": keep(base), "base_feasible": bool(base_ok), "best": keep(best), "min_area": keep(min_area),
        "saving_annual_pct": 100 * (1 - best["total_annual"] / min_area["total_annual"]),
        "saving_annual_usd": min_area["total_annual"] - best["total_annual"],
        "pump_power_reduction_pct": 100 * (1 - best["pump_W"] / min_area["pump_W"]),
        "area_increase_pct": 100 * (best["A"] / min_area["A"] - 1),
        "base_violations": [k for k, bad in (("dp_s", base["dp_s"] > LIM["dp_s"]), ("dp_t", base["dp_t"] > LIM["dp_t"]),
                                             ("v_t", not LIM["v_min"] <= base["v_t"] <= LIM["v_max"]),
                                             ("L/D", not LIM["LD_min"] <= base["L"] / base["Ds"] <= LIM["LD_max"])) if bad],
        "lmtd_check": {"F": float(F), "Q_lmtd_kW": Q_lmtd / 1e3, "Q_eps_kW": Q / 1e3, "dev_pct": 100 * (Q_lmtd / Q - 1)},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
