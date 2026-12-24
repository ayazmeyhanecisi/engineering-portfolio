import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_bvp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import shx  # noqa: E402


def test_counterflow_eps_matches_ode():
    """Ters akış: dTh/dx = −(UA/Ch)(Th−Tc), dTc/dx = −(UA/Cc)(Th−Tc) (Tc x=1'de girer)."""
    NTU, Cr = 2.3, 0.6
    Ch, Cc = 1.0, 1 / Cr            # Ch = Cmin
    UA = NTU * Ch
    f = lambda x, y: np.vstack([-UA / Ch * (y[0] - y[1]), -UA / Cc * (y[0] - y[1])])
    bc = lambda ya, yb: np.array([ya[0] - 1.0, yb[1] - 0.0])
    x = np.linspace(0, 1, 50)
    sol = solve_bvp(f, bc, x, np.vstack([np.linspace(1, .3, 50), np.linspace(.5, 0, 50)]), tol=1e-10)
    eps_num = (1.0 - sol.sol(1)[0]) / 1.0
    assert shx.eps_counterflow(NTU, Cr) == pytest.approx(eps_num, rel=1e-6)


def test_shell_tube_eps_consistent_with_lmtd_F():
    """ε-NTU (1-2) ile Bowman F-LMTD yöntemi aynı ısıl yükü vermeli."""
    Th_in, Tc_in, Ch, Cc, UA = 120.0, 25.0, 12350.0, 49400.0, 20000.0
    eps = shx.eps_shell_tube(UA / Ch, Ch / Cc)
    Q = eps * Ch * (Th_in - Tc_in)
    Th_out, Tc_out = Th_in - Q / Ch, Tc_in + Q / Cc
    dT1, dT2 = Th_in - Tc_out, Th_out - Tc_in
    lmtd = (dT1 - dT2) / np.log(dT1 / dT2)
    F = shx.lmtd_F_1_2(Th_in, Th_out, Tc_in, Tc_out)
    assert UA * F * lmtd == pytest.approx(Q, rel=1e-9)


def test_eps_limits():
    assert shx.eps_shell_tube(50, 0.0) == pytest.approx(1, abs=1e-9)
    assert shx.eps_counterflow(1e-6, 0.5) == pytest.approx(1e-6, rel=1e-4)
    assert shx.eps_counterflow(1.0, 1.0) == pytest.approx(0.5)


def test_duty_energy_balance():
    d = shx.Duty()
    assert d.m_c * shx.WATER["cp"] * (d.Tc_out_max - d.Tc_in) == pytest.approx(d.Q)


def test_more_tubes_more_heat():
    d = shx.Duty()
    q = [shx.design(d, 0.01905, 4.88, 2, 0.5, n)["Q"] for n in (100, 200, 400)]
    assert q[0] < q[1] < q[2]
