# 2-DOF Robot Arm — Inverse Kinematics, Trajectory Planning and Motor/Gearbox Sizing
# 2 Eksenli Robot Kol — Ters Kinematik, Yörünge Planlama ve Motor–Redüktör Seçimi

![profiles](outputs/figures/02_profil_tork.png)

## English
Vertical-plane pick-and-place arm. Analytic IK, closed-form Lagrange dynamics, four trajectory profiles and a torque-limited minimum-time search: the trapezoidal
profile is fastest (0.393 s, 11 % faster than quintic) at the cost of acceleration steps. Motor/gearbox sweep over the whole duty cycle:
the motor speed limit (≤ 1:47) sets the ratio, not inertia matching (which ignores gravity and would suggest 1:233);
selection Servo 100 W + 1:45 with 1.51 thermal margin. **Arm and motor data are representative.**

## Türkçe
Trapez profil en hızlı; 1. eklemde redüktör oranını atalet eşleştirme kuralı değil, motorun hız sınırı belirliyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
