"""Step motor + bilyalı vidalı mil doğrusal eksen boyutlandırma (CNC / 3D yazıcı ekseni).

Step motor tork–hız modeli (iki fazlı hibrit, sargı başına fazör yaklaşımı):
  V² = (R·I + ω_e·ψ)² + (ω_e·L·I)²   (akım ters EMK ile aynı fazda – en yüksek tork),  ω_e = N_r·ω
  I = min(I_anma, kök),  T = k_t·I,  k_t = T_tutma / I_anma,  ψ = k_t / N_r
Bilyalı vida: atalet, kritik devir (Euler–Bernoulli kiriş), burkulma (Euler), L10 ömrü.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

RHO_STEEL, E_STEEL, G = 7850.0, 2.06e11, 9.81
# uç koşulu katsayıları: λ (kritik devir, ilk mod βL) ve burkulma etkin boy katsayısı K
SUPPORTS = {"serbest-mesnet": (np.pi, 1.0), "sabit-mesnet": (3.9266, 0.699), "sabit-sabit": (4.7300, 0.5)}


@dataclass
class Stepper:
    name: str
    T_hold: float      # N m
    I_rated: float     # A (faz)
    R: float           # Ω
    L: float           # H
    J_rotor: float     # kg m²
    N_r: int = 50      # rotor diş sayısı (1,8°)

    def torque(self, rpm, V, n_gamma=721):
        """Çekme (pull-out) torku: faz akımının EMK'ya göre açısı γ serbest; |Z·I·e^{jγ} + E| ≤ V, |I| ≤ I_anma altında
        T = k_t·|I|·cos γ en büyüklenir (sargı başına fazör; E = k_t·ω, Z = R + jω_e L)."""
        rpm = np.atleast_1d(np.asarray(rpm, float))
        kt = self.T_hold / self.I_rated
        g = np.linspace(-np.pi / 2, np.pi / 2, n_gamma)[:, None]
        w = rpm[None, :] * 2 * np.pi / 60
        we = self.N_r * w
        E = kt * w
        Z = self.R + 1j * we * self.L
        u = Z * np.exp(1j * g)                                    # |u·I + E|² = V²  →  |u|²I² + 2 Re(u)E I + E² − V² = 0
        a = np.abs(u) ** 2; b = 2 * u.real * E; c = E**2 - V**2
        disc = b**2 - 4 * a * c
        I = np.where(disc >= 0, (-b + np.sqrt(np.maximum(disc, 0))) / (2 * a), 0.0)
        I = np.clip(I, 0.0, self.I_rated)
        T = (kt * I * np.cos(g)).max(0)
        return T if T.size > 1 else float(T[0])


@dataclass
class Screw:
    d: float            # nominal çap [m]
    lead: float         # hatve/adım [m/dev]
    length: float       # vida boyu [m]
    support: str = "sabit-mesnet"
    eff: float = 0.90
    Ca: float = 0.0     # dinamik yük kapasitesi [N]

    @property
    def d_root(self):
        return self.d - 0.6 * 2.0e-3 * (self.d / 0.012) ** 0.5     # kök çapı (yaklaşık; bilye çapıyla ölçekli)

    @property
    def J(self):
        return np.pi * RHO_STEEL * self.length * self.d**4 / 32

    def critical_rpm(self, unsupported=None):
        Lu = self.length if unsupported is None else unsupported
        lam, _ = SUPPORTS[self.support]
        dr = self.d_root
        I = np.pi * dr**4 / 64; A = np.pi * dr**2 / 4
        w = (lam / Lu) ** 2 * np.sqrt(E_STEEL * I / (RHO_STEEL * A))
        return w * 60 / (2 * np.pi)

    def buckling_N(self, unsupported=None):
        Lu = self.length if unsupported is None else unsupported
        _, K = SUPPORTS[self.support]
        I = np.pi * self.d_root**4 / 64
        return np.pi**2 * E_STEEL * I / (K * Lu) ** 2

    def L10_rev(self, F_mean, fw=1.2):
        return (self.Ca / (fw * F_mean)) ** 3 * 1e6


def screw_ca(d, lead):
    """Temsilî dinamik yük kapasitesi [N] (katalog eğilimine benzer ölçekleme: ~ d^1,8, büyük adımda hafif artış)."""
    return 3800.0 * (d / 0.012) ** 1.8 * (lead / 0.004) ** 0.15


@dataclass
class Load:
    m: float = 8.0          # taşıyıcı + iş parçası [kg]
    mu: float = 0.01        # doğrusal ray sürtünmesi
    F_ext: float = 50.0     # işleme kuvveti (kesme sırasında) [N]
    incline_deg: float = 0.0


def axis_torque(motor: Stepper, screw: Screw, load: Load, a, F_proc=0.0, J_coupling=2.0e-6):
    """Motor milindeki gerekli tork [N m] (ivme a [m/s²], işlem kuvveti F_proc). Dönüş: (toplam, ivme kısmı, kuvvet kısmı, J_eş)."""
    p = screw.lead
    th = np.radians(load.incline_deg)
    F = load.m * G * (load.mu * np.cos(th) + np.sin(th)) + F_proc
    J_lin = load.m * (p / (2 * np.pi)) ** 2
    J_eq = motor.J_rotor + screw.J + J_coupling + J_lin
    alpha = a * 2 * np.pi / p
    T_acc = J_eq * alpha + load.m * a * 0.0          # yük ivmesi J_lin içinde
    T_F = F * p / (2 * np.pi * screw.eff)
    return T_acc + T_F, T_acc, T_F, J_eq


def trapezoid_time(dist, v, a):
    """Trapez (veya üçgen) hız profiliyle hareket süresi."""
    if v**2 / a >= dist:
        return 2 * np.sqrt(dist / a)
    return dist / v + v / a
