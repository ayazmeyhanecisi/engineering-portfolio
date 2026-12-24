# Four-Bar Function Generator — Freudenstein Synthesis & Minimax Optimisation
# Dört Çubuk Fonksiyon Üreteci — Freudenstein Sentezi ve Minimax Optimizasyonu

![error](outputs/figures/01_yapisal_hata.png)

## English
A four-bar linkage that turns crank rotation into y = log10(x), 1 ≤ x ≤ 10 (60° input ↔ 90° output). Chebyshev 3-precision-point Freudenstein
synthesis gives a 7.13 % max structural error; a 5-variable minimax optimisation with a ≥ 40° transmission-angle
constraint reduces it to **3.79 %** (1.88× lower). Link ratios a:b:c:d = 0.733:1.694:0.169:1.000.

Verified: closed-form position ↔ Newton–Raphson loop closure, velocities ↔ finite differences, synthesis ↔ precision points.

## Türkçe
Optimum: en büyük yapısal hata %3,79 (3-nokta Chebyshev: %7,13), iletim açısı 40,0°.
İletim açısı ↔ doğruluk ödünleşimi: μ ≥ 20° → %2,37, μ ≥ 50° → %5,10.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
