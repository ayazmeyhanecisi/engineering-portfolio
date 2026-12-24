"""Basınçlı su şebekesi: Darcy–Weisbach + Colebrook, santrifüj pompa (benzerlik yasaları), tam Newton şebeke çözücüsü.

Bilinmeyenler: hat debileri Q (n_l) ve düğüm enerji yükleri H (n_j). Denklemler:
  hat:    h_i(Q_i) − (H_a − H_b) = 0        (pompa hattında h = −(s²H0 − kQ|Q|))
  düğüm:  Σ giren Q − Σ çıkan Q − d_j = 0
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np

G = 9.81
NU = 1.0e-6        # m²/s, su ~20 °C
RHO = 998.0


def colebrook(Re, rel_rough):
    """Colebrook–White, sabit nokta iterasyonu (Swamee–Jain başlangıç). Laminerde 64/Re."""
    Re = np.maximum(np.asarray(Re, float), 1e-9)
    f_sj = 0.25 / np.log10(rel_rough / 3.7 + 5.74 / Re**0.9) ** 2
    x = 1 / np.sqrt(f_sj)
    for _ in range(50):
        x = -2 * np.log10(rel_rough / 3.7 + 2.51 * x / Re)
    f = 1 / x**2
    return np.where(Re < 2000, 64 / Re, f)


def swamee_jain(Re, rel_rough):
    return 0.25 / np.log10(rel_rough / 3.7 + 5.74 / Re**0.9) ** 2


@dataclass
class Pump:
    H0: float = 70.0        # kapalı vana basma yüksekliği, m (s = 1)
    k: float = 5556.0       # s²/m⁵
    Q_bep: float = 0.050    # m³/s (s = 1)
    eta_max: float = 0.80

    def head(self, Q, s=1.0):
        return s**2 * self.H0 - self.k * Q * np.abs(Q)

    def eff(self, Q, s=1.0):
        x = Q / (s * self.Q_bep)                               # benzer nokta: Q/s
        return np.clip(self.eta_max * (2 * x - x**2), 0.05, None)


@dataclass
class Network:
    nodes: list                     # düğüm adları (bağlantı düğümleri)
    elev: np.ndarray                # m
    fixed: dict                     # sabit yüklü düğüm adı → yük [m] (rezervuar)
    links: list                     # (ad, a, b, tip, L, D, eps) ; tip 'pipe' | 'pump'
    pump: Pump = field(default_factory=Pump)
    const_f: float | None = None    # doğrulama için sabit sürtünme katsayısı

    def __post_init__(self):
        self.ix = {n: i for i, n in enumerate(self.nodes)}

    def _h(self, Q, s):
        h = np.zeros(len(self.links)); dh = np.zeros(len(self.links))
        for i, (_, a, b, typ, L, D, eps) in enumerate(self.links):
            q = Q[i]
            if typ == "pump":
                h[i] = -self.pump.head(q, s); dh[i] = 2 * self.pump.k * max(abs(q), 1e-6)
            else:
                A = np.pi * D**2 / 4
                if self.const_f is None:
                    Re = abs(q) / A * D / NU
                    f = float(colebrook(max(Re, 1.0), eps / D))
                else:
                    f = self.const_f
                r = 8 * f * L / (G * np.pi**2 * D**5)
                h[i] = r * q * abs(q); dh[i] = 2 * r * max(abs(q), 1e-6)
        return h, dh

    def solve(self, demand, s=1.0, Q0=None, tol=1e-10, it=100):
        nl, nj = len(self.links), len(self.nodes)
        Q = np.full(nl, 0.01) if Q0 is None else Q0.copy()
        H = np.full(nj, max(self.fixed.values()) + 20.0)
        Afix = np.zeros(nl)
        A = np.zeros((nl, nj))
        for i, (_, a, b, *_r) in enumerate(self.links):
            if a in self.ix: A[i, self.ix[a]] += 1
            else: Afix[i] += self.fixed[a]
            if b in self.ix: A[i, self.ix[b]] -= 1
            else: Afix[i] -= self.fixed[b]
        for _ in range(it):
            h, dh = self._h(Q, s)
            r1 = h - (A @ H + Afix)
            r2 = -A.T @ Q - demand                               # düğüme giren − çıkan − talep
            J = np.block([[np.diag(dh), -A], [-A.T, np.zeros((nj, nj))]])
            dx = np.linalg.solve(J, -np.r_[r1, r2])
            Q += dx[:nl]; H += dx[nl:]
            if np.max(np.abs(dx)) < tol:
                break
        h, _ = self._h(Q, s)
        return {"Q": Q, "H": H, "p_head": H - self.elev, "h": h, "A": A, "Afix": Afix,
                "res_mass": float(np.max(np.abs(-A.T @ Q - demand))), "res_energy": float(np.max(np.abs(h - (A @ H + Afix))))}


def demo_network():
    """Rezervuar (R, +5 m) → pompa → 5 düğümlü ilmekli dağıtım şebekesi (temsilî küçük bir yerleşim/tesis)."""
    nodes = ["N1", "N2", "N3", "N4", "N5"]
    elev = np.array([5.0, 12.0, 10.0, 18.0, 22.0])
    e = 0.05e-3                                                   # PE/çelik pürüzlülük (temsilî)
    links = [("Pompa", "R", "N1", "pump", 0, 0, 0),
             ("P1", "N1", "N2", "pipe", 600, 0.25, e), ("P2", "N1", "N3", "pipe", 500, 0.20, e),
             ("P3", "N2", "N3", "pipe", 400, 0.15, e), ("P4", "N2", "N4", "pipe", 700, 0.20, e),
             ("P5", "N3", "N5", "pipe", 800, 0.15, e), ("P6", "N4", "N5", "pipe", 500, 0.15, e)]
    return Network(nodes, elev, {"R": 5.0}, links)
