"""Bina ısı kaybı (2 düğümlü RC ağı, saatlik) + hava kaynaklı ısı pompası (Carnot oranlı COP, sıcaklığa bağlı kapasite).

Düğümler: iç hava Ti (C_a) ve yapı kütlesi Tm (C_m).
  Ti —(H_w + H_ve)— To      pencere iletimi + havalandırma (hızlı yol)
  Ti —H_ms— Tm —H_em— To    opak kabuk (kütle üzerinden yavaş yol)
Zaman adımı: kapalı (implicit) Euler; ısıtıcı ideal termostat: Ti'yi ayar noktasında tutacak Q (0 ≤ Q ≤ kapasite).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


# ------------------------------------------------------------------ sentetik iklim
def synthetic_weather(seed=7, T_mean=11.8, T_amp=11.8, d_amp=5.5, sigma=3.2, rho=0.985):
    """8760 saatlik SENTETİK dış sıcaklık [°C] ve güneye bakan dikey yüzey ışınımı [W/m²].
    Kıtasal iklim karakteri (soğuk kış, sıcak yaz); gerçek bir istasyonun ölçümü DEĞİLDİR."""
    rng = np.random.default_rng(seed)
    h = np.arange(8760); doy = h / 24.0; hod = h % 24
    seasonal = T_mean - T_amp * np.cos(2 * np.pi * (doy - 18) / 365)
    daily = -d_amp * np.cos(2 * np.pi * (hod - 3) / 24)                   # en soğuk ~03:00, en sıcak ~15:00
    e = np.zeros(8760); w = rng.normal(0, sigma * np.sqrt(1 - rho**2), 8760)
    for i in range(1, 8760):
        e[i] = rho * e[i - 1] + w[i]
    To = seasonal + daily + e
    # güney cephe ışınımı: kışın güneş alçak → dikey yüzeyde görece yüksek; bulutluluk günlük rastgele
    decl = 23.45 * np.sin(2 * np.pi * (284 + doy) / 365)
    day_len = 12 + 3.0 * np.sin(2 * np.pi * (doy - 80) / 365)
    x = (hod + 0.5 - 12) / (day_len / 2)
    bell = np.where(np.abs(x) < 1, np.cos(np.pi / 2 * x) ** 2, 0.0)
    peak = 520 - 6.0 * decl                                               # W/m² dikey güney, açık gök (kış > yaz)
    cloud = np.repeat(np.clip(rng.beta(2.2, 1.6, 365), 0.1, 1.0), 24)
    I_s = peak * bell * cloud
    return To, I_s


def heating_degree_hours(To, T_base):
    return float(np.sum(np.maximum(T_base - To, 0.0)))                    # K·h


# ------------------------------------------------------------------ bina
@dataclass
class Building:
    A_floor: float = 120.0
    V: float = 312.0
    A_wall: float = 110.0
    A_roof: float = 120.0
    A_ground: float = 120.0
    A_win: float = 20.0
    U_wall: float = 1.40
    U_roof: float = 1.00
    U_ground: float = 0.80
    b_ground: float = 0.5           # zemin sıcaklık düzeltme katsayısı
    U_win: float = 2.80
    n_ach: float = 0.5              # 1/h
    g_win: float = 0.55
    q_int: float = 4.0              # W/m² iç kazanç
    C_air: float = 2.0e6            # J/K (hava + mobilya)
    c_mass: float = 165e3           # J/(m²K) orta ağır yapı (ISO 13790)
    H_ms_per_A: float = 9.1 * 2.5   # W/(m²K) iç yüzey bağlantısı × alan oranı

    @property
    def H_w(self):
        return self.U_win * self.A_win

    @property
    def H_ve(self):
        return 0.34 * self.n_ach * self.V

    @property
    def H_op(self):
        return self.U_wall * self.A_wall + self.U_roof * self.A_roof + self.b_ground * self.U_ground * self.A_ground

    @property
    def H_ms(self):
        return self.H_ms_per_A * self.A_floor

    @property
    def H_em(self):
        """Opak elemanların toplam iletkenliği H_op = seri(H_ms, H_em) olacak şekilde."""
        return 1 / (1 / self.H_op - 1 / self.H_ms)

    @property
    def C_m(self):
        return self.c_mass * self.A_floor

    @property
    def UA(self):
        return self.H_w + self.H_ve + self.H_op

    def breakdown(self):
        return {"Duvar": self.U_wall * self.A_wall, "Çatı": self.U_roof * self.A_roof, "Zemin": self.b_ground * self.U_ground * self.A_ground,
                "Pencere": self.H_w, "Havalandırma": self.H_ve}


def simulate(b: Building, To, I_s, T_set, Q_max=None, dt=3600.0, Ti0=None, Tm0=None, sub=4):
    """Saatlik simülasyon. T_set: skaler ya da saatlik dizi. Q_max: None (sınırsız) ya da saatlik dizi [W].
    Dönüş: Ti, Tm, Q (verilen ısı, W), unmet (karşılanamayan ısı, W)."""
    n = len(To)
    T_set = np.broadcast_to(np.asarray(T_set, float), (n,))
    Qm = np.full(n, np.inf) if Q_max is None else np.broadcast_to(np.asarray(Q_max, float), (n,))
    Ha, Hms, Hem = b.H_w + b.H_ve, b.H_ms, b.H_em
    Ca, Cm = b.C_air, b.C_m
    h = dt / sub
    # kapalı Euler matrisi: (C/h + K) x_new = C/h x_old + f
    K = np.array([[Ha + Hms, -Hms], [-Hms, Hms + Hem]])
    M = np.diag([Ca / h, Cm / h]) + K
    Minv = np.linalg.inv(M)
    Ti = np.empty(n); Tm = np.empty(n); Q = np.empty(n); unmet = np.zeros(n)
    x = np.array([T_set[0] if Ti0 is None else Ti0, T_set[0] - 1 if Tm0 is None else Tm0])
    for k in range(n):
        g_sol = b.g_win * b.A_win * I_s[k]
        g_int = b.q_int * b.A_floor
        f0 = np.array([Ha * To[k] + 0.5 * g_int + 0.3 * g_sol, Hem * To[k] + 0.5 * g_int + 0.7 * g_sol])
        q_acc = 0.0
        for _ in range(sub):
            rhs = np.array([Ca / h * x[0], Cm / h * x[1]]) + f0
            x0 = Minv @ rhs                                  # Q = 0
            dTi_dQ = Minv[0, 0]                              # Q havaya verilir
            q = (T_set[k] - x0[0]) / dTi_dQ
            q_req = max(q, 0.0)
            q_use = min(q_req, Qm[k])
            unmet[k] += (q_req - q_use) / sub
            x = x0 + Minv[:, 0] * q_use
            q_acc += q_use / sub
        Ti[k], Tm[k], Q[k] = x[0], x[1], q_acc
    return Ti, Tm, Q, unmet


# ------------------------------------------------------------------ ısı pompası
@dataclass
class HeatPump:
    Q_nom: float                    # W @ A7/W35
    eta_carnot: float = 0.45
    dT_lift: float = 8.0            # K, eşanjör sıcaklık farkları (toplam)
    cap_slope: float = 0.025        # 1/K kapasite değişimi
    T_cutoff: float = -20.0

    def capacity(self, To):
        c = self.Q_nom * (1 + self.cap_slope * (np.asarray(To) - 7.0))
        return np.where(np.asarray(To) < self.T_cutoff, 0.0, np.clip(c, 0.0, None))

    def cop(self, To, T_sup):
        Th = np.asarray(T_sup) + 273.15 + self.dT_lift / 2
        Tc = np.asarray(To) + 273.15 - self.dT_lift / 2
        return self.eta_carnot * Th / (Th - Tc)


def supply_temp(To, mode, T_design, T_lo=35.0, T_hi=55.0):
    if mode == "sabit":
        return np.full_like(np.asarray(To, float), T_hi)
    x = (20.0 - np.asarray(To)) / (20.0 - T_design)                       # ısıtma eğrisi (dış hava kompanzasyonu)
    return np.clip(25.0 + (T_hi - 25.0) * x, T_lo - 5, T_hi)
