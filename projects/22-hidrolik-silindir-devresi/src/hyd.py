"""Hidrolik silindir devresi: boyutlandırma (çap, mil burkulması, pompa, motor) ve dinamik benzetim
(sabit debili pompa + emniyet valfi + oransal 4/3 valf + çift etkili silindir; yağ sıkıştırılabilirliği, sürtünme).

Durum: [x, v, pA, pB, pP]  (konum, hız, piston tarafı, mil tarafı, pompa hattı basıncı)
  dpP/dt = β/V_P (Q_p − Q_rv − Q_PA)              (pompa hattı)
  dpA/dt = β/(V_A0 + A_A x) (Q_PA − A_A v)          (piston tarafı)
  dpB/dt = β/(V_B0 + A_B (S − x)) (A_B v − Q_BT)    (mil tarafı)
  m dv/dt = pA A_A − pB A_B − F_yük − F_sürt
Valf: Q = C_d·A(u)·√(2Δp/ρ) (Δp'nin işaretiyle; küçük Δp'de doğrusallaştırılmış kök).
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np

RHO = 870.0          # kg/m³ hidrolik yağ (ISO VG46)
BAR = 1e5


def orifice(Cd_A, dp, dp_lin=0.5 * BAR):
    """İşaretli orifis akışı; |Δp| < dp_lin bölgesinde doğrusal (sayısal kararlılık), sınırda sürekli."""
    k = Cd_A * math.sqrt(2 / RHO)
    a = abs(dp)
    return math.copysign(k * math.sqrt(a), dp) if a > dp_lin else k * dp / math.sqrt(dp_lin)


@dataclass
class Circuit:
    D: float = 0.080            # piston çapı [m]
    d: float = 0.045            # mil çapı [m]
    S: float = 0.50             # strok [m]
    m: float = 2500.0           # hareketli kütle [kg]
    F_load: float = 50e3        # dış yük [N] (uzamaya karşı)
    Fc: float = 600.0           # Coulomb sürtünmesi [N]
    b_visc: float = 3000.0      # viskoz sürtünme [N s/m]
    beta: float = 1.2e9         # etkin yığın modülü (hortum + hava dahil) [Pa]
    V_A0: float = 0.6e-3        # ölü hacimler (hortum + boru) [m³]
    V_B0: float = 0.6e-3
    V_P: float = 0.4e-3
    Q_pump: float = 32 / 60000  # m³/s (32 L/dk)
    p_relief: float = 180 * BAR
    k_relief: float = 2.0e-10   # emniyet valfi eğimi [m³/(s Pa)] (aşma basıncı üstünde)
    Cd_A_max: float = 2.6e-5    # valfin tam açık etkin alanı (P→A, B→T) [m²]
    p_tank: float = 2 * BAR

    @property
    def A_A(self):
        return np.pi * self.D**2 / 4

    @property
    def A_B(self):
        return np.pi * (self.D**2 - self.d**2) / 4

    def omega_h(self, x):
        """Hidrolik doğal frekans [rad/s] (kapalı valf, iki oda yayı)."""
        VA = self.V_A0 + self.A_A * x; VB = self.V_B0 + self.A_B * (self.S - x)
        k = self.beta * (self.A_A**2 / VA + self.A_B**2 / VB)
        return np.sqrt(k / self.m)


def rhs(c: Circuit, s, u, F_ext=None, load_sense=False, ls_margin=15 * BAR):
    x, v, pA, pB, pP = (float(z) for z in s)
    F_ext = c.F_load if F_ext is None else F_ext
    au = c.Cd_A_max * min(max(u, 0.0), 1.0)
    Q_PA = orifice(au, pP - pA)
    Q_BT = orifice(au, pB - c.p_tank)
    if load_sense:
        # yük algılamalı (LS) değişken pompa: pompa basıncını pA + marj'da tutacak kadar debi; idealleştirilmiş
        p_set = min(pA + ls_margin, c.p_relief)
        Q_p = min(max(c.Q_pump * (1 + (p_set - pP) / (5 * BAR)), 0.0), c.Q_pump)
        Q_rv = 0.0
    else:
        Q_p = c.Q_pump
        Q_rv = c.k_relief * max(pP - c.p_relief, 0.0)
    # strok sonları (yay-sönüm duvarı)
    F_end = 0.0
    if x < 0:
        F_end = -1e8 * x - 2e5 * v
    elif x > c.S:
        F_end = -1e8 * (x - c.S) - 2e5 * v
    F_fr = c.Fc * math.tanh(v / 1e-3) + c.b_visc * v
    xc = min(max(x, 0.0), c.S)
    VA = c.V_A0 + c.A_A * xc; VB = c.V_B0 + c.A_B * (c.S - xc)
    dpP = c.beta / c.V_P * (Q_p - Q_rv - Q_PA)
    dpA = c.beta / VA * (Q_PA - c.A_A * v)
    dpB = c.beta / VB * (c.A_B * v - Q_BT)
    dv = (pA * c.A_A - pB * c.A_B - F_ext - F_fr + F_end) / c.m
    return np.array([v, dv, dpA, dpB, dpP]), {"Q_PA": Q_PA, "Q_BT": Q_BT, "Q_rv": Q_rv, "Q_p": Q_p}


def simulate(c: Circuit, u_fun, T=3.0, dt=4e-5, s0=None, load_sense=False, F_fun=None, every=10):
    """Sabit adımlı RK4. u_fun(t) valf açıklığı (0..1). Dönüş: örneklenmiş diziler ve enerji integralleri."""
    s = np.array([0.0, 0.0, c.p_tank, c.p_tank, c.p_tank]) if s0 is None else np.asarray(s0, float)
    n = int(T / dt)
    rec = {k: [] for k in ("t", "x", "v", "pA", "pB", "pP", "Q_rv", "Q_p", "u")}
    E_pump = E_useful = E_relief = 0.0
    for i in range(n):
        t = i * dt
        u = u_fun(t)
        F = None if F_fun is None else F_fun(t)
        k1, aux = rhs(c, s, u, F, load_sense)
        k2, _ = rhs(c, s + 0.5 * dt * k1, u_fun(t + 0.5 * dt), F, load_sense)
        k3, _ = rhs(c, s + 0.5 * dt * k2, u_fun(t + 0.5 * dt), F, load_sense)
        k4, _ = rhs(c, s + dt * k3, u_fun(t + dt), F, load_sense)
        s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        E_pump += aux["Q_p"] * s[4] * dt
        E_relief += aux["Q_rv"] * s[4] * dt
        E_useful += (c.F_load if F is None else F) * max(s[1], 0) * dt
        if i % every == 0:
            for k, val in zip(("t", "x", "v", "pA", "pB", "pP", "Q_rv", "Q_p", "u"), (t, s[0], s[1], s[2], s[3], s[4], aux["Q_rv"], aux["Q_p"], u)):
                rec[k].append(float(val))
    out = {k: np.array(v) for k, v in rec.items()}
    out.update({"E_pump": E_pump, "E_useful": E_useful, "E_relief": E_relief, "state": s})
    return out


# ------------------------------------------------------------------ boyutlandırma
STD_BORES = [0.032, 0.040, 0.050, 0.063, 0.080, 0.100, 0.125, 0.160]
STD_RODS = [0.018, 0.022, 0.028, 0.036, 0.045, 0.056, 0.070, 0.090]


def euler_buckling(d, L_free, K=2.0, E=2.1e11):
    """Mil burkulma yükü [N]; K: bağlantı (etkin boy) katsayısı (bir ucu ankastre, diğeri serbest yük: 2)."""
    I = np.pi * d**4 / 64
    return np.pi**2 * E * I / (K * L_free) ** 2


def size_cylinder(F, v, p_sys, S, eta_mech=0.92, sf_buckle=3.5, K=2.0, L_extra=0.15):
    """En küçük standart çap: F ≤ (p_sys − p_geri)·A·η; mil: burkulma emniyeti ve d/D ≥ 0,5 (alan oranı ~1,3+)."""
    for D in STD_BORES:
        A = np.pi * D**2 / 4
        if p_sys * A * eta_mech >= F:
            break
    else:
        raise ValueError("çap yetersiz")
    L_free = S + L_extra
    d = next(dd for dd in STD_RODS if euler_buckling(dd, L_free, K) >= sf_buckle * F and dd / D >= 0.5)
    Q = A * v
    return {"D": D, "d": d, "A_A": A, "A_B": np.pi * (D**2 - d**2) / 4, "p_req": F / (A * eta_mech), "Q_Lmin": Q * 60000,
            "F_buckle": float(euler_buckling(d, L_free, K)), "buckle_sf": float(euler_buckling(d, L_free, K) / F)}
