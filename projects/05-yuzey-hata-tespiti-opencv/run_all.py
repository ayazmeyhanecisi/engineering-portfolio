"""Sentetik veri → eşik kalibrasyonu (doğrulama kümesi) → sınıflandırma + konum (test kümesi) → sağlamlık → grafikler, results.json."""
from __future__ import annotations
import itertools
import sys
import time
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import synth  # noqa: E402
import pipeline as pl  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support, accuracy_score  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
SEEDS = {"train": 0, "val": 1, "test": 2}
N_PER = {"train": 300, "val": 60, "test": 200}
CL_TR = ["Sağlam", "Çizik", "Kalıntı", "Çatlak", "Yama"]


def loc_metrics(X, y, B, thr, Ms):
    io = {c: [] for c in range(1, 5)}
    for M, img, c, b in zip(Ms, X, y, B):
        if c > 0:
            io[c].append(pl.iou(pl.locate(img, thr, M)[0], b))
    fp = float(np.mean([pl.locate(img, thr, M)[0] is not None for M, img, c in zip(Ms, X, y) if c == 0]))
    return io, fp


def main():
    t0 = time.time()
    data = {k: synth.dataset(N_PER[k], seed=SEEDS[k]) for k in SEEDS}
    print("veri", time.time() - t0)

    # ---- 1. Konum eşiklerini doğrulama kümesinde seç (sağlam görüntülerde yanlış kutu ≤ %5)
    Xv, yv, Bv = data["val"]; Mv = [pl.maps(i) for i in Xv]
    grid = []
    for tb, tr_, tp in itertools.product([4, 5, 6, 7], [6, 8, 10, 12], [4, 5, 6, 8]):
        thr = {"blob": tb, "ridge": tr_, "patch": tp}
        io, fp = loc_metrics(Xv, yv, Bv, thr, Mv)
        grid.append({"thr": thr, "fp": fp, "miou": float(np.mean([np.mean(v) for v in io.values()]))})
    ok = [g for g in grid if g["fp"] <= 0.05]
    best = max(ok, key=lambda g: g["miou"]); THR = best["thr"]
    print("eşik", best, time.time() - t0)

    # ---- 2. Öznitelikler + sınıflandırıcı
    feats = {k: np.array([pl.features(i, THR) for i in data[k][0]]) for k in ("train", "test")}
    print("öznitelik", time.time() - t0)
    rf = RandomForestClassifier(n_estimators=500, random_state=0, n_jobs=-1, class_weight="balanced")
    rf.fit(feats["train"], data["train"][1])
    Xt, yt, Bt = data["test"]
    pred = rf.predict(feats["test"])
    acc = accuracy_score(yt, pred)
    P, Rc, F1, S = precision_recall_fscore_support(yt, pred, labels=range(5), zero_division=0)
    cm = confusion_matrix(yt, pred, labels=range(5))
    # ikili kusur var/yok
    yb, pb = (yt > 0), (pred > 0)
    bin_ = {"recall_defect": float((pb & yb).sum() / yb.sum()), "false_alarm_rate": float((pb & ~yb).sum() / (~yb).sum()),
            "precision_defect": float((pb & yb).sum() / pb.sum())}

    # ---- 3. Konum (test)
    Mt = [pl.maps(i) for i in Xt]
    io, fp_t = loc_metrics(Xt, yt, Bt, THR, Mt)
    loc = {CL_TR[c]: {"mean_iou": float(np.mean(v)), "hit_iou50_pct": 100 * float(np.mean(np.array(v) > 0.5))} for c, v in io.items()}

    # ---- 4. Sağlamlık: kontrast ve gürültü (eğitim aynı, test bozulmuş)
    rob = []
    for contrast, noise in [(1.0, 0.02), (0.7, 0.02), (0.5, 0.02), (1.0, 0.04), (1.0, 0.06)]:
        Xr, yr, _ = synth.dataset(60, seed=10, contrast=contrast, noise=noise)
        pr = rf.predict(np.array([pl.features(i, THR) for i in Xr]))
        rob.append({"contrast": contrast, "noise": noise, "accuracy": float(accuracy_score(yr, pr)),
                    "macro_f1": float(precision_recall_fscore_support(yr, pr, average="macro", zero_division=0)[2])})
    # hız
    tt = time.perf_counter()
    for img in Xt[:100]:
        rf.predict(pl.features(img, THR)[None])
    ms_per_img = (time.perf_counter() - tt) / 100 * 1e3
    print("bitti analiz", time.time() - t0)

    # ---- 5. Grafikler
    figs = {}
    rng = np.random.default_rng(3)
    fig, axs = plt.subplots(2, 5, figsize=(7.6, 3.4))
    for c in range(5):
        idx = rng.choice(np.where(yt == c)[0], 2, replace=False)
        for r, i in enumerate(idx):
            ax = axs[r, c]; ax.imshow(Xt[i], cmap="gray", vmin=0, vmax=255); ax.set_xticks([]); ax.set_yticks([])
            if Bt[i] is not None:
                b = Bt[i]; ax.add_patch(plt.Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, ec=pk.S3, lw=1.2, ls="--"))
            pb_, _ = pl.locate(Xt[i], THR, Mt[i])
            if pb_ is not None:
                ax.add_patch(plt.Rectangle((pb_[0], pb_[1]), pb_[2] - pb_[0], pb_[3] - pb_[1], fill=False, ec=pk.S2, lw=1.4))
            ok_ = pred[i] == yt[i]
            ax.set_xlabel(f"tahmin: {CL_TR[pred[i]]}", fontsize=7.5, color=pk.INK if ok_ else pk.CRIT)
            if r == 0:
                ax.set_title(CL_TR[c], fontsize=9)
            ax.grid(False)
    fig.text(0.5, 0.005, "Sentetik test görüntüleri · kesikli yeşil: gerçek kutu · turuncu: algılanan kutu", ha="center", fontsize=8, color=pk.INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    figs["samples"] = pk.save(fig, FIG / "01_ornekler.png")

    fig, ax = plt.subplots(figsize=(4.6, 3.9))
    cmn = cm / cm.sum(1, keepdims=True)
    ax.imshow(cmn, cmap=pk.SEQ, vmin=0, vmax=1)
    for i in range(5):
        for j in range(5):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=9, color="white" if cmn[i, j] > 0.55 else pk.INK)
    ax.set_xticks(range(5), CL_TR, rotation=30, ha="right"); ax.set_yticks(range(5), CL_TR)
    ax.set_xlabel("Tahmin"); ax.set_ylabel("Gerçek"); ax.grid(False)
    ax.set_title(f"Karışıklık matrisi (test, n = {len(yt)}) · doğruluk %{acc*100:.1f}".replace(".", ","))
    figs["cm"] = pk.save(fig, FIG / "02_karisiklik_matrisi.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    xi = np.arange(5); w = 0.27
    for k, (vals, lab, col) in enumerate(((P, "Kesinlik", pk.S1), (Rc, "Duyarlılık", pk.S2), (F1, "F1", pk.S3))):
        ax.bar(xi + (k - 1) * w, vals, w * 0.92, color=col, label=lab)
    ax.set_xticks(xi, CL_TR); ax.set_ylim(0, 1.05); ax.set_ylabel("Skor"); ax.legend(fontsize=8, ncol=3, loc="lower right")
    ax.set_title("Sınıf bazında başarım (test kümesi)"); ax.grid(axis="x", visible=False)
    figs["prf"] = pk.save(fig, FIG / "03_sinif_basarimi.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
    c_rows = [r for r in rob if r["noise"] == 0.02]; n_rows = [r for r in rob if r["contrast"] == 1.0]
    axs[0].plot([r["contrast"] for r in c_rows], [r["macro_f1"] for r in c_rows], marker="o", color=pk.S1)
    axs[0].set_xlabel("Kusur kontrastı (eğitim = 1,0)"); axs[0].set_ylabel("Makro F1"); axs[0].invert_xaxis(); axs[0].set_ylim(0, 1)
    axs[0].set_title("Daha soluk kusurlar")
    axs[1].plot([r["noise"] for r in n_rows], [r["macro_f1"] for r in n_rows], marker="o", color=pk.S2)
    axs[1].set_xlabel("Sensör gürültüsü σ (eğitim = 0,02)"); axs[1].set_ylim(0, 1); axs[1].set_title("Daha gürültülü kamera")
    figs["robust"] = pk.save(fig, FIG / "04_saglamlik.png")

    imp = rf.feature_importances_; order = np.argsort(imp)[-10:]
    fig, ax = plt.subplots(figsize=(5.6, 3.2))
    ax.barh([pl.FEATURE_NAMES[i] for i in order], imp[order], color=pk.S1, height=0.6)
    ax.set_title("En önemli 10 öznitelik (Random Forest)"); ax.grid(axis="y", visible=False)
    figs["imp"] = pk.save(fig, FIG / "05_oznitelik_onemi.png")

    # örnek veri dışa aktarımı (her sınıftan 5 PNG)
    ex = ROOT / "data" / "ornek_goruntuler"; ex.mkdir(parents=True, exist_ok=True)
    for c in range(5):
        for k, i in enumerate(np.where(yt == c)[0][:5]):
            cv2.imwrite(str(ex / f"{synth.CLASSES[c]}_{k}.png"), Xt[i])

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "n": N_PER, "seeds": SEEDS, "image_px": synth.N, "texture": synth.TEXTURE,
        "threshold": {"selected": THR, "val_fp": best["fp"], "val_miou": best["miou"], "grid_size": len(grid)},
        "classification": {"accuracy": acc, "macro_f1": float(np.mean(F1)),
                           "per_class": {CL_TR[c]: {"precision": float(P[c]), "recall": float(Rc[c]), "f1": float(F1[c]), "n": int(S[c])} for c in range(5)},
                           "confusion": cm.tolist(), "binary": bin_},
        "localization": {"per_class": loc, "false_box_rate_ok_pct": 100 * fp_t,
                         "mean_iou_all": float(np.mean([np.mean(v) for v in io.values()]))},
        "robustness": rob, "ms_per_image": ms_per_img,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s acc={acc:.3f}")


if __name__ == "__main__":
    main()
