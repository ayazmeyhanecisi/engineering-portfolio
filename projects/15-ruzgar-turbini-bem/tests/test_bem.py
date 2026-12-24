import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.special import gamma

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import bem  # noqa: E402


def no_drag(al):
    return 0.30 + 2 * np.pi * 0.95 * np.asarray(al), 0.0 * np.asarray(al)


def test_glauert_ideal_tends_to_betz():
    assert bem.glauert_ideal_cp(200.0) == pytest.approx(16 / 27, rel=2e-3)
    assert bem.glauert_ideal_cp(1.0) < bem.glauert_ideal_cp(5.0) < 16 / 27


def test_bem_schmitz_blade_reaches_glauert_limit():
    """Sürüklemesiz polar + kayıpsız (uç kaybı yok) + çok ince eleman: Schmitz kanadı Glauert ideal Cp'sine yaklaşmalı."""
    lam = 7.0
    cl_d = 0.30 + 2 * np.pi * 0.95 * np.radians(6)
    bl, edges = bem.schmitz_blade(1.0, 1e-3, 3, lam, cl_d, np.radians(6), n=200)
    res = bem.rotor(bl, 8.0, lam * 8.0 / 1.0, edges=edges, tip=False, polar_fn=no_drag)
    assert res["Cp"] == pytest.approx(bem.glauert_ideal_cp(lam, 1e-3), rel=0.01)


def test_element_momentum_consistency():
    """Kayıpsız, düşük indüksiyonlu bir elemanda kanat kuvveti = momentum: dT = 4πr ρV²a(1−a)."""
    r, c, B, R = 0.8, 0.08, 3, 1.5
    e = bem.solve_element(r, c, np.radians(8), 0.0, B, R, 1e-3, 8.0, 40.0, tip=False)
    assert e["a"] < 0.4
    assert e["dT"] == pytest.approx(4 * np.pi * r * bem.RHO * 8.0**2 * e["a"] * (1 - e["a"]), rel=1e-6)


def test_weibull_normalised_and_mean():
    v = np.linspace(0, 40, 40001); k, c = 2.0, 6.2
    p = bem.weibull_pdf(v, k, c)
    assert np.trapezoid(p, v) == pytest.approx(1, rel=1e-6)
    assert np.trapezoid(v * p, v) == pytest.approx(c * gamma(1 + 1 / k), rel=1e-6)


def test_polar_design_point():
    al, cl, cd, ld = bem.design_alpha()
    assert 0 < np.degrees(al) < 12 and ld > 40
