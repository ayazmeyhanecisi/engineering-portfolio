import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import vessel as vs  # noqa: E402


def test_lame_equilibrium_and_boundaries():
    P, Ri, Ro = 10.0, 100.0, 150.0
    r = np.linspace(Ri, Ro, 2001)
    sr, st, sz = vs.lame(P, Ri, Ro, r)
    assert sr[0] == pytest.approx(-P) and sr[-1] == pytest.approx(0, abs=1e-12)
    # radyal denge: dσr/dr + (σr − σθ)/r = 0
    res = np.gradient(sr, r) + (sr - st) / r
    assert np.max(np.abs(res[5:-5])) < 1e-6
    # kapalı uç: eksenel kuvvet dengesi
    assert sz[0] * np.pi * (Ro**2 - Ri**2) == pytest.approx(P * np.pi * Ri**2)


def test_thin_wall_limit():
    P, Ri = 1.0, 1000.0
    for t in (1.0, 2.0):
        _, st, _ = vs.lame(P, Ri, Ri + t, np.array([Ri + t / 2]))
        assert st[0] == pytest.approx(vs.thin_hoop(P, Ri, t), rel=2e-3)


def test_asme_formulas_hand_values():
    assert vs.t_cyl(2.0, 500.0, 138.0) == pytest.approx(2 * 500 / (138 - 1.2))
    assert vs.t_hemi(2.0, 500.0, 138.0) == pytest.approx(1000 / 275.6)
    assert vs.t_ellip21(2.0, 1000.0, 138.0) == pytest.approx(2000 / 275.6)
    assert vs.t_toris(2.0, 1000.0, 138.0) == pytest.approx(0.885 * 2000 / 137.8)


def test_fem_thick_cylinder_matches_lame():
    from skfem import MeshTri
    P, Ri, Ro, H = 10.0, 100.0, 150.0, 20.0
    m = MeshTri.init_tensor(np.linspace(Ri, Ro, 21), np.linspace(0, H, 9))
    inner = m.facets_satisfying(lambda x: np.isclose(x[0], Ri))
    bottom = m.facets_satisfying(lambda x: np.isclose(x[1], 0))
    top = m.facets_satisfying(lambda x: np.isclose(x[1], H))
    _, _, sz_ex = vs.lame(P, Ri, Ro, np.array([Ri]))
    basis, u, lm = vs.solve_axisym(m, 200e3, 0.3, inner, P, fix_z_facets=bottom, traction_z=(top, sz_ex[0]))
    s = vs.stresses_at(basis, u, lm)
    sr, st, sz = vs.lame(P, Ri, Ro, s["r"])
    assert np.max(np.abs(s["st"] - st)) / st.max() < 5e-3
    assert np.max(np.abs(s["sr"] - sr)) / P < 1e-2
    assert np.max(np.abs(s["sz"] - sz)) / sz.max() < 5e-3
