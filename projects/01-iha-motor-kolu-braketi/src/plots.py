"""Statik PNG grafikler (dataviz standardı: sabit sıralı kategorik renk, tek eksen, ince işaretler)."""
from __future__ import annotations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np

S1, S2, S3 = "#257de0", "#f47230", "#00b894"       # kategorik slot 1-3
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
SEQ = LinearSegmentedColormap.from_list("seq_blue", BLUE_RAMP)
DPI = 200

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK, "axes.titlesize": 10.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
})


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
    return path


def mass_comparison(results, path):
    keys = list(results)
    names = [results[k]["name"] for k in keys]
    mT = [results[k]["T"]["mass_g"] for k in keys]
    mR = [results[k]["rect"]["mass_g"] for k in keys]
    x = np.arange(len(keys)); bw = 0.36
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    b1 = ax.bar(x - bw / 2 - 0.01, mR, bw, color=S2, label="Dolu dikdörtgen kesit (referans)")
    b2 = ax.bar(x + bw / 2 + 0.01, mT, bw, color=S1, label="Optimize T kesit")
    for bars in (b1, b2):
        for r in bars:
            ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 0.5, f"{r.get_height():.1f} g",
                    ha="center", va="bottom", color=INK, fontsize=8)
    for i, k in enumerate(keys):
        ax.text(x[i], max(mT[i], mR[i]) + 4.5, f"−%{results[k]['reduction_pct']:.0f}", ha="center",
                color=INK, fontsize=9, fontweight="bold")
    ax.set_xticks(x, names); ax.set_ylabel("Parça kütlesi [g]")
    ax.set_ylim(0, max(mR + mT) * 1.3); ax.grid(axis="x", visible=False)
    ax.set_title("Aynı kısıtlar altında minimum kütle (FEM ile doğrulanmış tasarımlar)", loc="left")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def mass_breakdown(results, path):
    keys = list(results)
    parts = [("beam", "Kol", S1), ("pad", "Motor tablası", S2), ("root", "Kök bloğu", S3)]
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    y = np.arange(len(keys))
    left = np.zeros(len(keys))
    for key, label, c in parts:
        v = np.array([results[k]["T"]["mass_parts_g"][key] for k in keys])
        ax.barh(y, v, left=left, color=c, label=label, edgecolor="white", linewidth=1.5, height=0.55)
        for i, (l0, vi) in enumerate(zip(left, v)):
            if vi > 2.0:
                ax.text(l0 + vi / 2, y[i], f"{vi:.1f}", ha="center", va="center", color="white", fontsize=8)
        left += v
    ax.set_yticks(y, [results[k]["name"] for k in keys]); ax.invert_yaxis()
    ax.set_xlabel("Kütle [g]"); ax.grid(axis="y", visible=False)
    ax.set_title("Optimize T kesit braketlerin kütle dağılımı", loc="left")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.3), fontsize=8)
    return _save(fig, path)


def frequency_sweep(rows, mat_name, f_design, path):
    f = [r["f1_min"] for r in rows]
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    ax.plot(f, [r["rect"] for r in rows], color=S2, lw=2, marker="o", ms=4, label="Dolu dikdörtgen")
    ax.plot(f, [r["T"] for r in rows], color=S1, lw=2, marker="o", ms=4, label="T kesit")
    ax.axvline(f_design, color=INK2, lw=1, ls="--")
    ax.text(f_design, ax.get_ylim()[1] * 0.97, f" tasarım şartı {f_design:.0f} Hz", color=INK2, va="top", fontsize=8)
    ax.set_xlabel("Birinci doğal frekans alt sınırı f₁,min [Hz]"); ax.set_ylabel("Minimum kütle [g]")
    ax.set_title(f"Rijitlik şartı ↔ kütle ödünleşimi ({mat_name}, kalibre model)", loc="left")
    ax.legend(loc="upper left", fontsize=8)
    return _save(fig, path)


def convergence(rows, analytic, path):
    n = [r["n_dofs"] / 1e3 for r in rows]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.0))
    axs[0].plot(n, [r["tilt_mag_deg"] for r in rows], color=S1, lw=2, marker="o", ms=5)
    axs[0].set_xlabel("Serbestlik derecesi [×10³]"); axs[0].set_ylabel("Motor eğilmesi [°]")
    axs[0].set_title("Ağ yakınsaması – eğilme", loc="left")
    axs[1].plot(n, [r["sigma_xx_mid_bottom_MPa"] for r in rows], color=S1, lw=2, marker="o", ms=5, label="FEM")
    axs[1].axhline(analytic, color=S2, lw=2, label="Kiriş teorisi")
    axs[1].set_xlabel("Serbestlik derecesi [×10³]"); axs[1].set_ylabel("σxx, orta kesit alt lif [MPa]")
    axs[1].set_title("Ağ yakınsaması – orta kesit gerilmesi", loc="left")
    axs[0].set_ylim(0, max(r["tilt_mag_deg"] for r in rows) * 1.25)
    axs[1].set_ylim(0, max(analytic, max(r["sigma_xx_mid_bottom_MPa"] for r in rows)) * 1.25)
    axs[1].legend(fontsize=8, loc="lower right")
    return _save(fig, path)


