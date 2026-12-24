"""Kestirimci bakım: fizik tabanlı SENTETİK filo verisi + kalan ömür (RUL) tahmini + erken alarm.

Arıza tanımı (fiziksel): yatak sürtünmesi b arttıkça sabit hızı tutmak için gereken kararlı gerilim
V_ss = R·(b·ω)/K + K·ω yükselir; V_ss > V_max olduğunda PID hızı artık tutamaz → fonksiyonel arıza.
Sensörler (günlük): motor akımı, titreşim RMS, sargı sıcaklığı – gürültülü. Veri tamamen simülasyondur.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from motor_pid import Motor


def b_failure(motor=Motor(), w=1.0):
    return (motor.V_max - motor.K * w) * motor.K / (motor.R * w)


def make_fleet(n_units=60, seed=42, motor=Motor(), w=1.0):
    rng = np.random.default_rng(seed)
    b_fail = b_failure(motor, w)
    rows = []
    for u in range(n_units):
        onset = int(rng.uniform(40, 200))               # bozulmanın başladığı gün
        lam = rng.lognormal(np.log(0.03), 0.35)          # bozulma hızı [1/gün]
        a = 0.02                                         # başlangıç genliği
        # b(t) = b0·(1 + a·(e^{λ(t−t0)} − 1)) ; arıza günü analitik
        x_fail = (b_fail / motor.b - 1) / a + 1
        life = onset + int(np.floor(np.log(x_fail) / lam))
        T_amb_phase = rng.uniform(0, 2 * np.pi)
        for day in range(life + 1):
            d = a * (np.exp(lam * max(day - onset, 0)) - 1)
            b = motor.b * (1 + d)
            I = b * w / motor.K
            vib = 0.8 * (1 + 4.0 * d) * (1 + 0.04 * rng.standard_normal())
            T_amb = 22 + 6 * np.sin(2 * np.pi * day / 365 + T_amb_phase)
            temp = T_amb + 0.35 * motor.R * I**2 + 0.6 * rng.standard_normal()
            rows.append({"unit": u, "day": day, "current_A": I * (1 + 0.01 * rng.standard_normal()),
                         "vib_rms": vib, "temp_C": temp, "T_amb_C": T_amb, "b_true": b,
                         "RUL": life - day, "life": life, "onset": onset})
    return pd.DataFrame(rows), b_fail


def add_features(df, win=7, slope_win=14):
    out = []
    for _, g in df.groupby("unit"):
        g = g.sort_values("day").copy()
        for c in ("current_A", "vib_rms", "temp_C"):
            g[f"{c}_m"] = g[c].rolling(win, min_periods=1).mean()
            g[f"{c}_slope"] = g[c].rolling(slope_win, min_periods=3).apply(
                lambda s: np.polyfit(np.arange(len(s)), s, 1)[0], raw=True).fillna(0.0)
        base = g.iloc[:30]
        g["current_rel"] = g["current_A_m"] / base["current_A"].mean() - 1
        g["vib_rel"] = g["vib_rms_m"] / base["vib_rms"].mean() - 1
        g["temp_resid"] = g["temp_C_m"] - g["T_amb_C"]           # ortamdan arındırılmış sıcaklık
        out.append(g)
    return pd.concat(out, ignore_index=True)


FEATURES = ["current_rel", "vib_rel", "temp_resid", "current_A_slope", "vib_rms_slope", "temp_C_slope", "day"]


def alarm_days(df, k_sigma=4.0, baseline_days=30, persist=3):
    """Birim bazlı sağlık göstergesi: akım; ilk 30 günün μ+kσ eşiği 'persist' gün üst üste aşılınca alarm."""
    res = []
    for u, g in df.groupby("unit"):
        g = g.sort_values("day")
        base = g["current_A"].iloc[:baseline_days]
        thr = base.mean() + k_sigma * base.std()
        over = (g["current_A_m"] > thr).astype(int).to_numpy()
        run = np.convolve(over, np.ones(persist, int), "valid")
        idx = np.where(run == persist)[0]
        alarm = int(g["day"].iloc[idx[0] + persist - 1]) if len(idx) else None
        life, onset = int(g["life"].iloc[0]), int(g["onset"].iloc[0])
        res.append({"unit": u, "alarm_day": alarm, "life": life, "onset": onset,
                    "lead_days": (life - alarm) if alarm is not None else None,
                    "false_alarm": alarm is not None and alarm < onset})
    return pd.DataFrame(res)
