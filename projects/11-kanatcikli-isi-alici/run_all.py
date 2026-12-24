"""Isı alıcı: kanat sayısı × kalınlık taraması (fan çalışma noktası ile) → en düşük ısıl direnç → 2D doğrulama → CAD."""
from __future__ import annotations
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import heatsink as hs  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
Q_W = 30.0                  # ısı kaynağı, W
T_AMB = 35.0                # kabin içi hava, °C
B_MIN = 1.5e-3              # ekstrüzyon: en küçük kanat aralığı
T_MIN = 0.6e-3              # ekstrüzyon: en ince kanat
AR_MAX = 20.0               # ekstrüzyon: H/b ≤ 20
FAN = hs.Fan()
BASE = hs.Sink(N=12, t=1.5e-3)


def feasible(s):
    return s.b >= B_MIN and s.t >= T_MIN and s.H / s.b <= AR_MAX


def sweep(fan, Ns, ts):
    R = np.full((len(Ns), len(ts)), np.nan); M = np.full_like(R, np.nan)
    for i, N in enumerate(Ns):
        for j, t in enumerate(ts):
            s = BASE.with_(N=int(N), t=float(t))
            if not feasible(s):
                continue
            r = hs.thermal_resistance(s, fan, Q_W)
            R[i, j], M[i, j] = r["R"], r["mass"]
    return R, M


