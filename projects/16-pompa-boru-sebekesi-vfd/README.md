# Pump–Pipe Network — Newton Solver and VFD Energy Savings
# Pompa–Boru Şebekesi — Newton Çözücü ve VFD ile Enerji Tasarrufu

![daily](outputs/figures/03_gunluk.png)

## English
Looped water network (5 junctions, 2 loops) solved with a global Newton–Raphson scheme (Darcy–Weisbach + Colebrook). A 24-hour demand profile is
served by four pump strategies under a 20 m minimum-pressure constraint. **VFD with critical-node control saves 40.2 %** of pump energy vs
fixed speed (112 MWh/yr; simple payback 0.8 yr, 2.2 yr vs a trimmed impeller).
Verified against an independent co-content minimisation. **Network, demand and costs are representative/synthetic.**

## Türkçe
VFD kritik düğüm kontrolü sabit devire göre %40,2, tornalı çarka göre %20,0 enerji tasarrufu sağlıyor.

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
