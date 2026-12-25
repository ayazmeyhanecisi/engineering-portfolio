"""Hat dengeleme (RPW · LCR · MILP) + DES: değişkenlik, arıza, ara stok boyutu, darboğaz."""
from __future__ import annotations
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import line as ln  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
SHIFT_S = 7.5 * 3600            # net vardiya süresi
DEMAND = 380                    # adet / vardiya
TAKT = SHIFT_S / DEMAND
CV_TASK = 0.25                  # el işçiliği görevlerinin değişkenlik katsayısı
CV_AUTO = 0.05                  # test görevleri (makine)
AUTO = {14, 16}
MTBF, MTTR = 2 * 3600.0, 6 * 60.0          # test istasyonu arızası (temsilî)
REPS = 100
BUFS = [0, 1, 2, 3, 4, 6, 8]


def stations_from(balance):
    t = ln.times(); out = []
    for s in balance:
        mean = sum(t[i] for i in s)
        var = sum((t[i] * (CV_AUTO if i in AUTO else CV_TASK)) ** 2 for i in s)
        has_auto = any(i in AUTO for i in s)
        out.append(ln.Station(mean, math.sqrt(var) / mean, MTBF if has_auto else math.inf, MTTR if has_auto else 0.0))
    return out


def run_reps(sts, B, reps=REPS, T_end=SHIFT_S + 3600, warmup=3600):
    rs = [ln.simulate_line(sts, [B] * (len(sts) - 1), T_end=T_end, warmup=warmup, seed=100 + r) for r in range(reps)]
    th = np.array([r["throughput_h"] * SHIFT_S / 3600 for r in rs])          # adet / vardiya
    return th, rs


