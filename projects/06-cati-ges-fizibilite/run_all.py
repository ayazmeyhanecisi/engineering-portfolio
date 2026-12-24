"""Çatı GES fizibilitesi: açı taraması → boyutlandırma (NPV) → finansal göstergeler → duyarlılık + Monte Carlo → results.json."""
from __future__ import annotations
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import solar  # noqa: E402
import finance as fin  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
SITE, E = solar.Site(), fin.Econ()
ROOF_LIMIT_KWP = 50.0       # çatı alanı sınırı (varsayım: ~250 m² kullanılabilir alan)
ANNUAL_LOAD = 60000.0       # kWh/yıl, sentetik işletme yükü
AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def evaluate(size, prof, load, e, yld):
    cf = fin.cashflows(size, yld, prof, load, e)
    used, export = fin.self_consumption(prof * size, load)
    return {"size_kWp": size, "npv": fin.npv(cf, e.discount), "irr": fin.irr(cf), "payback": fin.payback(cf),
            "dpayback": fin.payback(cf, e.discount), "lcoe": fin.lcoe(size, yld, e), "capex": size * e.capex_per_kWp,
            "self_consumption_pct": 100 * used / (prof.sum() * size), "self_sufficiency_pct": 100 * used / load.sum(),
            "export_kWh": export, "cf": cf}


