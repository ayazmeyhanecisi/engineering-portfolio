import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import wip  # noqa: E402

P = wip.Robot()


def f_z(z, u):
    s = (z[0] / P.r, z[1], z[2] / P.r, z[3])
    d = wip.deriv(P, s, u)
    return np.array([d[0] * P.r, d[1], d[2] * P.r, d[3]])


def test_linearization_matches_finite_difference():
    A, B = wip.linearize(P)
    eps = 1e-6
    An = np.column_stack([(f_z(e * eps, 0) - f_z(-e * eps, 0)) / (2 * eps) for e in np.eye(4)])
    Bn = ((f_z(np.zeros(4), eps) - f_z(np.zeros(4), -eps)) / (2 * eps)).reshape(4, 1)
    assert np.allclose(A, An, atol=1e-6) and np.allclose(B, Bn, atol=1e-6)


def test_energy_conserved_without_friction_and_torque():
    p = wip.Robot(b=0.0)
    s = (0.0, 0.3, 0.0, 0.0); E0 = wip.energy(p, s)
    for _ in range(2000):
        s = wip.rk4(p, s, 0.0, 1e-4)
    assert wip.energy(p, s) == pytest.approx(E0, rel=1e-8)


def test_open_loop_unstable_and_dlqr_matches_python_control():
    import control
    A, B = wip.linearize(P)
    assert np.max(np.linalg.eigvals(A).real) > 1
    Ad, Bd = wip.c2d(A, B, 0.005)
    Q = np.diag([10, 100, 1, 1]); R = np.array([[100.0]])
    K, _ = wip.dlqr(Ad, Bd, Q, R)
    Kc, _, _ = control.dlqr(Ad, Bd, Q, R)
    assert np.allclose(K, Kc, rtol=1e-6)
    assert np.max(np.abs(np.linalg.eigvals(Ad - Bd @ K))) < 1


def test_lqr_recovers_tilt_on_nonlinear_model():
    A, B = wip.linearize(P); Ad, Bd = wip.c2d(A, B, 0.005)
    K, _ = wip.dlqr(Ad, Bd, np.diag([10, 100, 1, 1]), np.array([[100.0]]))
    out = wip.simulate(P, wip.lqr_controller(K), T=4.0, s0=(0, math.radians(8), 0, 0))
    assert not out["fell"] and abs(out["th"][-1]) < 1e-3 and abs(out["x"][-1]) < 0.02


def test_kalman_estimates_bias_and_angle():
    A, B = wip.linearize(P); Ad, Bd = wip.c2d(A, B, 0.005)
    K, _ = wip.dlqr(Ad, Bd, np.diag([10, 100, 1, 1]), np.array([[100.0]]))
    sens = {"sigma_acc": 0.03, "sigma_gyro": 0.01, "bias": 0.05, "cpr": 1440, "acc_couple": 1.0}
    out = wip.simulate(P, wip.lqr_controller(K), T=6.0, s0=(0, math.radians(3), 0, 0), sensors=sens, est="kalman", seed=1)
    assert not out["fell"]
    e = out["th_hat"][-400:] - out["th"][-400:]
    assert np.sqrt(np.mean(e**2)) < math.radians(0.5)
