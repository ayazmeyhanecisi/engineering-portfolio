"""Basınçlı hava tankı: ASME VIII-1 kalınlıkları ve kafa tipi kütle kıyası → ince/kalın cidar hatası → FEM doğrulaması → silindir–kafa birleşimi."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import vessel as vs  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.tri as mtri  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
P = 2.0            # MPa tasarım basıncı
DI = 1000.0        # mm iç çap
S = 138.0          # MPa, SA-516 Gr.70 izin verilen gerilme (ASME II-D, ≤ 343 °C; temsilî)
E_J = 1.0          # kaynak verimi (tam radyografi)
CA = 1.5           # mm korozyon payı
PLATES = np.array([4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25])
RHO = 7.85e-6      # kg/mm³
L_SHELL = 3000.0   # mm silindir boyu
EMOD, NU = 200e3, 0.3


def plate(t):
    return float(PLATES[np.searchsorted(PLATES, t - 1e-9)])


def main():
    t0 = time.time()
    Ri = DI / 2
    req = {"Silindir": vs.t_cyl(P, Ri + CA, S, E_J), "Yarım küre": vs.t_hemi(P, Ri + CA, S, E_J),
           "2:1 elipsoidal": vs.t_ellip21(P, DI + 2 * CA, S, E_J), "Torisferik": vs.t_toris(P, DI + 2 * CA, S, E_J)}
    nom = {k: plate(v + CA) for k, v in req.items()}
    # kütleler (kafa başına): hacim yaklaşımları – ince kabuk alanı × kalınlık
    Ro = lambda t: Ri + t
    vol = {"Yarım küre": lambda t: 2 / 3 * np.pi * (Ro(t) ** 3 - Ri**3),
           "2:1 elipsoidal": lambda t: 2 / 3 * np.pi * (Ro(t) ** 2 * (Ro(t) / 2 + t) - Ri**2 * Ri / 2),
           "Torisferik": lambda t: (0.9 * np.pi * Ri**2 * 1.0) * t}     # yaklaşık yüzey alanı ≈ 0,9πD²/4·... (aşağıda yorum)
    # Torisferik (L = D, r = 0,06D) iç yüzey alanı ≈ 0,9286 D² (literatür ≈ 0,931 D²); kalınlıkla çarp
    vol["Torisferik"] = lambda t: 0.9286 * DI**2 * t
    head_mass = {k: vol[k](nom[k]) * RHO for k in vol}
    depth = {"Yarım küre": Ri, "2:1 elipsoidal": DI / 4, "Torisferik": 0.1935 * DI}     # iç derinlik (torisferik L=D, r=0,06D)
    shell_mass = np.pi * ((Ri + nom["Silindir"]) ** 2 - Ri**2) * L_SHELL * RHO
    P_hydro = 1.3 * P                                     # UG-99(b), malzeme gerilme oranı = 1
    mawp = S * E_J * (nom["Silindir"] - CA) / (Ri + CA + 0.6 * (nom["Silindir"] - CA))
    print("req", req, "nom", nom, "mass", head_mass, shell_mass, "mawp", mawp)

    # ince cidar hatası (Lamé'ye göre en büyük çevresel gerilme)
    tr_ = np.linspace(0.005, 0.5, 200)
    err_thin = []; err_asme = []
    for x in tr_:
        t = x * Ri
        st_max = vs.lame(P, Ri, Ri + t, np.array([Ri]))[1][0]
        err_thin.append(100 * (vs.thin_hoop(P, Ri, t) / st_max - 1))
        err_asme.append(100 * ((P * (Ri + 0.6 * t) / t) / st_max - 1))    # ASME formülünün ima ettiği gerilme
    err_thin = np.array(err_thin); err_asme = np.array(err_asme)
    x10 = float(tr_[np.argmax(err_thin < -10)])            # ince cidar formülü %10 düşük kalmaya başladığı t/R

    # FEM doğrulama: kalın silindir (Lamé)
    from skfem import MeshTri
    Rt_i, Rt_o, H = 100.0, 150.0, 20.0
    conv = []
    for n in (6, 11, 21, 41):
        m = MeshTri.init_tensor(np.linspace(Rt_i, Rt_o, n), np.linspace(0, H, max(3, n // 2)))
        inner = m.facets_satisfying(lambda x: np.isclose(x[0], Rt_i)); bot = m.facets_satisfying(lambda x: np.isclose(x[1], 0))
        top = m.facets_satisfying(lambda x: np.isclose(x[1], H))
        szx = vs.lame(10.0, Rt_i, Rt_o, np.array([Rt_i]))[2][0]
        b, u, lm = vs.solve_axisym(m, EMOD, NU, inner, 10.0, fix_z_facets=bot, traction_z=(top, szx))
        s = vs.stresses_at(b, u, lm)
        st = vs.lame(10.0, Rt_i, Rt_o, s["r"])[1]
        conv.append({"n_r": n - 1, "dofs": int(b.N), "max_err_pct": float(100 * np.max(np.abs(s["st"] - st)) / st.max())})
        if n == 21:
            lame_pts = s
    print("conv", conv)

    # FEM: silindir–yarım küre birleşimi (korozyon sonrası kalınlıklarla – en kötü durum)
    tc, th = nom["Silindir"] - CA, nom["Yarım küre"] - CA
    taper = 3 * (tc - th)
    Lc = 8 * np.sqrt(Ri * tc)                              # sönüm uzunluğunun birkaç katı
    m = vs.junction_mesh(Ri, tc, th, Lc, taper, h=max(th / 3, 1.0))
    on_inner = lambda x: (np.isclose(x[0], Ri, atol=1e-6) & (x[1] <= 1e-6)) | ((x[1] >= -1e-6) & np.isclose(np.hypot(x[0], x[1]), Ri, atol=1e-3 * Ri))
    inner = m.facets_satisfying(on_inner)
    axis = m.facets_satisfying(lambda x: np.isclose(x[0], 0, atol=1e-6))
    bot = m.facets_satisfying(lambda x: np.isclose(x[1], -Lc))
    b, u, lm = vs.solve_axisym(m, EMOD, NU, inner, P, fix_r_facets=axis, fix_z_facets=bot)
    s = vs.stresses_at(b, u, lm)
    # membran referansları (korozyon sonrası)
    sm_cyl = P * (Ri + tc / 2) / tc                          # orta yüzeyde çevresel (ince cidar)
    sm_hemi = P * (Ri + th / 2) / (2 * th)
    vm_cyl_far = float(np.median(s["vm"][(s["z"] < -0.75 * Lc)]))
    peak = int(np.argmax(s["vm"]))
    # yarım küre içinde (birleşimden uzak) VM
    ang = np.degrees(np.arctan2(s["z"], s["r"]))
    vm_hemi_far = float(np.median(s["vm"][(ang > 45) & (ang < 80)]))
    # kalınlık boyunca doğrusallaştırma: silindir kesitleri (z sabit) ve yarım küre kesitleri (açı sabit)
    sb, flds = vs.nodal_stress_fields(b, u, lm)
    lin = []
    for z in np.r_[np.linspace(-0.9 * Lc, -taper - 1, 40), np.linspace(-taper, -0.5, 10)]:
        tz = tc if z <= -taper else th + (tc - th) * (-z / taper)
        pm, pmb = vs.linearize(sb, flds, np.array([Ri + 1e-6, z]), np.array([Ri + tz - 1e-6, z]))
        lin.append({"where": "silindir", "s": float(z), "Pm": pm, "PmPb": pmb})
    for a in np.radians(np.linspace(0.5, 85, 40)):
        dr = np.array([np.cos(a), np.sin(a)])
        pm, pmb = vs.linearize(sb, flds, (Ri + 0.05) * dr, (Ri + th - 0.05) * dr)   # ağdaki yay kirişleri için 0,05 mm içeri
        lin.append({"where": "yarım küre", "s": float(Ri * a), "Pm": pm, "PmPb": pmb})
    far_pm = float(np.median([l["Pm"] for l in lin if l["where"] == "silindir" and l["s"] < -0.6 * Lc]))
    max_pm = max(lin, key=lambda l: l["Pm"]); max_pmb = max(lin, key=lambda l: l["PmPb"])
    # tepe (tekil köşe) değerinin ağa bağımlılığı
    peaks = []
    for hh in (max(th / 2, 1.5), max(th / 3, 1.0), max(th / 6, 0.5)):
        mm = vs.junction_mesh(Ri, tc, th, Lc, taper, h=hh)
        bb, uu, ll = vs.solve_axisym(mm, EMOD, NU, mm.facets_satisfying(on_inner), P,
                                     fix_r_facets=mm.facets_satisfying(lambda x: np.isclose(x[0], 0, atol=1e-6)),
                                     fix_z_facets=mm.facets_satisfying(lambda x: np.isclose(x[1], -Lc)))
        ss = vs.stresses_at(bb, uu, ll); sbb, ff = vs.nodal_stress_fields(bb, uu, ll)
        zl = -taper - 1
        peaks.append({"h": hh, "dofs": int(bb.N), "vm_peak": float(ss["vm"].max()),
                      "PmPb_at_taper": vs.linearize(sbb, ff, np.array([Ri + 1e-6, zl]), np.array([Ri + tc - 1e-6, zl]))[1]})
    print("lin", far_pm, max_pm, max_pmb, "\npeaks", peaks)
    print("junction", tc, th, s["vm"].max(), s["r"][peak], s["z"][peak], vm_cyl_far, vm_hemi_far, sm_cyl, time.time() - t0)

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    ax.plot(100 * tr_, err_thin, color=pk.S2, label="İnce cidar σ = PR/t")
    ax.plot(100 * tr_, err_asme, color=pk.S1, label="ASME UG-27 (R + 0,6t)")
    ax.axhline(0, color=pk.INK, lw=0.8); ax.axvline(100 * nom["Silindir"] / Ri, color=pk.INK2, ls=":", lw=1)
    ax.set_xlabel("t / R_i [%]"); ax.set_ylabel("Hata (Lamé σθ,maks'a göre) [%]"); ax.legend(fontsize=8)
    ax.set_title("İnce cidar formülü kalın cidarda gerilmeyi düşük tahmin eder")
    figs["thin"] = pk.save(fig, FIG / "01_ince_kalin_cidar.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9))
    rr = np.linspace(Rt_i, Rt_o, 200); sr, st, sz = vs.lame(10.0, Rt_i, Rt_o, rr)
    for arr, key, col, lab in ((st, "st", pk.S1, "σθ"), (sr, "sr", pk.S2, "σr"), (sz, "sz", pk.S3, "σz")):
        axs[0].plot(rr, arr, color=col, label=f"{lab} Lamé")
        axs[0].plot(lame_pts["r"][::7], lame_pts[key][::7], "o", ms=2.5, color=col, alpha=0.6)
    axs[0].set_xlabel("r [mm]"); axs[0].set_ylabel("Gerilme [MPa] (P = 10 MPa)"); axs[0].legend(fontsize=7.5); axs[0].set_title("FEM (nokta) ↔ Lamé (çizgi)")
    axs[1].loglog([c["dofs"] for c in conv], [c["max_err_pct"] for c in conv], "o-", color=pk.S1)
    axs[1].set_xlabel("Serbestlik derecesi"); axs[1].set_ylabel("En büyük σθ hatası [%]"); axs[1].set_title("Ağ yakınsaması")
    figs["lame"] = pk.save(fig, FIG / "02_fem_lame.png")

    fig, ax = plt.subplots(figsize=(4.4, 4.6))
    tri = mtri.Triangulation(m.p[0], m.p[1], m.t.T)
    vm_el = np.array([s["vm"][s["elem"] == k].mean() for k in range(m.t.shape[1])])
    tp = ax.tripcolor(tri, facecolors=vm_el, cmap=pk.SEQ, edgecolors="none")
    ax.set_xlim(Ri - 4, Ri + tc + 4); ax.set_ylim(-10 * tc, 6 * tc)
    ax.set_xlabel("r [mm]"); ax.set_ylabel("z [mm]"); ax.grid(False)
    cb = fig.colorbar(tp, ax=ax, shrink=0.8); cb.set_label("von Mises [MPa]", color=pk.INK2)
    ax.set_title(f"Silindir ({tc:g} mm) – yarım küre ({th:g} mm)\n(r ekseni büyütülmüş)".replace(".", ","), fontsize=9)
    figs["junction"] = pk.save(fig, FIG / "03_birlesim_fem.png")

    fig, ax = plt.subplots(figsize=(6.2, 2.9))
    sel_in = np.isclose(s["r"], s["r"]) & (s["z"] < 0) & (s["r"] < Ri + 0.25 * tc)
    sel_out = (s["z"] < -taper) & (s["r"] > Ri + 0.75 * tc)
    for sel, col, lab in ((sel_in, pk.S1, "İç yüzeye yakın"), (sel_out, pk.S2, "Dış yüzeye yakın")):
        o = np.argsort(s["z"][sel]); ax.plot(s["z"][sel][o], s["vm"][sel][o], ".", ms=2, color=col, label=lab)
    ax.axhline(S, color=pk.INK, ls="--", lw=1, label=f"S = {S:g} MPa"); ax.axhline(1.5 * S, color=pk.CRIT, ls=":", lw=1, label="1,5S")
    ax.set_xlabel("z [mm] (0 = birleşim)"); ax.set_ylabel("von Mises [MPa]"); ax.legend(fontsize=7.5, ncol=2)
    ax.set_title("Silindir boyunca gerilme: birleşime yaklaşınca eğilme etkisi")
    figs["profile"] = pk.save(fig, FIG / "04_eksenel_profil.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    cy = [l for l in lin if l["where"] == "silindir"]; he = [l for l in lin if l["where"] == "yarım küre"]
    ax.plot([l["s"] for l in cy], [l["Pm"] for l in cy], color=pk.S1, label="Membran P_L (silindir)")
    ax.plot([l["s"] for l in cy], [l["PmPb"] for l in cy], color=pk.S1, ls="--", label="Membran + eğilme (silindir)")
    ax.plot([l["s"] for l in he], [l["Pm"] for l in he], color=pk.S3, label="Membran P_L (yarım küre)")
    ax.plot([l["s"] for l in he], [l["PmPb"] for l in he], color=pk.S3, ls="--", label="Membran + eğilme (yarım küre)")
    ax.axhline(1.5 * S, color=pk.CRIT, ls=":", lw=1); ax.text(ax.get_xlim()[0], 1.5 * S, " 1,5S", va="bottom", fontsize=8, color=pk.INK2)
    ax.axhline(S, color=pk.INK, ls=":", lw=1); ax.text(ax.get_xlim()[0], S, " S", va="bottom", fontsize=8, color=pk.INK2)
    ax.set_xlabel("Orta yüzey boyunca konum s [mm] (0 = birleşim; − silindir, + kafa yayı)"); ax.set_ylabel("Doğrusallaştırılmış VM [MPa]")
    ax.legend(fontsize=7, ncol=2, loc="center right"); ax.set_title("Kalınlık boyunca doğrusallaştırılmış gerilmeler (ASME VIII-2 Ek 5-A yaklaşımı)", fontsize=9)
    figs["lin"] = pk.save(fig, FIG / "06_dogrusallastirma.png")

    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    ax.plot([p["dofs"] for p in peaks], [p["vm_peak"] for p in peaks], "o-", color=pk.CRIT, label="Tepe VM (köşe, tekil)")
    ax.plot([p["dofs"] for p in peaks], [p["PmPb_at_taper"] for p in peaks], "s-", color=pk.S1, label="Doğrusallaştırılmış P_L+P_b")
    ax.set_xscale("log"); ax.set_xlabel("Serbestlik derecesi"); ax.set_ylabel("[MPa]"); ax.legend(fontsize=8)
    ax.set_title("Ağ incelince tepe değer büyümeye devam ediyor")
    figs["mesh"] = pk.save(fig, FIG / "07_ag_bagimliligi.png")

    fig, ax = plt.subplots(figsize=(5.8, 2.8))
    names = list(head_mass)
    ax.bar(names, [head_mass[n] for n in names], color=[pk.S1, pk.S3, pk.S2], width=0.55)
    for i, n in enumerate(names):
        ax.text(i, head_mass[n], f"{nom[n]:g} mm\n{head_mass[n]:.0f} kg", ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("Kafa kütlesi [kg] (tek kafa)"); ax.grid(axis="x", visible=False); ax.set_ylim(0, max(head_mass.values()) * 1.3)
    ax.set_title("Kafa tipi: kalınlık ↔ kütle ↔ derinlik")
    figs["heads"] = pk.save(fig, FIG / "05_kafa_tipleri.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "P": P, "Di": DI, "S": S, "E": E_J, "CA": CA, "L_shell": L_SHELL,
        "t_required": req, "t_nominal": nom, "head_mass_kg": head_mass, "head_depth_mm": depth, "shell_mass_kg": shell_mass,
        "P_hydro": P_hydro, "MAWP": mawp,
        "thin_wall": {"tR_10pct_underestimate": x10, "err_at_design_pct": float(np.interp(nom["Silindir"] / Ri, tr_, err_thin)),
                      "asme_err_at_design_pct": float(np.interp(nom["Silindir"] / Ri, tr_, err_asme))},
        "fem_lame": conv,
        "junction": {"tc": tc, "th": th, "taper_len": taper, "L_cyl": Lc, "n_nodes": int(m.p.shape[1]), "n_elems": int(m.t.shape[1]), "dofs": int(b.N),
                     "vm_peak": float(s["vm"].max()), "peak_r": float(s["r"][peak]), "peak_z": float(s["z"][peak]),
                     "vm_cyl_far": vm_cyl_far, "vm_hemi_far": vm_hemi_far, "sm_cyl_thin": sm_cyl, "sm_hemi_thin": sm_hemi,
                     "peak_over_far": float(s["vm"].max() / vm_cyl_far), "peak_over_S": float(s["vm"].max() / S),
                     "lin_far_Pm": far_pm, "lin_max_Pm": max_pm, "lin_max_PmPb": max_pmb, "lin": lin, "peak_mesh_study": peaks,
                     "Pm_ratio_S": max_pm["Pm"] / S, "PmPb_ratio_3S": max_pmb["PmPb"] / (3 * S), "PmPb_ratio_1p5S": max_pmb["PmPb"] / (1.5 * S)},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
