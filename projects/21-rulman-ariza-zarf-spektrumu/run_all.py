"""Rulman arıza teşhisi: ham spektrum ↔ sabit geniş bant zarf ↔ kurtosis seçimli bant zarf; SNR'ye göre doğruluk
(Monte Carlo, SENTETİK sinyal), iki senaryo: yalnız beyaz gürültü / beyaz gürültü + güçlü dişli girişimi."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import bearing as br  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
FS, FR = 20000, 29.95                    # 1797 dev/dk
CLASSES = ["sağlam", "dış bilezik", "iç bilezik", "bilye"]
SNRS = [-20.0, -17.5, -15.0, -12.5, -10.0, -7.5, -5.0]
N_PER = 12
N_CAL = 40
WIDE = (1000.0, 9500.0)
METHODS = {"ham": "Ham spektrum", "genis": "Zarf – sabit geniş bant", "kurt": "Zarf – kurtosis ile bant seçimi", "cpw": "Ön beyazlatma (CPW) + kurtosis bandı"}
SCEN = {"beyaz": None, "disli": 10.0}    # dişli girişimi: arıza darbe gücünün +10 dB üstünde
SCEN_NAMES = {"beyaz": "Yalnız beyaz gürültü", "disli": "Beyaz gürültü + dişli girişimi (+10 dB)"}


def scores(x, F, method):
    if method == "ham":
        return br.classify(x, FS, F, method="ham", thr=0)[1], None
    if method == "cpw":
        x = br.prewhiten(x)
    band = WIDE if method == "genis" else br.kurtosis_band(x, FS)[0]
    return br.classify(x, FS, F, band=band, thr=0)[1], band


def save_accuracy(fig, axs):
    h, l = axs[0].get_legend_handles_labels()
    fig.tight_layout()
    fig.legend(h, l, loc="upper center", ncol=2, fontsize=7, frameon=False, bbox_to_anchor=(0.5, 0.0))
    path = FIG / "04_dogruluk_snr.png"
    fig.savefig(path, dpi=pk.DPI, bbox_inches="tight", facecolor="white"); plt.close(fig)       # lejant eksen dışında: kırpılmasın
    return path


def plot_accuracy(ACC):
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.4), sharey=True)
    for ax, sk in zip(axs, SCEN):
        for m, col in (("ham", pk.INK2), ("genis", pk.S2), ("kurt", pk.S1), ("cpw", pk.S3)):
            ax.plot(SNRS, 100 * np.array(ACC[sk][m]), "o-", color=col, label=METHODS[m])
        ax.axhline(25, color=pk.INK2, ls=":", lw=0.8); ax.text(SNRS[-1], 18, "şans (%25)", fontsize=7, color=pk.INK2, ha="right")
        ax.set_xlabel("SNR [dB]"); ax.set_ylim(0, 102); ax.set_title(SCEN_NAMES[sk], fontsize=8.5)
    axs[0].set_ylabel("Doğruluk [%] (4 sınıf)")
    return save_accuracy(fig, axs)


def make(fault, snr, seed, interf=None):
    rng = np.random.default_rng(10_000 + seed)
    f_res = rng.uniform(2500, 8000)                                    # rezonans bilinmiyor (her ölçümde farklı)
    return br.synth(fault, fr=FR, fs=FS, snr_db=snr, f_res=f_res, seed=seed, interf_db=interf), f_res


def main():
    t0 = time.time()
    THR, ACC, CONF, HIT = {}, {}, {}, {}
    for sk, interf in SCEN.items():
        # eşik kalibrasyonu: ayrı tohumlu sağlam sinyallerde en büyük skorun %95'liği (yanlış alarm ≈ %5)
        thr = {}
        for m in METHODS:
            mx = []
            for i in range(N_CAL):
                (t, x, F), _ = make("sağlam", SNRS[i % len(SNRS)], 900_000 + i, interf)
                mx.append(max(scores(x, F, m)[0].values()))
            thr[m] = float(np.percentile(mx, 95))
        print(sk, "thr", thr, round(time.time() - t0))
        acc = {m: [] for m in METHODS}
        conf = {m: np.zeros((4, 4), int) for m in METHODS}
        band_hit = []
        for si, snr in enumerate(SNRS):
            correct = {m: 0 for m in METHODS}
            for ci, c in enumerate(CLASSES):
                for k in range(N_PER):
                    seed = 1000 * si + 100 * ci + k
                    (t, x, F), f_res = make(c, snr, seed, interf)
                    for m in METHODS:
                        sc, band = scores(x, F, m)
                        best = max(sc, key=sc.get)
                        lab = best if sc[best] >= thr[m] else "sağlam"
                        correct[m] += lab == c
                        if snr == -10.0:
                            conf[m][ci, CLASSES.index(lab)] += 1
                        if m in ("kurt", "cpw") and c != "sağlam":
                            band_hit.append((m, bool(band[0] <= f_res <= band[1])))
            for m in METHODS:
                acc[m].append(correct[m] / (4 * N_PER))
            print(sk, snr, {m: acc[m][-1] for m in METHODS}, round(time.time() - t0))
        THR[sk], ACC[sk], CONF[sk] = thr, acc, conf
        HIT[sk] = {mm: float(np.mean([h for (q, h) in band_hit if q == mm])) for mm in ("kurt", "cpw")}

    def snr_at(sk, m, level=0.9):
        a = np.array(ACC[sk][m]); s = np.array(SNRS)
        idx = np.where(a >= level)[0]
        if not idx.size:
            return None
        i = idx[0]
        if i == 0:
            return float(s[0])
        return float(s[i - 1] + (level - a[i - 1]) / (a[i] - a[i - 1]) * (s[i] - s[i - 1]))

    # ---- grafikler (örnek: dış bilezik, −10 dB, dişli girişimli)
    figs = {}
    (t, x, F), f_res = make("dış bilezik", -10.0, 7, SCEN["disli"])
    band, kmax, grid = br.kurtosis_band(x, FS)
    fig, axs = plt.subplots(2, 1, figsize=(6.4, 4.0))
    axs[0].plot(t[:4000] * 1e3, x[:4000], color=pk.S1, lw=0.5); axs[0].set_xlabel("Zaman [ms]"); axs[0].set_ylabel("İvme [-]")
    axs[0].set_title(f"Sentetik ölçüm: dış bilezik, SNR −10 dB + dişli girişimi (rezonans {f_res:.0f} Hz)", fontsize=9)
    Xr = np.abs(np.fft.rfft(x * np.hanning(len(x)))); fr_ = np.fft.rfftfreq(len(x), 1 / FS)
    axs[1].semilogy(fr_, Xr, color=pk.INK2, lw=0.4); axs[1].axvspan(*band, color=pk.S1, alpha=0.2, lw=0, label="Kurtosis bandı (CPW yok)")
    axs[1].axvspan(*br.kurtosis_band(br.prewhiten(x), FS)[0], color=pk.S3, alpha=0.3, lw=0, label="CPW + kurtosis bandı")
    axs[1].axvline(f_res, color=pk.CRIT, ls="--", lw=0.8, label="Gerçek rezonans")
    axs[1].set_xlabel("Frekans [Hz]"); axs[1].set_ylabel("|X|"); axs[1].legend(fontsize=7.5)
    figs["signal"] = pk.save(fig, FIG / "01_sinyal_spektrum.png")

    fig, axs = plt.subplots(1, 3, figsize=(8.6, 2.8))
    Xh = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    m_ = fr_ < 500
    axs[0].plot(fr_[m_], Xh[m_], color=pk.INK2, lw=0.7); axs[0].set_title("Ham spektrum", fontsize=9)
    f_w, X_w = br.envelope_spectrum(br.bandpass(x, FS, *band), FS)
    axs[1].plot(f_w[f_w < 500], X_w[f_w < 500], color=pk.S1, lw=0.8); axs[1].set_title("Zarf – kurtosis bandı (CPW yok)", fontsize=9)
    xw = br.prewhiten(x); band_w, kmax_w, grid_w = br.kurtosis_band(xw, FS)
    f_e, X_e = br.envelope_spectrum(br.bandpass(xw, FS, *band_w), FS)
    axs[2].plot(f_e[f_e < 500], X_e[f_e < 500], color=pk.S3, lw=0.8); axs[2].set_title("CPW + kurtosis bandı", fontsize=9)
    for a_ in axs:
        for h in (1, 2, 3):
            a_.axvline(h * F["BPFO"], color=pk.CRIT, ls="--", lw=0.7)
        a_.set_xlabel("Frekans [Hz]"); a_.set_yticks([])
    axs[2].text(F["BPFO"] + 6, X_e[f_e < 500].max() * 0.9, f"BPFO = {F['BPFO']:.1f} Hz".replace(".", ","), fontsize=7.5, color=pk.CRIT)
    figs["envelope"] = pk.save(fig, FIG / "02_zarf_spektrumu.png")

    fig, ax = plt.subplots(figsize=(6.0, 2.6))
    for wi, w in enumerate((500, 1000, 2000)):
        g = [(fc, k) for (ww, fc, k) in grid_w if ww == w]
        fcs = np.array([a for a, _ in g]); ks = np.array([b_ for _, b_ in g])
        ax.scatter(fcs, np.full_like(fcs, wi), c=ks, cmap=pk.SEQ, s=60, marker="s", vmin=0, vmax=kmax_w)
    ax.axvline(f_res, color=pk.CRIT, ls="--", lw=0.9, label="Gerçek rezonans")
    ax.set_yticks([0, 1, 2]); ax.set_yticklabels(["500 Hz", "1000 Hz", "2000 Hz"]); ax.set_ylabel("Bant genişliği")
    ax.set_xlabel("Bant merkezi [Hz]"); ax.legend(fontsize=7.5, loc="upper left"); ax.set_title("Kurtogram, CPW sonrası (koyu = yüksek basıklık)")
    ax.set_ylim(-0.6, 2.6)
    figs["kurtogram"] = pk.save(fig, FIG / "03_kurtogram.png")

    figs["accuracy"] = plot_accuracy(ACC)

    fig, ax = plt.subplots(figsize=(4.4, 3.4))
    cm = CONF["disli"]["cpw"]
    ax.imshow(cm, cmap=pk.SEQ); ax.grid(False)
    for i in range(4):
        for j in range(4):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", color="white" if cm[i, j] > cm.max() * 0.55 else pk.INK, fontsize=9)
    ax.set_xticks(range(4)); ax.set_xticklabels(CLASSES, rotation=30, fontsize=7.5); ax.set_yticks(range(4)); ax.set_yticklabels(CLASSES, fontsize=7.5)
    ax.set_xlabel("Tahmin"); ax.set_ylabel("Gerçek"); ax.set_title("Karışıklık (CPW + kurtosis, −10 dB, dişli gir.)", fontsize=8.5)
    figs["confusion"] = pk.save(fig, FIG / "05_karisiklik.png")

    i10 = SNRS.index(-10.0)
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "fs": FS, "fr": FR, "rpm": FR * 60, "bearing": br.Bearing().__dict__, "freqs": br.Bearing().freqs(FR),
        "classes": CLASSES, "snrs": SNRS, "n_per": N_PER, "n_cal": N_CAL, "wide_band": WIDE, "methods": METHODS,
        "scenarios": SCEN_NAMES, "interf_db": SCEN["disli"], "thresholds": THR, "accuracy": ACC,
        "snr_90": {sk: {m: snr_at(sk, m) for m in METHODS} for sk in SCEN},
        "acc_at_m10": {sk: {m: ACC[sk][m][i10] for m in METHODS} for sk in SCEN},
        "confusion_m10": {sk: {m: c.tolist() for m, c in CONF[sk].items()} for sk in SCEN},
        "band_hit_rate": HIT, "example": {"f_res": f_res, "band_kurt": list(band), "band_cpw": list(band_w), "kurtosis_cpw": float(kmax_w)},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
