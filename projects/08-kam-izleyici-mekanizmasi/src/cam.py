"""Disk kam + öteleme yapan makaralı izleyici (eksen kaçıklığı e): hareket yasaları, profil, basınç açısı, eğrilik, sıçrama kontrolü.

Kaynak: Norton, Design of Machinery (Bölüm 8); Shigley & Uicker, Theory of Machines and Mechanisms.
Açı θ [rad] kam dönüşü; s(θ) izleyici yer değiştirmesi [mm].
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


# --- normalize hareket yasaları: x = θ/β ∈ [0,1] → y, y', y'', y''' (x'e göre)
def law(name, x):
    x = np.asarray(x, float)
    if name == "basit_harmonik":
        y = (1 - np.cos(np.pi * x)) / 2
        d1 = np.pi / 2 * np.sin(np.pi * x); d2 = np.pi**2 / 2 * np.cos(np.pi * x); d3 = -np.pi**3 / 2 * np.sin(np.pi * x)
    elif name == "sikloidal":
        y = x - np.sin(2 * np.pi * x) / (2 * np.pi)
        d1 = 1 - np.cos(2 * np.pi * x); d2 = 2 * np.pi * np.sin(2 * np.pi * x); d3 = 4 * np.pi**2 * np.cos(2 * np.pi * x)
    elif name == "polinom_345":
        y = 10 * x**3 - 15 * x**4 + 6 * x**5
        d1 = 30 * x**2 - 60 * x**3 + 30 * x**4; d2 = 60 * x - 180 * x**2 + 120 * x**3; d3 = 60 - 360 * x + 360 * x**2
    elif name == "polinom_4567":
        y = 35 * x**4 - 84 * x**5 + 70 * x**6 - 20 * x**7
        d1 = 140 * x**3 - 420 * x**4 + 420 * x**5 - 140 * x**6
        d2 = 420 * x**2 - 1680 * x**3 + 2100 * x**4 - 840 * x**5
        d3 = 840 * x - 5040 * x**2 + 8400 * x**3 - 4200 * x**4
    else:
        raise ValueError(name)
    return y, d1, d2, d3


LAWS = ["basit_harmonik", "sikloidal", "polinom_345", "polinom_4567"]


@dataclass
class Program:
    h: float = 25.0                    # strok, mm
    beta_rise: float = np.radians(120)
    dwell_top: float = np.radians(60)
    beta_ret: float = np.radians(120)  # kalan 60° alt bekleme
    rpm: float = 300.0


def motion(prog: Program, lawname: str, n=3601):
    """θ ∈ [0, 2π): s, ds/dθ, d²s/dθ², d³s/dθ³ (mm, mm/rad, ...)."""
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    s = np.zeros(n); v = np.zeros(n); a = np.zeros(n); j = np.zeros(n)
    b1, d, b2 = prog.beta_rise, prog.dwell_top, prog.beta_ret
    m1 = th < b1
    y, d1, d2, d3 = law(lawname, th[m1] / b1)
    s[m1], v[m1], a[m1], j[m1] = prog.h * y, prog.h * d1 / b1, prog.h * d2 / b1**2, prog.h * d3 / b1**3
    m2 = (th >= b1) & (th < b1 + d); s[m2] = prog.h
    m3 = (th >= b1 + d) & (th < b1 + d + b2)
    y, d1, d2, d3 = law(lawname, (th[m3] - b1 - d) / b2)
    s[m3], v[m3], a[m3], j[m3] = prog.h * (1 - y), -prog.h * d1 / b2, -prog.h * d2 / b2**2, -prog.h * d3 / b2**3
    return th, s, v, a, j


def time_derivs(prog, v, a, j):
    w = prog.rpm * 2 * np.pi / 60
    return v * w / 1000, a * w**2 / 1000, j * w**3 / 1000      # m/s, m/s², m/s³


def pressure_angle(Rb, Rr, e, s, v):
    """Öteleme yapan makaralı izleyici: tanφ = (v − e)/(√(Rp² − e²) + s), Rp = Rb + Rr (asal daire)."""
    Rp = Rb + Rr
    return np.arctan2(v - e, np.sqrt(Rp**2 - e**2) + s)


def pitch_curve(Rb, Rr, e, th, s):
    """Asal eğri (makara merkezinin kama göre yolu). Kam saat yönünün tersine dönerken izleyici +y'de."""
    Rp = Rb + Rr
    d = np.sqrt(Rp**2 - e**2) + s
    # izleyici çerçevesinde merkez (e, d); kam çerçevesine −θ dönüşü
    x = e * np.cos(th) + d * np.sin(th)
    y = -e * np.sin(th) + d * np.cos(th)
    return x, y


def curvature_radius(x, y, th):
    """Kapalı eğri için işaretli eğrilik yarıçapı (sonlu fark, periyodik)."""
    dth = th[1] - th[0]
    dx = (np.roll(x, -1) - np.roll(x, 1)) / (2 * dth); dy = (np.roll(y, -1) - np.roll(y, 1)) / (2 * dth)
    ddx = (np.roll(x, -1) - 2 * x + np.roll(x, 1)) / dth**2; ddy = (np.roll(y, -1) - 2 * y + np.roll(y, 1)) / dth**2
    rho = (dx**2 + dy**2) ** 1.5 / (dx * ddy - dy * ddx)
    # işaret kuralı: dışbükey (kam merkezine göre) bölge pozitif olsun → eğri saat yönünde dolaşılıyorsa işareti çevir
    signed_area = 0.5 * np.sum(x * dy - y * dx) * dth
    return rho if signed_area > 0 else -rho


def cam_profile(x, y, Rr):
    """Gerçek kam yüzeyi: asal eğrinin içe doğru Rr kadar ofseti."""
    dx = np.gradient(x); dy = np.gradient(y)
    L = np.hypot(dx, dy)
    nx, ny = dy / L, -dx / L          # saat yönü teğete göre dışa normal (eğri saat yönünde ilerliyor)
    # dışa bakan normali seç (merkezden uzaklaşan)
    sign = np.sign(np.mean(nx * x + ny * y))
    return x - sign * Rr * nx, y - sign * Rr * ny


def min_base_radius(prog, lawname, Rr, e, phi_max_deg=30.0, Rb_grid=np.arange(10, 120.01, 0.5)):
    th, s, v, a, j = motion(prog, lawname)
    for Rb in Rb_grid:
        if Rb + Rr <= abs(e):
            continue
        phi = np.degrees(np.abs(pressure_angle(Rb, Rr, e, s, v)))
        x, y = pitch_curve(Rb, Rr, e, th, s)
        rho = curvature_radius(x, y, th)
        rho_convex_min = np.min(rho[rho > 0]) if np.any(rho > 0) else np.inf
        concave = np.any(rho < 0)
        if phi.max() <= phi_max_deg and rho_convex_min > 1.5 * Rr and not concave:
            return float(Rb), float(phi.max()), float(rho_convex_min)
    return None


def spring_check(prog, lawname, m_kg, k_N_per_mm, preload_N):
    """Sıçrama (jump) kontrolü. İzleyici için Newton: F_c − k·s − F_0 = m·a  →  F_c = k·s + F_0 + m·a ≥ 0 olmalı
    (negatif ivmeli bölgelerde yay, izleyiciyi kama bastırmaya yetmezse temas kopar)."""
    th, s, v, a, j = motion(prog, lawname)
    acc = time_derivs(prog, v, a, j)[1]
    Fc = k_N_per_mm * s + preload_N + m_kg * acc
    return th, Fc
