"""Paralel plakalı kanatçıklı ısı alıcı + fan: zorlanmış taşınım, basınç kaybı, fan çalışma noktası, ısıl direnç.

Kaynaklar: Teertstra, Yovanovich & Culham (2000) ısı alıcı Nusselt korelasyonu; Muzychka & Yovanovich (1998) gelişmekte olan akışta
görünür sürtünme; Kays & London giriş/çıkış kayıp katsayıları; Incropera kanat verimi (düzeltilmiş uzunluk).
Kanallı akış varsayımı: fan havası kanatçıklar arasından geçer (by-pass yok).
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import numpy as np
from scipy.optimize import brentq

AIR = {"rho": 1.16, "mu": 1.85e-5, "k": 0.0263, "Pr": 0.707, "cp": 1007.0}   # ~300 K


@dataclass(frozen=True)
class Sink:
    W: float = 0.060      # genişlik (kanatlara dik), m
    L: float = 0.060      # akış yönünde uzunluk, m
    H: float = 0.030      # kanat yüksekliği, m
    tb: float = 0.004     # taban kalınlığı, m
    N: int = 20           # kanat sayısı
    t: float = 0.0010     # kanat kalınlığı, m
    k: float = 200.0      # Al 6063, W/m·K
    rho_m: float = 2700.0

    def with_(self, **kw):
        return replace(self, **kw)

    @property
    def b(self):           # kanatlar arası boşluk
        return (self.W - self.N * self.t) / (self.N - 1)


@dataclass(frozen=True)
class Fan:
    dp_max: float = 60.0      # Pa (kapalı ağız basıncı) – varsayım, 60 mm eksenel fan sınıfı
    q_max: float = 0.0100     # m³/s (serbest debi ≈ 21 CFM)

    def dp(self, q):
        return self.dp_max * (1 - q / self.q_max)


def fRe_rect(lam):
    lam = min(lam, 1 / lam)
    return 24 - 32.527 * lam + 46.721 * lam**2 - 40.829 * lam**3 + 22.954 * lam**4 - 6.089 * lam**5


def pressure_drop(s: Sink, q):
    b, H = s.b, s.H
    V = q / ((s.N - 1) * b * H)
    Dh = 2 * b * H / (b + H)
    Re = AIR["rho"] * V * Dh / AIR["mu"]
    Lst = s.L / (Dh * max(Re, 1e-9))
    fapp = np.sqrt((3.44 / np.sqrt(Lst)) ** 2 + fRe_rect(b / H) ** 2) / max(Re, 1e-9)
    sigma = 1 - s.N * s.t / s.W
    Kc = 0.42 * (1 - sigma**2); Ke = (1 - sigma**2) ** 2
    return (Kc + Ke + 4 * fapp * s.L / Dh) * AIR["rho"] * V**2 / 2


def operating_point(s: Sink, fan: Fan):
    q = brentq(lambda q: fan.dp(q) - pressure_drop(s, q), 1e-9, fan.q_max)
    return q, fan.dp(q)


def h_teertstra(s: Sink, q):
    b = s.b
    V = q / ((s.N - 1) * b * s.H)
    Reb = AIR["rho"] * V * b / AIR["mu"]
    Res = Reb * b / s.L
    Pr = AIR["Pr"]
    Nu = ((Res * Pr / 2) ** -3 + (0.664 * np.sqrt(Res) * Pr ** (1 / 3) * np.sqrt(1 + 3.65 / np.sqrt(Res))) ** -3) ** (-1 / 3)
    return Nu * AIR["k"] / b, V, Reb


def fin_efficiency(h, k, t, H):
    """Uçta taşınımlı kanat, düzeltilmiş uzunluk Hc = H + t/2."""
    m = np.sqrt(2 * h / (k * t))
    Hc = H + t / 2
    return np.tanh(m * Hc) / (m * Hc)


def thermal_resistance(s: Sink, fan: Fan, Q_W=30.0):
    q, dp = operating_point(s, fan)
    h, V, Re = h_teertstra(s, q)
    eta = fin_efficiency(h, s.k, s.t, s.H)
    A_fin = s.N * (2 * s.H + s.t) * s.L
    A_base = (s.W - s.N * s.t) * s.L
    R_conv = 1 / (h * (A_base + eta * A_fin))
    R_base = s.tb / (s.k * s.W * s.L)
    # havanın ısınması: ortalama hava sıcaklığı yükselişi (kaynak 30 W) – çıkış/2 eşdeğer direnç
    R_air = 1 / (2 * AIR["rho"] * q * AIR["cp"])
    mass = s.rho_m * (s.W * s.L * s.tb + s.N * s.t * s.H * s.L)
    return {"R": R_conv + R_base + R_air, "R_conv": R_conv, "R_base": R_base, "R_air": R_air, "q": q, "dp": dp, "h": h, "V": V,
            "Re_b": Re, "eta": eta, "A_total": A_base + A_fin, "mass": mass, "b": s.b, "T_base_rise": Q_W * (R_conv + R_base + R_air)}


def fin_ode_efficiency(h, k, t, H, n=400):
    """Bağımsız kontrol: kanat diferansiyel denklemi θ'' = m²θ, θ(0)=1, −kθ'(H) = hθ(H) (uçta taşınım) sayısal BVP."""
    from scipy.integrate import solve_bvp
    m2 = 2 * h / (k * t)
    x = np.linspace(0, H, n)
    sol = solve_bvp(lambda x, y: np.vstack([y[1], m2 * y[0]]),
                    lambda ya, yb: np.array([ya[0] - 1, k * yb[1] + h * yb[0]]), x, np.vstack([np.ones(n), np.zeros(n)]), tol=1e-10)
    q_fin = -k * t * sol.sol(0)[1]                 # birim derinlik başına
    q_max = h * (2 * H + t)                        # tüm yüzey taban sıcaklığında
    return q_fin / q_max


