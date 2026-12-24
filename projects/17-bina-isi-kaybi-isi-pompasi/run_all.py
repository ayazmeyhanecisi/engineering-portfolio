"""Bina ısı kaybı + ısı pompası boyutlandırma: mevcut ↔ yalıtımlı bina, dış hava kompanzasyonu ↔ sabit 55 °C, kapasite taraması (yıllık maliyet)."""
from __future__ import annotations
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import building as bd  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
T_SET = 20.0
PRICE_EL, PRICE_GAS, ETA_BOILER = 0.12, 0.045, 0.92        # $/kWh (temsilî)
CO2_EL, CO2_GAS = 0.44, 0.202                               # kg/kWh (temsilî)
CAPEX_FIX, CAPEX_KW = 2500.0, 550.0                         # $ ısı pompası (temsilî)
CRF = 0.06 / (1 - 1.06 ** -15)                              # %6, 15 yıl
MIN_MOD, CD = 0.30, 0.25                                    # en düşük modülasyon, çevrim kayıp katsayısı
SIZES = np.arange(3.0, 16.01, 0.25)                         # kW


def hp_year(Q, To, Q_nom_kW, mode, T_design):
    hp = bd.HeatPump(Q_nom_kW * 1e3)
    cap = hp.capacity(To)
    q_hp = np.minimum(Q, cap); backup = Q - q_hp
    cop = hp.cop(To, bd.supply_temp(To, mode, T_design))
    plr = np.divide(q_hp, cap * MIN_MOD, out=np.zeros_like(q_hp), where=cap > 0)
    plf = np.where(plr < 1, 1 - CD * (1 - plr), 1.0)                         # modülasyon altı: aç-kapa çevrim kaybı
    el_hp = np.divide(q_hp, cop * plf, out=np.zeros_like(q_hp), where=q_hp > 0)
    E_hp, E_bu, E_heat = el_hp.sum() / 1e3, backup.sum() / 1e3, Q.sum() / 1e3   # kWh
    E_el = E_hp + E_bu
    cost = CRF * (CAPEX_FIX + CAPEX_KW * Q_nom_kW) + PRICE_EL * E_el
    return {"Q_nom_kW": float(Q_nom_kW), "E_el": float(E_el), "E_backup": float(E_bu), "backup_share": float(E_bu / E_heat), "SCOP": float(E_heat / E_el),
            "SPF_hp": float((E_heat - E_bu) / E_hp) if E_hp > 0 else 0.0, "annual_cost": float(cost), "CO2_kg": float(E_el * CO2_EL),
            "cycling_hours": int(np.sum((plr > 0) & (plr < 1)))}


def analyse(b, To, I, T_design, label):
    Ti, Tm, Q, un = bd.simulate(b, To, I, T_SET)
    E_heat = Q.sum() / 1e3
    gains_mean = float(np.mean((b.q_int * b.A_floor + b.g_win * b.A_win * I)[Q > 0]))
    T_base = T_SET - gains_mean / b.UA
    E_hdd = b.UA * bd.heating_degree_hours(To, T_base) / 1e3
    Q_design = b.UA * (T_SET - T_design)
    sweeps = {m: [hp_year(Q, To, s, m, T_design) for s in SIZES] for m in ("kompanzasyonlu", "sabit")}
    best = {m: min(sw, key=lambda r: r["annual_cost"]) for m, sw in sweeps.items()}
    cov95 = {m: next(r for r in sw if r["backup_share"] <= 0.05) for m, sw in sweeps.items()}       # enerjinin ≥ %95'ini ısı pompası karşılar
    at_design = {m: hp_year(Q, To, Q_design / 1e3 / (1 + 0.025 * (T_design - 7)), m, T_design) for m in sweeps}   # tasarım sıcaklığında yükü tam karşılayan
    gas = {"E_fuel": E_heat / ETA_BOILER, "annual_cost": CRF * 3000 + PRICE_GAS * E_heat / ETA_BOILER, "CO2_kg": CO2_GAS * E_heat / ETA_BOILER}
    print(label, "UA", b.UA, "Qd", Q_design, "E", E_heat, "Ehdd", E_hdd, "best", best["kompanzasyonlu"]["Q_nom_kW"], best["kompanzasyonlu"]["annual_cost"])
    return {"label": label, "UA": b.UA, "breakdown": b.breakdown(), "Q_design_W": Q_design, "Q_peak_sim_W": float(Q.max()), "E_heat_kWh": E_heat,
            "E_heat_per_m2": E_heat / b.A_floor, "E_hdd_kWh": E_hdd, "T_base": T_base, "hdd_err_pct": 100 * (E_hdd / E_heat - 1),
            "heating_hours": int(np.sum(Q > 0)), "best": best, "cov95": cov95, "at_design": at_design, "gas": gas, "sweeps": sweeps,
            "_Q": Q, "_Ti": Ti, "_Tm": Tm}


