"""2D kafes sistem: doğrudan rijitlik yöntemi, eleman kuvvetleri, Euler burkulması, kesit (boyut) optimizasyonu.

Optimizasyon: en az kütle; şartlar σ ≤ σ_em (çekme/basma), basma elemanlarında Euler burkulması (emniyet katsayısıyla),
düğüm sehimi ≤ sınır. Değişkenler: dairesel boru elemanların dış çapı (et kalınlığı oranı sabit, D/t = 20).
Çözücü: SciPy SLSQP (sayısal gradyan).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


@dataclass
class Truss:
    nodes: np.ndarray          # (n, 2) m
    elems: np.ndarray          # (m, 2) düğüm indeksleri
    fixed: list                # [(düğüm, 0|1), ...] sabit serbestlik
    loads: dict                # {düğüm: (Fx, Fy)} N
    E: float = 210e9
    rho: float = 7850.0
    Dt: float = 20.0           # D/t oranı

    def __post_init__(self):
        d = self.nodes[self.elems[:, 1]] - self.nodes[self.elems[:, 0]]
        self.L = np.hypot(d[:, 0], d[:, 1])
        self.c = d[:, 0] / self.L; self.s = d[:, 1] / self.L
        n = len(self.nodes)
        self.ndof = 2 * n
        free = np.ones(self.ndof, bool)
        for nd, k in self.fixed:
            free[2 * nd + k] = False
        self.free = np.flatnonzero(free)
        self.F = np.zeros(self.ndof)
        for nd, (fx, fy) in self.loads.items():
            self.F[2 * nd] += fx; self.F[2 * nd + 1] += fy
        self.dofs = np.c_[2 * self.elems[:, 0], 2 * self.elems[:, 0] + 1, 2 * self.elems[:, 1], 2 * self.elems[:, 1] + 1]
        self.B = np.c_[-self.c, -self.s, self.c, self.s]       # eksenel uzama = B·u_e

    # boru kesiti (D dış çap, t = D/Dt)
    def area(self, D):
        t = D / self.Dt
        return np.pi / 4 * (D**2 - (D - 2 * t) ** 2)

    def inertia(self, D):
        t = D / self.Dt
        return np.pi / 64 * (D**4 - (D - 2 * t) ** 4)

    def solve(self, A):
        K = np.zeros((self.ndof, self.ndof))
        k = self.E * A / self.L
        for e in range(len(self.elems)):
            K[np.ix_(self.dofs[e], self.dofs[e])] += k[e] * np.outer(self.B[e], self.B[e])
        u = np.zeros(self.ndof)
        Kf = K[np.ix_(self.free, self.free)]
        u[self.free] = np.linalg.solve(Kf, self.F[self.free])
        N = k * np.einsum("ij,ij->i", self.B, u[self.dofs])       # eksenel kuvvet (+ çekme)
        return u, N, K

    def mass(self, D):
        return float(np.sum(self.rho * self.area(D) * self.L))


def pratt_bridge(span=24.0, panels=6, height=3.0, P=60e3):
    """Pratt tipi köprü kafesi: alt başlık düğümlerinde yük (yol tablası), sol mafsal, sağ kayar mesnet."""
    dx = span / panels
    bot = [(i * dx, 0.0) for i in range(panels + 1)]
    top = [(i * dx, height) for i in range(1, panels)]
    nodes = np.array(bot + top)
    nb = panels + 1
    T = lambda i: nb + i - 1                     # üst düğüm i (1..panels−1)
    el = [(i, i + 1) for i in range(panels)]     # alt başlık
    el += [(T(i), T(i + 1)) for i in range(1, panels - 1)]   # üst başlık
    el += [(0, T(1)), (panels, T(panels - 1))]   # uç dikmeleri (eğik)
    el += [(i, T(i)) for i in range(1, panels)]  # dikmeler
    mid = panels // 2
    for i in range(1, panels - 1):               # çaprazlar (Pratt: ortaya doğru aşağı inen)
        el.append((T(i), i + 1) if i < mid else (T(i + 1), i))
    loads = {i: (0.0, -P) for i in range(1, panels)}
    return Truss(nodes, np.array(el), fixed=[(0, 0), (0, 1), (panels, 1)], loads=loads)


def howe_bridge(span=24.0, panels=6, height=3.0, P=60e3):
    """Howe: çaprazlar ortaya doğru yukarı çıkar (Pratt'ın aynası)."""
    t = pratt_bridge(span, panels, height, P)
    nb = panels + 1; T = lambda i: nb + i - 1; mid = panels // 2
    el = [tuple(e) for e in t.elems[: -(panels - 2)]]
    for i in range(1, panels - 1):
        el.append((i, T(i + 1)) if i < mid else (i + 1, T(i)))
    return Truss(t.nodes, np.array(el), fixed=t.fixed, loads=t.loads)


def warren_bridge(span=24.0, panels=6, height=3.0, P=60e3):
    """Warren (dikmesiz): üst düğümler panel ortalarında, eşkenar olmayan üçgenler."""
    dx = span / panels
    bot = [(i * dx, 0.0) for i in range(panels + 1)]
    top = [((i + 0.5) * dx, height) for i in range(panels)]
    nodes = np.array(bot + top); nb = panels + 1
    el = [(i, i + 1) for i in range(panels)] + [(nb + i, nb + i + 1) for i in range(panels - 1)]
    for i in range(panels):
        el += [(i, nb + i), (nb + i, i + 1)]
    loads = {i: (0.0, -P) for i in range(1, panels)}
    return Truss(nodes, np.array(el), fixed=[(0, 0), (0, 1), (panels, 1)], loads=loads)
