# Truss Bridge — 2D FEM Layout Comparison and Member Sizing Optimisation
# Kafes Köprü — 2D FEM ile Yerleşim Karşılaştırması ve Kesit Optimizasyonu

![layouts](outputs/figures/01_optimum_kafesler.png)

## English
24 m, 6-panel bridge truss under 5 × 60 kN. Own direct-stiffness solver; tube members sized for
stress, Euler buckling and a span/600 deflection limit. Compared: uniform size, fully-stressed design (FSD) and SLSQP optimum.

| Layout | uniform [kg] | FSD [kg] | optimum [kg] |
|---|---|---|---|
| Pratt | 1,896 | 1,373 | 1,123 |
| Howe | 1,896 | 1,685 | 1,333 |
| Warren | 1,863 | 1,295 | 1,085 |

Warren is lightest; optimum saves 41.7 % vs uniform sizing. The deflection limit is active in every layout.
Verified by statics, energy balance and method-of-sections hand calculations.

## Türkçe
En hafif yerleşim Warren (1.085 kg); tek boyuta göre %41,7 kazanç.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
