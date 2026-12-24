# Two-Wheeled Self-Balancing Robot — LQR vs PID and Kalman Filter
# İki Tekerlekli Dengeleyici Robot — LQR ↔ PID ve Kalman Filtresi

![push](outputs/figures/02_itme_gurbuzluk.png)

## English
Nonlinear Lagrange model of a wheeled inverted pendulum with torque saturation (1 kHz RK4, 200 Hz control). A cascaded PID **optimised on the LQR cost** on the
nonlinear plant converged to the LQR gains (within 7.5 %; cost difference 0.03 %). Its better push tolerance (22.2 N vs 19.6 N) came from the
tilt-reference limit: LQR with the same limit reaches 22.2 N and is 3.2× more robust to a 60 % higher centre of mass. A 5-state Kalman
filter (gyro bias) estimates tilt with 0.020° RMS vs 1.52° for the best-tuned complementary filter.
**Parameters are representative; results are simulations.**

## Türkçe
Adil karşılaştırmada PID, LQR kazançlarına yakınsadı; itme dayanımını belirleyen, eğim referansı sınırı oldu. Kalman filtresi açı hatasını 77 kat azaltıyor.

```powershell
pip install numpy scipy matplotlib control reportlab pytest
pytest -q tests; python run_all.py
```
