import dataclasses
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import cumulative_trapezoid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from beam_model import section, evaluate, profile, masses  # noqa: E402
from params import MATERIALS, GEOM, LOADS  # noqa: E402

AL = MATERIALS["al6061"]
F = LOADS.n * LOADS.T_max
LB, A = GEOM.L - GEOM.D_pad / 2, GEOM.D_pad / 2


def test_rectangle_section():
    s = section(20, 5, 3, 0)
    assert s.A == pytest.approx(100)
    assert s.ybar == pytest.approx(2.5)
    assert s.Iy == pytest.approx(20 * 5**3 / 12)
    assert s.Iz == pytest.approx(5 * 20**3 / 12)


def test_T_section_hand_calc():
    # El hesabı: w=20, t=2, b=3, h=10 → ybar = 250/70, Iy = 880.476 mm⁴
    s = section(20, 2, 3, 10)
    assert s.ybar == pytest.approx(250 / 70)
    assert s.Iy == pytest.approx(880.476, rel=1e-5)


def test_constant_section_matches_closed_form():
    """Kanatsız, tabla=flanş kalınlığı → sabit kesit: δ ve θ kapalı formla aynı olmalı."""
    x = (20, 5, 5, 0, 5)
    r = evaluate(x, AL)
    EI = AL.E * 20 * 5**3 / 12
    theta = F * LB**2 / (2 * EI) + F * A * LB / EI
    delta = F * LB**3 / (3 * EI) + F * A * LB**2 / (2 * EI) + theta * A
    assert r["tilt_deg"] == pytest.approx(math.degrees(theta), rel=1e-6)
    assert r["delta_motor_mm"] == pytest.approx(delta, rel=1e-6)


def test_variable_section_matches_independent_integration():
    """Değişken kesit: Simpson sonucu, ince ızgarada yamuk kuralıyla çift integralle karşılaştırılır."""
    x = (16.9, 1.6, 3.2, 19.2, 4.6)
    r = evaluate(x, AL)
    xs = np.linspace(0, LB, 40001)
    tf, hr = profile(xs, x[1], x[3], x[4])
    EI = AL.E * section(x[0], tf, x[2], hr).Iy
    th = cumulative_trapezoid(F * (GEOM.L - xs) / EI, xs, initial=0)
    v = cumulative_trapezoid(th, xs, initial=0)
    assert r["tilt_deg"] == pytest.approx(math.degrees(th[-1]), rel=1e-4)
    assert r["delta_motor_mm"] == pytest.approx(v[-1] + th[-1] * A, rel=1e-4)


def test_profile_continuity():
    t, h, tp = 1.6, 19.2, 4.6
    tf, hr = profile(np.array([0.0, LB, GEOM.L]), t, h, tp)
    assert tf[0] == pytest.approx(t) and tf[1] == pytest.approx(tp) and tf[2] == pytest.approx(tp)
    assert hr[0] == pytest.approx(h)
    assert hr[2] == pytest.approx(0.0)


def test_root_stress_without_torque():
    x = (20, 5, 5, 0, 5)
    r = evaluate(x, AL, loads=dataclasses.replace(LOADS, Q_max=0.0))
    assert r["sigma_max_MPa"] == pytest.approx(F * GEOM.L * 2.5 / (20 * 5**3 / 12))


def test_calibration_terms_add_linearly():
    x = (16.9, 1.6, 3.2, 19.2, 4.6)
    r0 = evaluate(x, AL)
    r1 = evaluate(x, AL, cal={"c_d": 1000.0, "c_t": 50.0, "Kt": 1.3})
    assert r1["delta_motor_mm"] - r0["delta_motor_mm"] == pytest.approx(1000 * F / (AL.E * 4.6**3))
    assert r1["sigma_max_MPa"] == pytest.approx(1.3 * r0["sigma_max_MPa"])


def test_mass_matches_cad_volume():
    cad_model = pytest.importorskip("cad_model")
    x = (16.9, 1.6, 3.2, 19.2, 4.6)
    body, _ = cad_model.build(*x)
    m_cad = body.val().Volume() * AL.rho
    assert masses(x, AL)["total"] == pytest.approx(m_cad, rel=0.01)
