"""Gövde-borulu ısı değiştirici (TEMA E, 1 gövde geçişi): ε-NTU, Kern gövde tarafı, Dittus–Boelter boru tarafı, basınç kayıpları, maliyet.

Kaynaklar: Kern (1950) Process Heat Transfer; Sinnott, Coulson & Richardson's Chemical Engineering Vol. 6 (demet çapı K1,n1);
Incropera (ε-NTU, LMTD-F); Caputo, Pelagagge & Salini (2008) ve Taal vd. (2003) (Hall maliyet bağıntısı, sürtünme faktörleri).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

# Sabit özellikler (ortalama sıcaklıkta, varsayım)
KEROSENE = {"rho": 730.0, "cp": 2470.0, "k": 0.132, "mu": 4.0e-4}
WATER = {"rho": 995.0, "cp": 4180.0, "k": 0.62, "mu": 8.0e-4}
K_WALL = 45.0                         # karbon çeliği
RF_SHELL, RF_TUBE = 2.0e-4, 2.0e-4    # kirlilik dirençleri, m²K/W
BUNDLE = {1: (0.319, 2.142), 2: (0.249, 2.207), 4: (0.175, 2.285), 6: (0.0743, 2.499)}   # üçgen düzen, Pt = 1,25 do


@dataclass(frozen=True)
class Duty:
    m_h: float = 5.0;  Th_in: float = 120.0; Th_out: float = 60.0     # kerosen (gövde)
    Tc_in: float = 25.0; Tc_out_max: float = 40.0                     # soğutma suyu (boru)

    @property
    def Q(self):
        return self.m_h * KEROSENE["cp"] * (self.Th_in - self.Th_out)

    @property
    def m_c(self):
        return self.Q / (WATER["cp"] * (self.Tc_out_max - self.Tc_in))


def eps_counterflow(NTU, Cr):
    if abs(1 - Cr) < 1e-12:
        return NTU / (1 + NTU)
    e = np.exp(-NTU * (1 - Cr))
    return (1 - e) / (1 - Cr * e)


def eps_shell_tube(NTU, Cr):
    """1 gövde geçişi, çift sayıda boru geçişi (TEMA E)."""
    s = np.sqrt(1 + Cr**2)
    e = np.exp(-NTU * s)
    return 2 / (1 + Cr + s * (1 + e) / (1 - e))


def lmtd_F_1_2(Th_in, Th_out, Tc_in, Tc_out):
    """Bowman F düzeltme katsayısı (1-2 değiştirici) – ε-NTU'dan bağımsız formül."""
    R = (Th_in - Th_out) / (Tc_out - Tc_in)
    P = (Tc_out - Tc_in) / (Th_in - Tc_in)
    s = np.sqrt(R**2 + 1)
    num = s * np.log((1 - P) / (1 - P * R))
    den = (R - 1) * np.log((2 - P * (R + 1 - s)) / (2 - P * (R + 1 + s)))
    return num / den


def design(duty: Duty, do: float, L: float, n_pass: int, B_ratio: float, Nt: int):
    """Tek bir geometri için performans. Gövde: kerosen; boru: su."""
    di = do - 2 * (1.65e-3 if do < 0.022 else 2.11e-3)     # BWG 16 / 14
    pt = 1.25 * do
    K1, n1 = BUNDLE[n_pass]
    Db = do * (Nt / K1) ** (1 / n1)
    Ds = 1.03 * Db + 0.012                                   # sabit ayna, demet–gövde boşluğu (varsayım)
    B = B_ratio * Ds
    # --- boru tarafı
    w = WATER
    tubes_per_pass = Nt / n_pass
    v_t = duty.m_c / (w["rho"] * tubes_per_pass * np.pi * di**2 / 4)
    Re_t = w["rho"] * v_t * di / w["mu"]; Pr_t = w["cp"] * w["mu"] / w["k"]
    h_t = 0.023 * Re_t**0.8 * Pr_t**0.4 * w["k"] / di
    f_t = 0.316 * Re_t**-0.25                                # Darcy (Blasius)
    dp_t = n_pass * w["rho"] * v_t**2 / 2 * (f_t * L / di + 4)
    # --- gövde tarafı (Kern)
    o = KEROSENE
    De = 1.10 / do * (pt**2 - 0.917 * do**2)
    As = (pt - do) * Ds * B / pt
    Gs = duty.m_h / As
    Re_s = Gs * De / o["mu"]; Pr_s = o["cp"] * o["mu"] / o["k"]
    h_s = 0.36 * o["k"] / De * Re_s**0.55 * Pr_s ** (1 / 3)
    Nb = max(int(np.floor(L / B)) - 1, 1)
    f_s = np.exp(0.576 - 0.19 * np.log(Re_s))
    dp_s = f_s * Gs**2 * Ds * (Nb + 1) / (2 * o["rho"] * De)
    # --- toplam
    Uo = 1 / (1 / h_s + RF_SHELL + do * np.log(do / di) / (2 * K_WALL) + RF_TUBE * do / di + do / (di * h_t))
    A = Nt * np.pi * do * L
    Ch = duty.m_h * o["cp"]; Cc = duty.m_c * w["cp"]
    Cmin, Cmax = min(Ch, Cc), max(Ch, Cc)
    NTU = Uo * A / Cmin
    eps = eps_counterflow(NTU, Cmin / Cmax) if n_pass == 1 else eps_shell_tube(NTU, Cmin / Cmax)
    Q = eps * Cmin * (duty.Th_in - duty.Tc_in)
    return {"do": do, "di": di, "L": L, "n_pass": n_pass, "B_ratio": B_ratio, "Nt": Nt, "Ds": Ds, "B": B, "Nb": Nb, "A": A,
            "v_t": v_t, "Re_t": Re_t, "h_t": h_t, "dp_t": dp_t, "Re_s": Re_s, "h_s": h_s, "dp_s": dp_s, "Uo": Uo,
            "NTU": NTU, "eps": eps, "Q": Q, "Q_ratio": Q / duty.Q}


@dataclass(frozen=True)
class Econ:
    hours: float = 7000.0; price: float = 0.12; eta_pump: float = 0.7; years: int = 10; rate: float = 0.10

    @property
    def crf(self):
        r, n = self.rate, self.years
        return r * (1 + r) ** n / ((1 + r) ** n - 1)


def costs(d, duty: Duty, econ: Econ):
    capital = 8000 + 259.2 * d["A"] ** 0.91                  # Hall bağıntısı, karbon çeliği, $
    P = (d["dp_t"] * duty.m_c / WATER["rho"] + d["dp_s"] * duty.m_h / KEROSENE["rho"]) / econ.eta_pump
    op = P / 1000 * econ.hours * econ.price
    return {"capital": capital, "pump_W": P, "op_annual": op, "total_annual": capital * econ.crf + op}
