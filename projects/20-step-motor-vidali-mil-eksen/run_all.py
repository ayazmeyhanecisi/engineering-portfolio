"""Step motor + bilyalı vida ekseni: motor × gerilim × vida (çap, adım) taraması; hız, çözünürlük, kritik devir, burkulma, ömür."""
from __future__ import annotations
import itertools
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import axis as ax  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
MOTORS = [ax.Stepper("NEMA 17 (0,45 N·m)", 0.45, 1.5, 2.4, 4.0e-3, 57e-7), ax.Stepper("NEMA 23 (1,26 N·m)", 1.26, 2.8, 0.9, 3.6e-3, 300e-7),
          ax.Stepper("NEMA 23L (2,2 N·m)", 2.20, 4.2, 0.6, 3.0e-3, 480e-7)]
VOLTS = [24.0, 48.0]
SCREWS = [(0.012, 0.005), (0.012, 0.010), (0.016, 0.005), (0.016, 0.010), (0.016, 0.016), (0.020, 0.005), (0.020, 0.010), (0.020, 0.020)]
L_SCREW = 1.00           # desteksiz vida boyu [m] (CNC router X/Y ekseni)
LOAD = ax.Load(m=25.0, mu=0.01)
A_RAPID = 2.0            # m/s²
V_RAPID_REQ = 15 / 60    # m/s (15 m/dk)
F_CUT, V_CUT = 300.0, 3 / 60
SF = 2.0                 # step motor tork emniyet katsayısı (rezonans, adım kaçırma)
RES_REQ = 0.050e-3       # tam adım çözünürlüğü ≤ 0,05 mm
N_C_FRAC = 0.8
J_RATIO_MAX = 10.0
DUTY_CUT = 0.3           # zamanın %30'u kesme, %70'i hızlı hareket/bekleme
HOURS_PER_YEAR = 2000
RPM = np.linspace(1, 3000, 600)              # 3000 dev/dk: step motor için pratik üst sınır


def evaluate(m, V, d, lead):
    s = ax.Screw(d, lead, L_SCREW, Ca=ax.screw_ca(d, lead))
    T_pull = m.torque(RPM, V)
    T_acc, _, _, J_eq = ax.axis_torque(m, s, LOAD, A_RAPID)
    T_cut = ax.axis_torque(m, s, LOAD, 0.0, F_proc=F_CUT)[0]
    n_c = s.critical_rpm()
    ok = (T_pull / SF >= T_acc) & (RPM <= N_C_FRAC * n_c)
    v_max = float(RPM[ok].max() / 60 * lead) if ok.any() else 0.0
    rpm_cut = V_CUT / lead * 60
    cut_ok = bool(m.torque(rpm_cut, V) / SF >= T_cut)
    res = lead / 200
    J_load = J_eq - m.J_rotor
    F_max = LOAD.m * A_RAPID + LOAD.m * ax.G * LOAD.mu + F_CUT
    F_mean = ((DUTY_CUT * (F_CUT + LOAD.m * ax.G * LOAD.mu) ** 3 + (1 - DUTY_CUT) * (LOAD.m * ax.G * LOAD.mu + 0.5 * LOAD.m * A_RAPID) ** 3)) ** (1 / 3)
    rpm_mean = DUTY_CUT * rpm_cut + (1 - DUTY_CUT) * 0.5 * min(v_max, V_RAPID_REQ) / lead * 60
    life_h = s.L10_rev(F_mean) / (rpm_mean * 60) if rpm_mean > 0 else np.inf
    checks = {"hız": v_max >= V_RAPID_REQ, "kesme": cut_ok, "çözünürlük": res <= RES_REQ + 1e-12, "atalet oranı": J_load / m.J_rotor <= J_RATIO_MAX,
              "burkulma": F_max <= s.buckling_N() / 4}
    t500 = ax.trapezoid_time(0.5, v_max, A_RAPID) if v_max > 0 else np.inf
    return {"motor": m.name, "V": V, "d_mm": d * 1e3, "lead_mm": lead * 1e3, "v_max_m_min": v_max * 60, "cut_ok": cut_ok, "res_um": res * 1e6,
            "J_ratio": J_load / m.J_rotor, "n_crit": float(n_c), "rpm_rapid_req": V_RAPID_REQ / lead * 60, "T_acc": float(T_acc), "T_cut": float(T_cut),
            "F_max": F_max, "F_buckle": float(s.buckling_N()), "life_h": float(life_h), "life_years": float(life_h / HOURS_PER_YEAR),
            "t_500mm": float(t500), "checks": checks, "all_ok": all(checks.values()), "fails": [k for k, v in checks.items() if not v]}


