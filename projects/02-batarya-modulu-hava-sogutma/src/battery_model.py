"""Silindirik Li-iyon batarya modülü – zorlanmış hava soğutması (geçici, sıra bazlı model).

Fizik
- Hücre: radyal sonlu hacim (Nr düğüm), düzgün hacimsel ısı üretimi q''' = I²R_iç / V, uç yüzeyler adyabatik.
- Hava: hücre sıraları boyunca enerji dengesi (yarı-sürekli): T_hava,r+1 = T_hava,r + N_T·h·A_s·(T_s,r − T_hava,r)/(ṁ·c_p).
- h: Zukauskas tüp demeti korelasyonu (sıralı/in-line dizilim) + sıra sayısı düzeltmesi C2.
- Basınç kaybı: Jakob sıralı demet sürtünme korelasyonu (Holman), Δp = 2·f'·ρ·V_max²·N_L.
Birimler: SI (m, s, K, W, Pa).
"""
from __future__ import annotations
from dataclasses import dataclass, replace

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class Air:            # 300 K, 1 atm (Incropera Tablo A.4)
    rho: float = 1.1614
    mu: float = 184.6e-7
    k: float = 26.3e-3
    cp: float = 1007.0
    Pr: float = 0.707


@dataclass(frozen=True)
class Cell:           # 21700 sınıfı hücre – TASARIM VARSAYIMI (veri sayfanla güncelle)
    D: float = 0.0211
    L: float = 0.070
    m: float = 0.070
    cp: float = 1000.0
    k_r: float = 0.5          # radyal ısıl iletkenlik [W/mK] (sarım katmanlarına dik, düşük)
    R_int: float = 0.015      # iç direnç [Ω]
    capacity_Ah: float = 5.0

    @property
    def rho(self):
        return self.m / (np.pi * self.D**2 / 4 * self.L)

    @property
    def A_s(self):
        return np.pi * self.D * self.L


@dataclass(frozen=True)
class Module:
    N_T: int = 4              # akışa dik sıra başına hücre
    N_L: int = 8              # akış yönünde sıra sayısı
    pitch_ratio: float = 1.3  # S_T/D = S_L/D (kare sıralı dizilim)
    V_in: float = 2.0         # kanal giriş (yaklaşım) hızı [m/s]
    T_in: float = 30.0        # giriş havası = ortam [°C]
    eta_fan: float = 0.30     # fan toplam verimi (varsayım)


C2_ALIGNED = {1: 0.70, 2: 0.80, 3: 0.86, 4: 0.90, 5: 0.92, 7: 0.95, 10: 0.97, 13: 0.98, 16: 0.99, 20: 1.0}


def zukauskas_aligned(Re, Pr, N_L):
    """Ortalama Nu_D, sıralı (aligned) tüp demeti, Pr/Pr_s ≈ 1 kabulü."""
    if Re < 100:
        C, m = 0.80, 0.40
    elif Re < 1000:          # Zukauskas: bu aralıkta tekil silindir gibi davranır
        C, m = 0.51, 0.50
    elif Re < 2e5:
        C, m = 0.27, 0.63
    else:
        C, m = 0.021, 0.84
    Nu = C * Re**m * Pr**0.36
    ks = np.array(sorted(C2_ALIGNED)); vs = np.array([C2_ALIGNED[k] for k in ks])
    return Nu * (np.interp(N_L, ks, vs) if N_L < 20 else 1.0)


def jakob_dp_aligned(Re, S_T, S_L, D, rho, V_max, N_L):
    """Holman: f' = [0.044 + 0.08(S_L/D)/(S_T/D−1)^(0.43+1.13 D/S_L)]·Re^−0.15,  Δp = 2 f' ρ V_max² N."""
    f = (0.044 + 0.08 * (S_L / D) / (S_T / D - 1) ** (0.43 + 1.13 * D / S_L)) * Re**-0.15
    return 2 * f * rho * V_max**2 * N_L, f


