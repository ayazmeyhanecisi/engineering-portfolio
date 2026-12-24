import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import heatsink as hs  # noqa: E402


def test_fin_efficiency_matches_ode():
    for h in (10, 40, 120):
        for t in (0.5e-3, 1.5e-3):
            assert hs.fin_efficiency(h, 200, t, 0.03) == pytest.approx(hs.fin_ode_efficiency(h, 200, t, 0.03), rel=5e-3)


def test_fully_developed_friction_limits():
    assert hs.fRe_rect(1e-6) == pytest.approx(24, rel=1e-4)        # paralel plaka
    assert hs.fRe_rect(1.0) == pytest.approx(14.23, rel=2e-3)      # kare kanal


def test_operating_point_on_both_curves():
    s, fan = hs.Sink(), hs.Fan()
    q, dp = hs.operating_point(s, fan)
    assert hs.pressure_drop(s, q) == pytest.approx(dp, rel=1e-8)
    assert fan.dp(q) == pytest.approx(dp, rel=1e-8)
    assert 0 < q < fan.q_max


def test_teertstra_limits():
    """Düşük Re: tam gelişmiş paralel plaka (Nu_b → Re*·Pr/2); yüksek Re: düz levha sınır tabakası."""
    s = hs.Sink(N=10)
    lo = hs.h_teertstra(s, 1e-7); hi = hs.h_teertstra(s, 1.0)
    Pr = hs.AIR["Pr"]
    Res = lambda r: r[2] * s.b / s.L
    assert lo[0] * s.b / hs.AIR["k"] == pytest.approx(Res(lo) * Pr / 2, rel=1e-3)
    flat = 0.664 * np.sqrt(Res(hi)) * Pr ** (1 / 3) * np.sqrt(1 + 3.65 / np.sqrt(Res(hi)))
    assert hi[0] * s.b / hs.AIR["k"] == pytest.approx(flat, rel=1e-3)


def test_cross_section_fv_matches_1d_model():
    s = hs.Sink(N=12, t=1.2e-3, W=0.03, H=0.02)
    h = 40.0
    eta = hs.fin_efficiency(h, s.k, s.t, s.H)
    R1d = s.tb / (s.k * s.W) + 1 / (h * (s.W - s.N * s.t + eta * s.N * (2 * s.H + s.t)))
    R2d = hs.fv_cross_section(s, h, dx=s.t / 4)
    assert R2d == pytest.approx(R1d, rel=0.03)