def main():
    t0 = time.time()
    Ns = np.arange(4, 41); ts = np.round(np.arange(0.6, 2.51, 0.1), 2) * 1e-3
    R, M = sweep(FAN, Ns, ts)
    i, j = np.unravel_index(np.nanargmin(R), R.shape)
    opt = BASE.with_(N=int(Ns[i]), t=float(ts[j]))
    ro = hs.thermal_resistance(opt, FAN, Q_W); rb = hs.thermal_resistance(BASE, FAN, Q_W)
    # aynı ısıl direnci sağlayan en hafif tasarım (ödünleşim)
    light_mask = R <= rb["R"]
    il, jl = np.unravel_index(np.nanargmin(np.where(light_mask, M, np.nan)), R.shape)
    light = BASE.with_(N=int(Ns[il]), t=float(ts[jl])); rl = hs.thermal_resistance(light, FAN, Q_W)
    print("opt", opt, ro["R"], "base", rb["R"], "light", light, rl["mass"], time.time() - t0)

    # N taraması (t sabit = optimum t): bileşenler
    Nsw = [n for n in Ns if feasible(opt.with_(N=int(n)))]
    comp = [hs.thermal_resistance(opt.with_(N=int(n)), FAN, Q_W) for n in Nsw]

    # fan duyarlılığı: daha zayıf / güçlü fan ile optimum kanat sayısı
    fans = {"Zayıf fan (30 Pa, 0,006 m³/s)": hs.Fan(30, 0.006), "Seçilen fan (60 Pa, 0,010 m³/s)": FAN, "Güçlü fan (150 Pa, 0,014 m³/s)": hs.Fan(150, 0.014)}
    fan_res = {}
    for name, f in fans.items():
        Rf, _ = sweep(f, Ns, ts)
        a, b_ = np.unravel_index(np.nanargmin(Rf), Rf.shape)
        fan_res[name] = {"N": int(Ns[a]), "t_mm": float(ts[b_] * 1e3), "R": float(np.nanmin(Rf)),
                         "curve": [float(np.nanmin(Rf[k])) if np.any(np.isfinite(Rf[k])) else None for k in range(len(Ns))]}
    print("fan", {k: (v["N"], v["t_mm"], v["R"]) for k, v in fan_res.items()})

    # 2D sonlu hacim doğrulaması (optimum, aynı h)
    R1d = opt.tb / (opt.k * opt.W) + 1 / (ro["h"] * (opt.W - opt.N * opt.t + ro["eta"] * opt.N * (2 * opt.H + opt.t)))
    R2d = hs.fv_cross_section(opt, ro["h"], dx=opt.t / 4)
    fv_dev = 100 * (R2d / R1d - 1)
    print("fv", R1d, R2d, fv_dev)

    # CAD
    import cadquery as cq
    body = cq.Workplane("XY").box(opt.W * 1e3, opt.L * 1e3, opt.tb * 1e3, centered=(True, True, False))
    pitch = (opt.W - opt.t) / (opt.N - 1)
    for k in range(opt.N):
        x = -opt.W / 2 + opt.t / 2 + k * pitch
        body = body.union(cq.Workplane("XY").box(opt.t * 1e3, opt.L * 1e3, opt.H * 1e3, centered=(True, True, False))
                          .translate((x * 1e3, 0, opt.tb * 1e3)))
    cq.exporters.export(body, str(ROOT / "outputs" / "cad" / "isi_alici.step"))
    cq.exporters.export(body, str(ROOT / "outputs" / "cad" / "isi_alici.stl"), tolerance=0.05)
    cad_mass = body.val().Volume() * 1e-9 * opt.rho_m

    # ---- grafikler
    figs = {}
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    im = ax.imshow(R.T, origin="lower", aspect="auto", extent=[Ns[0] - .5, Ns[-1] + .5, ts[0] * 1e3 - .05, ts[-1] * 1e3 + .05], cmap=pk.SEQ.reversed())
    ax.plot(opt.N, opt.t * 1e3, "*", color=pk.S3, mec=pk.INK, ms=15, label=f"Optimum: {opt.N} kanat × {opt.t*1e3:.1f} mm".replace(".", ","))
    ax.plot(BASE.N, BASE.t * 1e3, "s", color="white", mec=pk.INK, ms=8, label="Baz: 12 × 1,5 mm")
    ax.plot(light.N, light.t * 1e3, "o", color=pk.S4, mec=pk.INK, ms=8, label="Bazla aynı R, en hafif")
    cb = fig.colorbar(im, ax=ax); cb.set_label("Isıl direnç R [K/W]", color=pk.INK2)
    ax.set_xlabel("Kanat sayısı N"); ax.set_ylabel("Kanat kalınlığı t [mm]"); ax.grid(False)
    ax.set_title("Tasarım haritası (boş: ekstrüzyon sınırı dışında)"); ax.legend(fontsize=7.5, loc="upper right")
    figs["map"] = pk.save(fig, FIG / "01_tasarim_haritasi.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.6, 3.0))
    axs[0].plot(Nsw, [c["R_conv"] for c in comp], color=pk.S1, label="Taşınım")
    axs[0].plot(Nsw, [c["R_air"] for c in comp], color=pk.S2, label="Hava ısınması")
    axs[0].plot(Nsw, [c["R"] for c in comp], color=pk.INK, lw=2, label="Toplam")
    axs[0].axvline(opt.N, color=pk.INK2, ls=":", lw=1)
    axs[0].set_xlabel(f"Kanat sayısı (t = {opt.t*1e3:.1f} mm)".replace(".", ",")); axs[0].set_ylabel("R [K/W]"); axs[0].legend(fontsize=7.5)
    axs[0].set_title("Direnç bileşenleri")
    axs[1].plot(Nsw, [1e3 * c["q"] for c in comp], color=pk.S1, label="Debi [L/s]")
    axs[1].plot(Nsw, [c["h"] / 10 for c in comp], color=pk.S3, label="h / 10 [W/m²K]")
    axs[1].plot(Nsw, [c["eta"] * 10 for c in comp], color=pk.S4, label="η × 10")
    axs[1].set_xlabel("Kanat sayısı"); axs[1].legend(fontsize=7.5); axs[1].set_title("Debi düşer; h ve η neredeyse sabit")
    figs["comp"] = pk.save(fig, FIG / "02_bilesenler.png")

    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    qq = np.linspace(0, FAN.q_max, 200)
    ax.plot(qq * 1e3, FAN.dp(qq), color=pk.INK, lw=2, label="Fan eğrisi")
    for n, col in ((8, pk.S2), (opt.N, pk.S1), (36, pk.S4)):
        s = opt.with_(N=n)
        if feasible(s):
            ax.plot(qq * 1e3, [hs.pressure_drop(s, q) for q in qq], color=col, label=f"Sistem, N = {n}")
            q0, d0 = hs.operating_point(s, FAN); ax.plot(q0 * 1e3, d0, "o", color=col, mec=pk.INK)
    ax.set_ylim(0, FAN.dp_max * 1.1); ax.set_xlabel("Debi [L/s]"); ax.set_ylabel("Basınç [Pa]")
    ax.set_title("Fan ↔ ısı alıcı çalışma noktası"); ax.legend(fontsize=8)
    figs["fan"] = pk.save(fig, FIG / "03_calisma_noktasi.png")

    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    for (name, fr), col in zip(fan_res.items(), (pk.S2, pk.S1, pk.S3)):
        ax.plot(Ns, [np.nan if v is None else v for v in fr["curve"]], color=col, label=f"{name} → N = {fr['N']}")
    ax.set_xlabel("Kanat sayısı (her N için en iyi t)"); ax.set_ylabel("R [K/W]"); ax.legend(fontsize=7.5)
    ax.set_title("Optimum kanat sayısı fana bağlı")
    figs["fans"] = pk.save(fig, FIG / "04_fan_duyarlilik.png")

    keep = lambda r: {k: float(v) for k, v in r.items()}
    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "Q_W": Q_W, "T_amb": T_AMB, "fan": FAN.__dict__,
        "limits": {"b_min_mm": B_MIN * 1e3, "t_min_mm": T_MIN * 1e3, "AR_max": AR_MAX},
        "geometry": {"W_mm": BASE.W * 1e3, "L_mm": BASE.L * 1e3, "H_mm": BASE.H * 1e3, "tb_mm": BASE.tb * 1e3},
        "n_designs": int(np.isfinite(R).sum()), "n_total": int(R.size),
        "base": {"N": BASE.N, "t_mm": BASE.t * 1e3, **keep(rb), "T_base": T_AMB + rb["T_base_rise"]},
        "opt": {"N": opt.N, "t_mm": opt.t * 1e3, **keep(ro), "T_base": T_AMB + ro["T_base_rise"]},
        "light": {"N": light.N, "t_mm": light.t * 1e3, **keep(rl)},
        "R_reduction_pct": 100 * (1 - ro["R"] / rb["R"]), "light_mass_saving_pct": 100 * (1 - rl["mass"] / rb["mass"]),
        "fans": {k: {kk: vv for kk, vv in v.items() if kk != "curve"} for k, v in fan_res.items()},
        "unconstrained_N_sweep": {str(n): hs.thermal_resistance(opt.with_(N=n), FAN, Q_W)["R"] for n in range(opt.N - 4, opt.N + 6)},
        "fv_check": {"R1d_per_depth": R1d, "R2d_per_depth": R2d, "dev_pct": fv_dev},
        "cad": {"step": "outputs/cad/isi_alici.step", "mass_cad_g": cad_mass * 1e3},
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
