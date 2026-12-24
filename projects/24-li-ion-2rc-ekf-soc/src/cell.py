"""Li-iyon hücre: 2RC eşdeğer devre modeli (ECM), HPPC ile parametre tanılama, SoC kestirimi
(Coulomb sayma · OCV tablosu · Genişletilmiş Kalman Filtresi).

Durum x = [SoC, v1, v2]; giriş i (deşarj +); çıkış V = OCV(SoC) − v1 − v2 − R0·i
  SoC_{k+1} = SoC_k − η·i·Δt / (3600·Q)
  v_{j,k+1} = a_j v_{j,k} + R_j (1 − a_j) i_k,   a_j = exp(−Δt/τ_j)   (sıfır dereceli tutma ile kesin ayrıklaştırma)
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import numpy as np
from scipy.optimize import least_squares


@dataclass
class Cell:
    Q: float = 3.0           # Ah
    R0: float = 0.025        # Ω
    R1: float = 0.012
    tau1: float = 25.0       # s
    R2: float = 0.018
    tau2: float = 600.0      # s
    eta: float = 1.0         # Coulomb verimi
    # OCV: Plett "combined" modeli: K0 − K1/s − K2 s + K3 ln s + K4 ln(1−s)
    K: tuple = (3.75, 0.0015, -0.42, 0.09, -0.015)

    def ocv(self, s):
        s = np.clip(s, 1e-3, 1 - 1e-3)
        K0, K1, K2, K3, K4 = self.K
        return K0 - K1 / s - K2 * s + K3 * np.log(s) + K4 * np.log(1 - s)

    def docv(self, s):
        s = np.clip(s, 1e-3, 1 - 1e-3)
        K0, K1, K2, K3, K4 = self.K
        return K1 / s**2 - K2 + K3 / s - K4 / (1 - s)


def simulate(c: Cell, i, dt=1.0, soc0=1.0):
    """Gerçek hücre (model) yanıtı. i: akım dizisi [A] (deşarj +). Dönüş: V, SoC, v1, v2."""
    n = len(i); a1, a2 = np.exp(-dt / c.tau1), np.exp(-dt / c.tau2)
    soc = np.empty(n); v1 = np.empty(n); v2 = np.empty(n)
    s, x1, x2 = soc0, 0.0, 0.0
    for k in range(n):
        soc[k], v1[k], v2[k] = s, x1, x2
        s = s - c.eta * i[k] * dt / (3600 * c.Q)
        x1 = a1 * x1 + c.R1 * (1 - a1) * i[k]
        x2 = a2 * x2 + c.R2 * (1 - a2) * i[k]
    V = c.ocv(soc) - v1 - v2 - c.R0 * i
    return V, soc, v1, v2


# ------------------------------------------------------------------ profiller
def hppc(c: Cell, I=3.0, pulse=60, rest=1800, prerest=3600, dt=1.0, soc_levels=(0.9, 0.7, 0.5, 0.3, 0.1)):
    """Her SoC seviyesine 1C ile in, prerest s dinlen (yavaş RC kolu sönsün), deşarj darbesi (pulse s) + dinlenme (rest s).
    Darbe, yavaş kolu (τ2) yeterince uyaracak kadar uzun olmalı: 10 saniyelik darbede R2 tanılanamaz."""
    segs, cur = [], []
    soc = 1.0
    for lvl in soc_levels:
        n_dis = int(round((soc - lvl) * 3600 * c.Q / I / dt))
        cur += [I] * n_dis + [0.0] * int(prerest / dt)
        start = len(cur)
        cur += [I] * int(pulse / dt) + [0.0] * int(rest / dt)
        segs.append((start, start + int(pulse / dt), start + int(pulse / dt) + int(rest / dt), lvl))
        soc = lvl - I * pulse / (3600 * c.Q)
    return np.array(cur), segs


def drive_cycle(n=12000, dt=1.0, seed=0, I_mean=1.2):
    """Sentetik dinamik yük (EV benzeri): rastgele süreli hızlanma/fren darbeleri + dinlenme; rejeneratif (−) akım dahil."""
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < n:
        kind = rng.choice(["accel", "cruise", "regen", "rest"], p=[0.3, 0.35, 0.15, 0.2])
        L = int(rng.integers(5, 60))
        if kind == "accel":
            out += list(rng.uniform(4, 9) * np.ones(L))
        elif kind == "cruise":
            out += list(rng.uniform(0.5, 2.5) + 0.3 * rng.standard_normal(L))
        elif kind == "regen":
            out += list(-rng.uniform(1, 4) * np.ones(L))
        else:
            out += [0.0] * L
    i = np.array(out[:n])
    return i * I_mean / max(i.mean(), 1e-9)


# ------------------------------------------------------------------ tanılama
def identify_pulse(t_rel, V_rel, V_before, I, dV0):
    """Bir HPPC darbesinden: R0 = ani gerilim sıçraması / I; dinlenme eğrisi V(t) = V∞ − A1 e^{−t/τ1} − A2 e^{−t/τ2} uydurması,
    A_j = R_j I (1 − e^{−T_p/τ_j}). Dönüş: R0, R1, τ1, R2, τ2."""
    R0 = dV0 / I

    def model(p, t):
        Vinf, A1, ltau1, A2, ltau2 = p
        return Vinf - A1 * np.exp(-t / np.exp(ltau1)) - A2 * np.exp(-t / np.exp(ltau2))

    p0 = [V_rel[-1], 0.01, np.log(20), 0.01, np.log(500)]
    res = least_squares(lambda p: model(p, t_rel) - V_rel, p0,
                        bounds=([V_rel[-1] - 0.1, 0, np.log(1), 0, np.log(100)], [V_rel[-1] + 0.1, 0.5, np.log(100), 0.5, np.log(5000)]))
    Vinf, A1, lt1, A2, lt2 = res.x
    return R0, A1, np.exp(lt1), A2, np.exp(lt2)


def identify_hppc(c_true: Cell, V, i, segs, pulse=60, dt=1.0):
    out = []
    for (s0, s1, s2, lvl) in segs:
        I = i[s0]
        dV0 = V[s0 - 1] - V[s0]
        t_rel = np.arange(s2 - s1) * dt
        V_rel = V[s1:s2]
        R0, A1, tau1, A2, tau2 = identify_pulse(t_rel, V_rel, V[s0 - 1], I, dV0)
        R1 = A1 / (I * (1 - np.exp(-pulse / tau1))); R2 = A2 / (I * (1 - np.exp(-pulse / tau2)))
        # dinlenme ani geri sıçraması da R0 verir; iki tahminin ortalaması
        R0b = (V[s1] - V[s1 - 1]) / I
        out.append({"soc": lvl, "R0": 0.5 * (R0 + R0b), "R1": R1, "tau1": tau1, "R2": R2, "tau2": tau2})
    return out


def fit_ocv(soc, ocv, K0=None):
    """Plett combined OCV modeli doğrusal en küçük kareler."""
    s = np.clip(np.asarray(soc), 1e-3, 1 - 1e-3)
    A = np.column_stack([np.ones_like(s), -1 / s, -s, np.log(s), np.log(1 - s)])
    K, *_ = np.linalg.lstsq(A, np.asarray(ocv), rcond=None)
    return tuple(K)


# ------------------------------------------------------------------ kestiriciler
def coulomb(i_meas, dt, soc0, Q):
    return soc0 - np.concatenate([[0.0], np.cumsum(i_meas[:-1])]) * dt / (3600 * Q)


def ocv_inverse(c: Cell, V_meas, i_meas):
    """Ölçülen gerilimden (R0 düzeltmeli) OCV'yi tersine çevir: polarizasyonu yok sayar."""
    grid = np.linspace(0.001, 0.999, 2000); oc = c.ocv(grid)
    return np.interp(V_meas + c.R0 * i_meas, oc, grid)


