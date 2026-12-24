"""Tek komutla tüm proje: optimizasyon ↔ FEM kalibrasyonu → CAD → yakınsama → grafikler → BOM → results.json.

Kullanım:
    python run_all.py              # her şeyi baştan (≈ 30-40 dk, FEM dahil)
    python run_all.py --reuse      # FEM döngüsü önbelleğini (outputs/loop_cache.json) kullan, gerisini üret
Raporu ardından:  python report/build_report.py
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import bom  # noqa: E402
import cad_model  # noqa: E402
import calibrate  # noqa: E402
import fem_verify as fv  # noqa: E402
import optimize as op  # noqa: E402
import plots  # noqa: E402
from beam_model import evaluate, profile, section  # noqa: E402
from params import MATERIALS, REQ, LOADS, GEOM, as_dict  # noqa: E402

OUT = ROOT / "outputs"; FIG = OUT / "figures"; CAD = OUT / "cad"
for d in (OUT, FIG, CAD):
    d.mkdir(parents=True, exist_ok=True)


def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, float) and (o != o or o in (float("inf"), float("-inf"))):
        return None
    return o


def log(*a):
    print(*a, flush=True)


def main(reuse=False, h_loop=2.5):
    t0 = time.time()
    cache = OUT / "loop_cache.json"
    # Önbellek her malzeme/kesit bittiğinde yazılır; --reuse ile yarıda kalan çalışma kaldığı yerden sürer.
    loops = json.loads(cache.read_text(encoding="utf-8")) if (reuse and cache.exists()) else {}
    for key, mat in MATERIALS.items():
        loops.setdefault(key, {})
        for kind in ("T", "rect"):
            if kind in loops[key]:
                log(f"== {mat.name} / {kind}: önbellekten")
                continue
            log(f"== {mat.name} / {kind}")
            loops[key][kind] = jsonable(calibrate.run_loop(mat, kind, CAD, h_mesh=h_loop, log=log))
            cache.write_text(json.dumps(loops, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in CAD.glob("_*"):
        f.unlink()

    # ---- Nihai tasarımlar, CAD dışa aktarımı ----
    results = {}
    for key, mat in MATERIALS.items():
        r = {"name": mat.name, "process": mat.process}
        for kind in ("T", "rect"):
            hist = loops[key][kind]
            last = hist[-1]
            x = tuple(last["x"])
            body, info = cad_model.build(*x)
            stem = CAD / f"braket_{key}_{kind}"
            vol = cad_model.export(body, stem)
            ev = evaluate(x, mat, cal=last["cal_used"])
            r[kind] = {
                "x": dict(zip(("w", "t", "b", "h", "tp"), x)),
                "mass_g": vol * mat.rho * 1e3,
                "mass_model_g": ev["mass_kg"] * 1e3,
                "mass_parts_g": {k: v * 1e3 for k, v in ev["mass_parts_kg"].items()},
                "model_eval": ev,
                "fem": last["fem"], "fem_acceptance": last["acceptance"],
                "calibration": last["cal_used"], "iterations": len(hist),
                "accepted": all(last["acceptance"]["ok"].values()),
                "active_constraints": last["active"],
                "history": [{"iter": h["iter"], "x": h["x"], "mass_g_cad": h["mass_g_cad"],
                             "acceptance": h["acceptance"], "cal_used": h["cal_used"]} for h in hist],
                "optimizer_check": {k: hist[0]["solution"].get(k) for k in ("mass_cont_g", "de_mass_g", "slsqp_vs_de_pct")},
                "files": {"step": f"outputs/cad/{stem.name}.step", "stl": f"outputs/cad/{stem.name}.stl"},
            }
        r["reduction_pct"] = 100 * (1 - r["T"]["mass_g"] / r["rect"]["mass_g"])
        results[key] = r
        log(f"{mat.name}: T {r['T']['mass_g']:.2f} g, rect {r['rect']['mass_g']:.2f} g → −%{r['reduction_pct']:.1f}")

    # ---- PETG T: ağ yakınsaması + alan çıktısı + çökme eğrisi ----
    key = "petg"; mat = MATERIALS[key]
    x = tuple(results[key]["T"]["x"].values())
    body, info = cad_model.build(*x)
    step = CAD / f"braket_{key}_T.step"
    xs_line = np.array([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65.0])
    probes = np.vstack([xs_line, np.zeros_like(xs_line), np.full(len(xs_line), 0.5)])
    conv_cache = OUT / "conv_cache.json"; field_cache = OUT / "field_cache.npz"
    cc = json.loads(conv_cache.read_text(encoding="utf-8")) if (reuse and conv_cache.exists()) else {}
    conv = []
    # 16 GB RAM'li makinede h=1.5 mm (≈250k SD) doğrudan çözücü belleği aşıyor → en ince seviye 2.0 mm
    for h in (3.5, 2.5, 2.0):
        if str(h) in cc:
            log(f"  yakınsama h={h} mm: önbellekten")
            conv.append(cc[str(h)])
            continue
        log(f"  yakınsama h={h} mm ...")
        res = fv.solve(step, x, mat, h, info["motor_bolt_xy"], info["t_pad"], extra_probes=probes)
        cc[str(h)] = jsonable(res); conv.append(cc[str(h)])
        conv_cache.write_text(json.dumps(cc, indent=1), encoding="utf-8")
    if not field_cache.exists():
        log("  görselleştirme alanı (h=2.5 mm) ...")
        res = fv.solve(step, x, mat, 2.5, info["motor_bolt_xy"], info["t_pad"], want_field=True)
        fd = res.pop("_field")
        np.savez(field_cache, p=fd["mesh"].p, t=fd["mesh"].t, vm=fd["vm_nodal"], u=fd["u_nodal"])
    from skfem import MeshTet
    z = np.load(field_cache)
    field = {"mesh": MeshTet(z["p"], z["t"]), "vm_nodal": z["vm"], "u_nodal": z["u"]}
    an0 = fv.analytic_noQ(x, mat)
    # analitik çökme eğrisi (ideal ankastre, kalibrasyonsuz)
    from scipy.integrate import cumulative_trapezoid
    Lb = GEOM.L - GEOM.D_pad / 2
    xx = np.linspace(0, Lb, 4001); tf, hr = profile(xx, x[1], x[3], x[4])
    EI = mat.E * section(x[0], tf, x[2], hr).Iy
    th = cumulative_trapezoid(LOADS.n * LOADS.T_max * (GEOM.L - xx) / EI, xx, initial=0)
    v = cumulative_trapezoid(th, xx, initial=0)
    an_line = np.interp(xs_line, xx, v)
    fine = conv[-1]
    validation = {
        "design": key, "x": x, "convergence": conv,
        "analytic_ideal": {k: an0[k] for k in ("tilt_deg", "delta_motor_mm", "sigma_xx_mid_bottom_MPa", "sigma_xx_mid_top_MPa")},
        "mid_bottom_err_pct": 100 * (fine["sigma_xx_mid_bottom_MPa"] / an0["sigma_xx_mid_bottom_MPa"] - 1),
        "mid_top_err_pct": 100 * (fine["sigma_xx_mid_top_MPa"] / an0["sigma_xx_mid_top_MPa"] - 1),
        "tilt_ratio_fem_over_ideal": fine["tilt_mag_deg"] / an0["tilt_deg"],
        "line_x_mm": xs_line, "line_fem_uz_mm": fine["extra_uz"], "line_analytic_uz_mm": an_line,
        "tilt_change_last_two_pct": 100 * (conv[-1]["tilt_mag_deg"] / conv[-2]["tilt_mag_deg"] - 1),
        "vm_change_last_two_pct": 100 * (conv[-1]["vm_max_MPa"] / conv[-2]["vm_max_MPa"] - 1),
    }

    # ---- Frekans şartı ↔ kütle eğrisi (kalibre model) ----
    cal_T = results[key]["T"]["calibration"]
    sweep = op.frequency_sweep(mat, cal_T, [100, 125, 150, 175, 200, 225, 250])

    # ---- Grafikler ----
    figs = {}
    figs["mass_comparison"] = plots.mass_comparison(results, FIG / "01_kutle_karsilastirma.png")
    figs["mass_breakdown"] = plots.mass_breakdown(results, FIG / "02_kutle_dagilimi.png")
    figs["freq_sweep"] = plots.frequency_sweep(sweep, mat.name, REQ.f1_min, FIG / "03_frekans_kutle.png")
    figs["convergence"] = plots.convergence(conv, an0["sigma_xx_mid_bottom_MPa"], FIG / "04_ag_yakinsama.png")
    figs["deflection"] = plots.deflection_line(xs_line, fine["extra_uz"], an_line, FIG / "05_cokme_egrisi.png", mat.name)
    figs["fem"] = plots.render_fem(field, FIG / "06_fem_von_mises_petg.png",
                                   f"3D FEM – von Mises, {mat.name}, F = {LOADS.n*LOADS.T_max:.0f} N")
    figs["calib"] = plots.calibration_history(loops[key]["T"], FIG / "07_kalibrasyon_dongusu.png", mat.name)
    colors = {"al6061": plots.S1, "petg": plots.S2, "pacf": plots.S3}
    for k in MATERIALS:
        figs[f"render_{k}"] = plots.render_stl(CAD / f"braket_{k}_T.stl", FIG / f"10_cad_{k}_T.png",
                                               f"Optimize braket – {MATERIALS[k].name}", color=colors[k])
    figs["render_rect"] = plots.render_stl(CAD / "braket_petg_rect.stl", FIG / "11_cad_petg_referans.png",
                                           "Referans: dolu dikdörtgen kesit – PETG", color="#9c9c9c")

    out = {"generated": time.strftime("%Y-%m-%d %H:%M"), "params": as_dict(), "results": results,
           "validation": validation, "frequency_sweep": sweep,
           "figures": {k: str(Path(v).relative_to(ROOT)).replace("\\", "/") for k, v in figs.items()},
           "runtime_s": round(time.time() - t0, 1)}
    (OUT / "results.json").write_text(json.dumps(jsonable(out), indent=2, ensure_ascii=False), encoding="utf-8")
    bom.build_bom(jsonable(results), as_dict(), OUT / "BOM_motor_kolu_braketi.xlsx")
    log(f"Bitti: {time.time() - t0:.0f} s → outputs/results.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true")
    main(reuse=ap.parse_args().reuse)
