"""Düz dişli kademesi: ayrık tam tarama (modül × diş sayısı × diş genişliği × sertlik) → en hafif uygun çift, CAD, grafikler."""
from __future__ import annotations
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import gear as g  # noqa: E402
import gear_cad as gc  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
DUTY = g.Duty()
HBS = [200, 250, 300, 350]


def search(duty, hbs=HBS):
    rows = []
    for HB in hbs:
        mat = g.Material(f"Çelik {HB} HB", HB)
        for m in g.MODULES:
            for z1 in range(17, 31):
                z2 = int(round(duty.ratio * z1))
                if abs(z2 / z1 - duty.ratio) / duty.ratio > duty.ratio_tol:
                    continue
                for k in range(6, 17):          # F = k·m (ön tasarım kuralı 8–16 m aralığını kapsar)
                    r = g.analyse(m, z1, z2, k * m, duty, mat, mat)
                    r["HB"] = HB; r["k"] = k
                    rows.append(r)
    return rows


def main():
    t0 = time.time()
    rows = search(DUTY)
    ok = [r for r in rows if r["ok"]]
    best = min(ok, key=lambda r: r["mass_kg"])
    # Referans tasarım: el kitabı kuralı z1 = 20, F = 10m, 200 HB, uygun olan en küçük modül
    ref = min((r for r in ok if r["z1"] == 20 and r["k"] == 10 and r["HB"] == 200), key=lambda r: r["m"])
    best_by_hb = {HB: min((r for r in ok if r["HB"] == HB), key=lambda r: r["mass_kg"]) for HB in HBS}
    print("en iyi", {k: best[k] for k in ("m", "z1", "z2", "F", "HB", "mass_kg", "SF", "SH")}, "ref", ref["m"], ref["mass_kg"])

    # Pareto: kütle ↔ eksenler arası mesafe
    pts = sorted(ok, key=lambda r: r["a"])
    pareto = []; mmin = np.inf
    for r in pts:
        if r["mass_kg"] < mmin - 1e-12:
            pareto.append(r); mmin = r["mass_kg"]

    # CAD
    cad_p = gc.build(best["m"], best["z1"], best["F"], bore=max(10.0, round(best["d1"] * 0.35)), out_dir=ROOT / "outputs" / "cad", name="pinyon")
    cad_g = gc.build(best["m"], best["z2"], best["F"], bore=max(20.0, round(best["d2"] * 0.2)), out_dir=ROOT / "outputs" / "cad", name="disli")
    mass_cad = (cad_p["volume_mm3"] + cad_g["volume_mm3"]) * 7.85e-6

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    for HB, col in zip(HBS, (pk.S1, pk.S2, pk.S3, pk.S4)):
        rr = [r for r in ok if r["HB"] == HB]
        ax.scatter([r["a"] for r in rr], [r["mass_kg"] for r in rr], s=6, color=col, alpha=0.35, lw=0, label=f"{HB} HB")
    ax.plot([r["a"] for r in pareto], [r["mass_kg"] for r in pareto], color=pk.INK, lw=1.5, label="Pareto sınırı")
    ax.plot(best["a"], best["mass_kg"], marker="*", ms=15, color=pk.S4, mec=pk.INK, ls="none")
    ax.plot(ref["a"], ref["mass_kg"], marker="o", ms=9, color=pk.CRIT, mec="white", ls="none", label="El kitabı referansı")
    ax.set_xlabel("Eksenler arası mesafe a [mm]"); ax.set_ylabel("Dişli çifti kütlesi [kg] (dolu disk)")
    ax.set_yscale("log"); ax.legend(fontsize=7.5, ncol=2, markerscale=2)
    ax.set_title(f"Uygun tasarımlar ({len(ok)} / {len(rows)}): kütle ↔ boyut")
    figs["pareto"] = pk.save(fig, FIG / "01_pareto.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    hb = list(best_by_hb); ms = [best_by_hb[h]["mass_kg"] for h in hb]
    ax.bar([f"{h} HB" for h in hb], ms, color=pk.S1, width=0.55)
    for i, h in enumerate(hb):
        b = best_by_hb[h]
        ax.text(i, ms[i], f"m{b['m']:g} · z{b['z1']}/{b['z2']} · F{b['F']:g}", ha="center", va="bottom", fontsize=7.5, color=pk.INK)
    ax.set_ylabel("En hafif uygun çift [kg]"); ax.grid(axis="x", visible=False)
    ax.set_title("Malzeme sertliğinin etkisi: daha sert çelik → daha küçük dişli")
    figs["hb"] = pk.save(fig, FIG / "02_sertlik.png")

    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    P1 = np.array(gc.involute_profile(best["m"], best["z1"])); P2 = np.array(gc.involute_profile(best["m"], best["z2"]))
    a = best["a"]
    rot = np.pi / best["z2"]   # dişlerin kavrama için yarım hatve döndürülmesi
    R = np.array([[np.cos(rot), -np.sin(rot)], [np.sin(rot), np.cos(rot)]])
    P2r = P2 @ R.T + np.array([a, 0])
    ax.fill(P1[:, 0], P1[:, 1], color=pk.S1, alpha=0.85, lw=0)
    ax.fill(P2r[:, 0], P2r[:, 1], color=pk.S2, alpha=0.85, lw=0)
    ax.set_aspect("equal"); ax.set_xlim(-best["d1"] * 0.7, a - best["d2"] * 0.15); ax.set_ylim(-best["d1"] * 0.75, best["d1"] * 0.75)
    ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"Seçilen çift: m = {best['m']:g} mm, z = {best['z1']}/{best['z2']} (kavrama bölgesi)")
    figs["mesh"] = pk.save(fig, FIG / "03_kavrama.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    labels = ["Eğilme – pinyon", "Eğilme – dişli", "Temas – pinyon", "Temas – dişli"]
    for k, (d, col) in enumerate(((ref, pk.CRIT), (best, pk.S1))):
        vals = [d["SF1"], d["SF2"], d["SH1"], d["SH2"]]
        ax.bar(np.arange(4) + (k - 0.5) * 0.38, vals, 0.36, color=col, label="Referans" if k == 0 else "Optimum")
    ax.axhline(DUTY.SF_min, color=pk.INK, ls="--", lw=1); ax.axhline(DUTY.SH_min, color=pk.INK2, ls=":", lw=1)
    ax.set_xticks(range(4), labels); ax.set_ylabel("Emniyet katsayısı"); ax.legend(fontsize=8); ax.grid(axis="x", visible=False)
    ax.set_title(f"Emniyet katsayıları (kesikli: S_F ≥ {DUTY.SF_min}, noktalı: S_H ≥ {DUTY.SH_min})")
    figs["sf"] = pk.save(fig, FIG / "04_emniyet.png")

    keep = ("m", "z1", "z2", "F", "HB", "d1", "d2", "a", "V", "Wt", "Kv", "Km", "ratio", "sigma_b1", "sigma_b2", "sigma_c",
            "SF1", "SF2", "SH1", "SH2", "SF", "SH", "mass_kg")
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "duty": asdict(DUTY), "hb_options": HBS, "modules": g.MODULES,
        "n_designs": len(rows), "n_feasible": len(ok),
        "best": {k: best[k] for k in keep}, "reference": {k: ref[k] for k in keep},
        "mass_saving_vs_ref_pct": 100 * (1 - best["mass_kg"] / ref["mass_kg"]),
        "center_distance_change_pct": 100 * (best["a"] / ref["a"] - 1),
        "best_by_hb": {str(h): {k: v[k] for k in keep} for h, v in best_by_hb.items()},
        "governing": "temas" if best["SH"] / DUTY.SH_min < best["SF"] / DUTY.SF_min else "eğilme",
        "cad": {"pinion_step": "outputs/cad/pinyon.step", "gear_step": "outputs/cad/disli.step", "mass_cad_kg": mass_cad,
                "bore_p": max(10.0, round(best["d1"] * 0.35)), "bore_g": max(20.0, round(best["d2"] * 0.2))},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
