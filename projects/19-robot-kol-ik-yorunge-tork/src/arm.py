"""Düşey düzlemde 2 eksenli robot kol: ileri/ters kinematik, Jacobian, yörünge profilleri, ters dinamik (Lagrange, kapalı form),
ileri dinamik (doğrulama), motor + redüktör seçimi.

Açılar: q1 yataydan (taban eklemi), q2 1. uzva göre. Yerçekimi −y yönünde.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

G = 9.81


@dataclass
class Arm:
    L1: float = 0.30
    L2: float = 0.25
    m1: float = 1.20          # 1. uzuv (çubuk) [kg]
    m2: float = 0.80          # 2. uzuv [kg]
    m_motor2: float = 0.40    # 2. eklem motoru+redüktör (1. uzvun ucunda) [kg]
    m_load: float = 0.50      # uç yük (tutucu + parça) [kg]

    # eşdeğer parametreler (uzuvlar düzgün çubuk)
    @property
    def a(self):
        """Dinamik katsayılar: M11 = a1 + 2 a2 cos q2, M12 = a3 + a2 cos q2, M22 = a3; yerçekimi g1, g2."""
        L1, L2 = self.L1, self.L2
        m2t = self.m2 + self.m_load
        lc2 = (self.m2 * L2 / 2 + self.m_load * L2) / m2t                      # 2. uzuv + yük ağırlık merkezi
        I2 = self.m2 * L2**2 / 12 + self.m2 * (L2 / 2 - lc2) ** 2 + self.m_load * (L2 - lc2) ** 2
        I1 = self.m1 * L1**2 / 12
        a1 = I1 + self.m1 * (L1 / 2) ** 2 + (self.m_motor2 + m2t) * L1**2 + I2 + m2t * lc2**2
        a2 = m2t * L1 * lc2
        a3 = I2 + m2t * lc2**2
        g1 = (self.m1 * L1 / 2 + (self.m_motor2 + m2t) * L1) * G
        g2 = m2t * lc2 * G
        return a1, a2, a3, g1, g2


def fk(arm, q):
    q1, q2 = q[..., 0], q[..., 1]
    x = arm.L1 * np.cos(q1) + arm.L2 * np.cos(q1 + q2)
    y = arm.L1 * np.sin(q1) + arm.L2 * np.sin(q1 + q2)
    return np.stack([x, y], -1)


def ik(arm, p, elbow=+1):
    """Analitik ters kinematik. elbow = +1 'dirsek yukarı' (q2 < 0), −1 'dirsek aşağı'."""
    x, y = p[..., 0], p[..., 1]
    c2 = (x**2 + y**2 - arm.L1**2 - arm.L2**2) / (2 * arm.L1 * arm.L2)
    if np.any(np.abs(c2) > 1 + 1e-12):
        raise ValueError("hedef çalışma alanı dışında")
    c2 = np.clip(c2, -1, 1)
    q2 = -elbow * np.arccos(c2)
    q1 = np.arctan2(y, x) - np.arctan2(arm.L2 * np.sin(q2), arm.L1 + arm.L2 * np.cos(q2))
    return np.stack([q1, q2], -1)


def jacobian(arm, q):
    q1, q2 = q
    s1, c1, s12, c12 = np.sin(q1), np.cos(q1), np.sin(q1 + q2), np.cos(q1 + q2)
    return np.array([[-arm.L1 * s1 - arm.L2 * s12, -arm.L2 * s12], [arm.L1 * c1 + arm.L2 * c12, arm.L2 * c12]])


def mass_matrix(arm, q):
    a1, a2, a3, _, _ = arm.a
    c2 = np.cos(q[1])
    return np.array([[a1 + 2 * a2 * c2, a3 + a2 * c2], [a3 + a2 * c2, a3]])


def inverse_dynamics(arm, q, dq, ddq):
    """τ = M(q) q̈ + C(q, q̇) q̇ + g(q). Diziler (N, 2)."""
    a1, a2, a3, g1, g2 = arm.a
    q1, q2 = q[:, 0], q[:, 1]
    d1, d2 = dq[:, 0], dq[:, 1]
    dd1, dd2 = ddq[:, 0], ddq[:, 1]
    c2, s2 = np.cos(q2), np.sin(q2)
    t1 = (a1 + 2 * a2 * c2) * dd1 + (a3 + a2 * c2) * dd2 - a2 * s2 * (2 * d1 * d2 + d2**2) + g1 * np.cos(q1) + g2 * np.cos(q1 + q2)
    t2 = (a3 + a2 * c2) * dd1 + a3 * dd2 + a2 * s2 * d1**2 + g2 * np.cos(q1 + q2)
    return np.stack([t1, t2], -1)


def forward_dynamics(arm, q, dq, tau):
    a1, a2, a3, g1, g2 = arm.a
    c2, s2 = np.cos(q[1]), np.sin(q[1])
    M = mass_matrix(arm, q)
    h = np.array([-a2 * s2 * (2 * dq[0] * dq[1] + dq[1] ** 2) + g1 * np.cos(q[0]) + g2 * np.cos(q[0] + q[1]),
                  a2 * s2 * dq[0] ** 2 + g2 * np.cos(q[0] + q[1])])
    return np.linalg.solve(M, tau - h)


def energy(arm, q, dq):
    a1, a2, a3, g1, g2 = arm.a
    M = mass_matrix(arm, q)
    return 0.5 * dq @ M @ dq + g1 * np.sin(q[0]) + g2 * np.sin(q[0] + q[1])


# ------------------------------------------------------------------ yörünge profilleri (0 → 1 normalleştirilmiş)
def profile(kind, t, T, a_frac=1 / 3):
    """s(t), ṡ, s̈ : 0 → 1 süre T. kind: 'kubik' | 'quintic' | 'trapez' (ivme süresi a_frac·T)."""
    x = np.clip(t / T, 0, 1)
    if kind == "kubik":
        s = 3 * x**2 - 2 * x**3; ds = (6 * x - 6 * x**2) / T; dds = (6 - 12 * x) / T**2
    elif kind == "quintic":
        s = 10 * x**3 - 15 * x**4 + 6 * x**5; ds = (30 * x**2 - 60 * x**3 + 30 * x**4) / T; dds = (60 * x - 180 * x**2 + 120 * x**3) / T**2
    elif kind == "trapez":
        ta = a_frac; v = 1 / (1 - ta)                                          # normalleştirilmiş tepe hız
        acc = v / ta
        s = np.where(x < ta, 0.5 * acc * x**2, np.where(x < 1 - ta, 0.5 * acc * ta**2 + v * (x - ta), 1 - 0.5 * acc * (1 - x) ** 2))
        ds = np.where(x < ta, acc * x, np.where(x < 1 - ta, v, acc * (1 - x))) / T
        dds = np.where(x < ta, acc, np.where(x < 1 - ta, 0.0, -acc)) / T**2
    else:
        raise ValueError(kind)
    return s, ds, dds


def joint_traj(qa, qb, kind, T, n=801):
    t = np.linspace(0, T, n)
    s, ds, dds = profile(kind, t, T)
    dq = (qb - qa)
    return t, qa + np.outer(s, dq), np.outer(ds, dq), np.outer(dds, dq)


def cart_line_traj(arm, pa, pb, kind, T, elbow=+1, n=801):
    """Kartezyen düz çizgi: p(s) = pa + s(pb − pa); q = IK(p); q̇ = J⁻¹ṗ; q̈ = J⁻¹(p̈ − J̇q̇) (sayısal türev ile)."""
    t = np.linspace(0, T, n)
    s, ds, dds = profile(kind, t, T)
    p = pa + np.outer(s, pb - pa)
    q = ik(arm, p, elbow)
    dq = np.gradient(q, t, axis=0); ddq = np.gradient(dq, t, axis=0)
    return t, q, dq, ddq, p


# ------------------------------------------------------------------ motor + redüktör
@dataclass
class Motor:
    name: str
    T_cont: float      # N·m sürekli
    T_peak: float      # N·m tepe
    n_max: float       # rpm
    J_rotor: float     # kg m²


def motor_check(motor, tau_load, dq_load, ddq_load, ratio, eff=0.85, J_gear=0.0):
    """Motor tarafı tork: τ_m = τ_yük/(n·η) + (J_rotor + J_gear)·n·q̈. Dönüş: tepe, RMS (ısıl), en yüksek hız."""
    tau_m = tau_load / (ratio * eff) + (motor.J_rotor + J_gear) * ratio * ddq_load
    rpm = np.abs(dq_load) * ratio * 60 / (2 * np.pi)
    return float(np.max(np.abs(tau_m))), float(np.sqrt(np.mean(tau_m**2))), float(np.max(rpm))
