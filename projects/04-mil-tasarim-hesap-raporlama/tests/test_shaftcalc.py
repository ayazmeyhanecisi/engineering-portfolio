"""Her formül bağımsız el hesabıyla (math, ayrı yazılmış) karşılaştırılır."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import shaftcalc as sc  # noqa: E402

MAT = sc.Material("test", Sut=690, Sy=580, surface="machined")


def single(P=1000.0, a=100.0, L=300.0, T=0.0, d=30.0, Kt=1.0):
    return sc.ShaftInput("t", L, [sc.Load(a, Fy=P)], T, [sc.Section(a, d, Kt, 1.0, 1.0, "s")], MAT)


def test_reactions_equilibrium_and_moment_formula():
    P, a, L = 1000.0, 100.0, 300.0
    inp = single(P, a, L)
    R = sc.reactions(inp)
    assert R["Fy"][0] + R["Fy"][1] + P == pytest.approx(0)
    _, _, M = sc.moment(inp, a)
    assert abs(M[0]) == pytest.approx(P * a * (L - a) / L)       # basit kiriş tekil yük
    _, _, M0 = sc.moment(inp, [0.0, L])
    assert np.allclose(M0, 0, atol=1e-9)


def test_moment_matches_numerical_integration_of_shear():
    inp = sc.ShaftInput("t", 400, [sc.Load(80, 500, -300), sc.Load(250, -1200, 700), sc.Load(330, 400, 100)], 0, [], MAT)
    x = np.linspace(0, 400, 40001)
    R = sc.reactions(inp)
    V = R["Fy"][0] + sum(l.Fy * (x > l.x) for l in inp.loads)
    M_num = np.concatenate([[0], np.cumsum(0.5 * (V[1:] + V[:-1]) * np.diff(x))])
    My, _, _ = sc.moment(inp, x)
    # yamuk integrasyonu kesme kuvvetindeki sıçramalarda Δx·ΔV/2 kadar hata yapar → bağıl 1e-4 tolerans
    assert np.max(np.abs(My - M_num)) < 1e-4 * np.max(np.abs(My))


def test_marin_factors_hand_values():
    assert sc.ka(690, "machined") == pytest.approx(4.51 * 690 ** -0.265)
    assert sc.ka(690, "machined") == pytest.approx(0.798, abs=1e-3)
    assert sc.kb(30) == pytest.approx(1.24 * 30 ** -0.107)
    assert sc.kb(80) == pytest.approx(1.51 * 80 ** -0.157)
    assert sc.ke(0.99) == pytest.approx(0.814, abs=1e-3)
    assert sc.kd(20) == pytest.approx(1.0, abs=0.01)
    assert sc.Se_prime(690) == 345 and sc.Se_prime(1600) == 700


def test_goodman_safety_factor_hand_calc():
    P, a, L, T, d = 3000.0, 100.0, 300.0, 200000.0, 32.0
    inp = sc.ShaftInput("t", L, [sc.Load(a, Fy=P)], T, [sc.Section(a, d, 1.0, 1.0, 1.0, "s")], MAT, temp_C=20, reliability=0.5)
    r = sc.section_check(inp, inp.sections[0])
    M = P * a * (L - a) / L
    Se = (4.51 * 690 ** -0.265) * (1.24 * d ** -0.107) * sc.kd(20) * 1.0 * 345
    sa = 32 * M / (math.pi * d**3); tm = 16 * T / (math.pi * d**3)
    n = 1 / (sa / Se + math.sqrt(3) * tm / 690)
    assert r["n_goodman"] == pytest.approx(n, rel=1e-12)


def test_required_diameter_gives_target_safety():
    inp = single(P=4000, T=150000, d=30, Kt=1.8)
    r = sc.section_check(inp, inp.sections[0])
    inp2 = single(P=4000, T=150000, d=r["d_req_DE_Goodman"], Kt=1.8)
    # kb çapa bağlı: gerekli çap ilk tahmindeki Se ile hesaplandı → küçük fark beklenir
    n2 = sc.section_check(inp2, inp2.sections[0])["n_goodman"]
    assert n2 == pytest.approx(2.0, rel=0.03)


def test_neuber_sensitivity_range():
    q = sc.neuber_q(690, 1.0)
    assert 0.7 < q < 0.95
    assert sc.neuber_q(690, 3.0) > q                 # büyük yarıçap → daha hassas
    assert sc.neuber_q(690, 1.0, torsion=True) > q   # burulmada q daha büyük


def test_bearing_life_formula():
    inp = single(P=2000, a=150, L=300)
    inp.bearing_C10_kN = 20.0; inp.rpm = 1000
    b = sc.bearing_life(inp)
    L10 = (20000 / 1000) ** 3 * 1e6 / 60000
    assert b["A"]["L10_h"] == pytest.approx(L10)
