# Building Heat Loss and Heat-Pump Sizing — Hourly RC Simulation
# Bina Isı Kaybı ve Isı Pompası Boyutlandırma — Saatlik RC Simülasyonu

![sizing](outputs/figures/03_cop_boyutlandirma.png)

## English
2-node RC building model (air + thermal mass) simulated hourly over a synthetic climate year; air-source heat pump with Carnot-fraction COP, temperature-dependent
capacity, minimum modulation/cycling losses and electric backup. Insulation cuts annual heat demand by **70 %**; the cost-optimal heat pump is
**38 %** of the full-load size; weather compensation saves 16 % electricity. With an electricity/gas price
ratio of 2.7 the heat pump is 34 % more expensive than gas but emits 25 % less CO2.
**Climate, prices and emission factors are synthetic/representative.**

## Türkçe
Yalıtım ısı ihtiyacını %70 azaltıyor; maliyet-optimum ısı pompası tam yük boyutunun %38'i.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