def flow(mod: Module, cell: Cell, air: Air = Air()):
    D = cell.D
    S = mod.pitch_ratio * D
    V_max = mod.V_in * S / (S - D)
    Re = air.rho * V_max * D / air.mu
    Nu = zukauskas_aligned(Re, air.Pr, mod.N_L)
    h = Nu * air.k / D
    dp, f = jakob_dp_aligned(Re, S, S, D, air.rho, V_max, mod.N_L)
    A_ch = mod.N_T * S * cell.L          # kanal kesiti
    Vdot = mod.V_in * A_ch
    mdot = air.rho * Vdot
    P_fan = dp * Vdot / mod.eta_fan
    return {"S": S, "V_max": V_max, "Re": Re, "Nu": Nu, "h": h, "dp": dp, "f": f, "Vdot": Vdot, "mdot": mdot,
            "P_fan": P_fan, "Bi": h * (D / 2) / cell.k_r}


class RadialFV:
    """Tek hücre radyal sonlu hacim ağı: C dT/dt = G·T + b."""

    def __init__(self, cell: Cell, Nr=15):
        R = cell.D / 2; dr = R / Nr
        self.Nr, self.R, self.dr = Nr, R, dr
        ro = np.arange(1, Nr + 1) * dr; ri = ro - dr
        self.C = cell.rho * cell.cp * np.pi * (ro**2 - ri**2) * cell.L
        self.Gint = 2 * np.pi * cell.k_r * cell.L * ro[:-1] / dr      # i ↔ i+1
        self.G_half = 2 * np.pi * cell.k_r * cell.L * R / (dr / 2)    # son düğüm merkezi → yüzey
        self.r_c = ri + dr / 2
        self.vol_frac = (ro**2 - ri**2) / R**2

    def surface_conductance(self, hA):
        return 1 / (1 / self.G_half + 1 / hA)

    def T_surface(self, T_last, T_air, hA):
        return (self.G_half * T_last + hA * T_air) / (self.G_half + hA)


def simulate(mod: Module, cell: Cell, C_rate: float, air: Air = Air(), Nr=15, n_out=241, t_end=None):
    fl = flow(mod, cell, air)
    I = C_rate * cell.capacity_Ah
    Q = I**2 * cell.R_int
    t_end = t_end or 3600.0 / C_rate
    fv = RadialFV(cell, Nr)
    hA = fl["h"] * cell.A_s
    Gs = fv.surface_conductance(hA)
    qn = Q * fv.vol_frac
    NL = mod.N_L
    cap = fl["mdot"] * air.cp

    def air_temps(T_last):
        Ta = np.empty(NL + 1); Ta[0] = mod.T_in
        for r in range(NL):
            q = mod.N_T * Gs * (T_last[r] - Ta[r])
            Ta[r + 1] = Ta[r] + q / cap
        return Ta

    def rhs(t, y):
        T = y.reshape(NL, Nr)
        Ta = air_temps(T[:, -1])
        dT = np.empty_like(T)
        flux = fv.Gint * (T[:, 1:] - T[:, :-1])     # i → i+1 yönünde pozitif ise içe
        net = np.zeros_like(T)
        net[:, :-1] += flux; net[:, 1:] -= flux
        net[:, -1] -= Gs * (T[:, -1] - Ta[:-1])
        dT = (net + qn) / fv.C
        return dT.ravel()

    y0 = np.full(NL * Nr, mod.T_in)
    t_eval = np.linspace(0, t_end, n_out)
    sol = solve_ivp(rhs, (0, t_end), y0, method="BDF", t_eval=t_eval, rtol=1e-7, atol=1e-9)
    T = sol.y.T.reshape(len(sol.t), NL, Nr)
    core = T[:, :, 0]
    Ta = np.array([air_temps(T[k, :, -1]) for k in range(len(sol.t))])
    Ts = np.array([[fv.T_surface(T[k, r, -1], Ta[k, r], hA) for r in range(NL)] for k in range(len(sol.t))])
    # enerji dengesi (bir sıra-sütun yerine tüm modül)
    E_gen = Q * mod.N_T * NL * sol.t[-1]
    E_store = mod.N_T * np.sum(fv.C * (T[-1] - mod.T_in))
    P_air = fl["mdot"] * air.cp * (Ta[:, -1] - mod.T_in)
    E_air = np.trapezoid(P_air, sol.t)
    return {
        "t": sol.t, "T": T, "core": core, "T_surf": Ts, "T_air": Ta, "flow": fl, "Q_cell": Q, "I": I,
        "T_max": float(core.max()), "row_T_max": int(np.unravel_index(core.argmax(), core.shape)[1]),
        "dT_cells": float((core.max(1) - core.min(1)).max()),
        "dT_core_surface": float((core[-1] - Ts[-1]).max()),
        "energy": {"generated_J": E_gen, "stored_J": float(E_store), "to_air_J": float(E_air),
                   "balance_err_pct": float(100 * (E_gen - E_store - E_air) / E_gen)},
        "nfev": sol.nfev, "success": bool(sol.success),
    }


