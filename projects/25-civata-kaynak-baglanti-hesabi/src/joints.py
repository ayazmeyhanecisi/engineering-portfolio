"""Cıvatalı bağlantı (VDI 2230 Kısım 1 yaklaşımı, eksenel yüklü merkezî bağlantı) ve kaynak grubu (birim çizgi yöntemi + FAT S–N) hesabı.

Birimler: N, mm, MPa (N/mm²).
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
import math
import numpy as np

E_STEEL = 205_000.0

# ISO 261 kaba diş adımları ve ISO 4032/4762 baş ölçüleri (altıgen baş: anahtar ağzı s → d_W ≈ 0,95·s alt sınırı yerine tipik değer)
COARSE = {6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0, 16: 2.0, 20: 2.5, 24: 3.0}
D_W = {6: 8.9, 8: 11.6, 10: 14.6, 12: 16.6, 14: 19.6, 16: 22.5, 20: 28.2, 24: 33.6}       # baş oturma çapı (ISO 4017 d_w,min)
D_H = {6: 6.6, 8: 9.0, 10: 11.0, 12: 13.5, 14: 15.5, 16: 17.5, 20: 22.0, 24: 26.0}       # delik (orta seri, ISO 273)
GRADES = {"8.8": (640.0, 800.0), "10.9": (940.0, 1040.0), "12.9": (1100.0, 1220.0)}   # Rp0,2 (d ≤ 16 için 8.8), Rm
TIGHTEN = {"Tork anahtarı (α_A 1,6)": 1.6, "Hassas tork / açı kontrollü (α_A 1,4)": 1.4, "Akma kontrollü (α_A 1,0)": 1.0}


def thread(d):
    P = COARSE[d]
    d2 = d - 0.64952 * P
    d3 = d - 1.22687 * P
    As = math.pi / 4 * ((d2 + d3) / 2) ** 2
    return {"P": P, "d2": d2, "d3": d3, "As": As, "Ad3": math.pi / 4 * d3**2, "AN": math.pi / 4 * d**2}


def rp02(grade, d):
    rp, rm = GRADES[grade]
    if grade == "8.8" and d > 16:
        rp, rm = 660.0, 830.0
    return rp, rm


@dataclass
class BoltCase:
    d: int = 12
    grade: str = "10.9"
    l_K: float = 40.0              # sıkıştırma boyu [mm]
    D_A: float = 40.0              # sıkıştırılan parçaların eşdeğer dış çapı [mm]
    E_P: float = 205_000.0         # parça elastisite modülü
    F_A_max: float = 12_000.0      # eksenel işletme yükü (cıvata başına) üst
    F_A_min: float = 0.0
    F_Kerf: float = 5_000.0        # gerekli en küçük kalan sıkıştırma (sızdırmazlık / kayma)
    alpha_A: float = 1.6
    mu_G: float = 0.12
    mu_K: float = 0.12
    n_load: float = 0.5            # yük giriş faktörü n
    p_G: float = 700.0             # parça malzemesi sınır yüzey basıncı [MPa] (temsilî)
    nu: float = 0.9                # montajda akma sınırının kullanım oranı
    f_Z: float | None = None       # oturma miktarı [µm]; None → VDI tablosu (Rz < 10: diş 3 + baş 2,5 + somun 2,5 + iç ara yüz 1,5)
    interfaces: int = 1


def bolt_compliance(c: BoltCase):
    """δ_S [mm/N]: baş (0,5d, A_N), serbest gövde (l_K − serbest diş), serbest diş (A_d3), somunla kavrayan diş (0,5d, A_d3) + somun (0,4d, A_N).
    Tam dişli olmayan cıvata: serbest diş boyu ≈ 2P ... burada basitçe gövde = l_K − 2d varsayılmadı; gövde l_K − l_Gew, l_Gew = 1,0d."""
    t = thread(c.d); E = E_STEEL
    l_gew = min(1.0 * c.d, c.l_K)
    l_shank = c.l_K - l_gew
    dS = (0.5 * c.d / (E * t["AN"]) + l_shank / (E * t["AN"]) + l_gew / (E * t["Ad3"])
          + 0.5 * c.d / (E * t["Ad3"]) + 0.4 * c.d / (E * t["AN"]))
    return dS


def plate_compliance(c: BoltCase, w=1.0):
    """VDI 2230 (2003/2015) ikame koni modeli, geçme cıvatalı bağlantı (DSV, w = 1)."""
    dW, dh = D_W[c.d], D_H[c.d]
    beta_L = c.l_K / dW
    y = c.D_A / dW
    tan_phi = 0.362 + 0.032 * math.log(beta_L / 2) + 0.153 * math.log(y)
    DA_gr = dW + w * c.l_K * tan_phi
    if c.D_A >= DA_gr:   # yalnız koni
        num = (dW + dh) * (dW + w * c.l_K * tan_phi - dh)
        den = (dW - dh) * (dW + w * c.l_K * tan_phi + dh)
        return 2 * math.log(num / den) / (w * c.E_P * math.pi * dh * tan_phi), tan_phi, DA_gr
    # koni + kovan
    lV = (c.D_A - dW) / (2 * tan_phi)
    lH = c.l_K - 2 * lV / w
    num = (dW + dh) * (c.D_A - dh); den = (dW - dh) * (c.D_A + dh)
    dV = 2 / (w * dh * math.pi * tan_phi) * math.log(num / den)
    dH = 4 * lH / (c.D_A**2 - dh**2) / math.pi
    return (dV + dH) / c.E_P, tan_phi, DA_gr


def assembly_preload(c: BoltCase):
    """F_M,zul: montajda burulma + çekme bileşik gerilmesi ν·Rp0,2'ye ulaşır (VDI 2230 R7)."""
    t = thread(c.d); rp, _ = rp02(c.grade, c.d)
    d0 = (t["d2"] + t["d3"]) / 2
    A0 = t["As"]
    k = 1.5 * t["d2"] / d0 * (t["P"] / (math.pi * t["d2"]) + 1.155 * c.mu_G)
    return c.nu * rp * A0 / math.sqrt(1 + 3 * k**2)


