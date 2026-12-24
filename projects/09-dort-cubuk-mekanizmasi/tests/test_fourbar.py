import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import fourbar as fb  # noqa: E402

LINKS = (1.0, 3.0, 2.5, 3.2)   # Grashof krank-sarkaç


def test_closed_form_matches_newton_raphson():
    a, b, c, d = LINKS
    th2 = np.linspace(0, 2 * np.pi, 37)
    th4 = fb.theta4(a, b, c, d, th2, branch=+1)
    th3 = fb.theta3(a, b, c, d, th2, th4)
    for t2, t3, t4 in zip(th2, th3, th4):
        n3, n4 = fb.newton_loop(a, b, c, d, t2, (t3 + 0.05, t4 - 0.05))
        assert np.angle(np.exp(1j * (n4 - t4))) == pytest.approx(0, abs=1e-9)
        assert np.angle(np.exp(1j * (n3 - t3))) == pytest.approx(0, abs=1e-9)


def test_loop_closure_residual():
    a, b, c, d = LINKS
    th2 = np.linspace(0, 2 * np.pi, 361)
    th4 = fb.theta4(a, b, c, d, th2); th3 = fb.theta3(a, b, c, d, th2, th4)
    res = a * np.exp(1j * th2) + b * np.exp(1j * th3) - c * np.exp(1j * th4) - d
    assert np.abs(res).max() < 1e-12


def test_velocity_matches_finite_difference():
    a, b, c, d = LINKS
    th2 = np.linspace(0, 2 * np.pi, 20001)
    th4 = np.unwrap(fb.theta4(a, b, c, d, th2)); th3 = np.unwrap(fb.theta3(a, b, c, d, th2, th4))
    w3, w4 = fb.velocities(a, b, c, th2, th3, th4, 1.0)
    assert np.allclose(np.gradient(th4, th2)[5:-5], w4[5:-5], atol=1e-5)
    assert np.allclose(np.gradient(th3, th2)[5:-5], w3[5:-5], atol=1e-5)


def test_freudenstein_synthesis_hits_precision_points():
    th2 = np.radians([40.0, 70.0, 100.0]); th4 = np.radians([60.0, 85.0, 115.0])
    K = fb.synth_3pt(th2, th4)
    a, b, c, d = fb.links_from_K(K)
    assert np.allclose(fb.K_from_links(a, b, c, d), K)
    lhs = K[0] * np.cos(th4) - K[1] * np.cos(th2) + K[2]
    assert np.allclose(lhs, np.cos(th2 - th4))


def test_grashof_classification():
    assert fb.grashof(*LINKS)["grashof"]
    assert not fb.grashof(2.0, 3.0, 3.0, 7.5)["grashof"]
