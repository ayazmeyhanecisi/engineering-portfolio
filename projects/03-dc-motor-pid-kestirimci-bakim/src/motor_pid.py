"""DC motor hız kontrolü: doğrusal olmayan ayrık PID simülasyonu (doyum, anti-windup, türev filtresi).

Tesis (Michigan CTMS ders örneği parametreleri):
    J dω/dt = K·i − b·ω − T_L
    L di/dt = V − R·i − K·ω
"""
from __future__ import annotations
from dataclasses import dataclass, asdict

import numpy as np
from numba import njit


@dataclass(frozen=True)
class Motor:
    J: float = 0.01     # kg·m²
    b: float = 0.1      # N·m·s
    K: float = 0.01     # V/(rad/s) = N·m/A
    R: float = 1.0      # Ω
    L: float = 0.5      # H
    V_max: float = 12.0  # sürücü gerilim sınırı [V]


@dataclass(frozen=True)
class Spec:
    overshoot_pct: float = 5.0
    settling_s: float = 2.0      # %2 bandı
    ss_error_pct: float = 1.0


@njit(cache=True)
def _f(w, i, V, TL, J, b, K, R, L):
    return (K * i - b * w - TL) / J, (V - R * i - K * w) / L


@njit(cache=True)
def _simulate(Kp, Ki, Kd, Tf, J, b, K, R, L, Vmax, r, t_end, dt, t_dist, TL_dist, aw, noise, seed):
    np.random.seed(seed)
    n = int(round(t_end / dt)) + 1
    t = np.empty(n); y = np.empty(n); u = np.empty(n); cur = np.empty(n)
    w = 0.0; i = 0.0; I = 0.0; D = 0.0; y_prev = 0.0
    for k in range(n):
        tk = k * dt
        ym = w + noise * np.random.standard_normal()   # gürültülü hız ölçümü
        e = r - ym
        # türev ölçüm üzerinden, birinci derece filtre (geri fark)
        D = (Tf * D - Kd * (ym - y_prev)) / (Tf + dt)
        v_unsat = Kp * e + I + D
        V = min(max(v_unsat, -Vmax), Vmax)
        # anti-windup: doyumda ve hata doyumu derinleştiriyorsa integrali durdur (koşullu entegrasyon)
        if (not aw) or V == v_unsat or (v_unsat > Vmax and e < 0) or (v_unsat < -Vmax and e > 0):
            I += Ki * e * dt
        t[k] = tk; y[k] = w; u[k] = V; cur[k] = i
        y_prev = ym
        TL = TL_dist if tk >= t_dist else 0.0
        # RK4
        k1w, k1i = _f(w, i, V, TL, J, b, K, R, L)
        k2w, k2i = _f(w + 0.5 * dt * k1w, i + 0.5 * dt * k1i, V, TL, J, b, K, R, L)
        k3w, k3i = _f(w + 0.5 * dt * k2w, i + 0.5 * dt * k2i, V, TL, J, b, K, R, L)
        k4w, k4i = _f(w + dt * k3w, i + dt * k3i, V, TL, J, b, K, R, L)
        w += dt / 6 * (k1w + 2 * k2w + 2 * k3w + k4w)
        i += dt / 6 * (k1i + 2 * k2i + 2 * k3i + k4i)
    return t, y, u, cur


def simulate(gains, motor=Motor(), r=1.0, t_end=5.0, dt=1e-3, Tf=0.01, t_dist=1e9, TL_dist=0.0, anti_windup=True,
             noise=0.0, seed=0):
    Kp, Ki, Kd = gains
    t, y, u, i = _simulate(Kp, Ki, Kd, Tf, motor.J, motor.b, motor.K, motor.R, motor.L, motor.V_max,
                           r, t_end, dt, t_dist, TL_dist, anti_windup, noise, seed)
    return {"t": t, "y": y, "u": u, "i": i}


def metrics(sim, r=1.0, t_cut=None):
    t, y, u = sim["t"], sim["y"], sim["u"]
    if t_cut is not None:
        m = t < t_cut; t, y, u = t[m], y[m], u[m]
    e = r - y
    os_pct = max(0.0, (y.max() - r) / r * 100)
    outside = np.where(np.abs(e) > 0.02 * r)[0]
    ts = t[outside[-1] + 1] if len(outside) and outside[-1] + 1 < len(t) else (0.0 if not len(outside) else np.inf)
    dt = t[1] - t[0]
    return {"overshoot_pct": float(os_pct), "settling_s": float(ts), "ss_error_pct": float(abs(e[-1]) / r * 100),
            "ITAE": float(np.sum(t * np.abs(e)) * dt), "IAE": float(np.sum(np.abs(e)) * dt),
            "u_max": float(np.abs(u).max()), "sat_time_s": float(np.sum(np.abs(u) >= 0.999 * np.abs(u).max()) * dt)}


def meets(m, spec=Spec()):
    return m["overshoot_pct"] <= spec.overshoot_pct and m["settling_s"] <= spec.settling_s and m["ss_error_pct"] <= spec.ss_error_pct


def plant_tf(motor=Motor()):
    import control as ct
    s = ct.tf("s")
    return motor.K / ((motor.J * s + motor.b) * (motor.L * s + motor.R) + motor.K**2)


def zn_reaction_curve(motor=Motor()):
    """Ziegler–Nichols tepki eğrisi yöntemi: açık çevrim basamak cevabının dönüm noktası teğeti → (K, L, T)."""
    import control as ct
    G = plant_tf(motor)
    t = np.linspace(0, 5, 50001)
    _, y = ct.step_response(G, t)
    dy = np.gradient(y, t)
    k = int(np.argmax(dy))
    slope = dy[k]
    Kp_proc = y[-1]
    Ldead = t[k] - y[k] / slope
    T = Kp_proc / slope
    gains = (1.2 * T / (Kp_proc * Ldead), 1.2 * T / (Kp_proc * Ldead) / (2 * Ldead), 1.2 * T / (Kp_proc * Ldead) * 0.5 * Ldead)
    return {"K_proc": float(Kp_proc), "L_dead": float(Ldead), "T": float(T), "gains": gains}


def margins(gains, motor=Motor(), Tf=0.01):
    import control as ct
    s = ct.tf("s")
    Kp, Ki, Kd = gains
    C = Kp + Ki / s + Kd * s / (Tf * s + 1)
    gm, pm, wcg, wcp = ct.margin(C * plant_tf(motor))
    return {"gain_margin": float(gm), "phase_margin_deg": float(pm), "w_crossover": float(wcp)}


__all__ = ["Motor", "Spec", "simulate", "metrics", "meets", "plant_tf", "zn_reaction_curve", "margins", "asdict"]
