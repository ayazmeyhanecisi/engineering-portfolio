import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import joints as j  # noqa: E402


def test_stress_areas_iso898():
    """ISO 898-1 gerilme kesitleri: M8 36,6 · M10 58,0 · M12 84,3 · M16 157 · M20 245 mm²."""
    for d, As in ((8, 36.6), (10, 58.0), (12, 84.3), (16, 157.0), (20, 245.0)):
        assert j.thread(d)["As"] == pytest.approx(As, rel=0.004)


def test_assembly_preload_reaches_nu_rp():
    """F_Mzul'da bileşik (von Mises) gerilme ν·Rp0,2 olmalı. Bağımsız yol: diş sürtünme açısıyla kesin M_G = F·d2/2·tan(φ + ρ'),
    σ = F/A0, τ = M_G/W_t; VDI 2230 montaj sınırında kısmen plastik burulma direnç momenti W_t = π d0³/12 kullanır (formüldeki 3/2 katsayısı)."""
    for d in (8, 12, 16):
        for g in ("8.8", "12.9"):
            c = j.BoltCase(d=d, grade=g, mu_G=0.14)
            F = j.assembly_preload(c); t = j.thread(d)
            d0 = (t["d2"] + t["d3"]) / 2
            sigma = F / (math.pi / 4 * d0**2)
            lead_angle = math.atan(t["P"] / (math.pi * t["d2"]))
            rho = math.atan(c.mu_G / math.cos(math.radians(30)))
            M_G = F * t["d2"] / 2 * math.tan(lead_angle + rho)
            tau = M_G / (math.pi * d0**3 / 12)
            # VDI doğrusallaştırması tan(φ+ρ') ≈ P/(π d2) + 1,155 μ: %2 içinde
            assert math.sqrt(sigma**2 + 3 * tau**2) == pytest.approx(c.nu * j.rp02(g, d)[0], rel=0.02)


def test_plate_compliance_bounds():
    """Koni esnekliği, d_W çaplı halka silindirinkinden küçük, D_A,Gr çaplı silindirinkinden büyük olmalı."""
    c = j.BoltCase(d=12, l_K=40, D_A=60)
    dP, tphi, DAgr = j.plate_compliance(c)
    dh, dW = j.D_H[12], j.D_W[12]
    cyl = lambda D: c.l_K / (c.E_P * math.pi / 4 * (D**2 - dh**2))
    assert cyl(DAgr) < dP < cyl(dW)


def test_joint_diagram_consistency():
    c = j.BoltCase()
    r = j.analyse_bolt(c)
    assert r["F_Smax"] == pytest.approx(r["F_Mzul"] + r["Phi"] * c.F_A_max)
    assert 0 < r["Phi"] < r["Phi_K"] < 1


def test_weld_polar_moment_numerical():
    g = j.WeldGroup(h=150, b=100)
    A_u, J_u = j.weld_unit_props(g)
    y = np.linspace(-g.h / 2, g.h / 2, 200001)
    J_num = 2 * np.trapezoid((g.b / 2) ** 2 + y**2, y)
    assert J_u == pytest.approx(J_num, rel=1e-8) and A_u == 2 * g.h


def test_weld_corner_is_maximum():
    g = j.WeldGroup()
    A_u, J_u = j.weld_unit_props(g); P = 10_000.0
    best = 0.0
    for x in (-g.b / 2, g.b / 2):
        for y in np.linspace(-g.h / 2, g.h / 2, 301):
            tx = -P * g.e * y / J_u; ty = P / A_u + P * g.e * x / J_u
            best = max(best, math.hypot(tx, ty))
    assert j.weld_stress_per_unit(g, P) == pytest.approx(best, rel=1e-9)
