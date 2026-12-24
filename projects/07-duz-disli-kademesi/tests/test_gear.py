import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import gear as g  # noqa: E402


def test_agma_contact_equals_hertz_cylinders_when_factors_are_one():
    """AGMA temas denklemi (K'ler = 1) ↔ evolventin hatve noktasındaki eğrilik yarıçaplarıyla Hertz silindir çözümü."""
    duty = g.Duty(Ko=1.0)
    st = g.Material("s", 250)
    m, z1, z2, F = 3.0, 20, 80, 30.0
    r = g.analyse(m, z1, z2, F, duty, st, st)
    sc_unit = r["sigma_c"] / math.sqrt(r["Kv"] * r["Km"])
    phi = math.radians(20)
    p = g.hertz_cylinders(r["Wt"] / math.cos(phi), F, m * z1 / 2 * math.sin(phi), m * z2 / 2 * math.sin(phi), st.E, st.E, st.nu, st.nu)
    assert sc_unit == pytest.approx(p, rel=1e-12)


def test_lewis_bending_hand_calc():
    duty = g.Duty(Ko=1.0)
    st = g.Material("s", 250)
    r = g.analyse(2.0, 24, 96, 20.0, duty, st, st)
    V = math.pi * 48 / 1000 * 1450 / 60; Wt = 5000 / V
    assert r["sigma_b1"] / (r["Kv"] * r["Km"]) == pytest.approx(Wt / (20 * 2.0 * 0.337), rel=1e-12)


def test_kv_and_cp_reference_values():
    # Cp, çelik-çelik ≈ 191 √MPa (Shigley Tablo 14-8: 2300 √psi ≈ 191 √MPa)
    st = g.Material("s", 250)
    assert g.Cp(st, st) == pytest.approx(191, abs=1.0)
    assert g.Kv(0.0, 7) == pytest.approx(1.0)
    assert g.Kv(10.0, 7) > g.Kv(5.0, 7) > 1.0


def test_lewis_table_interpolation():
    assert g.lewis_Y(20) == pytest.approx(0.322)
    assert 0.322 < g.lewis_Y(21.5) < 0.331


def test_safety_scales_with_face_width():
    duty = g.Duty(); st = g.Material("s", 250)
    a = g.analyse(2.5, 20, 80, 20, duty, st, st); b = g.analyse(2.5, 20, 80, 30, duty, st, st)
    assert b["SF"] > a["SF"] and b["SH"] > a["SH"]


def test_involute_profile_is_closed_polygon_with_expected_radii():
    import gear_cad as gc
    import numpy as np
    pts = np.array(gc.involute_profile(2.0, 20))
    r = np.hypot(pts[:, 0], pts[:, 1])
    assert r.max() == pytest.approx(2.0 * 20 / 2 + 2.0, rel=1e-9)        # baş dairesi
    assert r.min() == pytest.approx(2.0 * 20 / 2 - 1.25 * 2.0, rel=1e-9)  # kök dairesi
