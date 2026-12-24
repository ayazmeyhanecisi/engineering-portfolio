import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import hyd  # noqa: E402

C = hyd.Circuit()


def test_orifice_sign_and_continuity():
    k = 1e-5
    assert hyd.orifice(k, 10 * hyd.BAR) == pytest.approx(k * np.sqrt(2 * 10 * hyd.BAR / hyd.RHO))
    assert hyd.orifice(k, -10 * hyd.BAR) == pytest.approx(-hyd.orifice(k, 10 * hyd.BAR))
    e = 1e-6 * hyd.BAR
    assert hyd.orifice(k, 0.5 * hyd.BAR + e) == pytest.approx(hyd.orifice(k, 0.5 * hyd.BAR - e), rel=1e-5)


def test_sizing_minimal_bore_and_buckling():
    s = hyd.size_cylinder(50e3, 0.1, 160 * hyd.BAR, 0.5)
    i = hyd.STD_BORES.index(s["D"])
    assert 160 * hyd.BAR * np.pi * hyd.STD_BORES[i - 1] ** 2 / 4 * 0.92 < 50e3 <= 160 * hyd.BAR * s["A_A"] * 0.92
    assert s["buckle_sf"] >= 3.5


def test_hydraulic_natural_frequency():
    """Kapalı valf, sürtünmesiz: küçük salınımın frekansı ω_h = √(β(A_A²/V_A + A_B²/V_B)/m) ile uyumlu."""
    c = replace(C, Fc=0.0, b_visc=0.0, F_load=20e3)
    x0 = c.S / 2
    pB0 = 20 * hyd.BAR; pA0 = (c.F_load + pB0 * c.A_B) / c.A_A
    out = hyd.simulate(c, lambda t: 0.0, T=0.4, dt=2e-5, s0=[x0, 0.02, pA0, pB0, 50 * hyd.BAR], every=1)
    v = out["v"]; t = out["t"]
    zc = t[1:][(v[:-1] > 0) & (v[1:] <= 0)]
    f_sim = 1 / np.mean(np.diff(zc))
    assert f_sim == pytest.approx(c.omega_h(x0) / (2 * np.pi), rel=0.02)


def test_steady_extension_pressure_and_speed():
    c = replace(C, F_load=30e3)
    out = hyd.simulate(c, lambda t: 1.0, T=1.5)
    k = out["t"] > 1.0
    v = out["v"][k].mean(); pA = out["pA"][k].mean(); pB = out["pB"][k].mean()
    F_fr = c.Fc + c.b_visc * v
    assert pA * c.A_A - pB * c.A_B == pytest.approx(c.F_load + F_fr, rel=0.01)
    Q_in = c.Q_pump - out["Q_rv"][k].mean()
    assert v * c.A_A == pytest.approx(Q_in, rel=0.02)
