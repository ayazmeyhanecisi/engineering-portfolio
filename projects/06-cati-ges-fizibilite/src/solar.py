"""Saatlik güneş ışınımı ve PV üretim modeli (dış veri/API kullanmaz).

Zincir: günlük dış-atmosfer ışınımı H0 (Duffie–Beckman) → aylık berraklık indeksi K_T (girdi) → günlük difüz oranı (Erbs) →
saatlik dağıtım (Collares-Pereira–Rabl r_t, Liu–Jordan r_d) → eğik yüzey (izotropik gökyüzü, Liu–Jordan) →
hücre sıcaklığı (NOCT) → DC güç (sıcaklık katsayısı) → sistem kayıpları + evirici verimi → AC enerji.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np

GSC = 1367.0  # W/m²
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


@dataclass
class Site:
    lat: float = 38.7                 # ° (İç Anadolu ölçeğinde bir enlem – varsayım)
    # aylık ortalama berraklık indeksi K_T ve gündüz ortalama sıcaklık (°C) – VARSAYIM (ölçüm değil); kendi verinle değiştir
    KT: tuple = (0.45, 0.50, 0.54, 0.56, 0.60, 0.66, 0.69, 0.68, 0.65, 0.57, 0.49, 0.43)
    Ta: tuple = (2, 4, 9, 14, 19, 24, 28, 28, 23, 16, 9, 4)
    albedo: float = 0.2


@dataclass
class PV:
    tilt: float = 30.0
    azimuth: float = 0.0              # 0 = güney, + batı
    gamma: float = -0.0035            # 1/K
    noct: float = 45.0
    losses: float = 0.14              # kablo, kirlenme, uyumsuzluk, gölge
    inv_eff: float = 0.96


def declination(n):
    return np.radians(23.45) * np.sin(2 * np.pi * (284 + n) / 365)


def sunset_angle(lat_r, d):
    return np.arccos(np.clip(-np.tan(lat_r) * np.tan(d), -1, 1))


def H0_daily(lat, n):
    """Günlük yatay dış-atmosfer ışınımı [J/m²] (Duffie–Beckman Eş. 1.10.3)."""
    phi = np.radians(lat); d = declination(n); ws = sunset_angle(phi, d)
    return 24 * 3600 * GSC / np.pi * (1 + 0.033 * np.cos(2 * np.pi * n / 365)) * (
        np.cos(phi) * np.cos(d) * np.sin(ws) + ws * np.sin(phi) * np.sin(d))


def erbs_daily(KT, ws):
    ws_deg = np.degrees(ws)
    lo = 1.0 - 0.2727 * KT + 2.4495 * KT**2 - 11.9514 * KT**3 + 9.3879 * KT**4
    hi = 1.0 + 0.2832 * KT - 2.5557 * KT**2 + 0.8448 * KT**3
    f_lo = np.where(KT < 0.715, lo, 0.143)
    f_hi = np.where(KT < 0.722, hi, 0.175)
    return np.where(ws_deg <= 81.4, f_lo, f_hi)


def hourly_year(site: Site, pv: PV):
    """8760 saatlik dizi: eğik düzlem ışınımı G_t [W/m²], hücre sıcaklığı, AC güç / kWp [kW/kWp]."""
    phi = np.radians(site.lat); beta = np.radians(pv.tilt); gam = np.radians(pv.azimuth)
    month = np.repeat(np.arange(12), DAYS_IN_MONTH)
    out = {"G_h": [], "G_t": [], "T_c": [], "p_ac": [], "month": [], "hour": []}
    for n in range(1, 366):
        m = month[n - 1]; d = declination(n); ws = sunset_angle(phi, d)
        H = site.KT[m] * H0_daily(site.lat, n); Hd = erbs_daily(site.KT[m], ws) * H
        hours = np.arange(24) + 0.5
        w = np.radians(15 * (hours - 12))
        a = 0.409 + 0.5016 * np.sin(ws - np.pi / 3); b = 0.6609 - 0.4767 * np.sin(ws - np.pi / 3)
        cosw, cosws = np.cos(w), np.cos(ws)
        denom = np.sin(ws) - ws * cosws
        rd = np.pi / 24 * (cosw - cosws) / denom
        rt = rd * (a + b * cosw)
        up = np.abs(w) < ws
        rd, rt = np.where(up, rd, 0), np.where(up, rt, 0)
        G = rt * H / 3600; Gd = np.minimum(rd * Hd / 3600, G); Gb = G - Gd
        cos_z = np.cos(phi) * np.cos(d) * cosw + np.sin(phi) * np.sin(d)
        cos_i = (np.sin(d) * np.sin(phi) * np.cos(beta) - np.sin(d) * np.cos(phi) * np.sin(beta) * np.cos(gam)
                 + np.cos(d) * np.cos(phi) * np.cos(beta) * cosw + np.cos(d) * np.sin(phi) * np.sin(beta) * np.cos(gam) * cosw
                 + np.cos(d) * np.sin(beta) * np.sin(gam) * np.sin(w))
        # z > 85°'de R_b sayısal olarak patlar → o saatlerin direkt bileşeni difüz gibi işlenir (enerji korunur)
        low = cos_z <= 0.087
        Gd = np.where(low, G, Gd); Gb = np.where(low, 0.0, Gb)
        Rb = np.where(low, 0.0, np.maximum(cos_i, 0) / np.maximum(cos_z, 1e-6))
        Gt = Gb * Rb + Gd * (1 + np.cos(beta)) / 2 + G * site.albedo * (1 - np.cos(beta)) / 2
        Tc = site.Ta[m] + (pv.noct - 20) / 800 * Gt
        p_dc = Gt / 1000 * (1 + pv.gamma * (Tc - 25))
        p_ac = np.maximum(p_dc, 0) * (1 - pv.losses) * pv.inv_eff
        for k, v in (("G_h", G), ("G_t", Gt), ("T_c", Tc), ("p_ac", p_ac), ("month", np.full(24, m)), ("hour", np.arange(24))):
            out[k].append(v)
    return {k: np.concatenate(v) for k, v in out.items()}


def annual_yield(site, pv):
    h = hourly_year(site, pv)
    return float(h["p_ac"].sum())   # kWh/kWp (1 saatlik adım)