class EKF:
    def __init__(self, c: Cell, dt=1.0, soc0=0.5, P0=(0.1, 1e-4, 1e-4), q=(1e-10, 1e-7, 1e-7), r=5e-3**2):
        self.c, self.dt = c, dt
        self.x = np.array([soc0, 0.0, 0.0]); self.P = np.diag(P0); self.Qn = np.diag(q); self.Rn = r
        self.a1, self.a2 = np.exp(-dt / c.tau1), np.exp(-dt / c.tau2)
        self.A = np.diag([1.0, self.a1, self.a2])

    def step(self, i, V):
        c = self.c
        # ölçüm güncellemesi (bu adımdaki V, bu adımın durumuna karşılık gelir)
        H = np.array([c.docv(self.x[0]), -1.0, -1.0])
        Vhat = c.ocv(self.x[0]) - self.x[1] - self.x[2] - c.R0 * i
        S = H @ self.P @ H + self.Rn
        K = self.P @ H / S
        self.x = self.x + K * (V - Vhat)
        I_KH = np.eye(3) - np.outer(K, H)
        self.P = I_KH @ self.P @ I_KH.T + self.Rn * np.outer(K, K)
        est = self.x[0]
        # zaman güncellemesi
        self.x = np.array([self.x[0] - c.eta * i * self.dt / (3600 * c.Q),
                           self.a1 * self.x[1] + c.R1 * (1 - self.a1) * i,
                           self.a2 * self.x[2] + c.R2 * (1 - self.a2) * i])
        self.P = self.A @ self.P @ self.A.T + self.Qn
        return est, float(np.sqrt(self.P[0, 0]))


def run_ekf(c_model: Cell, i_meas, V_meas, dt=1.0, soc0=0.5, **kw):
    f = EKF(c_model, dt, soc0, **kw)
    out = np.array([f.step(a, b) for a, b in zip(i_meas, V_meas)])
    return out[:, 0], out[:, 1]
