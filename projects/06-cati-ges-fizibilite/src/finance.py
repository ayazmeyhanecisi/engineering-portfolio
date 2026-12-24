"""Yük profili, öz tüketim ve finansal analiz (NPV, IRR, geri ödeme, LCOE)."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.optimize import brentq


@dataclass
class Econ:
    # Hepsi VARSAYIM – kendi teklif ve tarifenle değiştir. Para birimi: USD (kur riskini ayırmak için)
    capex_per_kWp: float = 650.0
    om_frac: float = 0.015          # yıllık işletme-bakım, capex oranı
    price_buy: float = 0.14         # şebekeden alış $/kWh
    price_sell: float = 0.07        # fazla üretim satış $/kWh
    escalation: float = 0.03        # elektrik fiyatı yıllık artış
    discount: float = 0.08
    degradation: float = 0.005
    years: int = 25
    inverter_replace_year: int = 12
    inverter_cost_frac: float = 0.10


def load_profile(annual_kWh=60000.0, seed=0):
    """SENTETİK küçük işletme yükü: hafta içi 08–18 vardiya, hafta sonu taban yük, yazın soğutma artışı, %5 gürültü."""
    rng = np.random.default_rng(seed)
    h = np.arange(8760); hour = h % 24; day = h // 24; dow = day % 7
    base = np.full(8760, 0.25)
    shift = (dow < 5) & (hour >= 8) & (hour < 18)
    base[shift] = 1.0
    season = 1 + 0.25 * np.exp(-((day - 200) / 45.0) ** 2)
    prof = base * season * (1 + 0.05 * rng.standard_normal(8760))
    return prof / prof.sum() * annual_kWh


def self_consumption(pv_kWh, load_kWh):
    used = np.minimum(pv_kWh, load_kWh)
    return float(used.sum()), float((pv_kWh - used).sum())


def cashflows(size_kWp, yield_kWh_per_kWp, pv_profile, load, e: Econ):
    capex = size_kWp * e.capex_per_kWp
    cf = [-capex]
    base_pv = pv_profile * size_kWp
    for y in range(1, e.years + 1):
        pv_y = base_pv * (1 - e.degradation) ** (y - 1)
        used, export = self_consumption(pv_y, load)
        esc = (1 + e.escalation) ** (y - 1)
        rev = used * e.price_buy * esc + export * e.price_sell * esc
        cost = e.om_frac * capex + (e.inverter_cost_frac * capex if y == e.inverter_replace_year else 0)
        cf.append(rev - cost)
    return np.array(cf)


def npv(cf, r):
    return float(sum(c / (1 + r) ** t for t, c in enumerate(cf)))


def irr(cf):
    try:
        return brentq(lambda r: npv(cf, r), -0.9, 1.0)
    except ValueError:
        return float("nan")


def payback(cf, r=0.0):
    acc = 0.0
    for t, c in enumerate(cf):
        d = c / (1 + r) ** t
        if acc + d >= 0 and t > 0:
            return t - 1 + (-acc) / d
        acc += d
    return float("nan")


def lcoe(size_kWp, yield_kWh_per_kWp, e: Econ):
    capex = size_kWp * e.capex_per_kWp
    costs = capex + sum((e.om_frac * capex + (e.inverter_cost_frac * capex if y == e.inverter_replace_year else 0)) / (1 + e.discount) ** y
                        for y in range(1, e.years + 1))
    energy = sum(size_kWp * yield_kWh_per_kWp * (1 - e.degradation) ** (y - 1) / (1 + e.discount) ** y for y in range(1, e.years + 1))
    return costs / energy
