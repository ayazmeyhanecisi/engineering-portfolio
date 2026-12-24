"""İki tekerlekli dengeleyici robot (tekerlekli ters sarkaç): Lagrange modeli, doğrusallaştırma, ayrık LQR, PID kaskadı,
Kalman filtresi (jiroskop sapması dahil), tamamlayıcı filtre, sabit adımlı RK4 benzetim.

Genelleştirilmiş koordinatlar: φ (tekerlek açısı, mutlak), θ (gövde eğimi, düşeyden). x = rφ.
  [(m+M)r² + I_w]  φ̈ + M r l cosθ θ̈ − M r l sinθ θ̇² = τ − b(φ̇−θ̇)
  M r l cosθ φ̈ + (M l² + I_b) θ̈ − M g l sinθ       = −τ + b(φ̇−θ̇) + F_d l cosθ   (F_d: gövde ağırlık merkezine yatay itme)
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
from scipy.linalg import solve_discrete_are, expm

G = 9.81


@dataclass
class Robot:
    M: float = 1.00         # gövde kütlesi [kg]
    m: float = 0.10         # iki tekerlek toplam [kg]
    r: float = 0.040        # tekerlek yarıçapı [m]
    l: float = 0.10         # aks–ağırlık merkezi [m]
    I_b: float = 0.0040     # gövde ataleti (AM etrafında) [kg m²]
    b: float = 0.002        # dişli/yatak sürtünmesi [N m s]
    tau_max: float = 0.60   # iki motor toplam tork sınırı [N m]

    @property
    def I_w(self):
        return 0.5 * self.m * self.r**2


def deriv(p: Robot, s, tau, Fd=0.0):
    """s = (φ, θ, φ̇, θ̇) → ṡ  (saf Python, hızlı)."""
    phi, th, dphi, dth = s
    c, sn = math.cos(th), math.sin(th)
    a11 = (p.m + p.M) * p.r**2 + p.I_w
    a12 = p.M * p.r * p.l * c
    a22 = p.M * p.l**2 + p.I_b
    fr = p.b * (dphi - dth)
    r1 = tau - fr + p.M * p.r * p.l * sn * dth**2
    r2 = -tau + fr + p.M * G * p.l * sn + Fd * p.l * c
    det = a11 * a22 - a12 * a12
    ddphi = (a22 * r1 - a12 * r2) / det
    ddth = (a11 * r2 - a12 * r1) / det
    return (dphi, dth, ddphi, ddth)


def rk4(p, s, tau, h, Fd=0.0):
    k1 = deriv(p, s, tau, Fd)
    s2 = tuple(a + 0.5 * h * b for a, b in zip(s, k1)); k2 = deriv(p, s2, tau, Fd)
    s3 = tuple(a + 0.5 * h * b for a, b in zip(s, k2)); k3 = deriv(p, s3, tau, Fd)
    s4 = tuple(a + h * b for a, b in zip(s, k3)); k4 = deriv(p, s4, tau, Fd)
    return tuple(a + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4) for a, b1, b2, b3, b4 in zip(s, k1, k2, k3, k4))


def energy(p, s):
    phi, th, dphi, dth = s
    vx = p.r * dphi + p.l * dth * math.cos(th); vy = -p.l * dth * math.sin(th)
    T = 0.5 * (p.m * (p.r * dphi) ** 2 + p.I_w * dphi**2 + p.M * (vx**2 + vy**2) + p.I_b * dth**2)
    return T + p.M * G * p.l * math.cos(th)


def linearize(p: Robot):
    """Durum z = (x, θ, ẋ, θ̇), x = rφ. Analitik doğrusallaştırma θ = 0 etrafında."""
    a11 = (p.m + p.M) * p.r**2 + p.I_w; a12 = p.M * p.r * p.l; a22 = p.M * p.l**2 + p.I_b
    det = a11 * a22 - a12**2
    Minv = np.array([[a22, -a12], [-a12, a11]]) / det
    Kg = np.array([[0, 0], [0, p.M * G * p.l]])            # yerçekimi rijitliği (θ)
    Dm = np.array([[-p.b, p.b], [p.b, -p.b]])               # sürtünme (φ̇, θ̇)
    Bq = np.array([1.0, -1.0])
    # q = (φ, θ) → z = (rφ, θ) dönüşümü
    T = np.diag([p.r, 1.0]); Ti = np.diag([1 / p.r, 1.0])
    A = np.zeros((4, 4)); A[:2, 2:] = np.eye(2)
    A[2:, :2] = T @ Minv @ Kg @ Ti
    A[2:, 2:] = T @ Minv @ Dm @ Ti
    B = np.zeros((4, 1)); B[2:, 0] = T @ Minv @ Bq
    return A, B


def c2d(A, B, dt):
    n, m = B.shape
    Mx = np.zeros((n + m, n + m)); Mx[:n, :n] = A; Mx[:n, n:] = B
    E = expm(Mx * dt)
    return E[:n, :n], E[:n, n:]


def dlqr(Ad, Bd, Q, R):
    P = solve_discrete_are(Ad, Bd, Q, R)
    K = np.linalg.solve(R + Bd.T @ P @ Bd, Bd.T @ P @ Ad)
    return K, P


# ------------------------------------------------------------------ kestirim
class Kalman:
    """Durum (x, θ, ẋ, θ̇, b_g). Ölçümler: enkoder x (nicemleme), ivmeölçer açısı θ, jiroskop θ̇ + b_g."""

    def __init__(self, Ad, Bd, dt, q_acc=0.2, q_bias=1e-4, r_enc=1e-8, r_acc=0.03**2, r_gyro=0.01**2, x0=None):
        n = 5
        self.A = np.eye(n); self.A[:4, :4] = Ad
        self.B = np.zeros((n, 1)); self.B[:4] = Bd
        G_ = np.zeros((n, 3)); G_[2, 0] = dt; G_[3, 1] = dt; G_[4, 2] = 1.0
        self.Q = G_ @ np.diag([q_acc**2, q_acc**2 * 10, q_bias**2 * dt]) @ G_.T
        self.H = np.array([[1, 0, 0, 0, 0], [0, 1, 0, 0, 0], [0, 0, 0, 1, 1.0]])
        self.R = np.diag([r_enc, r_acc, r_gyro])
        self.x = np.zeros(n) if x0 is None else np.asarray(x0, float)
        self.P = np.diag([1e-6, 0.05, 1e-3, 1e-2, 1e-3])

    def step(self, u, y):
        x = self.A @ self.x + (self.B * u).ravel()
        P = self.A @ self.P @ self.A.T + self.Q
        S = self.H @ P @ self.H.T + self.R
        K = np.linalg.solve(S, self.H @ P).T
        self.x = x + K @ (y - self.H @ x)
        IKH = np.eye(5) - K @ self.H
        self.P = IKH @ P @ IKH.T + K @ self.R @ K.T          # Joseph formu (sayısal kararlılık)
        self.P = 0.5 * (self.P + self.P.T)
        return self.x


class Complementary:
    def __init__(self, dt, alpha=0.98):  # noqa: D401
        self.dt, self.a, self.th, self.xp = dt, alpha, 0.0, None

    def step(self, y):
        x_enc, th_acc, gyro = y
        self.th = self.a * (self.th + gyro * self.dt) + (1 - self.a) * th_acc
        v = 0.0 if self.xp is None else (x_enc - self.xp) / self.dt
        self.xp = x_enc
        return np.array([x_enc, self.th, v, gyro, 0.0])


# ------------------------------------------------------------------ benzetim
def simulate(p: Robot, ctrl, T=5.0, dt=0.005, sub=5, s0=(0, 0, 0, 0), push=None, sensors=None, est=None, seed=0, x_ref=0.0, kf=None):
    """ctrl(z_hat, k) → τ isteği. push: (t0, süre, F). sensors: dict(sigma_acc, sigma_gyro, bias, cpr, acc_couple).
    est: 'kalman' | 'comp' | None (gerçek durum). Dönüş: dizi sözlüğü; devrilme (|θ| > 60°) durumunda fell=True."""
    rng = np.random.default_rng(seed)
    n = int(round(T / dt)); h = dt / sub
    s = tuple(float(v) for v in s0)
    out = {k: np.zeros(n) for k in ("t", "x", "th", "dx", "dth", "tau", "th_hat", "x_hat")}
    kal = comp = None
    if est == "kalman":
        Ad, Bd = c2d(*linearize(p), dt)
        kal = Kalman(Ad, Bd, dt, r_acc=sensors["sigma_acc"] ** 2, r_gyro=sensors["sigma_gyro"] ** 2,
                     r_enc=(2 * math.pi * p.r / sensors["cpr"]) ** 2 / 12, x0=[0, 0, 0, 0, 0], **(kf or {}))
    elif est == "comp":
        comp = Complementary(dt, **(kf or {}))
    tau = 0.0; fell = False; ddx_prev = 0.0
    for k in range(n):
        t = k * dt
        z = np.array([p.r * s[0], s[1], p.r * s[2], s[3]])
        if sensors is not None:
            q = 2 * math.pi / sensors["cpr"]
            x_enc = p.r * q * round(s[0] / q)
            # ivmeölçer açısı: yatay ivme ile bozulur (yaklaşık −a_x/g), + gürültü
            th_acc = s[1] - sensors.get("acc_couple", 1.0) * ddx_prev / G + rng.normal(0, sensors["sigma_acc"])
            gyro = s[3] + sensors["bias"] + rng.normal(0, sensors["sigma_gyro"])
            y = np.array([x_enc, th_acc, gyro])
            zh = kal.step(tau, y)[:4] if kal is not None else comp.step(y)[:4]
        else:
            zh = z
        zr = zh.copy(); zr[0] -= x_ref
        tau = float(np.clip(ctrl(zr, k), -p.tau_max, p.tau_max))
        Fd = push[2] if (push is not None and push[0] <= t < push[0] + push[1]) else 0.0
        dphi0 = s[2]
        for _ in range(sub):
            s = rk4(p, s, tau, h, Fd)
        ddx_prev = p.r * (s[2] - dphi0) / dt
        out["t"][k], out["x"][k], out["th"][k], out["dx"][k], out["dth"][k] = t, p.r * s[0], s[1], p.r * s[2], s[3]
        out["tau"][k], out["th_hat"][k], out["x_hat"][k] = tau, zh[1], zh[0]
        if abs(s[1]) > math.radians(60):
            fell = True
            for key in out:
                out[key] = out[key][:k + 1]
            break
    out["fell"] = fell
    return out


def lqr_controller(K):
    K = np.asarray(K).ravel()
    return lambda z, k: -float(K @ z)


def lqr_cascade_controller(K, th_lim=0.25):
    """LQR kazançlarının kaskad yazımı: θ_ref = −(K_x x + K_ẋ ẋ)/K_θ, ±th_lim ile sınırlı; τ = −K_θ(θ − θ_ref) − K_θ̇ θ̇.
    Sınır yokken lqr_controller ile özdeştir."""
    kx, kth, kdx, kdth = np.asarray(K).ravel()

    def c(z, k):
        x, th, dx, dth = z
        th_ref = max(min(-(kx * x + kdx * dx) / kth, th_lim), -th_lim)
        return -kth * (th - th_ref) - kdth * dth
    return c


def pid_controller(gains, dt):
    """Kaskad: dış döngü konum PD → eğim referansı; iç döngü eğim PID → tork. gains = (kp_th, ki_th, kd_th, kp_x, kd_x)."""
    kp, ki, kd, kpx, kdx = gains
    st = {"i": 0.0}

    def c(z, k):
        x, th, dx, dth = z
        th_ref = -(kpx * x + kdx * dx)                     # ileri gitmek için öne eğil
        th_ref = max(min(th_ref, 0.25), -0.25)
        e = th - th_ref
        st["i"] = max(min(st["i"] + e * dt, 0.5), -0.5)
        return kp * e + ki * st["i"] + kd * dth
    return c
