import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import motor_pid as mp  # noqa: E402
import pdm  # noqa: E402


def test_open_loop_dc_gain():
    m = mp.Motor()
    # V sabitken kararlı hız: ω = K·V/(bR + K²)
    sim = mp.simulate((0.0, 0.0, 0.0), m)  # kontrolsüz → V=0, hız 0
    assert abs(sim["y"][-1]) < 1e-12
    import control as ct
    assert ct.dcgain(mp.plant_tf(m)) == pytest.approx(m.K / (m.b * m.R + m.K**2))


def test_nonlinear_sim_matches_linear_closed_loop_when_unsaturated():
    """Doyum yokken (küçük referans) ayrık RK4 simülasyonu ↔ python-control doğrusal kapalı çevrim."""
    import control as ct
    m = mp.Motor(V_max=1e6)
    g = (100.0, 200.0, 10.0)
    sim = mp.simulate(g, m, r=1.0, t_end=3.0, dt=1e-4, Tf=0.01)
    s = ct.tf("s")
    C_pi = g[0] + g[1] / s
    G = mp.plant_tf(m)
    # türev terimi yalnız ölçüm yolunda: y = G·C_pi/(1 + G·(C_pi + C_d))
    C_d = g[2] * s / (0.01 * s + 1)
    T = G * C_pi / (1 + G * (C_pi + C_d))
    _, y_lin = ct.forced_response(ct.minreal(T, verbose=False), sim["t"], np.ones_like(sim["t"]))
    assert np.max(np.abs(sim["y"] - y_lin)) < 5e-3


def test_integral_action_removes_ss_error():
    m = mp.Motor()
    met = mp.metrics(mp.simulate((100.0, 200.0, 10.0), m, t_end=6.0))
    assert met["ss_error_pct"] < 0.1


def test_saturation_respected():
    sim = mp.simulate((1000.0, 0.0, 0.0), mp.Motor())
    assert np.abs(sim["u"]).max() <= 12.0 + 1e-12


def test_failure_threshold_physics():
    m = mp.Motor()
    b = pdm.b_failure(m)
    V_ss = m.R * b * 1.0 / m.K + m.K * 1.0
    assert V_ss == pytest.approx(m.V_max)


def test_fleet_rul_consistency():
    df, _ = pdm.make_fleet(n_units=3, seed=1)
    for _, g in df.groupby("unit"):
        assert g["RUL"].iloc[-1] == 0
        assert (np.diff(g["RUL"]) == -1).all()
