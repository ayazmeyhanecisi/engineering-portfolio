import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import building as bd  # noqa: E402


def test_steady_state_equals_UA_dT():
    b = bd.Building(q_int=0.0)
    n = 24 * 30
    To = np.full(n, -5.0); I = np.zeros(n)
    Ti, Tm, Q, un = bd.simulate(b, To, I, 20.0)
    assert Q[-1] == pytest.approx(b.UA * 25.0, rel=1e-6)
    assert Ti[-1] == pytest.approx(20.0, abs=1e-9)


def test_series_conductance_consistency():
    b = bd.Building()
    assert 1 / (1 / b.H_ms + 1 / b.H_em) == pytest.approx(b.H_op, rel=1e-12)


def test_free_float_decay_matches_analytic_two_node():
    """Isıtma yok: kapalı Euler (ince adım) çözümü 2×2 sistemin özdeğer çözümüyle örtüşmeli."""
    b = bd.Building(q_int=0.0)
    n = 72
    To = np.zeros(n); I = np.zeros(n)
    Ti, Tm, Q, un = bd.simulate(b, To, I, -100.0, Ti0=20.0, Tm0=20.0, sub=120)
    Ha, Hms, Hem = b.H_w + b.H_ve, b.H_ms, b.H_em
    A = np.array([[-(Ha + Hms) / b.C_air, Hms / b.C_air], [Hms / b.C_m, -(Hms + Hem) / b.C_m]])
    from scipy.linalg import expm
    x = expm(A * 72 * 3600) @ np.array([20.0, 20.0])
    assert Ti[-1] == pytest.approx(x[0], rel=5e-3)
    assert Tm[-1] == pytest.approx(x[1], rel=5e-3)


def test_energy_balance_over_year():
    """Verilen ısı + kazançlar = kayıplar + depolanan enerji değişimi."""
    b = bd.Building()
    To, I = bd.synthetic_weather()
    To, I = To[:24 * 60], I[:24 * 60]
    Ti, Tm, Q, un = bd.simulate(b, To, I, 20.0, Ti0=20.0, Tm0=19.0, sub=1)
    gains = b.q_int * b.A_floor + b.g_win * b.A_win * I
    loss = (b.H_w + b.H_ve) * (Ti - To) + b.H_em * (Tm - To)
    dU = b.C_air * (Ti[-1] - 20.0) + b.C_m * (Tm[-1] - 19.0)
    assert np.sum(Q + gains - loss) * 3600 == pytest.approx(dU, rel=1e-6, abs=1e3)


def test_cop_and_capacity():
    hp = bd.HeatPump(8000.0)
    assert hp.capacity(7.0) == pytest.approx(8000.0)
    assert hp.capacity(-25.0) == 0.0
    assert hp.cop(7.0, 35.0) > hp.cop(-7.0, 35.0) > hp.cop(-7.0, 55.0) > 1
    Th, Tc = 35 + 273.15 + 4, 7 + 273.15 - 4
    assert hp.cop(7.0, 35.0) == pytest.approx(0.45 * Th / (Th - Tc))


def test_degree_hours():
    assert bd.heating_degree_hours(np.array([10.0, 20.0, 25.0]), 18.0) == 8.0
