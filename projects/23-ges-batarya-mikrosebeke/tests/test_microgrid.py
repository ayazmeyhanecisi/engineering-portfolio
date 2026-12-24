import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import microgrid as mg  # noqa: E402

PV, LOAD = mg.synth_year(seed=3)
TF = mg.Tariff()
B = mg.Battery()
W = slice(24 * 150, 24 * 157)          # bir yaz haftası


def test_energy_balance_and_soc_bounds():
    for r in (mg.run_rule(PV[W], LOAD[W], TF, B), mg.run_lp_perfect(PV[W], LOAD[W], TF, B)):
        bal = PV[W] + r["imp"] + r["dis"] - LOAD[W] - r["exp"] - r["ch"]
        assert np.abs(bal).max() < 1e-6
        assert r["soc"].min() >= B.soc_min * B.E - 1e-6 and r["soc"].max() <= B.E + 1e-6


def test_lp_beats_rule_on_each_day():
    """Gün sonu SOC koşulu aynıyken LP maliyeti, aynı günün kural tabanlı maliyetinden yüksek olamaz."""
    for d in range(150, 157):
        s = slice(24 * d, 24 * d + 24); hrs = np.arange(24 * d, 24 * d + 24)
        rule = mg.run_rule(PV[s], LOAD[s], TF, B)
        soc_end = rule["soc"][-1]
        *_, obj = mg.lp_day(PV[s], LOAD[s], TF.import_price(hrs), np.full(24, TF.export), B, B.soc0 * B.E, soc_end=soc_end)
        rule_cost = np.sum(rule["imp"] * TF.import_price(hrs)) - np.sum(rule["exp"] * TF.export)
        assert obj <= rule_cost + 1e-3


def test_flat_price_no_export_gain_means_no_value():
    """Düz fiyat ve satış = alış fiyatı: kayıplı bir batarya hiçbir değer üretemez (LP onu kullanmamalı)."""
    flat = mg.Tariff(night=0.1, day=0.1, peak=0.1, export=0.1)
    r = mg.run_lp_perfect(PV[W], LOAD[W], flat, B)
    r0 = mg.run_none(PV[W], LOAD[W], flat)
    assert r["cost"] == pytest.approx(r0["cost"], abs=1e-3)
    assert r["E_dis"] < 1e-3


def test_lossless_arbitrage_hand_calc():
    """Kayıpsız batarya, PV yok, sabit yük: gece doldur, puantta boşalt. Kazanç = (puant − gece)·kullanılabilir enerji."""
    b = mg.Battery(E=10, P=10, eta=1.0, soc_min=0.0, soc0=0.0)
    hrs = np.arange(24)
    load = np.full(24, 5.0)
    ch, dis, imp, exp, S, obj = mg.lp_day(np.zeros(24), load, TF.import_price(hrs), np.full(24, TF.export), b, 0.0, soc_end=0.0)
    base = float(np.sum(load * TF.import_price(hrs)))
    assert base - obj == pytest.approx((TF.peak - TF.night) * 10, abs=1e-4)          # 1e-6/kWh şarj-deşarj cezası


def test_npv():
    assert mg.npv(100, 50, years=2, rate=0.05) == pytest.approx(100 / 1.05 + 100 / 1.05**2 - 50, rel=1e-12)
