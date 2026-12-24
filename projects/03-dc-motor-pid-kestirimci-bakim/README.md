# DC Motor Speed Control (PID) & Predictive Maintenance Simulation
# DC Motor Hız Kontrolü (PID) ve Kestirimci Bakım Simülasyonu

![step response](outputs/figures/01_basamak_cevabi.png)

## English
**Control.** Nonlinear discrete PID (1 ms, filtered derivative on measurement, ±12 V saturation, conditional-integration
anti-windup) on the CTMS DC-motor model, RK4 + Numba. Ziegler–Nichols (reaction curve) vs. differential-evolution tuning
(min ITAE subject to time specs, phase margin ≥ 60° and a noise-to-voltage limit).
- Both meet the specs with nearly identical ITAE — the drive is saturated most of the rise, so voltage, not gains, limits speed.
- The optimised gains are far smaller: phase margin 32.3° → 60.0°,
  sensor-noise-to-voltage RMS −50 %.
- Without anti-windup the ZN loop overshoots 19.7 %.
- Monte Carlo (±20 % J, b, R, L; 400 samples): 59 samples are physically unreachable at 12 V;
  99.4 % of the rest meet all specs.

**Predictive maintenance (synthetic data).** 60-motor virtual fleet with exponentially growing bearing friction;
failure defined physically (steady-state voltage > 12 V). Random-forest RUL on unit-wise split
(40/20): RMSE over the last 60 days 28.7 vs 47.2 days for a
mean-life baseline (−39 %); over the whole life it is *not* better (44.1 vs
43.0). Current-threshold alarm: 100 % detected, 0 false alarms,
median lead 42 days.

## Türkçe
- ZN ve optimize PID ikisi de şartları sağlıyor; optimize ayar faz payını 32°'den 60°'ye çıkarıp
  gürültünün gerilime yansımasını %50 azaltıyor.
- Kestirimci bakım (sentetik veri): son 60 günde RUL hatası %39 daha düşük; alarm medyan 42 gün önce.

## Files / Dosyalar
`src/motor_pid.py` · `src/pdm.py` · `tests/` (pytest) · `run_all.py` · `report/Teknik_Rapor_DC_Motor_PID_Kestirimci_Bakim.pdf` · `iot/esp32_motor_monitor.ino` (**untested sketch / test edilmedi**)

```powershell
pip install numpy scipy pandas matplotlib control scikit-learn numba reportlab pytest
pytest -q tests; python run_all.py
```
