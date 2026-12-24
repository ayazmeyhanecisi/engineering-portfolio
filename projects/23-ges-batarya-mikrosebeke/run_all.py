"""GES + batarya: strateji karşılaştırması (yok / kural / LP-MPC / LP-mükemmel), batarya boyutu taraması, ekonomik analiz."""
from __future__ import annotations
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import microgrid as mg  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
KWP = 30.0
B0 = mg.Battery(E=30.0, P=15.0)
CAPEX_KWH = 350.0          # $/kWh kurulu (temsilî)
YEARS, RATE = 10, 0.08
SIZES = [10, 20, 30, 45, 60, 90]
NAMES = {"none": "Batarya yok", "rule": "Kural tabanlı (öz tüketim)", "mpc": "LP – MPC (tahminli)", "lp": "LP – mükemmel tahmin"}


def grid_charge(r, pv, load):
    surplus = np.clip(pv - load, 0, None)
    return float(np.sum(np.clip(r["ch"] - surplus, 0, None)))


def main():
    t0 = time.time()
    pv, load = mg.synth_year(kwp=KWP)
    tf = mg.Tariff()
    R = {"none": mg.run_none(pv, load, tf), "rule": mg.run_rule(pv, load, tf, B0), "lp": mg.run_lp_perfect(pv, load, tf, B0)}
    print("base", {k: round(v["cost"]) for k, v in R.items()}, round(time.time() - t0))
    R["mpc"] = mg.run_lp_mpc(pv, load, tf, B0)
    print("mpc", round(R["mpc"]["cost"]), round(time.time() - t0))
    c0 = R["none"]["cost"]
    strat = {k: {"cost": r["cost"], "saving": c0 - r["cost"], "E_imp": r["E_imp"], "E_exp": r["E_exp"], "E_dis": r["E_dis"],
                 "cycles": r["E_dis"] / (B0.E * (1 - B0.soc_min)) if k != "none" else 0.0,
                 "grid_charge_kWh": grid_charge(r, pv, load) if k != "none" else 0.0,
                 "self_consumption_pct": 100 * (1 - r["E_exp"] / pv.sum()), "peak_imp": r["peak_imp"]} for k, r in R.items()}
    mpc_capture = (strat["mpc"]["saving"]) / strat["lp"]["saving"]

    # boyut taraması (P = E/2)
    sweep = {"rule": [], "lp": []}
    for E in SIZES:
        b = replace(B0, E=float(E), P=E / 2)
        sweep["rule"].append(c0 - mg.run_rule(pv, load, tf, b)["cost"])
        sweep["lp"].append(c0 - mg.run_lp_perfect(pv, load, tf, b)["cost"])
    print("sweep", sweep, round(time.time() - t0))
    ann = (1 - (1 + RATE) ** -YEARS) / RATE
    npv = {k: [s * ann - CAPEX_KWH * E for s, E in zip(v, SIZES)] for k, v in sweep.items()}
    be_price = {k: [s * ann / E for s, E in zip(v, SIZES)] for k, v in sweep.items()}          # NPV = 0 olan batarya fiyatı
    payback = {k: [CAPEX_KWH * E / s if s > 0 else None for s, E in zip(v, SIZES)] for k, v in sweep.items()}
    i30 = SIZES.index(30)
    mpc_be = strat["mpc"]["saving"] * ann / B0.E

    # ---- grafikler
    figs = {}
    d0 = 24 * 182                                                  # gün 182: pazartesi (gün 0 = pazartesi), temmuz başı
    s = slice(d0, d0 + 72); hh = np.arange(72)
    fig, axs = plt.subplots(3, 1, figsize=(6.6, 5.4), sharex=True)
    axs[0].plot(hh, pv[s], color=pk.S4, label="GES"); axs[0].plot(hh, load[s], color=pk.INK, label="Yük")
    axs[0].set_ylabel("Güç [kW]"); axs[0].legend(fontsize=7.5, ncol=2, loc="upper right")
    for k, col in (("rule", pk.S2), ("lp", pk.S1)):
        axs[1].plot(hh, R[k]["imp"][s] - R[k]["exp"][s], color=col, label=NAMES[k])
        axs[2].plot(hh, 100 * R[k]["soc"][s] / B0.E, color=col)
    axs[1].axhline(0, color=pk.INK2, lw=0.6); axs[1].set_ylabel("Şebeke [kW]\n(+ alış / − satış)"); axs[1].legend(fontsize=7.5)
    axs[2].set_ylabel("Batarya SoC [%]"); axs[2].set_xlabel("Saat (3 iş günü, temmuz)"); axs[2].set_ylim(0, 105)
    pr = tf.import_price(np.arange(d0, d0 + 72))
    for a_ in axs:
        for h in hh[pr == tf.peak]:
            a_.axvspan(h, h + 1, color=pk.CRIT, alpha=0.06, lw=0)
    axs[0].set_title("Puant saatleri (17–22) gölgeli; 30 kWh / 15 kW batarya", fontsize=9)
    figs["dispatch"] = pk.save(fig, FIG / "01_gunluk_dagitim.png")

    fig, ax = plt.subplots(figsize=(6.0, 2.6))
    ks = ["none", "rule", "mpc", "lp"]
    vals = [strat[k]["cost"] for k in ks]
    ax.barh(range(4), vals, color=[pk.INK2, pk.S2, pk.S3, pk.S1], height=0.6)
    for i, (k, v) in enumerate(zip(ks, vals)):
        ax.text(v + 60, i, f"{v:,.0f} $".replace(",", ".") + ("" if k == "none" else f"  (−{strat[k]['saving']:,.0f} $)".replace(",", ".")), va="center", fontsize=8)
    ax.set_yticks(range(4)); ax.set_yticklabels([NAMES[k] for k in ks], fontsize=8); ax.invert_yaxis()
    ax.set_xlabel("Yıllık elektrik maliyeti [$]"); ax.set_xlim(0, max(vals) * 1.35)
    figs["costs"] = pk.save(fig, FIG / "02_yillik_maliyet.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    for k, col in (("rule", pk.S2), ("lp", pk.S1)):
        axs[0].plot(SIZES, sweep[k], "o-", color=col, label=NAMES[k])
        axs[1].plot(SIZES, be_price[k], "o-", color=col, label=NAMES[k])
    axs[0].plot([30], [strat["mpc"]["saving"]], "D", color=pk.S3, label=NAMES["mpc"])
    axs[1].plot([30], [mpc_be], "D", color=pk.S3)
    axs[0].set_xlabel("Batarya kapasitesi [kWh] (P = E/2)"); axs[0].set_ylabel("Yıllık tasarruf [$]"); axs[0].legend(fontsize=7)
    axs[1].axhline(CAPEX_KWH, color=pk.CRIT, ls="--", lw=0.9); axs[1].text(SIZES[-1], CAPEX_KWH * 1.03, f"varsayılan fiyat {CAPEX_KWH:.0f} $/kWh", fontsize=7, color=pk.CRIT, ha="right")
    axs[1].set_xlabel("Batarya kapasitesi [kWh]"); axs[1].set_ylabel("Başa baş fiyat [$/kWh]")
    axs[1].set_title(f"NPV = 0 fiyatı ({YEARS} yıl, %{RATE*100:.0f})", fontsize=9)
    figs["sizing"] = pk.save(fig, FIG / "03_boyut_ekonomi.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "kwp": KWP, "pv_MWh": float(pv.sum() / 1e3), "yield_kWh_kWp": float(pv.sum() / KWP),
        "load_MWh": float(load.sum() / 1e3), "load_peak": float(load.max()), "tariff": tf.__dict__, "battery": B0.__dict__,
        "capex_kwh": CAPEX_KWH, "years": YEARS, "rate": RATE, "names": NAMES, "strategies": strat, "mpc_capture": mpc_capture,
        "sizes": SIZES, "sweep_saving": sweep, "npv": npv, "breakeven_price": be_price, "payback": payback, "mpc_breakeven_price": mpc_be,
        "i30": i30, "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
