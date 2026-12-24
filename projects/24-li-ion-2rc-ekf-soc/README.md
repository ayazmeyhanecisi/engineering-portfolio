# Li-ion Cell: 2RC Equivalent Circuit Model and EKF State-of-Charge Estimation
# Li-iyon Hücre: 2RC Eşdeğer Devre Modeli ve EKF ile SoC Kestirimi

![soc](outputs/figures/02_soc_kestirimi.png)

## English
2RC ECM of a 3.0 Ah cell, parameters identified from a noisy HPPC test (all within 1.8 %), then an EKF compared with Coulomb counting and OCV lookup
on a dynamic cycle with sensor noise and a 30 mA current offset.
- EKF SoC RMSE 0.19 % from a wrong initial guess (60 % vs 90 %); Coulomb counting 1.10 % even with the right start
- Robust to capacity fade and current offset, but **sensitive to resistance growth**: R0 +50 % → 3.94 % (worse than Coulomb)
- **Synthetic cell** (the "true" cell is the same model family).

## Türkçe
HPPC ile tanılanan 2RC model + EKF: SoC hatası %0,19; iç direnç değişimine karşı hassas (R0 +%50 → %3,9).

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
