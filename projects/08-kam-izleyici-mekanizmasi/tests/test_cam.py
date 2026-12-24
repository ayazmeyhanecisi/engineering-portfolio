import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cam  # noqa: E402


@pytest.mark.parametrize("name", cam.LAWS)
def test_law_boundary_conditions_and_derivatives(name):
    x = np.linspace(0, 1, 20001)
    y, d1, d2, d3 = cam.law(name, x)
    assert y[0] == pytest.approx(0, abs=1e-12) and y[-1] == pytest.approx(1, abs=1e-12)
    assert d1[0] == pytest.approx(0, abs=1e-9) and d1[-1] == pytest.approx(0, abs=1e-9)
    dx = x[1] - x[0]
    assert np.allclose(np.gradient(y, dx)[5:-5], d1[5:-5], atol=1e-4 * max(1, abs(d1).max()))
    assert np.allclose(np.gradient(d1, dx)[5:-5], d2[5:-5], atol=1e-3 * max(1, abs(d2).max()))
    assert np.allclose(np.gradient(d2, dx)[5:-5], d3[5:-5], atol=1e-3 * max(1, abs(d3).max()))


def test_cycloidal_and_polynomial_have_zero_end_acceleration():
    for name in ("sikloidal", "polinom_4567"):
        _, _, d2, _ = cam.law(name, np.array([0.0, 1.0]))
        assert np.allclose(d2, 0, atol=1e-9)
    _, _, d2, _ = cam.law("basit_harmonik", np.array([0.0]))
    assert abs(d2[0]) > 1           # basit harmonikte uçta ivme sıçraması var


def test_pressure_angle_formula_matches_geometry():
    """Analitik basınç açısı ↔ asal eğrinin normaliyle izleyici ekseni arasındaki açı (bağımsız, geometrik)."""
    prog = cam.Program()
    Rb, Rr, e = 40.0, 8.0, 6.0
    th, s, v, a, j = cam.motion(prog, "sikloidal", n=7201)
    x, y = cam.pitch_curve(Rb, Rr, e, th, s)
    dth = th[1] - th[0]
    tx = (np.roll(x, -1) - np.roll(x, 1)) / (2 * dth); ty = (np.roll(y, -1) - np.roll(y, 1)) / (2 * dth)
    # teğeti izleyici çerçevesine geri döndür (+θ)
    c, sn = np.cos(th), np.sin(th)
    tfx = c * tx - sn * ty; tfy = sn * tx + c * ty
    # kam döndükçe makara merkezi izleyici çerçevesinde sabit x'te: kamın yüzeyi teğeti; normal = (−tfy, tfx)
    phi_geom = np.arctan2(-tfy, tfx)          # normal ile izleyici ekseni (y) arasındaki açı
    phi_an = cam.pressure_angle(Rb, Rr, e, s, v)
    sel = slice(10, -10)
    assert np.max(np.abs(np.abs(phi_geom[sel]) - np.abs(phi_an[sel]))) < 2e-3


def test_pitch_curve_radius_at_dwell():
    prog = cam.Program(); Rb, Rr, e = 40.0, 8.0, 0.0
    th, s, v, a, j = cam.motion(prog, "sikloidal")
    x, y = cam.pitch_curve(Rb, Rr, e, th, s)
    r = np.hypot(x, y)
    assert r.min() == pytest.approx(Rb + Rr, abs=1e-9)
    assert r.max() == pytest.approx(Rb + Rr + prog.h, abs=1e-9)
