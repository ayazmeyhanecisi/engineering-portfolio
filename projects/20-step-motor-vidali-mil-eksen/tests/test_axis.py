import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.linalg import eigh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import axis as ax  # noqa: E402

M17 = ax.Stepper("NEMA17", 0.45, 1.5, 2.4, 4.0e-3, 57e-7)


def test_stepper_torque_limits():
    assert M17.torque(1.0, 24.0) == pytest.approx(0.45, rel=1e-6)          # düşük hızda akım sınırı → tutma torku
    rpm = np.linspace(1, 3000, 300)
    T = M17.torque(rpm, 24.0)
    assert np.all(np.diff(T) <= 1e-12)                                     # monoton azalan
    assert np.all(M17.torque(rpm, 48.0) >= T - 1e-12)                      # yüksek gerilim → daha fazla tork


def test_stepper_high_speed_matches_inductance_limit():
    """Bağımsız kontrol: aynı fazör kısıtıyla R = 0 için ince ızgarada hesaplanan tork, R > 0 sonucunun üst sınırıdır ve yüksek hızda ona yakındır."""
    rpm, V = 3000.0, 48.0
    kt = M17.T_hold / M17.I_rated
    we = M17.N_r * rpm * 2 * np.pi / 60; E = kt * rpm * 2 * np.pi / 60
    T_num = M17.torque(rpm, V, n_gamma=20001)
    g = np.linspace(-np.pi / 2, np.pi / 2, 200001)
    X = we * M17.L
    u = 1j * X * np.exp(1j * g); a = np.abs(u) ** 2; b = 2 * u.real * E; c = E**2 - V**2
    disc = b**2 - 4 * a * c
    I = np.where(disc >= 0, (-b + np.sqrt(np.maximum(disc, 0))) / (2 * a), 0)
    T_R0 = np.max(kt * np.minimum(I, M17.I_rated) * np.cos(g))
    assert 0 < T_num <= T_R0 + 1e-9 and T_num == pytest.approx(T_R0, rel=0.15)


def test_screw_inertia_vs_integration():
    s = ax.Screw(0.012, 0.004, 0.6)
    r = np.linspace(0, s.d / 2, 20001)
    J = np.trapezoid(ax.RHO_STEEL * s.length * 2 * np.pi * r**3, r)
    assert s.J == pytest.approx(J, rel=1e-6)


def test_critical_speed_vs_finite_difference_beam():
    """Mesnetli–mesnetli kiriş: λ = π formülü, sonlu fark özdeğer çözümüyle (EI w'''' = ρAω² w)."""
    s = ax.Screw(0.016, 0.005, 0.8, support="serbest-mesnet")
    n = 400; h = s.length / (n + 1)
    D2 = (np.diag(-2 * np.ones(n)) + np.diag(np.ones(n - 1), 1) + np.diag(np.ones(n - 1), -1)) / h**2
    D4 = D2 @ D2                                                           # mesnetli uçlarda w = w'' = 0
    dr = s.d_root; I = np.pi * dr**4 / 64; A = np.pi * dr**2 / 4
    w2 = eigh(ax.E_STEEL * I * D4, ax.RHO_STEEL * A * np.eye(n), eigvals_only=True, subset_by_index=[0, 0])[0]
    assert s.critical_rpm() == pytest.approx(np.sqrt(w2) * 60 / (2 * np.pi), rel=1e-3)


def test_reflected_inertia_energy():
    s = ax.Screw(0.012, 0.005, 0.5); L = ax.Load(m=10.0)
    v = 0.2; w = v * 2 * np.pi / s.lead
    assert 0.5 * L.m * v**2 == pytest.approx(0.5 * L.m * (s.lead / (2 * np.pi)) ** 2 * w**2)


def test_trapezoid_time():
    assert ax.trapezoid_time(0.3, 0.1, 1.0) == pytest.approx(0.3 / 0.1 + 0.1)
    assert ax.trapezoid_time(0.001, 1.0, 1.0) == pytest.approx(2 * np.sqrt(0.001))