def main():
    t0 = time.time()
    tw = ln.times()
    total = sum(tw.values())
    # ---- 1) dengeleme karşılaştırması: takt süresine göre istasyon sayısı
    takts = list(range(30, 101, 5))
    cmp = {"lb": [], "rpw": [], "lcr": [], "exact": []}
    for c in takts:
        cmp["lb"].append(ln.lower_bound(c))
        cmp["rpw"].append(len(ln.rpw(c)[0])); cmp["lcr"].append(len(ln.lcr(c)))
        cmp["exact"].append(len(ln.exact(c, time_limit=30)[0]))
    print("cmp", cmp, round(time.time() - t0, 1))
    # ---- 2) tasarım takt süresinde
    # SALBP-2: takt dengesindeki istasyon sayısıyla ulaşılabilecek en küçük çevrim süresi (tam sayı saniye taraması + MILP olurluk)
    m1 = len(ln.exact(TAKT)[0])
    PLAN = next(float(c) for c in range(math.ceil(total / m1), int(TAKT) + 1) if len(ln.exact(float(c), time_limit=30)[0]) <= m1)
    bal = {"rpw": ln.rpw(TAKT)[0], "lcr": ln.lcr(TAKT), "exact": ln.exact(TAKT)[0], "plan": ln.exact(PLAN)[0]}
    M = {k: ln.metrics(v, PLAN if k == "plan" else TAKT) for k, v in bal.items()}
    print("design", {k: (m["stations"], round(m["efficiency"], 3), round(m["max_load"], 1)) for k, m in M.items()}, round(time.time() - t0, 1))
    # ---- 3) DES: ara stok boyutu (tam çözüm dengesi ve RPW dengesi)
    des = {}
    for key in ("exact", "plan"):
        sts = stations_from(bal[key])
        det_cap = SHIFT_S / max(s.mean for s in sts)
        rows = []
        for B in BUFS:
            th, rs = run_reps(sts, B)
            rows.append({"B": B, "mean": float(th.mean()), "lo": float(np.percentile(th, 10)), "min": float(th.min()),
                         "p_meet": float(np.mean(th >= DEMAND))})
        des[key] = {"det_capacity": det_cap, "rows": rows, "station_means": [s.mean for s in sts], "station_cv": [s.cv for s in sts],
                    "has_fail": [math.isfinite(s.mtbf) for s in sts]}
        print("des", key, [(r["B"], round(r["mean"], 1), r["p_meet"]) for r in rows], round(time.time() - t0, 1))
    # değişkenlik ayrıştırması (takt dengesi, B = 2): deterministik / yalnız değişkenlik / yalnız arıza / ikisi
    sts = stations_from(bal["exact"])
    variants = {
        "Deterministik": [ln.Station(s.mean, 0.0) for s in sts],
        "Yalnız süre değişkenliği": [ln.Station(s.mean, s.cv) for s in sts],
        "Yalnız arıza": [ln.Station(s.mean, 0.0, s.mtbf, s.mttr) for s in sts],
        "Değişkenlik + arıza": sts,
    }
    decomp = {k: float(run_reps(v, 2)[0].mean()) for k, v in variants.items()}
    B_need = {k: next((r["B"] for r in des[k]["rows"] if r["p_meet"] >= 0.9), None) for k in des}
    B_bn = B_need["plan"] if B_need["plan"] is not None else 2
    sts_p = stations_from(bal["plan"])
    _, rs = run_reps(sts_p, B_bn)
    frac = np.mean([np.array(r["state_frac"]) for r in rs], axis=0)
    print("decomp", decomp, "B_need", B_need, round(time.time() - t0, 1))
    # adil karşılaştırma: modelde arıza istasyon başına sayılıyor. SALBP-1'de iki test görevi ayrı istasyonlarda
    # (2 arızalı istasyon), SALBP-2'de aynı istasyonda (1). SALBP-2'de de 2 istasyon arızalı olsaydı kazanç ne olurdu?
    sts_f = list(stations_from(bal["plan"]))
    s6 = sts_f[5]; sts_f[5] = ln.Station(s6.mean, s6.cv, MTBF, MTTR)
    th_f, _ = run_reps(sts_f, 2)
    e2m = des["exact"]["rows"][BUFS.index(2)]["mean"]
    fair = {"plan_2fail_B2_mean": float(th_f.mean()), "plan_2fail_B2_p_meet": float(np.mean(th_f >= DEMAND)),
            "exact_B2_mean": e2m, "gain_same_failures": float(th_f.mean() / e2m - 1),
            "gain_same_buffer_B1": des["plan"]["rows"][BUFS.index(1)]["mean"] / des["exact"]["rows"][BUFS.index(1)]["mean"] - 1}
    print("fair", fair, round(time.time() - t0, 1))

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.2, 2.9))
    ax.step(takts, cmp["lb"], where="mid", color=pk.INK2, ls=":", label="Alt sınır ⌈Σt / c⌉")
    ax.plot(takts, cmp["lcr"], "s", color=pk.S2, ms=6, label="LCR (en büyük aday)")
    ax.plot(takts, cmp["rpw"], "o", color=pk.S1, ms=5, label="RPW")
    ax.plot(takts, cmp["exact"], "x", color=pk.INK, ms=6, mew=1.6, label="Tam çözüm (MILP)")
    ax.axvline(TAKT, color=pk.CRIT, ls="--", lw=0.9); ax.text(TAKT + 1, max(cmp["lcr"]) * 0.95, f"takt {TAKT:.1f} s".replace(".", ","), fontsize=7.5, color=pk.CRIT)
    ax.set_xlabel("Çevrim (takt) süresi c [s]"); ax.set_ylabel("İstasyon sayısı"); ax.legend(fontsize=7)
    figs["compare"] = pk.save(fig, FIG / "01_dengeleme_karsilastirma.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.6, 2.9), sharey=True)
    for ax, key, title in zip(axs, ("exact", "plan"), ("SALBP-1 (yalnız istasyon sayısı)", f"SALBP-2 (en küçük c = {PLAN:.0f} s)")):
        loads = M[key]["loads"]
        ax.bar(range(1, len(loads) + 1), loads, color=pk.S1 if key == "plan" else pk.S2, width=0.65)
        ax.axhline(TAKT, color=pk.CRIT, ls="--", lw=0.9); ax.axhline(PLAN, color=pk.INK2, ls=":", lw=0.9)
        for i, L in enumerate(loads, 1):
            ax.text(i, L + 1, f"{L:.0f}", ha="center", fontsize=7)
        ax.set_xlabel("İstasyon"); ax.set_title(f"{title}: {len(loads)} ist., en yüklü {max(loads):.0f} s", fontsize=8.5)
    axs[0].set_ylabel("İstasyon yükü [s]")
    figs["loads"] = pk.save(fig, FIG / "02_istasyon_yukleri.png")

    fig, ax = plt.subplots(figsize=(6.2, 3.0))
    for key, col, lab in (("exact", pk.S2, f"SALBP-1 dengesi (en yüklü {M['exact']['max_load']:.0f} s)"), ("plan", pk.S1, f"SALBP-2 dengesi (en yüklü {M['plan']['max_load']:.0f} s)")):
        rows = des[key]["rows"]
        ax.plot([r["B"] for r in rows], [r["mean"] for r in rows], "o-", color=col, label=lab)
        ax.fill_between([r["B"] for r in rows], [r["min"] for r in rows], [r["mean"] for r in rows], color=col, alpha=0.12, lw=0)
    ax.axhline(DEMAND, color=pk.CRIT, ls="--", lw=0.9); ax.text(BUFS[-1], DEMAND + 2, f"talep {DEMAND}", fontsize=7.5, color=pk.CRIT, ha="right")
    ax.set_xlabel("İstasyonlar arası ara stok kapasitesi [adet]"); ax.set_ylabel("Üretim [adet / vardiya]"); ax.legend(fontsize=7, loc="lower right")
    ax.set_title(f"{REPS} tekrar ortalaması (gölge: en kötü vardiyaya kadar)", fontsize=8.5)
    figs["buffer"] = pk.save(fig, FIG / "03_ara_stok.png")

    fig, ax = plt.subplots(figsize=(6.2, 2.8))
    labs = ["İşleme", "Arıza", "Aç (bekliyor)", "Bloke"]; cols = [pk.S1, pk.CRIT, pk.S4, pk.S2]
    left = np.zeros(len(frac))
    for j in range(4):
        ax.barh(range(1, len(frac) + 1), 100 * frac[:, j], left=100 * left, color=cols[j], label=labs[j], height=0.6)
        left += frac[:, j]
    ax.set_yticks(range(1, len(frac) + 1)); ax.set_yticklabels([f"İst. {i}" for i in range(1, len(frac) + 1)]); ax.invert_yaxis()
    ax.set_xlabel("Zaman payı [%]"); ax.legend(fontsize=7, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.22), frameon=False)
    ax.set_title(f"Darboğaz analizi (SALBP-2 dengesi, ara stok {B_bn})", fontsize=8.5)
    figs["bottleneck"] = pk.save(fig, FIG / "04_darbogaz.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "n_tasks": len(tw), "work_content": total, "shift_s": SHIFT_S, "demand": DEMAND, "takt": TAKT,
        "cv_task": CV_TASK, "cv_auto": CV_AUTO, "mtbf": MTBF, "mttr": MTTR, "reps": REPS, "bufs": BUFS,
        "takts": takts, "compare": cmp, "balances": {k: v for k, v in bal.items()}, "metrics": M, "des": des, "decomp": decomp,
        "plan_cycle": PLAN, "m_takt": m1, "state_frac": frac.tolist(), "B_bottleneck": B_bn, "B_need_90": B_need, "fair": fair,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
