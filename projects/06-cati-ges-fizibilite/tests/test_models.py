import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import solar  # noqa: E402
import finance as fin  # noqa: E402


def test_declination_solstices():
    assert math.degrees(solar.declination(172)) == pytest.approx(23.45, abs=0.05)
    assert math.degrees(solar.declination(355)) == pytest.approx(-23.45, abs=0.05)


def test_daily_H0_equals_integral_of_instantaneous():
    """Bağımsız kontrol: G0(t) = Gsc·E0·cos(z)'nin gün boyu sayısal integrali ↔ kapalı form H0."""
    lat, n = 38.7, 100
    phi = math.radians(lat); d = solar.declination(n); ws = solar.sunset_angle(phi, d)
    w = np.linspace(-ws, ws, 200001)
    cosz = np.cos(phi) * np.cos(d) * np.cos(w) + np.sin(phi) * np.sin(d)
    E0 = 1 + 0.033 * math.cos(2 * math.pi * n / 365)
    H_num = np.trapezoid(solar.GSC * E0 * cosz, w) * 12 * 3600 / math.pi
    assert solar.H0_daily(lat, n) == pytest.approx(H_num, rel=1e-6)


def test_hourly_distribution_conserves_daily_total():
    """Saatlik r_t dağıtımının günlük toplamı K_T·H0'a yakın olmalı (CPR yaklaşık bir korelasyon → %3)."""
    site = solar.Site(); pv = solar.PV(tilt=0.0)
    h = solar.hourly_year(site, pv)
    day = 100; G = h["G_h"][day * 24:(day + 1) * 24]
    H = site.KT[3] * solar.H0_daily(site.lat, day + 1)
    assert G.sum() * 3600 == pytest.approx(H, rel=0.03)


def test_horizontal_tilt_equals_global():
    site = solar.Site(albedo=0.0); h = solar.hourly_year(site, solar.PV(tilt=0.0))
    assert np.allclose(h["G_t"], h["G_h"], atol=1e-6)


def test_npv_irr_consistency():
    cf = np.array([-1000.0] + [150.0] * 10)
    r = fin.irr(cf)
    assert fin.npv(cf, r) == pytest.approx(0, abs=1e-6)
    # annuite kapalı formu
    assert fin.npv(cf, 0.05) == pytest.approx(-1000 + 150 * (1 - 1.05**-10) / 0.05)
    assert fin.payback(cf) == pytest.approx(1000 / 150, rel=1e-9)


def test_self_consumption_bounds():
    pv = np.array([0, 5, 10, 3.0]); load = np.array([2, 2, 2, 2.0])
    used, export = fin.self_consumption(pv, load)
    assert used == 2 + 2 + 2 and export == 3 + 8 + 1
