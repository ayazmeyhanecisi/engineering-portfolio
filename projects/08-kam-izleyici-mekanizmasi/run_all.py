"""Kam tasarımı: hareket yasası karşılaştırması → en küçük kam (taban dairesi + kaçıklık) → yay/sıçrama → CAD."""
from __future__ import annotations
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import cam  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
PROG = cam.Program()
RR = 8.0                 # makara yarıçapı, mm (varsayım)
M_F = 0.25               # izleyici + makara + yay eşdeğer kütlesi, kg (varsayım)
PRE = 5.0                # yay ön sıkışması, mm
PHI_MAX = 30.0
NAMES = {"basit_harmonik": "Basit harmonik", "sikloidal": "Sikloidal", "polinom_345": "3-4-5 polinom", "polinom_4567": "4-5-6-7 polinom"}
COL = dict(zip(cam.LAWS, (pk.S2, pk.S1, pk.S3, pk.S4)))


def k_required(lawname, rpm, margin_N=10.0):
    """Verilen devirde F_c ≥ margin sağlayan en küçük yay katsayısı (ön sıkışma PRE mm)."""
    prog = cam.Program(rpm=rpm)
    f = lambda k: np.min(cam.spring_check(prog, lawname, M_F, k, k * PRE)[1]) - margin_N
    return brentq(f, 1e-3, 1e3)


def jump_rpm(lawname, k):
    f = lambda rpm: np.min(cam.spring_check(cam.Program(rpm=rpm), lawname, M_F, k, k * PRE)[1])
    return brentq(f, 10, 5000)