def main():
    t0 = time.time()
    # ---- 1. Eğim/azimut taraması
    tilts = np.arange(0, 61, 5); azs = np.arange(-90, 91, 15)
    Y = np.array([[solar.annual_yield(SITE, solar.PV(tilt=float(b), azimuth=float(a))) for a in azs] for b in tilts])
    i, j = np.unravel_index(np.argmax(Y), Y.shape)
    best_tilt, best_az = float(tilts[i]), float(azs[j])
    fine = [(b, solar.annual_yield(SITE, solar.PV(tilt=float(b)))) for b in np.arange(best_tilt - 5, best_tilt + 5.1, 1)]
    best_tilt = float(max(fine, key=lambda t: t[1])[0])
    PVc = solar.PV(tilt=best_tilt, azimuth=0.0)
    h = solar.hourly_year(SITE, PVc)
    yld = float(h["p_ac"].sum())
    flat_yld = float(Y[0, list(azs).index(0)])
    print("verim", best_tilt, yld, time.time() - t0)

    # ---- 2. Boyutlandırma
    load = fin.load_profile(ANNUAL_LOAD)
    prof = h["p_ac"]
    sizes = np.arange(5, ROOF_LIMIT_KWP + 0.1, 2.5)
    sweep = [evaluate(float(s), prof, load, E, yld) for s in sizes]
    best = max(sweep, key=lambda r: r["npv"])
    # Senaryo: fazla üretim karşılıksız (satış fiyatı 0) → optimum boyut öz tüketimle sınırlanır
    E0 = replace(E, price_sell=0.0)
    sweep0 = [evaluate(float(s), prof, load, E0, yld) for s in sizes]
    best0 = max(sweep0, key=lambda r: r["npv"])
    print("boyut", best["size_kWp"], best["npv"], best["irr"], "| satışsız", best0["size_kWp"], best0["npv"])

    # ---- 3. Duyarlılık (tornado): her parametre ±%20
    base_npv = best["npv"]; tor = []
    for name, field, lab in [("capex_per_kWp", "capex", "Yatırım maliyeti"), ("price_buy", "buy", "Alış fiyatı"),
                             ("price_sell", "sell", "Satış fiyatı"), ("discount", "disc", "İskonto oranı"),
                             ("escalation", "esc", "Fiyat artışı"), ("om_frac", "om", "İşletme-bakım")]:
        lo = evaluate(best["size_kWp"], prof, load, replace(E, **{name: getattr(E, name) * 0.8}), yld)["npv"]
        hi = evaluate(best["size_kWp"], prof, load, replace(E, **{name: getattr(E, name) * 1.2}), yld)["npv"]
        tor.append({"param": lab, "npv_lo": lo, "npv_hi": hi})
    # ışınım ±%10 (K_T ölçeği)
    for f, key in ((0.9, "lo"), (1.1, "hi")):
        s2 = replace(SITE, KT=tuple(k * f for k in SITE.KT))
        p2 = solar.hourly_year(s2, PVc)["p_ac"]
        tor_val = evaluate(best["size_kWp"], p2, load, E, float(p2.sum()))["npv"]
        if key == "lo":
            irr_lo = tor_val
        else:
            irr_hi = tor_val
    tor.append({"param": "Güneş ışınımı (±%10)", "npv_lo": irr_lo, "npv_hi": irr_hi})
    tor.sort(key=lambda r: abs(r["npv_hi"] - r["npv_lo"]))

    # ---- 4. Monte Carlo
    rng = np.random.default_rng(42); mc = []
    for _ in range(1000):
        e = replace(E, capex_per_kWp=rng.uniform(550, 800), price_buy=rng.uniform(0.10, 0.18), price_sell=rng.uniform(0.04, 0.09),
                    escalation=rng.uniform(0.0, 0.05), discount=rng.uniform(0.06, 0.12))
        k = rng.normal(1.0, 0.05)
        r = evaluate(best["size_kWp"], prof * k, load, e, yld * k)
        mc.append({"npv": r["npv"], "payback": r["payback"], "irr": r["irr"]})
    npvs = np.array([m["npv"] for m in mc]); pbs = np.array([m["payback"] for m in mc])
    mc_sum = {"n": len(mc), "p_npv_pos_pct": 100 * float((npvs > 0).mean()), "npv_p5": float(np.percentile(npvs, 5)),
              "npv_p50": float(np.median(npvs)), "npv_p95": float(np.percentile(npvs, 95)),
              "payback_p5": float(np.nanpercentile(pbs, 5)), "payback_p50": float(np.nanmedian(pbs)), "payback_p95": float(np.nanpercentile(pbs, 95))}
    print("MC", mc_sum, time.time() - t0)

    # ---- 5. Grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    cs = ax.contourf(azs, tilts, Y, levels=14, cmap=pk.SEQ)
    cb = fig.colorbar(cs, ax=ax); cb.set_label("Özgül verim [kWh/kWp·yıl]", color=pk.INK2)
    ax.plot(0, best_tilt, marker="*", ms=14, color=pk.S4, mec=pk.INK)
    ax.set_xlabel("Azimut [°] (0 = güney, + batı)"); ax.set_ylabel("Eğim [°]"); ax.grid(False)
    ax.set_title("Panel yönü ve eğimine göre yıllık üretim")
    figs["orient"] = pk.save(fig, FIG / "01_egim_azimut.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    mpv = [prof[h["month"] == m].sum() * best["size_kWp"] / 1e3 for m in range(12)]
    ml = []; idx = np.repeat(np.arange(12), [d * 24 for d in solar.DAYS_IN_MONTH])
    ml = [load[idx == m].sum() / 1e3 for m in range(12)]
    xi = np.arange(12)
    ax.bar(xi - 0.2, mpv, 0.38, color=pk.S4, label=f"PV üretimi ({best['size_kWp']:g} kWp)")
    ax.bar(xi + 0.2, ml, 0.38, color=pk.S1, label="Tüketim (sentetik)")
    ax.set_xticks(xi, AY); ax.set_ylabel("Enerji [MWh]"); ax.legend(fontsize=8, ncol=2, loc="upper left"); ax.grid(axis="x", visible=False)
    ax.set_title("Aylık üretim ve tüketim")
    figs["monthly"] = pk.save(fig, FIG / "02_aylik.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    wk = slice(24 * 168, 24 * 175)  # haziran haftası; gün 168 → 168 % 7 = 0 = pazartesi (yük profiliyle aynı takvim)
    tt = np.arange(24 * 7) / 24
    ax.fill_between(tt, prof[wk] * best["size_kWp"], color=pk.S4, alpha=0.5, lw=0, label="PV üretimi")
    ax.plot(tt, load[wk], color=pk.S1, lw=1.4, label="Tüketim")
    ax.set_xlabel("Gün (haziran haftası, Pzt–Paz)"); ax.set_ylabel("Güç [kW]"); ax.legend(fontsize=8)
    ax.set_title("Saatlik denge: hafta sonu üretimi şebekeye gidiyor")
    figs["week"] = pk.save(fig, FIG / "03_haftalik.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    ax.plot([r["size_kWp"] for r in sweep], [r["npv"] / 1e3 for r in sweep], color=pk.S1, marker="o", ms=4,
            label=f"Fazla üretim satılıyor (${E.price_sell}/kWh)")
    ax.plot([r["size_kWp"] for r in sweep0], [r["npv"] / 1e3 for r in sweep0], color=pk.S2, marker="o", ms=4, label="Fazla üretim karşılıksız")
    for b, c in ((best, pk.S1), (best0, pk.S2)):
        ax.plot(b["size_kWp"], b["npv"] / 1e3, marker="*", ms=15, color=pk.S4, mec=pk.INK, ls="none")
    ax.axvline(ROOF_LIMIT_KWP, color=pk.INK2, ls=":", lw=1)
    ax.set_xlabel("Sistem gücü [kWp] (noktalı: çatı sınırı)"); ax.set_ylabel("NPV [bin $]"); ax.legend(fontsize=8, loc="upper left")
    ax.set_title("Boyutlandırma: en iyi boyutu satış tarifesi belirliyor (★ optimum)")
    figs["size"] = pk.save(fig, FIG / "04_boyutlandirma.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    for k, r in enumerate(tor):
        lo, hi = (r["npv_lo"] - base_npv) / 1e3, (r["npv_hi"] - base_npv) / 1e3
        ax.barh(k, lo, color=pk.S2, height=0.55); ax.barh(k, hi, color=pk.S1, height=0.55)
    ax.set_yticks(range(len(tor)), [r["param"] for r in tor]); ax.axvline(0, color=pk.INK, lw=1)
    ax.set_xlabel("NPV değişimi [bin $]"); ax.grid(axis="y", visible=False)
    ax.set_title("Duyarlılık: parametre −%20 (turuncu) / +%20 (mavi)")
    figs["tornado"] = pk.save(fig, FIG / "05_duyarlilik.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
    axs[0].hist(npvs / 1e3, bins=40, color=pk.S1); axs[0].axvline(0, color=pk.INK, ls="--", lw=1)
    axs[0].set_xlabel("NPV [bin $]"); axs[0].set_ylabel("Senaryo"); axs[0].set_title("Monte Carlo (1000 senaryo)")
    axs[1].hist(pbs[np.isfinite(pbs)], bins=40, color=pk.S3); axs[1].set_xlabel("Basit geri ödeme [yıl]"); axs[1].set_title("Geri ödeme dağılımı")
    figs["mc"] = pk.save(fig, FIG / "06_monte_carlo.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    cum = np.cumsum(best["cf"]) / 1e3
    disc = np.cumsum([c / (1 + E.discount) ** t for t, c in enumerate(best["cf"])]) / 1e3
    ax.plot(range(len(cum)), cum, color=pk.S1, marker="o", ms=3, label="Kümülatif nakit akışı")
    ax.plot(range(len(disc)), disc, color=pk.S2, marker="o", ms=3, label=f"İskontolu (%{E.discount*100:.0f})")
    ax.axhline(0, color=pk.INK, lw=1); ax.set_xlabel("Yıl"); ax.set_ylabel("bin $"); ax.legend(fontsize=8)
    ax.set_title("Kümülatif nakit akışı ve geri ödeme")
    figs["cash"] = pk.save(fig, FIG / "07_nakit_akisi.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "site": asdict(SITE), "pv": asdict(PVc), "econ": asdict(E),
        "roof_limit_kWp": ROOF_LIMIT_KWP, "annual_load_kWh": ANNUAL_LOAD,
        "orientation": {"best_tilt": best_tilt, "yield_best": yld, "yield_flat": flat_yld,
                        "gain_vs_flat_pct": 100 * (yld / flat_yld - 1),
                        "yield_east_west_90_pct": 100 * float(Y[i, 0] / Y[i, list(azs).index(0)])},
        "hourly": {"GHI_kWh_m2": float(h["G_h"].sum() / 1e3), "POA_kWh_m2": float(h["G_t"].sum() / 1e3),
                   "Tc_max": float(h["T_c"].max()), "PR": float(yld / (h["G_t"].sum() / 1e3))},
        "sizing": [{k: v for k, v in r.items() if k != "cf"} for r in sweep],
        "best": {k: v for k, v in best.items() if k != "cf"}, "cashflow": best["cf"],
        "no_export": {k: v for k, v in best0.items() if k != "cf"},
        "no_export_at_roof": {k: v for k, v in sweep0[-1].items() if k != "cf"},
        "tornado": tor, "monte_carlo": mc_sum,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
