# 2-DOF Robot Arm — Inverse Kinematics, Trajectory Planning and Motor/Gearbox Sizing
# 2 Eksenli Robot Kol — Ters Kinematik, Yörünge Planlama ve Motor–Redüktör Seçimi

![profiles](outputs/figures/02_profil_tork.png)

## English
Vertical-plane pick-and-place arm. Analytic IK, closed-form Lagrange dynamics, four trajectory profiles and a torque-limited minimum-time search: the trapezoidal
profile is fastest (0.393 s, 11 % faster than quintic) at the cost of acceleration steps. Motor/gearbox sweep over the whole duty cycle:
gravity is 70 % of joint-1 RMS torque, so the motor speed limit (not inertia matching, which would suggest 1:233) sets the ratio;
selection Servo 100 W + 1:45 with 1.51 thermal margin. **Arm and motor data are representative.**

## Türkçe
Trapez profil en hızlı; 1. eklemde yerçekimi baskın olduğu için redüktör oranını motor hızı belirliyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
