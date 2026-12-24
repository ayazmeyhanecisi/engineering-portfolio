"""Analitik model ↔ 3D FEM kalibrasyon döngüsü.

1) Analitik modelle optimize et  2) CAD üret  3) FEM çöz
4) FEM ile kabul kontrolü (eğilme, frekans, gerilme)  5) Geçmezse c_d, c_t, Kt güncelle → 1
"""
from __future__ import annotations
import dataclasses
import math
from pathlib import Path

import cad_model
import fem_verify as fv
import optimize as op
from beam_model import evaluate, t_pad_eff, NO_CAL
from params import LOADS, REQ


def calibration_from_fem(x, mat, fem, cal_prev):
    """FEM - analitik(ideal) farkından tabla/bağlantı esnekliği ve Kt."""
    w, t, b, h, tp = x
    F = LOADS.n * LOADS.T_max
    tpe = t_pad_eff(t, tp)
    an0 = evaluate(x, mat, loads=dataclasses.replace(LOADS, Q_max=0.0), cal=NO_CAL)
    c_d = max(fem["delta_motor_mm"] - an0["delta_motor_mm"], 0) * mat.E * tpe**3 / F
    c_t = max(math.radians(fem["tilt_deg"]) - math.radians(an0["tilt_deg"]), 0) * mat.E * tpe**3 / F
    Kt = max(1.0, fem["vm_max_MPa"] / an0["sigma_nominal_MPa"])
    # monoton (muhafazakâr) güncelleme: katsayılar yalnızca artabilir
    return {"c_d": max(c_d, cal_prev["c_d"]), "c_t": max(c_t, cal_prev["c_t"]), "Kt": max(Kt, cal_prev["Kt"])}


def fem_acceptance(x, mat, fem, req=REQ):
    """FEM sonucuna göre kabul: eğilme, frekans (FEM rijitliği + analitik etkin kütle), gerilme (+tork payı)."""
    F = LOADS.n * LOADS.T_max
    an = evaluate(x, mat)
    an0 = evaluate(x, mat, loads=dataclasses.replace(LOADS, Q_max=0.0))
    k_fem = F / fem["delta_motor_mm"] * 1e3
    f1_fem = math.sqrt(k_fem / an["m_eff_kg"]) / (2 * math.pi)
    sigma_torque = an["sigma_nominal_MPa"] - an0["sigma_nominal_MPa"]   # analitik tork katkısı
    sigma_fem = fem["vm_max_MPa"] + max(sigma_torque, 0)
    allow = an["sigma_allow_MPa"]
    return {
        "tilt_deg": fem["tilt_mag_deg"], "f1_Hz": f1_fem, "sigma_MPa": sigma_fem, "sigma_allow_MPa": allow,
        "SF_yield": mat.sigma_y * mat.k_proc / sigma_fem,
        "ok": {"tilt": fem["tilt_mag_deg"] <= req.tilt_max_deg * 1.005,
               "frequency": f1_fem >= req.f1_min * 0.995,
               "stress": sigma_fem <= allow * 1.005},
    }


def run_loop(mat, kind, cad_dir: Path, h_mesh=2.5, max_iter=6, log=print):
    cal = dict(NO_CAL)
    history = []
    for it in range(1, max_iter + 1):
        sol = op.design(mat, kind, cal=cal, cross_check=(it == 1), n_starts=25)
        x = sol["x_round"]
        body, info = cad_model.build(*x)
        stem = cad_dir / f"_iter_{mat.key}_{kind}"
        vol = cad_model.export(body, stem)
        fem = fv.solve(stem.with_suffix(".step"), x, mat, h_mesh, info["motor_bolt_xy"], info["t_pad"])
        acc = fem_acceptance(x, mat, fem)
        rec = {"iter": it, "x": x, "mass_g_model": sol["eval"]["mass_kg"] * 1e3, "mass_g_cad": vol * mat.rho * 1e3,
               "cal_used": dict(cal), "fem": {k: v for k, v in fem.items() if not k.startswith("_")},
               "acceptance": acc, "active": sol["active"], "solution": sol}
        history.append(rec)
        log(f"  [{mat.key}/{kind}] it{it}: x={x} m={rec['mass_g_cad']:.2f} g  FEM tilt={acc['tilt_deg']:.3f}° "
            f"f1={acc['f1_Hz']:.1f} Hz σ={acc['sigma_MPa']:.2f}/{acc['sigma_allow_MPa']:.1f} MPa  ok={acc['ok']}")
        if all(acc["ok"].values()):
            break
        cal = calibration_from_fem(x, mat, fem, cal)
    return history
