"""Yatay eksenli rüzgâr türbini: Blade Element Momentum (BEM) – Prandtl uç/göbek kaybı, Buhl yüksek indüksiyon düzeltmesi,
Ning (2014) tek değişkenli (φ) gürbüz çözüm; Schmitz optimum kanat; Glauert ideal rotor (iz dönmeli) limiti.

Profil poları SENTETİKTİR (genel kamburlu profil davranışı; gerçek bir profilin rüzgâr tüneli verisi değildir).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.optimize import brentq

RHO = 1.225


# ------------------------------------------------------------------ sentetik polar
def polar(alpha):
    """α [rad] → (Cl, Cd). Bağlı akış: Cl = Cl0 + 2π·0,95·α, Cd = 0,008 + 0,006(Cl−0,4)²; ~12°'de stall'a yumuşak geçiş (düz levha)."""
    a = np.asarray(alpha, float)
    cl_att = 0.30 + 2 * np.pi * 0.95 * a
    cd_att = 0.008 + 0.006 * (cl_att - 0.4) ** 2
    cl_fp = 1.8 * np.sin(a) * np.cos(a)
    cd_fp = 0.02 + 1.8 * np.sin(a) ** 2
    w = 1 / (1 + np.exp((np.abs(a) - np.radians(12.0)) / np.radians(1.2)))     # 1: bağlı, 0: stall
    return w * cl_att + (1 - w) * cl_fp, w * cd_att + (1 - w) * cd_fp


def design_alpha():
    al = np.radians(np.linspace(0, 12, 2401))
    cl, cd = polar(al)
    i = np.argmax(cl / cd)
    return float(al[i]), float(cl[i]), float(cd[i]), float(cl[i] / cd[i])


# ------------------------------------------------------------------ kanat
@dataclass
class Blade:
    R: float
    r_hub: float
    B: int
    r: np.ndarray           # eleman merkezleri
    chord: np.ndarray
    twist: np.ndarray       # rad


def schmitz_blade(R, r_hub, B, lam, cl_d, alpha_d, n=30):
    """Schmitz optimum (iz dönmeli): φ = (2/3)·atan(1/λr), c = 16πr/(B·Cl)·sin²(φ/2)."""
    edges = r_hub + (R - r_hub) * (1 - np.cos(np.linspace(0, np.pi, n + 1))) / 2     # uca doğru sıklaşan
    r = 0.5 * (edges[1:] + edges[:-1])
    lr = lam * r / R
    phi = 2 / 3 * np.arctan(1 / lr)
    c = 16 * np.pi * r / (B * cl_d) * np.sin(phi / 2) ** 2
    return Blade(R, r_hub, B, r, c, phi - alpha_d), edges


def linearized(bl: Blade, r1=0.7, r2=0.9, c_max=None):
    """Üretim için doğrusal veter ve burulma: %70 ve %90 yarıçaptaki optimum değerlerden geçen doğrular."""
    x = bl.r / bl.R
    c1, c2 = np.interp([r1, r2], x, bl.chord); t1, t2 = np.interp([r1, r2], x, bl.twist)
    c = c1 + (c2 - c1) * (x - r1) / (r2 - r1); t = t1 + (t2 - t1) * (x - r1) / (r2 - r1)
    if c_max is not None:
        c = np.minimum(c, c_max)
    return Blade(bl.R, bl.r_hub, bl.B, bl.r, c, t)


# ------------------------------------------------------------------ BEM
def _ab(phi, r, c, B, R, r_hub, cl, cd, tip=True):
    sig = B * c / (2 * np.pi * r)
    sphi, cphi = np.sin(phi), np.cos(phi)
    cn = cl * cphi + cd * sphi; ct = cl * sphi - cd * cphi
    F = 1.0
    if tip:
        ft = B / 2 * (R - r) / (r * abs(sphi)); fh = B / 2 * (r - r_hub) / (r_hub * abs(sphi))
        F = (2 / np.pi) ** 2 * np.arccos(np.clip(np.exp(-ft), 0, 1)) * np.arccos(np.clip(np.exp(-fh), 0, 1))
        F = max(F, 1e-6)
    k = sig * cn / (4 * F * sphi**2)
    if k <= 2 / 3:
        a = k / (1 + k)
    else:                                                          # Buhl (2005)
        g1 = 2 * F * k - (10 / 9 - F); g2 = max(2 * F * k - F * (4 / 3 - F), 0); g3 = 2 * F * k - (25 / 9 - 2 * F)
        a = 1 - 1 / (2 * np.sqrt(g2)) if abs(g3) < 1e-6 else (g1 - np.sqrt(g2)) / g3
    kp = sig * ct / (4 * F * sphi * cphi)
    return a, kp, F, cn, ct


def solve_element(r, c, twist, pitch, B, R, r_hub, V, omega, tip=True, polar_fn=polar):
    lr = omega * r / V

    def resid(phi):
        al = phi - twist - pitch
        cl, cd = polar_fn(al)
        a, kp, *_ = _ab(phi, r, c, B, R, r_hub, cl, cd, tip)
        return np.sin(phi) / (1 - a) - np.cos(phi) / lr * (1 - kp)

    eps = 1e-6
    if resid(eps) * resid(np.pi / 2) < 0:
        phi = brentq(resid, eps, np.pi / 2, xtol=1e-12)
    elif resid(-np.pi / 4) * resid(-eps) < 0:                      # ters akış/aşırı pitch durumu
        phi = brentq(resid, -np.pi / 4, -eps, xtol=1e-12)
    else:
        phi = np.pi / 2 - eps
    al = phi - twist - pitch
    cl, cd = polar_fn(al)
    a, kp, F, cn, ct = _ab(phi, r, c, B, R, r_hub, cl, cd, tip)
    ap = kp / (1 - kp)
    W2 = (V * (1 - a)) ** 2 + (omega * r * (1 + ap)) ** 2
    q = 0.5 * RHO * W2 * c
    return {"phi": phi, "alpha": al, "a": a, "ap": ap, "F": F, "dT": B * q * cn, "dQ": B * q * ct * r}


def rotor(bl: Blade, V, omega, pitch=0.0, edges=None, tip=True, polar_fn=polar):
    if edges is None:
        mids = bl.r; edges = np.r_[bl.r_hub, 0.5 * (mids[1:] + mids[:-1]), bl.R]
    dr = np.diff(edges)
    el = [solve_element(r, c, t, pitch, bl.B, bl.R, bl.r_hub, V, omega, tip, polar_fn) for r, c, t in zip(bl.r, bl.chord, bl.twist)]
    T = sum(e["dT"] * d for e, d in zip(el, dr)); Q = sum(e["dQ"] * d for e, d in zip(el, dr))
    A = np.pi * bl.R**2
    P = Q * omega
    return {"P": P, "T": T, "Q": Q, "Cp": P / (0.5 * RHO * A * V**3), "Ct": T / (0.5 * RHO * A * V**2), "el": el}


# ------------------------------------------------------------------ bağımsız referanslar
def glauert_ideal_cp(lam, lam_h=0.0, n=20000):
    """İz dönmeli ideal rotor (Glauert; Manwell vd. Eş. 3.91): Cp = (8/λ²)∫ a'(1−a)x³ dx, x² = (1−a)(4a−1)²/(1−3a)."""
    a = 1 / 3 - np.geomspace(1e-14, 1 / 12 - 1e-12, n)          # 1/3 yakınında sık örnekleme (x → ∞)
    x = np.sqrt((1 - a) * (4 * a - 1) ** 2 / (1 - 3 * a))
    ap = (1 - 3 * a) / (4 * a - 1)
    m = (x >= lam_h) & (x <= lam)
    xs, ys = x[m], (ap * (1 - a) * x**3)[m]
    o = np.argsort(xs)
    return 8 / lam**2 * np.trapezoid(ys[o], xs[o])


def weibull_pdf(v, k, c):
    return k / c * (v / c) ** (k - 1) * np.exp(-((v / c) ** k))