def fv_cross_section(s: Sink, h, dx=None, Q_per_depth=None):
    """Bağımsız kontrol: kesitte (genişlik × yükseklik) 2D kararlı iletim, sonlu hacim. Alt yüzeyden düzgün ısı akısı,
    hava ile temas eden tüm yüzeylerde aynı h. Ortalama taban (alt yüzey) sıcaklığı / ısı → birim derinlik başına direnç."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import spsolve
    dx = dx or s.t / 6
    nx = int(round(s.W / dx)); ny_b = int(round(s.tb / dx)); ny_f = int(round(s.H / dx))
    ny = ny_b + ny_f
    solid = np.zeros((ny, nx), bool); solid[:ny_b, :] = True
    pitch = (s.W - s.t) / (s.N - 1)
    nt = int(round(s.t / dx))
    for i in range(s.N):
        x0 = int(round(i * pitch / dx)); solid[ny_b:, x0:x0 + nt] = True
    idx = -np.ones_like(solid, int); idx[solid] = np.arange(solid.sum())
    n = solid.sum(); rows, cols, vals = [], [], []; rhs = np.zeros(n); diag = np.zeros(n)
    q_flux = 1.0                                       # W/m² (doğrusal; direnç akıdan bağımsız)
    G = s.k                                            # kare hücre: k·dx/dx (birim derinlik)
    Gh = dx / (dx / (2 * s.k) + 1 / h)                 # yarım hücre iletim + taşınım, yüz uzunluğu dx
    for j in range(ny):
        for i in range(nx):
            p = idx[j, i]
            if p < 0:
                continue
            for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                jj, ii = j + dj, i + di
                if jj < 0:                                  # alt yüzey: ısı girişi
                    rhs[p] += q_flux * dx
                elif ii < 0 or ii >= nx:                    # yan kenarlar: tabanda yalıtılmış (1D modelle aynı), kanatta hava
                    if j >= ny_b:
                        diag[p] += Gh
                elif jj >= ny or not solid[jj, ii]:         # hava ile temas eden yüz
                    diag[p] += Gh
                else:
                    rows.append(p); cols.append(idx[jj, ii]); vals.append(-G); diag[p] += G
    A = sp.csr_matrix((vals + list(diag), (rows + list(range(n)), cols + list(range(n)))), shape=(n, n))
    T = spsolve(A, rhs)
    Tb = T[idx[0, :]].mean()
    return Tb / (q_flux * s.W)                         # K·m/W (birim derinlik)
