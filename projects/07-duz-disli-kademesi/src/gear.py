"""Düz dişli çifti: AGMA 2001 tabanlı eğilme ve yüzey (temas) gerilmesi, emniyet katsayıları (SI birimleri).

Kaynak denklemler: Shigley, Mechanical Engineering Design, Bölüm 14 (AGMA eğilme Eş. 14-15, temas Eş. 14-16).
Basitleştirmeler (açıkça): geometri faktörü J yerine Lewis form faktörü Y kullanılır (J ≈ Y·(mN etkisi ihmal) → konservatif değil,
bu yüzden ayrı bir katsayı ile karşılaştırılmaz); Ks = 1, Cf = 1, KB = 1; K_R = 1 (R = 0,99).
"""
from __future__ import annotations
from dataclasses import dataclass
import math

import numpy as np

# Lewis form faktörü Y (20° tam derinlik) – Shigley Tablo 14-2
_LEWIS = [(12, .245), (13, .261), (14, .277), (15, .290), (16, .296), (17, .303), (18, .309), (19, .314), (20, .322), (21, .328),
          (22, .331), (24, .337), (26, .346), (28, .353), (30, .359), (34, .371), (38, .384), (43, .397), (50, .409), (60, .422),
          (75, .435), (100, .447), (150, .460), (300, .472), (400, .480)]
MODULES = [1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0]   # ISO 54 1. seri, mm


def lewis_Y(z):
    zs, ys = zip(*_LEWIS)
    return float(np.interp(z, zs, ys))


@dataclass
class Material:
    name: str
    HB: float
    E: float = 207000.0   # MPa
    nu: float = 0.30
    rho: float = 7.85e-6  # kg/mm³

    @property
    def St(self):          # AGMA grade 1 eğilme dayanımı, MPa (Shigley Şek. 14-2)
        return 0.533 * self.HB + 88.3

    @property
    def Sc(self):          # AGMA grade 1 temas dayanımı, MPa (Shigley Şek. 14-5)
        return 2.22 * self.HB + 200.0


@dataclass
class Duty:
    P_kW: float = 5.0
    n1_rpm: float = 1450.0
    ratio: float = 4.0
    ratio_tol: float = 0.02
    life_h: float = 20000.0
    Ko: float = 1.25       # orta darbeli tahrik (varsayım)
    Qv: int = 7
    phi_deg: float = 20.0
    SF_min: float = 1.5
    SH_min: float = 1.2


def Kv(V, Qv):
    B = 0.25 * (12 - Qv) ** (2 / 3); A = 50 + 56 * (1 - B)
    return ((A + math.sqrt(200 * V)) / A) ** B


def Km(F_mm, d1_mm):
    """AGMA yük dağılım faktörü, ticari kapalı dişli, Cmc = Cpm = Ce = 1 (inç bazlı formül, mm'den çevrilir)."""
    F = F_mm / 25.4; d = d1_mm / 25.4
    r = max(F / (10 * d), 0.05)                       # AGMA: F/(10d) < 0,05 ise 0,05 alınır
    Cpf = r - 0.025 if F <= 1 else r - 0.0375 + 0.0125 * F
    Cma = 0.127 + 0.0158 * F - 0.930e-4 * F**2
    return 1 + 1.0 * (Cpf * 1.0 + Cma * 1.0)


def YN(N):
    return 1.3558 * N ** -0.0178


def ZN(N):
    return 1.4488 * N ** -0.023


def Cp(m1: Material, m2: Material):
    return math.sqrt(1 / (math.pi * ((1 - m1.nu**2) / m1.E + (1 - m2.nu**2) / m2.E)))


def analyse(m, z1, z2, F, duty: Duty, mat1: Material, mat2: Material):
    phi = math.radians(duty.phi_deg)
    d1, d2 = m * z1, m * z2
    V = math.pi * d1 / 1000 * duty.n1_rpm / 60            # m/s
    Wt = duty.P_kW * 1000 / V                               # N
    kv, km = Kv(V, duty.Qv), Km(F, d1)
    N1 = duty.life_h * 60 * duty.n1_rpm; N2 = N1 / (z2 / z1)
    out = {"m": m, "z1": z1, "z2": z2, "F": F, "d1": d1, "d2": d2, "a": (d1 + d2) / 2, "V": V, "Wt": Wt, "Kv": kv, "Km": km,
           "ratio": z2 / z1}
    for k, z, mat, N in ((1, z1, mat1, N1), (2, z2, mat2, N2)):
        Y = lewis_Y(z)
        sig = Wt * duty.Ko * kv * km / (F * m * Y)          # AGMA eğilme (Ks = KB = 1, J → Y)
        out[f"sigma_b{k}"] = sig
        out[f"SF{k}"] = mat.St * YN(N) / sig
    mG = z2 / z1
    I = math.cos(phi) * math.sin(phi) / 2 * mG / (mG + 1)
    sc = Cp(mat1, mat2) * math.sqrt(Wt * duty.Ko * kv * km / (d1 * F * I))
    out["sigma_c"] = sc; out["I"] = I
    out["SH1"] = mat1.Sc * ZN(N1) / sc
    out["SH2"] = mat2.Sc * ZN(N2) / sc
    vol = math.pi / 4 * (d1**2 + d2**2) * F
    out["mass_kg"] = vol * mat1.rho
    out["SF"] = min(out["SF1"], out["SF2"]); out["SH"] = min(out["SH1"], out["SH2"])
    out["ok"] = out["SF"] >= duty.SF_min and out["SH"] >= duty.SH_min
    return out


def hertz_cylinders(Fn, L, r1, r2, E1, E2, nu1, nu2):
    """Bağımsız kontrol: iki paralel silindir arası maksimum Hertz basıncı."""
    Estar = 1 / ((1 - nu1**2) / E1 + (1 - nu2**2) / E2)
    R = 1 / (1 / r1 + 1 / r2)
    return math.sqrt(Fn * Estar / (math.pi * L * R))
