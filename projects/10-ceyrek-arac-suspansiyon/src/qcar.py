"""Çeyrek taşıt (2 serbestlik derecesi) süspansiyon modeli, ISO 8608 yol profili, frekans ve zaman tanım alanı yanıtları.

Durum x = [z_s, ż_s, z_u, ż_u]; giriş z_r (yol yüksekliği).
m_s z̈_s = −k_s(z_s − z_u) − c_s(ż_s − ż_u)
m_u z̈_u =  k_s(z_s − z_u) + c_s(ż_s − ż_u) − k_t(z_u − z_r)
Çıktılar: gövde ivmesi z̈_s, süspansiyon strokü z_s − z_u, dinamik lastik kuvveti k_t(z_u − z_r).
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import numpy as np

G = 9.81
ISO_CLASS = {"A": 16e-6, "B": 64e-6, "C": 256e-6, "D": 1024e-6}   # G_d(n0) [m³], n0 = 0,1 çevrim/m, w = 2


@dataclass(frozen=True)
class Car:
    ms: float = 320.0      # yaylı kütle (çeyrek), kg
    mu: float = 45.0       # yaysız kütle, kg
    ks: float = 22e3       # süspansiyon yayı, N/m
    cs: float = 1500.0     # amortisör, N·s/m
    kt: float = 200e3      # lastik rijitliği, N/m

    def with_(self, **kw):
        return replace(self, **kw)


def freq_response(car: Car, w):
    """z_r → (z̈_s, z_s − z_u, F_t,dyn) transfer fonksiyonları, ω [rad/s] dizisinde."""
    s = 1j * w
    ms, mu, ks, cs, kt = car.ms, car.mu, car.ks, car.cs, car.kt
    # [ms s² + cs s + ks, −(cs s + ks); −(cs s + ks), mu s² + cs s + ks + kt] [Zs; Zu] = [0; kt] Zr
    a11 = ms * s**2 + cs * s + ks; a12 = -(cs * s + ks); a22 = mu * s**2 + cs * s + ks + kt
    det = a11 * a22 - a12**2
    Zs = -a12 * kt / det; Zu = a11 * kt / det
    return {"acc": s**2 * Zs, "travel": Zs - Zu, "tire": kt * (Zu - 1.0), "Zs": Zs, "Zu": Zu}


def road_psd_w(cls_or_Gd, v, w):
    """ISO 8608 yer değiştirme PSD'si, açısal zaman frekansında tek taraflı: S(ω) [m²/(rad/s)]."""
    Gd = ISO_CLASS[cls_or_Gd] if isinstance(cls_or_Gd, str) else cls_or_Gd
    n0 = 0.1
    n = w / (2 * np.pi * v)                 # uzaysal frekans, çevrim/m
    Gn = Gd * (n / n0) ** -2                # m³
    return Gn / (2 * np.pi * v)             # Gd(n) dn = S(ω) dω,  dn = dω/(2πv)


def rms_frequency(car: Car, cls, v, w=None):
    if w is None:
        w = np.logspace(np.log10(2 * np.pi * 0.05), np.log10(2 * np.pi * 80), 6000)
    S = road_psd_w(cls, v, w)
    H = freq_response(car, w)
    out = {k: float(np.sqrt(np.trapezoid(np.abs(H[k]) ** 2 * S, w))) for k in ("acc", "travel", "tire")}
    out["tire_rel"] = out["tire"] / ((car.ms + car.mu) * G)
    return out


def natural_frequencies(car: Car):
    M = np.diag([car.ms, car.mu])
    K = np.array([[car.ks, -car.ks], [-car.ks, car.ks + car.kt]])
    ev = np.linalg.eigvals(np.linalg.solve(M, K))
    return np.sort(np.sqrt(ev.real)) / (2 * np.pi)


def road_profile(cls, v, T, fs, seed=0, f_lo=0.05, f_hi=80.0):
    """Harmonik toplamı ile ISO 8608 yol yüksekliği zaman serisi (rastgele fazlar)."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, T, 1 / fs)
    df = 1 / T
    f = np.arange(f_lo, f_hi, df)
    w = 2 * np.pi * f
    S = road_psd_w(cls, v, w)
    amp = np.sqrt(2 * S * (2 * np.pi * df))
    ph = rng.uniform(0, 2 * np.pi, f.size)
    zr = np.zeros_like(t)
    for k in range(0, f.size, 400):           # bellek dostu bloklar
        zr += (amp[k:k + 400, None] * np.cos(w[k:k + 400, None] * t[None, :] + ph[k:k + 400, None])).sum(0)
    return t, zr


def simulate(car: Car, t, zr):
    """Doğrusal sistem zaman yanıtı (scipy lsim) – frekans alanından bağımsız kontrol."""
    from scipy.signal import lsim, StateSpace
    ms, mu, ks, cs, kt = car.ms, car.mu, car.ks, car.cs, car.kt
    A = np.array([[0, 1, 0, 0], [-ks / ms, -cs / ms, ks / ms, cs / ms], [0, 0, 0, 1], [ks / mu, cs / mu, -(ks + kt) / mu, -cs / mu]])
    B = np.array([[0], [0], [0], [kt / mu]])
    C = np.array([[-ks / ms, -cs / ms, ks / ms, cs / ms], [1, 0, -1, 0], [0, 0, kt, 0]])
    D = np.array([[0], [0], [-kt]])
    _, y, _ = lsim(StateSpace(A, B, C, D), zr, t)
    return {"acc": y[:, 0], "travel": y[:, 1], "tire": y[:, 2]}
