"""Analitik model: değişken kesitli T konsol kol + motor tablası (FEM ile kalibre edilir).

Tasarım vektörü x = (w, t, b, h, tp)
  w, t : alt flanş genişliği / kalınlığı
  b, h : orta kanat (rib) kalınlığı / yüksekliği (flanş üstünden, kökte)
  tp   : motor tablası kalınlığı (etkin: max(tp, t))

Geometri (yan görünüş):
- Flanş, tabla kenarına (x=Lb=L-D_pad/2) 45° rampa ile t → tp kalınlaşır (keskin basamak yok).
- Kanat, motor tabanına çarpmaması için x_end = L - D_motor/2 - boşlukta biter; son kısmı 45° pahlıdır
  ve tabla üst yüzeyi seviyesinde sıfırlanır.
Kol, x=0 (ankastre) ile x=Lb arasında Euler-Bernoulli kirişidir; I(x) değişken olduğu için çökme ve dönme
sayısal integralle bulunur. Tabla ideal olarak rijittir; gerçek esneklik FEM ile kalibre edilir:
  δ_ek = c_d·F/(E·tp³),  θ_ek = c_t·F/(E·tp³)  (plaka teorisi ölçeklemesi),  σ_kontrol = Kt·σ_max
"""
from __future__ import annotations
import math
from dataclasses import dataclass

import numpy as np
from scipy.integrate import simpson

from params import GEOM, LOADS, REQ, Material

N_X = 401
NO_CAL = {"c_d": 0.0, "c_t": 0.0, "Kt": 1.0}


@dataclass
class Section:
    A: object
    ybar: object
    Iy: object
    Iz: object
    H: object


def section(w, t, b, h) -> Section:
    """Flanş (w×t) + üstünde kanat (b×h). t ve h numpy dizisi olabilir."""
    A1, A2 = w * t, b * h
    A = A1 + A2
    y1, y2 = t / 2, t + h / 2
    ybar = (A1 * y1 + A2 * y2) / A
    Iy = w * t**3 / 12 + A1 * (y1 - ybar) ** 2 + b * h**3 / 12 + A2 * (y2 - ybar) ** 2
    Iz = t * w**3 / 12 + h * b**3 / 12
    return Section(A, ybar, Iy, Iz, t + h)


def t_pad_eff(t, tp):
    return max(tp, t)


def profile(x, t, h, tp, g=GEOM):
    """x konumlarında flanş kalınlığı tf(x) ve kanat yüksekliği hr(x) (flanş üstünden)."""
    x = np.asarray(x, float)
    tpe = t_pad_eff(t, tp)
    Lb = g.L - g.D_pad / 2
    xf0 = Lb - (tpe - t)
    tf = t + np.clip(x - xf0, 0, None) * (1.0 if tpe > t else 0.0)
    tf = np.minimum(tf, tpe)
    if h <= 0:
        return tf, np.zeros_like(x)
    x_end = g.L - g.D_motor / 2 - g.motor_clearance
    top_full, top_end = t + h, tpe
    x1 = max(x_end - (top_full - top_end), 0.0)
    s = np.clip((x - x1) / max(x_end - x1, 1e-9), 0, 1)
    top = top_full - (top_full - top_end) * s
    top = np.where(x > x_end, tpe, top)
    return tf, np.maximum(top - tf, 0.0)


def geometry_marks(t, h, tp, g=GEOM):
    tpe = t_pad_eff(t, tp)
    Lb = g.L - g.D_pad / 2
    x_end = g.L - g.D_motor / 2 - g.motor_clearance
    return {"Lb": Lb, "flange_ramp_start": Lb - (tpe - t), "rib_end": x_end,
            "rib_taper_start": max(x_end - (t + h - tpe), 0.0) if h > 0 else None, "t_pad": tpe}


def masses(x, mat: Material):
    w, t, b, h, tp = x
    g = GEOM
    Lb = g.L - g.D_pad / 2
    xs = np.linspace(0, Lb, N_X)
    tf, hr = profile(xs, t, h, tp)
    m_beam = (w * simpson(tf, x=xs) + b * simpson(hr, x=xs)) * mat.rho
    tpe = t_pad_eff(t, tp)
    xe = np.linspace(Lb, g.L, 41)
    tfe, hre = profile(xe, t, h, tp)
    m_rib_ext = b * simpson(hre, x=xe) * mat.rho
    holes = 4 * math.pi * g.d_bolt**2 / 4 + math.pi * g.d_shaft**2 / 4
    m_pad = (math.pi * g.D_pad**2 / 4 - holes) * tpe * mat.rho + m_rib_ext
    H = t + h
    w_root = max(w, g.w_root_min)
    m_root = (w_root * g.L_root * H - 2 * math.pi * g.d_bolt**2 / 4 * H) * mat.rho
    return {"beam": m_beam, "pad": m_pad, "root": m_root, "total": m_beam + m_pad + m_root}


