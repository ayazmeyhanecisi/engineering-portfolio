# Assembly Line Balancing and Discrete-Event Simulation
# Montaj Hattı Dengeleme ve Kesikli Olay Benzetimi

![buffer](outputs/figures/03_ara_stok.png)

## English
20-task assembly (representative data), takt 71.1 s. RPW and LCR heuristics vs an exact SALBP-1 MILP (SciPy/HiGHS), SALBP-2 for the
minimum cycle time, then a discrete-event simulation (finite buffers with blocking, lognormal times, machine breakdowns, 100 replications).
- A balance that meets takt on paper (bottleneck 71 s) met demand in only 8 % of shifts (buffer 2)
- Same 6 stations, SALBP-2 balance (bottleneck 61 s): 99 % of shifts, +17 % mean output at the same buffer (+12 % when both balances have 2 failing stations)
- Breakdowns cost 18 units/shift, task-time variability only 1.1
- RPW matched the exact optimum in 14/15 takt values

## Türkçe — SALBP-2 dengesi
| İstasyon | Görevler | Yük |
|---|---|---|
| 1 | 1, 2, 3 | 55 s |
| 2 | 4, 5, 6 | 55 s |
| 3 | 7, 8, 11, 13 | 56 s |
| 4 | 9, 10, 12 | 60 s |
| 5 | 14, 15, 16 | 60 s |
| 6 | 17, 18, 19, 20 | 61 s |

```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