def main():
    t0 = time.time()
    To, I = bd.synthetic_weather()
    T_design = float(np.percentile(To, 0.4))
    base = bd.Building()
    ins = replace(base, U_wall=0.40, U_roof=0.25, U_ground=0.50, U_win=1.40)
    res = {"Mevcut": analyse(base, To, I, T_design, "Mevcut"), "Yalıtımlı": analyse(ins, To, I, T_design, "Yalıtımlı")}
    B, N = res["Mevcut"], res["Yalıtımlı"]
    bk, nk = B["best"]["kompanzasyonlu"], N["best"]["kompanzasyonlu"]
    comp_gain = 100 * (1 - B["best"]["kompanzasyonlu"]["E_el"] / B["best"]["sabit"]["E_el"])
    print(time.time() - t0)

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    hh = np.arange(8760) / 24
    axs[0].plot(hh, To, color=pk.S1, lw=0.3)
    axs[0].axhline(T_design, color=pk.CRIT, ls="--", lw=1); axs[0].text(5, T_design - 3.5, f"Tasarım {T_design:.1f} °C (%0,4)".replace(".", ","), fontsize=7.5, color=pk.CRIT)
    axs[0].set_xlabel("Gün"); axs[0].set_ylabel("Dış sıcaklık [°C]"); axs[0].set_title("Sentetik iklim yılı")
    for key, col in (("Mevcut", pk.S2), ("Yalıtımlı", pk.S3)):
        qs = np.sort(res[key]["_Q"])[::-1] / 1e3
        axs[1].plot(np.arange(8760), qs, color=col, label=f"{key}: {res[key]['E_heat_kWh']/1e3:.1f} MWh/yıl".replace(".", ","))
    axs[1].axhline(bk["Q_nom_kW"], color=pk.S2, ls=":", lw=1); axs[1].axhline(nk["Q_nom_kW"], color=pk.S3, ls=":", lw=1)
    axs[1].set_xlim(0, 6000); axs[1].set_xlabel("Saat (sıralı)"); axs[1].set_ylabel("Isıtma yükü [kW]"); axs[1].legend(fontsize=7.5)
    axs[1].set_title("Yük süre eğrisi (noktalı: optimum IP, A7 anma)")
    figs["load"] = pk.save(fig, FIG / "01_iklim_yuk.png")

    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(6.0, 3.6), sharex=True, height_ratios=[1.4, 1])
    i0 = 24 * 14; sl = slice(i0, i0 + 24 * 7); d = np.arange(24 * 7) / 24
    ax.plot(d, To[sl], color=pk.INK2, lw=1, label="Dış hava")
    ax.plot(d, B["_Tm"][sl], color=pk.S4, label="Yapı kütlesi")
    ax.plot(d, B["_Ti"][sl], color=pk.S1, label="İç hava (ayar 20 °C)")
    ax.set_ylabel("Sıcaklık [°C]"); ax.legend(fontsize=7, ncol=3, loc="center", bbox_to_anchor=(0.5, 0.55))
    ax.set_title("RC modeli: bir kış haftası (mevcut bina)")
    ax2.fill_between(d, 0, B["_Q"][sl] / 1e3, color=pk.S2, alpha=0.35, lw=0); ax2.plot(d, B["_Q"][sl] / 1e3, color=pk.S2, lw=1)
    ax2.set_ylabel("Isıtma [kW]"); ax2.set_xlabel("Gün (Ocak, 1 hafta)")
    figs["week"] = pk.save(fig, FIG / "02_kis_haftasi.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    tt = np.linspace(-20, 15, 200); hp = bd.HeatPump(1000.0)
    for m, col in (("kompanzasyonlu", pk.S1), ("sabit", pk.S2)):
        axs[0].plot(tt, hp.cop(tt, bd.supply_temp(tt, m, T_design)), color=col, label="Dış hava kompanzasyonlu" if m == "kompanzasyonlu" else "Sabit 55 °C gidiş")
    axs[0].set_xlabel("Dış sıcaklık [°C]"); axs[0].set_ylabel("COP"); axs[0].legend(fontsize=7.5); axs[0].set_title("Isı pompası COP modeli")
    for key, col in (("Mevcut", pk.S2), ("Yalıtımlı", pk.S3)):
        sw = res[key]["sweeps"]["kompanzasyonlu"]
        axs[1].plot([r["Q_nom_kW"] for r in sw], [r["annual_cost"] for r in sw], color=col, label=key)
        bb = res[key]["best"]["kompanzasyonlu"]
        axs[1].plot(bb["Q_nom_kW"], bb["annual_cost"], "o", color=col, ms=7)
        ad = res[key]["at_design"]["kompanzasyonlu"]
        axs[1].plot(ad["Q_nom_kW"], ad["annual_cost"], "s", color=col, ms=6, mfc="white")
        cv = res[key]["cov95"]["kompanzasyonlu"]
        axs[1].plot(cv["Q_nom_kW"], cv["annual_cost"], "^", color=col, ms=7, mfc="white")
    axs[1].set_xlabel("Isı pompası anma gücü (A7/W35) [kW]"); axs[1].set_ylabel("Yıllık toplam maliyet [$]")
    axs[1].legend(fontsize=7.5); axs[1].set_title("● maliyet opt.  △ %95 kapsama  □ tam yük", fontsize=9)
    figs["sizing"] = pk.save(fig, FIG / "03_cop_boyutlandirma.png")

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.4, 2.9))
    labels, vals_cost, vals_co2 = [], [], []
    for key in ("Mevcut", "Yalıtımlı"):
        r = res[key]
        for name, d_ in (("Doğalgaz\nkazanı", r["gas"]), ("IP maliyet\nopt.", r["best"]["kompanzasyonlu"]), ("IP %95\nkapsama", r["cov95"]["kompanzasyonlu"])):
            labels.append(f"{key}\n{name}"); vals_cost.append(d_["annual_cost"]); vals_co2.append(d_["CO2_kg"] / 1e3)
    x = np.r_[0, 1, 2, 3.6, 4.6, 5.6]
    cols3 = [pk.INK2, pk.S1, pk.S3] * 2
    ax.bar(x, vals_cost, 0.8, color=cols3); ax2.bar(x, vals_co2, 0.8, color=cols3)
    for a_ in (ax, ax2):
        a_.set_xticks(x); a_.set_xticklabels([l.split("\n", 1)[1] for l in labels], fontsize=6.3)
        a_.text(1, -0.30, "Mevcut bina", transform=a_.get_xaxis_transform(), ha="center", fontsize=7.5, color=pk.INK)
        a_.text(4.6, -0.30, "Yalıtımlı bina", transform=a_.get_xaxis_transform(), ha="center", fontsize=7.5, color=pk.INK)
    ax.set_ylabel("Yıllık maliyet [$]"); ax2.set_ylabel("CO₂ [t/yıl]")
    ax.set_title("Yıllık maliyet (yatırım + enerji)"); ax2.set_title("CO₂ emisyonu")
    figs["compare"] = pk.save(fig, FIG / "04_karsilastirma.png")

    strip = lambda r: {k: v for k, v in r.items() if not k.startswith("_") and k != "sweeps"}
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "T_set": T_SET, "T_design": T_design, "To_mean": float(To.mean()), "To_min": float(To.min()),
        "prices": {"el": PRICE_EL, "gas": PRICE_GAS, "eta_boiler": ETA_BOILER, "co2_el": CO2_EL, "co2_gas": CO2_GAS, "capex_fix": CAPEX_FIX, "capex_kw": CAPEX_KW, "crf": CRF},
        "min_mod": MIN_MOD, "Cd": CD,
        "results": {k: strip(v) for k, v in res.items()},
        "sweeps": {k: v["sweeps"] for k, v in res.items()},
        "insulation_heat_saving_pct": 100 * (1 - N["E_heat_kWh"] / B["E_heat_kWh"]),
        "insulation_design_load_saving_pct": 100 * (1 - N["Q_design_W"] / B["Q_design_W"]),
        "compensation_el_saving_pct": comp_gain,
        "hp_vs_gas_co2_saving_pct": {k: 100 * (1 - res[k]["best"]["kompanzasyonlu"]["CO2_kg"] / res[k]["gas"]["CO2_kg"]) for k in res},
        "hp_vs_gas_cost_saving_pct": {k: 100 * (1 - res[k]["best"]["kompanzasyonlu"]["annual_cost"] / res[k]["gas"]["annual_cost"]) for k in res},
        "cov95_vs_gas_co2_saving_pct": {k: 100 * (1 - res[k]["cov95"]["kompanzasyonlu"]["CO2_kg"] / res[k]["gas"]["CO2_kg"]) for k in res},
        "cov95_vs_gas_cost_pct": {k: 100 * (res[k]["cov95"]["kompanzasyonlu"]["annual_cost"] / res[k]["gas"]["annual_cost"] - 1) for k in res},
        "breakeven_el_price": {k: (res[k]["gas"]["annual_cost"] - CRF * (CAPEX_FIX + CAPEX_KW * res[k]["cov95"]["kompanzasyonlu"]["Q_nom_kW"])) / res[k]["cov95"]["kompanzasyonlu"]["E_el"] for k in res},
        "opt_vs_design_size_pct": {k: 100 * (res[k]["best"]["kompanzasyonlu"]["Q_nom_kW"] / res[k]["at_design"]["kompanzasyonlu"]["Q_nom_kW"]) for k in res},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
