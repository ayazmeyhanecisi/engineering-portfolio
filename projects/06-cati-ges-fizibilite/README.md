# Rooftop PV Feasibility — Hourly Yield, Self-Consumption & Financial Analysis
# Çatı Tipi GES Fizibilitesi — Saatlik Üretim, Öz Tüketim ve Finansal Analiz

![sizing](outputs/figures/04_boyutlandirma.png)

## English
Physics-based hourly (8760 h) PV model with no external data/API: extraterrestrial irradiance × monthly clearness index → Erbs
diffuse split → Collares-Pereira–Rabl / Liu–Jordan hourly distribution → isotropic tilted-surface model → NOCT cell temperature →
AC output. Hourly self-consumption against a synthetic 60 MWh/yr business load; 25-year cash flow with
degradation, escalation, O&M and inverter replacement; NPV, IRR, payback, LCOE; tornado sensitivity; 1000-run Monte Carlo.

| Result | Value |
|---|---|
| Best tilt / specific yield | 25° / 1,448 kWh/kWp·yr (+6.1 % vs flat) |
| NPV-optimal size (export paid $0.07) | 50 kWp = roof limit |
| NPV-optimal size (export unpaid) | 35 kWp |
| Payback / discounted / IRR | 4.3 yr / 5.4 yr / 24.6 % |
| LCOE | $0.053/kWh |
| P(NPV > 0), Monte Carlo | 100 % |

**All climate, price and load inputs are assumptions** (editable at the top of `src/solar.py`, `src/finance.py`, `run_all.py`).

## Türkçe
Dış veri kullanmayan saatlik GES modeli ve finansal analiz. Varsayımlarla: en iyi eğim 25°, 50 kWp sistemde
geri ödeme 4,3 yıl, IRR %24,6. Fazla üretim satılamazsa en kârlı boyut 35 kWp.

## Run / Çalıştırma
```powershell
pip install numpy scipy matplotlib reportlab pytest
pytest -q tests; python run_all.py
```
