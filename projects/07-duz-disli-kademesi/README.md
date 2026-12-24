# Spur Gear Stage — AGMA Strength Check & Mass Optimisation
# Düz Dişli Kademesi — AGMA Dayanım Hesabı ve Kütle Optimizasyonu

![pareto](outputs/figures/01_pareto.png)

## English
5 kW, 1450 rpm, 4:1 single spur stage. Exhaustive discrete search over standard modules, pinion
teeth 17–30, face width 6–16·m and four steel hardnesses (6160 designs) with AGMA-style bending (Lewis Y) and contact
stress, Kv, Km, life factors. Constraints S_F ≥ 1.5, S_H ≥ 1.2.

| Design | Geometry | HB | Mass |
|---|---|---|---|
| Handbook reference | m = 4;0 mm; z = 20/80; F = 40;0 mm | 200 | 26.83 kg |
| Optimum, same steel | m = 3;0 mm; z = 26/104; F = 27;0 mm | 200 | 17.22 kg (−36 %) |
| Optimum, best steel | m = 2;5 mm; z = 22/88; F = 22;5 mm | 350 | 7.13 kg (−73 %) |

Contact (pitting) governs. Involute pinion/gear exported as STEP/STL (`outputs/cad/`). Tests check the AGMA contact equation
against an independent Hertz cylinder solution.

## Türkçe
Aynı malzemede yalnızca geometri optimizasyonu kütleyi %36, daha sert çelikle birlikte %73 azaltıyor. Belirleyici şart yüzey basıncı.

```powershell
pip install numpy matplotlib cadquery reportlab pytest
pytest -q tests; python run_all.py
```
Simplifications: Lewis Y instead of AGMA J, K_s = K_B = 1, solid-disc mass. Preliminary design only.
