"""DC motor PID ayarı + sağlamlık + kestirimci bakım → outputs/results.json ve grafikler."""
from __future__ import annotations
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT.parents[1] / "tools"))
import motor_pid as mp  # noqa: E402
import pdm  # noqa: E402
import portkit as pk  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

pk.use_style()
FIG = ROOT / "outputs" / "figures"
M, SPEC = mp.Motor(), mp.Spec()
NOISE = 0.005          # hız ölçüm gürültüsü σ [rad/s] (varsayım: enkoder kuantalama/jitter)
PM_MIN = 60.0          # sağlamlık şartı [°]
SEED = 7


def noise_u_rms(g):
    s = mp.simulate(g, M, t_end=4.0, noise=NOISE, seed=SEED)
    return float(np.std(s["u"][s["t"] > 2.5]))


def evaluate(g):
    m = mp.metrics(mp.simulate(g, M))
    m.update(mp.margins(g, M)); m["u_noise_rms"] = noise_u_rms(g); m["meets_spec"] = mp.meets(m, SPEC)
    return m


def monte_carlo(g, n=400, spread=0.2, seed=1):
    rng = np.random.default_rng(seed); out = []
    for _ in range(n):
        f = rng.uniform(1 - spread, 1 + spread, 4)
        mm = replace(M, J=M.J * f[0], b=M.b * f[1], R=M.R * f[2], L=M.L * f[3])
        met = mp.metrics(mp.simulate(g, mm, t_end=5.0))
        reach = mm.R * mm.b / mm.K + mm.K <= mm.V_max      # 1 rad/s'yi 12 V ile tutmak fiziksel olarak mümkün mü?
        out.append({**met, "ok": mp.meets(met, SPEC), "reachable": bool(reach)})
    return out


