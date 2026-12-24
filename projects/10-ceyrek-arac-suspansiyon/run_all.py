"""Çeyrek taşıt: k_s–c_s taraması (ISO 8608 C sınıfı, 20 m/s) → konfor ↔ yol tutuş Pareto → kısıtlı optimum → zaman alanı doğrulaması."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import qcar  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
CLS, V = "C", 20.0                     # ISO 8608 C sınıfı (orta kalite) yol, 72 km/sa
TRAVEL_3S = 0.080                      # 3σ strok ≤ 80 mm (tampon payı)
TIRE_3S = 1.0                          # 3σ dinamik lastik yükü ≤ statik yük (tekerlek yerden kesilmez)
V_MAX = 30.0                           # kısıtlar en yüksek tasarım hızında da sağlanmalı (108 km/sa)
FN_MIN = 1.0                           # gövde doğal frekansı ≥ 1 Hz (statik çökme ≈ g/(2πf)² ≤ 25 cm; binek araç aralığı 1–1,5 Hz)
BASE = qcar.Car()


def main():
    t0 = time.time()
    KS = np.linspace(8e3, 60e3, 53)
    CS = np.linspace(300, 6000, 58)
    A = np.zeros((KS.size, CS.size)); TR = np.zeros_like(A); TI = np.zeros_like(A); TRm = np.zeros_like(A); TIm = np.zeros_like(A)
    FN = np.zeros_like(A)
    for i, ks in enumerate(KS):
        for j, cs in enumerate(CS):
            c = BASE.with_(ks=ks, cs=cs)
            r = qcar.rms_frequency(c, CLS, V); rm = qcar.rms_frequency(c, CLS, V_MAX)
            A[i, j], TR[i, j], TI[i, j] = r["acc"], r["travel"], r["tire_rel"]
            TRm[i, j], TIm[i, j] = rm["travel"], rm["tire_rel"]
            FN[i, j] = qcar.natural_frequencies(c)[0]
    feas = (3 * TRm <= TRAVEL_3S) & (3 * TIm <= TIRE_3S) & (FN >= FN_MIN)
    feas_nofn = (3 * TRm <= TRAVEL_3S) & (3 * TIm <= TIRE_3S)
    print("tarama", time.time() - t0, feas.sum())

    base = qcar.rms_frequency(BASE, CLS, V)
    Am = np.where(feas, A, np.inf)
    i, j = np.unravel_index(np.argmin(Am), A.shape)
    opt = BASE.with_(ks=float(KS[i]), cs=float(CS[j]))
    ro = qcar.rms_frequency(opt, CLS, V)
    # yol tutuş optimumu (aynı kısıtlar)
    Tm = np.where(feas, TI, np.inf); i2, j2 = np.unravel_index(np.argmin(Tm), A.shape)
    hold = BASE.with_(ks=float(KS[i2]), cs=float(CS[j2])); rh = qcar.rms_frequency(hold, CLS, V)

    # kayıpsız iyileştirme: yol tutuşu ve stroku bazdan kötü olmayan en konforlu tasarım
    nl = feas & (TI <= base["tire_rel"]) & (TR <= base["travel"])
    i3, j3 = np.unravel_index(np.argmin(np.where(nl, A, np.inf)), A.shape)
    noloss = BASE.with_(ks=float(KS[i3]), cs=float(CS[j3])); rn = qcar.rms_frequency(noloss, CLS, V)

    # Pareto (konfor ↔ yol tutuş), uygun bölgede
    pts = np.c_[A[feas], TI[feas]]
    order = np.argsort(pts[:, 0]); pareto = []; best = np.inf
    for p in pts[order]:
        if p[1] < best:
            pareto.append(p); best = p[1]
    pareto = np.array(pareto)

    # zaman alanı doğrulaması (baz ve optimum)
    t, zr = qcar.road_profile(CLS, V, T=120.0, fs=400.0, seed=11)
    cut = t > 10
    td = {}
    for name, car in (("base", BASE), ("opt", opt)):
        y = qcar.simulate(car, t, zr)
        td[name] = {k: float(np.sqrt(np.mean(y[k][cut] ** 2))) for k in ("acc", "travel", "tire")}
        td[name]["y"] = y
    dev = {n: {k: 100 * (td[n][k] / qcar.rms_frequency(c, CLS, V)[k] - 1) for k in ("acc", "travel", "tire")}
           for n, c in (("base", BASE), ("opt", opt))}

    # hız taraması (optimum ve baz)
    vs = np.arange(5, 41, 1.0)
    vsw = {n: [qcar.rms_frequency(c, CLS, v) for v in vs] for n, c in (("base", BASE), ("opt", opt))}
    v_lim = {}
    for n in vsw:
        ok = [v for v, r in zip(vs, vsw[n]) if 3 * r["travel"] <= TRAVEL_3S and 3 * r["tire_rel"] <= TIRE_3S]
        v_lim[n] = float(max(ok)) if ok else None
    fn_b, fn_o = qcar.natural_frequencies(BASE), qcar.natural_frequencies(opt)
    zeta = lambda c: c.cs / (2 * np.sqrt(c.ks * c.ms))

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    ext = [CS[0], CS[-1], KS[0] / 1e3, KS[-1] / 1e3]
    im = ax.imshow(A, origin="lower", aspect="auto", extent=ext, cmap=pk.SEQ)
    ax.contourf(CS, KS / 1e3, (~feas).astype(float), levels=[0.5, 1.5], colors="none", hatches=["////"])
    ax.contour(CS, KS / 1e3, 3 * TRm, levels=[TRAVEL_3S], colors=[pk.CRIT], linewidths=1.4)
    ax.contour(CS, KS / 1e3, 3 * TIm, levels=[TIRE_3S], colors=[pk.INK], linewidths=1.4, linestyles="--")
    ax.contour(CS, KS / 1e3, FN, levels=[FN_MIN], colors=[pk.INK2], linewidths=1.2, linestyles=":")
    ax.plot(BASE.cs, BASE.ks / 1e3, "s", color="white", mec=pk.INK, ms=8, label="Baz")
    ax.plot(opt.cs, opt.ks / 1e3, "*", color=pk.S3, mec=pk.INK, ms=15, label="Konfor optimumu")
    ax.plot(hold.cs, hold.ks / 1e3, "D", color=pk.S2, mec=pk.INK, ms=7, label="Yol tutuş optimumu")
    cb = fig.colorbar(im, ax=ax); cb.set_label("Gövde ivmesi RMS [m/s²]", color=pk.INK2)
    ax.set_xlabel("Amortisör c_s [N·s/m]"); ax.set_ylabel("Yay k_s [kN/m]"); ax.grid(False)
    ax.set_title(f"Tasarım haritası (taralı: uygun değil). Sınırlar {V_MAX*3.6:.0f} km/sa: kırmızı strok, kesikli lastik, noktalı f_n = 1 Hz", fontsize=8)
    ax.legend(fontsize=7.5, loc="upper right")
    figs["map"] = pk.save(fig, FIG / "01_tasarim_haritasi.png")

    fig, ax = plt.subplots(figsize=(6.0, 3.4))
    ax.scatter(A[feas], TI[feas], s=5, color=pk.GRID, label="Uygun tasarımlar")
    ax.plot(pareto[:, 0], pareto[:, 1], color=pk.S1, lw=2, label="Pareto cephesi")
    ax.plot(base["acc"], base["tire_rel"], "s", color="white", mec=pk.INK, ms=8, label="Baz")
    ax.plot(ro["acc"], ro["tire_rel"], "*", color=pk.S3, mec=pk.INK, ms=14, label="Konfor optimumu")
    ax.plot(rh["acc"], rh["tire_rel"], "D", color=pk.S2, mec=pk.INK, ms=7, label="Yol tutuş optimumu")
    ax.plot(rn["acc"], rn["tire_rel"], "o", color=pk.S4, mec=pk.INK, ms=8, label="Kayıpsız iyileştirme")
    ax.annotate("", xy=(rn["acc"], rn["tire_rel"]), xytext=(base["acc"], base["tire_rel"]), arrowprops=dict(arrowstyle="->", color=pk.INK2, lw=1))
    ax.set_xlabel("Gövde ivmesi RMS [m/s²] (konfor)"); ax.set_ylabel("Dinamik lastik yükü RMS / statik")
    ax.set_title("Konfor ↔ yol tutuş ödünleşimi"); ax.legend(fontsize=7.5)
    figs["pareto"] = pk.save(fig, FIG / "02_pareto.png")

    w = np.logspace(np.log10(2 * np.pi * 0.3), np.log10(2 * np.pi * 30), 800)
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    for c, col, lab in ((BASE, pk.S2, "Baz"), (opt, pk.S1, "Optimum")):
        H = qcar.freq_response(c, w)
        axs[0].loglog(w / 2 / np.pi, np.abs(H["acc"]), color=col, label=lab)
        axs[1].loglog(w / 2 / np.pi, np.abs(H["tire"]) / ((c.ms + c.mu) * qcar.G), color=col, label=lab)
    axs[0].set_title("|z̈_s / z_r|  [1/s²]"); axs[1].set_title("|F_t / z_r| / statik yük  [1/m]")
    for a in axs:
        a.set_xlabel("Frekans [Hz]")
    axs[0].legend(fontsize=8)
    figs["bode"] = pk.save(fig, FIG / "03_frekans_yaniti.png")

    fig, axs = plt.subplots(2, 1, figsize=(7.0, 3.6), sharex=True)
    sl = (t > 20) & (t < 25)
    axs[0].plot(t[sl], 1e3 * zr[sl], color=pk.INK2, lw=1); axs[0].set_ylabel("Yol [mm]")
    axs[1].plot(t[sl], td["base"]["y"]["acc"][sl], color=pk.S2, lw=1.1, label="Baz")
    axs[1].plot(t[sl], td["opt"]["y"]["acc"][sl], color=pk.S1, lw=1.1, label="Optimum")
    axs[1].set_ylabel("Gövde ivmesi [m/s²]"); axs[1].set_xlabel("Zaman [s]"); axs[1].legend(fontsize=8, ncol=2)
    axs[0].set_title(f"ISO 8608 {CLS} sınıfı yol, {V:g} m/s – zaman alanı simülasyonu (5 s kesit)")
    figs["time"] = pk.save(fig, FIG / "04_zaman_alani.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.8))
    for n, col, lab in (("base", pk.S2, "Baz"), ("opt", pk.S1, "Optimum")):
        axs[0].plot(vs * 3.6, [3e3 * r["travel"] for r in vsw[n]], color=col, label=lab)
        axs[1].plot(vs * 3.6, [3 * r["tire_rel"] for r in vsw[n]], color=col, label=lab)
    axs[0].axhline(1e3 * TRAVEL_3S, color=pk.CRIT, ls="--", lw=1); axs[1].axhline(TIRE_3S, color=pk.CRIT, ls="--", lw=1)
    axs[0].set_ylabel("3σ strok [mm]"); axs[1].set_ylabel("3σ lastik yükü / statik")
    for a in axs:
        a.set_xlabel("Hız [km/sa]")
    axs[0].legend(fontsize=8)
    figs["speed"] = pk.save(fig, FIG / "05_hiz.png")

    clean = lambda r: {k: float(v) for k, v in r.items()}
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "road_class": CLS, "speed_mps": V, "limits": {"travel_3sigma_m": TRAVEL_3S, "tire_3sigma_rel": TIRE_3S, "v_max_mps": V_MAX, "fn_min_hz": FN_MIN},
        "unconstrained_fn_opt": {"ks": float(KS[np.unravel_index(np.argmin(np.where(feas_nofn, A, np.inf)), A.shape)[0]]),
                                 "cs": float(CS[np.unravel_index(np.argmin(np.where(feas_nofn, A, np.inf)), A.shape)[1]]),
                                 "acc": float(np.min(np.where(feas_nofn, A, np.inf)))},
        "grid": {"ks": [KS[0], KS[-1], KS.size], "cs": [CS[0], CS[-1], CS.size], "n": int(A.size), "n_feasible": int(feas.sum())},
        "base": {"car": BASE.__dict__, "rms": clean(base), "fn_hz": fn_b.tolist(), "zeta": zeta(BASE)},
        "comfort_opt": {"car": opt.__dict__, "rms": clean(ro), "fn_hz": fn_o.tolist(), "zeta": zeta(opt)},
        "holding_opt": {"car": hold.__dict__, "rms": clean(rh), "zeta": zeta(hold)},
        "no_loss": {"car": noloss.__dict__, "rms": clean(rn), "zeta": zeta(noloss), "fn_hz": qcar.natural_frequencies(noloss).tolist(),
                    "acc_reduction_pct": 100 * (1 - rn["acc"] / base["acc"])},
        "acc_reduction_pct": 100 * (1 - ro["acc"] / base["acc"]),
        "tire_change_pct": 100 * (ro["tire_rel"] / base["tire_rel"] - 1),
        "travel_change_pct": 100 * (ro["travel"] / base["travel"] - 1),
        "time_domain_dev_pct": dev, "v_limit_mps": v_lim,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print("baz", base, "\nopt", opt, ro, "\nhold", hold, rh, "\ndev", dev, "\nvlim", v_lim, f"\nbitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