def deflection_line(xs, fem_uz, an_uz, path, mat_name):
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    ax.plot(xs, an_uz, color=S2, lw=2, label="Kiriş teorisi (ideal ankastre)")
    ax.plot(xs, fem_uz, color=S1, lw=2, marker="o", ms=4, label="3D FEM (P2 tetra)")
    ax.set_xlabel("Kök yüzeyinden uzaklık x [mm]"); ax.set_ylabel("Düşey çökme u_z [mm]")
    ax.set_title(f"Kol ekseni boyunca çökme – {mat_name}, tasarım yükü", loc="left")
    ax.legend(fontsize=8, loc="upper left")
    return _save(fig, path)


def _light(normals, base_rgb):
    L = np.array([0.4, -0.6, 0.7]); L /= np.linalg.norm(L)
    k = 0.35 + 0.65 * np.clip(np.abs(normals @ L), 0, 1)
    return np.clip(np.outer(k, base_rgb), 0, 1)


def _equal(ax, pts):
    lo, hi = pts.min(0), pts.max(0)
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1]); ax.set_zlim(lo[2], hi[2])
    ax.set_box_aspect(hi - lo, zoom=1.12)   # gerçek oranlar, sıkı çerçeve
    ax.set_axis_off()


def render_stl(stl_path, path, title, color=S1, elev=24, azim=-58):
    import trimesh
    m = trimesh.load(stl_path)
    rgb = matplotlib.colors.to_rgb(color)
    fig = plt.figure(figsize=(6.4, 4.0))
    ax = fig.add_subplot(111, projection="3d")
    pc = Poly3DCollection(m.triangles, facecolors=_light(m.face_normals, rgb), edgecolors="none")
    ax.add_collection3d(pc); _equal(ax, m.vertices); ax.view_init(elev, azim)
    ax.set_title(title, loc="left", color=INK)
    fig.subplots_adjust(0, 0, 1, 0.92)
    fig.savefig(path, dpi=DPI, facecolor="white"); plt.close(fig)
    return path


def render_fem(field, path, title, vmax=None, scale=None, elev=24, azim=-58):
    mesh, vm, u = field["mesh"], field["vm_nodal"], field["u_nodal"]
    bf = mesh.boundary_facets()
    tri = mesh.facets[:, bf].T
    umax = np.abs(u).max()
    scale = scale or 8.0 / umax
    P = (mesh.p + scale * u).T
    tris = P[tri]
    val = vm[tri].mean(1)
    vmax = vmax or np.percentile(val, 99.5)
    fig = plt.figure(figsize=(6.6, 4.2))
    ax = fig.add_axes([0.0, 0.0, 0.86, 0.86 if title else 1.0], projection="3d")
    cols = SEQ(np.clip(val / vmax, 0, 1))
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    shade = (0.55 + 0.45 * np.abs(n @ (np.array([0.4, -0.6, 0.7]) / np.linalg.norm([0.4, -0.6, 0.7]))))[:, None]
    cols[:, :3] *= shade
    ax.add_collection3d(Poly3DCollection(tris, facecolors=cols, edgecolors="none"))
    _equal(ax, P); ax.view_init(elev, azim)
    sm = plt.cm.ScalarMappable(cmap=SEQ, norm=plt.Normalize(0, vmax))
    cax = fig.add_axes([0.88, 0.2, 0.025, 0.55])
    cb = fig.colorbar(sm, cax=cax); cb.set_label("von Mises [MPa]", color=INK2)
    if title:
        fig.text(0.02, 0.97, title, color=INK, fontsize=10.5, va="top")
        fig.text(0.02, 0.91, f"Şekil değiştirme ×{scale:.0f} büyütüldü · renk ölçeği %99,5 dilimde kırpıldı "
                 "(tepe değer radyussuz kök köşesinde)", color=INK2, fontsize=8, va="top")
    fig.savefig(path, dpi=DPI, facecolor="white"); plt.close(fig)
    return path


def calibration_history(hist, path, mat_name):
    it = [h["iter"] for h in hist]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
    axs[0].plot(it, [h["acceptance"]["tilt_deg"] for h in hist], color=S1, lw=2, marker="o", ms=5)
    axs[0].axhline(1.0, color=INK2, ls="--", lw=1); axs[0].set_ylabel("FEM motor eğilmesi [°]")
    axs[1].plot(it, [h["mass_g_cad"] for h in hist], color=S1, lw=2, marker="o", ms=5)
    axs[1].set_ylabel("CAD kütlesi [g]")
    for a in axs:
        a.set_xlabel("Kalibrasyon iterasyonu"); a.set_xticks(it)
    axs[0].set_title(f"Analitik ↔ FEM döngüsü ({mat_name})", loc="left")
    return _save(fig, path)
