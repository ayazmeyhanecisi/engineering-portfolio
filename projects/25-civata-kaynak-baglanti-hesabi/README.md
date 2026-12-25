# Bolted & Welded Joint Calculator (VDI 2230 approach + FAT S–N)
# Cıvatalı ve Kaynaklı Bağlantı Hesap Aracı

![scan](outputs/figures/01_tasarim_taramasi.png)

## English
Axially loaded bolted joint per the VDI 2230 Part 1 calculation chain (stiffness, load factor, embedding, assembly preload, working stress, fatigue,
surface pressure, residual clamp load, tightening torque) and a fillet-weld group (unit-line method, EN 1993-1-8 static, FAT S–N fatigue). JSON in → one-page PDF calc sheet out.
- Smallest bolt for 0…12 kN: M10 8.8 with a torque wrench, M8 with yield-controlled tightening
- Grade 12.9 fails at every size: higher preload exceeds the 700 MPa surface pressure limit
- Weld: fatigue needs 5.6× the static throat; result very sensitive to FAT class

```powershell
pip install numpy matplotlib reportlab pytest
pytest -q tests; python run_all.py; python src/joint_report.py examples/kapak_flansi.json
```

## Türkçe
JSON girdiden otomatik hesap föyü üreten ön boyutlandırma aracı. Malzeme limitleri temsilîdir; nihai tasarım standardın tam sürümüyle doğrulanmalıdır.