def main():
    t0 = time.time()
    zn = mp.zn_reaction_curve(M)
    g_zn = tuple(float(v) for v in zn["gains"])
    ev_zn = evaluate(g_zn)
    u_noise_zn = ev_zn["u_noise_rms"]

    # ---- Kısıtlı optimizasyon (log-uzayda DE)
    def cost(z):
        g = tuple(10.0 ** np.asarray(z))
        m = mp.metrics(mp.simulate(g, M))
        pen = 0.0
        pen += max(0, m["overshoot_pct"] - SPEC.overshoot_pct) * 1.0
        pen += max(0, m["settling_s"] - SPEC.settling_s) * 10.0
        pen += max(0, m["ss_error_pct"] - SPEC.ss_error_pct)
        mg = mp.margins(g, M)
        pm = mg["phase_margin_deg"] if np.isfinite(mg["phase_margin_deg"]) else 180.0
        pen += max(0, PM_MIN - pm) * 0.1
        un = noise_u_rms(g)
        pen += max(0, un / (0.5 * u_noise_zn) - 1) * 1.0     # gürültü → gerilim: ZN'nin en fazla yarısı
        return m["ITAE"] + pen

    de = differential_evolution(cost, [(0, 3), (0, 3.5), (-2, 1.5)], seed=SEED, tol=1e-8, maxiter=300, popsize=20,
                                polish=True)
    g_opt = tuple(float(v) for v in 10.0 ** de.x)
    ev_opt = evaluate(g_opt)
    print("ZN", g_zn, ev_zn); print("OPT", g_opt, ev_opt, de.fun)

    # anti-windup etkisi (ZN kazançlarıyla)
    m_nowu = mp.metrics(mp.simulate(g_zn, M, anti_windup=False))
    # bozucu (yük torku) cevabı
    TL, t_d = 0.01, 3.0   # V_ss = R(bω+T_L)/K + Kω = 11,01 V < 12 V → telafi edilebilir
    dist = {}
    for name, g in (("zn", g_zn), ("opt", g_opt)):
        s = mp.simulate(g, M, t_end=6.0, t_dist=t_d, TL_dist=TL)
        m = s["t"] >= t_d
        dev = float((1.0 - s["y"][m]).max())
        out = np.where(np.abs(1 - s["y"][m]) > 0.02)[0]
        rec = float(s["t"][m][out[-1]] - t_d) if len(out) else 0.0
        dist[name] = {"max_drop_pct": 100 * dev, "recovery_s": rec}
    mc = {name: monte_carlo(g) for name, g in (("zn", g_zn), ("opt", g_opt))}
    mc_sum = {k: {"n": len(v), "success_pct": 100 * np.mean([r["ok"] for r in v]),
                  "os_p95": float(np.percentile([r["overshoot_pct"] for r in v], 95)),
                  "ts_p95": float(np.percentile([min(r["settling_s"], 5.0) for r in v], 95)),
                  "not_settled": int(sum(not np.isfinite(r["settling_s"]) for r in v)),
                  "unreachable": int(sum(not r["reachable"] for r in v)),
                  "success_reachable_pct": 100 * np.mean([r["ok"] for r in v if r["reachable"]]),
                  "os_max_reachable": float(max(r["overshoot_pct"] for r in v if r["reachable"])),
                  "ts_max_reachable": float(max(r["settling_s"] for r in v if r["reachable"]))} for k, v in mc.items()}
    print("MC", mc_sum, time.time() - t0)

    # ---- Kestirimci bakım
    from sklearn.ensemble import RandomForestRegressor
    df, b_fail = pdm.make_fleet(n_units=60, seed=42, motor=M)
    df = pdm.add_features(df)
    units = np.arange(60); rng = np.random.default_rng(0); rng.shuffle(units)
    tr_u, te_u = units[:40], units[40:]
    tr, te = df[df.unit.isin(tr_u)], df[df.unit.isin(te_u)]
    rf = RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0, n_jobs=-1)
    rf.fit(tr[pdm.FEATURES], tr["RUL"])
    te = te.copy(); te["RUL_pred"] = rf.predict(te[pdm.FEATURES])
    mean_life = tr.groupby("unit")["life"].first().mean()
    te["RUL_base"] = np.maximum(mean_life - te["day"], 0)
    win = te[te["RUL"] <= 60]                      # bakım kararı için önemli bölge: son 60 gün
    rmse = lambda a, b: float(np.sqrt(np.mean((a - b) ** 2)))
    pdm_res = {
        "n_units": 60, "n_train": 40, "n_test": 20, "rows": int(len(df)), "b_fail": b_fail,
        "life_days": {"min": int(df.life.min()), "mean": float(df.groupby("unit").life.first().mean()), "max": int(df.life.max())},
        "rmse_last60_model": rmse(win.RUL, win.RUL_pred), "rmse_last60_baseline": rmse(win.RUL, win.RUL_base),
        "mae_last60_model": float(np.mean(np.abs(win.RUL - win.RUL_pred))),
        "rmse_all_model": rmse(te.RUL, te.RUL_pred), "rmse_all_baseline": rmse(te.RUL, te.RUL_base),
        "feature_importance": dict(zip(pdm.FEATURES, map(float, rf.feature_importances_))),
    }
    pdm_res["rmse_improvement_pct"] = 100 * (1 - pdm_res["rmse_last60_model"] / pdm_res["rmse_last60_baseline"])
    al = pdm.alarm_days(df)
    lead = al["lead_days"].dropna()
    pdm_res["alarm"] = {"detected_pct": 100 * al["alarm_day"].notna().mean(), "false_alarm_units": int(al["false_alarm"].sum()),
                        "lead_min": float(lead.min()), "lead_median": float(lead.median()), "lead_max": float(lead.max())}
    print("PdM", pdm_res)

    # ---- Grafikler
    figs = {}
    s_zn, s_opt = mp.simulate(g_zn, M), mp.simulate(g_opt, M)
    s_nowu = mp.simulate(g_zn, M, anti_windup=False)
    fig, axs = plt.subplots(2, 1, figsize=(6.6, 4.6), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    axs[0].plot(s_zn["t"], s_zn["y"], color=pk.S2, label="Ziegler–Nichols")
    axs[0].plot(s_opt["t"], s_opt["y"], color=pk.S1, label="Optimize PID")
    axs[0].plot(s_nowu["t"], s_nowu["y"], color=pk.INK2, lw=1.2, ls="--", label="ZN, anti-windup yok")
    axs[0].axhspan(0.98, 1.02, color=pk.GRID, alpha=0.6, lw=0)
    axs[0].set_ylabel("Hız ω [rad/s]"); axs[0].set_title("Birim basamak cevabı (gerilim sınırı ±12 V)")
    axs[0].legend(fontsize=8, loc="lower right")
    axs[1].plot(s_zn["t"], s_zn["u"], color=pk.S2); axs[1].plot(s_opt["t"], s_opt["u"], color=pk.S1)
    axs[1].set_ylabel("Gerilim [V]"); axs[1].set_xlabel("Zaman [s]")
    figs["step"] = pk.save(fig, FIG / "01_basamak_cevabi.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    for name, g, c in (("Ziegler–Nichols", g_zn, pk.S2), ("Optimize PID", g_opt, pk.S1)):
        s = mp.simulate(g, M, t_end=6.0, t_dist=t_d, TL_dist=TL)
        ax.plot(s["t"], s["y"], color=c, label=name)
    ax.axvline(t_d, color=pk.INK2, ls=":", lw=1)
    ax.set_xlim(2.5, 6); ax.set_xlabel("Zaman [s]"); ax.set_ylabel("Hız ω [rad/s]")
    ax.set_title(f"Yük torku bozucusu ({TL} N·m, t = {t_d:.0f} s)"); ax.legend(fontsize=8)
    figs["dist"] = pk.save(fig, FIG / "02_bozucu_cevabi.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.0))
    for name, c in (("zn", pk.S2), ("opt", pk.S1)):
        lab = "Ziegler–Nichols" if name == "zn" else "Optimize PID"
        axs[0].hist([r["overshoot_pct"] for r in mc[name]], bins=25, color=c, alpha=0.75, label=lab)
        axs[1].hist([min(r["settling_s"], 5.0) for r in mc[name]], bins=25, range=(0, 5), color=c, alpha=0.75, label=lab)
    axs[0].axvline(SPEC.overshoot_pct, color=pk.INK, ls="--", lw=1); axs[1].axvline(SPEC.settling_s, color=pk.INK, ls="--", lw=1)
    axs[0].set_xlabel("Aşım [%]"); axs[1].set_xlabel("Yerleşme süresi [s]"); axs[0].set_ylabel("Örnek sayısı")
    axs[0].set_title("Monte Carlo: J, b, R, L ±%20 (400 örnek)"); axs[0].legend(fontsize=7.5)
    figs["mc"] = pk.save(fig, FIG / "03_monte_carlo.png")

    ex = df[df.unit == te_u[0]]
    fig, axs = plt.subplots(3, 1, figsize=(6.6, 5.0), sharex=True)
    for ax, c, lab, col in zip(axs, ("current_A", "vib_rms", "temp_C"), ("Akım [A]", "Titreşim RMS [mm/s]", "Sargı sıcaklığı [°C]"),
                               (pk.S1, pk.S2, pk.S3)):
        ax.plot(ex.day, ex[c], color=col, lw=1); ax.set_ylabel(lab)
        ax.axvline(ex.onset.iloc[0], color=pk.INK2, ls=":", lw=1)
    a_u = al[al.unit == te_u[0]].iloc[0]
    if a_u["alarm_day"] is not None and not np.isnan(a_u["alarm_day"]):
        for ax in axs:
            ax.axvline(a_u["alarm_day"], color=pk.CRIT, lw=1.2)
    axs[0].set_title(f"Sentetik ünite #{te_u[0]}: bozulma başlangıcı (noktalı), alarm (kırmızı), arıza = son gün")
    axs[-1].set_xlabel("Gün")
    figs["unit"] = pk.save(fig, FIG / "04_sensor_izleri.png")

    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    for k, u in enumerate(te_u[:6]):
        g = te[te.unit == u]
        ax.plot(g.RUL, g.RUL_pred, color=pk.SERIES[k % 5], lw=1, alpha=0.9)
    lim = te.RUL.max()
    ax.plot([0, lim], [0, lim], color=pk.INK, ls="--", lw=1, label="İdeal")
    ax.invert_xaxis(); ax.set_xlabel("Gerçek kalan ömür [gün]"); ax.set_ylabel("Tahmin [gün]")
    ax.set_title("Test ünitelerinde RUL tahmini (Random Forest, 6 ünite)"); ax.legend(fontsize=8)
    figs["rul"] = pk.save(fig, FIG / "05_rul_tahmini.png")

    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
    axs[0].hist(lead, bins=15, color=pk.S1)
    axs[0].set_xlabel("Alarm → arıza süresi [gün]"); axs[0].set_ylabel("Ünite"); axs[0].set_title("Erken uyarı süresi")
    fi = sorted(pdm_res["feature_importance"].items(), key=lambda kv: kv[1])
    axs[1].barh([k for k, _ in fi], [v for _, v in fi], color=pk.S1, height=0.6)
    axs[1].set_title("Özellik önemi"); axs[1].grid(axis="y", visible=False)
    figs["lead"] = pk.save(fig, FIG / "06_alarm_ozellik.png")

    pk.write_results(ROOT, {
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "params": {"motor": asdict(M), "spec": asdict(SPEC), "noise_std": NOISE, "pm_min": PM_MIN, "Tf": 0.01, "dt": 1e-3},
        "zn": {"reaction_curve": {k: v for k, v in zn.items() if k != "gains"}, "gains": g_zn, "eval": ev_zn,
               "no_antiwindup": m_nowu},
        "opt": {"gains": g_opt, "eval": ev_opt, "de_cost": float(de.fun), "de_nfev": int(de.nfev)},
        "disturbance": {"TL": TL, **dist}, "monte_carlo": mc_sum,
        "noise_reduction_pct": 100 * (1 - ev_opt["u_noise_rms"] / ev_zn["u_noise_rms"]),
        "pdm": pdm_res,
        "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
        "runtime_s": round(time.time() - t0, 1)})
    print(f"bitti {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
