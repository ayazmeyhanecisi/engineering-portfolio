import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import battery_model as bm  # noqa: E402

CELL = bm.Cell()


def test_steady_radial_matches_analytic():
    r = bm.steady_radial_check(CELL, Q=2.0, h=60.0, Nr=20)
    assert r["max_err_K"] < 0.02


def test_lumped_limit_matches_exponential():
    r = bm.lumped_check(CELL, C_rate=2.0, h=60.0)
    assert r["max_err_K"] < 0.02


def test_energy_balance_closes():
    s = bm.simulate(bm.Module(V_in=2.0), CELL, 2.0)
    assert abs(s["energy"]["balance_err_pct"]) < 0.5


def test_zukauskas_regimes_and_row_correction():
    # Re=5000, Pr=0.707, N_L≥20: Nu = 0.27·5000^0.63·0.707^0.36
    assert bm.zukauskas_aligned(5000, 0.707, 20) == pytest.approx(0.27 * 5000**0.63 * 0.707**0.36)
    assert bm.zukauskas_aligned(5000, 0.707, 4) == pytest.approx(0.90 * 0.27 * 5000**0.63 * 0.707**0.36)


def test_trends_monotonic():
    lo = bm.simulate(bm.Module(V_in=1.0), CELL, 2.0)
    hi = bm.simulate(bm.Module(V_in=4.0), CELL, 2.0)
    assert hi["T_max"] < lo["T_max"]
    assert hi["flow"]["P_fan"] > lo["flow"]["P_fan"]


def test_joule_heat():
    s = bm.simulate(bm.Module(), CELL, 3.0, n_out=5)
    assert s["Q_cell"] == pytest.approx((3 * 5.0) ** 2 * 0.015)
