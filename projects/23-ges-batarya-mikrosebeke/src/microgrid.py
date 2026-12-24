"""GES + batarya mikro şebeke enerji yönetimi.

- SENTETİK saatlik yıl: açık gök ışınımı (güneş yüksekliği) × günlük bulutluluk (Markov), yük profili (ticari bina: hafta içi gündüz ağırlıklı).
- Zamana bağlı tarife (gece/gündüz/puant) ve düşük satış fiyatı.
- Stratejiler: batarya yok · kural tabanlı öz tüketim · LP (HiGHS) günlük optimal (mükemmel tahmin = üst sınır) ·
  LP MPC (24 saatlik kayan ufuk, kalıcılık tahmini: dünün profili; her saat yeniden çözülür).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import lil_matrix


# ------------------------------------------------------------------ veri
def synth_year(kwp=30.0, lat=39.9, seed=1, pr=0.80):
    """8760 saatlik PV [kW] ve yük [kW] (sentetik)."""
    rng = np.random.default_rng(seed)
    h = np.arange(8760); day = h // 24; hod = h % 24 + 0.5
    decl = np.radians(23.45) * np.sin(2 * np.pi * (284 + day + 1) / 365)
    ha = np.radians(15 * (hod - 12)); phi = np.radians(lat)
    sin_el = np.sin(phi) * np.sin(decl) + np.cos(phi) * np.cos(decl) * np.cos(ha)
    sin_el = np.clip(sin_el, 0, None)
    am = 1 / np.maximum(sin_el, 0.03)
    dni = 1353 * 0.7 ** (am ** 0.678)                                          # Meinel açık gök direkt ışınımı
    ghi_clear = 1.1 * dni * sin_el                                             # + %10 yayılı
    # eğik panel (güneye, eğim ≈ enlem − 10°): direkt bileşen için basit kazanç (yıllık ~%10–15)
    tilt = np.radians(lat - 10)
    cos_inc = np.sin(phi - tilt) * np.sin(decl) + np.cos(phi - tilt) * np.cos(decl) * np.cos(ha)
    poa_clear = np.where(sin_el > 0, dni * np.clip(cos_inc, 0, None) + 0.1 * dni * sin_el * (1 + np.cos(tilt)) / 2, 0.0)
    # günlük bulutluluk: 3 durumlu Markov (açık / parçalı / kapalı), mevsimsel geçiş olasılığı
    states = np.zeros(365, int); s = 0
    for d in range(365):
        winter = 0.5 * (1 + np.cos(2 * np.pi * (d - 15) / 365))           # 1: ocak, 0: temmuz
        P = np.array([[0.70 - 0.25 * winter, 0.22 + 0.10 * winter, 0.08 + 0.15 * winter],
                      [0.40 - 0.15 * winter, 0.40, 0.20 + 0.15 * winter],
                      [0.25 - 0.10 * winter, 0.40, 0.35 + 0.10 * winter]])
        s = rng.choice(3, p=P[s] / P[s].sum()); states[d] = s
    kt = np.array([1.0, 0.65, 0.25])[states][day] * (1 + 0.08 * rng.standard_normal(8760))
    pv = np.clip(kwp * pr * poa_clear / 1000 * np.clip(kt, 0, 1.05), 0, None)
    # yük: ticari bina, hafta içi 08–18 yüksek, gece taban yük; yazın soğutma
    dow = day % 7
    work = (dow < 5) & (hod >= 8) & (hod < 18)
    summer = 0.5 * (1 - np.cos(2 * np.pi * (day - 15) / 365))
    base = 4.0 + 1.0 * ((hod >= 18) & (hod < 22))
    load = base + work * (14.0 + 6.0 * summer * np.sin(np.pi * (hod - 8) / 10)) + (dow == 5) * ((hod >= 9) & (hod < 14)) * 6.0
    load = load * (1 + 0.07 * rng.standard_normal(8760))
    return pv, np.clip(load, 1.0, None)


@dataclass
class Tariff:
    night: float = 0.08     # 22–06  $/kWh
    day: float = 0.15       # 06–17
    peak: float = 0.25      # 17–22
    export: float = 0.05    # satış

    def import_price(self, hours):
        hod = np.asarray(hours) % 24
        return np.where((hod >= 17) & (hod < 22), self.peak, np.where((hod >= 6) & (hod < 17), self.day, self.night))


@dataclass
class Battery:
    E: float = 30.0          # kWh
    P: float = 15.0          # kW
    eta: float = 0.95        # tek yön verim
    soc_min: float = 0.10
    soc0: float = 0.5


# ------------------------------------------------------------------ stratejiler
def run_none(pv, load, tariff):
    net = load - pv
    imp = np.clip(net, 0, None); exp = np.clip(-net, 0, None)
    return _book(imp, exp, np.zeros_like(pv), np.zeros_like(pv), None, tariff)


def run_rule(pv, load, tariff, b: Battery):
    """Öz tüketim: fazla PV → şarj; açık → deşarj. Tarifeye bakmaz."""
    n = len(pv); soc = b.soc0 * b.E
    imp, exp, ch, dis, S = (np.zeros(n) for _ in range(5))
    for t in range(n):
        net = load[t] - pv[t]
        if net < 0:
            c = min(-net, b.P, (b.E - soc) / b.eta)
            ch[t] = c; soc += c * b.eta; exp[t] = -net - c
        else:
            d = min(net, b.P, (soc - b.soc_min * b.E) * b.eta)
            dis[t] = d; soc -= d / b.eta; imp[t] = net - d
        S[t] = soc
    return _book(imp, exp, ch, dis, S, tariff)


def lp_day(pv, load, price_imp, price_exp, b: Battery, soc_start, soc_end=None):
    """Tek ufuk LP. Değişkenler (her saat): imp, exp, ch, dis; soc_1..soc_T. Dönüş: ch, dis, imp, exp, soc."""
    T = len(pv); nv = 5 * T
    iI, iE, iC, iD, iS = (np.arange(T) + k * T for k in range(5))
    c = np.zeros(nv); c[iI] = price_imp; c[iE] = -price_exp
    c[iC] += 1e-6; c[iD] += 1e-6                                          # eşzamanlı şarj/deşarjı caydır
    Aeq = lil_matrix((2 * T, nv)); beq = np.zeros(2 * T)
    for t in range(T):
        # güç dengesi: pv + imp + dis = load + exp + ch
        Aeq[t, iI[t]] = 1; Aeq[t, iD[t]] = 1; Aeq[t, iE[t]] = -1; Aeq[t, iC[t]] = -1; beq[t] = load[t] - pv[t]
        # SOC: s_t − s_{t−1} − η ch + dis/η = 0
        r = T + t
        Aeq[r, iS[t]] = 1; Aeq[r, iC[t]] = -b.eta; Aeq[r, iD[t]] = 1 / b.eta
        if t == 0:
            beq[r] = soc_start
        else:
            Aeq[r, iS[t - 1]] = -1
    bounds = [(0, None)] * T + [(0, None)] * T + [(0, b.P)] * T + [(0, b.P)] * T + [(b.soc_min * b.E, b.E)] * T
    if soc_end is not None:
        bounds[iS[-1]] = (soc_end, b.E)
    res = linprog(c, A_eq=Aeq.tocsr(), b_eq=beq, bounds=bounds, method="highs")
    if res.status != 0:
        raise RuntimeError(res.message)
    x = res.x
    return x[iC], x[iD], x[iI], x[iE], x[iS], res.fun


def run_lp_perfect(pv, load, tariff, b: Battery):
    """Her gün 24 saatlik LP, mükemmel tahmin; gün sonu SOC ≥ gün başı (enerji 'borçlanma' yok)."""
    n = len(pv); soc = b.soc0 * b.E
    out = {k: np.zeros(n) for k in ("ch", "dis", "S")}
    for d in range(n // 24):
        s = slice(24 * d, 24 * d + 24)
        hrs = np.arange(24 * d, 24 * d + 24)
        ch, dis, _, _, S, _ = lp_day(pv[s], load[s], tariff.import_price(hrs), np.full(24, tariff.export), b, soc, soc_end=min(soc, b.E))
        out["ch"][s], out["dis"][s], out["S"][s] = ch, dis, S; soc = S[-1]
    return _apply(pv, load, out["ch"], out["dis"], tariff, b)


def run_lp_mpc(pv, load, tariff, b: Battery, H=24):
    """Kayan ufuk: her saat, şimdiki saat gerçek ölçüm + sonraki H−1 saat için dünün aynı saatleri (kalıcılık tahmini);
    yalnız ilk saatin kararı uygulanır. Terminal: ufuk sonu SOC ≥ başlangıç SOC × 0,5 + E×0,25 (yumuşak tutucu)."""
    n = len(pv); soc = b.soc0 * b.E
    ch_a, dis_a = np.zeros(n), np.zeros(n)
    for t in range(n):
        idx = np.arange(t, t + H)
        f_pv = np.where(idx - 24 >= 0, pv[np.clip(idx - 24, 0, n - 1)], pv[np.clip(idx, 0, n - 1)])
        f_ld = np.where(idx - 24 >= 0, load[np.clip(idx - 24, 0, n - 1)], load[np.clip(idx, 0, n - 1)])
        f_pv[0], f_ld[0] = pv[t], load[t]
        ch, dis, *_ = lp_day(f_pv, f_ld, tariff.import_price(idx), np.full(H, tariff.export), b, soc,
                             soc_end=min(soc, 0.5 * (b.soc_min + 1) * b.E))
        c0, d0 = ch[0], dis[0]
        c0 = min(c0, (b.E - soc) / b.eta); d0 = min(d0, (soc - b.soc_min * b.E) * b.eta)
        ch_a[t], dis_a[t] = c0, d0; soc += c0 * b.eta - d0 / b.eta
    return _apply(pv, load, ch_a, dis_a, tariff, b)


def _apply(pv, load, ch, dis, tariff, b):
    soc = b.soc0 * b.E; S = np.zeros(len(pv))
    for t in range(len(pv)):
        soc += ch[t] * b.eta - dis[t] / b.eta; S[t] = soc
    net = load - pv + ch - dis
    return _book(np.clip(net, 0, None), np.clip(-net, 0, None), ch, dis, S, tariff)


def _book(imp, exp, ch, dis, S, tariff):
    hrs = np.arange(len(imp))
    cost = float(np.sum(imp * tariff.import_price(hrs)) - np.sum(exp * tariff.export))
    return {"imp": imp, "exp": exp, "ch": ch, "dis": dis, "soc": S, "cost": cost,
            "E_imp": float(imp.sum()), "E_exp": float(exp.sum()), "E_ch": float(ch.sum()), "E_dis": float(dis.sum()),
            "peak_imp": float(imp.max())}


def npv(annual_saving, capex, years=10, rate=0.08):
    a = (1 - (1 + rate) ** -years) / rate
    return annual_saving * a - capex
