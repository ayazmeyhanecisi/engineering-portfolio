# Hydraulic Cylinder Circuit – Sizing and Dynamic Simulation
# Hidrolik Silindir Devresi – Boyutlandırma ve Dinamik Benzetim

![opening](outputs/figures/01_valf_acma.png)

## English
Sizing (bore, rod buckling, pump, motor) and a 5-state nonlinear dynamic model (pump line, cap/rod chambers with oil compressibility,
proportional valve orifice flow, friction, end stops) for a 50 kN / 100 mm/s cylinder.
- Ø80/45 mm cylinder, 30.2 L/min, 21.9 cc/rev pump, 10.6 kW motor
- Step vs 0.3 s ramp valve opening: speed overshoot 119 % → 23 %
- Idealized load-sensing pump vs fixed pump + relief valve: cycle energy −54 %
- Air in oil (β 1.6 → 0.4 GPa): natural frequency 18.5 → 9.3 Hz

## Türkçe
Boyutlandırma + doğrusal olmayan dinamik model. Valfi rampayla açmak salınımı bastırıyor; LS pompa çevrim enerjisini %54 azaltıyor (idealleştirilmiş).

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
