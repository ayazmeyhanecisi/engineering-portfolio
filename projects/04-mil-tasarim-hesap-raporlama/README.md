# Shaft Design — Automated Calculation & PDF/Excel Reporting Tool
# Mil Tasarımı — Otomatik Hesap ve PDF/Excel Raporlama Aracı

![Rev A vs Rev B](outputs/figures/01_revA_revB.png)

## English
A small engineering tool: one JSON input → reactions, bending-moment diagram, Marin factors, Neuber notch sensitivity,
DE-Goodman fatigue safety factor, yield check, required diameter and L10 bearing life → **PDF calculation report + Excel
sheet + PNG diagram** in under 0.9 s (measured). Failing sections are automatically upsized to standard diameters (Rev B).

| Example | Rev A n_min | Auto revision | Rev B n_min |
|---|---|---|---|
| Gearbox intermediate shaft | 1.92 (Kama 2) | Kama 2 Ø35 → Ø38 mm | 2.43 |
| Conveyor drive-drum shaft | 1.09 (Sol göbek) | Sol göbek Ø50 → Ø63 mm, Sağ göbek Ø50 → Ø63 mm | 2.12 |

Example inputs are illustrative assumptions. 7 pytest cases check every formula against independent hand calculations.

## Türkçe
Tek JSON girdiden mil hesabını yapan ve PDF hesap raporu, Excel tablosu ve diyagram üreten araç. Uygun olmayan kesitleri standart
çaplara otomatik büyütür (Rev B). Redüktör ara milinde en küçük emniyet 1,92 → 2,43.

## Usage / Kullanım
```powershell
pip install numpy matplotlib reportlab openpyxl pytest
python src/shaft_report.py examples/reduktor_ara_mil.json --out outputs/reports
pytest -q tests; python run_all.py
```
Outputs: `outputs/reports/*_rapor.pdf`, `*_hesap.xlsx`, `*_diyagram.png`; Rev B inputs in `outputs/generated_inputs/`.

## Limitations / Sınırlamalar
No axial load, shock factor, deflection/slope check; K_t values are user inputs. Preliminary design tool, not a certified calculation.
