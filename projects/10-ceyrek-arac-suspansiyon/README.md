# Quarter-Car Suspension — Comfort vs Road-Holding Optimisation on an ISO 8608 Road
# Çeyrek Taşıt Süspansiyonu — ISO 8608 Yolda Konfor ↔ Yol Tutuş Optimizasyonu

![map](outputs/figures/01_tasarim_haritasi.png)

## English
2-DOF quarter-car model on an ISO 8608 class C road at 72 km/h. Spring/damper grid search
(3074 designs) with constraints at 108 km/h (3σ travel ≤ 80 mm, no wheel lift-off at 3σ)
and body natural frequency ≥ 1.0 Hz.

| Design | k_s [kN/m] | c_s [N·s/m] | a_RMS [m/s²] | tyre load RMS / static |
|---|---|---|---|---|
| Baseline | 22.0 | 1,500 | 1.436 | 0.234 |
| Comfort optimum | 14.0 | 1,000 | 1.158 | 0.267 |
| No-loss improvement | 14.0 | 1,600 | 1.341 | 0.232 |
| Road-holding optimum | 22.0 | 2,500 | 1.678 | 0.220 |

Comfort optimum: −19.4 % body acceleration. No-loss design: −6.6 % with tyre load and travel no worse.
Frequency-domain RMS verified by time-domain simulation (max difference 0.33 %).

## Türkçe
Konfor optimumu gövde ivmesini %19,4 azaltıyor; yol tutuşu ve stroku kötüleştirmeyen tasarım %6,6 iyileştirme sağlıyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
