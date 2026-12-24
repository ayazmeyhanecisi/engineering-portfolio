import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import truss as ts  # noqa: E402


@pytest.mark.parametrize("make", [ts.pratt_bridge, ts.howe_bridge, ts.warren_bridge])
def test_statics_and_energy(make):
    t = make()
    A = np.full(len(t.elems), 2e-3)
    u, N, K = t.solve(A)
    R = K @ u - t.F                                      # mesnet tepkileri
    assert R[1] + R[2 * 6 + 1] == pytest.approx(5 * 60e3, rel=1e-9)
    assert np.allclose(R[t.free], 0, atol=1e-6)
    W_ext = 0.5 * t.F @ u
    U_int = np.sum(N**2 * t.L / (2 * t.E * A))
    assert W_ext == pytest.approx(U_int, rel=1e-9)


def test_pratt_method_of_sections():
    P, h = 60e3, 3.0
    t = ts.pratt_bridge(P=P, height=h)
    _, N, _ = t.solve(np.full(len(t.elems), 2e-3))
    # alt başlık 2–3: T(2) etrafında moment → N = M(x=8)/h
    e = [i for i, (a, b) in enumerate(t.elems) if {a, b} == {2, 3}][0]
    assert N[e] == pytest.approx((2.5 * P * 8 - P * 4) / h, rel=1e-9)
    # üst başlık T(2)–T(3): alt düğüm 3 etrafında moment → N = −M(x=12)/h (basma)
    T = lambda i: 7 + i - 1
    e2 = [i for i, (a, b) in enumerate(t.elems) if {a, b} == {T(2), T(3)}][0]
    assert N[e2] == pytest.approx(-(2.5 * P * 12 - P * (8 + 4)) / h, rel=1e-9)


def test_single_bar_displacement():
    t = ts.Truss(np.array([[0.0, 0.0], [2.0, 0.0]]), np.array([[0, 1]]), fixed=[(0, 0), (0, 1), (1, 1)], loads={1: (1000.0, 0.0)})
    u, N, _ = t.solve(np.array([1e-4]))
    assert u[2] == pytest.approx(1000 * 2 / (210e9 * 1e-4)) and N[0] == pytest.approx(1000)


def test_tube_section_properties():
    t = ts.pratt_bridge()
    D = 0.1; th = D / 20
    assert t.area(D) == pytest.approx(np.pi * (D - th) * th, rel=1e-12)