def main():
    t0 = time.time()
    laws = {}
    for nm in cam.LAWS:
        th, s, v, a, j = cam.motion(PROG, nm)
        V, A, J = cam.time_derivs(PROG, v, a, j)
        e_grid = sorted(np.arange(-12, 12.01, 1.0), key=abs)   # eşitlikte küçük |e| tercih edilir
        best = None
        for e in e_grid:
            r = cam.min_base_radius(PROG, nm, RR, e, PHI_MAX)
            if r and (best is None or r[0] < best["Rb"]):
                best = {"e": float(e), "Rb": r[0], "phi_max": r[1], "rho_min": r[2]}
        r0 = cam.min_base_radius(PROG, nm, RR, 0.0, PHI_MAX)
        laws[nm] = {"v_max": float(np.abs(V).max()), "a_max": float(np.abs(A).max()), "a_min": float(A.min()),
                    "j_max": float(np.abs(J).max()), "jerk_infinite": nm == "basit_harmonik",
                    "Rb_e0": r0[0], "best": best}
    print("yasalar", time.time() - t0)

    # tasarım: sikloidal – uçlarda sıfır ivme, sonlu sarsıntı (hızlı kamlarda önerilen); kıyas için diğerleri
    SEL = "sikloidal"
    k_sel = k_required(SEL, PROG.rpm)
    jumps = {nm: jump_rpm(nm, k_sel) for nm in cam.LAWS}
    b = laws[SEL]["best"]
    th, s, v, a, j = cam.motion(PROG, SEL)
    x, y = cam.pitch_curve(b["Rb"], RR, b["e"], th, s)
    cx, cy = cam.cam_profile(x, y, RR)
    phi = np.degrees(cam.pressure_angle(b["Rb"], RR, b["e"], s, v))
    _, Fc = cam.spring_check(PROG, SEL, M_F, k_sel, k_sel * PRE)
    print("seçim", b, k_sel, jumps)

    # CAD
    import cadquery as cq
    pts = list(zip(cx[::4], cy[::4]))
    body = cq.Workplane("XY").spline(pts, periodic=True).close().extrude(12).faces(">Z").workplane().hole(12)
    (ROOT / "outputs" / "cad").mkdir(parents=True, exist_ok=True)
    cq.exporters.export(body, str(ROOT / "outputs" / "cad" / "kam.step"))
    cq.exporters.export(body, str(ROOT / "outputs" / "cad" / "kam.stl"), tolerance=0.02)
    np.savetxt(ROOT / "outputs" / "cad" / "kam_profili_xy.csv", np.c_[cx, cy], delimiter=",", header="x_mm,y_mm", comments="", fmt="%.4f")

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(4, 1, figsize=(6.6, 6.2), sharex=True)
    for nm in cam.LAWS:
        th_, s_, v_, a_, j_ = cam.motion(PROG, nm)
        V, A, J = cam.time_derivs(PROG, v_, a_, j_)
        d = np.degrees(th_)
        axs[0].plot(d, s_, color=COL[nm], lw=1.4, label=NAMES[nm])
        axs[1].plot(d, V, color=COL[nm], lw=1.4); axs[2].plot(d, A, color=COL[nm], lw=1.4)
        J = np.where(np.abs(np.diff(np.r_[a_, a_[0]])) > 1, np.nan, J)
        axs[3].plot(d, J, color=COL[nm], lw=1.4)
    for ax, lab in zip(axs, ("s [mm]", "v [m/s]", "a [m/s²]", "j [m/s³]")):
        ax.set_ylabel(lab)
    axs[0].legend(fontsize=7.5, ncol=4, loc="upper right"); axs[-1].set_xlabel("Kam açısı θ [°]")
    axs[0].set_title(f"SVAJ diyagramı ({PROG.h:g} mm strok, {PROG.rpm:g} dev/dk) – basit harmonikte ivme sıçraması = sonsuz sarsıntı")
    figs["svaj"] = pk.save(fig, FIG / "01_svaj.png")

    fig, ax = plt.subplots(figsize=(5.2, 5.0))
    sc = ax.scatter(x, y, c=np.abs(phi), s=2, cmap=pk.SEQ, vmin=0, vmax=PHI_MAX)
    ax.fill(cx, cy, color=pk.S1, alpha=0.18, lw=0)
    ax.plot(cx, cy, color=pk.S1, lw=1.6, label="Kam profili")
    ax.add_patch(plt.Circle((0, 0), b["Rb"], fill=False, ls=":", color=pk.INK2, lw=1))
    ax.add_patch(plt.Circle((0, 0), 6, color=pk.INK))
    ax.set_aspect("equal"); ax.grid(False); ax.set_xticks([]); ax.set_yticks([])
    for s_ in ax.spines.values():
        s_.set_visible(False)
    cb = fig.colorbar(sc, ax=ax, shrink=0.7); cb.set_label("|basınç açısı| [°] (asal eğri)", color=pk.INK2)
    ax.set_title(f"{NAMES[SEL]} kam: R_b = {b['Rb']:g} mm, e = {b['e']:g} mm")
    figs["profile"] = pk.save(fig, FIG / "02_kam_profili.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    xi = np.arange(4)
    ax.bar(xi, [laws[n]["best"]["Rb"] for n in cam.LAWS], 0.55, color=[COL[n] for n in cam.LAWS])
    for i, n in enumerate(cam.LAWS):
        ax.text(i, laws[n]["best"]["Rb"], f"{laws[n]['best']['Rb']:g} mm", ha="center", va="bottom", fontsize=8, color=pk.INK)
    ax.set_xticks(xi, [NAMES[n] for n in cam.LAWS]); ax.set_ylabel("En küçük taban dairesi R_b [mm]")
    ax.grid(axis="x", visible=False)
    ax.set_title(f"Basınç açısı ≤ {PHI_MAX:g}° ve eğrilik şartıyla en küçük kam")
    figs["rb"] = pk.save(fig, FIG / "03_taban_dairesi.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    axs[0].plot(np.degrees(th), Fc, color=pk.S1); axs[0].axhline(0, color=pk.CRIT, lw=1)
    axs[0].set_xlabel("θ [°]"); axs[0].set_ylabel("Temas kuvveti [N]"); axs[0].set_title(f"{NAMES[SEL]}, k = {k_sel:.2f} N/mm".replace(".", ","))
    axs[1].bar([NAMES[n].replace(" polinom", "\npolinom") for n in cam.LAWS], [jumps[n] for n in cam.LAWS], color=[COL[n] for n in cam.LAWS], width=0.55)
    axs[1].axhline(PROG.rpm, color=pk.INK, ls="--", lw=1); axs[1].set_ylabel("Sıçrama devri [dev/dk]")
    axs[1].set_title("Aynı yayla sıçrama başlangıcı"); axs[1].grid(axis="x", visible=False); axs[1].tick_params(axis="x", labelsize=7.5)
    figs["jump"] = pk.save(fig, FIG / "04_sicrama.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "program": {"h": PROG.h, "rise_deg": 120, "dwell_top_deg": 60, "return_deg": 120,
                                                                  "rpm": PROG.rpm}, "Rr": RR, "m_follower": M_F, "preload_mm": PRE,
        "phi_max": PHI_MAX, "laws": laws, "selected": SEL, "design": b, "k_N_per_mm": k_sel, "jump_rpm": jumps,
        "Fc_min": float(Fc.min()), "Fc_max": float(Fc.max()),
        "rb_saving_offset_pct": 100 * (1 - b["Rb"] / laws[SEL]["Rb_e0"]),
        "cad": {"step": "outputs/cad/kam.step", "csv": "outputs/cad/kam_profili_xy.csv"},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
