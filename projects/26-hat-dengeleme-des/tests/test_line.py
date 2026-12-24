import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import line as ln  # noqa: E402

C = 70.0


def test_rpw_feasible():
    st, pw = ln.rpw(C)
    assert ln.check_precedence(st)
    assert all(L <= C + 1e-9 for L in ln.metrics(st, C)["loads"])
    assert sorted(i for s in st for i in s) == sorted(ln.TASKS)
    assert pw[1] == sum(ln.times().values())                      # ilk görevin ağırlığı = toplam iş içeriği


def test_exact_optimal_and_bounds():
    st, res = ln.exact(C)
    m = ln.metrics(st, C)
    assert ln.check_precedence(st) and m["max_load"] <= C + 1e-9
    assert m["stations"] >= ln.lower_bound(C)
    assert m["stations"] <= len(ln.rpw(C)[0])


def test_des_deterministic_bottleneck():
    """Deterministik süreler, büyük ara stok: üretim hızı = 1 / en uzun istasyon süresi."""
    sts = [ln.Station(50, 0.0), ln.Station(60, 0.0), ln.Station(40, 0.0)]
    r = ln.simulate_line(sts, [50, 50], T_end=20 * 3600, warmup=3600)
    assert r["throughput_h"] == pytest.approx(3600 / 60, rel=0.005)


def test_des_balanced_zero_buffer_no_loss():
    sts = [ln.Station(60, 0.0)] * 4
    r = ln.simulate_line(sts, [0, 0, 0], T_end=20 * 3600, warmup=3600)
    assert r["throughput_h"] == pytest.approx(60, rel=0.005)


def test_des_littles_law():
    sts = [ln.Station(55, 0.3), ln.Station(60, 0.3), ln.Station(50, 0.3)]
    r = ln.simulate_line(sts, [3, 3], T_end=60 * 3600, warmup=3600, seed=3)
    assert r["wip"] == pytest.approx(r["little_wip"], rel=0.03)


def test_des_variability_costs_throughput():
    det = ln.simulate_line([ln.Station(60, 0.0)] * 5, [1] * 4, T_end=30 * 3600, seed=1)
    sto = ln.simulate_line([ln.Station(60, 0.3)] * 5, [1] * 4, T_end=30 * 3600, seed=1)
    assert sto["throughput_h"] < det["throughput_h"]
