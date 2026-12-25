# PV + Battery Microgrid: Rule-Based vs Optimal (LP) Energy Management
# GES + Batarya Mikro Şebeke: Kural Tabanlı ↔ Optimal (LP) Enerji Yönetimi

![costs](outputs/figures/02_yillik_maliyet.png)

## English
One synthetic hourly year for a 30 kWp commercial rooftop PV with a 30 kWh / 15 kW battery under a time-of-use tariff.
Strategies: no battery, rule-based self-consumption, LP-based MPC (24 h rolling horizon, persistence forecast, 8760 HiGHS solves) and a perfect-foresight LP bound.
- Rule-based saves 388 $/yr; MPC saves 1,425 $/yr (3.7×), 89 % of the perfect-foresight bound
- Break-even battery price (10 yr, 8 %): 319 $/kWh with MPC vs 87 $/kWh rule-based (perfect-foresight LP bound: 357 $/kWh)
- **PV, load and prices are synthetic/representative.**

## Türkçe
Aynı batarya kural tabanlı işletmede yılda 388 $, MPC ile 1.425 $ kazandırıyor; yatırımın kârlılığını kontrol stratejisi belirliyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
