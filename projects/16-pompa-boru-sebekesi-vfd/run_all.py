"""Pompa–şebeke: 24 saatlik talep profili ile sabit devir ↔ VFD (sabit basınç) ↔ VFD (kritik düğüm) enerji karşılaştırması."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import network as nw  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
P_MIN = 20.0                         # m, düğümlerde en az basınç yükü
SHARE = np.array([0.0, 0.30, 0.25, 0.20, 0.25])
Q_PEAK = 0.055                       # m³/s
# günlük talep çarpanı (sentetik, tipik konut/ticari karışımı; ort. ≈ 0,6)
PROFILE = np.array([0.30, 0.25, 0.22, 0.22, 0.25, 0.35, 0.60, 0.90, 1.00, 0.85, 0.70, 0.65,
                    0.70, 0.65, 0.60, 0.60, 0.65, 0.80, 0.95, 1.00, 0.90, 0.70, 0.50, 0.38])
ETA_M, ETA_VFD = 0.93, 0.97
PRICE = 0.12                         # $/kWh
VFD_COST_PER_KW = 250.0              # $/kW kurulu VFD (temsilî)
S_MIN = 0.5


def power_el(net, r, s, vfd):
    Q = r["Q"][0]; Hp = -r["h"][0]
    eta = net.pump.eff(Q, s) * ETA_M * (ETA_VFD if vfd else 1.0)
    return nw.RHO * nw.G * Q * Hp / eta, Hp, net.pump.eff(Q, s)


def main():
    t0 = time.time()
    net = nw.demo_network()
    hours = []
    # tepe saatte gerekli pompa çıkış yükü (sabit basınç ayar noktası)
    dpk = SHARE * Q_PEAK
    s_pk = brentq(lambda s: net.solve(dpk, s)["p_head"][1:].min() - P_MIN, S_MIN, 1.2)
    r_pk = net.solve(dpk, s_pk); H_set = float(r_pk["H"][0])
    full_pk = net.solve(dpk, 1.0)
    print("tepe: s", s_pk, "H_set", H_set, "s=1 min p", full_pk["p_head"][1:].min())
    for h, m in enumerate(PROFILE):
        d = SHARE * Q_PEAK * m
        out = {"hour": h, "Q": float(d.sum())}
        # 1) sabit devir
        r1 = net.solve(d, 1.0); P1, H1, e1 = power_el(net, r1, 1.0, False)
        r0 = net.solve(d, s_pk); P0, H0, e0 = power_el(net, r0, s_pk, False)      # çark tornalanmış (tepeye göre boyutlu) sabit devir
        # 2) VFD sabit çıkış basıncı (N1 yükü = H_set)
        s2 = brentq(lambda s: net.solve(d, s)["H"][0] - H_set, S_MIN, 1.2); r2 = net.solve(d, s2); P2, H2, e2 = power_el(net, r2, s2, True)
        # 3) VFD kritik düğüm (en düşük düğüm basıncı = P_MIN)
        s3 = brentq(lambda s: net.solve(d, s)["p_head"][1:].min() - P_MIN, S_MIN, 1.2); r3 = net.solve(d, s3); P3, H3, e3 = power_el(net, r3, s3, True)
        for k, (P, H, e, s, r) in {"fixed": (P1, H1, e1, 1.0, r1), "trimmed": (P0, H0, e0, s_pk, r0), "const_p": (P2, H2, e2, s2, r2), "critical": (P3, H3, e3, s3, r3)}.items():
            out[k] = {"P_kW": P / 1e3, "H": float(H), "eta_pump": float(e), "s": float(s), "p_min": float(r["p_head"][1:].min()),
                      "p_mean_excess": float(np.mean(r["p_head"][1:] - P_MIN)), "crit_node": net.nodes[1 + int(np.argmin(r["p_head"][1:]))]}
        hours.append(out)
    KEYS = ("fixed", "trimmed", "const_p", "critical")
    E = {k: sum(h[k]["P_kW"] for h in hours) for k in KEYS}       # kWh/gün
    ann = {k: v * 365 for k, v in E.items()}
    save = {k: 100 * (1 - E[k] / E["fixed"]) for k in KEYS[1:]}
    save_vs_trim = {k: 100 * (1 - E[k] / E["trimmed"]) for k in ("const_p", "critical")}
    usd = {k: (ann["fixed"] - ann[k]) * PRICE for k in KEYS[1:]}
    P_motor = 1.15 * max(h["fixed"]["P_kW"] for h in hours)
    VFD_COST = VFD_COST_PER_KW * P_motor
    payback = {k: VFD_COST / usd[k] for k in ("const_p", "critical")}
    payback_vs_trim = {k: VFD_COST / ((ann["trimmed"] - ann[k]) * PRICE) for k in ("const_p", "critical")}
    exc = {k: float(np.mean([h[k]["p_mean_excess"] for h in hours])) for k in KEYS}
    print("E", E, save, payback, exc, time.time() - t0)

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    pos = {"R": (0, 0), "N1": (1, 0), "N2": (2.2, 0.8), "N3": (2.2, -0.8), "N4": (3.6, 0.8), "N5": (3.6, -0.8)}
    rq = full_pk
    for i, (name, a, b, typ, L, D, e) in enumerate(net.links):
        (x0, y0), (x1, y1) = pos[a], pos[b]
        ax.plot([x0, x1], [y0, y1], color=pk.S4 if typ == "pump" else pk.S1, lw=2 + 25 * D)
        ax.annotate("", xy=(x0 + 0.6 * (x1 - x0), y0 + 0.6 * (y1 - y0)), xytext=(x0 + 0.4 * (x1 - x0), y0 + 0.4 * (y1 - y0)),
                    arrowprops=dict(arrowstyle="->", color=pk.INK, lw=1.2) if rq["Q"][i] > 0 else dict(arrowstyle="<-", color=pk.INK, lw=1.2))
        lab = f"{name}\n{abs(rq['Q'][i])*1e3:.1f} L/s" if typ == "pipe" else f"Pompa\n{rq['Q'][i]*1e3:.0f} L/s"
        vert = abs(x1 - x0) < 1e-9
        ax.text((x0 + x1) / 2 + (0.08 if vert else 0), (y0 + y1) / 2 + (0 if vert else 0.12), lab.replace(".", ","), ha="left" if vert else "center",
                va="center" if vert else "bottom", fontsize=7.5, color=pk.INK)
    for n, (x, y) in pos.items():
        ax.plot(x, y, "s" if n == "R" else "o", color=pk.INK, ms=9)
        if n != "R":
            j = net.ix[n]
            ax.text(x, y + (0.2 if y > 0 else -0.28), f"{n}: {rq['p_head'][j]:.1f} m".replace(".", ","), ha="center", fontsize=8, color=pk.INK2, fontweight="bold")
    ax.text(0, -0.28, "Rezervuar", ha="center", fontsize=8, color=pk.INK2)
    ax.set_xlim(-0.4, 4.3); ax.set_ylim(-1.3, 1.3); ax.axis("off")
    ax.set_title("Şebeke – tepe saat, sabit devir (düğüm basınç yükleri)", fontsize=9.5)
    figs["net"] = pk.save(fig, FIG / "01_sebeke.png")

    fig, ax = plt.subplots(figsize=(6.0, 3.4))
    qq = np.linspace(0, 0.08, 200)
    for s, col in ((1.0, pk.INK), (0.9, pk.INK2), (0.8, pk.INK2), (0.7, pk.INK2)):
        ax.plot(qq * 1e3, net.pump.head(qq, s), color=col, lw=1.6 if s == 1 else 0.9, label="Pompa, s = 1" if s == 1 else None)
        ax.text(qq[-1] * 1e3 * 0.98, max(net.pump.head(qq[-1] * 0.98, s), 2), f"s={s:g}".replace(".", ","), fontsize=7, color=pk.INK2, ha="right")
    for key, col, lab in (("fixed", pk.S2, "Sabit devir"), ("const_p", pk.S3, "VFD – sabit basınç"), ("critical", pk.S1, "VFD – kritik düğüm")):
        ax.plot([h["Q"] * 1e3 for h in hours], [h[key]["H"] for h in hours], "o", ms=4, color=col, label=lab)
    ax.set_ylim(0, 75); ax.set_xlabel("Debi [L/s]"); ax.set_ylabel("Pompa basma yüksekliği [m]"); ax.legend(fontsize=7.5)
    ax.set_title("24 saatlik çalışma noktaları (benzerlik yasaları)")
    figs["curves"] = pk.save(fig, FIG / "02_calisma_noktalari.png")

    fig, axs = plt.subplots(2, 1, figsize=(6.6, 4.2), sharex=True)
    hh = np.arange(24)
    axs[0].bar(hh, [h["Q"] * 1e3 for h in hours], color=pk.GRID, width=0.8); axs[0].set_ylabel("Talep [L/s]")
    for key, col, lab in (("fixed", pk.S2, "Sabit devir"), ("trimmed", pk.S4, "Sabit devir, tornalı çark"), ("const_p", pk.S3, "VFD – sabit basınç"), ("critical", pk.S1, "VFD – kritik düğüm")):
        axs[1].step(hh, [h[key]["P_kW"] for h in hours], where="mid", color=col, label=f"{lab}: {E[key]:.0f} kWh/gün".replace(".", ","))
    axs[1].set_ylim(0, 58); axs[1].set_ylabel("Elektrik gücü [kW]"); axs[1].set_xlabel("Saat"); axs[1].legend(fontsize=7, ncol=2, loc="upper left")
    axs[0].set_title("Günlük talep ve pompa elektrik gücü")
    figs["daily"] = pk.save(fig, FIG / "03_gunluk.png")

    fig, ax = plt.subplots(figsize=(5.8, 2.8))
    for key, col, lab in (("fixed", pk.S2, "Sabit devir"), ("trimmed", pk.S4, "Sabit devir, tornalı çark"), ("const_p", pk.S3, "VFD – sabit basınç"), ("critical", pk.S1, "VFD – kritik düğüm")):
        ax.plot(hh, [h[key]["p_min"] for h in hours], color=col, label=lab)
    ax.axhline(P_MIN, color=pk.CRIT, ls="--", lw=1)
    ax.set_xlabel("Saat"); ax.set_ylabel("En düşük düğüm basıncı [m]"); ax.legend(fontsize=7.5)
    ax.set_title("Hizmet seviyesi: tüm stratejiler ≥ 20 m")
    figs["pmin"] = pk.save(fig, FIG / "04_min_basinc.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "P_min_m": P_MIN, "Q_peak_Ls": Q_PEAK * 1e3, "profile_mean": float(PROFILE.mean()),
        "pump": net.pump.__dict__, "eta_motor": ETA_M, "eta_vfd": ETA_VFD, "price": PRICE, "vfd_cost_per_kW": VFD_COST_PER_KW,
        "peak": {"s_required": s_pk, "H_set": H_set, "p_min_fixed": float(full_pk["p_head"][1:].min()), "Q": full_pk["Q"].tolist(),
                 "p_head": full_pk["p_head"].tolist()},
        "E_day_kWh": E, "E_year_kWh": ann, "saving_pct": save, "saving_vs_trimmed_pct": save_vs_trim, "payback_vs_trimmed_years": payback_vs_trim,
        "P_motor_kW": P_motor, "vfd_cost_usd": VFD_COST, "saving_usd_year": usd, "payback_years": payback, "mean_excess_pressure_m": exc,
        "s_range": {k: [min(h[k]["s"] for h in hours), max(h[k]["s"] for h in hours)] for k in ("const_p", "critical")},
        "hours": hours, "links": [l[0] for l in net.links],
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