def tightening_torque(c: BoltCase, F_M):
    t = thread(c.d)
    D_Km = (D_W[c.d] + D_H[c.d]) / 2
    return F_M * (0.16 * t["P"] + 0.58 * t["d2"] * c.mu_G + D_Km / 2 * c.mu_K)


def analyse_bolt(c: BoltCase):
    t = thread(c.d); rp, rm = rp02(c.grade, c.d)
    dS = bolt_compliance(c); dP, tan_phi, DA_gr = plate_compliance(c)
    Phi_K = dP / (dS + dP)
    Phi = c.n_load * Phi_K
    fZ = (c.f_Z if c.f_Z is not None else 3.0 + 2.5 + 2.5 + 1.5 * c.interfaces) * 1e-3     # mm
    F_Z = fZ / (dS + dP)
    F_Mmin_req = c.F_Kerf + (1 - Phi) * c.F_A_max + F_Z
    F_Mmax_req = c.alpha_A * F_Mmin_req
    F_Mzul = assembly_preload(c)
    # işletme gerilmesi (VDI R8): F_Smax = F_Mzul + Φ F_A, burulma %50 kalıntı
    F_Smax = F_Mzul + Phi * c.F_A_max
    d0 = (t["d2"] + t["d3"]) / 2
    sigma_z = F_Smax / t["As"]
    M_G = F_Mzul * t["d2"] / 2 * (t["P"] / (math.pi * t["d2"]) + 1.155 * c.mu_G)
    tau = M_G / (math.pi * d0**3 / 16)
    sigma_red_B = math.sqrt(sigma_z**2 + 3 * (0.5 * tau) ** 2)
    S_F = rp / sigma_red_B
    # yorulma (VDI R9): σ_a = Φ (F_Amax − F_Amin) / (2 A_s) ≤ σ_ASV
    sigma_a = Phi * (c.F_A_max - c.F_A_min) / (2 * t["As"])
    sigma_ASV = 0.85 * (150 / c.d + 45)            # ısıl işlemden önce ovalanmış diş (VDI 2230 R9, muhafazakâr)
    S_D = sigma_ASV / sigma_a if sigma_a > 0 else math.inf
    # yüzey basıncı (VDI R10): baş altında, montajdaki en büyük ön gerilme ile
    A_p = math.pi / 4 * (D_W[c.d] ** 2 - D_H[c.d] ** 2)
    p_max = (F_Mzul + Phi * c.F_A_max) / A_p
    S_p = c.p_G / p_max
    # kalan sıkıştırma (montaj alt sınırı ile)
    F_Mmin_avail = F_Mzul / c.alpha_A
    F_KR = F_Mmin_avail - (1 - Phi) * c.F_A_max - F_Z
    MA = tightening_torque(c, F_Mzul)
    checks = {"Montaj ön gerilmesi (F_Mzul ≥ F_Mmax)": F_Mzul >= F_Mmax_req, "İşletme gerilmesi (S_F ≥ 1,0)": S_F >= 1.0,
              "Yorulma (S_D ≥ 1,2)": S_D >= 1.2, "Yüzey basıncı (S_p ≥ 1,0)": S_p >= 1.0, "Kalan sıkıştırma (F_KR ≥ F_Kerf)": F_KR >= c.F_Kerf}
    return {"thread": t, "Rp02": rp, "Rm": rm, "delta_S": dS, "delta_P": dP, "tan_phi": tan_phi, "DA_gr": DA_gr, "Phi_K": Phi_K, "Phi": Phi,
            "f_Z_um": fZ * 1e3, "F_Z": F_Z, "F_Mmin_req": F_Mmin_req, "F_Mmax_req": F_Mmax_req, "F_Mzul": F_Mzul, "F_Smax": F_Smax,
            "sigma_red_B": sigma_red_B, "S_F": S_F, "sigma_a": sigma_a, "sigma_ASV": sigma_ASV, "S_D": S_D, "p_max": p_max, "S_p": S_p,
            "F_KR": F_KR, "M_A_Nm": MA / 1e3, "checks": checks, "ok": all(checks.values())}


