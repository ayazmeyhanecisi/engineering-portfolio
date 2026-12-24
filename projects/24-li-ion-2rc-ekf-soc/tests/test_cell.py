import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cell as cl  # noqa: E402

C = cl.Cell()


def test_ocv_monotonic_and_range():
    s = np.linspace(0.01, 0.99, 500)
    v = C.ocv(s)
    assert np.all(np.diff(v) > 0)
    assert 3.0 < v[0] < 3.5 and 4.0 < v[-1] < 4.3


def test_docv_matches_finite_difference():
    s = np.linspace(0.05, 0.95, 19); h = 1e-6
    assert np.allclose(C.docv(s), (C.ocv(s + h) - C.ocv(s - h)) / (2 * h), rtol=1e-5)


def test_step_response_analytic():
    """Sabit akım darbesi: V(t) = OCV − R0 I − R1 I (1−e^{−t/τ1}) − R2 I (1−e^{−t/τ2}) (SoC değişimi OCV ile)."""
    I = 3.0; n = 300
    V, soc, *_ = cl.simulate(C, np.full(n, I), soc0=0.8)
    t = np.arange(n)
    Va = C.ocv(soc) - C.R0 * I - C.R1 * I * (1 - np.exp(-t / C.tau1)) - C.R2 * I * (1 - np.exp(-t / C.tau2))
    assert np.abs(V - Va).max() < 1e-12


def test_coulomb_exact_without_noise():
    i = cl.drive_cycle(3000, seed=2)
    _, soc, *_ = cl.simulate(C, i, soc0=0.9)
    assert np.abs(cl.coulomb(i, 1.0, 0.9, C.Q) - soc).max() < 1e-12


def test_hppc_identification_noiseless():
    i, segs = cl.hppc(C)
    V, *_ = cl.simulate(C, i)
    for p in cl.identify_hppc(C, V, i, segs):
        assert p["R0"] == pytest.approx(C.R0, rel=0.03)
        assert p["tau1"] == pytest.approx(C.tau1, rel=0.10)
        assert p["tau2"] == pytest.approx(C.tau2, rel=0.10)
        assert p["R1"] + p["R2"] == pytest.approx(C.R1 + C.R2, rel=0.08)


def test_ekf_converges_from_wrong_initial_soc():
    i = cl.drive_cycle(6000, seed=4)
    V, soc, *_ = cl.simulate(C, i, soc0=0.9)
    est, sd = cl.run_ekf(C, i, V + np.random.default_rng(0).normal(0, 5e-3, len(V)), soc0=0.5)
    assert abs(est[-1] - soc[-1]) < 0.02
    assert np.mean(np.abs(est[-1000:] - soc[-1000:])) < 3 * np.mean(sd[-1000:]) + 0.005