def main():
    t0 = time.time()
    rows = [evaluate(m, V, d, l) for m, V, (d, l) in itertools.product(MOTORS, VOLTS, SCREWS)]
    ok = [r for r in rows if r["all_ok"]]
    # öneri: en küçük motor → en düşük gerilim → en büyük hız payı
    order = {m.name: i for i, m in enumerate(MOTORS)}
    best = min(ok, key=lambda r: (order[r["motor"]], r["V"], -r["v_max_m_min"])) if ok else None
    fastest = max(rows, key=lambda r: r["v_max_m_min"])
    alt = max((r for r in ok if best and r["motor"] == best["motor"]), key=lambda r: r["v_max_m_min"], default=None)   # aynı motorla en hızlı uygun tasarım
    same = {V: next((r for r in rows if best and r["motor"] == best["motor"] and r["V"] == V and r["d_mm"] == 16.0 and r["lead_mm"] == 10.0), None) for V in VOLTS}
    fail_counts = {}
    for r in rows:
        for f in r["fails"]:
            fail_counts[f] = fail_counts.get(f, 0) + 1
    print(len(rows), len(ok), best, fail_counts, time.time() - t0)

    # ---- grafikler
    figs = {}
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.0), sharey=True)
    for i, (V, a_) in enumerate(zip(VOLTS, axs)):
        for m, col in zip(MOTORS, (pk.S1, pk.S3, pk.S2)):
            a_.plot(RPM, m.torque(RPM, V), color=col, label=m.name)
        if best:
            m = next(mm for mm in MOTORS if mm.name == best["motor"])
            a_.axhline(SF * best["T_acc"], color=pk.CRIT, ls="--", lw=0.9, label=f"{tr_(SF)} × gerekli (seçilen vida)")
            a_.axvline(N_C_FRAC * best["n_crit"], color=pk.INK2, ls=":", lw=0.9, label="%80 kritik devir (Ø12)")
        a_.set_ylim(0, None)
        a_.set_xlabel("Hız [dev/dk]"); a_.set_ylabel("Çekme torku [N·m]"); a_.set_title(f"{V:.0f} V sürücü")
    axs[0].legend(fontsize=7)
    figs["torque"] = pk.save(fig, FIG / "01_tork_hiz.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.2), sharey=True)
    labels = [f"Ø{d*1e3:.0f}×{l*1e3:.0f}" for d, l in SCREWS]
    for a_, V in zip(axs, VOLTS):
        M = np.array([[next(r for r in rows if r["motor"] == m.name and r["V"] == V and r["d_mm"] == d * 1e3 and r["lead_mm"] == l * 1e3)["v_max_m_min"]
                       for d, l in SCREWS] for m in MOTORS])
        OK = np.array([[next(r for r in rows if r["motor"] == m.name and r["V"] == V and r["d_mm"] == d * 1e3 and r["lead_mm"] == l * 1e3)["all_ok"]
                        for d, l in SCREWS] for m in MOTORS])
        im = a_.imshow(M, cmap=pk.SEQ, aspect="auto", vmin=0, vmax=max(r["v_max_m_min"] for r in rows))
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                a_.text(j, i, f"{M[i, j]:.0f}" + ("\n✓" if OK[i, j] else ""), ha="center", va="center", fontsize=7,
                        color="white" if M[i, j] > 0.55 * M.max() else pk.INK, fontfamily=["Arial", "Segoe UI Symbol"])
        a_.set_xticks(range(len(SCREWS))); a_.set_xticklabels(labels, rotation=45, fontsize=7)
        a_.set_yticks(range(len(MOTORS))); a_.set_yticklabels([m.name.split(" (")[0] for m in MOTORS], fontsize=8)
        a_.set_title(f"{V:.0f} V: en yüksek hızlı hareket [m/dk]", fontsize=9); a_.grid(False)
    fig.text(0.5, -0.04, "✓ = tüm kontroller sağlandı (hız ≥ 15 m/dk, kesme, çözünürlük ≤ 50 µm, atalet oranı ≤ 10, burkulma)", ha="center", fontsize=7.5,
             fontfamily=["Arial", "Segoe UI Symbol"])
    figs["map"] = pk.save(fig, FIG / "02_tasarim_haritasi.png")

    fig, ax_ = plt.subplots(figsize=(5.8, 2.9))
    Ls = np.linspace(0.3, 1.5, 100)
    for (d, l), col in zip([(0.012, 0.010), (0.016, 0.010), (0.020, 0.010)], (pk.S1, pk.S3, pk.S2)):
        s = ax.Screw(d, l, 1.0)
        ax_.plot(Ls * 1e3, [N_C_FRAC * s.critical_rpm(L) for L in Ls], color=col, label=f"Ø{d*1e3:.0f} mm (%80 kritik devir)")
    ax_.axhline(V_RAPID_REQ / 0.010 * 60, color=pk.CRIT, ls="--", lw=0.9, label="15 m/dk için gereken (10 mm adım)")
    ax_.axvline(L_SCREW * 1e3, color=pk.INK2, ls=":", lw=0.8)
    ax_.set_yscale("log"); ax_.set_xlabel("Desteksiz vida boyu [mm]"); ax_.set_ylabel("Devir [dev/dk]"); ax_.legend(fontsize=7)
    ax_.set_title("Kritik devir: uzun eksende sınırı vida koyar (sabit–mesnet)")
    figs["critical"] = pk.save(fig, FIG / "03_kritik_devir.png")

    if best:
        fig, ax_ = plt.subplots(figsize=(5.8, 2.9))
        m = next(mm for mm in MOTORS if mm.name == best["motor"])
        for d, col in ((0.012, pk.S1), (0.016, pk.S3)):
            leads = np.array([0.004, 0.005, 0.008, 0.010, 0.016, 0.020, 0.025])
            ts, vs = [], []
            for l in leads:
                r = evaluate(m, best["V"], d, l)
                ts.append(r["t_500mm"]); vs.append(r["v_max_m_min"])
            ax_.plot(leads * 1e3, ts, "o-", color=col, label=f"Ø{d*1e3:.0f} mm")
        ax_.axvline(RES_REQ * 200 * 1e3, color=pk.CRIT, ls="--", lw=0.9); ax_.text(RES_REQ * 200 * 1e3 + 0.3, max(ts) * 0.9, "çözünürlük sınırı", fontsize=7.5, color=pk.CRIT)
        ax_.set_xlabel("Vida adımı [mm/dev]"); ax_.set_ylabel("500 mm hareket süresi [s]"); ax_.legend(fontsize=7.5)
        ax_.set_title(f"Adım seçimi: hız ↔ çözünürlük ({best['motor'].split(' (')[0]}, {best['V']:.0f} V)")
        figs["lead"] = pk.save(fig, FIG / "04_adim_secimi.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"), "motors": [m.__dict__ for m in MOTORS], "volts": VOLTS, "screws_mm": [[d * 1e3, l * 1e3] for d, l in SCREWS],
        "L_screw": L_SCREW, "load": LOAD.__dict__, "a_rapid": A_RAPID, "v_rapid_req_m_min": V_RAPID_REQ * 60, "F_cut": F_CUT, "v_cut_m_min": V_CUT * 60, "SF": SF,
        "res_req_um": RES_REQ * 1e6, "n_c_frac": N_C_FRAC, "J_ratio_max": J_RATIO_MAX, "duty_cut": DUTY_CUT, "hours_per_year": HOURS_PER_YEAR,
        "n_designs": len(rows), "n_ok": len(ok), "best": best, "alt": alt, "volt_effect_16x10": {str(int(k)): v for k, v in same.items()}, "fastest": fastest, "fail_counts": fail_counts, "rows": rows,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


def tr_(v):
    return f"{v:g}".replace(".", ",")


if __name__ == "__main__":
    main()