# ------------------------------------------------------------------ kaynak grubu
@dataclass
class WeldGroup:
    """Kolona kaynaklı konsol: iki düşey köşe kaynağı (boy h, aralık b), dış merkezli düşey yük P (kaynak grubu merkezine uzaklık e)."""
    h: float = 150.0
    b: float = 100.0
    e: float = 200.0
    P_max: float = 20_000.0
    P_min: float = 0.0
    fu: float = 510.0               # S355 çekme dayanımı (EN 10025, t ≤ 40)
    beta_w: float = 0.9
    gamma_M2: float = 1.25
    FAT: float = 36.0               # IIW: yük taşıyan köşe kaynağı, kök çatlağı, boğaz gerilmesi (temsilî sınıf)
    m: float = 3.0
    N: float = 2e6
    gamma_Mf: float = 1.15
    gamma_F: float = 1.5            # statik tasarımda değişken yük katsayısı (EN 1990)
    a_min: float = 3.0              # en küçük uygulanabilir boğaz kalınlığı


def weld_unit_props(g: WeldGroup):
    """Birim çizgi (boğaz = 1 mm) özellikleri: alan A_u = 2h; kutupsal atalet J_u = h(3b² + h²)/6 (iki paralel düşey çizgi)."""
    return 2 * g.h, g.h * (3 * g.b**2 + g.h**2) / 6


def weld_stress_per_unit(g: WeldGroup, P):
    """Birim boğazdaki en büyük bileşke kayma gerilmesi (köşe noktası): doğrudan kesme + burulma."""
    A_u, J_u = weld_unit_props(g)
    tau_d = P / A_u                                   # düşey
    r_x, r_y = g.b / 2, g.h / 2
    tau_tx = P * g.e * r_y / J_u                      # burulma bileşenleri
    tau_ty = P * g.e * r_x / J_u
    return math.hypot(tau_tx, tau_d + tau_ty)


def weld_required_throat(g: WeldGroup):
    f_vw = g.fu / (math.sqrt(3) * g.beta_w * g.gamma_M2)            # EN 1993-1-8 basitleştirilmiş yöntem
    t1 = weld_stress_per_unit(g, g.gamma_F * g.P_max)
    a_static = t1 / f_vw
    d_sigma_R = g.FAT * (2e6 / g.N) ** (1 / g.m) / g.gamma_Mf
    t_range = weld_stress_per_unit(g, g.P_max - g.P_min)
    a_fat = t_range / d_sigma_R
    a_req = max(a_static, a_fat, g.a_min)
    gov = "yorulma" if a_fat >= max(a_static, g.a_min) else ("statik" if a_static >= g.a_min else "en küçük boğaz")
    return {"f_vw": f_vw, "a_static": a_static, "d_sigma_R": d_sigma_R, "a_fatigue": a_fat, "a_req": a_req,
            "governing": gov, "tau_unit": t1}