def evaluate(x, mat: Material, loads=LOADS, req=REQ, cal=None) -> dict:
    w, t, b, h, tp = x
    cal = {**NO_CAL, **(cal or {})}
    g = GEOM
    E = mat.E
    F = loads.n * loads.T_max
    Qd = loads.n * loads.Q_max
    Lb = g.L - g.D_pad / 2
    a = g.D_pad / 2
    tpe = t_pad_eff(t, tp)

    xs = np.linspace(0, Lb, N_X)
    tf, hr = profile(xs, t, h, tp)
    s = section(w, tf, b, hr)
    M = F * (g.L - xs)
    kappa = M / (E * s.Iy)
    theta_b = simpson(kappa, x=xs)
    delta_b = simpson(kappa * (Lb - xs), x=xs)
    th_pad = cal["c_t"] * F / (E * tpe**3)
    d_pad = cal["c_d"] * F / (E * tpe**3)
    theta = theta_b + th_pad
    delta_motor = delta_b + theta_b * a + d_pad
    tilt_deg = math.degrees(theta)

    has_rib = hr > 1e-9
    sig_bot = M * s.ybar / s.Iy + Qd * (w / 2) / s.Iz
    sig_top = M * (s.H - s.ybar) / s.Iy + Qd * np.where(has_rib, b / 2, w / 2) / s.Iz
    sig = np.maximum(sig_bot, sig_top)
    i_max = int(np.argmax(sig))
    sigma_nom = float(sig[i_max])
    sigma_max = cal["Kt"] * sigma_nom
    sigma_allow = mat.sigma_y * mat.k_proc / loads.SF

    s0 = section(w, t, b, h)
    if h > 0:
        sig_rib = F * g.L * (s0.H - s0.ybar) / s0.Iy
        sig_cr = 0.425 * math.pi**2 * E / (12 * (1 - mat.nu**2)) * (b / h) ** 2
        buckling_ratio = sig_cr / (loads.SF_buckling * sig_rib)
    else:
        sig_rib = sig_cr = float("nan")
        buckling_ratio = float("inf")

    m = masses(x, mat)
    k = F / delta_motor * 1e3
    m_eff = loads.m_motor + m["pad"] + 33 / 140 * m["beam"]
    f1 = math.sqrt(k / m_eff) / (2 * math.pi)

    return {
        "x": {"w": w, "t": t, "b": b, "h": h, "tp": tp},
        "A_root_mm2": float(s0.A), "Iy_root_mm4": float(s0.Iy), "Iz_root_mm4": float(s0.Iz),
        "ybar_root_mm": float(s0.ybar), "marks": geometry_marks(t, h, tp),
        "F_design_N": F, "Q_design_Nmm": Qd,
        "delta_motor_mm": float(delta_motor), "tilt_deg": tilt_deg,
        "pad_extra_delta_mm": d_pad, "pad_extra_tilt_deg": math.degrees(th_pad),
        "sigma_nominal_MPa": sigma_nom, "Kt": cal["Kt"], "sigma_max_MPa": sigma_max,
        "x_sigma_max_mm": float(xs[i_max]), "sigma_allow_MPa": sigma_allow,
        "SF_yield": mat.sigma_y * mat.k_proc / sigma_max,
        "sigma_rib_MPa": sig_rib, "sigma_cr_rib_MPa": sig_cr, "buckling_ratio": buckling_ratio,
        "f1_Hz": f1, "k_N_per_m": k, "m_eff_kg": m_eff,
        "mass_kg": m["total"], "mass_parts_kg": m,
        "checks": {
            "stress": sigma_max <= sigma_allow * (1 + 1e-9),
            "tilt": tilt_deg <= req.tilt_max_deg * (1 + 1e-9),
            "frequency": f1 >= req.f1_min * (1 - 1e-9),
            "buckling": buckling_ratio >= 1 - 1e-9,
        },
    }


def constraint_margins(x, mat: Material, loads=LOADS, req=REQ, cal=None):
    r = evaluate(x, mat, loads, req, cal)
    return [
        1 - r["sigma_max_MPa"] / r["sigma_allow_MPa"],
        1 - r["tilt_deg"] / req.tilt_max_deg,
        r["f1_Hz"] / req.f1_min - 1,
        min(r["buckling_ratio"], 10.0) - 1,
    ]
