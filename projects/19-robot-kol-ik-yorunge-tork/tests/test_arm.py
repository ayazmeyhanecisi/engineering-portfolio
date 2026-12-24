import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import arm as am  # noqa: E402

A = am.Arm()


def test_ik_fk_roundtrip_both_elbows():
    rng = np.random.default_rng(0)
    r = rng.uniform(0.08, 0.54, 200); th = rng.uniform(-np.pi, np.pi, 200)
    p = np.stack([r * np.cos(th), r * np.sin(th)], -1)
    for e in (+1, -1):
        assert np.allclose(am.fk(A, am.ik(A, p, e)), p, atol=1e-12)
    with pytest.raises(ValueError):
        am.ik(A, np.array([0.6, 0.0]))


def test_jacobian_finite_difference():
    q = np.array([0.4, -1.1]); eps = 1e-7
    Jn = np.column_stack([(am.fk(A, q + e * eps) - am.fk(A, q - e * eps)) / (2 * eps) for e in np.eye(2)])
    assert np.allclose(am.jacobian(A, q), Jn, atol=1e-7)


def test_inverse_forward_dynamics_consistency():
    rng = np.random.default_rng(1)
    for _ in range(20):
        q, dq, ddq = rng.normal(size=2), rng.normal(size=2), rng.normal(size=2)
        tau = am.inverse_dynamics(A, q[None], dq[None], ddq[None])[0]
        assert np.allclose(am.forward_dynamics(A, q, dq, tau), ddq, atol=1e-10)


def test_passive_energy_conservation():
    def f(t, x):
        return np.r_[x[2:], am.forward_dynamics(A, x[:2], x[2:], np.zeros(2))]
    x0 = np.array([0.3, -0.5, 0.0, 0.0])
    sol = solve_ivp(f, (0, 2), x0, rtol=1e-11, atol=1e-12)
    E = [am.energy(A, s[:2], s[2:]) for s in sol.y.T]
    assert np.ptp(E) < 1e-7 * max(1, abs(E[0]))


def test_power_balance_on_trajectory():
    """τ·q̇ = dE/dt (sürtünmesiz)."""
    t, q, dq, ddq = am.joint_traj(np.array([0.2, -0.3]), np.array([1.4, -1.6]), "quintic", 1.0, n=4001)
    tau = am.inverse_dynamics(A, q, dq, ddq)
    E = np.array([am.energy(A, a, b) for a, b in zip(q, dq)])
    P = np.sum(tau * dq, 1)
    assert np.allclose(np.gradient(E, t)[5:-5], P[5:-5], atol=2e-3 * np.max(np.abs(P)))


def test_profiles_boundary_conditions():
    for k in ("kubik", "quintic", "trapez"):
        s, ds, dds = am.profile(k, np.array([0.0, 2.0]), 2.0)
        assert s[0] == 0 and s[1] == pytest.approx(1) and ds[0] == pytest.approx(0) and ds[1] == pytest.approx(0)
    _, _, dds = am.profile("quintic", np.array([0.0, 2.0]), 2.0)
    assert np.allclose(dds, 0)
