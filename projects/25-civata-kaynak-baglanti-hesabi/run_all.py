"""Cıvata + kaynak: tasarım taraması, yük faktörü ve sıkıştırma boyu, bağlantı diyagramı, kaynak boğazı; örnek hesap föyleri."""
from __future__ import annotations
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import joints as j  # noqa: E402
import joint_report as jr  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
BASE = j.BoltCase(d=12, grade="8.8", l_K=40, D_A=40, F_A_max=12_000, F_A_min=0, F_Kerf=5_000, alpha_A=1.6, p_G=700)
SIZES = [8, 10, 12, 14, 16, 20]
GR = ["8.8", "10.9", "12.9"]
SHORT = {"8.8": "8.8", "10.9": "10.9", "12.9": "12.9"}


def main():
    t0 = time.time()
    # ---- 1) tasarım taraması: her sıkma yöntemi × sınıf için en küçük geçen çap; geçemeyenlerin nedeni
    scan, reasons = {}, {}
    for meth, aA in j.TIGHTEN.items():
        for g in GR:
            found = None; why = []
            for d in SIZES:
                r = j.analyse_bolt(replace(BASE, d=d, grade=g, alpha_A=aA, D_A=max(BASE.D_A, 3.3 * d)))
                if r["ok"]:
                    found = d; break
                why.append((d, [k for k, v in r["checks"].items() if not v]))
            scan[(meth, g)] = found; reasons[(meth, g)] = why
    print("scan", scan, round(time.time() - t0, 2))
    d_sel = scan[(list(j.TIGHTEN)[0], "8.8")]                               # tork anahtarı + 8.8 için en küçük geçen çap
    SEL = replace(BASE, d=d_sel)
    sel = j.analyse_bolt(SEL)
    alt = j.analyse_bolt(replace(SEL, grade="12.9"))                         # aynı çap, daha yüksek sınıf
    m12 = j.analyse_bolt(BASE)
    # ---- 2) yük faktörü ve sıkıştırma boyu (M12, 10.9, D_A sabit oranlı)
    lks = np.linspace(16, 120, 27)
    phi_k, s_d, f_z = [], [], []
    for lk in lks:
        r = j.analyse_bolt(replace(BASE, grade="10.9", l_K=float(lk)))
        phi_k.append(r["Phi_K"]); s_d.append(r["S_D"]); f_z.append(r["F_Z"])
    # ---- 3) kaynak
    W0 = j.WeldGroup()
    w0 = j.weld_required_throat(W0)
    es = np.linspace(50, 400, 36)
    a_st = [j.weld_required_throat(replace(W0, e=float(e)))["a_static"] for e in es]
    a_ft = [j.weld_required_throat(replace(W0, e=float(e)))["a_fatigue"] for e in es]
    a_ft80 = [j.weld_required_throat(replace(W0, e=float(e), FAT=80, m=5))["a_fatigue"] for e in es]
    w80 = j.weld_required_throat(replace(W0, FAT=80, m=5))
    Ns = np.logspace(4, 7, 31)
    a_N36 = [j.weld_required_throat(replace(W0, N=float(n)))["a_req"] for n in Ns]
    a_N80 = [j.weld_required_throat(replace(W0, N=float(n), FAT=80, m=5))["a_req"] for n in Ns]
    print("weld", w0, w80["a_fatigue"], round(time.time() - t0, 2))

    # ---- grafikler
    figs = {}
    meths = list(j.TIGHTEN)
    fig, ax = plt.subplots(figsize=(6.2, 2.6))
    M = np.ma.masked_invalid(np.array([[scan[(m, g)] or np.nan for g in GR] for m in meths], float))
    cmap = pk.SEQ.reversed().copy(); cmap.set_bad("#d9d9d9")
    ax.imshow(M, cmap=cmap, vmin=4, vmax=22, aspect="auto"); ax.grid(False)
    for i, m in enumerate(meths):
        for k, g in enumerate(GR):
            v = scan[(m, g)]
            ax.text(k, i, f"M{v}" if v else "geçen yok\n(yüzey basıncı)", ha="center", va="center", fontsize=10 if v else 8, color="white" if v else pk.INK, weight="bold" if v else "normal")
    ax.set_xticks(range(3)); ax.set_xticklabels([f"Sınıf {g}" for g in GR]); ax.set_yticks(range(3)); ax.set_yticklabels(meths, fontsize=8)
    ax.set_title("Tüm VDI 2230 kontrollerini geçen en küçük cıvata", fontsize=9)
    figs["scan"] = pk.save(fig, FIG / "01_tasarim_taramasi.png")

    # bağlantı diyagramı (seçilen tasarım, montaj alt sınırı F_M,min = F_Mzul/α_A)
    r = sel
    FV = r["F_Mzul"] / SEL.alpha_A - r["F_Z"]
    fS = FV * r["delta_S"] * 1e3; fP = FV * r["delta_P"] * 1e3                  # µm
    fig, ax = plt.subplots(figsize=(6.2, 3.4))
    ax.plot([0, fS], [0, FV / 1e3], color=pk.S1, lw=2, label="Cıvata (δ_S)")
    ax.plot([fS, fS + fP], [FV / 1e3, 0], color=pk.S2, lw=2, label="Sıkıştırılan parçalar (δ_P)")
    FA = SEL.F_A_max; dFS = r["Phi"] * FA; dFP = (1 - r["Phi"]) * FA
    # yük giriş faktörü n: yükün parça içindeki giriş noktası; basitleştirilmiş gösterim (Φ ile)
    df = dFS * r["delta_S"] * 1e3
    ax.plot([fS, fS + df], [FV / 1e3, (FV + dFS) / 1e3], color=pk.S1, lw=2, ls=":")
    ax.vlines(fS + df, (FV - dFP) / 1e3, (FV + dFS) / 1e3, color=pk.CRIT, lw=2.2, label=f"İşletme yükü F_A = {FA/1e3:.0f} kN".replace(".", ","))
    ax.hlines(FV / 1e3, 0, fS + fP, color=pk.GRID, lw=0.8, ls="--")
    ax.annotate(f"F_V = {FV/1e3:.1f} kN".replace(".", ","), (fS * 0.45, FV / 1e3 * 1.03), fontsize=8)
    ax.annotate(f"ΦF_A = {dFS/1e3:.2f} kN".replace(".", ","), (fS + df + 0.5, (FV + dFS / 2) / 1e3 + 0.6), fontsize=8, color=pk.S1)
    ax.annotate(f"kalan sıkıştırma\n{(FV - dFP)/1e3:.1f} kN".replace(".", ","), (fS + fP * 0.75, (FV - dFP) / 1e3 + 1.5), fontsize=8, color=pk.S2)
    ax.set_xlabel("Uzama / kısalma [µm]"); ax.set_ylabel("Kuvvet [kN]"); ax.legend(fontsize=7.5, loc="upper left")
    ax.set_title(f"Bağlantı diyagramı: M{SEL.d} {SEL.grade}, l_K = {SEL.l_K:.0f} mm, montaj alt sınırı", fontsize=9)
    ax.set_xlim(0, (fS + fP) * 1.05); ax.set_ylim(0, (FV + dFS) / 1e3 * 1.3)
    figs["diagram"] = pk.save(fig, FIG / "02_baglanti_diyagrami.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.8))
    axs[0].plot(lks / BASE.d, phi_k, color=pk.S1); axs[0].set_xlabel("l_K / d"); axs[0].set_ylabel("Yük faktörü Φ_K")
    axs[0].set_title("Uzun sıkıştırma boyu → cıvata daha az yük alır", fontsize=8.5)
    axs[1].plot(lks / BASE.d, np.array(f_z) / 1e3, color=pk.S2); axs[1].set_xlabel("l_K / d"); axs[1].set_ylabel("Oturma kaybı F_Z [kN]")
    axs[1].set_title("…ve oturmada daha az ön gerilme kaybeder", fontsize=8.5)
    figs["lk"] = pk.save(fig, FIG / "03_sikistirma_boyu.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    axs[0].plot(es, a_st, color=pk.S2, label="Statik (EN 1993-1-8, γ_F 1,5)")
    axs[0].plot(es, a_ft, color=pk.S1, label="Yorulma FAT 36, m = 3")
    axs[0].plot(es, a_ft80, color=pk.S3, ls="--", label="Yorulma FAT 80, m = 5 (kayma)")
    axs[0].axhline(W0.a_min, color=pk.INK2, ls=":", lw=0.8)
    axs[0].set_xlabel("Dış merkezlik e [mm]"); axs[0].set_ylabel("Gereken boğaz a [mm]"); axs[0].legend(fontsize=6.5)
    axs[0].set_title(f"{W0.P_max/1e3:.0f} kN, N = 2·10⁶", fontsize=8.5)
    axs[1].semilogx(Ns, a_N36, color=pk.S1, label="FAT 36, m = 3"); axs[1].semilogx(Ns, a_N80, color=pk.S3, ls="--", label="FAT 80, m = 5")
    axs[1].set_xlabel("Çevrim sayısı N"); axs[1].set_ylabel("Gereken boğaz a [mm]"); axs[1].legend(fontsize=7)
    axs[1].set_title(f"e = {W0.e:.0f} mm", fontsize=8.5)
    figs["weld"] = pk.save(fig, FIG / "04_kaynak_bogazi.png")

    # ---- örnek hesap föyleri
    sheets = {}
    for f in sorted((ROOT / "examples").glob("*.json")):
        spec = json.loads(f.read_text(encoding="utf-8"))
        res = jr.build(spec, ROOT / "outputs" / "reports")
        sheets[spec["name"]] = {"bolt_ok": res.get("bolt", {}).get("ok"), "pages": res["pages"],
                                "failed": [k for k, v in res.get("bolt", {}).get("checks", {}).items() if not v]}

    def slim(r):
        return {k: v for k, v in r.items() if k not in ("thread",)}
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "base": BASE.__dict__, "sizes": SIZES, "grades": GR, "methods": meths,
        "scan": {f"{m}|{g}": v for (m, g), v in scan.items()},
        "scan_reasons": {f"{m}|{g}": [[d, w] for d, w in v] for (m, g), v in reasons.items()},
        "selected_case": SEL.__dict__, "selected": slim(sel), "alt_12_9": slim(alt), "m12_8_8": slim(m12), "lk_over_d": (lks / BASE.d).tolist(), "phi_k": phi_k, "S_D": s_d, "F_Z": f_z,
        "weld_base": W0.__dict__, "weld": w0, "weld_fat80": w80, "sheets": sheets,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print("sheets", sheets, f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