def steady_radial_check(cell: Cell, Q=2.0, h=60.0, T_inf=30.0, Nr=15):
    """Kararlı radyal profil: FV çözümü ↔ analitik T(r) = T_s + q'''(R²−r²)/(4k)."""
    fv = RadialFV(cell, Nr)
    hA = h * cell.A_s
    Gs = fv.surface_conductance(hA)
    n = Nr
    A = np.zeros((n, n)); b = Q * fv.vol_frac.copy()
    for i in range(n - 1):
        g = fv.Gint[i]
        A[i, i] -= g; A[i, i + 1] += g; A[i + 1, i + 1] -= g; A[i + 1, i] += g
    A[-1, -1] -= Gs; b[-1] += Gs * T_inf
    T = np.linalg.solve(-A, b)          # A·T + b = 0
    R = fv.R
    qv = Q / (np.pi * R**2 * cell.L)
    Ts = T_inf + Q / hA
    T_an = Ts + qv * (R**2 - fv.r_c**2) / (4 * cell.k_r)
    return {"r": fv.r_c, "T_fv": T, "T_an": T_an, "max_err_K": float(np.abs(T - T_an).max()),
            "core_rise_an_K": float(qv * R**2 / (4 * cell.k_r))}


def lumped_check(cell: Cell, C_rate=2.0, h=60.0, T_inf=30.0, t_end=1800.0):
    """Çok yüksek k ile tek hücre ≈ topaklanmış kütle: T = T∞ + Q/(hA)·(1 − e^(−t/τ))."""
    c2 = replace(cell, k_r=1e4)
    I = C_rate * cell.capacity_Ah; Q = I**2 * cell.R_int
    # h'yi doğrudan kontrol etmek için tek sıralı simülasyonu elle kur
    fv = RadialFV(c2, 10)
    hA = h * cell.A_s; Gs = fv.surface_conductance(hA)
    qn = Q * fv.vol_frac

    def rhs(t, T):
        flux = fv.Gint * (T[1:] - T[:-1]); net = np.zeros_like(T)
        net[:-1] += flux; net[1:] -= flux; net[-1] -= Gs * (T[-1] - T_inf)
        return (net + qn) / fv.C
    t = np.linspace(0, t_end, 181)
    s = solve_ivp(rhs, (0, t_end), np.full(10, T_inf), method="BDF", t_eval=t, rtol=1e-9, atol=1e-11)
    tau = cell.m * cell.cp / hA
    T_an = T_inf + Q / hA * (1 - np.exp(-t / tau))
    return {"t": t, "T_num": s.y.mean(0), "T_an": T_an, "max_err_K": float(np.abs(s.y.mean(0) - T_an).max()),
            "tau_s": tau}
