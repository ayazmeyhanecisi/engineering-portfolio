# Stepper + Ball-Screw Linear Axis Sizing (CNC Router)
# Step Motor + Bilyalı Vida Ekseni Boyutlandırma (CNC Router)

![map](outputs/figures/02_tasarim_haritasi.png)

## English
48 combinations (3 steppers × 2 driver voltages × 8 ball screws) checked against rapid speed (15 m/min @ 2.0 m/s²), cutting force,
full-step resolution, inertia ratio, critical speed and buckling. Stepper pull-out torque from a per-phase phasor model with optimal current angle. **9 designs pass**;
selection NEMA 23 @ 24 V with a Ø12×10 screw (16.3 m/min, limited by screw critical speed). 48 V instead of 24 V gives
+59 % speed on Ø16×10. **Motor and screw data are representative.**

## Türkçe
48 tasarımdan 9'u geçiyor; seçilen eksende hızı motor değil vidanın kritik devri sınırlıyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
