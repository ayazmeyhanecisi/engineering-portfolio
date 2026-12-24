import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import qcar  # noqa: E402

CAR = qcar.Car()


def test_low_frequency_body_follows_road():
    H = qcar.freq_response(CAR, np.array([1e-4]))
    assert abs(H["Zs"][0]) == pytest.approx(1, abs=1e-6)
    assert abs(H["travel"][0]) < 1e-6


def test_natural_frequencies_match_decoupled_estimates():
    f1, f2 = qcar.natural_frequencies(CAR)
    k_eq = CAR.ks * CAR.kt / (CAR.ks + CAR.kt)
    assert f1 == pytest.approx(np.sqrt(k_eq / CAR.ms) / (2 * np.pi), rel=0.03)
    assert f2 == pytest.approx(np.sqrt((CAR.ks + CAR.kt) / CAR.mu) / (2 * np.pi), rel=0.05)


def test_psd_unit_conversion_variance():
    """∫ S(ω) dω, aynı bant için ∫ G_d(n) dn ile eşit olmalı."""
    v = 20.0
    n = np.linspace(0.05, 2.0, 200001); Gn = 64e-6 * (n / 0.1) ** -2
    w = 2 * np.pi * v * n
    assert np.trapezoid(qcar.road_psd_w("B", v, w), w) == pytest.approx(np.trapezoid(Gn, n), rel=1e-9)


def test_time_domain_matches_frequency_domain_rms():
    v = 20.0
    t, zr = qcar.road_profile("B", v, T=200.0, fs=400.0, seed=3)
    y = qcar.simulate(CAR, t, zr)
    cut = t > 10
    rf = qcar.rms_frequency(CAR, "B", v)
    for k in ("acc", "travel", "tire"):
        assert np.sqrt(np.mean(y[k][cut] ** 2)) == pytest.approx(rf[k], rel=0.08), k
