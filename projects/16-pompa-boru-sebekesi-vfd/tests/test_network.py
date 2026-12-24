import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import network as nw  # noqa: E402

DEM = np.array([0.0, 0.012, 0.010, 0.008, 0.010])


def test_colebrook_vs_swamee_jain_and_laminar():
    Re = np.logspace(4, 7, 30)
    for rr in (1e-5, 1e-4, 1e-3):
        assert np.allclose(nw.colebrook(Re, rr), nw.swamee_jain(Re, rr), rtol=0.03)
    assert nw.colebrook(1000.0, 1e-4) == pytest.approx(0.064)


def test_colebrook_satisfies_equation():
    Re, rr = 2e5, 2e-4
    f = float(nw.colebrook(Re, rr))
    assert 1 / np.sqrt(f) == pytest.approx(-2 * np.log10(rr / 3.7 + 2.51 / (Re * np.sqrt(f))), rel=1e-10)


def test_network_balances():
    net = nw.demo_network()
    r = net.solve(DEM, s=1.0)
    assert r["res_mass"] < 1e-10 and r["res_energy"] < 1e-8
    assert r["Q"][0] == pytest.approx(DEM.sum(), rel=1e-10)
    # ilmek N1–N2–N3: P1 + P3 − P2 kayıpları toplamı sıfır
    h = dict(zip([l[0] for l in net.links], r["h"]))
    assert h["P1"] + h["P3"] - h["P2"] == pytest.approx(0, abs=1e-8)


def test_newton_matches_content_minimisation():
    """Bağımsız formülasyon: sabit f ile şebeke çözümü 'co-content' fonksiyonunun süreklilik kısıtı altında minimumudur."""
    net = nw.demo_network(); net.const_f = 0.02
    r = net.solve(DEM, s=1.0)
    rr = np.array([8 * 0.02 * L / (nw.G * np.pi**2 * D**5) if t == "pipe" else 0 for (_, a, b, t, L, D, e) in net.links])
    p = net.pump
    A = r["A"]

    def content(Q):
        pipes = np.sum(rr * np.abs(Q) ** 3 / 3)
        pump = -(p.H0 * Q[0] - p.k * abs(Q[0]) ** 3 / 3)
        return pipes + pump - 5.0 * Q[0]                       # rezervuar yükü × çekilen debi
    cons = {"type": "eq", "fun": lambda Q: -A.T @ Q - DEM}
    res = minimize(content, np.full(len(net.links), 0.01), constraints=[cons], method="SLSQP", options={"ftol": 1e-14, "maxiter": 500})
    assert np.allclose(res.x, r["Q"], atol=2e-5)


def test_affinity_laws():
    p = nw.Pump()
    Q, s = 0.04, 0.8
    assert p.head(s * Q, s) == pytest.approx(s**2 * p.head(Q, 1.0))
    assert p.eff(s * Q, s) == pytest.approx(p.eff(Q, 1.0))
