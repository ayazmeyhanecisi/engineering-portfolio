# Shell-and-Tube Heat Exchanger — ε-NTU + Kern Total-Annual-Cost Optimisation
# Gövde-Borulu Isı Değiştirici — ε-NTU + Kern ile Toplam Yıllık Maliyet Optimizasyonu

![cloud](outputs/figures/01_tasarim_bulutu.png)

## English
Kerosene cooler, 741 kW. Geometry search (tube OD, length, passes, baffle spacing, tube count) with Kern shell-side and
Dittus–Boelter tube-side correlations, ε-NTU (TEMA E), velocity/pressure-drop/aspect constraints and Hall capital-cost correlation.

| Design | OD / L / passes | tubes | A [m²] | pump [W] | total [$/yr] |
|---|---|---|---|---|---|
| Minimum area | 19.05 mm / 2.44 m / 4 | 120 | 17.5 | 1,494 | 3,128 |
| Cost optimum | 19.05 mm / 2.44 m / 2 | 148 | 21.6 | 274 | 2,223 |

Total annual cost −29 % vs the minimum-area design (pumping power −82 %).
Heat duty cross-checked with the Bowman F-LMTD method.

## Türkçe
Maliyet optimumu en küçük alanlı tasarımdan %23 büyük ama yıllık %29 daha ucuz.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
