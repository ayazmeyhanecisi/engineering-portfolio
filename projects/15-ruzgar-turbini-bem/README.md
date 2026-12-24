# Small Wind Turbine — BEM Blade Design, Power Curve and Annual Energy
# Küçük Rüzgâr Türbini — BEM ile Kanat Tasarımı, Güç Eğrisi ve Yıllık Enerji

![cp](outputs/figures/02_cp_lambda.png)

## English
3-blade, R = 1.5 m rotor. Robust BEM (Ning 2014 single-residual formulation) with Prandtl tip/hub loss and Buhl correction.
Schmitz optimum blade: **Cp = 0.481** (84 % of the Glauert ideal at the same λ). Manufacturable linear chord/twist blade:
Cp −5.6 %, planform area −21 %, AEP −5.8 %. Variable-speed, tip-speed-limited, pitch-regulated power curve;
AEP = 5,074 kWh/yr at a 5.5 m/s Rayleigh site (capacity factor 23.2 %).
**The airfoil polar is synthetic.**

## Türkçe
Optimum kanat Cp 0,481; üretilebilir kanat yıllık enerjinin %5,8'ini kaybettiriyor ama %21 daha az kanat alanı kullanıyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
